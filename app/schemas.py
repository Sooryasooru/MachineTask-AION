"""Request and response shapes for the API. These match the brief exactly."""

from __future__ import annotations

from pydantic import BaseModel, Field


class Citation(BaseModel):
    """One cited chunk. `quote` must be an exact substring of that chunk."""

    doc_id: str
    chunk_id: str
    version: str
    quote: str


class AskResponse(BaseModel):
    """Body returned by POST /ask, for answers, refusals and errors alike."""

    answer: str
    refused: bool
    citations: list[Citation] = Field(default_factory=list)
    retrieved_chunk_ids: list[str] = Field(default_factory=list)
    latency_ms: int = 0
