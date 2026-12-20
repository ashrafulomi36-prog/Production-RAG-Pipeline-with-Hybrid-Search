from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.models.document import FileType


class SearchRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    query: str = Field(max_length=1000)
    top_k: int = Field(default=5, ge=1, le=20)
    document_ids: list[UUID] | None = Field(default=None, max_length=50)

    @field_validator("query")
    @classmethod
    def not_blank(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("must not be blank")
        return value.strip()


class SearchResult(BaseModel):
    rank: int
    score: float  # fused rank score; the order, unless the response says reranked
    similarity: float | None = None  # cosine, if meaning-based search found it
    keyword_score: float | None = None  # BM25, if a query word matched
    rerank_score: float | None = None  # cross-encoder logit; only if reranked
    document_id: UUID
    filename: str
    file_type: FileType
    chunk_index: int
    page_start: int | None
    page_end: int | None
    char_start: int
    char_end: int
    text: str  # as extracted, never the normalised copy


class SearchResponse(BaseModel):
    results: list[SearchResult]
    model: str
    unindexed_documents: int  # not searchable (yet)
    reranked: bool = False  # false means hybrid search order
