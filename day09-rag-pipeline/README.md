# Day 9 - RAG pipeline with source references

Question answering over a PDF where every answer comes with the chunks and
page numbers it was based on ("source-aware" / explainable RAG).

```mermaid
flowchart LR
    P[PDF] --> L[PyPDFLoader] --> S[Split 500 / 100] --> E[MiniLM embeddings] --> C[(Chroma)]
    Q[Question] --> R[Retriever top 3] --> A[Context assembly<br/>chunk + page] --> G[LLM: answer only from context] --> O[Answer + sources]
    C --> R
```

| File | What it does |
|---|---|
| `source_aware_rag.py` | The video walkthrough, steps 1-8: load PDF, split, embed, Chroma, similarity search, build context + sources, prompt the LLM, print answer and sources |
| `rag_service.py` | Same pipeline as a class: `retrieve()` -> `build_context()` -> `ask()`. The prompt makes the model cite `[Chunk n, page p]` and say "I don't know" when the answer is not in the documents |
| `api.py` | FastAPI endpoints (below) |
| `save_samples.py` | Runs 6 questions and writes `sample_outputs/retrieved_context.md` and `sample_outputs/qa_examples.md` |
| `data/acme_employee_handbook.pdf` | Sample 3-page handbook (fictional company) |

## Endpoints

| Method | Path | Purpose |
|---|---|---|
| GET | `/health` | Indexed files and chunk count |
| POST | `/retrieve` | Retriever + context assembly only, shows what the LLM will see |
| POST | `/ask` | Full RAG: grounded answer + `sources` (chunk, file, page, relevance score, text) |
| POST | `/documents` | Upload another PDF to index |

Example:

```bash
curl -X POST http://127.0.0.1:8000/ask -H "Content-Type: application/json" \
     -d '{"question": "How many days of annual leave do employees get?"}'
```

## Run

```bash
python -m venv .venv
.venv\Scripts\activate             # Linux/Mac: source .venv/bin/activate
pip install -r requirements.txt
copy .env.example .env             # then put your GROQ_API_KEY in .env

python source_aware_rag.py         # the video version in the terminal
python save_samples.py             # writes sample_outputs/
fastapi dev api.py                 # API + Swagger UI at http://127.0.0.1:8000/docs
```

- LLM: Groq `llama-3.3-70b-versatile`, as in the video (free key from console.groq.com).
  To use a local model instead, set `LLM_PROVIDER=ollama` in `.env`.
- The embedding model (~90 MB) downloads from Hugging Face on the first run.
- Only use sample or public documents. Groq is an external service.
- `source_aware_rag.py` prints the page number from PyPDFLoader as-is (0-based, as in
  the video). The API returns real page numbers (1-based).
