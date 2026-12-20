"""Serverless mode: everything in Supabase (PostgreSQL + pgvector + Storage), nothing on disk.

Runs on a real PostgreSQL with pgvector (``pip install pgserver psycopg2-binary``) and a
fake of Supabase Storage's HTTP API. Skipped when pgserver is not installed.
"""

import logging
import re
from pathlib import Path
from uuid import UUID, uuid4

import httpx
import pytest
from fastapi.testclient import TestClient

from app.core.config import Settings
from app.main import create_app
from app.rag.pgvector_store import PgVectorStore
from app.rag.vector_store import VectorRecord
from app.services.remote_storage import SupabaseStorage
from tests.auth_helpers import SECRET, bearer
from tests.fakes import DIMENSIONS, FakeEmbedder

pgserver = pytest.importorskip("pgserver")
psycopg2 = pytest.importorskip("psycopg2")
logging.getLogger("pgserver").setLevel(logging.CRITICAL)

KEY = "service-key"
TEXT = ("Refunds are accepted within thirty days of purchase. " * 400).encode()


@pytest.fixture(scope="module")
def server(tmp_path_factory):
    instance = pgserver.get_server(tmp_path_factory.mktemp("pg"), cleanup_mode="stop")
    yield instance


@pytest.fixture
def database(server) -> str:
    """An empty database each test, with Supabase's two API roles present."""
    admin = psycopg2.connect(server.get_uri())
    admin.autocommit = True
    cursor = admin.cursor()
    cursor.execute("drop schema public cascade; create schema public;")
    for role in ("anon", "authenticated"):
        cursor.execute(f"do $$ begin if not exists (select from pg_roles where rolname='{role}') then create role {role} nologin; end if; end $$")
    cursor.execute("grant usage on schema public to anon, authenticated; "
                   "alter default privileges in schema public grant all on tables to anon, authenticated;")
    admin.close()
    return server.get_uri()


class FakeSupabase:
    """The few Storage endpoints the backend uses."""

    def __init__(self) -> None:
        self.objects: dict[str, bytes] = {}
        self.buckets: set[str] = set()
        self.fail_uploads = False

    def handler(self, request: httpx.Request) -> httpx.Response:
        assert request.headers["authorization"] == f"Bearer {KEY}", "the service key must be sent"
        path = request.url.path
        if path == "/storage/v1/bucket":
            bucket = request.read().decode()
            created = bucket not in self.buckets
            self.buckets.add(bucket)
            return httpx.Response(200 if created else 409, json={})
        name = re.match(r"/storage/v1/object/[^/]+/(.+)", path).group(1)
        if request.method == "POST":
            if self.fail_uploads:
                return httpx.Response(500, json={})
            self.objects[name] = request.read()
            return httpx.Response(200, json={})
        if request.method == "GET":
            if name not in self.objects:
                return httpx.Response(400, json={"error": "not_found"})
            return httpx.Response(200, content=self.objects[name])
        self.objects.pop(name, None)
        return httpx.Response(200, json={})


@pytest.fixture
def supabase() -> FakeSupabase:
    return FakeSupabase()


@pytest.fixture
def settings(tmp_path: Path, database: str) -> Settings:
    return Settings(
        _env_file=None,
        environment="test",
        serverless=True,
        database_url=database,
        supabase_url="https://project.supabase.co",
        supabase_service_key=KEY,
        data_dir=tmp_path / "tmp",
        allowed_hosts=["testserver"],
        cors_origins=["http://localhost:3000"],
        auth_jwt_secret=SECRET,
        admin_user_ids=["admin"],
        max_upload_mb=1,
    )


@pytest.fixture
def client(settings, supabase):
    http = httpx.Client(transport=httpx.MockTransport(supabase.handler), headers={"Authorization": f"Bearer {KEY}"})
    storage = SupabaseStorage(settings.supabase_url, settings.supabase_service_key, "documents", settings.upload_dir, http)
    with TestClient(create_app(settings, FakeEmbedder(), storage=storage)) as test_client:
        yield test_client


def as_user(client: TestClient, user: str) -> TestClient:
    other = TestClient(client.app)
    other.headers["authorization"] = bearer(user)["Authorization"]
    return other


def upload(client: TestClient, name: str = "refunds.txt", content: bytes = TEXT):
    return client.post("/api/documents", files={"file": (name, content, "text/plain")})


def finish_indexing(client: TestClient, document_id: str) -> dict:
    for _ in range(50):
        info = client.post(f"/api/documents/{document_id}/index/step").json()
        if info["index"]["status"] == "completed":
            return info
    raise AssertionError("indexing never finished")


# --- configuration -----------------------------------------------------------------


