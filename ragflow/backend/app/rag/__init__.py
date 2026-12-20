"""Retrieval-augmented generation pipeline.

Extraction, chunking, embeddings and retrieval. Code here must not import
FastAPI, SQLAlchemy or anything from ``app.api``, so the pipeline can be tested
and evaluated on its own. See ARCHITECTURE.md.
"""
