"""Upload checks. The backend is the authority; the browser is never trusted."""

import codecs
import unicodedata
from pathlib import Path

from app.core.errors import AppError
from app.models.document import FileType

# Browsers often send octet-stream (or nothing) for .md and .txt on Windows.
_GENERIC = {"", "application/octet-stream"}
_MIME_TYPES: dict[FileType, set[str]] = {
    FileType.PDF: {"application/pdf"},
    FileType.TXT: {"text/plain"} | _GENERIC,
    FileType.MD: {"text/markdown", "text/x-markdown", "text/plain"} | _GENERIC,
}
_MAX_NAME_LENGTH = 255
# Invisible joiners that some Bangla (and other Indic) spellings need.
_JOINERS = "\u200c\u200d"


def sanitize_filename(filename: str | None) -> str:
    """Reduce a client-supplied name to a display label. Never used as a path."""
    name = (filename or "").replace("\\", "/").rsplit("/", 1)[-1]
    # Drop control and invisible formatting characters (e.g. right-to-left override).
    name = "".join(
        c for c in name if c in _JOINERS or unicodedata.category(c)[0] != "C"
    ).strip()
    if not name.strip("." + _JOINERS):
        raise AppError(400, "invalid_filename", "The file needs a valid name.")
    if len(name) > _MAX_NAME_LENGTH:
        suffix = Path(name).suffix[:16]
        name = name[: _MAX_NAME_LENGTH - len(suffix)] + suffix
    return name


def detect_file_type(filename: str, content_type: str | None) -> FileType:
    extension = Path(filename).suffix.lower().lstrip(".")
    try:
        file_type = FileType(extension)
    except ValueError:
        raise AppError(
            415, "unsupported_type", "Only PDF, TXT and Markdown (.md) files are supported."
        ) from None

    mime = (content_type or "").split(";", 1)[0].strip().lower()
    if mime not in _MIME_TYPES[file_type]:
        raise AppError(
            415, "mime_mismatch", f"The content type does not match a .{extension} file."
        )
    return file_type


def check_content(path: Path, file_type: FileType) -> None:
    """Confirm the bytes look like what the extension claims."""
    if file_type is FileType.PDF:
        with path.open("rb") as handle:
            if b"%PDF-" not in handle.read(1024):
                raise AppError(422, "invalid_content", "The file is not a valid PDF.")
        return

    decoder = codecs.getincrementaldecoder("utf-8")()
    try:
        with path.open("rb") as handle:
            while block := handle.read(64 * 1024):
                if b"\x00" in block:
                    raise AppError(
                        422, "invalid_content", "The file is binary, not UTF-8 text."
                    )
                decoder.decode(block)
        decoder.decode(b"", final=True)
    except UnicodeDecodeError:
        raise AppError(422, "invalid_content", "The file is not valid UTF-8 text.") from None
