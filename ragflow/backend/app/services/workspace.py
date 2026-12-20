"""Search and chat over one owner's documents. Shared by the signed-in and demo APIs."""

from typing import Any

from sqlalchemy.orm import Session

from app.core.errors import AppError
from app.models.chat import ChatRequest, ChatResponse
from app.models.search import SearchRequest, SearchResponse
from app.repositories.documents import DocumentRepository
from app.services import chat as chat_service
from app.services import search as search_service


def run_search(state: Any, session: Session, body: SearchRequest, owner_id: str) -> SearchResponse:
    # Only the owner's documents; an empty set must never mean "every document".
    documents = DocumentRepository(session).owned_ids(owner_id, body.document_ids)
    if not documents:
        return SearchResponse(
            results=[], model=state.embedder.fingerprint, unindexed_documents=0, reranked=False
        )
    return search_service.search(
        session,
        state.embedder,
        state.vector_store,
        state.keyword_index,
        body.model_copy(update={"document_ids": documents}),
        reranker=state.reranker,
        candidates=state.settings.rerank_candidates,
    )


def run_chat(state: Any, session: Session, body: ChatRequest, owner_id: str) -> ChatResponse:
    documents = DocumentRepository(session).owned_ids(owner_id, body.document_ids)
    if not documents:
        if not state.generator.available():
            raise AppError(503, "llm_not_configured", "Chat answers are not set up on this server.")
        language = "bangla" if chat_service.BANGLA.search(body.question) else "english"
        return ChatResponse(
            answered=False,
            answer=chat_service.NOT_FOUND[language],
            citations=[],
            model=state.generator.model,
            reranked=False,
            unindexed_documents=0,
        )
    return chat_service.chat(
        session,
        state.embedder,
        state.vector_store,
        state.keyword_index,
        state.generator,
        body.model_copy(update={"document_ids": documents}),
        reranker=state.reranker,
        candidates=state.settings.rerank_candidates,
        top_k=state.settings.chat_top_k,
        upload_dir=state.settings.upload_dir,
    )
