# Task 2 - temperature comparison (helper taken from the connection guide).
from llm_client import client


def ask(prompt, temperature):
    r = client.chat.completions.create(
        model="llama3.2",
        messages=[{"role": "user", "content": prompt}],
        temperature=temperature,
        max_tokens=60,
    )
    return r.choices[0].message.content


PROMPTS = {
    "A": "Write a one-sentence tagline for a new customer-service app.",
    "B": "What is the capital of Australia?",
}

for name, prompt in PROMPTS.items():
    print(f"\n===== Prompt {name}: {prompt}")
    for temp in (0, 1.0):
        print(f"--- temperature {temp} ---")
        answers = [ask(prompt, temp).strip() for _ in range(3)]
        for i, a in enumerate(answers, start=1):
            print(f"Run {i}: {a}")
        print("Identical?", "yes" if len(set(answers)) == 1 else "no")
