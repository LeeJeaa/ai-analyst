# src/backend/api/history.py
"""
历史记录相关路由，兼容新版与旧版路径。
"""
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query

from src.backend.core.auth import AuthenticatedUser, require_user

if __package__:
    from ..models.api_models import (
        QueryHistoryResponse,
        SaveHistoryRequest,
        HistoryDetailResponse,
    )
    from ..services.ab_interface import (
        save_query_history,
        get_query_history,
        get_query_history_detail,
        toggle_query_history_favorite,
        delete_query_history,
    )
else:  # pragma: no cover - support running from src/backend
    from models.api_models import (
        QueryHistoryResponse,
        SaveHistoryRequest,
        HistoryDetailResponse,
    )
    from services.ab_interface import (
        save_query_history,
        get_query_history,
        get_query_history_detail,
        toggle_query_history_favorite,
        delete_query_history,
    )

router = APIRouter(prefix="/api/v1/history", tags=["历史记录"])
legacy_router = APIRouter(prefix="/api/history", tags=["历史记录-兼容"])


def _save_history_impl(request: SaveHistoryRequest, user_id: str) -> int:
    return save_query_history(
        query_type=request.query_type,
        query_params=request.query_params,
        result_summary=request.result_summary,
        result_count=request.result_count,
        user_id=user_id,
        ip_address=request.ip_address,
        duration_ms=request.duration_ms,
        company_code=request.company_code,
    )


def _list_history_impl(
    query_type: Optional[str],
    user_id: str,
    limit: int,
    offset: int,
) -> QueryHistoryResponse:
    return get_query_history(
        query_type=query_type,
        user_id=user_id,
        limit=limit,
        offset=offset,
    )


def _get_history_detail_impl(history_id: int, user_id: str) -> HistoryDetailResponse:
    if history_id <= 0:
        raise HTTPException(status_code=400, detail="history_id must be positive")

    result = get_query_history_detail(history_id)
    if result is None:
        raise HTTPException(status_code=404, detail=f"历史记录 {history_id} 不存在")
    if str(result.user_id) != str(user_id):
        raise HTTPException(status_code=404, detail=f"历史记录 {history_id} 不存在")
    return result


def _toggle_favorite_impl(history_id: int, user_id: str) -> dict:
    if history_id <= 0:
        raise HTTPException(status_code=400, detail="history_id must be positive")

    detail = _get_history_detail_impl(history_id, user_id)
    result = toggle_query_history_favorite(detail.id)
    if result is None:
        raise HTTPException(status_code=404, detail=f"历史记录 {history_id} 不存在")
    return {"history_id": history_id, "is_favorite": result}


def _delete_history_impl(history_id: int, user_id: str) -> dict:
    if history_id <= 0:
        raise HTTPException(status_code=400, detail="history_id must be positive")

    detail = _get_history_detail_impl(history_id, user_id)
    success = delete_query_history(detail.id)
    if not success:
        raise HTTPException(status_code=404, detail=f"历史记录 {history_id} 不存在")
    return {"message": "删除成功", "history_id": history_id}


@router.post("/save", response_model=int)
@legacy_router.post("/save", response_model=int)
async def save_history(request: SaveHistoryRequest, user: AuthenticatedUser = Depends(require_user)):
    """保存查询历史记录。"""
    try:
        return _save_history_impl(request, user.user_id)
    except ValueError as e:
        raise HTTPException(status_code=422, detail=f"参数验证失败: {str(e)}")
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"保存历史记录失败: {str(e)}")


@router.get("/list", response_model=QueryHistoryResponse)
@legacy_router.get("/list", response_model=QueryHistoryResponse)
async def list_history(
    query_type: Optional[str] = Query(None, description="过滤查询类型"),
    user_id: Optional[str] = Query(None, description="过滤用户ID"),
    limit: int = Query(20, ge=1, le=100, description="返回数量"),
    offset: int = Query(0, ge=0, description="偏移量"),
    user: AuthenticatedUser = Depends(require_user),
):
    """查询历史记录列表。"""
    try:
        return _list_history_impl(query_type, user.user_id, limit, offset)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=f"参数错误: {str(e)}")
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"查询历史记录失败: {str(e)}")


@router.get("/detail/{history_id}", response_model=HistoryDetailResponse)
@legacy_router.get("/detail/{history_id}", response_model=HistoryDetailResponse)
@legacy_router.get("/{history_id}", response_model=HistoryDetailResponse)
async def get_history_detail(history_id: int, user: AuthenticatedUser = Depends(require_user)):
    """获取历史记录详情。"""
    try:
        return _get_history_detail_impl(history_id, user.user_id)
    except HTTPException:
        raise
    except ValueError as e:
        raise HTTPException(status_code=400, detail=f"参数错误: {str(e)}")
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"获取历史记录详情失败: {str(e)}")


@router.post("/favorite/{history_id}")
@legacy_router.post("/favorite/{history_id}")
@legacy_router.post("/{history_id}/favorite")
async def toggle_favorite(history_id: int, user: AuthenticatedUser = Depends(require_user)):
    """切换历史记录收藏状态。"""
    try:
        return _toggle_favorite_impl(history_id, user.user_id)
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"操作失败: {str(e)}")


@router.delete("/{history_id}")
@legacy_router.delete("/{history_id}")
async def delete_history(history_id: int, user: AuthenticatedUser = Depends(require_user)):
    """删除历史记录。"""
    try:
        return _delete_history_impl(history_id, user.user_id)
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"删除失败: {str(e)}")
