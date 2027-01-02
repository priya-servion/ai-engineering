"""Step 7: sessions, chat history, proposals and the document registry in SQLite.

Like in the video, the chat history lives in our own table, not in the agent's memory: the API decides
what history the agent sees, and it survives a restart. The text of every chunk is stored here too, so
the keyword search works even when the vector index is not available."""
import json
import sqlite3
import threading
import uuid
from contextlib import contextmanager
from datetime import datetime, timezone

_lock = threading.Lock()
_path = None

SCHEMA = """
CREATE TABLE IF NOT EXISTS sessions (
    id TEXT PRIMARY KEY, title TEXT, created_at TEXT);
CREATE TABLE IF NOT EXISTS messages (
    id INTEGER PRIMARY KEY AUTOINCREMENT, session_id TEXT, role TEXT, content TEXT, meta TEXT, at TEXT);
CREATE TABLE IF NOT EXISTS proposals (
    id TEXT PRIMARY KEY, session_id TEXT, request_id TEXT, status TEXT, summary TEXT, body TEXT, created_at TEXT);
CREATE TABLE IF NOT EXISTS documents (
    id TEXT PRIMARY KEY, filename TEXT, origin TEXT, sha256 TEXT, chunks INTEGER, uploaded_at TEXT);
CREATE TABLE IF NOT EXISTS chunks (
    id TEXT PRIMARY KEY, document_id TEXT, source TEXT, section TEXT, text TEXT);
CREATE INDEX IF NOT EXISTS ix_messages_session ON messages(session_id);
CREATE INDEX IF NOT EXISTS ix_chunks_document ON chunks(document_id);
"""


def now():
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def new_id(prefix):
    # the full 128-bit uuid: without a login, knowing a session id is what gives access to it
    return f"{prefix}_{uuid.uuid4().hex}"


def init(path):
    global _path
    _path = str(path)
    if _path != ":memory:":
        path.parent.mkdir(parents=True, exist_ok=True)
    with _conn() as c:
        c.executescript(SCHEMA)


@contextmanager
def _conn():
    """One connection per call (safe across threads); commits on success, always closed."""
    conn = sqlite3.connect(_path, timeout=10)
    conn.row_factory = sqlite3.Row
    try:
        with conn:
            yield conn
    finally:
        conn.close()


def _write(sql, params=()):
    with _lock, _conn() as c:
        c.execute(sql, params)


def _read(sql, params=()):
    with _conn() as c:
        return [dict(r) for r in c.execute(sql, params).fetchall()]


# ---------- sessions + history ----------
def create_session(title=""):
    sid = new_id("ses")
    _write("INSERT INTO sessions VALUES (?, ?, ?)", (sid, title, now()))
    return get_session(sid)


def get_session(session_id):
    rows = _read("SELECT id AS session_id, title, created_at FROM sessions WHERE id = ?", (session_id,))
    return rows[0] if rows else None


def add_message(session_id, role, content, meta=None):
    _write("INSERT INTO messages (session_id, role, content, meta, at) VALUES (?, ?, ?, ?, ?)",
           (session_id, role, content, json.dumps(meta or {}), now()))


def history(session_id, limit=20):
    rows = _read("SELECT role, content, at FROM messages WHERE session_id = ? ORDER BY id DESC LIMIT ?",
                 (session_id, limit))
    return list(reversed(rows))


# ---------- proposals ----------
def save_proposal(proposal):
    _write("INSERT INTO proposals VALUES (?, ?, ?, ?, ?, ?, ?)",
           (proposal["proposal_id"], proposal["session_id"], proposal["request_id"], proposal["status"],
            proposal["spec"]["summary"], json.dumps(proposal), proposal["created_at"]))


def get_proposal(proposal_id):
    rows = _read("SELECT body FROM proposals WHERE id = ?", (proposal_id,))
    return json.loads(rows[0]["body"]) if rows else None


def proposals_of(session_id):
    return _read("SELECT id AS proposal_id, status, summary, created_at FROM proposals WHERE session_id = ? "
                 "ORDER BY created_at", (session_id,))


def latest_proposal(session_id):
    rows = _read("SELECT body FROM proposals WHERE session_id = ? ORDER BY created_at DESC, rowid DESC LIMIT 1",
                 (session_id,))
    return json.loads(rows[0]["body"]) if rows else None


# ---------- documents + chunks ----------
def add_document(doc_id, filename, origin, sha256, chunks):
    with _lock, _conn() as c:
        c.execute("INSERT INTO documents VALUES (?, ?, ?, ?, ?, ?)",
                  (doc_id, filename, origin, sha256, len(chunks), now()))
        c.executemany("INSERT INTO chunks VALUES (?, ?, ?, ?, ?)",
                      [(ch["id"], doc_id, ch["source"], ch["section"], ch["text"]) for ch in chunks])


def delete_document(doc_id):
    with _lock, _conn() as c:
        c.execute("DELETE FROM chunks WHERE document_id = ?", (doc_id,))
        c.execute("DELETE FROM documents WHERE id = ?", (doc_id,))


def documents():
    return _read("SELECT id AS document_id, filename, origin, chunks, uploaded_at FROM documents "
                 "ORDER BY uploaded_at, filename")


def document(doc_id):
    rows = _read("SELECT id AS document_id, filename, origin, chunks, uploaded_at FROM documents WHERE id = ?",
                 (doc_id,))
    return rows[0] if rows else None


def document_by_hash(sha256):
    rows = _read("SELECT id AS document_id, filename, origin, chunks, uploaded_at FROM documents WHERE sha256 = ?",
                 (sha256,))
    return rows[0] if rows else None


def chunk_ids(doc_id):
    return [r["id"] for r in _read("SELECT id FROM chunks WHERE document_id = ?", (doc_id,))]


def count_chunks():
    return _read("SELECT COUNT(*) AS n FROM chunks")[0]["n"]


def all_chunks():
    return _read("SELECT id, document_id, source, section, text FROM chunks")
