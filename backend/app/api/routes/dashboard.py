
from fastapi import APIRouter, HTTPException

from app.services.vector_store import get_all_document_metadata
from app.services.database import (
    get_all_conversations,
    get_dashboard_stats,
)

router = APIRouter(
    prefix="/dashboard",
    tags=["Dashboard"]
)


@router.get("/stats")
def get_dashboard_data():
    try:
        # Fetch existing documents from ChromaDB (consistent with /documents/)
        documents = get_all_document_metadata(existing_only=True)

        # Fetch conversations and accurate DB stats from SQLite
        conversations = get_all_conversations()
        db_stats = get_dashboard_stats()

        # Calculate document statistics
        total_documents = len(documents)
        processed_documents = sum(
            1 for document in documents
            if str(document.get("status", "Ready")).lower() == "ready"
        )
        total_pages = sum(
            document.get("total_pages", 0)
            for document in documents
        )
        total_chunks = sum(
            document.get("total_chunks", 0)
            for document in documents
        )

        # Prepare recent activity with normalized ISO timestamps
        recent_activity = []

        for document in documents:
            recent_activity.append({
                "type": "document",
                "title": document.get("filename", "Unknown document"),
                "description": f'{document.get("total_pages", 0)} pages indexed',
                "timestamp": document.get("uploaded_at_iso") or ""
            })

        for conversation in conversations:
            recent_activity.append({
                "type": "chat",
                "title": conversation.get("title", "New Chat"),
                "description": f'{conversation.get("message_count", 0)} messages',
                "timestamp": conversation.get("updated_at") or ""
            })

        recent_activity.sort(
            key=lambda item: item.get("timestamp") or "",
            reverse=True
        )
        recent_activity = recent_activity[:10]

        recent_documents = [
            {
                "document_id": doc["document_id"],
                "filename": doc["filename"],
                "file_type": doc["file_type"],
                "file_size": doc["file_size"],
                "total_pages": doc["total_pages"],
                "total_chunks": doc["total_chunks"],
                "uploaded_at": doc["uploaded_at"],
                "status": doc.get("status", "Ready"),
            }
            for doc in documents[:5]
        ]

        return {
            "success": True,
            "stats": {
                "total_documents": total_documents,
                "processed_documents": processed_documents,
                "total_pages": total_pages,
                "total_chunks": total_chunks,
                "total_chats": db_stats["total_conversations"],
                "total_messages": db_stats["total_messages"],
                "total_questions": db_stats["total_questions"],
                "chats_this_week": db_stats["chats_this_week"],
                "avg_sources_per_answer": db_stats["avg_sources_per_answer"],
            },
            "recent_documents": recent_documents,
            "recent_conversations": conversations[:5],
            "recent_activity": recent_activity,
        }

    except Exception as error:
        raise HTTPException(
            status_code=500,
            detail=f"Could not fetch dashboard data: {str(error)}"
        )
