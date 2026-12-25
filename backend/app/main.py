"""FastAPI application entry point: ``uvicorn app.main:app``."""

import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.middleware.trustedhost import TrustedHostMiddleware
from sqlalchemy.orm import sessionmaker

from app import __version__
from app.api.errors import register_error_handlers
from app.api.router import api_router
from app.core.auth import TokenVerifier
from app.core.config import Settings, get_settings
from app.core.ratelimit import RateLimiter
from app.core.logging import configure_logging
from app.core.middleware import RequestGuardMiddleware, add_request_logging
from app.db.migrate import ensure_schema, secure_for_supabase
from app.db.session import build_engine
from app.db.tables import Base
from app.rag.embeddings import Embedder
from app.rag.factory import build_embedder, build_reranker, build_vector_store
from app.rag.generation import Generator, GroqGenerator
from app.rag.extraction import PDF_LOCK
from app.rag.keyword import KeywordIndex
from app.rag.ocr import OcrEngine, TesseractOcr
from app.rag.reranking import Reranker
from app.rag.vector_store import VectorStore
from app.services.documents import DocumentService
from app.services.indexing import Indexer, IndexWorker, InlineWorker
from app.services.ocr_browser import BrowserOcr
from app.services.ocr import OcrRunner
from app.services.remote_storage import SupabaseStorage
from app.services.storage import FileStorage
from app.services.usage import UsageService

logger = logging.getLogger("app")


def create_app(
    settings: Settings | None = None,
    embedder: Embedder | None = None,
    vector_store: VectorStore | None = None,
    reranker: Reranker | None = None,
    generator: Generator | None = None,
    ocr_engine: OcrEngine | None = None,
    storage: FileStorage | None = None,
) -> FastAPI:
    settings = settings or get_settings()
    configure_logging(settings.log_level, settings.log_format)
    # Nothing loads yet: the models and Qdrant open on first use.
    embedder = embedder or build_embedder(settings)
    if settings.reranker_enabled:
        reranker = reranker or build_reranker(settings)
    else:
        reranker = None
    generator = generator or GroqGenerator(settings.groq_api_key, settings.llm_model)
    ocr_engine = ocr_engine or TesseractOcr(settings.tessdata_dir, PDF_LOCK)

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        engine = build_engine(settings.sqlalchemy_url, serverless=settings.serverless)
        Base.metadata.create_all(engine)  # creates missing tables
        ensure_schema(engine)  # adds columns that older databases lack
        app.state.session_factory = sessionmaker(engine, expire_on_commit=False)
        app.state.usage = UsageService(app.state.session_factory)
        if storage is not None:
            app.state.storage = storage
        elif settings.serverless:
            app.state.storage = SupabaseStorage(
                settings.supabase_url,
                settings.supabase_service_key,
                settings.storage_bucket,
                settings.upload_dir,
            )
        else:
            app.state.storage = FileStorage(settings.upload_dir)
            # Finish what a stopped process left half done. Serverless requests are short
            # and several instances run at once, so there is nothing to recover there.
            with app.state.session_factory() as session:
                DocumentService(session, app.state.storage, settings).recover()
        store = vector_store or build_vector_store(
            settings, embedder.fingerprint, embedder.dimensions, engine
        )
        if settings.vector_backend == "pgvector" and hasattr(store, "ensure"):
            store.ensure()
            secure_for_supabase(
                engine, [*Base.metadata.tables, "chunk_vectors"]
            )  # keep these tables out of Supabase's public API
        indexer = Indexer(
            app.state.session_factory,
            embedder,
            store,
            batch_size=settings.embedding_batch_size,
        )
        keywords = KeywordIndex()  # built on the first search
        ocr = OcrRunner(
            app.state.session_factory,
            ocr_engine,
            keywords,
            settings.upload_dir,
            settings,
            between_pages=indexer.clean_up,
        )
        worker = InlineWorker(indexer) if settings.serverless else IndexWorker(indexer, ocr)
        app.state.browser_ocr = BrowserOcr(app.state.session_factory, app.state.storage, keywords, settings)
        app.state.embedder, app.state.vector_store = embedder, store
        app.state.keyword_index = keywords
        app.state.ocr_engine, app.state.ocr = ocr_engine, ocr
        app.state.reranker = reranker
        app.state.generator = generator
        app.state.indexer, app.state.worker = indexer, worker
        if settings.indexing_worker:
            worker.start()
        logger.info("application started", extra={"environment": settings.environment})
        try:
            yield
        finally:
            worker.stop()
            store.close()
            engine.dispose()
            logger.info("application stopped")

    is_production = settings.environment == "production"
    app = FastAPI(
        title=settings.app_name,
        version=__version__,
        lifespan=lifespan,
        docs_url=None if is_production else "/docs",
        redoc_url=None,
        openapi_url=None if is_production else "/openapi.json",
    )
    app.state.settings = settings
    app.state.verifier = TokenVerifier(settings)
    app.state.rate_limiter = RateLimiter(settings.rate_limit_per_minute)
    app.state.demo_rate_limiter = RateLimiter(settings.demo_rate_limit_per_minute)
    register_error_handlers(app)
    # The last middleware added is the outermost layer.
    app.add_middleware(
        RequestGuardMiddleware,
        allowed_origins=settings.cors_origins,
        max_upload_bytes=settings.max_upload_bytes,
    )
    add_request_logging(app)
    # Loopback names are always accepted: the container health check and local tools
    # call the API as 127.0.0.1. A proxy never forwards those names from the internet.
    app.add_middleware(
        TrustedHostMiddleware, allowed_hosts=[*settings.allowed_hosts, "localhost", "127.0.0.1"]
    )
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins,
        allow_methods=["GET", "POST", "PUT", "DELETE"],
        allow_headers=["Content-Type", "Authorization"],
    )
    app.include_router(api_router)
    return app


app = create_app()
