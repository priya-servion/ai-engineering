# 6-7. Cost and latency

All numbers come from `estimate.py`, which writes down every assumption (token counts, prices,
speeds, usage). They are estimates for planning, not measurements: once the assistant runs, replace
the token counts and timings with the real ones from the Langfuse traces (day 19) and run it again.

```bash
python estimate.py --markdown
```

## Assumptions

| Assumption | Value | Basis |
|---|---|---|
| Large model | llama-3.3-70b-versatile, $0.59 in / $0.79 out per 1M tokens | Groq price list as of 2025; check before using |
| Small model | llama-3.1-8b-instant, $0.05 / $0.08 per 1M tokens | same |
| Speed | large: 250 output tokens/s, 0.4 s to first token; small: 600 tokens/s, 0.2 s | conservative for Groq |
| Tokens per step | analyst 2.5k in / 0.8k out; designer 7k / 2.2k; validator 5k / 0.3k; routing 0.9k / 0.08k | sizes of the day 18 prompts with ~8 references and a 10-requirement spec |
| Revisions | 30 % of designs need one more designer + validator pass | day 18 runs needed revisions occasionally |
| Retries | +5 % calls | day 23 |
| Chat answer | 3.5k in / 0.5k out, 20 % repeated questions served from the cache | day 9 prompt size |
| Usage | 40 consultants, 3 designs per week each, 15 chat questions per day each, 21 working days | launch size from REQUIREMENTS.md |

## Cost

Per design:

| Step | Model | Input tok | Output tok | Calls | Cost |
|---|---|---|---|---|---|
| Requirement Analyst | llama-3.3-70b-versatile | 2500 | 800 | 1.0 | $0.0021 |
| Supervisor routing (LLM, 2 of 5 rounds) | llama-3.1-8b-instant | 900 | 80 | 2.0 | $0.0001 |
| Solution Designer | llama-3.3-70b-versatile | 7000 | 2200 | 1.3 | $0.0076 |
| Validator (LLM check of citations) | llama-3.1-8b-instant | 5000 | 300 | 1.3 | $0.0004 |

About **$0.011 per design** including retries ($0.016 with the large model for every step), and
**$0.0026 per chat question**.

Per month:

| Item | Value |
|---|---|
| Designs | 520 |
| Chat questions | 12,600 (20% from the cache) |
| Tokens in / out | 47.9M / 7.6M |
| LLM cost (model routing + chat cache) | $31.60 |
| LLM cost without the chat cache | $38.11 |
| LLM cost, large model for everything | $34.26 |
| LLM cost, frontier-priced model for everything | $257.59 |

What this shows:

- **LLM tokens are not the main cost at this size.** Even at frontier-model prices it is a few hundred
  dollars a month. The cost that matters is the reviewer's time, so the money is better spent on
  quality (better retrieval, a stronger designer model) than on saving tokens.
- **Model routing pays off in speed and rate limits more than in money**: the small model answers in less than
  half the time and has its own rate limit.
- **Input tokens are 85 % of the volume**, mostly the references in the designer prompt. Fewer, better
  references (rerank, top 8 instead of 15) cut cost and latency together.
- The chat cache saves about 17 % of LLM cost, and the answer is instant.

Other costs, to be priced with the company's cloud calculator (sizing for launch):

| Item | Sizing |
|---|---|
| API + orchestrator containers | 2-3 instances, 1 vCPU / 2 GB each (they wait on the LLM, little CPU) |
| Ingestion / embedding job | 1 instance, 2 vCPU / 4 GB, runs nightly and on publish |
| Postgres + pgvector | 2 vCPU / 8 GB, ~20 GB (100k chunks of 384-dim embeddings is about 150 MB; the rest is designs, audit, checkpoints) |
| Redis | smallest managed tier, 1 GB |
| Object storage | uploads + exports, a few GB |
| Langfuse (self-hosted) or its cloud plan | 1-2 containers + its database |
| Rate limits | peak about 20 parallel runs x ~12k tokens in ~15 s: check the provider account's tokens-per-minute limit, not just the price |

## Latency

One design, first pass, p50:

| Step | Seconds |
|---|---|
| Requirement Analyst | 3.6s |
| Supervisor routing (2 LLM calls) | 0.7s |
| Solution Designer | 9.2s |
| Validator (LLM check) | 0.7s |
| gateway, auth, input checks, PII redaction | 0.1s |
| retrieval: embed query + vector search + rerank | 0.5s |
| CXone tenant read (MCP tools, 3 calls) | 1.5s |
| validation rules, schema check, save | 0.2s |

Sequential: **16.5 s**. With the optimisations below: **10.5 s**. One revision adds 9.9 s. The p95 target
(90 s) leaves room for two revisions and retries (1 + 2 + 4 s backoff on a rate limit).

### Bottlenecks

1. **Designer output tokens** (9 of 16.5 s): output is generated one token at a time; 2,200 tokens at
   250 tokens/s is 9 s, whatever the hardware does with the input.
2. **Revisions**: each one repeats the designer and validator, about 10 s.
3. **Sequential steps**: retrieval and the tenant read don't depend on each other but would run one
   after the other.
4. **CXone API calls**: network to the customer's tenant, and their own rate limits.
5. **Tail latency**: retries with backoff after a 429 or timeout; a slow provider.
6. **Cold starts**: loading the embedding model when a container starts.

### Optimisations

| Optimisation | Effect | Cost |
|---|---|---|
| Rule-based supervisor where only one move is allowed (day 18) | -0.7 s, fewer calls | none |
| Retrieval and tenant read in parallel (LangGraph fan-out) | -0.5 s | none |
| Small model for the analyst (structured extraction) | -2.1 s | check quality on the golden set |
| Cap designer output (summary + config items; details on demand) | -2.8 s | less detail in the first draft |
| Stream progress over SSE | feels faster; the user sees requirements after 4 s | none |
| Cache tenant snapshot (15 min) and retrieval results | repeat runs skip 2 s | stale data within 15 min |
| Validator rules first, LLM only for the citation check | fewer revisions | none |
| Keep containers warm, load the embedding model at startup | no cold start | memory |
| Async runs + notification | the user doesn't wait at all for long runs | more moving parts |

Chat path: retrieval 0.5 s + one large-model answer of 500 tokens (2.4 s) + overhead: about 3 s p50,
well under the 8 s p95 target.
