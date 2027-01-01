from app.services.chroma_client import check_chroma_health
from app.services.retrieval_service import retrieve_documents
from app.services.vector_store import close_vector_store

try:
    print("ChromaDB health:", check_chroma_health())
    results = retrieve_documents("What is machine learning?")

    print("\nRetrieved chunks:", len(results))

    for result in results:
        print("\nFile:", result["metadata"].get("file_name"))
        print("Page:", result["metadata"].get("page"))
        print("Rerank score:", result["rerank_score"])
        print("Content:", result["content"][:200])

except Exception as error:
    print("\nERROR:", repr(error))

finally:
    close_vector_store()
    print("\nChromaDB client closed.")
