# Day 8 notes - search types and vector databases

## Lexical vs semantic vs vector search

| | Lexical (keyword) | Semantic (context) | Vector (similarity) |
|---|---|---|---|
| Matches on | Exact words (BM25 / TF-IDF, Boolean AND/OR/NOT) | Meaning and intent of the query | Distance between embeddings |
| "affordable laptops" finds "budget-friendly notebooks"? | No | Yes | Yes |
| Speed / cost | Fastest, cheap | Slower, needs NLP models | Fast with ANN indexes, needs a vector DB |
| Typical tools | Elasticsearch, OpenSearch, Solr | BERT, Sentence Transformers, knowledge graphs | FAISS, Chroma, Pinecone, Milvus, pgvector |
| Good for | Product codes, names, exact phrases | Support portals, chatbots, knowledge bases | Recommendations, image search, fraud, cross-language |

- **Semantic search is the goal** (understand what the user meant).
  **Vector search is a tool** often used to get there. You can have vector
  search without real understanding, and semantic search built on NLP
  pipelines instead of embeddings.
- **Hybrid search** runs keyword and vector search together and merges the
  lists, usually with **Reciprocal Rank Fusion**: `score = sum(1 / (60 + rank))`.
  This is what `lexical_vs_vector.py` does. Optionally, a re-ranker runs
  on the top results afterwards.

## How vector search works (3 steps)

1. **Represent**: an embedding model turns text (or images, audio) into a vector.
   Similar meaning means nearby vectors.
2. **Compare**: use cosine similarity (angle between vectors) or Euclidean (L2) distance.
3. **Retrieve**: return the top-k closest vectors.

Cosine similarity = `dot(a, b) / (|a| * |b|)`. On normalised vectors it equals the
dot product, which is why `faiss_search.py` uses `IndexFlatIP` with
`normalize_embeddings=True`.

The from-scratch tutorial uses 2D toy vectors so they can be plotted. Real models
like `all-MiniLM-L6-v2` give 384 dimensions.

**Apple example:** "I ate an apple" and "Apple released a new iPhone" both contain
"apple", but the embeddings place the first near fruit sentences and the second
near tech sentences. Keyword search can't tell them apart.

## FAISS vs Chroma vs Pinecone

| | FAISS | Chroma | Pinecone |
|---|---|---|---|
| What it is | Library (from Meta) for similarity search | Open-source vector database | Managed cloud vector database |
| Runs | In your Python process | Embedded / local server | Hosted service (API key) |
| Stores text + metadata | No, only vectors (you keep an id to doc mapping) | Yes | Yes |
| Persistence | `write_index` / `read_index` | Automatic (`PersistentClient`) | Managed |
| Filtering | No | Yes (`where={...}`) | Yes |
| Use when | Fast local search, research, large in-memory sets | Prototypes, local RAG apps | Production scale without running infra |

For large datasets, exact search (Flat indexes) is replaced by **approximate
nearest neighbour** (ANN) indexes like **HNSW** or **IVF**. Chroma uses HNSW
internally.

## Link to RAG (Day 7)

Retrieval in RAG is exactly this vector search: embed the question, fetch the
closest chunks, and pass them to the LLM as context.
