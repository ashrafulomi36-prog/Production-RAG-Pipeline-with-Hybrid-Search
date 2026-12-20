"""Files on local disk, named by the server.

``<id>.part`` is an upload in progress and ``<name>.deleting`` a deletion in
progress. Both are resolved at startup if the process stopped midway.
"""

from pathlib import Path
from typing import BinaryIO
from uuid import UUID

from app.core.errors import AppError, file_too_large

_BLOCK = 64 * 1024
DELETING_SUFFIX = ".deleting"
PARTIAL_SUFFIX = ".part"


class FileStorage:
    def __init__(self, root: Path) -> None:
        self.root = root.resolve()
        self.root.mkdir(parents=True, exist_ok=True)

    def path_for(self, name: str) -> Path:
        path = (self.root / name).resolve()
        if path.parent != self.root:
            raise ValueError("path escapes the upload directory")
        return path

    def write_temporary(
        self, stream: BinaryIO, document_id: UUID, max_bytes: int
    ) -> tuple[Path, int]:
        path = self.path_for(f"{document_id.hex}{PARTIAL_SUFFIX}")
        size = 0
        try:
            with path.open("xb") as target:
                while block := stream.read(_BLOCK):
                    size += len(block)
                    if size > max_bytes:
                        raise file_too_large(max_bytes)
                    target.write(block)
            if size == 0:
                raise AppError(400, "empty_file", "The file is empty.")
        except BaseException:
            path.unlink(missing_ok=True)
            raise
        return path, size

    def promote(self, temporary: Path, name: str) -> Path:
        return temporary.replace(self.path_for(name))

    def begin_delete(self, name: str) -> Path | None:
        """Set a file aside so the deletion can still be undone."""
        try:
            return self.path_for(name).replace(self.path_for(name + DELETING_SUFFIX))
        except FileNotFoundError:  # already gone; the record can still be removed
            return None
        except PermissionError:  # Windows: another program has the file open
            raise AppError(
                409, "file_in_use", "The file is in use. Close it and try again."
            ) from None

    def restore(self, set_aside: Path) -> None:
        set_aside.replace(set_aside.with_name(set_aside.name.removesuffix(DELETING_SUFFIX)))

    def leftovers(self, suffix: str) -> list[Path]:
        return list(self.root.glob(f"*{suffix}"))
