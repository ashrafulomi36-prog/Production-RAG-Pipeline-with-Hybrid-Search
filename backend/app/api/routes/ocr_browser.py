"""Routes for OCR that runs in the browser. One set serves your own documents, another the demo's."""

from typing import Annotated, Callable
from uuid import UUID

from fastapi import APIRouter, Depends, Request
from pydantic import BaseModel, Field

from app.models.document import DocumentRead
from app.services.documents import DocumentService


class PageText(BaseModel):
    text: str = Field(max_length=200_000)


def add_routes(router: APIRouter, service_dependency: Callable) -> None:
    Service = Annotated[DocumentService, Depends(service_dependency)]

    @router.get("/{document_id}/ocr/pages")
    def ocr_pages(document_id: UUID, request: Request, service: Service) -> dict:
        """Which pages are damaged, and which of them the browser already sent."""
        service.get(document_id)  # ownership
        return request.app.state.browser_ocr.pages(service.session, document_id)

    @router.post("/{document_id}/ocr/start", response_model=DocumentRead)
    def ocr_start(document_id: UUID, request: Request, service: Service):
        document = service.get(document_id)
        request.app.state.browser_ocr.start(service.session, document_id)
        return service.describe([document])[0]

    @router.put("/{document_id}/ocr/pages/{page}", response_model=DocumentRead)
    def ocr_page(document_id: UUID, page: int, body: PageText, request: Request, service: Service):
        document = service.get(document_id)
        request.app.state.browser_ocr.submit(service.session, document_id, page, body.text)
        service.session.refresh(document)
        return service.describe([document])[0]

    @router.post("/{document_id}/ocr/failed", response_model=DocumentRead)
    def ocr_failed(document_id: UUID, request: Request, service: Service):
        """The browser could not read the pages (for example, the OCR files did not load)."""
        document = service.get(document_id)
        request.app.state.browser_ocr.fail(
            service.session, document_id, "OCR could not run in this browser. Try again, or use another browser."
        )
        service.session.refresh(document)
        return service.describe([document])[0]
