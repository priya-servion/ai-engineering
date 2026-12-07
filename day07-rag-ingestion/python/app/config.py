import os

OLLAMA_URL = os.getenv("OLLAMA_URL", "http://localhost:11434")
EMBED_MODEL = os.getenv("EMBED_MODEL", "nomic-embed-text")
CHAT_MODEL = os.getenv("CHAT_MODEL", "llama3.2")

# If QDRANT_URL is set we use the Qdrant server (docker compose up -d).
# Otherwise qdrant-client runs in local mode and stores vectors in a folder.
QDRANT_URL = os.getenv("QDRANT_URL")
QDRANT_PATH = os.getenv("QDRANT_PATH", "qdrant_data")
COLLECTION = os.getenv("COLLECTION", "documents")

# same values as the llama.cpp reference article
CHUNK_SIZE = 1000
CHUNK_OVERLAP = 200
TOP_K = 3
