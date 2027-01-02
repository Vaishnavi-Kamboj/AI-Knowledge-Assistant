import logging
import threading
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Optional

from langchain_core.documents import Document

from app.core.config import (
    COLLECTION_NAME,
    DEFAULT_TOP_K,
    EMBEDDING_BACKEND,
    EMBEDDING_DIMENSION,
    EMBEDDING_MODEL,
)
from app.services.chroma_client import (
    close_chroma_client,
    get_chroma_client,
    get_chroma_collection,
)

logger = logging.getLogger(__name__)

_lock = threading.RLock()
_embeddings = None
_UPSERT_BATCH_SIZE = 64
_GET_PAGE_SIZE = 200


class _ONNXEmbeddingsAdapter:
    """Lightweight 384-d all-MiniLM-L6-v2 embeddings via ChromaDB's ONNX runtime.

    Avoids loading PyTorch (~539 MB RSS), keeping upload and retrieval safely
    under Render Free Tier's 512 MB RAM limit while preserving 384-d vectors.
    """

    def __init__(self):
        from chromadb.utils.embedding_functions import ONNXMiniLM_L6_V2
        self._ef = ONNXMiniLM_L6_V2()

    def embed_documents(self, texts: list[str]) -> list[list[float]]:
        if not texts:
            return []
        raw_vectors = self._ef(texts)
        return [[float(x) for x in vec] for vec in raw_vectors]

    def embed_query(self, text: str) -> list[float]:
        raw_vectors = self._ef([text])
        return [float(x) for x in raw_vectors[0]]


def get_embeddings():
    """Lazily load embeddings (default: ONNX all-MiniLM-L6-v2, 384-d).

    Set EMBEDDING_BACKEND=torch to force PyTorch/HuggingFaceEmbeddings locally.
    """
    global _embeddings

    with _lock:
        if _embeddings is not None:
            return _embeddings

        if EMBEDDING_BACKEND == "torch":
            from langchain_huggingface import HuggingFaceEmbeddings

            logger.info("Loading PyTorch embedding model: %s", EMBEDDING_MODEL)
            _embeddings = HuggingFaceEmbeddings(
                model_name=EMBEDDING_MODEL,
                model_kwargs={"device": "cpu"},
                encode_kwargs={"normalize_embeddings": True},
            )
        else:
            logger.info("Loading lightweight ONNX embedding model: all-MiniLM-L6-v2")
            _embeddings = _ONNXEmbeddingsAdapter()

        return _embeddings


def get_vector_store():
    """Return the active ChromaDB collection (kept for backward compatibility)."""
    return get_chroma_collection(name=COLLECTION_NAME)


def close_vector_store():
    """Cleanly release the ChromaDB client and cached embedding model."""
    global _embeddings

    with _lock:
        close_chroma_client()
        _embeddings = None


def _sanitize_metadata(metadata: dict[str, Any] | None) -> dict[str, Any]:
    """Ensure metadata values conform to ChromaDB scalar types.

    Preserves document_id, chunk_id, file_name, source, page, content_hash,
    user_id, and conversation_id whenever present.
    """
    cleaned: dict[str, Any] = {}
    for key, value in (metadata or {}).items():
        if value is None:
            continue
        if isinstance(value, (str, int, float, bool)):
            cleaned[key] = value
        elif isinstance(value, Path):
            cleaned[key] = str(value)
        else:
            cleaned[key] = str(value)
    return cleaned


def _build_where_filter(
    document_ids: Optional[list[str]] = None,
    user_id: Optional[str] = None,
) -> Optional[dict[str, Any]]:
    """Build a ChromaDB `where` filter clause for document/user scoping."""
    clauses: list[dict[str, Any]] = []

    if document_ids is not None:
        unique_ids = list(dict.fromkeys(str(doc_id) for doc_id in document_ids if doc_id))
        if len(unique_ids) == 1:
            clauses.append({"document_id": unique_ids[0]})
        elif len(unique_ids) > 1:
            clauses.append({"document_id": {"$in": unique_ids}})

    if user_id:
        clauses.append({"user_id": str(user_id)})

    if not clauses:
        return None
    if len(clauses) == 1:
        return clauses[0]
    return {"$and": clauses}


