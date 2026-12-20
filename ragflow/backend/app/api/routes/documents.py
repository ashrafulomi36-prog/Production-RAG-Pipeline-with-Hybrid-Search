from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, File, Query, Request, UploadFile, status
from fastapi.responses import FileResponse

from app.api.deps import User, get_app_settings, get_document_service
from app.core.config import Settings
from app.models.document import DocumentDetail, DocumentList, DocumentRead
from app.api.routes.ocr_browser import add_routes as add_ocr_routes
from app.services.documents import DocumentService
from app.services.files import stored_file

router = APIRouter(prefix="/documents", tags=["documents"])
Service = Annotated[DocumentService, Depends(get_document_service)]


# Plain ``def`` routes run in a thread pool, so parsing does not block the server.
@router.post("", response_model=DocumentRead, status_code=status.HTTP_201_CREATED)
def upload_document(file: Annotated[UploadFile, File()], service: Service, user: User, request: Request):
    settings = request.app.state.settings
    request.app.state.usage.consume(user.id, "upload", settings.upload_daily_quota)
    document = service.upload(file.filename, file.content_type, file.file)
    return service.describe([document])[0]


@router.get("", response_model=DocumentList)
def list_documents(
    service: Service,
    settings: Annotated[Settings, Depends(get_app_settings)],
    limit: Annotated[int, Query(ge=1, le=200)] = 100,
    offset: Annotated[int, Query(ge=0)] = 0,
):
    items, total = service.list_page(limit, offset)
    return DocumentList(
        items=service.describe(items),
        total=total,
        max_upload_bytes=settings.max_upload_bytes,
    )


@router.get("/{document_id}", response_model=DocumentDetail)
def get_document(document_id: UUID, service: Service):
    fields = service.describe([service.get(document_id)])[0].model_dump()
    return DocumentDetail(**fields, chunk_count=service.chunk_count(document_id))


@router.post(
    "/{document_id}/index", response_model=DocumentRead, status_code=status.HTTP_202_ACCEPTED
)
def index_document(document_id: UUID, service: Service):
    """Retry a failed index, or index a document again."""
    return service.describe([service.reindex(document_id)])[0]


@router.post("/{document_id}/index/step", response_model=DocumentRead)
def index_step(document_id: UUID, request: Request, service: Service):
    """Embed for a few seconds. The app repeats this until the document is searchable."""
    document = service.get(document_id)  # ownership check
    state = request.app.state
    state.indexer.step(document.id, state.settings.index_step_seconds)
    return service.describe([service.get(document_id)])[0]


add_ocr_routes(router, get_document_service)


@router.post("/{document_id}/ocr", response_model=DocumentRead, status_code=status.HTTP_202_ACCEPTED)
def run_ocr(document_id: UUID, request: Request, service: Service):
    """Read the damaged pages of a PDF with OCR, in the background."""
    document = service.request_ocr(document_id, available=request.app.state.ocr_engine.available())
    return service.describe([document])[0]


@router.delete("/{document_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_document(document_id: UUID, service: Service) -> None:
    service.delete(document_id)


@router.get("/{document_id}/file")
def document_file(document_id: UUID, request: Request, service: Service) -> FileResponse:
    """The stored original, for preview. Only its owner can fetch it."""
    return stored_file(request, service.get(document_id))
