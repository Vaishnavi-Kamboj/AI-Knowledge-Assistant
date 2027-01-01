
from pathlib import Path
from uuid import uuid4

from fastapi import APIRouter, UploadFile, File, HTTPException
from fastapi.responses import FileResponse

from app.core.config import (
    ALLOWED_EXTENSIONS,
    CHUNK_OVERLAP,
    CHUNK_SIZE,
    MAX_UPLOAD_SIZE_BYTES,
    MAX_UPLOAD_SIZE_MB,
    UPLOAD_DIR,
)
from app.services.document_service import process_uploaded_document
from app.services.retrieval_service import invalidate_retrieval_pipeline
from app.services.vector_store import (
    get_all_document_metadata,
    delete_document_chunks
)

router = APIRouter(prefix="/documents", tags=["Documents"])

UPLOAD_DIR.mkdir(parents=True, exist_ok=True)


def _serialize_document(document: dict) -> dict:
    return {
        "document_id": document["document_id"],
        "filename": document["filename"],
        "file_type": document["file_type"],
        "file_size": document["file_size"],
        "total_pages": document["total_pages"],
        "total_chunks": document["total_chunks"],
        "uploaded_at": document["uploaded_at"],
        "uploaded_at_iso": document["uploaded_at_iso"],
        "status": document.get("status", "Ready"),
        "chunk_size": CHUNK_SIZE,
        "chunk_overlap": CHUNK_OVERLAP,
    }


@router.post("/upload")
async def upload_document(file: UploadFile = File(...)):

    raw_filename = Path(file.filename or "").name.strip()
    extension = Path(raw_filename).suffix.lower()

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

    if len(content) > MAX_UPLOAD_SIZE_BYTES:
        raise HTTPException(
            status_code=413,
            detail=f"File exceeds the {MAX_UPLOAD_SIZE_MB} MB upload limit."
        )

    document_id = str(uuid4())
    file_path = UPLOAD_DIR / f"{document_id}{extension}"

    try:
        UPLOAD_DIR.mkdir(parents=True, exist_ok=True)
        file_path.write_bytes(content)

        result = process_uploaded_document(
            file_path=file_path,
            document_id=document_id,
            original_filename=raw_filename
        )

        return {
            "message": "Document uploaded and processed successfully!",
            "document_id": document_id,
            "filename": raw_filename,
            "file_type": extension,
            "file_size": len(content),
            "total_pages": result["total_pages"],
            "total_chunks": result["total_chunks"],
            "chunk_size": CHUNK_SIZE,
            "chunk_overlap": CHUNK_OVERLAP,
            "status": "Ready",
        }

    except Exception as error:
        try:
            delete_document_chunks(document_id)
            invalidate_retrieval_pipeline()
        except Exception:
            pass
        file_path.unlink(missing_ok=True)

        raise HTTPException(
            status_code=400,
            detail=f"Document processing failed: {str(error)}"
        )


@router.get("/")
def list_documents():

    try:
        stored_documents = get_all_document_metadata(existing_only=True)
        result = [_serialize_document(doc) for doc in stored_documents]

        return {
            "total_documents": len(result),
            "documents": result
        }

    except Exception as error:
        raise HTTPException(
            status_code=500,
            detail=f"Could not retrieve documents: {str(error)}"
        )


@router.get("/{document_id}")
def get_document(document_id: str):

    try:
        stored_documents = get_all_document_metadata(existing_only=True)
        document = next(
            (item for item in stored_documents if item["document_id"] == document_id),
            None
        )

        if document is None:
            raise HTTPException(
                status_code=404,
                detail="Document not found."
            )

        return {
            "success": True,
            "document": _serialize_document(document)
        }

    except HTTPException:
        raise

    except Exception as error:
        raise HTTPException(
            status_code=500,
            detail=f"Could not retrieve document: {str(error)}"
        )


@router.get("/{document_id}/file")
def view_document_file(document_id: str):

    try:
        stored_documents = get_all_document_metadata(existing_only=True)
        document = next(
            (item for item in stored_documents if item["document_id"] == document_id),
            None
        )

        if document is None:
            raise HTTPException(
                status_code=404,
                detail="Document not found."
            )

        file_path = Path(document["source"]).resolve()
        upload_root = UPLOAD_DIR.resolve()
        if not file_path.is_relative_to(upload_root):
            raise HTTPException(
                status_code=403,
                detail="Access to requested file path is not allowed."
            )
        if not file_path.exists() or not file_path.is_file():
            raise HTTPException(
                status_code=404,
                detail="Document file not found on server."
            )
        media_type = (
            "application/pdf"
            if file_path.suffix.lower() == ".pdf"
            else "text/plain; charset=utf-8"
        )

        return FileResponse(
            path=str(file_path),
            media_type=media_type,
            filename=document["filename"],
            content_disposition_type="inline",
        )

    except HTTPException:
        raise

    except Exception as error:
        raise HTTPException(
            status_code=500,
            detail=f"Could not open document file: {str(error)}"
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

        # Invalidate BM25 / hybrid cache so deleted chunks stop appearing
        invalidate_retrieval_pipeline()

        # Delete original uploaded file
        file_path = Path(document["source"])
        if file_path.exists():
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
