
from langchain_text_splitters import RecursiveCharacterTextSplitter


def split_documents(
    documents,
    chunk_size=500,
    chunk_overlap=100
):
    text_splitter = RecursiveCharacterTextSplitter(
        chunk_size=chunk_size,
        chunk_overlap=chunk_overlap,
        length_function=len,
        separators=["\n\n", "\n", " ", ""]
    )

    chunks = text_splitter.split_documents(documents)

    for idx, chunk in enumerate(chunks):
        document_id = chunk.metadata.get("document_id", "doc")
        chunk.metadata["chunk_id"] = f"{document_id}_{idx}"

    return chunks
