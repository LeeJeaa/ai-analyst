"""Data routes used by the frontend."""
from typing import Optional

from fastapi import APIRouter, HTTPException, Query

from src.backend.services.ab_interface import (
    get_latest_news as fetch_latest_news,
    get_realtime_price as fetch_realtime_price,
)
from src.backend.services.company_catalog import load_company_catalog
from src.backend.services.exceptions import CompanyNotFoundError, OnlineDataError

router = APIRouter(tags=["data"])


@router.get("/companies")
async def get_companies(
    industry: Optional[str] = Query(None),
    keyword: Optional[str] = Query(None),
    page: int = Query(1, ge=1),
    size: int = Query(100, ge=1, le=500),
):
    items = load_company_catalog()

    if industry:
        industry_lower = industry.lower()
        items = [item for item in items if industry_lower in item["industry"].lower()]

    if keyword:
        keyword_lower = keyword.lower()
        items = [
            item
            for item in items
            if keyword_lower in item["code"].lower()
            or keyword_lower in item["name"].lower()
            or keyword_lower in item["full_name"].lower()
        ]

    start = (page - 1) * size
    end = start + size
    paged_items = items[start:end]

    return {
        "total": len(items),
        "page": page,
        "size": size,
        "data": paged_items,
        "items": paged_items,
    }


@router.get("/market/realtime/{company_code}")
async def get_realtime_market(company_code: str, preview: bool = Query(False)):
    try:
        return await fetch_realtime_price(company_code.upper(), preview=preview)
    except CompanyNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except OnlineDataError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc


@router.get("/price/{company_code}")
async def get_realtime_price(company_code: str):
    return await get_realtime_market(company_code)


@router.get("/news/latest")
async def get_latest_news(
    company_code: Optional[str] = Query(None),
    limit: int = Query(5, ge=1, le=20),
):
    normalized_code = (company_code or "002594").upper()
    try:
        items = await fetch_latest_news(normalized_code, limit)
    except OnlineDataError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    return {"items": [item.model_dump() for item in items]}


@router.get("/news/{company_code}")
async def get_company_news(company_code: str, limit: int = Query(5, ge=1, le=20)):
    try:
        items = await fetch_latest_news(company_code.upper(), limit)
    except OnlineDataError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    return [item.model_dump() for item in items]