def test_serverless_needs_its_connections_and_turns_the_right_things_off(database):
    with pytest.raises(ValueError, match="DATABASE_URL, SUPABASE_URL, SUPABASE_SERVICE_KEY"):
        Settings(_env_file=None, serverless=True)
    settings = Settings(_env_file=None, serverless=True, database_url=database,
                        supabase_url="https://x.supabase.co", supabase_service_key=KEY)
    assert (settings.vector_backend, settings.indexing_worker) == ("pgvector", False)
    assert (settings.ocr_enabled, settings.ocr_mode) == (True, "browser")  # the visitor's browser reads the pages
    assert settings.model_auto_download and not settings.reranker_enabled
    assert str(settings.data_dir) == "/tmp/ragflow"
    assert settings.sqlalchemy_url.startswith("postgresql+psycopg://")


def test_running_on_vercel_switches_serverless_on_by_itself(monkeypatch, database):
    monkeypatch.setenv("VERCEL", "1")
    monkeypatch.setenv("DATABASE_URL", database)
    monkeypatch.setenv("SUPABASE_URL", "https://x.supabase.co")
    monkeypatch.setenv("SUPABASE_SERVICE_KEY", KEY)
    assert Settings(_env_file=None).serverless is True


def test_supabase_style_urls_are_accepted():
    for given in ("postgres://u:p@h:6543/postgres", "postgresql://u:p@h:6543/postgres"):
        assert Settings(_env_file=None, database_url=given).sqlalchemy_url == "postgresql+psycopg://u:p@h:6543/postgres"


# --- the vector store -----------------------------------------------------------------


def unit(position: int) -> list[float]:
    vector = [0.0] * DIMENSIONS
    vector[position] = 1.0
    return vector


def test_pgvector_store_searches_filters_and_cleans_up_like_qdrant(database):
    from app.db.session import build_engine

    engine = build_engine(Settings(_env_file=None, database_url=database).sqlalchemy_url)
    store = PgVectorStore(engine, "model-a", DIMENSIONS)
    one, two = uuid4(), uuid4()
    store.upsert([VectorRecord(one, 0, unit(1)), VectorRecord(one, 1, unit(2)), VectorRecord(two, 0, unit(1))])
    store.upsert([VectorRecord(one, 0, unit(1))])  # again: overwritten, not duplicated
    assert store.count(one) == 2 and store.complete_chunks(one) == 2

    hits = store.search(unit(1), 10)
    assert hits[0].score == pytest.approx(1.0) and {h.document_id for h in hits[:2]} == {one, two}
    assert [h.document_id for h in store.search(unit(1), 10, [two])] == [two]  # only the asked-for documents

    store.upsert([VectorRecord(one, 5, unit(3), window=0, windows=2)])  # one of two windows
    assert store.complete_chunks(one) == 2

    newer = PgVectorStore(engine, "model-b", DIMENSIONS)
    newer.upsert([VectorRecord(one, 0, unit(1))])
    assert store.search(unit(1), 10, [one]) and newer.count(one) == 1
    newer.delete_other_versions(one)  # model-a's vectors go, model-b's stay
    assert store.count(one) == 0 and newer.count(one) == 1
    newer.delete_document(one, from_index=0)
    assert newer.count(one) == 0 and newer.count(two) == 0 and store.count(two) == 1


# --- the whole app on Supabase -----------------------------------------------------------


def test_upload_index_search_preview_and_delete_all_through_supabase(client, supabase, settings):
    created = upload(client)
    assert created.status_code == 201, created.text
    document = created.json()
    name = f"{UUID(document['id']).hex}.txt"
    assert supabase.objects[name] == TEXT and supabase.buckets  # the file lives in Supabase Storage

    assert client.get("/api/index/status").json()["index_mode"] == "on_demand"
    assert document["index"]["status"] == "pending"  # nothing indexes in the background

    # Indexing advances only when asked, a few seconds at a time, and can be resumed.
    client.app.state.settings = settings.model_copy(update={"index_step_seconds": 0})
    first = client.post(f"/api/documents/{document['id']}/index/step").json()
    assert first["index"]["status"] == "indexing" and 0 < first["index"]["indexed_chunks"] < first["index"]["total_chunks"]
    done = finish_indexing(client, document["id"])
    assert done["index"]["indexed_chunks"] == done["index"]["total_chunks"]

    found = client.post("/api/search", json={"query": "refunds purchase"}).json()
    assert found["results"] and found["results"][0]["filename"] == "refunds.txt"

    # A new instance has no local copy: the preview is fetched from Storage.
    for cached in settings.upload_dir.glob("*.txt"):
        cached.unlink()
    assert client.get(f"/api/documents/{document['id']}/file").content == TEXT

    assert client.delete(f"/api/documents/{document['id']}").status_code == 204
    assert name not in supabase.objects
    assert client.app.state.vector_store.count(UUID(document["id"])) == 0
    assert client.post("/api/search", json={"query": "refunds"}).json()["results"] == []


