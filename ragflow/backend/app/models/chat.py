from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.models.document import FileType


class ChatRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    question: str = Field(max_length=1000)
    document_ids: list[UUID] | None = Field(default=None, max_length=50)

    @field_validator("question")
    @classmethod
    def not_blank(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("must not be blank")
        return value.strip()


class Citation(BaseModel):
    number: int  # as written in the answer, e.g. [2]
    document_id: UUID
    filename: str
    file_type: FileType
    chunk_index: int
    page_start: int | None  # physical PDF page; None for text files
    page_end: int | None
    text: str  # the cited passage, as extracted


class ChatResponse(BaseModel):
    answered: bool  # false: the answer is the "not found" message
    answer: str
    citations: list[Citation]
    model: str
    reranked: bool
    unindexed_documents: int
    pages: list[int] = []  # PDF pages the question named; read directly, not searched
    notice: str | None = None  # a limit or doubt the reader should know about
