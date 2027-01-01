import re
import threading

from langchain_core.documents import Document
from qdrant_client import models

from app.core.config import (
    DEFAULT_FETCH_K,
    DEFAULT_TOP_K,
    MAX_CHUNK_OVERLAP_RATIO,
    MAX_TOP_K,
    MIN_TOP_K,
    RRF_K,
    SUMMARY_FETCH_K,
    SUMMARY_TOP_K,
)
from app.rag_engine.retrieval.hybrid_retriever import HybridRetriever
from app.rag_engine.retrieval.sparse_retriever import SparseRetriever
from app.services.vector_store import get_vector_store


class QdrantDenseRetriever:
    """Use the existing Qdrant collection for dense retrieval."""

    def __init__(self, vector_store, document_ids=None):
        self.vector_store = vector_store
        self.document_ids = document_ids

    def search(self, query, top_k=DEFAULT_TOP_K):
        search_filter = None

        if self.document_ids is not None:
            if not self.document_ids:
                return []
            search_filter = models.Filter(
                must=[
                    models.FieldCondition(
                        key="metadata.document_id",
                        match=models.MatchAny(any=list(self.document_ids))
                    )
                ]
            )

        return self.vector_store.similarity_search_with_score(
            query,
            k=top_k,
            filter=search_filter
        )


_pipeline_lock = threading.RLock()
_all_documents = None
_sparse_retriever = None
_dense_retriever = None
_hybrid_retriever = None
_reranker = None


def invalidate_retrieval_pipeline():
    """Clear cached BM25/hybrid index after document uploads or deletions."""
    global _all_documents
    global _sparse_retriever
    global _dense_retriever
    global _hybrid_retriever

    with _pipeline_lock:
        _all_documents = None
        _sparse_retriever = None
        _dense_retriever = None
        _hybrid_retriever = None


def _get_reranker():
    global _reranker
    with _pipeline_lock:
        if _reranker is None:
            # Lazy import so PyTorch / sentence-transformers only load on RAG queries
            from app.rag_engine.retrieval.reranker import Reranker
            _reranker = Reranker()
        return _reranker


def _clamp_top_k(value: int | None) -> int:
    try:
        num = int(value) if value is not None else DEFAULT_TOP_K
    except (TypeError, ValueError):
        num = DEFAULT_TOP_K
    return max(MIN_TOP_K, min(MAX_TOP_K, num))


def resolve_retrieval_params(
    configured_top_k: int = DEFAULT_TOP_K,
    is_summary: bool = False,
    query: str = "",
) -> tuple[int, int]:
    """Compute final (top_k, fetch_k) conservatively based on query scope.

    - Standard queries use the configured top_k (default 5).
    - Broad document summary/overview requests scale up to at least SUMMARY_TOP_K (8).
    - Initial per-retriever candidate count fetch_k scales to at least 2 * top_k
      (and at least DEFAULT_FETCH_K = 10) so the reranker has a healthy pool.
    """
    base_top_k = _clamp_top_k(configured_top_k)

    if is_summary:
        top_k = max(base_top_k, SUMMARY_TOP_K)
        fetch_k = max(SUMMARY_FETCH_K, top_k * 2)
    else:
        top_k = base_top_k
        fetch_k = max(DEFAULT_FETCH_K, top_k * 2)

    return top_k, fetch_k


def _tokenize_for_overlap(text: str) -> set[str]:
    return set(re.findall(r"\b\w+\b", (text or "").lower()))


def deduplicate_overlapping_chunks(
    chunks: list[dict],
    top_k: int,
    max_overlap: float = MAX_CHUNK_OVERLAP_RATIO,
    max_containment: float = 0.90,
) -> tuple[list[dict], int]:
    """Keep top-ranked chunks while removing exact or near-duplicate passages.

    Normal adjacent sliding-window overlap (e.g., ~100/500 chars) is preserved
    because its Jaccard similarity stays well below max_overlap (0.85).
    """
    selected = []
    selected_norms = set()
    selected_tokens = []
    removed_count = 0

    for item in chunks:
        content = item.get("content") or ""
        norm = HybridRetriever.normalize_text(content)
        if not norm or norm in selected_norms:
            removed_count += 1
            continue

        tokens = _tokenize_for_overlap(norm)
        is_near_dup = False
        if tokens:
            for prev_tokens in selected_tokens:
                if not prev_tokens:
                    continue
                inter = len(tokens & prev_tokens)
                union = len(tokens | prev_tokens)
                jaccard = inter / union if union else 0.0
                containment = inter / min(len(tokens), len(prev_tokens))
                if jaccard >= max_overlap or containment >= max_containment:
                    is_near_dup = True
                    break

        if is_near_dup:
            removed_count += 1
            continue

        selected.append(item)
        selected_norms.add(norm)
        selected_tokens.append(tokens)

        if len(selected) >= top_k:
            break

    return selected, removed_count


