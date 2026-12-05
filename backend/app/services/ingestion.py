"""Document ingestion: parse, chunk, embed and index an uploaded file."""

import asyncio
import io
import logging
import uuid

from pypdf import PdfReader

from app.core.config import settings
from app.db.session import get_sessionmaker
from app.models.models import UserDocument
from app.services.chunker import text_chunker
from app.services.embeddings import embedding_service
from app.services.query_cache import invalidate_user_query_cache
from app.services.rag import rag_service

logger = logging.getLogger(__name__)


def extract_text(content_type: str, file_bytes: bytes) -> str:
    """Extracts text from an uploaded file. PDFs are parsed; anything else is decoded as UTF-8."""
    if content_type == "application/pdf":
        reader = PdfReader(io.BytesIO(file_bytes))
        text_content = ""
        for page in reader.pages:
            extracted = page.extract_text()
            if extracted:
                text_content += extracted + "\n"
        return text_content
    # Treat any other file format (txt, md, log, csv, json) as raw text
    return file_bytes.decode("utf-8", errors="ignore")


async def process_document(doc_id: int, file_bytes: bytes, filename: str, content_type: str, user_id: int) -> None:
    """Parses, chunks, embeds and upserts one document, updating its status row as it goes.

    CPU-bound steps run in worker threads to keep the event loop responsive.

    Args:
        doc_id: The ID of the UserDocument record.
        file_bytes: The raw document bytes.
        filename: Name of the uploaded file.
        content_type: MIME type (e.g. application/pdf).
        user_id: ID of the user owning the document.
    """
    async with get_sessionmaker()() as session:
        try:
            doc = await session.get(UserDocument, doc_id)
            if not doc:
                return

            doc.status = "processing"
            session.add(doc)
            await session.commit()
            await session.refresh(doc)

            text = await asyncio.to_thread(extract_text, content_type, file_bytes)
            if not text.strip():
                raise ValueError("Extracted text is empty or could not be parsed.")

            chunks = await asyncio.to_thread(text_chunker.chunk_text, text)
            if not chunks:
                raise ValueError("Document yielded 0 chunks.")

            embeddings = await asyncio.to_thread(embedding_service.get_embeddings, chunks)

            ids = [str(uuid.uuid4()) for _ in chunks]
            payloads = [
                {
                    "document_id": doc_id,
                    "user_id": user_id,
                    "filename": filename,
                    "chunk_index": i,
                    "text": chunk,
                }
                for i, chunk in enumerate(chunks)
            ]
            await asyncio.to_thread(
                rag_service.upsert_vectors,
                collection_name=settings.QDRANT_COLLECTION,
                ids=ids,
                vectors=embeddings,
                payloads=payloads,
            )

            doc.status = "completed"
            doc.vector_count = len(chunks)
            session.add(doc)
            await session.commit()
            invalidate_user_query_cache(user_id)
            logger.info(
                "Document processed",
                extra={"document_id": doc_id, "file_name": filename, "chunk_count": len(chunks)},
            )

        except Exception:
            logger.exception("Document ingest failed", extra={"document_id": doc_id, "file_name": filename})
            try:
                # Re-fetch in case the session was rolled back
                doc = await session.get(UserDocument, doc_id)
                if doc:
                    doc.status = "failed"
                    session.add(doc)
                    await session.commit()
            except Exception:
                logger.exception("Failed to mark document ingest as failed", extra={"document_id": doc_id})
