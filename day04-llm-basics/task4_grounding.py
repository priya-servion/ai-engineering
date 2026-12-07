# Task 4 - hallucination vs grounded context. Acme and its policy are fictional.
from llm_client import ask

NO_CONTEXT = (
    "What is the refund window and the cancellation fee under the "
    "Acme Cloud Starter Plan policy?"
)

GROUNDED = """Answer using ONLY the context below. If the answer is not in the context,
reply exactly: "I don't know based on the provided context."

Context:
"Acme Cloud Starter Plan policy: Customers may request a full refund within
14 days of purchase. After 14 days, refunds are not available. Plans may be
cancelled at any time; there is no cancellation fee. Support is available by
email on weekdays."

Question: {question}"""

QUESTIONS = [
    "What is the refund window and the cancellation fee?",
    "Does the Starter Plan include phone support?",
    "Can I get a refund after 20 days?",
]

print("===== Step 1: no context")
print(ask(NO_CONTEXT, temperature=0).choices[0].message.content)

print("\n===== Step 2: grounded context")
for q in QUESTIONS:
    answer = ask(GROUNDED.format(question=q), temperature=0).choices[0].message.content
    print(f"\nQ: {q}\nA: {answer}")
