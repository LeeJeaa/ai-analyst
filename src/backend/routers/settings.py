"""
Settings routes.
"""
from pathlib import Path
import json
from typing import List

from fastapi import APIRouter
from pydantic import BaseModel

from src.backend.agents.model_selector import ModelSelector, ModelMode
from src.backend.core.api_errors import raise_api_error, success_response
from src.backend.core.config import settings

router = APIRouter(prefix="/settings", tags=["settings"])

MODEL_STATE_FILE = Path(settings.DATA_DIR) / "model" / "current_model.json"
model_selector = ModelSelector()


class ModelInfo(BaseModel):
    id: str
    name: str
    description: str
    parameters: str
    avg_response_time: float
    accuracy_score: float
    is_available: bool


class ModelsResponse(BaseModel):
    models: List[ModelInfo]


def _load_model_mode() -> str:
    if not MODEL_STATE_FILE.exists():
        return "fast"
    try:
        payload = json.loads(MODEL_STATE_FILE.read_text(encoding="utf-8"))
        return payload.get("mode", "fast")
    except Exception:
        return "fast"


def _save_model_mode(mode: str) -> None:
    MODEL_STATE_FILE.parent.mkdir(parents=True, exist_ok=True)
    MODEL_STATE_FILE.write_text(
        json.dumps({"mode": mode}, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )


try:
    model_selector.select_model(ModelMode(_load_model_mode()))
except Exception:
    pass


@router.get("/models", response_model=ModelsResponse)
async def get_available_models():
    models = model_selector.get_available_models()

    model_list = [
        ModelInfo(
            id=model["id"],
            name=model["name"],
            description=model["description"],
            parameters=model["parameters"],
            avg_response_time=model["avg_response_time"],
            accuracy_score=model["accuracy_score"],
            is_available=model["is_available"],
        )
        for model in models
    ]

    return ModelsResponse(models=model_list)


@router.get("/models/current")
async def get_current_model():
    return model_selector.get_current_model()


@router.post("/models/select/{model_id}")
async def select_model(model_id: str):
    try:
        mode = ModelMode(model_id)
        success, message = model_selector.select_model(mode)

        if not success:
            raise_api_error("BAD_REQUEST", message=message, details={"model_id": model_id})

        _save_model_mode(mode.value)
        return success_response(
            data={"current_model": model_selector.get_current_model()},
            message=message,
        )
    except ValueError:
        raise_api_error("INVALID_MODEL_ID", details={"model_id": model_id})
