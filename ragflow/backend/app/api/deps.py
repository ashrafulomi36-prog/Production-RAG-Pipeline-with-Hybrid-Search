"""Request-scoped dependencies."""

from collections.abc import Iterator
from typing import Annotated

from uuid import UUID

from fastapi import Depends, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session

from app.core.auth import CurrentUser
from app.core.config import Settings
from app.core.errors import AppError
from app.repositories.documents import DocumentRepository
from app.services.documents import DocumentService

_bearer = HTTPBearer(auto_error=False)


def get_app_settings(request: Request) -> Settings:
    return request.app.state.settings


def get_session(request: Request) -> Iterator[Session]:
    with request.app.state.session_factory() as session:
        yield session


def get_current_user(
    request: Request,
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(_bearer)],
) -> CurrentUser:
    """The verified user. Every route behind the API router depends on this."""
    if credentials is None:
        raise AppError(401, "not_authenticated", "Sign in to continue.")
    user = request.app.state.verifier.verify(credentials.credentials)
    request.app.state.rate_limiter.check(user.id)
    return user


def require_admin(user: Annotated[CurrentUser, Depends(get_current_user)]) -> CurrentUser:
    if not user.is_admin:
        raise AppError(403, "forbidden", "This action is not available to your account.")
    return user


User = Annotated[CurrentUser, Depends(get_current_user)]


def get_document_service(
    request: Request, session: Annotated[Session, Depends(get_session)], user: User
) -> DocumentService:
    return DocumentService(
        session,
        request.app.state.storage,
        request.app.state.settings,
        on_change=request.app.state.worker.wake,
        owner_id=user.id,
    )


def scope_documents(
    session: Session, user: CurrentUser, requested: list[UUID] | None
) -> list[UUID]:
    """The documents a search or question may touch: the user's own, never more.

    Ids that belong to someone else are dropped. An empty result means there is
    nothing to search; callers must not fall back to searching everything.
    """
    return DocumentRepository(session).owned_ids(user.id, requested)
