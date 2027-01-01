
from langchain_core.documents import Document

from app.services.vector_store import get_vector_store
from app.rag_engine.retrieval.sparse_retriever import SparseRetriever
from app.rag_engine.retrieval.hybrid_retriever import HybridRetriever
from app.rag_engine.retrieval.reranker import Reranker


class QdrantDenseRetriever:
    """Use the existing Qdrant collection for dense retrieval."""

    def __init__(self, vector_store):
        self.vector_store = vector_store

    def search(self, query, top_k=5):
        return self.vector_store.similarity_search_with_score(
            query,
            k=top_k
        )


_sparse_retriever = None
_dense_retriever = None
_hybrid_retriever = None
_reranker = None


def load_retrieval_pipeline():

    global _sparse_retriever
    global _dense_retriever
    global _hybrid_retriever
    global _reranker

    if _hybrid_retriever is not None:
        return

    vector_store = get_vector_store()

    client = vector_store.client
    collection_name = vector_store.collection_name

    # Load all stored chunks from Qdrant
    points, next_offset = client.scroll(
        collection_name=collection_name,
        limit=100,
        with_payload=True,
        with_vectors=False
    )

    all_points = list(points)

    while next_offset is not None:
        points, next_offset = client.scroll(
            collection_name=collection_name,
            limit=100,
            offset=next_offset,
            with_payload=True,
            with_vectors=False
        )
        all_points.extend(points)

    documents = []

    for point in all_points:
        payload = point.payload or {}

        content = payload.get("page_content", "")
        metadata = payload.get("metadata", {})

        if content:
            documents.append(
                Document(
                    page_content=content,
                    metadata=metadata
                )
            )

    if not documents:
        raise ValueError("No document chunks found in Qdrant.")

    # Rebuild BM25 index from persisted chunks
    _sparse_retriever = SparseRetriever(documents)

    # Reuse existing Qdrant collection for dense retrieval
    _dense_retriever = QdrantDenseRetriever(vector_store)

    _hybrid_retriever = HybridRetriever(
        sparse_retriever=_sparse_retriever,
        dense_retriever=_dense_retriever
    )

    _reranker = Reranker()

    print(f"Retrieval pipeline ready: {len(documents)} chunks loaded.")


def retrieve_documents(query, top_k=5, fetch_k=10):

    if _hybrid_retriever is None:
        load_retrieval_pipeline()

    candidates = _hybrid_retriever.search(
        query=query,
        top_k=top_k,
        fetch_k=fetch_k
    )

    reranked_documents = _reranker.rerank(
        query=query,
        documents=candidates,
        top_k=top_k
    )

    return reranked_documents
