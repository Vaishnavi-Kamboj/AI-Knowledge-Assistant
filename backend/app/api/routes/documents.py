
from pathlib import Path
from uuid import uuid4

from fastapi import APIRouter, UploadFile, File, HTTPException

from app.services.document_service import process_uploaded_document
from app.services.vector_store import (
    get_all_document_metadata,
    delete_document_chunks
)

router = APIRouter(prefix="/documents", tags=["Documents"])

UPLOAD_DIR = Path(__file__).resolve().parents[3] / "uploads"
UPLOAD_DIR.mkdir(parents=True, exist_ok=True)

ALLOWED_EXTENSIONS = {".pdf", ".txt"}


@router.post("/upload")
async def upload_document(file: UploadFile = File(...)):

    extension = Path(file.filename or "").suffix.lower()

    if extension not in ALLOWED_EXTENSIONS:
        raise HTTPException(
            status_code=400,
            detail="Only PDF and TXT files are supported."
        )

    content = await file.read()

    if not content:
        raise HTTPException(
            status_code=400,
            detail="Uploaded file is empty."
        )

    document_id = str(uuid4())
    file_path = UPLOAD_DIR / f"{document_id}{extension}"

    try:
        file_path.write_bytes(content)

        result = process_uploaded_document(
            file_path=file_path,
            document_id=document_id,
            original_filename=file.filename
        )

        return {
            "message": "Document uploaded and processed successfully!",
            "document_id": document_id,
            "filename": file.filename,
            "file_type": extension,
            "total_pages": result["total_pages"],
            "total_chunks": result["total_chunks"]
        }

    except Exception as error:
        file_path.unlink(missing_ok=True)

        raise HTTPException(
            status_code=400,
            detail=f"Document processing failed: {str(error)}"
        )


@router.get("/")
def list_documents():

    try:
        stored_documents = get_all_document_metadata()

        result = []

        for document in stored_documents:

            document_id = document["document_id"]
            source = document["source"]

            file_path = Path(source)

            if not file_path.exists():
                continue

            file_stat = file_path.stat()

            result.append({
                "document_id": document_id,
                "filename": document["filename"],
                "file_type": file_path.suffix.lower(),
                "file_size": file_stat.st_size,
                "total_pages": document["total_pages"],
                "total_chunks": document["total_chunks"],
                "uploaded_at": file_stat.st_mtime,
                "status": "Ready"
            })

        result.sort(
            key=lambda item: item["uploaded_at"],
            reverse=True
        )

        return {
            "total_documents": len(result),
            "documents": result
        }

    except Exception as error:
        raise HTTPException(
            status_code=500,
            detail=f"Could not retrieve documents: {str(error)}"
        )


@router.delete("/{document_id}")
def delete_document(document_id: str):

    try:
        stored_documents = get_all_document_metadata()

        document = next(
            (
                item for item in stored_documents
                if item["document_id"] == document_id
            ),
            None
        )

        if document is None:
            raise HTTPException(
                status_code=404,
                detail="Document not found."
            )

        # Delete chunks from Qdrant
        delete_document_chunks(document_id)

        # Delete original uploaded file
        file_path = Path(document["source"])
        file_path.unlink(missing_ok=True)

        return {
            "message": "Document deleted successfully.",
            "document_id": document_id
        }

    except HTTPException:
        raise

    except Exception as error:
        raise HTTPException(
            status_code=500,
            detail=f"Could not delete document: {str(error)}"
        )
