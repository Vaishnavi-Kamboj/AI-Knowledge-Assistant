
import hashlib


class HybridRetriever:

    def __init__(self, sparse_retriever, dense_retriever, rrf_k=60):

        self.sparse_retriever = sparse_retriever
        self.dense_retriever = dense_retriever
        self.rrf_k = rrf_k

    # Generate a common identity for each chunk
    @staticmethod
    def get_chunk_key(content, metadata):

        source = metadata.get("source", "")
        page = metadata.get("page", "")

        unique_text = f"{source}|{page}|{content}"

        return hashlib.sha256(
            unique_text.encode("utf-8")
        ).hexdigest()

    
    def search(self, query, top_k=5, fetch_k=10):

        # Get results from both retrievers
        sparse_results = self.sparse_retriever.search(
            query, top_k=fetch_k
        )

        dense_results = self.dense_retriever.search(
            query, top_k=fetch_k
        )

        fused_results = {}

        # Track already processed chunks
        sparse_seen = set()
        dense_seen = set()

        # Process Sparse results
        sparse_rank = 0

        for result in sparse_results:

            content = result["content"]
            metadata = result["metadata"]

            chunk_key = self.get_chunk_key(content, metadata)

            # Skip duplicate chunks
            if chunk_key in sparse_seen:
                continue

            sparse_seen.add(chunk_key)
            sparse_rank += 1

            rrf_score = 1 / (self.rrf_k + sparse_rank)

            if chunk_key not in fused_results:

                fused_results[chunk_key] = {
                    "chunk_id": chunk_key[:12],
                    "content": content,
                    "metadata": metadata,
                    "rrf_score": 0.0
                }

            fused_results[chunk_key]["rrf_score"] += rrf_score

        # Process Dense results
        dense_rank = 0

        for doc, similarity_score in dense_results:

            chunk_key = self.get_chunk_key(
                doc.page_content,
                doc.metadata
            )

            # Skip duplicate chunks
            if chunk_key in dense_seen:
                continue

            dense_seen.add(chunk_key)
            dense_rank += 1

            rrf_score = 1 / (self.rrf_k + dense_rank)

            if chunk_key not in fused_results:

                fused_results[chunk_key] = {
                    "chunk_id": chunk_key[:12],
                    "content": doc.page_content,
                    "metadata": doc.metadata,
                    "rrf_score": 0.0
                }

            fused_results[chunk_key]["rrf_score"] += rrf_score

        # Sort by combined RRF score
        final_results = sorted(
            fused_results.values(),
            key=lambda result: result["rrf_score"],
            reverse=True
        )

        return final_results[:top_k]

