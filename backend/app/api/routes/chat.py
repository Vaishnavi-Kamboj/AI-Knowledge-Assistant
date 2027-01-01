
import json
from uuid import uuid4

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field
from typing import Optional

from app.services.retrieval_service import retrieve_documents
from app.rag_engine.generation.llm import RAGGenerator

from app.services.database import (
    create_conversation,
    save_message,
    get_all_conversations,
    get_setting
)

router = APIRouter(
    prefix="/chat",
    tags=["Chat"]
)


class ChatRequest(BaseModel):
    question: str = Field(
        min_length=1,
        max_length=2000
    )
    conversation_id: Optional[str] = None


@router.post("/")
def chat(request: ChatRequest):

    question = request.question.strip()

    if not question:
        raise HTTPException(
            status_code=400,
            detail="Question cannot be empty"
        )

    try:
        # Check whether chat history is enabled
        save_history = (
            get_setting("save_chat_history", "true") == "true"
        )

        conversation_id = request.conversation_id

        if save_history:

            # Create a new conversation if no ID is provided
            if not conversation_id:

                conversation_id = str(uuid4())

                title = question[:60]

                if len(question) > 60:
                    title += "..."

                create_conversation(
                    conversation_id=conversation_id,
                    title=title
                )

            else:
                # Verify that the conversation exists
                conversations = get_all_conversations()

                conversation_exists = any(
                    item["id"] == conversation_id
                    for item in conversations
                )

                if not conversation_exists:
                    raise HTTPException(
                        status_code=404,
                        detail="Conversation not found"
                    )

            # Save user's question
            save_message(
                conversation_id=conversation_id,
                role="user",
                content=question
            )

        # Existing RAG retrieval pipeline
        retrieved_documents = retrieve_documents(
            query=question,
            top_k=5,
            fetch_k=10
        )

        # Generate answer using existing LLM
        generator = RAGGenerator()

        result = generator.generate_answer(
            query=question,
            retrieved_documents=retrieved_documents
        )

        answer = result["answer"]
        sources = result.get("sources", [])

        # Save AI response and sources
        if save_history:

            save_message(
                conversation_id=conversation_id,
                role="assistant",
                content=answer,
                sources=json.dumps(
                    sources,
                    ensure_ascii=False,
                    default=str
                )
            )

        return {
            "success": True,
            "conversation_id": conversation_id,
            "question": question,
            "answer": answer,
            "sources": sources,
            "model": result.get("model")
        }

    except HTTPException:
        raise

    except Exception as error:
        raise HTTPException(
            status_code=500,
            detail=f"Chat generation failed: {str(error)}"
        )
