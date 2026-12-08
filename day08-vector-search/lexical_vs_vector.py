"""Lexical vs vector vs hybrid search on the same documents.

- lexical: counts query words that appear in the document (exact match only)
- vector : cosine similarity of Sentence Transformer embeddings
- hybrid : merges both rankings with Reciprocal Rank Fusion (RRF)
"""
import re

import numpy as np
from sentence_transformers import SentenceTransformer

from data import documents, queries, texts

STOPWORDS = {"a", "an", "the", "of", "and", "my", "i", "do", "how", "to", "for", "with", "is"}


def words(text):
    return {w for w in re.findall(r"\w+", text.lower()) if w not in STOPWORDS}


def lexical_search(query, k=3):
    q = words(query)
    scored = [(i, len(q & words(t))) for i, t in enumerate(texts)]
    scored = [s for s in scored if s[1] > 0]
    scored.sort(key=lambda s: s[1], reverse=True)
    return scored[:k]


model = SentenceTransformer("all-MiniLM-L6-v2")
doc_vectors = model.encode(texts, normalize_embeddings=True)


def vector_search(query, k=3):
    q = model.encode(query, normalize_embeddings=True)
    sims = doc_vectors @ q
    top = np.argsort(sims)[::-1][:k]
    return [(int(i), float(sims[i])) for i in top]


def hybrid_search(query, k=3, rrf_k=60):
    # RRF: score = sum of 1 / (rrf_k + rank) over each result list
    scores = {}
    for results in (lexical_search(query, k=10), vector_search(query, k=10)):
        for rank, (i, _) in enumerate(results, start=1):
            scores[i] = scores.get(i, 0) + 1 / (rrf_k + rank)
    return sorted(scores.items(), key=lambda s: s[1], reverse=True)[:k]


def show(name, results, fmt):
    if not results:
        print(f"  {name:8} (no results)")
        return
    for n, (i, score) in enumerate(results):
        label = name if n == 0 else ""
        print(f"  {label:8} {fmt.format(score)}  {documents[i]['text']}")


for query in queries + ["apple"]:
    print(f"Query: {query}")
    show("lexical", lexical_search(query), "matches={}")
    show("vector", vector_search(query), "cos={:.3f}")
    show("hybrid", hybrid_search(query), "rrf={:.4f}")
    print()
