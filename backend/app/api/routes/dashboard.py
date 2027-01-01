
from datetime import datetime, timezone

from fastapi import APIRouter, HTTPException

from app.services.vector_store import get_all_document_metadata
from app.services.database import (
    get_all_conversations,
    get_conversation_messages
)

router = APIRouter(
    prefix="/dashboard",
    tags=["Dashboard"]
)


@router.get("/stats")
def get_dashboard_data():
    try:
        # Fetch documents from Qdrant
        documents = get_all_document_metadata()

        # Fetch conversations from SQLite
        conversations = get_all_conversations()

        # Calculate document statistics
        total_documents = len(documents)

        total_pages = sum(
            document.get("total_pages", 0)
            for document in documents
        )

        total_chunks = sum(
            document.get("total_chunks", 0)
            for document in documents
        )

        # Calculate chat statistics
        total_chats = len(conversations)

        total_messages = sum(
            conversation.get("message_count", 0)
            for conversation in conversations
        )

        # Prepare recent activity
        recent_activity = []

        for document in documents:
            recent_activity.append({
                "type": "document",
                "title": document.get("filename", "Unknown document"),
                "description": "Document uploaded",
                "timestamp": document.get("modified_at")
                    or document.get("uploaded_at")
                    or None
            })

        for conversation in conversations:
            recent_activity.append({
                "type": "chat",
                "title": conversation.get("title", "New Chat"),
                "description": (
                    f'{conversation.get("message_count", 0)} messages'
                ),
                "timestamp": conversation.get("updated_at")
            })

        # Sort activities by timestamp
        recent_activity.sort(
            key=lambda item: item.get("timestamp") or "",
            reverse=True
        )

        recent_activity = recent_activity[:10]

        return {
            "success": True,
            "stats": {
                "total_documents": total_documents,
                "total_pages": total_pages,
                "total_chunks": total_chunks,
                "total_chats": total_chats,
                "total_messages": total_messages
            },
            "recent_activity": recent_activity
        }

    except Exception as error:
        raise HTTPException(
            status_code=500,
            detail=f"Could not fetch dashboard data: {str(error)}"
        )
