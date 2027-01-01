
from uuid import uuid4

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from app.services.database import (
    create_conversation,
    get_all_conversations,
    get_conversation_messages,
    update_conversation_title,
    delete_conversation,
)

router = APIRouter(
    prefix="/conversations",
    tags=["Conversations"]
)


class ConversationCreate(BaseModel):
    title: str = Field(default="New Chat", min_length=1, max_length=200)


class ConversationUpdate(BaseModel):
    title: str = Field(min_length=1, max_length=200)


@router.post("/")
def create_new_conversation(request: ConversationCreate):
    conversation_id = str(uuid4())

    try:
        create_conversation(
            conversation_id=conversation_id,
            title=request.title
        )

        return {
            "success": True,
            "message": "Conversation created successfully",
            "conversation_id": conversation_id,
            "title": request.title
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


@router.get("/{conversation_id}")
def get_conversation(conversation_id: str):
    try:
        conversations = get_all_conversations()

        conversation = next(
            (
                item for item in conversations
                if item["id"] == conversation_id
            ),
            None
        )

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


@router.patch("/{conversation_id}")
def rename_conversation(
    conversation_id: str,
    request: ConversationUpdate
):
    try:
        updated = update_conversation_title(
            conversation_id,
            request.title.strip()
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
            "title": request.title.strip()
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
