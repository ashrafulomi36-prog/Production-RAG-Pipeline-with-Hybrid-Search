"""Who am I, and the administrator's one-off setup actions."""

from typing import Annotated

from fastapi import APIRouter, Depends, Request
from sqlalchemy.orm import Session

from app.api.deps import User, get_session, require_admin
from app.api.routes.ocr_browser import add_routes as add_ocr_routes
from app.services.documents import DocumentService
from app.core.errors import AppError
from app.services import demo

router = APIRouter(tags=["admin"])


def demo_documents(request: Request, session: Annotated[Session, Depends(get_session)]) -> DocumentService:
    state = request.app.state
    return DocumentService(session, state.storage, state.settings, owner_id=state.settings.demo_owner_id)


# The demo's documents can be OCR'd from the administrator's browser, like anyone's own.
demo_ocr = APIRouter(prefix="/admin/demo/documents", dependencies=[Depends(require_admin)])
add_ocr_routes(demo_ocr, demo_documents)
router.include_router(demo_ocr)
Database = Annotated[Session, Depends(get_session)]


@router.get("/me")
def me(user: User) -> dict:
    return {"id": user.id, "is_admin": user.is_admin}


@router.post("/admin/demo/seed", dependencies=[Depends(require_admin)])
def seed_demo(request: Request, session: Database) -> dict:
    """Load the sample documents (text extracted and split, vectors still to do)."""
    state = request.app.state
    if not (state.settings.demo_dir / "manifest.json").is_file():
                folder = state.settings.demo_dir
        found = sorted(p.name for p in folder.iterdir()) if folder.is_dir() else "folder missing"
        raise AppError(404, "no_demo_files", f"Sample files not found. Looked in {folder}: {found}")
    outcomes = demo.seed(session, state.settings, state.storage)
    return {
        "documents": [{"file": name, "outcome": outcome} for name, outcome in outcomes],
        "remaining": len(demo.unfinished(session, state.settings)),
        "ocr": demo.needing_ocr(session, state.settings),
    }


@router.post("/admin/demo/step", dependencies=[Depends(require_admin)])
def step_demo(request: Request, session: Database) -> dict:
    """Embed the next unfinished sample document for a few seconds. Repeat until remaining is 0."""
    state = request.app.state
    waiting = demo.unfinished(session, state.settings)
    if waiting:
        state.indexer.step(waiting[0], state.settings.index_step_seconds)
    return {"remaining": len(demo.unfinished(session, state.settings))}
