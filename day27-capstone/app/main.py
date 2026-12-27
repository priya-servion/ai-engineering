"""CXone Implementation Assistant API.

    uvicorn app.main:app --reload --port 8000     then open http://localhost:8000 (UI) or /docs (API)

Endpoints (contract: app/schemas.py, API.md)
    POST   /v1/sessions                 start a session
    GET    /v1/sessions/{id}            history and proposals of a session
    POST   /v1/requirements/analyze     Step 1: requirements text -> structured requirements
    POST   /v1/proposals                Steps 1-5: requirements -> recommendations with references + checklist
    GET    /v1/proposals/{id}
    POST   /v1/chat                     follow-up questions in a session
    POST   /v1/documents                upload .md / .txt / .pdf into the knowledge base
    GET    /v1/documents                list indexed documents
    DELETE /v1/documents/{id}           remove an uploaded document (chunks too)
    GET    /v1/tools                    tools offered by the MCP server
    GET    /health, /ready
"""
import logging
import re
import sys
import time
from pathlib import Path

from fastapi import FastAPI, Request, UploadFile
from fastapi.exceptions import RequestValidationError
from fastapi.responses import FileResponse, JSONResponse
from reliability import tracking
from reliability.errors import ReliabilityError
from security import injection

from app import db
from app.config import ConfigError
from app.knowledge import UploadRejected
from app.mcp_tools import ToolsUnavailable
from app.services import get_services
from app.schemas import (ChatIn, ChatOut, DocumentOut, ErrorOut, ProposalIn, ProposalOut, RequirementSpec,
                         RequirementsIn, SessionCreate, SessionDetail, SessionOut)
from app.workflow import ANALYZE_PROMPT, rule_based_spec, to_jsonable

VERSION = "1.0.0"
STATIC = Path(__file__).resolve().parent.parent / "static"
REQUEST_ID = re.compile(r"^[A-Za-z0-9._-]{1,64}$")
ERRORS = {422: {"model": ErrorOut}, 404: {"model": ErrorOut}, 503: {"model": ErrorOut}}

logging.basicConfig(level=logging.INFO, stream=sys.stdout, format="%(asctime)s %(levelname)s %(name)s %(message)s")
log = logging.getLogger("api")
tracking.write_to_disk = False      # day 23 event files off; the API logs to stdout


class ApiError(Exception):
    def __init__(self, status, code, message):
        super().__init__(message)
        self.status, self.code, self.message = status, code, message


def services():
    try:
        return get_services()
    except ConfigError as e:
        raise ApiError(503, "not_configured", str(e)) from None


app = FastAPI(title="CXone Implementation Assistant", version=VERSION,
              description="Requirements in, CXone implementation recommendations out: RAG over CXone knowledge, "
                          "LangGraph workflow, MCP delivery tools, sessions with follow-up questions.")


# ---------- request ids, errors ----------
@app.middleware("http")
async def request_context(request: Request, call_next):
    incoming = request.headers.get("x-request-id", "")
    rid = incoming if REQUEST_ID.match(incoming) else tracking.new_request_id()
    request.state.request_id = rid
    start = time.perf_counter()
    try:
        response = await call_next(request)
    except Exception:  # noqa: BLE001 - logged with the id; the client gets a plain 500
        log.exception("unhandled error request_id=%s", rid)
        response = JSONResponse({"error": "internal_error", "message": "Something went wrong on our side.",
                                 "request_id": rid}, status_code=500)
    response.headers["X-Request-ID"] = rid
    log.info("request_id=%s %s %s -> %s in %.0f ms", rid, request.method, request.url.path, response.status_code,
             (time.perf_counter() - start) * 1000)
    return response


@app.exception_handler(ApiError)
async def api_error(request: Request, exc: ApiError):
    return JSONResponse({"error": exc.code, "message": exc.message, "request_id": request.state.request_id},
                        status_code=exc.status)


@app.exception_handler(RequestValidationError)
async def validation_error(request: Request, exc: RequestValidationError):
    problems = "; ".join(f"{'.'.join(str(x) for x in e['loc'][1:])}: {e['msg']}" for e in exc.errors())
    return JSONResponse({"error": "invalid_input", "message": problems, "request_id": request.state.request_id},
                        status_code=422)


def screen_input(text, what):
    """Day 21 injection rules on user text: reject clear attacks, keep the rest."""
    verdict = injection.screen(text)
    if verdict["verdict"] == "quarantine":
        raise ApiError(422, "rejected_input", f"The {what} looks like a prompt injection attempt "
                                              f"({', '.join(verdict['rules'])}). Remove that part and try again.")
    return injection.sanitize(text)


def session_or_new(session_id, title=""):
    if session_id:
        if not db.get_session(session_id):
            raise ApiError(404, "session_not_found", f"No session {session_id}.")
        return session_id
    return db.create_session(title)["session_id"]


# ---------- UI + health ----------
@app.get("/", include_in_schema=False)
def ui():
    return FileResponse(STATIC / "index.html")


@app.get("/health")
def health():
    return {"status": "ok", "version": VERSION}


