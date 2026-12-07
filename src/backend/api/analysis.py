# src/backend/api/analysis.py
"""Minimal analysis endpoints for integration and smoke testing."""

import json
from datetime import datetime
from typing import Any, Dict, Optional
from uuid import uuid4

from fastapi import APIRouter, Body, HTTPException
from fastapi.responses import StreamingResponse

if __package__:
    from ..models.api_models import ResearchSearchQuery
    from ..services.ab_interface import get_latest_financial_metrics, get_latest_macro_data, search_research_reports
else:  # pragma: no cover - support running from src/backend
    from models.api_models import ResearchSearchQuery
    from services.ab_interface import get_latest_financial_metrics, get_latest_macro_data, search_research_reports

router = APIRouter(prefix="/api/v1/analysis", tags=["分析任务"])

ANALYSIS_TASKS: Dict[str, Dict[str, Any]] = {}


def _append_event(task: Dict[str, Any], event: str, data: Dict[str, Any]) -> None:
    task.setdefault("events", []).append({"event": event, "data": data})


async def _build_analysis_result(payload: Dict[str, Any]) -> Dict[str, Any]:
    company_code = (
        payload.get("company_code")
        or payload.get("stock_code")
        or payload.get("code")
        or ""
    )
    query = payload.get("query") or payload.get("question") or company_code or "新能源企业分析"

    financial_analysis: Dict[str, Any]
    try:
        metrics = get_latest_financial_metrics(company_code) if company_code else None
        if metrics is None:
            financial_analysis = {
                "status": "unavailable",
                "overall_assessment": "中性",
                "confidence_score": 0.3,
                "metrics": None,
            }
        else:
            metrics_dict = metrics.model_dump() if hasattr(metrics, "model_dump") else dict(metrics)
            overall = "正面" if (metrics_dict.get("net_profit") or 0) > 0 else "中性"
            financial_analysis = {
                "status": "completed",
                "overall_assessment": overall,
                "confidence_score": 0.75,
                "metrics": metrics_dict,
            }
    except Exception as exc:
        financial_analysis = {
            "status": "error",
            "overall_assessment": "未知",
            "confidence_score": 0.0,
            "error": str(exc),
        }

    research_analysis: Dict[str, Any]
    try:
        search_query = ResearchSearchQuery(query=query, company_code=company_code or None, top_k=3)
        search_result = await search_research_reports(search_query)
        items = [item.model_dump() if hasattr(item, "model_dump") else dict(item) for item in search_result.results]
        research_analysis = {
            "status": "completed",
            "overall_assessment": "中性" if items else "未知",
            "confidence_score": 0.6 if items else 0.2,
            "results": items,
            "total": search_result.total,
        }
    except Exception as exc:
        research_analysis = {
            "status": "error",
            "overall_assessment": "未知",
            "confidence_score": 0.0,
            "error": str(exc),
            "results": [],
            "total": 0,
        }

    macro_analysis: Dict[str, Any]
    try:
        macro_result = get_latest_macro_data(["CPI", "PPI", "interest_rate"])
        macro_analysis = {
            "status": "completed",
            "overall_impact": "中性",
            "confidence_score": 0.65,
            "latest_macro": macro_result,
        }
    except Exception as exc:
        macro_analysis = {
            "status": "error",
            "overall_impact": "未知",
            "confidence_score": 0.0,
            "error": str(exc),
        }

    judge_decision = {
        "status": "completed",
        "summary": "联调用最小分析结果已生成",
        "final_recommendation": "观望",
        "confidence_score": 0.55,
    }

    quality_report = {
        "status": "complete",
        "score": 0.72,
        "notes": ["当前为最小可联调分析结果", "建议后续替换为真实工作流闭环输出"],
    }

    return {
        "financial_analysis": financial_analysis,
        "research_analysis": research_analysis,
        "macro_analysis": macro_analysis,
        "judge_decision": judge_decision,
        "quality_report": quality_report,
    }


async def _run_analysis(task_id: str) -> None:
    task = ANALYSIS_TASKS[task_id]
    task["status"] = "running"
    task["updated_at"] = datetime.now().isoformat()
    _append_event(task, "agent_start", {"task_id": task_id, "status": "running"})

    try:
        await asyncio.sleep(0.05)
        result = await _build_analysis_result(task["payload"])
        task["result"] = result
        task["status"] = "completed"
        task["updated_at"] = datetime.now().isoformat()
        _append_event(task, "quality_report", result["quality_report"])
        _append_event(task, "complete", {"task_id": task_id, "status": "completed"})
    except Exception as exc:
        task["status"] = "failed"
        task["error"] = str(exc)
        task["updated_at"] = datetime.now().isoformat()
        _append_event(task, "error", {"task_id": task_id, "status": "failed", "error": str(exc)})


@router.post("/submit")
async def submit_analysis(payload: Dict[str, Any] = Body(...)):
    task_id = uuid4().hex
    task = {
        "task_id": task_id,
        "status": "pending",
        "payload": payload,
        "result": None,
        "error": None,
        "created_at": datetime.now().isoformat(),
        "updated_at": datetime.now().isoformat(),
        "events": [],
    }
    ANALYSIS_TASKS[task_id] = task

    task["status"] = "running"
    task["updated_at"] = datetime.now().isoformat()
    _append_event(task, "agent_start", {"task_id": task_id, "status": "running"})

    try:
        result = await _build_analysis_result(payload)
        task["result"] = result
        task["status"] = "completed"
        task["updated_at"] = datetime.now().isoformat()
        _append_event(task, "quality_report", result["quality_report"])
        _append_event(task, "complete", {"task_id": task_id, "status": "completed"})
    except Exception as exc:
        task["status"] = "failed"
        task["error"] = str(exc)
        task["updated_at"] = datetime.now().isoformat()
        _append_event(task, "error", {"task_id": task_id, "status": "failed", "error": str(exc)})

    return {"task_id": task_id, "status": "pending"}


@router.get("/status/{task_id}")
async def analysis_status(task_id: str):
    task = ANALYSIS_TASKS.get(task_id)
    if task is None:
        raise HTTPException(status_code=404, detail=f"分析任务 {task_id} 不存在")
    return {
        "task_id": task_id,
        "status": task["status"],
        "created_at": task["created_at"],
        "updated_at": task["updated_at"],
        "error": task["error"],
    }


@router.get("/result/{task_id}")
async def analysis_result(task_id: str):
    task = ANALYSIS_TASKS.get(task_id)
    if task is None:
        raise HTTPException(status_code=404, detail=f"分析任务 {task_id} 不存在")
    if task["result"] is None:
        raise HTTPException(status_code=404, detail=f"分析任务 {task_id} 暂无结果")
    return task["result"]


@router.get("/stream/{task_id}")
async def analysis_stream(task_id: str):
    task = ANALYSIS_TASKS.get(task_id)
    if task is None:
        raise HTTPException(status_code=404, detail=f"分析任务 {task_id} 不存在")

    async def event_generator():
        cursor = 0
        while True:
            task_ref = ANALYSIS_TASKS.get(task_id)
            if task_ref is None:
                break

            events = task_ref.get("events", [])
            while cursor < len(events):
                item = events[cursor]
                cursor += 1
                yield f"event: {item['event']}\ndata: {json.dumps(item['data'], ensure_ascii=False)}\n\n"

            if task_ref["status"] in {"completed", "failed"} and cursor >= len(events):
                break

            await asyncio.sleep(0.1)

    return StreamingResponse(event_generator(), media_type="text/event-stream")
