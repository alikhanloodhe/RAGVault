from pydantic import BaseModel


class QueryRequest(BaseModel):
    query: str


class Citation(BaseModel):
    source_id: str
    score: float | None = None
    filename: str
    chunk_index: int
    text: str


class QueryTimings(BaseModel):
    retrieval_ms: int
    generation_ms: int
    total_ms: int


class QueryResponse(BaseModel):
    answer: str
    citations: list[Citation]
    timings: QueryTimings
    cache_hit: bool = False
