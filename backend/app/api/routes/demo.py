"""The public, read-only demo workspace.

Visitors can browse the sample documents, search them and ask questions. There
is no upload or delete, and every call is scoped to the reserved demo owner, so
a visitor can never reach anybody's private documents. Limits are per client
address, plus one daily budget for all visitors together so the demo cannot
use up the Groq allowance.
"""

import json
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Query, Request
from fastapi.responses import FileResponse
from sqlalchemy.orm import Session

from app.api.deps import get_session
from app.core.errors import AppError
from app.models.chat import ChatRequest, ChatResponse
from app.models.document import DocumentList
from app.models.search import SearchRequest, SearchResponse
from app.services.documents import DocumentService
from app.services.files import stored_file
from app.services.workspace import run_chat, run_search

GLOBAL = "demo-all-visitors"


def visitor(request: Request) -> str:
    """The client address, used only to limit demo use. Never stored with content."""
    state = request.app.state
    if not state.settings.demo_enabled:
        raise AppError(404, "demo_disabled", "The demo is not available.")
    address = request.client.host if request.client else "unknown"
    if state.settings.serverless:
        # Behind Vercel's proxy the socket is the proxy's. It sets this header itself.
        forwarded = request.headers.get("x-forwarded-for", "").split(",")[0].strip()
        address = forwarded or request.headers.get("x-real-ip", "") or address
    state.demo_rate_limiter.check(address)
    return address


Visitor = Annotated[str, Depends(visitor)]
router = APIRouter(prefix="/demo", tags=["demo"])


def demo_documents(request: Request, session: Session) -> DocumentService:
    state = request.app.state
    return DocumentService(
        session, state.storage, state.settings, owner_id=state.settings.demo_owner_id
    )


@router.get("/documents", response_model=DocumentList)
def list_documents(
    request: Request,
    _: Visitor,
    session: Annotated[Session, Depends(get_session)],
    limit: Annotated[int, Query(ge=1, le=50)] = 20,
):
    service = demo_documents(request, session)
    items, total = service.list_page(limit, 0)
    return DocumentList(
        items=service.describe(items),
        total=total,
        max_upload_bytes=0,  # the demo takes no uploads
    )


@router.get("/questions")
def questions(request: Request, _: Visitor) -> dict:
    """Suggested questions per sample document, from ``manifest.json``."""
    manifest = request.app.state.settings.demo_dir / "manifest.json"
    if not manifest.is_file():
        return {"documents": []}
    return json.loads(manifest.read_text(encoding="utf-8"))


@router.get("/documents/{document_id}/file")
def document_file(
    document_id: UUID,
    request: Request,
    _: Visitor,
    session: Annotated[Session, Depends(get_session)],
) -> FileResponse:
    return stored_file(request, demo_documents(request, session).get(document_id))


@router.post("/search", response_model=SearchResponse)
def search(
    body: SearchRequest,
    request: Request,
    address: Visitor,
    session: Annotated[Session, Depends(get_session)],
):
    state, settings = request.app.state, request.app.state.settings
    state.usage.consume(f"ip:{address}", "demosearch", settings.demo_search_daily_per_ip)
    return run_search(state, session, body, settings.demo_owner_id)


@router.post("/chat", response_model=ChatResponse)
def chat(
    body: ChatRequest,
    request: Request,
    address: Visitor,
    session: Annotated[Session, Depends(get_session)],
):
    state, settings = request.app.state, request.app.state.settings
    state.usage.consume(f"ip:{address}", "demochat", settings.demo_chat_daily_per_ip)
    state.usage.consume(GLOBAL, "demochat", settings.demo_chat_daily_budget)
    return run_chat(state, session, body, settings.demo_owner_id)
