"""Part 2 - vector search with FAISS.

1. encode the documents with Sentence Transformers
2. store the vectors in a FAISS index
3. encode the query and ask FAISS for the k nearest vectors

Two indexes are built so both distance metrics from the reading can be compared:
  IndexFlatL2  -> Euclidean distance (smaller = closer)
  IndexFlatIP  -> inner product on normalised vectors = cosine similarity (bigger = closer)
"""
import faiss
from sentence_transformers import SentenceTransformer

from data import documents, queries, texts

TOP_K = 3

model = SentenceTransformer("all-MiniLM-L6-v2")

doc_vectors = model.encode(texts, normalize_embeddings=True).astype("float32")
dim = doc_vectors.shape[1]

l2_index = faiss.IndexFlatL2(dim)
l2_index.add(doc_vectors)

cosine_index = faiss.IndexFlatIP(dim)
cosine_index.add(doc_vectors)

print(f"Stored {cosine_index.ntotal} vectors of size {dim}\n")


def search(index, query, k=TOP_K):
    query_vector = model.encode([query], normalize_embeddings=True).astype("float32")
    scores, ids = index.search(query_vector, k)
    return [(documents[i], float(score)) for i, score in zip(ids[0], scores[0])]


for query in queries:
    print(f"Query: {query}")
    for doc, score in search(cosine_index, query):
        print(f"  cosine={score:.3f}  {doc['text']}")
    best_doc, dist = search(l2_index, query, k=1)[0]
    print(f"  (L2 nearest: distance={dist:.3f}  {best_doc['id']})")
    print()

# The index can be saved to disk and loaded again later
faiss.write_index(cosine_index, "docs.faiss")
loaded = faiss.read_index("docs.faiss")
print("Saved docs.faiss, reloaded vectors:", loaded.ntotal)
