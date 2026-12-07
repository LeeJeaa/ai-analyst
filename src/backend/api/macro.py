# src/backend/api/macro.py
"""
宏观数据相关路由
"""
from typing import List

from fastapi import APIRouter, Body, HTTPException, Query, Request

if __package__:
    from ..models.api_models import MacroDataLatest
    from ..services.ab_interface import query_macro_data, get_latest_macro_data
    from ..services.macro_data_service import MacroDataService
    from ..services.exceptions import (
        DataServiceError,
        MacroDataNotFoundError,
        OnlineDataError,
    )
else:  # pragma: no cover - support running from src/backend
    from models.api_models import MacroDataLatest
    from services.ab_interface import query_macro_data, get_latest_macro_data
    from services.macro_data_service import MacroDataService
    from services.exceptions import (
        DataServiceError,
        MacroDataNotFoundError,
        OnlineDataError,
    )

router = APIRouter(prefix="/api/v1/macro", tags=["宏观数据"])
macro_service = MacroDataService()


def _parse_indicators(request: Request, default: str) -> List[str]:
    values = request.query_params.getlist("indicators")
    if not values:
        values = [default]

    parsed: List[str] = []
    for value in values:
        parsed.extend(item.strip() for item in value.split(",") if item.strip())
    return parsed


@router.get("/multiple")
@router.get("/query")
async def macro_query(
    request: Request,
    indicators: str = Query("CPI,PPI", description="指标列表，逗号分隔"),
    start_date: str = Query("2024-01-01", description="开始日期 YYYY-MM-DD"),
    end_date: str = Query("2024-12-31", description="结束日期 YYYY-MM-DD"),
):
    """查询宏观经济数据"""
    try:
        indicators_list = _parse_indicators(request, indicators)
        df = query_macro_data(indicators_list, (start_date, end_date))
        records = df.where(df.notna(), None).to_dict(orient="records")
        return {"total": len(records), "data": records}
    except MacroDataNotFoundError as e:
        raise HTTPException(status_code=404, detail=str(e))
    except OnlineDataError as e:
        raise HTTPException(status_code=503, detail=str(e))
    except DataServiceError as e:
        raise HTTPException(status_code=500, detail=str(e))


@router.get("/indicators")
async def macro_indicators():
    """获取宏观指标列表"""
    try:
        return {"total": len(macro_service.get_indicator_list()), "data": macro_service.get_indicator_list()}
    except DataServiceError as e:
        raise HTTPException(status_code=500, detail=str(e))


@router.get("/data/{indicator_code}")
async def macro_indicator_data(
    indicator_code: str,
    start_date: str = Query("2024-01-01", description="开始日期 YYYY-MM-DD"),
    end_date: str = Query("2024-12-31", description="结束日期 YYYY-MM-DD"),
):
    """查询单个宏观指标时间序列"""
    try:
        return macro_service.get_macro_data(indicator_code, start_date, end_date)
    except MacroDataNotFoundError as e:
        raise HTTPException(status_code=404, detail=str(e))
    except OnlineDataError as e:
        raise HTTPException(status_code=503, detail=str(e))
    except DataServiceError as e:
        raise HTTPException(status_code=500, detail=str(e))


@router.post("/correlation")
async def macro_correlation(
    request: dict = Body(..., description="相关性分析请求体")
):
    """计算企业与宏观指标相关性"""
    try:
        company_code = request.get("company_code", "")
        indicators = request.get("indicators", [])
        start_date = request.get("start_date", "2024-01-01")
        end_date = request.get("end_date", "2024-12-31")
        return macro_service.calculate_correlation(company_code, indicators, start_date, end_date)
    except MacroDataNotFoundError as e:
        raise HTTPException(status_code=404, detail=str(e))
    except OnlineDataError as e:
        raise HTTPException(status_code=503, detail=str(e))
    except DataServiceError as e:
        raise HTTPException(status_code=500, detail=str(e))


@router.get("/latest", response_model=MacroDataLatest)
async def macro_latest(
    request: Request,
    indicators: str = Query("CPI,PPI,interest_rate", description="指标列表，逗号分隔")
):
    """获取最新宏观数据"""
    try:
        indicators_list = _parse_indicators(request, indicators)
        result = get_latest_macro_data(indicators_list)
        return result
    except MacroDataNotFoundError as e:
        raise HTTPException(status_code=404, detail=str(e))
    except OnlineDataError as e:
        raise HTTPException(status_code=503, detail=str(e))
    except DataServiceError as e:
        raise HTTPException(status_code=500, detail=str(e))
