"""Assembles all API routes under the versioned prefix (see app.main)."""

from fastapi import APIRouter

from app.api.routes import auth, documents, health, query

api_router = APIRouter()

api_router.include_router(health.router, tags=["health"])
api_router.include_router(auth.router, prefix="/auth", tags=["auth"])
api_router.include_router(documents.router, prefix="/documents", tags=["documents"])
api_router.include_router(query.router, tags=["query"])
