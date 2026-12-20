"""Uploaded files in Supabase Storage, with a copy kept in /tmp while the instance lives.

The service key can read and write every file, so this runs only on the server. The
bucket is private: nothing is reachable without it. Files are named by the server
(``<document id>.<type>``), never by the user.
"""

from pathlib import Path

import httpx
from pydantic import SecretStr

from app.core.errors import AppError
from app.services.storage import DELETING_SUFFIX, PARTIAL_SUFFIX, FileStorage


class StorageUnavailable(AppError, OSError):
    """Supabase Storage failed. An OSError, so a half-made upload is rolled back."""

    def __init__(self) -> None:
        AppError.__init__(self, 503, "storage_unavailable", "File storage is unavailable. Try again shortly.")


class _RemoteDeletion:
    """A deletion that has not happened yet, mirroring the set-aside file of local storage."""

    def __init__(self, storage: "SupabaseStorage", name: str) -> None:
        self.storage, self.name = storage, name

    def unlink(self, missing_ok: bool = False) -> None:
        self.storage.delete_remote(self.name)


class SupabaseStorage(FileStorage):
    def __init__(self, url: str, key: SecretStr, bucket: str, cache: Path, client: httpx.Client | None = None) -> None:
        super().__init__(cache)
        secret = key.get_secret_value()
        self.base = f"{url.rstrip('/')}/storage/v1"
        self.bucket = bucket
        self.http = client or httpx.Client(
            timeout=30, headers={"Authorization": f"Bearer {secret}", "apikey": secret}
        )
        self._bucket_ready = False

    # --- the remote side ---
    def _ensure_bucket(self) -> None:
        if self._bucket_ready:
            return
        response = self.http.post(
            f"{self.base}/bucket", json={"id": self.bucket, "name": self.bucket, "public": False}
        )
        # 200 created; an existing bucket answers 400 or 409 ("Duplicate").
        if response.status_code not in (200, 400, 409):
            raise StorageUnavailable()
        self._bucket_ready = True

    def _object(self, name: str) -> str:
        return f"{self.base}/object/{self.bucket}/{name}"

    def _call(self, method: str, name: str, **kwargs) -> httpx.Response:
        try:
            self._ensure_bucket()
            return self.http.request(method, self._object(name), **kwargs)
        except httpx.HTTPError as error:
            raise StorageUnavailable() from error

    def delete_remote(self, name: str) -> None:
        response = self._call("DELETE", name)
        if response.status_code >= 400 and response.status_code != 404:
            raise StorageUnavailable()

    # --- the FileStorage interface ---
    def path_for(self, name: str) -> Path:
        local = super().path_for(name)
        if name.endswith((PARTIAL_SUFFIX, DELETING_SUFFIX)) or local.exists():
            return local
        response = self._call("GET", name)
        if response.status_code == 404 or response.status_code == 400:
            raise FileNotFoundError(name)
        if response.status_code >= 400:
            raise StorageUnavailable()
        local.write_bytes(response.content)  # kept for the life of this instance
        return local

    def promote(self, temporary: Path, name: str) -> Path:
        response = self._call(
            "POST",
            name,
            content=temporary.read_bytes(),
            headers={"x-upsert": "true", "Content-Type": "application/octet-stream"},
        )
        if response.status_code >= 400:
            raise StorageUnavailable()
        return temporary.replace(super().path_for(name))

    def begin_delete(self, name: str):
        super().path_for(name).unlink(missing_ok=True)
        return _RemoteDeletion(self, name)

    def restore(self, set_aside) -> None:  # nothing was removed yet
        return None

    def leftovers(self, suffix: str) -> list[Path]:
        return []  # requests are short; there is no crash to recover from
