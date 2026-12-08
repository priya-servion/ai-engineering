"""Part 4 (optional) - the same search with Pinecone, a managed cloud vector DB.

Needs a free Pinecone account and PINECONE_API_KEY in the environment.
Only the sample sentences from data.py are uploaded - never company data.
"""
import os
import sys
import time

from sentence_transformers import SentenceTransformer

from data import documents, queries, texts

api_key = os.getenv("PINECONE_API_KEY")
if not api_key:
    sys.exit("PINECONE_API_KEY is not set - skipping the Pinecone demo.")

from pinecone import Pinecone, ServerlessSpec

INDEX_NAME = "day8-demo"

model = SentenceTransformer("all-MiniLM-L6-v2")
pc = Pinecone(api_key=api_key)

if INDEX_NAME not in pc.list_indexes().names():
    pc.create_index(
        name=INDEX_NAME,
        dimension=model.get_sentence_embedding_dimension(),  # 384
        metric="cosine",
        spec=ServerlessSpec(cloud="aws", region="us-east-1"),
    )

index = pc.Index(INDEX_NAME)

vectors = model.encode(texts).tolist()
index.upsert(vectors=[
    {"id": d["id"], "values": v, "metadata": {"text": d["text"], "topic": d["topic"]}}
    for d, v in zip(documents, vectors)
])

# Upserts take a few seconds to become searchable
while index.describe_index_stats().total_vector_count < len(documents):
    time.sleep(2)

for query in queries:
    result = index.query(vector=model.encode(query).tolist(), top_k=3, include_metadata=True)
    print(f"Query: {query}")
    for match in result.matches:
        print(f"  score={match.score:.3f}  [{match.id}] {match.metadata['text']}")
    print()
