import logging
from typing import Optional

from app.core.config import COLLECTION_NAME, DEFAULT_TOP_K
from app.services.chroma_client import close_chroma_client, get_chroma_collection
from app.services.vector_store import similarity_search_with_score, store_chunks

logger = logging.getLogger(__name__)


class DenseRetriever:
    """Reusable ChromaDB dense retriever backed by the shared connection module."""

    def __init__(self, collection_name: str = COLLECTION_NAME):
        self.collection_name = collection_name
        # Ensure persistent collection exists immediately without loading embeddings
        self.collection = get_chroma_collection(name=self.collection_name)

    def add_documents(self, documents):
        if not documents:
            return 0
        return store_chunks(documents)

    def search(
        self,
        query: str,
        top_k: int = DEFAULT_TOP_K,
        document_ids: Optional[list[str]] = None,
        user_id: Optional[str] = None,
    ):
        return similarity_search_with_score(
            query=query,
            top_k=top_k,
            document_ids=document_ids,
            user_id=user_id,
        )

    def close(self):
        close_chroma_client()
        logger.info("DenseRetriever closed.")
