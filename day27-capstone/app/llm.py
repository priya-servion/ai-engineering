"""LLM calls with the day 23 reliability layer: timeout per call, retries with backoff (1s, 2s),
schema check of structured output. In offline mode there is no model; the workflow uses its
rule-based steps instead (the same code that is the fallback when the LLM fails)."""
from langchain_core.messages import AIMessage, HumanMessage, SystemMessage
from reliability.errors import InvalidResponse
from reliability.retry import RetryPolicy, call_with_retry

POLICY = RetryPolicy(max_attempts=3)


class LLM:
    def __init__(self, settings):
        self.settings = settings
        self.offline = settings.llm_mode == "offline"
        self._models = {}

    def _model(self, small):
        name = self.settings.small_model if small else self.settings.groq_model
        if name not in self._models:
            from langchain_groq import ChatGroq
            # max_retries=0: retries are ours (POLICY), otherwise every try would retry again inside the SDK
            self._models[name] = ChatGroq(model=name, temperature=0, timeout=self.settings.llm_timeout_s,
                                          max_retries=0)
        return self._models[name]

    def structured(self, op, schema, system, user, small=False):
        def call():
            return self._model(small).with_structured_output(schema).invoke([SystemMessage(system), HumanMessage(user)])

        def check(result):
            if not isinstance(result, schema):
                raise InvalidResponse(f"expected {schema.__name__}, got {type(result).__name__}")
        return call_with_retry(f"llm:{op}", call, POLICY, timeout=self.settings.llm_timeout_s, validate=check)

    def text(self, op, system, user, history=(), small=False):
        messages = [SystemMessage(system)]
        messages += [HumanMessage(m["content"]) if m["role"] == "user" else AIMessage(m["content"]) for m in history]
        messages.append(HumanMessage(user))

        def call():
            return self._model(small).invoke(messages).content

        def check(result):
            if not isinstance(result, str) or not result.strip():
                raise InvalidResponse("empty answer")
        return call_with_retry(f"llm:{op}", call, POLICY, timeout=self.settings.llm_timeout_s, validate=check)
