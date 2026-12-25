"""Centralized application configuration.

Values come from process environment variables, then the repository root
``.env`` file, then the defaults below. No other module should read
``os.environ`` directly.
"""

import os
import re
from functools import lru_cache
from pathlib import Path
from typing import Annotated, Literal

from urllib.parse import quote, unquote

from pydantic import Field, SecretStr, field_validator, model_validator
from pydantic_settings import BaseSettings, NoDecode, SettingsConfigDict
from sqlalchemy.engine import make_url

REPO_ROOT = Path(__file__).resolve().parents[3]


def normalize_database_url(url: str) -> str:
    """Make a pasted PostgreSQL address safe to use, without ever printing it.

    Passwords with ``@ : / # ? *`` or a bracketed ``[placeholder]`` are the usual trouble: the
    credentials end at the LAST ``@``, and the password is percent-encoded so any character works.
    """
    match = re.match(r"^(?:postgres|postgresql)(?:\+\w+)?://(.*)$", url, re.DOTALL)
    if not match:
        return url  # SQLite or another database: leave it alone
    rest = match.group(1)
    if "@" not in rest:
        raise ValueError(
            "DATABASE_URL is incomplete: it must look like postgresql://USER:PASSWORD@HOST:PORT/postgres. "
            "Everything from the @ onward (the host, port and database) is missing."
        )
    auth, _, location = rest.rpartition("@")
    user, _, password = auth.partition(":")
    if password.startswith("[") and password.endswith("]"):
        password = password[1:-1]  # Supabase's template shows [YOUR-PASSWORD]: the brackets are not part of it
    user, password = quote(unquote(user), safe=""), quote(unquote(password), safe="")
    return f"postgresql+psycopg://{user}:{password}@{location}"


