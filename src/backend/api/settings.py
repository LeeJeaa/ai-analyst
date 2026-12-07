# src/backend/api/settings.py
"""Settings-related API endpoints for integration clients."""

from fastapi import APIRouter

from src.backend.core.config import settings

router = APIRouter(prefix="/api/v1/settings", tags=["系统设置"])


@router.get("/models")
async def list_models():
    """Return the available/default model configuration used by the backend."""
    default_model = getattr(settings, "OLLAMA_MODEL", None)
    base_url = getattr(settings, "OLLAMA_BASE_URL", None)

    models = []
    if default_model:
        models.append(
            {
                "id": default_model,
                "name": default_model,
                "provider": "ollama",
                "is_default": True,
                "available": True,
            }
        )

    return {
        "default_model": default_model,
        "base_url": base_url,
        "models": models,
    }
