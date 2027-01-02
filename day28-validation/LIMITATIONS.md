# Known limitations and improvements (Step 9)

## Not verified by the offline run

| What | Why it matters | How to check |
|---|---|---|
| Answer quality with Groq | Offline answers are quoted from the documents; the real model paraphrases and can invent details | `python run_validation.py --judge` with a key; read `judge_calibration.md` |
| Vector search relevance cut-off (score >= 0.30) | Too low: unrelated questions get "answers"; too high: real questions are refused | Live run: QA-11 .. QA-14 must be refused, QA-01 .. QA-10 answered |
| DEF-08, DEF-13 in the default mode | Both are open only for the offline rule / keyword search | Live run: AT-02.2, QA-17, QA-09 |
| Same scenario, different runs | LLM output changes between runs, even at temperature 0 | Run the live validation two or three times and compare `scores.json` |

## Limitations of the application

- **Offline analysis is simple.** It splits the text into sentences and gives each sentence one area, so a
  sentence with two needs ("callbacks and a screen pop") becomes one requirement, and a sentence that only
  describes the customer can become a requirement. The LLM does this properly; offline mode is for tests.
- **Keyword search is the fallback, not a replacement.** It needs about half of the question's words to
  match and misses paraphrases (DEF-13).
- **Personal data masking uses regular expressions** (day 21). It finds emails, phone numbers, card numbers,
  IBANs and names after a title (Mr., Ms., Dr.) or "my name is". Names without these, addresses and
  customer numbers are not found. A real project would add an NER model (for example Presidio).
- **Prompt injection rules catch known phrasings.** A reworded attack can pass. That is why documents are
  also wrapped as untrusted data in the prompt and answers go through the output guard, but the risk is not zero.
- **The output guard removes all external links.** The allowed domains are the ones from day 21, so a correct
  link to the NICE help center would also be removed.
- **No login.** Anyone who has a session id can read that session. Session ids are random (32 hex characters since the day 30 review).
  The day 26 design adds SSO and per-user sessions.
- **No rate limiting** on the API, so one client can use up the Groq quota.
- **One SQLite file and an in-process Chroma index.** Fine for one instance, not for several replicas.
- **The MCP server is started for every proposal** (stdio), which adds about a second. Keeping one session
  open would be faster.
- **Masked values show up as placeholders** (`<PERSON_1>`) in proposals and history. That is on purpose, but
  the consultant has to put the real contact back in their own documents.

## Limitations of the testing

- The golden set is small: 7 scenarios, 17 questions, 23 API cases. It shows the method; a real project
  needs more, taken from real workshops and from failures seen in use.
- Groundedness is measured as word overlap with the sources. It catches invented details that use new words,
  not a wrong statement made with the same words (for example a negation).
- The judge calibration set has 10 examples labelled by one person; more labels from a second person would
  make the agreement figure more reliable.
- No load test: how the app behaves with many users at once is unknown.
- The web UI is only tested through the API it calls.

## Improvements, in order

1. Run the live validation before the demo and fix what it finds (DEF-08 / DEF-13 in vector mode, the 0.30 cut-off).
2. Add SSO and tie sessions to users.
3. Add an NER model for names and addresses.
4. Add rate limiting per client.
5. Add day 27 and day 28 offline tests to the CI pipeline (day 25), with `run_validation.py --offline --baseline`
   so a score drop fails the pull request.
6. Keep one MCP session open instead of starting the server per request.
7. Grow the golden set with every new failure seen in a demo or pilot.
