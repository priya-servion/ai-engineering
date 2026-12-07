"""Chat history compression.

Same idea as Semantic Kernel's ChatHistorySummarizationReducer in the video:
once the history passes `threshold_count` messages, older messages are folded
into a running summary and only about `target_count` recent ones are kept.
If the summary call fails we fall back to pruning (just dropping old messages).
"""

SUMMARY_PROMPT = """Summarise this conversation between a travel assistant and a user
in at most 120 words. Keep: destinations discussed, the user's preferences,
budget, dates, decisions made and open questions. Drop small talk.

{previous}Conversation:
{conversation}"""


class ChatHistoryReducer:
    def __init__(self, llm, target_count=6, threshold_count=15):
        self.llm = llm
        self.target_count = target_count
        self.threshold_count = threshold_count
        self.messages = []
        self.summary = ""
        self.reductions = 0

    def add(self, message):
        self.messages.append(message)

    def needs_reduction(self):
        return len(self.messages) > self.threshold_count

    def reduce(self):
        """Returns how many messages were removed (0 if nothing happened)."""
        if not self.needs_reduction():
            return 0
        cut = len(self.messages) - self.target_count
        # Never start the kept part on a tool result or mid tool-call:
        # move the cut forward to the next user message.
        while cut < len(self.messages) and self.messages[cut]["role"] != "user":
            cut += 1
        old, keep = self.messages[:cut], self.messages[cut:]
        if not old:
            return 0

        conversation = "\n".join(
            f"{m['role']}: {m['content']}" for m in old if m["role"] in ("user", "assistant") and m.get("content")
        )
        previous = f"Summary so far:\n{self.summary}\n\n" if self.summary else ""
        try:
            reply, _ = self.llm.complete(
                [{"role": "user", "content": SUMMARY_PROMPT.format(previous=previous, conversation=conversation)}],
                temperature=0,
            )
            self.summary = reply["content"].strip()
        except Exception:
            pass  # pruning fallback: old messages are dropped, summary stays as it was

        self.messages = keep
        self.reductions += 1
        return len(old)
