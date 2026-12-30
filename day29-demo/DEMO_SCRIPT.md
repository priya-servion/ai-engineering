# Demo script (8-10 minutes)

Two windows: the deck (`deck/demo_deck.html`, full screen with F) and the app (http://localhost:8000).
Press T on the first slide to start the timer; the top right shows time used against the plan.

Rules from the video: start from the customer's pain, show results not settings, don't show everything,
and make it a little dramatic: the first design appearing is the moment to build up to.

| Time | Slide / screen | Say | Do |
|---|---|---|---|
| 0:00 | 1 Title | "Every CXone project starts with the same week of work. I'll show you that week happening in one request, and every line of the result has a source you can check." | |
| 0:15 | 2 Problem | "Workshop notes come in as text. Someone reads the help pages, playbooks and old projects and writes the design by hand. It takes long, it depends on who writes it, and things like card data in recordings get missed until week three." | |
| 0:45 | 3 Solution | "The assistant does three things: a proposal with sources, follow-up questions in the same session, and a knowledge base you can extend. It drafts, a person decides." | |
| 1:00 | 4 Architecture | Left to right, one sentence per box (talk track: ARCHITECTURE_WALKTHROUGH.md). | |
| 2:00 | 5 Decisions | Two decisions: "the graph checks the model" and "every LLM step has a fallback". Name one challenge: personal data reached the LLM until testing caught it. | |
| 3:00 | 6 Demo | "A retail customer: 150 agents, calls and chat, Salesforce, card payments. Watch for the sources under each recommendation and the questions it asks back." | Switch to the app |
| 3:15 | App | "These are the notes from the workshop, as the customer wrote them." | Paste `demo/workshop_notes.txt`, customer "Retail demo", click **Generate proposal** |
| 3:30 | App (while it runs) | "It is reading the requirements, searching the CXone knowledge base and asking the delivery tools for a checklist at the same time." | |
| 3:45 | App result | "Each requirement is mapped to a CXone area. Callback: based on the queue callback guide, here is the source. Card payments: pause recording or secure IVR, from the compliance guide. And here is the delivery checklist from the MCP server, and the time it took." | Scroll: requirements, 2 recommendations with sources, checklist, the "done in N s" |
| 4:45 | App chat | "Now a question in the same session." | Ask `How should callbacks be routed?` |
| 5:05 | App chat | "And a follow-up the way people really ask it." | Ask `What happens if the customer doesn't answer it?`; point at "searched for:" |
| 5:25 | App chat | "Something our documents don't cover: it says so instead of guessing." | Ask `How much does a Salesforce enterprise licence cost per user?` |
| 5:40 | App upload | "The customer also wants outage calls. Our knowledge base has nothing on that yet." | Ask `How do we set up proactive outage notification calls with an outbound campaign?` (not covered) |
| 5:50 | App upload | "A knowledge owner uploads the playbook. No code change." | Upload `demo/outbound_playbook.md`, ask the same question again: answered, with the playbook as source |
| 6:00 | 7 Quality | "We tested it end to end: acceptance scenarios, negative and security cases, regression over all earlier work. Testing found 13 defects; the 5 critical and high ones are fixed, for example personal data reaching the LLM." Read 3 tiles, not all 8. | Back to the deck |
| 7:00 | 8 Contribution | "What I built and where to see it." One line per row, point at the evidence column. | |
| 8:00 | 9 Value | "Less searching, more deciding: a faster start, the same quality whoever writes it, fewer missed compliance points." Give your team's figure for a manual first draft if you have one. | |
| 9:00 | 10 Limits | "What it doesn't do yet: sample documents, no login, simple masking, one instance. Next: real documentation, SSO, tenant read tools." | |
| 9:30 | 11 Close | "The first CXone design in one request, with a source for every line. Questions?" | |

## If something goes wrong

| Problem | What to do |
|---|---|
| Proposal takes longer than 30 s | Keep talking through slide 6's "watch for" points; if it fails, say "this is why there are fallbacks" and open `day27-capstone/results/demo_retail_voice_chat.md` or the screenshots in `screenshots/` |
| Status "partial" with a warning | Read the warning out: it is the reliability layer working (LLM or MCP fallback). Carry on |
| Groq rate limit / no network | Restart with `LLM_MODE=offline` (rule-based steps, same flow) or show the screenshots in `screenshots/` (taken in the rehearsal) |
| Upload answer doesn't change | The question was already covered (preflight warns about this); skip to the quality slide |
| A question you can't answer | "Good question, I'll check and come back to you": write it down |

Don't debug in front of the audience. Don't open config files or code during the demo; the architecture
slide is enough.
