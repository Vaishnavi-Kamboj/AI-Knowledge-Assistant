
from pathlib import Path

from app.core.config import CHUNK_OVERLAP, CHUNK_SIZE
from app.rag_engine.ingestion.loader import load_uploaded_document
from app.rag_engine.ingestion.chunking import split_documents
from app.services.retrieval_service import invalidate_retrieval_pipeline
from app.services.vector_store import store_chunks


def process_uploaded_document(
    file_path: str | Path,
    document_id: str,
    original_filename: str
):

    documents = load_uploaded_document(
        file_path=file_path,
        document_id=document_id,
        original_filename=original_filename
    )

    chunks = split_documents(
        documents,
        chunk_size=CHUNK_SIZE,
        chunk_overlap=CHUNK_OVERLAP
    )

    # Store document chunks and embeddings in Qdrant
    stored_count = store_chunks(chunks)

    # Ensure BM25 & hybrid retrieval rebuild with the newly uploaded chunks
    invalidate_retrieval_pipeline()

    return {
        "document_id": document_id,
        "filename": original_filename,
        "total_pages": len(documents),
        "total_chunks": len(chunks),
        "stored_chunks": stored_count
    }
