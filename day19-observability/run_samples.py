"""Runs the day 18 workflow with tracing on, for a set of scenarios including failures.

    python run_samples.py                    # all scenarios
    python run_samples.py happy_path timeout # only some

Each run = one Langfuse trace (tagged with the scenario name) + one file in logs/.
Then run analyze_logs.py for the latency / token / failure report.
"""
import sys
import time
from pathlib import Path

from orchestrator import run
from tracing import LANGFUSE_ON

OUT = Path(__file__).resolve().parent / "sample_outputs"

HR = ("We need an internal HR assistant that answers employee questions from 200 policy PDFs. It must run on-prem "
      "because the documents include salary bands, and every answer must show which policy it comes from. "
      "Pilot with 50 employees in 6 weeks.")
SUPPORT = ("Build an agent for our support team that reads a ticket, looks up the order and drafts a reply email. "
           "A human must approve every email before it is sent. Tickets come in English and German.")

SCENARIOS = {
    # name: (what it shows, request, simulate, stage timeout)
    "happy_path": ("normal run, baseline for latency and tokens", HR, None, None),
    "second_request": ("another normal run, to compare token use between requests", SUPPORT, None, None),
    "vague": ("short run that stops after the analysis", "We want to use AI to improve our business.", None, None),
    "timeout": ("design stage hangs: 2 timeouts (ERROR spans) then the fallback (WARNING span)",
                HR, {"solution_designer": "timeout"}, 5),
    "llm_error": ("analyst LLM call fails twice, rule-based fallback", HR, {"requirement_analyst": "error"}, None),
    "tool_error": ("the retrieval tool fails twice, the design continues without references",
                   HR, {"knowledge_retriever": "error"}, None),
    "silent_failure": ("no exception at all: the retriever uses a wrong document filter (like the video). "
                       "Only the low retrieval_coverage score and the retriever spans show it",
                       HR, {"knowledge_retriever": "wrong_filter"}, None),
}


def main():
    names = sys.argv[1:] or list(SCENARIOS)
    OUT.mkdir(exist_ok=True)
    if not LANGFUSE_ON:
        print("Langfuse keys not set: runs are only logged locally (logs/). See OBSERVABILITY.md for the setup.\n")

    rows = []
    for name in names:
        what, request, simulate, stage_timeout = SCENARIOS[name]
        print(f"\n===== {name}: {what} =====")
        result = run(request, simulate=simulate, stage_timeout_s=stage_timeout, run_name=name,
                     tags=["day19", name])
        info = result["trace_info"]
        (OUT / f"{name}.md").write_text(f"_Scenario: {what}_\n\nLangfuse trace: {info['trace_url'] or '-'}\n\n"
                                        + result["report"], encoding="utf-8")
        rows.append(f"| {name} | {result['status']} | {result.get('llm_calls', 0)} | "
                    f"{len(result.get('errors', []))} | {len(result.get('fallbacks', []))} | "
                    f"{info['trace_url'] or '-'} |")
        time.sleep(3)  # free Groq tier

    lines = ["# Sample traces", "",
             "| Scenario | Status | LLM calls | Errors | Fallbacks | Langfuse trace |",
             "|---|---|---|---|---|---|", *rows, "",
             "Local logs: `logs/`. Latency / token / failure analysis: `python analyze_logs.py`."]
    (OUT / "traces.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    print("\n" + "\n".join(lines))


if __name__ == "__main__":
    main()
