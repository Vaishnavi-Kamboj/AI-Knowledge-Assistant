
from pathlib import Path

from qdrant_client import QdrantClient, models
from langchain_huggingface import HuggingFaceEmbeddings
from langchain_qdrant import QdrantVectorStore


BASE_DIR = Path(__file__).resolve().parents[2]
QDRANT_PATH = BASE_DIR / "database" / "qdrant_db"
COLLECTION_NAME = "knowledge_assistant"

_client = None
_vector_store = None


def get_vector_store():

    global _client, _vector_store

    if _vector_store is not None:
        return _vector_store

    QDRANT_PATH.mkdir(parents=True, exist_ok=True)

    embeddings = HuggingFaceEmbeddings(
        model_name="sentence-transformers/all-MiniLM-L6-v2",
        model_kwargs={"device": "cpu"},
        encode_kwargs={"normalize_embeddings": True}
    )

    _client = QdrantClient(path=str(QDRANT_PATH))

    if not _client.collection_exists(COLLECTION_NAME):
        _client.create_collection(
            collection_name=COLLECTION_NAME,
            vectors_config=models.VectorParams(
                size=384,
                distance=models.Distance.COSINE
            )
        )

    _vector_store = QdrantVectorStore(
        client=_client,
        collection_name=COLLECTION_NAME,
        embedding=embeddings
    )

    return _vector_store


def store_chunks(chunks):

    if not chunks:
        return 0

    vector_store = get_vector_store()

    vector_store.add_documents(chunks)

    return len(chunks)

def get_all_document_metadata():
    """Retrieve and group Qdrant chunks by document_id."""

    vector_store = get_vector_store()

    documents = {}
    offset = None

    while True:
        points, next_offset = _client.scroll(
            collection_name=COLLECTION_NAME,
            limit=100,
            offset=offset,
            with_payload=True,
            with_vectors=False
        )

        for point in points:
            payload = point.payload or {}
            metadata = payload.get("metadata", {})

            document_id = metadata.get("document_id")

            if not document_id:
                continue

            if document_id not in documents:
                documents[document_id] = {
                    "document_id": document_id,
                    "filename": metadata.get("file_name", "Unknown"),
                    "source": metadata.get("source", ""),
                    "pages": set(),
                    "total_chunks": 0
                }

            documents[document_id]["total_chunks"] += 1

            page = metadata.get("page")
            if page is not None:
                documents[document_id]["pages"].add(page)

        if next_offset is None:
            break

        offset = next_offset

    for document in documents.values():
        document["total_pages"] = len(document["pages"])
        document["pages"] = sorted(document["pages"])

    return list(documents.values())


def delete_document_chunks(document_id: str):
    """Delete all Qdrant chunks belonging to a document."""

    get_vector_store()

    _client.delete(
        collection_name=COLLECTION_NAME,
        points_selector=models.FilterSelector(
            filter=models.Filter(
                must=[
                    models.FieldCondition(
                        key="metadata.document_id",
                        match=models.MatchValue(value=document_id)
                    )
                ]
            )
        ),
        wait=True
    )
