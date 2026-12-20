from typing import Annotated

from fastapi import APIRouter, Depends, Request
from sqlalchemy.orm import Session

from app.api.deps import User, get_session
from app.models.chat import ChatRequest, ChatResponse
from app.services.workspace import run_chat

router = APIRouter(tags=["chat"])


@router.post("/chat", response_model=ChatResponse)
def chat(
    body: ChatRequest,
    request: Request,
    session: Annotated[Session, Depends(get_session)],
    user: User,
):
    state = request.app.state
    state.usage.consume(user.id, "chat", state.settings.chat_daily_quota)
    return run_chat(state, session, body, user.id)
