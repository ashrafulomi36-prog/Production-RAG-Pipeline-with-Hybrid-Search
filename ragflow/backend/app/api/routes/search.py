from typing import Annotated

from fastapi import APIRouter, Depends, Request
from sqlalchemy.orm import Session

from app.api.deps import User, get_session
from app.models.search import SearchRequest, SearchResponse
from app.services.workspace import run_search

router = APIRouter(tags=["search"])


@router.post("/search", response_model=SearchResponse)
def search(
    body: SearchRequest,
    request: Request,
    session: Annotated[Session, Depends(get_session)],
    user: User,
):
    state = request.app.state
    state.usage.consume(user.id, "search", state.settings.search_daily_quota)
    return run_search(state, session, body, user.id)
