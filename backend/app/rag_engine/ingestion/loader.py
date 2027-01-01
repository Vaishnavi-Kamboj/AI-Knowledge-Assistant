
import pymupdf
from pathlib import Path
from langchain_core.documents import Document


def load_uploaded_document(
    file_path: str | Path,
    document_id: str,
    original_filename: str
) -> list[Document]:

    file_path = Path(file_path)
    documents = []
    extension = file_path.suffix.lower()

    if extension == ".pdf":
        with pymupdf.open(file_path) as pdf:
            for page_number, page in enumerate(pdf, start=1):
                text = page.get_text("text").strip()

                if text:
                    documents.append(
                        Document(
                            page_content=text,
                            metadata={
                                "document_id": document_id,
                                "source": str(file_path),
                                "file_name": original_filename,
                                "page": page_number
                            }
                        )
                    )

    elif extension == ".txt":
        text = file_path.read_text(
            encoding="utf-8",
            errors="replace"
        ).strip()

        if text:
            documents.append(
                Document(
                    page_content=text,
                    metadata={
                        "document_id": document_id,
                        "source": str(file_path),
                        "file_name": original_filename,
                        "page": 1
                    }
                )
            )

    else:
        raise ValueError("Only PDF and TXT files are supported.")

    if not documents:
        raise ValueError("No readable text found in the uploaded document.")

    return documents
