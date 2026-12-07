# src/backend/api/financial.py
"""Financial data routes."""

import math
from datetime import date
from numbers import Real
from typing import Any

from fastapi import APIRouter, HTTPException, Query

if __package__:
    from ..models.api_models import FinancialCompareResult, FinancialMetrics
    from ..services.ab_interface import compare_financial_metrics, get_latest_financial_metrics, query_financial_data
    from ..services.exceptions import CompanyNotFoundError, DataServiceError
else:  # pragma: no cover - support running from src/backend
    from models.api_models import FinancialCompareResult, FinancialMetrics
    from services.ab_interface import compare_financial_metrics, get_latest_financial_metrics, query_financial_data
    from services.exceptions import CompanyNotFoundError, DataServiceError

router = APIRouter(prefix="/api/v1/financial", tags=["财务数据"])


RATIO_FIELDS = {"gross_margin", "net_margin", "roe", "roa", "debt_ratio", "current_ratio", "quick_ratio"}


def _sanitize_json_value(value: Any, key: str | None = None) -> Any:
    if isinstance(value, Real) and not isinstance(value, bool):
        number = float(value)
        if not math.isfinite(number):
            return None
        if key in RATIO_FIELDS:
            return round(number, 4)
    return value


def _sanitize_records(records: list[dict[str, Any]]) -> list[dict[str, Any]]:
    return [{key: _sanitize_json_value(value, key) for key, value in record.items()} for record in records]


@router.get("/query/{company_code}")
async def financial_query(
    company_code: str,
    metrics: str = Query("revenue,net_profit", description="指标列表，多个值用逗号分隔"),
    start_date: str = Query("2020-01-01", description="开始日期，格式 YYYY-MM-DD"),
    end_date: str = Query("2024-12-31", description="结束日期，格式 YYYY-MM-DD"),
):
    """查询指定公司的财务时序数据。"""
    try:
        current_year = date.today().year
        resolved_start_date = start_date or f"{current_year - 6}-01-01"
        resolved_end_date = end_date or f"{current_year + 1}-12-31"
        metrics_list = [item.strip() for item in metrics.split(",") if item.strip()]
        df = query_financial_data(company_code, metrics_list, (resolved_start_date, resolved_end_date))
        records = _sanitize_records(df.to_dict(orient="records"))
        return {"company_code": company_code, "total": len(records), "data": records}
    except CompanyNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except DataServiceError as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc


@router.get("/latest/{company_code}", response_model=FinancialMetrics)
async def get_financial_metrics(company_code: str):
    """获取指定公司的最新财务指标。"""
    try:
        result = get_latest_financial_metrics(company_code)
        if result is None:
            raise HTTPException(status_code=404, detail=f"未找到 {company_code} 的最新财务指标")
        return result
    except CompanyNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except DataServiceError as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc


@router.get("/compare/{company_code}", response_model=FinancialCompareResult)
async def compare_financial(
    company_code: str,
    metrics: str = Query("revenue,net_profit", description="指标列表，多个值用逗号分隔"),
    base_period: str = Query("2023", description="基准期，例如 2023"),
    compare_period: str = Query("2024", description="对比期，例如 2024"),
):
    """比较两个期间的关键财务指标。"""
    try:
        metrics_list = [item.strip() for item in metrics.split(",") if item.strip()]
        return compare_financial_metrics(company_code, metrics_list, base_period, compare_period)
    except CompanyNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except DataServiceError as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc
