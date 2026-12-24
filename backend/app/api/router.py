from fastapi import APIRouter, Depends

from app.api.deps import get_current_user
from app.api.routes import admin, chat, demo, documents, health, index, search

api_router = APIRouter(prefix="/api")
api_router.include_router(health.router)  # public
api_router.include_router(demo.router)  # public, read-only, rate limited
# Authentication is attached here, so a new route cannot forget it.
_signed_in = [Depends(get_current_user)]
for module in (documents, search, index, chat, admin):
    api_router.include_router(module.router, dependencies=_signed_in)
