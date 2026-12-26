"""FastAPI service for the day 18 multi-agent workflow (with the day 23 reliability layer).

    uvicorn app.main:app --reload --port 8080     # without Docker, from the day24-docker folder

Endpoints
    GET  /health          is the process up (used by the Docker HEALTHCHECK)
    GET  /ready           can it serve requests: config valid, LLM key set, knowledge docs loaded
    GET  /v1/info         non-secret settings
    POST /v1/search       keyword search over the delivery documents (no LLM)
    POST /v1/proposals    runs the workflow: requirements -> references -> solution design
"""
import json
import logging
import re
import sys
import time
import uuid
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field

from app import workflow_service
from app.settings import ConfigError, load_settings

VERSION = "1.0.0"
REQUEST_ID = re.compile(r"^[A-Za-z0-9._-]{1,64}$")

log = logging.getLogger("api")

try:
    settings = load_settings()
except ConfigError as e:
    # print, not log: logging isn't set up yet. The container exits and `docker logs` shows this line.
    print(f"CONFIG ERROR: {e}", file=sys.stderr, flush=True)
    raise SystemExit(1) from None

logging.basicConfig(level=settings.log_level, stream=sys.stdout,
                    format="%(asctime)s %(levelname)s %(name)s %(message)s")


@asynccontextmanager
async def lifespan(app):
    log.info("starting version=%s config=%s", VERSION, json.dumps(settings.public()))
    if not settings.llm_ready:
        log.warning("GROQ_API_KEY is not set: /v1/proposals will answer 503. "
                    "Add it to .env, or set LLM_MODE=offline to test without the LLM.")
    yield
    log.info("stopping")


app = FastAPI(title="Solution design workflow API", version=VERSION, lifespan=lifespan,
              description="Customer request in, solution proposal out (day 18 workflow, day 23 reliability).",
              docs_url="/docs" if settings.is_dev else None,     # no interactive docs in production
              redoc_url=None, openapi_url="/openapi.json" if settings.is_dev else None)


# ---------- request ids + access log ----------
@app.middleware("http")
async def request_id_and_log(request: Request, call_next):
    incoming = request.headers.get("x-request-id", "")
    rid = incoming if REQUEST_ID.match(incoming) else f"req-{uuid.uuid4().hex[:8]}"
    request.state.request_id = rid
    start = time.perf_counter()
    try:
        response = await call_next(request)
    except Exception:  # noqa: BLE001 - logged here with the id, the client gets a plain 500
        log.exception("unhandled error request_id=%s path=%s", rid, request.url.path)
        response = error(500, "internal_error", "Something went wrong on our side.", rid)
    response.headers["X-Request-ID"] = rid
    log.info("request_id=%s method=%s path=%s status=%s ms=%.0f", rid, request.method, request.url.path,
             response.status_code, (time.perf_counter() - start) * 1000)
    return response


def error(status, code, message, rid, headers=None):
    return JSONResponse({"error": code, "message": message, "request_id": rid}, status_code=status, headers=headers)


# ---------- models ----------
class SearchIn(BaseModel):
    query: str = Field(min_length=2, max_length=200)
    top_k: int = Field(default=3, ge=1, le=5)


class ProposalIn(BaseModel):
    request: str = Field(min_length=20, description="The customer request, in plain text")


# ---------- endpoints ----------
@app.get("/health")
def health():
    return {"status": "ok"}


@app.get("/ready")
def ready():
    checks = {"config": True, "llm": settings.llm_ready}
    try:
        checks["knowledge_sections"] = workflow_service.knowledge_sections()
    except Exception as e:  # noqa: BLE001 - a missing docs folder means the image was built wrong
        log.error("knowledge docs not readable: %s", e)
        checks["knowledge_sections"] = 0
    ok = checks["llm"] and checks["knowledge_sections"] > 0
    return JSONResponse({"status": "ready" if ok else "not_ready", "checks": checks}, status_code=200 if ok else 503)


@app.get("/v1/info")
def info():
    return {"version": VERSION, **settings.public()}


@app.post("/v1/search")
def search(body: SearchIn, request: Request):
    hits = workflow_service.search(body.query, body.top_k)
    return {"request_id": request.state.request_id, "query": body.query,
            "results": [{"source": h["source"], "score": h["score"], "text": h["text"][:400]} for h in hits]}


@app.post("/v1/proposals")
def proposals(body: ProposalIn, request: Request):
    rid = request.state.request_id
    text = body.request.strip()
    if len(text) > settings.max_request_chars:
        return error(422, "request_too_long", f"Keep the request under {settings.max_request_chars} characters.", rid)
    if not settings.llm_ready:
        return error(503, "llm_not_configured", "The LLM is not configured (GROQ_API_KEY missing).", rid)
    try:
        result = workflow_service.run_proposal(text, rid, offline=settings.llm_mode == "offline",
                                               wait_s=settings.busy_wait_s)
    except workflow_service.Busy:
        return error(503, "busy", "Another proposal is being generated, try again shortly.", rid,
                     headers={"Retry-After": "10"})
    r = result["reliability"]
    log.info("request_id=%s workflow status=%s seconds=%s retries=%s fallbacks=%s", rid, result.get("status"),
             r["seconds"], r["retries"], len(result.get("fallbacks", [])))
    return {"request_id": rid, "status": result.get("status"), "report": result.get("report", ""),
            "fallbacks": result.get("fallbacks", []),
            "reliability": {k: r[k] for k in ("calls_ok", "failed_attempts", "retries", "model_fallbacks",
                                              "cache_hits", "models_used", "seconds")}}
