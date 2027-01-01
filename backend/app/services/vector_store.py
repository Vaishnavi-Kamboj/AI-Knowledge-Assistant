import threading
from datetime import datetime, timezone
from pathlib import Path

from qdrant_client import QdrantClient, models

from app.core.config import (
    COLLECTION_NAME,
    EMBEDDING_MODEL,
    QDRANT_PATH,
)

_lock = threading.RLock()
_client = None
_vector_store = None


def get_qdrant_client() -> QdrantClient:
    """Lazily open the embedded Qdrant client WITHOUT loading PyTorch/embeddings.

    Safe to call from concurrent FastAPI threadpool workers.
    """
    global _client

    with _lock:
        if _client is not None:
            return _client

        QDRANT_PATH.mkdir(parents=True, exist_ok=True)
        client = QdrantClient(path=str(QDRANT_PATH))

        if not client.collection_exists(COLLECTION_NAME):
            client.create_collection(
                collection_name=COLLECTION_NAME,
                vectors_config=models.VectorParams(
                    size=384,
                    distance=models.Distance.COSINE
                )
            )

        _client = client
        return _client


def get_vector_store():
    """Lazily initialize embeddings + QdrantVectorStore (shares the single QdrantClient)."""
    global _vector_store

    with _lock:
        if _vector_store is not None:
            return _vector_store

        # Import heavy ML libraries only when embedding/searching is actually needed
        from langchain_huggingface import HuggingFaceEmbeddings
        from langchain_qdrant import QdrantVectorStore

        client = get_qdrant_client()

        embeddings = HuggingFaceEmbeddings(
            model_name=EMBEDDING_MODEL,
            model_kwargs={"device": "cpu"},
            encode_kwargs={"normalize_embeddings": True}
        )

        _vector_store = QdrantVectorStore(
            client=client,
            collection_name=COLLECTION_NAME,
            embedding=embeddings
        )

        return _vector_store


def close_vector_store():
    """Cleanly close the local Qdrant client on shutdown."""
    global _client, _vector_store

    with _lock:
        if _client is not None:
            try:
                _client.close()
            except Exception:
                pass

        _client = None
        _vector_store = None


def store_chunks(chunks):
    if not chunks:
        return 0

    vector_store = get_vector_store()
    vector_store.add_documents(chunks)
    return len(chunks)


def get_all_document_metadata(existing_only: bool = False):
    """Retrieve and group Qdrant chunks by document_id without loading embeddings."""
    client = get_qdrant_client()

    if not client.collection_exists(COLLECTION_NAME):
        return []

    documents = {}
    offset = None

    while True:
        with _lock:
            points, next_offset = client.scroll(
                collection_name=COLLECTION_NAME,
                limit=100,
                offset=offset,
                with_payload=True,
                with_vectors=False
            )

        for point in points:
            payload = point.payload or {}
            metadata = payload.get("metadata", {}) or {}

            document_id = metadata.get("document_id")
            if not document_id:
                continue

            if document_id not in documents:
                source = metadata.get("source", "")
                file_path = Path(source) if source else None
                file_exists = bool(file_path and file_path.exists())
                file_stat = file_path.stat() if file_exists else None

                uploaded_at = file_stat.st_mtime if file_stat else None
                uploaded_iso = (
                    datetime.fromtimestamp(uploaded_at, tz=timezone.utc).isoformat()
                    if uploaded_at is not None
                    else None
                )

                documents[document_id] = {
                    "document_id": document_id,
                    "filename": metadata.get("file_name", "Unknown"),
                    "source": source,
                    "file_type": file_path.suffix.lower() if file_path else "",
                    "file_size": file_stat.st_size if file_stat else 0,
                    "uploaded_at": uploaded_at,
                    "uploaded_at_iso": uploaded_iso,
                    "file_exists": file_exists,
                    "pages": set(),
                    "total_chunks": 0,
                    "status": "Ready",
                }

            documents[document_id]["total_chunks"] += 1

            page = metadata.get("page")
            if page is not None:
                documents[document_id]["pages"].add(page)

        if next_offset is None:
            break

        offset = next_offset

    result = []
    for document in documents.values():
        if existing_only and not document["file_exists"]:
            continue
        document["total_pages"] = len(document["pages"])
        document["pages"] = sorted(document["pages"])
        result.append(document)

    result.sort(
        key=lambda item: item["uploaded_at"] or 0,
        reverse=True
    )

    return result


def delete_document_chunks(document_id: str):
    """Delete all Qdrant chunks belonging to a document without loading embeddings."""
    client = get_qdrant_client()

    if not client.collection_exists(COLLECTION_NAME):
        return

    with _lock:
        client.delete(
            collection_name=COLLECTION_NAME,
            points_selector=models.FilterSelector(
                filter=models.Filter(
                    must=[
                        models.FieldCondition(
                            key="metadata.document_id",
                            match=models.MatchValue(value=document_id)
                        )
                    ]
                )
            ),
            wait=True
        )
