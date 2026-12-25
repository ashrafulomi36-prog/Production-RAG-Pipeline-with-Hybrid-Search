from enum import StrEnum

from pydantic import BaseModel, ConfigDict


class IndexStatus(StrEnum):
    PENDING = "pending"
    INDEXING = "indexing"
    COMPLETED = "completed"
    FAILED = "failed"


class IndexState(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    status: IndexStatus
    indexed_chunks: int
    total_chunks: int
    error_message: str | None


class IndexOverview(BaseModel):
    model: str
    model_available: bool
    store: str  # "embedded" or "server"
    pending: int
    indexing: int
    completed: int
    failed: int
    problem: str | None
    # "worker": a background thread indexes. "on_demand": the app calls
    # POST /documents/{id}/index/step until the document is completed (serverless).
    index_mode: str = "worker"
    # Where OCR runs: "server", "browser" or "off".
    ocr_mode: str = "off"


class RebuildResult(BaseModel):
    queued: int
