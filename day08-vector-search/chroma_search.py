"""Part 3 - the same search with Chroma, a vector database.

Unlike FAISS (just an index of numbers), Chroma also stores the text, ids and
metadata, persists to disk and supports metadata filters.
"""
import chromadb
from sentence_transformers import SentenceTransformer

from data import documents, queries, texts

model = SentenceTransformer("all-MiniLM-L6-v2")

client = chromadb.PersistentClient(path="chroma_db")
collection = client.get_or_create_collection(
    name="day8_docs",
    metadata={"hnsw:space": "cosine"},
)

collection.upsert(
    ids=[d["id"] for d in documents],
    documents=texts,
    metadatas=[{"topic": d["topic"]} for d in documents],
    embeddings=model.encode(texts).tolist(),
)
print("Documents in collection:", collection.count(), "\n")


def search(query, k=3, where=None):
    result = collection.query(
        query_embeddings=model.encode([query]).tolist(),
        n_results=k,
        where=where,
    )
    # Chroma returns a cosine *distance*, so similarity = 1 - distance
    return list(zip(result["ids"][0], result["documents"][0], result["distances"][0]))


for query in queries:
    print(f"Query: {query}")
    for doc_id, text, distance in search(query):
        print(f"  similarity={1 - distance:.3f}  [{doc_id}] {text}")
    print()

print("Query: apple  (filtered to topic = tech)")
for doc_id, text, distance in search("apple", k=2, where={"topic": "tech"}):
    print(f"  similarity={1 - distance:.3f}  [{doc_id}] {text}")
