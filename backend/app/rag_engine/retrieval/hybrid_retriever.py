import hashlib
import re


class HybridRetriever:

    def __init__(self, sparse_retriever, dense_retriever, rrf_k=60):
        self.sparse_retriever = sparse_retriever
        self.dense_retriever = dense_retriever
        self.rrf_k = rrf_k

    @staticmethod
    def normalize_text(content: str) -> str:
        return re.sub(r"\s+", " ", (content or "")).strip().lower()

    # Generate a common identity for each chunk (deduplicates exact re-uploads too)
    @classmethod
    def get_chunk_key(cls, content, metadata=None):
        normalized = cls.normalize_text(content)
        return hashlib.sha256(normalized.encode("utf-8")).hexdigest()

    def search(self, query, top_k=5, fetch_k=10, return_stats=False):
        sparse_results = self.sparse_retriever.search(
            query, top_k=fetch_k
        )
        dense_results = self.dense_retriever.search(
            query, top_k=fetch_k
        )

        fused_results = {}
        sparse_seen = set()
        dense_seen = set()

        # Process Sparse (BM25) results
        sparse_rank = 0
        for result in sparse_results:
            content = result["content"]
            metadata = result["metadata"] or {}

            chunk_key = self.get_chunk_key(content, metadata)
            if chunk_key in sparse_seen:
                continue

            sparse_seen.add(chunk_key)
            sparse_rank += 1
            rrf_score = 1.0 / (self.rrf_k + sparse_rank)

            if chunk_key not in fused_results:
                fused_results[chunk_key] = {
                    "chunk_id": metadata.get("chunk_id") or chunk_key[:12],
                    "chunk_hash": chunk_key[:12],
                    "content": content,
                    "metadata": metadata,
                    "rrf_score": 0.0,
                    "sparse_rank": sparse_rank,
                    "sparse_score": float(result.get("score", 0.0)),
                    "dense_rank": None,
                    "dense_score": None,
                }
            else:
                fused_results[chunk_key]["sparse_rank"] = sparse_rank
                fused_results[chunk_key]["sparse_score"] = float(result.get("score", 0.0))

            fused_results[chunk_key]["rrf_score"] += rrf_score

        # Process Dense (ChromaDB vector) results
        dense_rank = 0
        for doc, similarity_score in dense_results:
            metadata = doc.metadata or {}
            chunk_key = self.get_chunk_key(doc.page_content, metadata)
            if chunk_key in dense_seen:
                continue

            dense_seen.add(chunk_key)
            dense_rank += 1
            rrf_score = 1.0 / (self.rrf_k + dense_rank)

            if chunk_key not in fused_results:
                fused_results[chunk_key] = {
                    "chunk_id": metadata.get("chunk_id") or chunk_key[:12],
                    "chunk_hash": chunk_key[:12],
                    "content": doc.page_content,
                    "metadata": metadata,
                    "rrf_score": 0.0,
                    "sparse_rank": None,
                    "sparse_score": None,
                    "dense_rank": dense_rank,
                    "dense_score": float(similarity_score),
                }
            else:
                fused_results[chunk_key]["dense_rank"] = dense_rank
                fused_results[chunk_key]["dense_score"] = float(similarity_score)

            fused_results[chunk_key]["rrf_score"] += rrf_score

        # Sort by combined RRF score
        sorted_results = sorted(
            fused_results.values(),
            key=lambda result: result["rrf_score"],
            reverse=True
        )

        final_results = sorted_results[:top_k] if top_k is not None else sorted_results

        if return_stats:
            stats = {
                "sparse_candidates": len(sparse_results),
                "dense_candidates": len(dense_results),
                "unique_fused_candidates": len(sorted_results),
                "returned_to_reranker": len(final_results),
            }
            return final_results, stats

        return final_results
