# Day 8 - Vector embeddings, semantic search, FAISS / Chroma / Pinecone

Hands-on for Day 8: turning text into vectors and searching by meaning
instead of exact words.

| File | What it does |
|---|---|
| `from_scratch/vector_search.py` | The step-by-step tutorial: toy 2D word embeddings, sentence vectors, cosine similarity, top-k search and the plot |
| `embeddings_demo.py` | Sentence Transformers (`all-MiniLM-L6-v2`) - 384-number embeddings, similarity matrix, the "Apple" fruit vs company example |
| `faiss_search.py` | Vector search with FAISS - `IndexFlatL2` (Euclidean) and `IndexFlatIP` (cosine), save / load the index |
| `chroma_search.py` | Same search with Chroma - stored text + metadata, persisted to `chroma_db/`, metadata filter |
| `pinecone_search.py` | Optional - same search on Pinecone (needs `PINECONE_API_KEY`) |
| `lexical_vs_vector.py` | Keyword search vs vector search vs hybrid (Reciprocal Rank Fusion) on the same queries |
| `data.py` | 10 sample documents and the test queries (examples taken from the reading material) |
| `NOTES.md` | My notes: lexical vs semantic vs vector vs hybrid search, and FAISS vs Chroma vs Pinecone |

## Run

```bash
python3 -m venv .venv
source .venv/bin/activate          # Windows: .venv\Scripts\activate
python -m pip install -r requirements.txt

cd from_scratch && python vector_search.py && cd ..
python embeddings_demo.py
python faiss_search.py
python chroma_search.py
python lexical_vs_vector.py
python pinecone_search.py          # optional
```

The first run downloads the `all-MiniLM-L6-v2` model (~90 MB) from Hugging Face.

Expected output of the from-scratch tutorial:

```
Query: Machine learning technology
Top results:
Score: 1.000, Document: Machine learning is powerful
Score: 0.999, Document: Deep learning transforms technology
Score: 0.997, Document: Artificial intelligence advances rapidly
```

## How it works

```mermaid
flowchart LR
    D[Documents] --> E[Embedding model] --> V[(Vector index / DB)]
    Q[Query] --> E2[Same embedding model] --> S{Nearest vectors<br/>cosine / L2}
    V --> S --> R[Top-k results]
```