@app.get("/ready", responses=ERRORS)
def ready():
    s = services()
    settings = s["settings"]
    checks = {"llm_mode": settings.llm_mode, "retriever": s["kb"].mode, "chunks": len(db.all_chunks()),
              "documents": len(db.documents()), "mcp_server_found": settings.mcp_server.exists()}
    ok = checks["chunks"] > 0
    return JSONResponse({"status": "ready" if ok else "not_ready", "checks": checks}, status_code=200 if ok else 503)


# ---------- sessions ----------
@app.post("/v1/sessions", response_model=SessionOut, status_code=201)
def create_session(body: SessionCreate):
    services()
    return db.create_session(body.title)


@app.get("/v1/sessions/{session_id}", response_model=SessionDetail, responses=ERRORS)
def get_session(session_id: str):
    services()
    session = db.get_session(session_id)
    if not session:
        raise ApiError(404, "session_not_found", f"No session {session_id}.")
    return {**session, "messages": db.history(session_id, limit=200), "proposals": db.proposals_of(session_id)}


# ---------- requirements + proposals ----------
@app.post("/v1/requirements/analyze", response_model=RequirementSpec, responses=ERRORS)
def analyze(body: RequirementsIn):
    s = services()
    text = screen_input(body.requirements, "requirements text")
    if s["llm"].offline:
        return rule_based_spec(text)
    try:
        spec = s["llm"].structured("analyze", RequirementSpec, ANALYZE_PROMPT, f"Customer text:\n{text}")
    except ReliabilityError:
        spec = rule_based_spec(text)
    for i, req in enumerate(spec.requirements, 1):
        req.id = f"REQ-{i}"
    return spec


@app.post("/v1/proposals", response_model=ProposalOut, responses=ERRORS)
def create_proposal(body: ProposalIn, request: Request):
    s = services()
    rid = request.state.request_id
    text = screen_input(body.requirements, "requirements text")
    session_id = session_or_new(body.session_id, body.customer or "proposal")
    with tracking.request(rid):
        state = s["workflow"].run(text)
    spec = state["spec"]
    draft = state.get("draft")
    proposal = {
        "proposal_id": db.new_id("prp"), "session_id": session_id, "request_id": rid, "status": state["status"],
        "spec": to_jsonable(spec),
        "overview": draft.overview if draft else "The requirements are too vague to design anything yet.",
        "recommendations": [to_jsonable(r) for r in draft.recommendations] if draft else [],
        "references": state.get("references", []), "checklist": state.get("checklist"),
        "risks": draft.risks if draft else [], "next_steps": draft.next_steps if draft else [],
        "open_questions": spec.open_questions, "warnings": state.get("warnings", []),
        "trace": state.get("trace", []), "created_at": db.now(),
    }
    db.save_proposal(proposal)
    db.add_message(session_id, "user", f"[requirements] {text[:2000]}")
    db.add_message(session_id, "assistant", f"[proposal {proposal['proposal_id']}, {proposal['status']}] "
                                            f"{proposal['overview']}")
    log.info("request_id=%s proposal=%s status=%s requirements=%d references=%d warnings=%d", rid,
             proposal["proposal_id"], proposal["status"], len(spec.requirements), len(proposal["references"]),
             len(proposal["warnings"]))
    return proposal


@app.get("/v1/proposals/{proposal_id}", response_model=ProposalOut, responses=ERRORS)
def get_proposal(proposal_id: str):
    services()
    proposal = db.get_proposal(proposal_id)
    if not proposal:
        raise ApiError(404, "proposal_not_found", f"No proposal {proposal_id}.")
    return proposal


# ---------- chat ----------
@app.post("/v1/chat", response_model=ChatOut, responses=ERRORS)
def chat(body: ChatIn, request: Request):
    s = services()
    rid = request.state.request_id
    question = screen_input(body.question, "question")
    session_id = session_or_new(body.session_id, "chat")
    with tracking.request(rid):
        out = s["chat"].ask(session_id, question)
    return {"session_id": session_id, "request_id": rid, **out}


# ---------- knowledge management ----------
@app.post("/v1/documents", response_model=DocumentOut, status_code=201, responses=ERRORS)
async def upload_document(file: UploadFile):
    s = services()
    data = await file.read()
    try:
        doc, notes = s["kb"].add_document(file.filename or "upload.txt", data)
    except UploadRejected as e:
        raise ApiError(422, "upload_rejected", str(e)) from None
    if notes:
        log.info("upload %s: %s", file.filename, "; ".join(notes))
    return doc


@app.get("/v1/documents", response_model=list[DocumentOut])
def list_documents():
    services()
    return db.documents()


@app.delete("/v1/documents/{document_id}", responses={**ERRORS, 409: {"model": ErrorOut}})
def delete_document(document_id: str):
    s = services()
    doc = db.document(document_id)
    if not doc:
        raise ApiError(404, "document_not_found", f"No document {document_id}.")
    if doc["origin"] == "builtin":
        raise ApiError(409, "builtin_document", "Built-in documents come from knowledge/cxone; change them there.")
    s["kb"].delete_document(document_id)
    return {"deleted": document_id, "filename": doc["filename"]}


# ---------- MCP tools ----------
@app.get("/v1/tools", responses=ERRORS)
def tools():
    s = services()
    try:
        return {"server": str(s["settings"].mcp_server.parent.name), "tools": s["tools"].list_tools()}
    except ToolsUnavailable as e:
        raise ApiError(503, "tools_unavailable", f"The MCP server is not available: {e}") from None