def store_chunks(chunks: list[Document]) -> int:
    """Embed and upsert document chunks into ChromaDB in batches.

    Uses deterministic chunk IDs (`chunk_id` metadata) so re-ingesting the same
    document chunks updates existing vectors instead of creating duplicates.
    """
    if not chunks:
        return 0

    collection = get_chroma_collection(name=COLLECTION_NAME)
    embeddings_model = get_embeddings()

    ids: list[str] = []
    texts: list[str] = []
    metadatas: list[dict[str, Any]] = []

    for idx, chunk in enumerate(chunks):
        text = (chunk.page_content or "").strip()
        if not text:
            continue

        metadata = _sanitize_metadata(chunk.metadata)
        document_id = str(metadata.get("document_id") or "doc")
        chunk_id = str(metadata.get("chunk_id") or f"{document_id}_{idx}")
        metadata["chunk_id"] = chunk_id
        metadata["document_id"] = document_id

        ids.append(chunk_id)
        texts.append(text)
        metadatas.append(metadata)

    if not texts:
        return 0

    stored_count = 0

    for start in range(0, len(texts), _UPSERT_BATCH_SIZE):
        end = start + _UPSERT_BATCH_SIZE
        batch_ids = ids[start:end]
        batch_texts = texts[start:end]
        batch_metadatas = metadatas[start:end]

        batch_vectors = embeddings_model.embed_documents(batch_texts)

        for vec in batch_vectors:
            if len(vec) != EMBEDDING_DIMENSION:
                raise ValueError(
                    f"Embedding dimension mismatch: expected {EMBEDDING_DIMENSION}, got {len(vec)}"
                )

        with _lock:
            collection.upsert(
                ids=batch_ids,
                documents=batch_texts,
                embeddings=batch_vectors,
                metadatas=batch_metadatas,
            )

        stored_count += len(batch_ids)

    logger.info("Stored %d chunks in ChromaDB collection '%s'.", stored_count, COLLECTION_NAME)
    return stored_count


def get_all_chunks(
    document_ids: Optional[list[str]] = None,
    user_id: Optional[str] = None,
) -> list[Document]:
    """Load stored chunks and metadata from ChromaDB without loading embeddings."""
    if document_ids is not None and len(document_ids) == 0:
        return []

    collection = get_chroma_collection(name=COLLECTION_NAME)
    where_filter = _build_where_filter(document_ids=document_ids, user_id=user_id)

    documents: list[Document] = []
    offset = 0

    while True:
        with _lock:
            batch = collection.get(
                where=where_filter,
                limit=_GET_PAGE_SIZE,
                offset=offset,
                include=["documents", "metadatas"],
            )

        batch_ids = batch.get("ids") or []
        if not batch_ids:
            break

        batch_docs = batch.get("documents") or []
        batch_metas = batch.get("metadatas") or []

        for chunk_id, content, metadata in zip(batch_ids, batch_docs, batch_metas):
            if not content:
                continue
            meta = dict(metadata or {})
            meta.setdefault("chunk_id", chunk_id)
            documents.append(Document(page_content=content, metadata=meta))

        if len(batch_ids) < _GET_PAGE_SIZE:
            break

        offset += len(batch_ids)

    return documents


