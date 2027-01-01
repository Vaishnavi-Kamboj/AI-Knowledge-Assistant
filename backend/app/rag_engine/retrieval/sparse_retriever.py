import re
from rank_bm25 import BM25Okapi


class SparseRetriever:

    def __init__(self, documents):

        # Store all document chunks
        self.documents = documents or []

        # Tokenize every document
        self.tokenized_corpus = [
            self.tokenize(doc.page_content)
            for doc in self.documents
        ]

        # Initialize BM25 algorithm only when corpus is non-empty
        self.bm25 = (
            BM25Okapi(self.tokenized_corpus)
            if self.tokenized_corpus and any(self.tokenized_corpus)
            else None
        )

    @staticmethod
    def tokenize(text):

        # Convert text into lowercase words
        tokens = re.findall(r"\b\w+\b", (text or "").lower())

        return tokens

    def search(self, query, top_k=5):

        if not self.bm25 or not self.documents:
            return []

        # Tokenize user query
        tokenized_query = self.tokenize(query)

        if not tokenized_query:
            return []

        # Calculate BM25 relevance scores
        scores = self.bm25.get_scores(tokenized_query)

        # Sort documents according to their scores and exclude zero-match chunks
        ranked_indices = [
            idx
            for idx in sorted(
                range(len(scores)),
                key=lambda i: scores[i],
                reverse=True
            )
            if scores[idx] > 0.0
        ][:top_k]

        results = []

        # Prepare ranked search results
        for rank, idx in enumerate(ranked_indices, start=1):

            doc = self.documents[idx]
            metadata = doc.metadata or {}

            results.append({
                "chunk_id": metadata.get("chunk_id", f"chunk_{idx}"),
                "content": doc.page_content,
                "metadata": metadata,
                "score": float(scores[idx]),
                "rank": rank
            })

        return results
