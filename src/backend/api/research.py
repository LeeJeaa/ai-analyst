# src/backend/api/research.py
"""Research report routes."""

from typing import Optional

from fastapi import APIRouter, HTTPException, Query

if __package__:
    from ..models.api_models import ResearchReportDetail, ResearchReportList, ResearchSearchQuery, ResearchSearchResult
    from ..models.research_data import ResearchReportContent, ResearchReportMetadata
    from ..services.ab_interface import get_research_report_detail, list_research_reports, search_research_reports
    from ..services.exceptions import CompanyNotFoundError, DataServiceError, ResearchReportNotFoundError
    from ..services.research_data_service import ResearchDataService
else:  # pragma: no cover - support running from src/backend
    from models.api_models import ResearchReportDetail, ResearchReportList, ResearchSearchQuery, ResearchSearchResult
    from models.research_data import ResearchReportContent, ResearchReportMetadata
    from services.ab_interface import get_research_report_detail, list_research_reports, search_research_reports
    from services.exceptions import CompanyNotFoundError, DataServiceError, ResearchReportNotFoundError
    from services.research_data_service import ResearchDataService

router = APIRouter(prefix="/api/v1/research", tags=["研报数据"])


@router.post("/search", response_model=ResearchSearchResult)
async def research_search(query: ResearchSearchQuery):
    """按问题和公司检索相关研报。"""
    try:
        return await search_research_reports(query)
    except CompanyNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ResearchReportNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except DataServiceError as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc


@router.get("/company/{company_code}", response_model=ResearchReportList)
@router.get("/list/{company_code}", response_model=ResearchReportList)
async def research_list(
    company_code: str,
    page: int = Query(1, ge=1, description="页码"),
    page_size: int = Query(10, ge=1, le=50, description="每页条数"),
    report_type: Optional[str] = Query(None, description="报告类型"),
):
    """分页列出指定公司的研报。"""
    try:
        return list_research_reports(company_code, page, page_size, report_type)
    except CompanyNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except DataServiceError as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc


@router.get("/metadata/{report_id}", response_model=ResearchReportMetadata)
async def research_metadata(report_id: str):
    """获取研报元数据。"""
    try:
        result = await ResearchDataService.get_report_metadata(report_id)
        if result is None:
            raise HTTPException(status_code=404, detail=f"未找到研报 {report_id}")
        return result
    except ResearchReportNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except DataServiceError as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc


@router.get("/detail/{report_id}", response_model=ResearchReportDetail)
async def research_detail(report_id: str):
    """获取研报详情。"""
    try:
        result = get_research_report_detail(report_id)
        if result is None:
            raise HTTPException(status_code=404, detail=f"未找到研报 {report_id}")
        return result
    except ResearchReportNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except DataServiceError as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc


@router.get("/content/{report_id}", response_model=ResearchReportContent)
async def research_content(report_id: str):
    """获取研报正文内容。"""
    try:
        result = await ResearchDataService.get_report_content(report_id)
        if result is None:
            raise HTTPException(status_code=404, detail=f"未找到研报 {report_id}")
        return result
    except ResearchReportNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except DataServiceError as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc
