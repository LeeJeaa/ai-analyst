"""History routes used by the frontend integration."""
from typing import Any, Dict, List, Optional

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel, Field

from src.backend.core.api_errors import raise_api_error
from src.backend.core.auth import AuthenticatedUser, require_user
from src.backend.services.history_api import (
    HistoryFilter,
    HistorySortField,
    PaginationParams,
    SortOrder,
    get_shared_history_manager,
)

router = APIRouter(prefix="/history", tags=["history"])

history_manager = get_shared_history_manager()


class HistoryResultPayload(BaseModel):
    final_conclusion: str = ""
    confidence_score: float = 0.0
    key_factors: List[str] = Field(default_factory=list)
    risk_level: Optional[str] = None
    recommendation: Optional[str] = None
    data_lineage: Dict[str, Any] = Field(default_factory=dict)
    data_quality: Dict[str, Any] = Field(default_factory=dict)
    financial_analysis: Optional[Dict[str, Any]] = None
    research_analysis: Optional[Dict[str, Any]] = None
    macro_analysis: Optional[Dict[str, Any]] = None
    judge_decision: Optional[Dict[str, Any]] = None
    simulation_results: Optional[Dict[str, Any]] = None
    simulation_summary: Optional[Dict[str, Any]] = None
    critique_report: Optional[Dict[str, Any]] = None
    quality_report: Optional[Dict[str, Any]] = None
    evidence_chain: List[Dict[str, Any]] = Field(default_factory=list)
    execution_trace: List[Dict[str, Any]] = Field(default_factory=list)
    agent_trace: List[Dict[str, Any]] = Field(default_factory=list)
    answer: Optional[str] = None


class SaveHistoryRequest(BaseModel):
    user_id: Optional[str] = None
    idempotency_key: Optional[str] = None
    query: str
    company_codes: List[str]
    user_type: str
    result: Dict[str, Any]


class SaveHistoryResponse(BaseModel):
    history_id: str
    message: str


class ToggleFavoriteRequest(BaseModel):
    is_favorite: Optional[bool] = None


class HistoryListResponse(BaseModel):
    total: int
    page: int
    size: int
    total_pages: int
    items: list


def _result_to_dict(result: Dict[str, Any]) -> Dict[str, Any]:
    payload = dict(result)
    return {
        "final_conclusion": str(payload.get("final_conclusion", "") or ""),
        "confidence_score": float(payload.get("confidence_score", 0.0) or 0.0),
        "key_factors": payload.get("key_factors", []) or [],
        "risk_level": payload.get("risk_level"),
        "recommendation": payload.get("recommendation"),
        "data_lineage": payload.get("data_lineage", {}) or {},
        "data_quality": payload.get("data_quality", {}) or {},
        "financial_analysis": payload.get("financial_analysis"),
        "research_analysis": payload.get("research_analysis"),
        "macro_analysis": payload.get("macro_analysis"),
        "judge_decision": payload.get("judge_decision"),
        "simulation_results": payload.get("simulation_results"),
        "simulation_summary": payload.get("simulation_summary"),
        "critique_report": payload.get("critique_report"),
        "quality_report": payload.get("quality_report"),
        "evidence_chain": payload.get("evidence_chain", []) or [],
        "execution_trace": payload.get("execution_trace", []) or [],
        "agent_trace": payload.get("agent_trace", []) or [],
        "answer": payload.get("answer"),
    }


def _history_result_to_dict(result: Any) -> Dict[str, Any]:
    return {
        "final_conclusion": result.final_conclusion,
        "confidence_score": result.confidence_score,
        "key_factors": result.key_factors,
        "risk_level": result.risk_level,
        "recommendation": result.recommendation,
        "data_lineage": result.data_lineage,
        "data_quality": result.data_quality,
        "financial_analysis": result.financial_analysis,
        "research_analysis": result.research_analysis,
        "macro_analysis": result.macro_analysis,
        "judge_decision": result.judge_decision,
        "simulation_results": result.simulation_results,
        "simulation_summary": result.simulation_summary,
        "critique_report": result.critique_report,
        "quality_report": result.quality_report,
        "evidence_chain": result.evidence_chain,
        "execution_trace": result.execution_trace,
        "agent_trace": result.agent_trace,
        "answer": result.answer,
    }


@router.post("/save", response_model=SaveHistoryResponse)
async def save_history(payload: SaveHistoryRequest, user: AuthenticatedUser = Depends(require_user)):
    record = history_manager.save_history(
        query=payload.query,
        company_codes=payload.company_codes,
        user_type=payload.user_type,
        result=_result_to_dict(payload.result),
        user_id=user.user_id,
        idempotency_key=payload.idempotency_key,
    )
    return SaveHistoryResponse(history_id=record.id, message="History saved.")


@router.get("/list", response_model=HistoryListResponse)
async def get_history_list(
    page: int = Query(1, ge=1),
    size: int = Query(20, ge=1, le=100),
    user_id: Optional[str] = Query(None),
    company_code: Optional[str] = Query(None),
    user_type: Optional[str] = Query(None),
    is_favorite: Optional[bool] = Query(None),
    search: Optional[str] = Query(None),
    user: AuthenticatedUser = Depends(require_user),
):
    result = history_manager.get_history_list(
        HistoryFilter(
            user_id=user.user_id,
            company_code=company_code,
            user_type=user_type,
            is_favorite=is_favorite,
            search_query=search,
        ),
        PaginationParams(
            page=page,
            size=size,
            sort_field=HistorySortField.CREATED_AT,
            sort_order=SortOrder.DESC,
        ),
    )

    items = [
        {
            "history_id": record.id,
            "query": record.query,
            "company_codes": record.company_codes,
            "user_type": record.user_type,
            "final_conclusion": record.result.final_conclusion,
            "confidence_score": record.result.confidence_score,
            "created_at": record.created_at,
            "is_favorite": record.is_favorite,
        }
        for record in result.items
    ]

    return HistoryListResponse(
        total=result.total,
        page=result.page,
        size=result.size,
        total_pages=result.total_pages,
        items=items,
    )


@router.get("/detail/{history_id}")
async def get_history_detail(history_id: str, user: AuthenticatedUser = Depends(require_user)):
    record = history_manager.get_history_detail(history_id, user_id=user.user_id)
    if not record:
        raise_api_error("HISTORY_NOT_FOUND", details={"history_id": history_id})

    return {
        "history_id": record.id,
        "query": record.query,
        "company_codes": record.company_codes,
        "user_type": record.user_type,
        "result": _history_result_to_dict(record.result),
        "created_at": record.created_at,
        "updated_at": record.updated_at,
        "is_favorite": record.is_favorite,
        "tags": record.tags,
        "notes": record.notes,
    }


@router.post("/favorite/{history_id}")
async def toggle_favorite(
    history_id: str,
    payload: ToggleFavoriteRequest | None = None,
    user: AuthenticatedUser = Depends(require_user),
):
    record = history_manager.get_history_detail(history_id, user_id=user.user_id)
    if not record:
        raise_api_error("HISTORY_NOT_FOUND", details={"history_id": history_id})

    desired = payload.is_favorite if payload else None
    if desired is not None and record.is_favorite == desired:
        return {"history_id": history_id, "is_favorite": record.is_favorite}

    success, is_favorite = history_manager.toggle_favorite(history_id, user_id=user.user_id)
    if not success:
        raise_api_error("HISTORY_NOT_FOUND", details={"history_id": history_id})

    return {"history_id": history_id, "is_favorite": is_favorite}


@router.delete("/{history_id}")
async def delete_history(history_id: str, user: AuthenticatedUser = Depends(require_user)):
    success = history_manager.delete_history(history_id, user_id=user.user_id)
    if not success:
        raise_api_error("HISTORY_NOT_FOUND", details={"history_id": history_id})

    return {"history_id": history_id, "message": "History deleted."}


@router.get("/favorites")
async def get_favorites(
    page: int = Query(1, ge=1),
    size: int = Query(20, ge=1, le=100),
    user_id: Optional[str] = Query(None),
    user: AuthenticatedUser = Depends(require_user),
):
    result = history_manager.get_history_list(
        HistoryFilter(user_id=user.user_id, is_favorite=True),
        PaginationParams(page=page, size=size),
    )

    return {
        "total": result.total,
        "page": result.page,
        "size": result.size,
        "total_pages": result.total_pages,
        "items": [
            {
                "history_id": record.id,
                "query": record.query,
                "company_codes": record.company_codes,
                "user_type": record.user_type,
                "final_conclusion": record.result.final_conclusion,
                "confidence_score": record.result.confidence_score,
                "created_at": record.created_at,
                "is_favorite": record.is_favorite,
            }
            for record in result.items
        ],
    }


@router.get("/reanalyze/{history_id}")
async def get_reanalyze_params(history_id: str, user: AuthenticatedUser = Depends(require_user)):
    record = history_manager.get_history_detail(history_id, user_id=user.user_id)
    if not record:
        raise_api_error("HISTORY_NOT_FOUND", details={"history_id": history_id})
    params = history_manager.reanalyze_params(history_id)
    if not params:
        raise_api_error("HISTORY_NOT_FOUND", details={"history_id": history_id})
    return params
