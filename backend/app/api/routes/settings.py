
import os
from typing import Any

from fastapi import APIRouter, HTTPException

from app.core.config import (
    CHUNK_OVERLAP,
    CHUNK_SIZE,
    COLLECTION_NAME,
    DEFAULT_FETCH_K,
    DEFAULT_TOP_K,
    EMBEDDING_BACKEND,
    EMBEDDING_MODEL,
    ENABLE_RERANKER,
    GROQ_MODEL,
    MAX_TOP_K,
    MAX_UPLOAD_SIZE_MB,
    MIN_TOP_K,
    RERANKER_MODEL,
    RRF_K,
    SUMMARY_TOP_K,
    is_groq_configured,
)
from app.services.database import get_all_settings, save_setting

router = APIRouter(
    prefix="/settings",
    tags=["Settings"]
)

BOOLEAN_KEYS = {"streaming", "save_chat_history", "show_sources"}
INTEGER_KEYS = {"retrieval_top_k"}

DEFAULT_SETTINGS = {
    "theme": "system",
    "language": "en",
    "streaming": "true",
    "save_chat_history": "true",
    "show_sources": "true",
    "answer_style": "balanced",
    "citation_display": "expanded",
    "retrieval_top_k": str(DEFAULT_TOP_K),
}

ALLOWED_KEYS = set(DEFAULT_SETTINGS.keys())
ALLOWED_THEMES = {"light", "dark", "system"}
ALLOWED_ANSWER_STYLES = {"balanced", "concise", "detailed"}
ALLOWED_CITATION_DISPLAYS = {"expanded", "collapsed", "pages_only"}


def _serialize_settings(raw: dict[str, str]) -> dict[str, Any]:
    serialized: dict[str, Any] = {}
    for key, default_value in DEFAULT_SETTINGS.items():
        val = raw.get(key, default_value)
        if key in BOOLEAN_KEYS:
            serialized[key] = str(val).lower() == "true"
        elif key in INTEGER_KEYS:
            try:
                serialized[key] = int(val)
            except (TypeError, ValueError):
                serialized[key] = int(DEFAULT_SETTINGS[key])
        else:
            serialized[key] = val
    return serialized


def validate_setting(key: str, value: Any) -> str:
    if key not in ALLOWED_KEYS:
        raise HTTPException(
            status_code=400,
            detail=f"Unsupported setting key: {key}"
        )

    if isinstance(value, bool):
        value = str(value).lower()
    elif key in BOOLEAN_KEYS or key in {"theme", "answer_style", "citation_display", "language"}:
        value = str(value).strip().lower()
    else:
        value = str(value)

    if len(value) > 500:
        raise HTTPException(
            status_code=400,
            detail=f"Setting value is too long: {key}"
        )

    if key == "theme" and value not in ALLOWED_THEMES:
        raise HTTPException(
            status_code=400,
            detail="Theme must be light, dark, or system"
        )

    if key in BOOLEAN_KEYS and value not in {"true", "false"}:
        raise HTTPException(
            status_code=400,
            detail=f"{key} must be true or false"
        )

    if key == "language" and value != "en":
        raise HTTPException(
            status_code=400,
            detail="Only English is currently supported"
        )

    if key == "answer_style" and value not in ALLOWED_ANSWER_STYLES:
        raise HTTPException(
            status_code=400,
            detail="answer_style must be balanced, concise, or detailed"
        )

    if key == "citation_display" and value not in ALLOWED_CITATION_DISPLAYS:
        raise HTTPException(
            status_code=400,
            detail="citation_display must be expanded, collapsed, or pages_only"
        )

    if key == "retrieval_top_k":
        try:
            num = int(value)
        except (TypeError, ValueError):
            raise HTTPException(
                status_code=400,
                detail=f"retrieval_top_k must be an integer between {MIN_TOP_K} and {MAX_TOP_K}"
            )
        if not (MIN_TOP_K <= num <= MAX_TOP_K):
            raise HTTPException(
                status_code=400,
                detail=f"retrieval_top_k must be between {MIN_TOP_K} and {MAX_TOP_K}"
            )
        return str(num)

    return value


@router.get("/")
def fetch_settings():
    try:
        raw_settings = get_all_settings(DEFAULT_SETTINGS)

        return {
            "success": True,
            "settings": _serialize_settings(raw_settings)
        }

    except Exception as error:
        raise HTTPException(
            status_code=500,
            detail=f"Could not fetch settings: {str(error)}"
        )


@router.get("/info")
def fetch_runtime_info():
    """Return safe, non-secret configuration info for the UI."""
    model_name = os.getenv("GROQ_MODEL", GROQ_MODEL).strip()
    return {
        "success": True,
        "info": {
            "model": model_name or "Not configured",
            "groq_configured": is_groq_configured(),
            "embedding_model": EMBEDDING_MODEL,
            "embedding_backend": EMBEDDING_BACKEND,
            "reranker_model": RERANKER_MODEL,
            "reranker_enabled": ENABLE_RERANKER,
            "retrieval_pipeline": (
                "BM25 + ChromaDB Dense + RRF + Cross-Encoder Reranker"
                if ENABLE_RERANKER
                else "BM25 + ChromaDB Dense + RRF"
            ),
            "vector_db": "ChromaDB",
            "collection_name": COLLECTION_NAME,
            "chunk_size": CHUNK_SIZE,
            "chunk_overlap": CHUNK_OVERLAP,
            "default_top_k": DEFAULT_TOP_K,
            "default_fetch_k": DEFAULT_FETCH_K,
            "summary_top_k": SUMMARY_TOP_K,
            "min_top_k": MIN_TOP_K,
            "max_top_k": MAX_TOP_K,
            "rrf_k": RRF_K,
            "max_upload_size_mb": MAX_UPLOAD_SIZE_MB,
        }
    }


@router.put("/")
def update_settings(request: dict[str, Any]):
    try:
        # Support:
        # {"key": "theme", "value": "dark"}
        # {"settings": {"theme": "dark", ...}}
        # {"theme": "dark", "answer_style": "concise", ...}
        if "key" in request and "value" in request:
            updates = {request["key"]: request["value"]}
        elif isinstance(request.get("settings"), dict):
            updates = request["settings"]
        else:
            updates = request

        if not updates:
            raise HTTPException(
                status_code=400,
                detail="No settings provided"
            )

        # Validate everything before saving
        validated_updates = {
            key: validate_setting(key, value)
            for key, value in updates.items()
        }

        # Save validated settings
        for key, value in validated_updates.items():
            save_setting(key, value)

        # Return full merged settings so frontend state stays consistent
        merged_settings = get_all_settings(DEFAULT_SETTINGS)

        return {
            "success": True,
            "message": "Settings updated successfully",
            "settings": _serialize_settings(merged_settings)
        }

    except HTTPException:
        raise

    except Exception as error:
        raise HTTPException(
            status_code=500,
            detail=f"Could not update settings: {str(error)}"
        )
