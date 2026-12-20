"""Serving a stored original for preview."""

from fastapi import Request
from fastapi.responses import FileResponse

from app.core.errors import AppError
from app.db.tables import Document

_TYPES = {
    "pdf": "application/pdf",
    "txt": "text/plain; charset=utf-8",
    "md": "text/plain; charset=utf-8",  # never text/html: uploaded files are not trusted
}


def stored_file(request: Request, document: Document) -> FileResponse:
    path = request.app.state.storage.path_for(document.stored_filename)
    if not path.is_file():
        raise AppError(404, "file_missing", "The original file is not available.")
    return FileResponse(
        path,
        media_type=_TYPES[document.file_type],
        headers={
            "Content-Disposition": "inline",
            "X-Content-Type-Options": "nosniff",
            "Content-Security-Policy": "sandbox; default-src 'none'",
            "Cache-Control": "private, no-store",
        },
    )
