# src/backend/api/realtime.py
"""
实时数据相关路由（股价、新闻）
"""
from typing import List, Optional

from fastapi import APIRouter, HTTPException, Query

if __package__:
    from ..models.api_models import RealtimePrice, NewsItem
    from ..services.ab_interface import get_realtime_price, get_latest_news
    from ..services.exceptions import (
        DataServiceError,
        CompanyNotFoundError,
        OnlineDataError,
    )
else:  # pragma: no cover - support running from src/backend
    from models.api_models import RealtimePrice, NewsItem
    from services.ab_interface import get_realtime_price, get_latest_news
    from services.exceptions import (
        DataServiceError,
        CompanyNotFoundError,
        OnlineDataError,
    )

router = APIRouter(prefix="/api/v1", tags=["实时数据"])


@router.get("/market/realtime/{company_code}", response_model=RealtimePrice)
@router.get("/price/{company_code}", response_model=RealtimePrice)
async def realtime_price(company_code: str, preview: bool = Query(False)):
    """获取实时股价"""
    try:
        return await get_realtime_price(company_code, preview=preview)
    except CompanyNotFoundError as e:
        raise HTTPException(status_code=404, detail=str(e))
    except OnlineDataError as e:
        raise HTTPException(status_code=503, detail=str(e))
    except DataServiceError as e:
        raise HTTPException(status_code=500, detail=str(e))


@router.get("/news/latest", response_model=List[NewsItem])
async def latest_news_query(
    company_code: Optional[str] = Query(None),
    limit: int = Query(5, ge=1, le=20),
):
    """获取最新财经新闻"""
    try:
        if not company_code:
            raise HTTPException(status_code=400, detail="company_code is required")
        return await get_latest_news(company_code, limit)
    except CompanyNotFoundError as e:
        raise HTTPException(status_code=404, detail=str(e))
    except OnlineDataError as e:
        raise HTTPException(status_code=503, detail=str(e))
    except DataServiceError as e:
        raise HTTPException(status_code=500, detail=str(e))


@router.get("/news/{company_code}", response_model=List[NewsItem])
async def latest_news(company_code: str, limit: int = Query(5, ge=1, le=20)):
    """兼容旧版路径的最新财经新闻接口。"""
    try:
        return await get_latest_news(company_code, limit)
    except CompanyNotFoundError as e:
        raise HTTPException(status_code=404, detail=str(e))
    except OnlineDataError as e:
        raise HTTPException(status_code=503, detail=str(e))
    except DataServiceError as e:
        raise HTTPException(status_code=500, detail=str(e))
