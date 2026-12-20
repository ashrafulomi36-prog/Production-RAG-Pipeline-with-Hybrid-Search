"""One error shape for every failure: ``{"error": {"code", "message"}}``."""

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException

from app.core.errors import AppError


def _response(error: AppError) -> JSONResponse:
    return JSONResponse(error.body(), status_code=error.status_code)


def register_error_handlers(app: FastAPI) -> None:
    @app.exception_handler(HTTPException)
    async def http_error(_: Request, error: HTTPException) -> JSONResponse:
        if isinstance(error, AppError):
            return _response(error)
        response = _response(AppError(error.status_code, "http_error", str(error.detail)))
        response.headers.update(error.headers or {})
        return response

    @app.exception_handler(RequestValidationError)
    async def validation_error(_: Request, error: RequestValidationError) -> JSONResponse:
        # Field names and reasons only; never echo the submitted values.
        details = "; ".join(
            f"{'.'.join(str(part) for part in item['loc'])}: {item['msg']}"
            for item in error.errors()
        )
        return _response(AppError(422, "invalid_request", details))

    # Unexpected exceptions are handled by the request middleware. A handler for
    # them here would run outside CORS.