def similarity_search_with_score(
    query: str,
    top_k: int = DEFAULT_TOP_K,
    document_ids: Optional[list[str]] = None,
    user_id: Optional[str] = None,
) -> list[tuple[Document, float]]:
    """Run semantic cosine similarity search against ChromaDB.

    Returns `(Document, similarity_score)` pairs sorted highest similarity first
    (`similarity = 1 - cosine_distance`).
    """
    if not query or not query.strip():
        return []

    if document_ids is not None and len(document_ids) == 0:
        return []

    collection = get_chroma_collection(name=COLLECTION_NAME)
    with _lock:
        total_count = int(collection.count())

    if total_count == 0:
        return []

    embeddings_model = get_embeddings()
    query_vector = embeddings_model.embed_query(query)

    if len(query_vector) != EMBEDDING_DIMENSION:
        raise ValueError(
            f"Query embedding dimension mismatch: expected {EMBEDDING_DIMENSION}, got {len(query_vector)}"
        )

    where_filter = _build_where_filter(document_ids=document_ids, user_id=user_id)
    n_results = max(1, min(int(top_k), total_count))

    with _lock:
        results = collection.query(
            query_embeddings=[query_vector],
            n_results=n_results,
            where=where_filter,
            include=["documents", "metadatas", "distances"],
        )

    ids_list = (results.get("ids") or [[]])[0]
    docs_list = (results.get("documents") or [[]])[0]
    metas_list = (results.get("metadatas") or [[]])[0]
    dists_list = (results.get("distances") or [[]])[0]

    matches: list[tuple[Document, float]] = []
    for chunk_id, content, metadata, distance in zip(ids_list, docs_list, metas_list, dists_list):
        if not content:
            continue
        meta = dict(metadata or {})
        meta.setdefault("chunk_id", chunk_id)
        similarity = 1.0 - float(distance)
        matches.append((Document(page_content=content, metadata=meta), similarity))

    return matches


def find_document_by_hash(
    content_hash: str,
    existing_only: bool = True,
) -> Optional[dict[str, Any]]:
    """Return existing document metadata if an identical file hash is already indexed."""
    if not content_hash:
        return None

    for doc in get_all_document_metadata(existing_only=existing_only):
        if doc.get("content_hash") == content_hash:
            return doc

    return None


def get_all_document_metadata(existing_only: bool = False) -> list[dict[str, Any]]:
    """Retrieve and group ChromaDB chunks by document_id without loading embeddings."""
    collection = get_chroma_collection(name=COLLECTION_NAME)

    documents: dict[str, dict[str, Any]] = {}
    offset = 0

    while True:
        with _lock:
            batch = collection.get(
                limit=_GET_PAGE_SIZE,
                offset=offset,
                include=["metadatas"],
            )

        batch_ids = batch.get("ids") or []
        if not batch_ids:
            break

        batch_metas = batch.get("metadatas") or []

        for metadata in batch_metas:
            meta = metadata or {}
            document_id = meta.get("document_id")
            if not document_id:
                continue

            if document_id not in documents:
                source = meta.get("source", "")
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
                    "filename": meta.get("file_name", "Unknown"),
                    "source": source,
                    "file_type": file_path.suffix.lower() if file_path else "",
                    "file_size": file_stat.st_size if file_stat else 0,
                    "uploaded_at": uploaded_at,
                    "uploaded_at_iso": uploaded_iso,
                    "file_exists": file_exists,
                    "content_hash": meta.get("content_hash"),
                    "user_id": meta.get("user_id"),
                    "conversation_id": meta.get("conversation_id"),
                    "pages": set(),
                    "total_chunks": 0,
                    "status": "Ready",
                }

            documents[document_id]["total_chunks"] += 1

            page = meta.get("page")
            if page is not None:
                documents[document_id]["pages"].add(page)

        if len(batch_ids) < _GET_PAGE_SIZE:
            break

        offset += len(batch_ids)

    result: list[dict[str, Any]] = []
    for document in documents.values():
        if existing_only and not document["file_exists"]:
            continue
        document["total_pages"] = len(document["pages"])
        document["pages"] = sorted(document["pages"])
        result.append(document)

    result.sort(
        key=lambda item: item["uploaded_at"] or 0,
        reverse=True,
    )

    return result


def delete_document_chunks(document_id: str) -> int:
    """Delete all ChromaDB vectors belonging to a document without loading embeddings."""
    if not document_id:
        return 0

    collection = get_chroma_collection(name=COLLECTION_NAME)

    with _lock:
        existing = collection.get(
            where={"document_id": document_id},
            include=[],
        )
        matched_ids = existing.get("ids") or []
        if not matched_ids:
            return 0

        collection.delete(where={"document_id": document_id})

    logger.info(
        "Deleted %d vectors for document_id=%s from ChromaDB collection '%s'.",
        len(matched_ids),
        document_id,
        COLLECTION_NAME,
    )
    return len(matched_ids)
