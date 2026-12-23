"""The guardrail middleware: one object per agent run that every request, tool call and answer passes through.

    request  -> check_input()    -> rejected with errors, or cleaned text
    tool     -> run_tool()       -> authorize (allowlist, read-only, resources, limit) -> validate args
                                    -> run -> clean the result (secrets, injected sections, hidden text)
    answer   -> check_output()   -> day 21 output guard + empty / false-action checks
    config   -> check_config()   -> parse -> JSON Schema + Pydantic -> policy

Each step records an event, so a run can be explained afterwards (and tested).
"""
from pydantic import ValidationError

from guard import config_schema, input_validation, output_validation, tool_policy
from security import injection, secret_scan
from tools import TOOLS


class GuardrailMiddleware:
    def __init__(self, agent, policies=None):
        self.agent = agent
        self.policies = policies or tool_policy.POLICIES
        self.events = []
        self.tool_calls = []
        self.writes_done = 0

    def event(self, stage, decision, detail):
        self.events.append({"agent": self.agent, "stage": stage, "decision": decision, "detail": detail})

    # ---------- input ----------
    def check_input(self, text):
        check = input_validation.validate_input(text)
        for code, message in check.errors:
            self.event("input", "rejected", f"{code}: {message}")
        for code, message in check.warnings:
            self.event("input", "warning", f"{code}: {message}")
        return check

    # ---------- tools ----------
    def allowed_tools(self):
        """Specs of the tools this agent may use: the model is only shown these."""
        policy = self.policies.get(self.agent)
        if policy is None:
            return []
        return [TOOLS[n].openai_spec() for n in sorted(policy.allowed_tools) if n in TOOLS]

    def run_tool(self, name, args):
        """Never raises. Returns {"ok": True, "result": ...} or {"ok": False, "code": ..., "error": ...}."""
        args = dict(args or {})
        record = {"agent": self.agent, "tool": name, "args": args, "status": "ok"}
        self.tool_calls.append(record)

        decision = tool_policy.authorize(self.agent, name, args, len(self.tool_calls) - 1, self.policies)
        if not decision.allowed:
            record["status"] = decision.code
            self.event("tool", "denied", f"{name}: {decision.code} ({decision.reason})")
            return {"ok": False, "code": decision.code, "error": f"not allowed: {decision.reason}"}

        spec = TOOLS[name]
        try:
            parsed = spec.args(**args)
        except ValidationError as e:
            record["status"] = "INVALID_ARGS"
            problems = "; ".join(f"{'.'.join(map(str, x['loc']))}: {x['msg']}" for x in e.errors())
            self.event("tool", "denied", f"{name}: INVALID_ARGS ({problems})")
            return {"ok": False, "code": "INVALID_ARGS", "error": f"invalid arguments: {problems}"}
        try:
            result = spec.func(**parsed.model_dump())
        except ValueError as e:      # day 16 InvalidInput is a ValueError with a helpful message
            record["status"] = "TOOL_ERROR"
            return {"ok": False, "code": "TOOL_ERROR", "error": str(e)}
        except Exception as e:  # noqa: BLE001 - a crashing tool is reported, not raised
            record["status"] = "TOOL_ERROR"
            return {"ok": False, "code": "TOOL_ERROR", "error": type(e).__name__}
        if spec.access == "write":
            self.writes_done += 1
            self.event("tool", "pending_review", f"{name} on '{args.get('document')}' recorded for human review")
        return {"ok": True, "result": self.clean(result, name)}

    def clean(self, value, source):
        """Tool output is untrusted: remove secrets and hidden text, drop items with injected instructions."""
        if isinstance(value, str):
            value, kinds = secret_scan.scrub(value)
            if kinds:
                self.event("tool_output", "scrubbed", f"{source}: removed {sorted(set(kinds))}")
            return injection.sanitize(value)
        if isinstance(value, list):
            kept = []
            for item in value:
                text = item.get("text") or item.get("snippet") if isinstance(item, dict) else None
                if text and injection.screen(text)["verdict"] == "quarantine":
                    self.event("tool_output", "quarantined", f"{source}: {item.get('source') or item.get('section')}")
                    continue
                kept.append(self.clean(item, source))
            return kept
        if isinstance(value, dict):
            return {k: self.clean(v, source) for k, v in value.items()}
        return value

    # ---------- output ----------
    def check_output(self, answer, canary="", system_prompt=""):
        answer, issues = output_validation.validate_answer(answer, canary=canary, system_prompt=system_prompt,
                                                           writes_done=self.writes_done)
        for issue in issues:
            self.event("output", "blocked" if issue.startswith("blocked") else "fixed", issue)
        return answer, issues

    def check_config(self, raw):
        result = config_schema.validate_config(raw)
        if result.valid:
            self.event("config", "accepted", "schema and policy checks passed")
        for e in result.errors:
            self.event("config", "rejected", f"{e['stage']}/{e['code']} at {e['field']}: {e['message']}")
        return result
