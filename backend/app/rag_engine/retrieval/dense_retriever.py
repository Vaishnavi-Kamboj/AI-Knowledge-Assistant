
from pathlib import Path

from langchain_huggingface import HuggingFaceEmbeddings
from langchain_qdrant import QdrantVectorStore
from qdrant_client import QdrantClient, models


class DenseRetriever:

    def __init__(self):

        self.db_path = (
            Path(__file__).resolve().parents[3]
            / "database"
            / "qdrant_db"
        )
        self.db_path.mkdir(parents=True, exist_ok=True)

        self.collection_name = "knowledge_documents"

        self.embeddings = HuggingFaceEmbeddings(
            model_name="sentence-transformers/all-MiniLM-L6-v2",
            model_kwargs={"device": "cpu"},
            encode_kwargs={"normalize_embeddings": True}
        )

        self.client = QdrantClient(path=str(self.db_path))

        if not self.client.collection_exists(self.collection_name):
            vector_size = len(
                self.embeddings.embed_query("dimension check")
            )

            self.client.create_collection(
                collection_name=self.collection_name,
                vectors_config=models.VectorParams(
                    size=vector_size,
                    distance=models.Distance.COSINE
                )
            )

        self.vector_store = QdrantVectorStore(
            client=self.client,
            collection_name=self.collection_name,
            embedding=self.embeddings
        )

    def add_documents(self, documents):

        if not documents:
            return []

        return self.vector_store.add_documents(documents)

    def search(self, query, top_k=5):

        return self.vector_store.similarity_search_with_score(
            query,
            k=top_k
        )

    def close(self):
        self.client.close()
