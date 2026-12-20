"""Every test gets its own temporary database and upload directory."""

from collections.abc import Callable, Iterator
from pathlib import Path

import pymupdf
import pytest
from fastapi.testclient import TestClient

from app.core.config import Settings
from app.main import create_app
from tests.auth_helpers import SECRET, token


@pytest.fixture
def settings(tmp_path: Path) -> Settings:
    return Settings(
        _env_file=None,
        environment="test",
        data_dir=tmp_path / "data",
        database_url=f"sqlite:///{(tmp_path / 'test.db').as_posix()}",
        allowed_hosts=["testserver"],
        cors_origins=["http://localhost:3000"],
        auth_jwt_secret=SECRET,
        admin_user_ids=["admin"],
        max_upload_mb=1,
        chunk_size=200,
        chunk_overlap=40,
    )


@pytest.fixture(autouse=True)
def signed_in_by_default(monkeypatch: pytest.MonkeyPatch) -> None:
    """Test clients are signed in as ``user-a`` unless a test passes its own header."""
    original = TestClient.__init__

    def init(self: TestClient, *args: object, headers: dict | None = None, **kwargs: object):
        original(self, *args, headers={"Authorization": f"Bearer {token()}", **(headers or {})}, **kwargs)

    monkeypatch.setattr(TestClient, "__init__", init)


@pytest.fixture
def client(settings: Settings) -> Iterator[TestClient]:
    with TestClient(create_app(settings)) as test_client:
        yield test_client


@pytest.fixture
def make_pdf() -> Callable[..., bytes]:
    """Build a PDF with one page per argument; an empty string is a blank page."""

    def build(*pages: str, **save_options: object) -> bytes:
        with pymupdf.open() as document:
            for text in pages:
                page = document.new_page()
                if text:
                    page.insert_textbox(pymupdf.Rect(50, 50, 550, 780), text)
            return document.tobytes(**save_options)

    return build
