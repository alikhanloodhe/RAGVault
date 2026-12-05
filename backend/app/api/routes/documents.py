import logging

from fastapi import APIRouter, BackgroundTasks, Depends, File, HTTPException, UploadFile
from sqlmodel import select
from sqlmodel.ext.asyncio.session import AsyncSession

from app.api.deps import get_current_user
from app.core.config import settings
from app.db.session import get_session
from app.models.models import User, UserDocument
from app.services.ingestion import process_document
from app.services.query_cache import invalidate_user_query_cache
from app.services.rag import rag_service

router = APIRouter()
logger = logging.getLogger(__name__)


@router.post("/upload", status_code=201)
async def upload_documents(
    background_tasks: BackgroundTasks,
    files: list[UploadFile] = File(...),
    session: AsyncSession = Depends(get_session),
    current_user: User = Depends(get_current_user),
):
    """Saves document metadata and queues each file for background ingestion."""
    if current_user.id is None:
        raise HTTPException(status_code=401, detail="Invalid authenticated user")

    uploaded_docs = []
    for file in files:
        content = await file.read()
        db_doc = UserDocument(
            user_id=current_user.id,
            filename=file.filename or "unknown_file",
            content_type=file.content_type or "text/plain",
            size_bytes=len(content),
            status="pending",
            vector_count=0,
        )
        session.add(db_doc)
        await session.commit()
        await session.refresh(db_doc)

        background_tasks.add_task(
            process_document,
            doc_id=db_doc.id,
            file_bytes=content,
            filename=db_doc.filename,
            content_type=db_doc.content_type,
            user_id=current_user.id,
        )
        uploaded_docs.append(db_doc)

    invalidate_user_query_cache(current_user.id)
    return {"message": f"Queued {len(files)} file(s) for ingestion.", "documents": uploaded_docs}


@router.get("/")
async def list_documents(
    session: AsyncSession = Depends(get_session),
    current_user: User = Depends(get_current_user),
):
    """Lists the current user's documents, newest first."""
    statement = select(UserDocument).where(UserDocument.user_id == current_user.id).order_by(UserDocument.id.desc())
    results = await session.execute(statement)
    return results.scalars().all()


@router.delete("/{document_id}")
async def delete_document(
    document_id: int,
    session: AsyncSession = Depends(get_session),
    current_user: User = Depends(get_current_user),
):
    """Deletes a document's metadata row and its vectors in Qdrant."""
    db_doc = await session.get(UserDocument, document_id)
    if not db_doc or db_doc.user_id != current_user.id:
        raise HTTPException(status_code=404, detail="Document not found")

    try:
        rag_service.delete_document_vectors(settings.QDRANT_COLLECTION, document_id)
    except Exception:
        logger.warning(
            "Failed to delete document vectors from Qdrant", extra={"document_id": document_id}, exc_info=True
        )

    await session.delete(db_doc)
    await session.commit()
    invalidate_user_query_cache(current_user.id)
    return {"message": f"Document #{document_id} and its associated vectors deleted."}
