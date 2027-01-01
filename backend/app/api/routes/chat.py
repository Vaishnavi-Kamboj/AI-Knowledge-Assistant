import json
from typing import Optional
from uuid import uuid4

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from app.core.config import ALLOWED_EXTENSIONS, DEFAULT_TOP_K, UPLOAD_DIR
from app.rag_engine.generation.llm import RAGGenerator
from app.rag_engine.generation.router import QueryRouter
from app.services.database import (
    create_conversation,
    get_conversation_by_id,
    get_conversation_messages,
    get_setting,
    save_message,
)
from app.services.retrieval_service import (
    resolve_retrieval_params,
    retrieve_documents,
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
    document_ids: Optional[list[str]] = None


def _has_uploaded_files_on_disk() -> bool:
    """Lightweight check without initializing ChromaDB, embeddings, or BM25."""
    if not UPLOAD_DIR.exists():
        return False
    return any(
        path.is_file() and path.suffix.lower() in ALLOWED_EXTENSIONS
        for path in UPLOAD_DIR.iterdir()
    )


@router.post("/")
def chat(request: ChatRequest):

    question = request.question.strip()

    if not question:
        raise HTTPException(
            status_code=400,
            detail="Question cannot be empty"
        )

    try:
        save_history = (
            str(get_setting("save_chat_history", "true")).lower() == "true"
        )
        answer_style = str(get_setting("answer_style", "balanced")).lower()
        configured_top_k = get_setting("retrieval_top_k", str(DEFAULT_TOP_K))

        # Validate Groq credentials BEFORE creating/modifying a conversation in SQLite
        try:
            generator = RAGGenerator()
        except ValueError as config_error:
            raise HTTPException(
                status_code=503,
                detail=str(config_error)
            )

        conversation_id = request.conversation_id
        conversation_title = None
        conversation_history = []

        if save_history:
            if not conversation_id:
                conversation_id = str(uuid4())
                conversation_title = question[:60]
                if len(question) > 60:
                    conversation_title += "..."

                create_conversation(
                    conversation_id=conversation_id,
                    title=conversation_title
                )
            else:
                existing = get_conversation_by_id(conversation_id)

                if existing is None:
                    raise HTTPException(
                        status_code=404,
                        detail="Conversation not found"
                    )

                conversation_title = existing.get("title")
                conversation_history = get_conversation_messages(conversation_id)

            # Save user's question after reading prior history so current turn isn't duplicated
            save_message(
                conversation_id=conversation_id,
                role="user",
                content=question
            )

        # Lightweight check without touching ChromaDB/BM25/reranker
        has_documents = (
            bool(request.document_ids)
            if request.document_ids is not None
            else _has_uploaded_files_on_disk()
        )

        # Classify query intent using LLM-based router
        query_router = QueryRouter(client=generator.client, model=generator.model)
        route = query_router.classify(
            question=question,
            conversation_history=conversation_history,
            has_documents=has_documents,
        )

        print(
            f"[ChatRouter] intent={route.intent} "
            f"needs_retrieval={route.needs_retrieval} "
            f"is_follow_up={route.is_follow_up} "
            f"is_summary={route.is_summary} "
            f"classifier={route.classifier} "
            f"query={question[:80]!r}"
        )

        retrieval_triggered = False
        retrieval_query = None

        if route.intent == "general_conversation":
            result = generator.generate_conversation_answer(
                query=question,
                conversation_history=conversation_history,
                answer_style=answer_style,
                is_follow_up=route.is_follow_up,
            )

        elif route.intent == "general_knowledge":
            result = generator.generate_general_answer(
                query=question,
                conversation_history=conversation_history,
                answer_style=answer_style,
            )

        else:
            # On-demand RAG retrieval (ONLY for document-specific questions)
            if request.document_ids is not None and len(request.document_ids) == 0:
                reason = (
                    "none_selected"
                    if _has_uploaded_files_on_disk()
                    else "no_documents"
                )
                result = generator.generate_no_document_answer(
                    query=question,
                    reason=reason,
                    conversation_history=conversation_history,
                )
            else:
                retrieval_query = route.retrieval_query or question
                top_k, fetch_k = resolve_retrieval_params(
                    configured_top_k=configured_top_k,
                    is_summary=route.is_summary,
                    query=retrieval_query,
                )

                retrieved_documents = retrieve_documents(
                    query=retrieval_query,
                    top_k=top_k,
                    fetch_k=fetch_k,
                    document_ids=request.document_ids,
                )
                retrieval_triggered = True

                if retrieved_documents:
                    result = generator.generate_answer(
                        query=question,
                        retrieved_documents=retrieved_documents,
                        conversation_history=conversation_history,
                        answer_style=answer_style,
                        is_summary=route.is_summary,
                    )
                else:
                    reason = (
                        "no_matches"
                        if _has_uploaded_files_on_disk()
                        else "no_documents"
                    )
                    result = generator.generate_no_document_answer(
                        query=question,
                        reason=reason,
                        conversation_history=conversation_history,
                    )

        answer = result["answer"]
        sources = result.get("sources", [])
        mode = result.get("mode", "rag" if sources else "general")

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
            "conversation_title": conversation_title,
            "question": question,
            "answer": answer,
            "sources": sources,
            "model": result.get("model"),
            "mode": mode,
            "intent": route.intent,
            "retrieval_triggered": retrieval_triggered,
            "is_follow_up": route.is_follow_up,
            "retrieval_query": retrieval_query,
        }

    except HTTPException:
        raise

    except Exception as error:
        raise HTTPException(
            status_code=500,
            detail=f"Chat generation failed: {str(error)}"
        )
