from llm_client import client

stream = client.chat.completions.create(
    model="llama3.2",
    messages=[{"role": "user", "content": "Write a short haiku about tokens."}],
    stream=True,
)

for chunk in stream:
    print(chunk.choices[0].delta.content or "", end="", flush=True)
print()
