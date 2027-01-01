
from typing import Optional
from uuid import uuid4

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from app.services.database import (
    clear_all_conversations,
    clone_conversation,
    create_conversation,
    delete_conversation,
    get_all_conversations,
    get_conversation_by_id,
    get_conversation_messages,
    update_conversation_title,
)

router = APIRouter(
    prefix="/conversations",
    tags=["Conversations"]
)


class ConversationCreate(BaseModel):
    title: str = Field(default="New Chat", min_length=1, max_length=200)


class ConversationUpdate(BaseModel):
    title: str = Field(min_length=1, max_length=200)


class ConversationCloneRequest(BaseModel):
    title: Optional[str] = Field(default=None, max_length=200)


@router.post("/")
def create_new_conversation(request: ConversationCreate):
    conversation_id = str(uuid4())

    try:
        create_conversation(
            conversation_id=conversation_id,
            title=request.title.strip() or "New Chat"
        )

        return {
            "success": True,
            "message": "Conversation created successfully",
            "conversation_id": conversation_id,
            "title": request.title.strip() or "New Chat"
        }

    except Exception as error:
        raise HTTPException(
            status_code=500,
            detail=f"Could not create conversation: {str(error)}"
        )


@router.get("/")
def list_conversations():
    try:
        conversations = get_all_conversations()

        return {
            "success": True,
            "total": len(conversations),
            "conversations": conversations
        }

    except Exception as error:
        raise HTTPException(
            status_code=500,
            detail=f"Could not fetch conversations: {str(error)}"
        )


@router.delete("/")
def remove_all_conversations():
    try:
        deleted_count = clear_all_conversations()

        return {
            "success": True,
            "message": "All conversations cleared successfully",
            "deleted_count": deleted_count
        }

    except Exception as error:
        raise HTTPException(
            status_code=500,
            detail=f"Could not clear conversations: {str(error)}"
        )


@router.get("/{conversation_id}")
def get_conversation(conversation_id: str):
    try:
        conversation = get_conversation_by_id(conversation_id)

        if conversation is None:
            raise HTTPException(
                status_code=404,
                detail="Conversation not found"
            )

        messages = get_conversation_messages(conversation_id)

        return {
            "success": True,
            "conversation": conversation,
            "messages": messages
        }

    except HTTPException:
        raise

    except Exception as error:
        raise HTTPException(
            status_code=500,
            detail=f"Could not fetch conversation: {str(error)}"
        )


@router.post("/{conversation_id}/open-in-new-chat")
def open_conversation_in_new_chat(
    conversation_id: str,
    request: Optional[ConversationCloneRequest] = None,
):
    """Clone an existing conversation into a new independent chat with full context."""
    new_conversation_id = str(uuid4())
    requested_title = request.title if request else None

    try:
        result = clone_conversation(
            source_conversation_id=conversation_id,
            new_conversation_id=new_conversation_id,
            title=requested_title,
        )

        if result is None:
            raise HTTPException(
                status_code=404,
                detail="Conversation not found"
            )

        if result.get("empty"):
            raise HTTPException(
                status_code=400,
                detail="Cannot open an empty conversation in a new chat"
            )

        conversation = result["conversation"]
        return {
            "success": True,
            "message": "Conversation opened in a new chat",
            "source_conversation_id": conversation_id,
            "conversation_id": conversation["id"],
            "conversation": conversation,
            "messages": result["messages"],
        }

    except HTTPException:
        raise

    except Exception as error:
        raise HTTPException(
            status_code=500,
            detail=f"Could not open conversation in a new chat: {str(error)}"
        )


@router.patch("/{conversation_id}")
def rename_conversation(
    conversation_id: str,
    request: ConversationUpdate
):
    try:
        clean_title = request.title.strip()
        if not clean_title:
            raise HTTPException(
                status_code=400,
                detail="Conversation title cannot be empty"
            )

        updated = update_conversation_title(
            conversation_id,
            clean_title
        )

        if not updated:
            raise HTTPException(
                status_code=404,
                detail="Conversation not found"
            )

        return {
            "success": True,
            "message": "Conversation renamed successfully",
            "conversation_id": conversation_id,
            "title": clean_title
        }

    except HTTPException:
        raise

    except Exception as error:
        raise HTTPException(
            status_code=500,
            detail=f"Could not rename conversation: {str(error)}"
        )


@router.delete("/{conversation_id}")
def remove_conversation(conversation_id: str):
    try:
        deleted = delete_conversation(conversation_id)

        if not deleted:
            raise HTTPException(
                status_code=404,
                detail="Conversation not found"
            )

        return {
            "success": True,
            "message": "Conversation deleted successfully",
            "conversation_id": conversation_id
        }

    except HTTPException:
        raise

    except Exception as error:
        raise HTTPException(
            status_code=500,
            detail=f"Could not delete conversation: {str(error)}"
        )
