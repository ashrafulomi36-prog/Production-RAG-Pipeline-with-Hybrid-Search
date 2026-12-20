"""Errors that are safe to show to API clients."""

from starlette.exceptions import HTTPException


class AppError(HTTPException):
    """An expected failure with a stable ``code`` and a user-facing message.

    Subclasses ``HTTPException`` so FastAPI passes it through even when it is
    raised while the request body is still being read.
    """

    def __init__(self, status_code: int, code: str, message: str) -> None:
        super().__init__(status_code=status_code, detail=message)
        self.code = code
        self.message = message

    def body(self) -> dict[str, dict[str, str]]:
        return {"error": {"code": self.code, "message": self.message}}


def file_too_large(max_bytes: int) -> AppError:
    return AppError(
        413, "file_too_large", f"The file is larger than the {max_bytes // (1024 * 1024)} MB limit."
    )
