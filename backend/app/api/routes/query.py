import json
import logging
import time

from fastapi import APIRouter, Depends, HTTPException

from app.api.deps import get_current_user
from app.core.config import settings
from app.models.models import User
from app.schemas.query import Citation, QueryRequest, QueryResponse, QueryTimings
from app.services.cache import cache_service
from app.services.llm import llm_service
from app.services.query_cache import build_query_cache_key
from app.services.rag import rag_service

router = APIRouter()
logger = logging.getLogger(__name__)


def build_citations(search_results: list[dict]) -> list[Citation]:
    """Maps raw search results to Citation objects, in retrieval order."""
    citations = []
    for result in search_results:
        payload = result.get("payload") or {}
        citations.append(
            Citation(
                source_id=str(result.get("id", "")),
                score=result.get("score"),
                filename=payload.get("filename", "unknown"),
                chunk_index=payload.get("chunk_index", 0),
                text=payload.get("text", ""),
            )
        )
    return citations


@router.get("/search")
async def search(query: str, limit: int = 3, current_user: User = Depends(get_current_user)):
    """Runs hybrid retrieval only (no generation), scoped to the current user."""
    return rag_service.search(query, collection_name=settings.QDRANT_COLLECTION, limit=limit, user_id=current_user.id)


@router.post("/query")
async def query(request: QueryRequest, current_user: User = Depends(get_current_user)) -> QueryResponse:
    """Answers a question: cache lookup, hybrid retrieval, grounded generation, cache write."""
    started_at = time.perf_counter()
    if current_user.id is None:
        raise HTTPException(status_code=401, detail="Invalid authenticated user")

    cache_key = build_query_cache_key(current_user.id, request.query)
    cached_payload = cache_service.get(cache_key)
    if cached_payload:
        try:
            cached_response = QueryResponse.model_validate_json(cached_payload)
            cached_response.cache_hit = True
            cached_response.timings.retrieval_ms = 0
            cached_response.timings.generation_ms = 0
            cached_response.timings.total_ms = round((time.perf_counter() - started_at) * 1000)
            logger.info("Query cache hit", extra={"user_id": current_user.id, "cache_key": cache_key})
            return cached_response
        except (ValueError, json.JSONDecodeError):
            logger.warning("Ignoring invalid cached query payload", extra={"cache_key": cache_key})
    else:
        logger.info("Query cache miss", extra={"user_id": current_user.id, "cache_key": cache_key})

    retrieval_started_at = time.perf_counter()
    search_results = rag_service.search(
        request.query, collection_name=settings.QDRANT_COLLECTION, limit=5, user_id=current_user.id
    )
    retrieval_ms = round((time.perf_counter() - retrieval_started_at) * 1000)

    context_items = [res["payload"] for res in search_results if res.get("payload")]
    citations = build_citations(search_results)

    generation_started_at = time.perf_counter()
    answer = llm_service.generate_answer(request.query, context_items)
    generation_ms = round((time.perf_counter() - generation_started_at) * 1000)

    response = QueryResponse(
        answer=answer,
        citations=citations,
        timings=QueryTimings(
            retrieval_ms=retrieval_ms,
            generation_ms=generation_ms,
            total_ms=round((time.perf_counter() - started_at) * 1000),
        ),
        cache_hit=False,
    )
    cache_service.set(cache_key, response.model_dump_json(), expire_seconds=settings.QUERY_CACHE_TTL_SECONDS)
    return response
