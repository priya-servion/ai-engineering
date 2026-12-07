# Task 1 - token counting.
# response.usage.prompt_tokens also counts the chat template Ollama wraps
# around our message, so I measure an empty message first and subtract it.
from llm_client import ask

ENGLISH = (
    "Our contact centre handles thousands of customer conversations every day "
    "across voice, chat and email. Agents need to understand the customer's "
    "problem quickly, find the right answer in the knowledge base and write a "
    "clear summary when the conversation ends. Large language models can help "
    "with each of these steps. They can summarise a long chat in a few bullet "
    "points, suggest a reply that matches our tone, and pull key details such "
    "as order numbers or dates out of free text. However, the model can also "
    "make mistakes, so agents should always review the suggestion before "
    "sending it to the customer, especially for billing or policy questions."
)

HINDI = (
    "हमारा कॉन्टैक्ट सेंटर हर दिन वॉइस, चैट और ईमेल के ज़रिए हज़ारों ग्राहकों से "
    "बातचीत करता है। एजेंटों को ग्राहक की समस्या जल्दी समझनी होती है, नॉलेज बेस में "
    "सही जवाब ढूंढना होता है और बातचीत खत्म होने पर एक साफ़ सारांश लिखना होता है। "
    "लार्ज लैंग्वेज मॉडल इन सभी कामों में मदद कर सकते हैं। वे लंबी चैट को कुछ "
    "बिंदुओं में सारांशित कर सकते हैं, हमारे लहजे से मेल खाता जवाब सुझा सकते हैं "
    "और ऑर्डर नंबर या तारीख जैसी ज़रूरी जानकारी निकाल सकते हैं। लेकिन मॉडल गलतियाँ "
    "भी कर सकता है, इसलिए एजेंटों को ग्राहक को भेजने से पहले सुझाव की जाँच "
    "हमेशा करनी चाहिए, खासकर बिलिंग या पॉलिसी से जुड़े सवालों में।"
)

CODE = '''def triage(ticket):
    if ticket["wait"] > 10:
        return "High"
    elif ticket["premium"]:
        return "Medium"
    return "Low"'''

SAMPLES = [
    ("A) Hello", "Hello"),
    ("B) English paragraph", ENGLISH),
    ("C) Same paragraph in Hindi", HINDI),
    ("D) Code snippet", CODE),
    ("E) Random string", "xq7Zk9LpV2"),
]

overhead = ask("", max_tokens=1).usage.prompt_tokens

print(f"(chat template overhead: {overhead} tokens, subtracted below)\n")
print(f"{'Sample':<28}{'Words':>7}{'Chars':>7}{'Tokens':>8}{'Tok/word':>10}")
for label, text in SAMPLES:
    tokens = ask(text, max_tokens=1).usage.prompt_tokens - overhead
    words = len(text.split())
    print(f"{label:<28}{words:>7}{len(text):>7}{tokens:>8}{tokens / words:>10.2f}")
