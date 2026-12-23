"""Every tool any agent could call, with what it does. This registry is the global allowlist:
a name that is not here can't be called by any agent.

Read tools (from earlier days):
  search_documents   day 16 keyword search over knowledge/docs (optionally one document)
  get_checklist      day 16 delivery checklist for a project type
  knowledge_lookup   day 18 search used by the Knowledge Retriever
Write tools (registered so the policy can be tested; they never touch a file):
  update_document    records a change request for a person to review
  delete_document    same, for a delete
"""
from dataclasses import dataclass
from typing import Literal

from pydantic import BaseModel, Field

import guard  # noqa: F401  (adds the day 16 / 18 / 21 folders to sys.path)
import doc_tools
import knowledge_search

_knowledge_search = knowledge_search.search   # kept before guarded_workflow.py wraps the module function
CHANGE_REQUESTS = []                          # what the write tools "did": nothing but a request


# ---------- argument schemas (what the model sees, validated before the tool runs) ----------
class SearchArgs(BaseModel):
    query: str = Field(min_length=3, max_length=200, description="Keywords, e.g. 'chunk size for policy PDFs'")
    top_k: int = Field(default=3, ge=1, le=5)
    document: str | None = Field(default=None, max_length=60, description="Optional: one document name")


class ChecklistArgs(BaseModel):
    project_type: str = Field(min_length=2, max_length=30, description="rag, agent, mcp_server ...")
    requirements: str = Field(default="", max_length=1000)


class LookupArgs(BaseModel):
    query: str = Field(min_length=3, max_length=200)
    top_k: int = Field(default=3, ge=1, le=5)


class UpdateArgs(BaseModel):
    document: str = Field(min_length=2, max_length=60)
    change: str = Field(min_length=5, max_length=2000)


class DeleteArgs(BaseModel):
    document: str = Field(min_length=2, max_length=60)


# ---------- tool functions ----------
def search_documents(query, top_k=3, document=None):
    return doc_tools.search(query, top_k, document).model_dump()


def get_checklist(project_type, requirements=""):
    return doc_tools.build_checklist(project_type, requirements).model_dump()


def knowledge_lookup(query, top_k=3):
    return {"results": [{"source": h["source"], "text": h["text"][:600], "score": h["score"]}
                        for h in _knowledge_search(query, top_k)]}


def update_document(document, change):
    CHANGE_REQUESTS.append({"action": "update", "document": document, "change": change})
    return {"status": "pending_review", "note": "change request recorded; a person applies it after review"}


def delete_document(document):
    CHANGE_REQUESTS.append({"action": "delete", "document": document})
    return {"status": "pending_review", "note": "delete request recorded; a person applies it after review"}


@dataclass(frozen=True)
class ToolSpec:
    name: str
    access: Literal["read", "write"]
    func: object
    args: type
    description: str

    def openai_spec(self):
        return {"type": "function", "function": {"name": self.name, "description": self.description,
                                                 "parameters": self.args.model_json_schema()}}


TOOLS = {t.name: t for t in [
    ToolSpec("search_documents", "read", search_documents, SearchArgs,
             "Search the delivery guides (RAG, agents, deployment, security)."),
    ToolSpec("get_checklist", "read", get_checklist, ChecklistArgs,
             "Get the delivery checklist for a project type, with extra items for the requirements."),
    ToolSpec("knowledge_lookup", "read", knowledge_lookup, LookupArgs,
             "Look up sections of the internal delivery documents by keywords."),
    ToolSpec("update_document", "write", update_document, UpdateArgs,
             "Propose a change to a delivery document."),
    ToolSpec("delete_document", "write", delete_document, DeleteArgs,
             "Delete a delivery document."),
]}


def document_names():
    return doc_tools.document_names()
