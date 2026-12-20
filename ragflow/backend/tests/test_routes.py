"""The application served by ``uvicorn app.main:app`` exposes its API routes."""

from app.main import app

EXPECTED = {
    ("/api/health", "get"),
    ("/api/documents", "get"),
    ("/api/documents", "post"),
    ("/api/documents/{document_id}", "get"),
    ("/api/documents/{document_id}", "delete"),
    ("/api/documents/{document_id}/index", "post"),
    ("/api/search", "post"),
    ("/api/index/status", "get"),
    ("/api/index/rebuild", "post"),
}


def test_health_and_document_routes_are_registered() -> None:
    # Read the schema, not ``app.routes``: FastAPI nests included routers there,
    # so their paths do not appear in that list.
    registered = {
        (path, method)
        for path, operations in app.openapi()["paths"].items()
        for method in operations
    }

    assert EXPECTED <= registered