DEVELOPMENT_LIMITS = {
    "rate_limit_per_minute": 600,
    "upload_daily_quota": 500,
    "search_daily_quota": 5000,
    "chat_daily_quota": 1000,
    "demo_rate_limit_per_minute": 600,
    "demo_chat_daily_per_ip": 1000,
    "demo_search_daily_per_ip": 5000,
    "demo_chat_daily_budget": 10000,
}


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=REPO_ROOT / ".env",
        env_file_encoding="utf-8",
        env_ignore_empty=True,
        extra="ignore",
        hide_input_in_errors=True,  # a startup error must never print a password or key
    )

    app_name: str = "RAGFlow API"
    environment: Literal["development", "test", "production"] = "development"
    log_level: Literal["DEBUG", "INFO", "WARNING", "ERROR"] = "INFO"
    log_format: Literal["json", "console"] = "console"
    cors_origins: Annotated[list[str], NoDecode] = [
        "http://localhost:3000",
        "http://127.0.0.1:3000",
    ]
    # Host headers the API answers to; blocks DNS-rebinding requests.
    allowed_hosts: Annotated[list[str], NoDecode] = ["localhost", "127.0.0.1"]

    # Authentication. Tokens are verified on the server; the user id is the
    # verified ``sub`` claim and is never taken from the request body or URL.
    # HS256 secret (Supabase "JWT secret") and/or a JWKS URL for RS256/ES256 keys.
    auth_jwt_secret: SecretStr | None = None
    auth_jwks_url: str | None = None
    auth_audience: str = "authenticated"
    auth_issuer: str | None = None
    # User ids (token ``sub``) allowed to run maintenance such as an index rebuild.
    admin_user_ids: Annotated[list[str], NoDecode] = []

    # Abuse protection, per signed-in user. Quotas reset each UTC day.
    rate_limit_per_minute: int = Field(default=60, ge=1)
    upload_daily_quota: int = Field(default=20, ge=0)
    search_daily_quota: int = Field(default=200, ge=0)
    chat_daily_quota: int = Field(default=30, ge=0)  # each one calls Groq
    max_documents_per_user: int = Field(default=25, ge=1)

    # Public read-only demo workspace (see ``python -m app.seed_demo``). Its
    # documents belong to a reserved owner id that no real token may carry.
    demo_enabled: bool = True
    demo_owner_id: str = "demo-workspace"
    demo_dir: Path = Path(__file__).resolve().parents[2] / "demo_docs"
    demo_rate_limit_per_minute: int = Field(default=60, ge=1)  # per client address
    demo_chat_daily_per_ip: int = Field(default=10, ge=0)
    demo_search_daily_per_ip: int = Field(default=60, ge=0)
    demo_chat_daily_budget: int = Field(default=300, ge=0)  # all visitors together

    # Document ingestion. A relative DATA_DIR is taken from the repository root.
    data_dir: Path = REPO_ROOT / "backend" / "data"
    max_upload_mb: int = Field(default=10, ge=1, le=100)
    max_pdf_pages: int = Field(default=1000, ge=1)
    max_extracted_chars: int = Field(default=10_000_000, ge=1000)  # PDFs only
    # Measured in characters. About 1000 suits small embedding models.
    chunk_size: int = Field(default=1000, ge=100, le=8000)
    chunk_overlap: int = Field(default=150, ge=0)

    # Embeddings and indexing. See app/rag/embeddings.py for the profiles.
    embedding_profile: str = "e5-small-int8"
    embedding_batch_size: int = Field(default=4, ge=1, le=64)
    embedding_threads: int = Field(default=2, ge=1, le=16)
    indexing_worker: bool = True

    # Which ONNX file of the model repository to load. The defaults are x86-64
    # exports; on an ARM64 server pick a file that suits it (see docs/DEPLOYMENT.md)
    # and run ``python -m app.check_deploy``. Changing a file changes the index
    # fingerprint, so documents are indexed again.
    embedding_model_file: str | None = None
    reranker_model_file: str | None = None

    # Reorders the best hybrid results. See app/rag/reranking.py.
    reranker_enabled: bool = True
    rerank_candidates: int = Field(default=20, ge=1, le=50)

    # Unset means SQLite in data_dir. SecretStr keeps passwords out of logs.
    # A Supabase connection string works as is (postgresql://...).
    database_url: SecretStr | None = None

    # "pgvector" keeps vectors in PostgreSQL (Supabase); "qdrant" is the embedded/server store.
    vector_backend: Literal["qdrant", "pgvector"] = "qdrant"

    # Serverless mode (Vercel + Supabase): no disk, no background threads, no OCR.
    # Turned on automatically when the VERCEL environment variable is present.
    serverless: bool = False
    supabase_url: str | None = None
    supabase_service_key: SecretStr | None = None  # server only: it bypasses all access rules
    storage_bucket: str = "documents"
    index_step_seconds: float = Field(default=20.0, ge=1, le=120)  # embedding time per request
    ocr_enabled: bool = True
    # "server": Tesseract on this machine, run by the index worker. "browser": the visitor's
    # browser reads the pages (tesseract.js) and sends the text back; no OCR software is needed here.
    ocr_mode: Literal["server", "browser"] = "server"
    model_auto_download: bool = False  # fetch model files on first use instead of by command

    # Unset means embedded Qdrant in data_dir (one process only).
    qdrant_url: str | None = None
    qdrant_api_key: SecretStr | None = None

    # Chat answers. See app/rag/generation.py. Backend only: never sent to clients.
    groq_api_key: SecretStr | None = None
    llm_model: str = "openai/gpt-oss-120b"
    chat_top_k: int = Field(default=5, ge=1, le=10)  # passages given to the model

    @field_validator("cors_origins", "allowed_hosts", "admin_user_ids", mode="before")
    @classmethod
    def split_origins(cls, value: object) -> object:
        """Accept a comma-separated string, e.g. ``CORS_ORIGINS=a,b``."""
        if isinstance(value, str):
            return [item.strip().rstrip("/") for item in value.split(",") if item.strip()]
        return value

    @field_validator("data_dir")
    @classmethod
    def anchor_data_dir(cls, value: Path) -> Path:
        return (REPO_ROOT / value).resolve()

    @model_validator(mode="after")
    def check_overlap(self) -> "Settings":
        # Below half the chunk size, every chunk is guaranteed to move forward.
        if self.chunk_overlap >= self.chunk_size // 2:
            raise ValueError("CHUNK_OVERLAP must be less than half of CHUNK_SIZE")
        return self

    @model_validator(mode="after")
    def serverless_defaults(self) -> "Settings":
        """On Vercel everything lives in Supabase and the machine keeps nothing between requests."""
        if os.environ.get("VERCEL") and "serverless" not in self.model_fields_set:
            self.serverless = True
        if not self.serverless:
            return self
        defaults = {
            "indexing_worker": False,
            "ocr_enabled": True,
            "ocr_mode": "browser",
            "model_auto_download": True,
            "vector_backend": "pgvector",
            "reranker_enabled": False,  # a second model to fetch and run; opt in with RERANKER_ENABLED=true
        }
        for name, value in defaults.items():
            if name not in self.model_fields_set:
                setattr(self, name, value)
        if "data_dir" not in self.model_fields_set:
            self.data_dir = Path("/tmp/ragflow")  # the only writable place; models are cached here
        missing = [
            name
            for name, value in (
                ("DATABASE_URL", self.database_url),
                ("SUPABASE_URL", self.supabase_url),
                ("SUPABASE_SERVICE_KEY", self.supabase_service_key),
            )
            if not value
        ]
        if missing:
            raise ValueError("Serverless mode needs " + ", ".join(missing))
        return self

    @model_validator(mode="after")
    def check_database_url(self) -> "Settings":
        """Fail at start with a clear message, and never show the address or its password."""
        if not self.database_url:
            return self
        try:
            url = make_url(self.sqlalchemy_url)
            if url.get_backend_name() != "sqlite":
                url.port  # noqa: B018 - parsing the port is what fails on a malformed address
        except ValueError as error:
            if str(error).startswith("DATABASE_URL"):
                raise
            raise ValueError(
                "DATABASE_URL is malformed. Use the Supabase Transaction pooler address "
                "(postgresql://USER:PASSWORD@HOST:6543/postgres) and check that the port is a number."
            ) from None
        return self

    @model_validator(mode="after")
    def relax_limits_outside_production(self) -> "Settings":
        """Abuse limits protect a public site. While developing, they only get in the way,
        so limits you did not set yourself are generous unless ENVIRONMENT=production."""
        if self.environment != "production":
            for name, value in DEVELOPMENT_LIMITS.items():
                if name not in self.model_fields_set:
                    setattr(self, name, value)
        return self

    @model_validator(mode="after")
    def check_auth_configured(self) -> "Settings":
        # Fail closed: a public deployment must never start without a way to verify users.
        if self.environment == "production" and not (self.auth_jwt_secret or self.auth_jwks_url):
            raise ValueError("Set AUTH_JWT_SECRET or AUTH_JWKS_URL when ENVIRONMENT=production")
        return self

    @property
    def upload_dir(self) -> Path:
        return self.data_dir / "uploads"

    @property
    def max_upload_bytes(self) -> int:
        return self.max_upload_mb * 1024 * 1024

    @property
    def model_dir(self) -> Path:
        return self.data_dir / "models"

    @property
    def tessdata_dir(self) -> Path:
        return self.data_dir / "tessdata"  # optional OCR language data

    @property
    def qdrant_path(self) -> Path:
        return self.data_dir / "qdrant"

    @property
    def sqlalchemy_url(self) -> str:
        if self.database_url:
            return normalize_database_url(self.database_url.get_secret_value())
        return f"sqlite:///{(self.data_dir / 'ragflow.db').as_posix()}"


@lru_cache
def get_settings() -> Settings:
    return Settings()
