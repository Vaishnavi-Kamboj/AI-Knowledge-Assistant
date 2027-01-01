
from sentence_transformers import CrossEncoder

from app.core.config import RERANKER_MODEL


class Reranker:

    def __init__(self):

        # Load the Cross-Encoder model
        self.model = CrossEncoder(
            RERANKER_MODEL,
            device="cpu"
        )

    def rerank(self, query, documents, top_k=5):

        if not documents:
            return []

        # Prepare query-document pairs
        pairs = [
            [query, doc["content"]]
            for doc in documents
        ]

        # Calculate relevance scores
        scores = self.model.predict(pairs)

        # Attach scores to documents
        reranked_results = []

        for doc, score in zip(documents, scores):

            result = doc.copy()

            result["rerank_score"] = float(score)

            reranked_results.append(result)

        # Sort by reranking score
        reranked_results.sort(
            key=lambda x: x["rerank_score"],
            reverse=True
        )

        # Return top relevant documents
        return reranked_results[:top_k]