def test_indexing_steps_are_private_to_the_owner(client):
    document = upload(client).json()
    stranger = as_user(client, "user-b")
    assert stranger.post(f"/api/documents/{document['id']}/index/step").status_code == 404
    assert stranger.get(f"/api/documents/{document['id']}/file").status_code == 404


def test_a_failed_upload_to_storage_leaves_nothing_behind(client, supabase):
    supabase.fail_uploads = True
    response = upload(client)
    assert (response.status_code, response.json()["error"]["code"]) == (503, "storage_unavailable")
    assert client.get("/api/documents").json()["total"] == 0


def test_the_backends_tables_are_closed_to_the_public_api(client, server):
    """Supabase serves public tables to anyone with the anon key unless access is closed."""
    upload(client)
    connection = psycopg2.connect(server.get_uri())
    connection.autocommit = True
    cursor = connection.cursor()
    for role in ("anon", "authenticated"):
        for table in ("documents", "document_chunks", "usage_counters", "chunk_vectors"):
            cursor.execute(f"set role {role}")
            with pytest.raises(psycopg2.errors.InsufficientPrivilege):
                cursor.execute(f'select * from "{table}"')
            cursor.execute("reset role")
    cursor.execute("select relrowsecurity from pg_class where relname = 'documents'")
    assert cursor.fetchone() == (True,)
    connection.close()


def test_the_administrator_loads_and_finishes_the_sample_documents(client, settings):
    admin = as_user(client, "admin")
    assert as_user(client, "user-b").post("/api/admin/demo/seed").status_code == 403
    assert client.get("/api/me").json() == {"id": "user-a", "is_admin": False}
    assert admin.get("/api/me").json()["is_admin"] is True

    seeded = admin.post("/api/admin/demo/seed").json()
    outcomes = {d["file"]: d["outcome"] for d in seeded["documents"]}
    assert outcomes["hybrid-retrieval-primer.pdf"] == "ready"
    assert outcomes["digital-safety-bn-ocr.pdf"] == "ready"
    assert seeded["remaining"] == 4
    ocr_document = seeded["ocr"][0]  # damaged Bengali text, waiting for the administrator's browser
    assert ocr_document["file"] == "digital-safety-bn-ocr.pdf"
    base = f"/api/admin/demo/documents/{ocr_document['id']}/ocr"
    assert as_user(client, "user-b").get(f"{base}/pages").status_code == 403
    assert admin.get(f"{base}/pages").json() == {"pages": [1, 2], "done": []}
    assert admin.put(f"{base}/pages/1", json={"text": "x"}).status_code == 409  # not started yet
    assert admin.post(f"{base}/start").json()["ocr"]["status"] == "running"
    assert admin.put(f"{base}/pages/3", json={"text": "x"}).status_code == 400  # not a damaged page
    assert admin.put(f"{base}/pages/1", json={"text": "পাসওয়ার্ড কমপক্ষে বারো অক্ষরের হওয়া উচিত।"}).status_code == 200
    assert admin.get(f"{base}/pages").json()["done"] == [1]
    last = admin.put(f"{base}/pages/2", json={"text": "ফিশিং চেনার তিনটি উপায় হলো সন্দেহজনক লিঙ্ক।"}).json()
    assert last["ocr"]["status"] == "completed"

    client.app.state.settings = settings.model_copy(update={"index_step_seconds": 5})
    for _ in range(40):
        if admin.post("/api/admin/demo/step").json()["remaining"] == 0:
            break
    else:
        raise AssertionError("the sample documents never finished indexing")

    visitor = TestClient(client.app)
    visitor.headers.pop("authorization")
    names = {d["original_filename"] for d in visitor.get("/api/demo/documents").json()["items"]}
    assert names == {"hybrid-retrieval-primer.pdf", "ai-introduction-bn.pdf", "retrieval-metrics.pdf", "digital-safety-bn-ocr.pdf"}
    repaired = visitor.post("/api/demo/search", json={"query": "ফিশিং চেনার তিনটি উপায়"}).json()["results"]
    assert any("সন্দেহজনক লিঙ্ক" in hit["text"] for hit in repaired)  # the OCR text replaced the damaged text
    hits = visitor.post("/api/demo/search", json={"query": "RRF constant k"}).json()["results"]
    assert "hybrid-retrieval-primer.pdf" in {h["filename"] for h in hits}  # the fake embedder is not semantic
    assert admin.post("/api/admin/demo/seed").json()["remaining"] == 0  # running it again changes nothing


def test_behind_vercel_the_visitor_address_comes_from_the_forwarded_header(client):
    guest = TestClient(client.app)
    guest.headers.pop("authorization")
    for _ in range(3):
        guest.get("/api/demo/documents", headers={"x-forwarded-for": "203.0.113.7, 10.0.0.1"})
    limiter = client.app.state.demo_rate_limiter
    assert "203.0.113.7" in limiter._hits and "testclient" not in limiter._hits
