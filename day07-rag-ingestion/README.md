# Day 7 - RAG and document ingestion pipeline

A document ingestion pipeline and retrieval API backed by a vector database,
built twice: in **Python** (FastAPI) and in **C#** (ASP.NET Core minimal API).
Both use **Ollama** for embeddings (`nomic-embed-text`) and answers
(`llama3.2`), and **Qdrant** as the vector database, as in the C# reference article.

## How it works

**Ingestion** (before any question is asked):

```mermaid
flowchart LR
    D[Upload document<br/>.txt .md .pdf] --> T[Extract text]
    T --> C[Split into chunks<br/>1000 chars, 200 overlap]
    C --> E[Ollama<br/>nomic-embed-text]
    E --> Q[(Qdrant<br/>vector + metadata)]
```

**Retrieval and answer** (for each question):

```mermaid
flowchart LR
    U[Question] --> E[Embed question<br/>same embedding model]
    E --> S[(Qdrant<br/>similarity search)]
    S --> K[Top 3 chunks]
    K --> P[Prompt: context + question]
    P --> L[Ollama llama3.2]
    L --> A[Answer + sources]
```

Each stored chunk keeps its text and metadata next to the vector:

```
id:      3f2c...            vector: [0.021, -0.183, 0.442, ...]
payload: { document_id, source: "architecture.md", chunk_index: 0, text: "The application uses OpenID Connect..." }
```

## API endpoints (same in both versions)

| Method | Path | What it does |
|---|---|---|
| GET | `/health` | Health check |
| POST | `/documents` | Upload a file -> chunk -> embed -> store (ingestion) |
| GET | `/documents` | List stored documents and their chunk counts |
| DELETE | `/documents/{id}` | Remove a document's chunks from Qdrant |
| POST | `/search` | Retrieval only: most similar chunks with scores |
| POST | `/ask` | Full RAG: retrieve chunks, build prompt, generate answer |

`sample_docs/` has the sample text from the llama.cpp article plus two small
docs for the examples in the articles ("How does authentication work?",
"I cannot log in anymore").

## Setup (both versions)

```bash
ollama pull llama3.2
ollama pull nomic-embed-text
docker compose up -d        # Qdrant on http://localhost:6333 (dashboard: /dashboard)
```

## Python version

```bash
cd python
python -m venv .venv && source .venv/bin/activate    # Windows: .venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
python -m pytest -v                  # fake embeddings + in-memory Qdrant, nothing else needed

export QDRANT_URL=http://localhost:6333   # Windows: $env:QDRANT_URL="http://localhost:6333"
python ingest_folder.py              # ingest ../sample_docs
python ask.py                        # sample questions -> sample_outputs/answers.md
fastapi dev app/main.py              # API on http://localhost:8000/docs
```

Without `QDRANT_URL`, the Python version uses Qdrant's local mode and keeps the
vectors in `python/qdrant_data/`. Local mode allows only one process at a time,
so stop the API before running the scripts (or just use the Docker Qdrant).

Try the API:

```bash
curl -X POST localhost:8000/documents -F "file=@../sample_docs/account_help.md"
curl -X POST localhost:8000/search -H "Content-Type: application/json" -d '{"question": "I cannot log in anymore", "top_k": 2}'
curl -X POST localhost:8000/ask -H "Content-Type: application/json" -d '{"question": "How does authentication work?"}'
```

## C# version

Needs the .NET 8 SDK and the Docker Qdrant.

```bash
cd csharp/RagApi
dotnet run                           # API on http://localhost:5000
```

Then use `RagApi.http` (VS Code REST Client or Visual Studio) or the same curl
commands with port 5000. The C# version reads `.txt` and `.md` files; the
Python one also reads PDFs. Settings are in `appsettings.json`.

## Python vs the llama.cpp article

The Python version follows the article's steps (load .txt/.pdf, split with
`RecursiveCharacterTextSplitter` 1000/200, embed, store, top 3, same prompt
template, answer + source documents + time taken) with two swaps so it
matches the C# setup and runs on Ollama: Ollama embeddings instead of
`all-MiniLM-L6-v2`, and Qdrant instead of Chroma.
