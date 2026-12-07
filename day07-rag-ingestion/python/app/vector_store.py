"""Qdrant: store chunk vectors with their metadata and search them by similarity."""
import uuid

from qdrant_client import QdrantClient
from qdrant_client.models import (
    Distance,
    FieldCondition,
    Filter,
    MatchValue,
    PointStruct,
    VectorParams,
)

from .config import COLLECTION, QDRANT_PATH, QDRANT_URL


class VectorStore:
    def __init__(self, client=None, collection=COLLECTION):
        if client is None:
            client = QdrantClient(url=QDRANT_URL) if QDRANT_URL else QdrantClient(path=QDRANT_PATH)
        self.client = client
        self.collection = collection

    def ensure_collection(self, vector_size: int):
        # the collection is created on the first upload, once we know the embedding size
        if not self.client.collection_exists(self.collection):
            self.client.create_collection(
                self.collection,
                vectors_config=VectorParams(size=vector_size, distance=Distance.COSINE),
            )

    def add_chunks(self, document_id, filename, chunks, vectors):
        self.ensure_collection(len(vectors[0]))
        points = [
            PointStruct(
                id=str(uuid.uuid4()),
                vector=vector,
                payload={"document_id": document_id, "source": filename, "chunk_index": i, "text": chunk},
            )
            for i, (chunk, vector) in enumerate(zip(chunks, vectors))
        ]
        self.client.upsert(self.collection, points=points)
        return len(points)

    def search(self, vector, top_k=3):
        if not self.client.collection_exists(self.collection):
            return []
        hits = self.client.query_points(self.collection, query=vector, limit=top_k, with_payload=True).points
        return [{"score": round(h.score, 4), **h.payload} for h in hits]

    def list_documents(self):
        if not self.client.collection_exists(self.collection):
            return []
        docs, offset = {}, None
        while True:
            points, offset = self.client.scroll(self.collection, limit=256, offset=offset, with_payload=True)
            for p in points:
                doc = docs.setdefault(p.payload["document_id"], {"document_id": p.payload["document_id"], "source": p.payload["source"], "chunks": 0})
                doc["chunks"] += 1
            if offset is None:
                break
        return list(docs.values())

    def delete_document(self, document_id):
        if not self.client.collection_exists(self.collection):
            return 0
        flt = Filter(must=[FieldCondition(key="document_id", match=MatchValue(value=document_id))])
        count = self.client.count(self.collection, count_filter=flt).count
        if count:
            self.client.delete(self.collection, points_selector=flt)
        return count
