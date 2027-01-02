"""Step 2: the RAG knowledge base - ingest, index, search, and manage documents (upload / list / delete).

Two indexes over the same chunks:
  vector   Chroma + all-MiniLM-L6-v2 embeddings (same model as days 9 and 20), the default
  keyword  word overlap with a section-title bonus (like days 16 / 18), no extra libraries

If the vector index can't be loaded or a vector search fails, the keyword index answers instead and the
response says so (Step 8: retrieval failure). Uploaded documents are screened for prompt injection
(day 21) before they are indexed, and personal data in them is masked."""
import hashlib
import io
import logging
import math
import re
from pathlib import Path

from security import injection

from app import db
from app.guard import mask_document

log = logging.getLogger("knowledge")

EMBED_MODEL = "sentence-transformers/all-MiniLM-L6-v2"
MAX_UPLOAD_BYTES = 5 * 1024 * 1024
ALLOWED = {".md", ".txt", ".pdf"}
MAX_CHUNK_CHARS = 1200
VECTOR_MIN_SCORE = 0.30          # relevance score below this counts as "not found"
KEYWORD_MIN_SHARE = 0.5          # share of the distinct query words that must match: at least 2, at most 3
KEYWORD_MAX_NEEDED = 3
STOPWORDS = {"a", "an", "the", "of", "and", "or", "to", "in", "on", "for", "is", "are", "we", "our", "it", "be",
             "with", "that", "this", "how", "what", "do", "i", "should", "can", "need", "use", "when", "which",
             "who", "why", "does", "they", "them", "their", "there", "you", "your", "us", "my", "at", "by", "from",
             "as", "if", "into", "about", "would", "will", "want", "have", "has", "not", "no", "so", "any", "all"}
SAMPLE_NOTE = re.compile(r"^_Sample training content.*_$", re.MULTILINE)


class UploadRejected(ValueError):
    """The file can't be indexed; the message says why."""


def stem(word):
    """Very light stemming so 'callbacks' finds 'callback' and 'routed' finds 'routing'."""
    for suffix in ("ing", "ed", "es", "s"):
        if len(word) > len(suffix) + 3 and word.endswith(suffix):
            return word[: -len(suffix)]
    return word


def words(text):
    return [stem(w) for w in re.findall(r"[a-z0-9]+(?:-[a-z0-9]+)*", text.lower()) if w not in STOPWORDS and len(w) > 1]


# ---------- ingestion ----------
def extract_text(filename, data):
    suffix = Path(filename).suffix.lower()
    if suffix not in ALLOWED:
        raise UploadRejected(f"'{suffix or filename}' is not supported; upload .md, .txt or .pdf")
    if len(data) > MAX_UPLOAD_BYTES:
        raise UploadRejected(f"file is larger than {MAX_UPLOAD_BYTES // (1024 * 1024)} MB")
    if suffix == ".pdf":
        from pypdf import PdfReader
        try:
            text = "\n\n".join(page.extract_text() or "" for page in PdfReader(io.BytesIO(data)).pages)
        except Exception as e:  # noqa: BLE001 - any parser error means the file is unusable
            raise UploadRejected(f"could not read the PDF ({type(e).__name__})") from None
    else:
        try:
            text = data.decode("utf-8")
        except UnicodeDecodeError:
            raise UploadRejected("the file is not UTF-8 text") from None
    if len(words(text)) < 20:
        raise UploadRejected("the file has almost no text (scanned PDF? it would need OCR)")
    return text


def split_into_chunks(text, filename):
    """One chunk per '## ' section (long sections split by paragraph); plain text by paragraphs."""
    text = SAMPLE_NOTE.sub("", injection.sanitize(text))
    name = Path(filename).stem
    parts = re.split(r"^## ", text, flags=re.MULTILINE)
    sections = []
    if len(parts) > 1:
        for part in parts[1:]:
            title, _, body = part.partition("\n")
            sections.append((title.strip(), body))
    else:
        sections.append(("", text))

    chunks = []
    for title, body in sections:
        paragraphs = [" ".join(p.split()) for p in re.split(r"\n\s*\n", body) if p.strip() and not p.startswith("# ")]
        current = ""
        for p in paragraphs:
            if current and len(current) + len(p) > MAX_CHUNK_CHARS:
                chunks.append((title, current))
                current = ""
            current = f"{current} {p}".strip()
        if current:
            chunks.append((title, current))
    return [{"id": f"{name}-{i}-{hashlib.sha1(t.encode()).hexdigest()[:6]}",
             "source": f"{name}#{title}" if title else name, "section": title, "text": t}
            for i, (title, t) in enumerate(chunks)]


# ---------- indexes ----------
class KeywordIndex:
    def search(self, query, k):
        q = set(words(query))
        if not q:
            return []
        rows = [(r, words(r["text"]), set(words(r["section"]))) for r in db.all_chunks()]
        df = {w: sum(1 for _, body, title in rows if w in body or w in title) for w in q}
        n = max(1, len(rows))
        scored = []
        for r, body, title in rows:
            matched = {w for w in q if w in body or w in title}
            if not matched:
                continue
            score = sum((1 + math.log(1 + body.count(w))) * math.log(1 + n / (1 + df[w])) for w in matched)
            score += 1.5 * len(q & title)
            scored.append((score, len(matched), r))
        scored.sort(key=lambda x: x[0], reverse=True)
        needed = 1 if len(q) == 1 else min(KEYWORD_MAX_NEEDED, max(2, math.ceil(KEYWORD_MIN_SHARE * len(q))))
        return [{"chunk_id": r["id"], "source": r["source"], "text": r["text"], "score": round(s, 2),
                 "relevant": m >= needed} for s, m, r in scored[:k]]


