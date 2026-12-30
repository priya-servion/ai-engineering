"""Builds a proposal from (already screened) requirements text and saves it with the session.

Kept out of main.py so the same code runs behind the API and in the day 28 validation without HTTP."""
import logging

from reliability import tracking

from app import db
from app.workflow import to_jsonable

log = logging.getLogger("proposals")


def create(services, text, session_id, request_id, notes=()):
    with tracking.request(request_id):
        state = services["workflow"].run(text)
    spec = state["spec"]
    draft = state.get("draft")
    proposal = {
        "proposal_id": db.new_id("prp"), "session_id": session_id, "request_id": request_id,
        "status": state["status"], "spec": to_jsonable(spec),
        "overview": draft.overview if draft else "Not enough to design anything yet: see the open questions.",
        "recommendations": [to_jsonable(r) for r in draft.recommendations] if draft else [],
        "references": state.get("references", []), "checklist": state.get("checklist"),
        "risks": draft.risks if draft else [], "next_steps": draft.next_steps if draft else [],
        "open_questions": spec.open_questions, "warnings": list(notes) + state.get("warnings", []),
        "trace": state.get("trace", []), "created_at": db.now(),
    }
    db.save_proposal(proposal)
    db.add_message(session_id, "user", f"[requirements] {text[:2000]}")
    db.add_message(session_id, "assistant", f"[proposal {proposal['proposal_id']}, {proposal['status']}] "
                                            f"{proposal['overview']}")
    log.info("request_id=%s proposal=%s status=%s requirements=%d references=%d warnings=%d", request_id,
             proposal["proposal_id"], proposal["status"], len(spec.requirements), len(proposal["references"]),
             len(proposal["warnings"]))
    return proposal
