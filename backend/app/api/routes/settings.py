
from fastapi import APIRouter, HTTPException
from typing import Any

from app.services.database import get_setting, save_setting

router = APIRouter(
    prefix="/settings",
    tags=["Settings"]
)

DEFAULT_SETTINGS = {
    "theme": "light",
    "language": "en",
    "streaming": "true",
    "save_chat_history": "true",
    "show_sources": "true"
}

ALLOWED_KEYS = set(DEFAULT_SETTINGS.keys())


def validate_setting(key: str, value: Any) -> str:
    if key not in ALLOWED_KEYS:
        raise HTTPException(
            status_code=400,
            detail=f"Unsupported setting key: {key}"
        )

    # Normalize boolean values
    if isinstance(value, bool):
        value = str(value).lower()
    else:
        value = str(value).lower() if key in [
            "streaming",
            "save_chat_history",
            "show_sources"
        ] else str(value)

    if len(value) > 500:
        raise HTTPException(
            status_code=400,
            detail=f"Setting value is too long: {key}"
        )

    if key == "theme" and value not in [
        "light", "dark", "system"
    ]:
        raise HTTPException(
            status_code=400,
            detail="Theme must be light, dark, or system"
        )

    if key in [
        "streaming",
        "save_chat_history",
        "show_sources"
    ] and value not in ["true", "false"]:
        raise HTTPException(
            status_code=400,
            detail=f"{key} must be true or false"
        )

    if key == "language" and value != "en":
        raise HTTPException(
            status_code=400,
            detail="Only English is currently supported"
        )

    return value


@router.get("/")
def fetch_settings():
    try:
        settings = {}

        for key, default_value in DEFAULT_SETTINGS.items():
            settings[key] = get_setting(key, default_value)

        return {
            "success": True,
            "settings": settings
        }

    except Exception as error:
        raise HTTPException(
            status_code=500,
            detail=f"Could not fetch settings: {str(error)}"
        )


@router.put("/")
def update_settings(request: dict[str, Any]):
    try:
        # Support both:
        # {"key": "theme", "value": "dark"}
        # {"theme": "dark", "streaming": true, ...}

        if "key" in request and "value" in request:
            updates = {
                request["key"]: request["value"]
            }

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
        validated_updates = {}

        for key, value in updates.items():
            validated_updates[key] = validate_setting(
                key, value
            )

        # Save validated settings
        for key, value in validated_updates.items():
            save_setting(key, value)

        return {
            "success": True,
            "message": "Settings updated successfully",
            "settings": validated_updates
        }

    except HTTPException:
        raise

    except Exception as error:
        raise HTTPException(
            status_code=500,
            detail=f"Could not update settings: {str(error)}"
        )