def load_retrieval_pipeline():
    """Load persisted chunks from Qdrant and build the BM25 + hybrid retrievers.

    Returns True when at least one chunk is available, False when empty.
    """
    global _all_documents
    global _sparse_retriever
    global _dense_retriever
    global _hybrid_retriever

    with _pipeline_lock:
        if _hybrid_retriever is not None and _all_documents is not None:
            return bool(_all_documents)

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
            metadata = payload.get("metadata", {}) or {}

            if content:
                documents.append(
                    Document(
                        page_content=content,
                        metadata=metadata
                    )
                )

        if not documents:
            _all_documents = []
            _sparse_retriever = None
            _dense_retriever = None
            _hybrid_retriever = None
            return False

        _all_documents = documents

        # Rebuild BM25 index from persisted chunks
        _sparse_retriever = SparseRetriever(documents)

        # Reuse existing Qdrant collection for dense retrieval
        _dense_retriever = QdrantDenseRetriever(vector_store)

        _hybrid_retriever = HybridRetriever(
            sparse_retriever=_sparse_retriever,
            dense_retriever=_dense_retriever,
            rrf_k=RRF_K,
        )

        print(f"Retrieval pipeline ready: {len(documents)} chunks loaded.")
        return True


def retrieve_documents(
    query,
    top_k=DEFAULT_TOP_K,
    fetch_k=None,
    document_ids=None,
    return_diagnostics=False,
):
    """Retrieve and rerank document chunks.

    - If document_ids is [] (explicitly empty), return [] (general chat mode).
    - If document_ids is a non-empty list, scope retrieval to those documents.
    - If document_ids is None, search across all indexed documents.
    - Both BM25 and dense search fetch `fetch_k` candidates; ALL unique fused
      candidates (up to 2 * fetch_k) enter the Cross-Encoder reranker, and the
      final `top_k` deduplicated chunks are selected AFTER reranking.
    """
    top_k = _clamp_top_k(top_k)
    effective_fetch_k = (
        max(DEFAULT_FETCH_K, top_k * 2)
        if fetch_k is None
        else max(top_k, int(fetch_k))
    )

    if document_ids is not None and len(document_ids) == 0:
        return ([], {"skipped": True, "reason": "empty_document_ids"}) if return_diagnostics else []

    has_documents = load_retrieval_pipeline()

    if not has_documents or not _all_documents:
        return ([], {"skipped": True, "reason": "no_documents"}) if return_diagnostics else []

    if document_ids:
        selected_set = set(document_ids)
        scoped_docs = [
            doc for doc in _all_documents
            if (doc.metadata or {}).get("document_id") in selected_set
        ]

        if not scoped_docs:
            return ([], {"skipped": True, "reason": "no_matching_document_ids"}) if return_diagnostics else []

        vector_store = get_vector_store()
        hybrid = HybridRetriever(
            sparse_retriever=SparseRetriever(scoped_docs),
            dense_retriever=QdrantDenseRetriever(
                vector_store,
                document_ids=list(selected_set)
            ),
            rrf_k=RRF_K,
        )
    else:
        hybrid = _hybrid_retriever

    # Pass full union of unique BM25 + dense candidates (up to 2 * fetch_k) to reranker
    candidates, hybrid_stats = hybrid.search(
        query=query,
        top_k=max(top_k, effective_fetch_k * 2),
        fetch_k=effective_fetch_k,
        return_stats=True,
    )

    if not candidates:
        return ([], {**hybrid_stats, "final_count": 0}) if return_diagnostics else []

    reranker = _get_reranker()
    # Score ALL fused candidates, then deduplicate and slice final top_k AFTER reranking
    reranked_all = reranker.rerank(
        query=query,
        documents=candidates,
        top_k=len(candidates),
    )

    final_documents, overlap_removed = deduplicate_overlapping_chunks(
        reranked_all,
        top_k=top_k,
    )

    if return_diagnostics:
        diagnostics = {
            **hybrid_stats,
            "requested_top_k": top_k,
            "fetch_k": effective_fetch_k,
            "reranked_count": len(reranked_all),
            "overlap_removed": overlap_removed,
            "final_count": len(final_documents),
        }
        return final_documents, diagnostics

    return final_documents
