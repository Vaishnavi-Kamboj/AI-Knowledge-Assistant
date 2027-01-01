import logging
import threading
from pathlib import Path
from typing import Optional

import chromadb
from chromadb.config import Settings

from app.core.config import CHROMA_PATH, COLLECTION_NAME

logger = logging.getLogger(__name__)

_lock = threading.RLock()
_client: Optional[chromadb.PersistentClient] = None
_client_path: Optional[Path] = None
_collection = None
_collection_name: Optional[str] = None


def get_chroma_client(path: str | Path | None = None) -> chromadb.PersistentClient:
    """Return a reusable chromadb.PersistentClient instance.

    Lazily creates the persistent directory and initializes the client without
    loading PyTorch or embedding models. Thread-safe across FastAPI workers.
    """
    global _client, _client_path, _collection, _collection_name

    target_path = Path(path or CHROMA_PATH).resolve()

    with _lock:
        if _client is not None and _client_path == target_path:
            return _client

        # If path changed (e.g. during isolated tests), close old reference first
        if _client is not None and _client_path != target_path:
            close_chroma_client()

        target_path.mkdir(parents=True, exist_ok=True)
        logger.info("Initializing ChromaDB PersistentClient at %s", target_path)

        client = chromadb.PersistentClient(
            path=str(target_path),
            settings=Settings(anonymized_telemetry=False),
        )

        _client = client
        _client_path = target_path
        _collection = None
        _collection_name = None
        return _client


def get_chroma_collection(
    name: str | None = None,
    path: str | Path | None = None,
):
    """Get or create the persistent ChromaDB collection using cosine distance."""
    global _collection, _collection_name

    target_name = (name or COLLECTION_NAME).strip() or "knowledge_documents"

    with _lock:
        client = get_chroma_client(path=path)

        if _collection is not None and _collection_name == target_name:
            return _collection

        collection = client.get_or_create_collection(
            name=target_name,
            metadata={"hnsw:space": "cosine"},
        )

        _collection = collection
        _collection_name = target_name
        logger.info(
            "ChromaDB collection ready: name=%s count=%d",
            collection.name,
            collection.count(),
        )
        return _collection


def get_collection_count(
    name: str | None = None,
    path: str | Path | None = None,
) -> int:
    """Return the number of vectors currently stored in the collection."""
    with _lock:
        collection = get_chroma_collection(name=name, path=path)
        return int(collection.count())


def check_chroma_health(
    name: str | None = None,
    path: str | Path | None = None,
) -> dict:
    """Verify ChromaDB connectivity and return basic non-secret metadata."""
    with _lock:
        collection = get_chroma_collection(name=name, path=path)
        return {
            "status": "connected",
            "vector_db": "ChromaDB",
            "path": str(_client_path),
            "collection": collection.name,
            "vector_count": int(collection.count()),
        }


def close_chroma_client():
    """Release cached ChromaDB client and collection references cleanly."""
    global _client, _client_path, _collection, _collection_name

    with _lock:
        if _client is not None:
            try:
                system = getattr(_client, "_system", None)
                if system is not None and hasattr(system, "stop"):
                    system.stop()
            except Exception as error:
                logger.warning("Error while stopping ChromaDB client: %s", error)

        _client = None
        _client_path = None
        _collection = None
        _collection_name = None
        logger.info("ChromaDB client references released.")