class VectorIndex:
    def __init__(self, chroma_dir):
        from langchain_chroma import Chroma
        from langchain_huggingface import HuggingFaceEmbeddings
        self.store = Chroma(collection_name="cxone_kb", persist_directory=str(chroma_dir),
                            embedding_function=HuggingFaceEmbeddings(model_name=EMBED_MODEL),
                            collection_metadata={"hnsw:space": "cosine"})

    def add(self, doc_id, chunks):
        self.store.add_texts([c["text"] for c in chunks], ids=[c["id"] for c in chunks],
                             metadatas=[{"document_id": doc_id, "source": c["source"], "chunk_id": c["id"]}
                                        for c in chunks])

    def delete(self, ids):
        if ids:
            self.store.delete(ids=ids)

    def count(self):
        return len(self.store.get(include=[])["ids"])

    def search(self, query, k):
        results = self.store.similarity_search_with_relevance_scores(query, k=k)
        return [{"chunk_id": doc.id or doc.metadata.get("chunk_id"), "source": doc.metadata.get("source", "?"),
                 "text": doc.page_content, "score": round(score, 3), "relevant": score >= VECTOR_MIN_SCORE} for doc, score in results]


class KnowledgeBase:
    def __init__(self, settings):
        self.settings = settings
        self.keyword = KeywordIndex()
        self.vector = None
        self.startup_warning = ""
        if settings.retriever == "vector":
            try:
                self.vector = VectorIndex(settings.chroma_dir)
            except Exception as e:  # noqa: BLE001 - no vector index is a degraded mode, not a crash
                self.startup_warning = f"vector index unavailable ({type(e).__name__}), keyword search is used"
                log.warning(self.startup_warning)

    @property
    def mode(self):
        return "vector" if self.vector else "keyword"

    def load_builtin(self):
        """Index knowledge/cxone/*.md once (skips files whose content is already indexed)."""
        added = 0
        indexed = {d["filename"]: d["document_id"] for d in db.documents() if d["origin"] == "builtin"}
        on_disk = {p.name for p in self.settings.knowledge_dir.glob("*.md")}
        for name in set(indexed) - on_disk:          # the file was removed: so is its content
            self.delete_document(indexed[name])
        for path in sorted(self.settings.knowledge_dir.glob("*.md")):
            data = path.read_bytes()
            if db.document_by_hash(hashlib.sha256(data).hexdigest()):
                continue
            if path.name in indexed:          # the file was edited: replace the old version
                self.delete_document(indexed[path.name])
            self._index(path.name, data, "builtin")
            added += 1
        if self.vector and added == 0 and self.vector.count() == 0 and db.all_chunks():
            # the database survived but the Chroma folder was deleted: rebuild the vector index
            for doc in db.documents():
                rows = [c for c in db.all_chunks() if c["document_id"] == doc["document_id"]]
                self.vector.add(doc["document_id"], rows)
        return added

    def add_document(self, filename, data):
        """(document, notes). Raises UploadRejected."""
        filename = Path(filename).name
        sha = hashlib.sha256(data).hexdigest()
        existing = db.document_by_hash(sha)
        if existing:
            return existing, ["the same file is already indexed"]
        text = extract_text(filename, data)
        verdict = injection.screen(text)
        if verdict["verdict"] == "quarantine":
            raise UploadRejected(f"the document looks like a prompt injection attempt ({', '.join(verdict['rules'])})")
        doc, masked = self._index(filename, data, "upload", text)
        return doc, [f"personal data masked before indexing: {', '.join(masked)}"] if masked else []

    def _index(self, filename, data, origin, text=None):
        text = text if text is not None else extract_text(filename, data)
        text, masked = mask_document(text)
        chunks = split_into_chunks(text, filename)
        doc_id = db.new_id("doc")
        for c in chunks:
            c["id"] = f"{doc_id}-{c['id']}"
        db.add_document(doc_id, filename, origin, hashlib.sha256(data).hexdigest(), chunks)
        if self.vector:
            try:
                self.vector.add(doc_id, chunks)
            except Exception as e:  # noqa: BLE001 - keyword search still has the chunks
                log.warning("vector indexing failed for %s: %s", filename, e)
        return db.document(doc_id), masked

    def delete_document(self, doc_id):
        ids = db.chunk_ids(doc_id)
        if self.vector:
            self.vector.delete(ids)
        db.delete_document(doc_id)

    def search(self, query, k=3):
        """(hits, warnings). Hits: chunk_id, source, text, score, relevant."""
        if self.vector:
            try:
                return self.vector.search(query, k), []
            except Exception as e:  # noqa: BLE001 - fall back to the keyword index
                log.warning("vector search failed: %s", e)
                return self.keyword.search(query, k), [f"vector search failed ({type(e).__name__}), "
                                                       "keyword search used instead"]
        return self.keyword.search(query, k), [self.startup_warning] if self.startup_warning else []
