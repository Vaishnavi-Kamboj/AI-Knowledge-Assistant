import re
from rank_bm25 import BM25Okapi


class SparseRetriever:

    def __init__(self, documents):

        # Store all document chunks
        self.documents = documents

        # Tokenize every document
        self.tokenized_corpus = [
            self.tokenize(doc.page_content)
            for doc in documents
        ]

        # Initialize BM25 algorithm
        self.bm25 = BM25Okapi(self.tokenized_corpus)

    @staticmethod
    def tokenize(text):

        # Convert text into lowercase words
        tokens = re.findall(r"\b\w+\b", text.lower())

        return tokens

    def search(self, query, top_k=5):

        # Tokenize user query
        tokenized_query = self.tokenize(query)

        # Calculate BM25 relevance scores
        scores = self.bm25.get_scores(tokenized_query)

        # Sort documents according to their scores
        ranked_indices = sorted(
            range(len(scores)),
            key=lambda idx: scores[idx],
            reverse=True
        )[:top_k]

        results = []

        # Prepare ranked search results
        for rank, idx in enumerate(ranked_indices, start=1):

            doc = self.documents[idx]

            results.append({
            "chunk_id": doc.metadata["chunk_id"],
            "content": doc.page_content,
            "metadata": doc.metadata,
            "score": float(scores[idx]),
            "rank": rank
            })

        return results
