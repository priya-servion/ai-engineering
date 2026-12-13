# Day 11 - RAG hardening: chunking, metadata filters, no-answer, sources

RAG v1: the Day 9 pipeline made production-ready, on the same knowledge base
(Acme handbook PDF) with the Day 10 golden questions used for benchmarking.

```mermaid
flowchart TD
    Q[Question + optional category] --> F{Vector search<br/>with filter}
    F -- score >= threshold --> L[LLM: answer only from context, cite page + section]
    F -- nothing --> U{Vector search<br/>no filter}
    U -- score >= threshold --> L
    U -- nothing --> K{Keyword search<br/>BM25}
    K -- match --> L
    K -- nothing --> N[No-answer message]
    L -- "NO_ANSWER" --> N
    L -- LLM error --> P[Fallback: show best passages]
    L --> A[Answer + sources]
```

| File | What it does |
|---|---|
| `chunking_demo.py` | The lecture's demo: fixed-size, paragraph and recursive (with overlap) on a short mystery text, custom separators for Python code, and semantic chunking on the iPhone / revenue example |
| `knowledge_base.py` | Loads the PDF, splits it by section and adds metadata (`source`, `page`, `section`, `category`). Has 4 chunking strategies: **fixed-size**, **paragraph**, **recursive**, **semantic** |
| `benchmark.py` | Compares the strategies on the golden questions: chunk stats, facts cut in half, precision / recall / hit rate / MRR, with and without a metadata filter, and the relevance scores used to pick the no-answer threshold |
| `rag_v1.py` | RAG v1: metadata filter, relevance threshold, fallback chain (filtered, then unfiltered, then BM25 keyword search, then refusal), LLM failure fallback, sources on every answer |
| `api.py` | `POST /ask` with an optional `category` filter, returns `status`, `answer`, `retrieval` and `sources` |
| `demo.py` | Runs 7 questions covering each behaviour and saves `sample_outputs/demo_answers.md` |
| `BENCHMARK.md` | Benchmark notes and observations |

Response `status` values:
- `answered`: answer with sources
- `no_answer`: nothing relevant was found, or the LLM said the context doesn't answer the question
- `fallback`: the LLM failed, so the best passages are shown instead

## Run

```bash
python -m venv .venv
.venv\Scripts\activate             # Linux/Mac: source .venv/bin/activate
pip install -r requirements.txt
copy .env.example .env             # add GROQ_API_KEY (or LLM_PROVIDER=ollama)

python chunking_demo.py            # lecture examples, no LLM needed
python benchmark.py                # no LLM needed -> results/chunking_comparison.md
python demo.py                     # -> sample_outputs/demo_answers.md
fastapi dev api.py                 # http://127.0.0.1:8000/docs
```

Uses the PDF from `../day09-rag-pipeline/data/` and the golden questions from
`../day10-rag-evaluation/`, so keep the folders side by side.
After running `benchmark.py`, set `RELEVANCE_THRESHOLD` in `.env` to the suggested value from the report.
