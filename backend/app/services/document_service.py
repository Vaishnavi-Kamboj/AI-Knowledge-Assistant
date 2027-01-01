import logging
from pathlib import Path
from typing import Optional

from app.core.config import CHUNK_OVERLAP, CHUNK_SIZE
from app.rag_engine.ingestion.chunking import split_documents
from app.rag_engine.ingestion.loader import load_uploaded_document
from app.services.retrieval_service import invalidate_retrieval_pipeline
from app.services.vector_store import store_chunks

logger = logging.getLogger(__name__)


def process_uploaded_document(
    file_path: str | Path,
    document_id: str,
    original_filename: str,
    content_hash: Optional[str] = None,
    user_id: Optional[str] = None,
    conversation_id: Optional[str] = None,
):
    """Extract text, split into chunks, generate embeddings, and store in ChromaDB."""
    documents = load_uploaded_document(
        file_path=file_path,
        document_id=document_id,
        original_filename=original_filename,
    )

    chunks = split_documents(
        documents,
        chunk_size=CHUNK_SIZE,
        chunk_overlap=CHUNK_OVERLAP,
    )

    # Preserve optional association and deduplication metadata on every chunk
    for chunk in chunks:
        if chunk.metadata is None:
            chunk.metadata = {}
        if content_hash:
            chunk.metadata["content_hash"] = content_hash
        if user_id:
            chunk.metadata["user_id"] = str(user_id)
        if conversation_id:
            chunk.metadata["conversation_id"] = str(conversation_id)

    # Store document chunks, embeddings, and metadata in ChromaDB
    stored_count = store_chunks(chunks)

    # Ensure BM25 & hybrid retrieval rebuild with the newly uploaded chunks
    invalidate_retrieval_pipeline()

    logger.info(
        "Processed document '%s' (id=%s): %d pages, %d chunks stored.",
        original_filename,
        document_id,
        len(documents),
        stored_count,
    )

    return {
        "document_id": document_id,
        "filename": original_filename,
        "total_pages": len(documents),
        "total_chunks": len(chunks),
        "stored_chunks": stored_count,
    }
