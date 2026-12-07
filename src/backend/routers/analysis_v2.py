"""Analysis task routes used for frontend integration."""
import asyncio
import json
import uuid
from datetime import datetime
from typing import Any, AsyncGenerator, Dict, List, Optional, Tuple

from fastapi import APIRouter, Depends
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field

from src.backend.agents.model_selector import ModelMode, ModelSelector
from src.backend.agents.query_focus import infer_simulation_params
from src.backend.core.api_errors import raise_api_error
from src.backend.core.auth import AuthenticatedUser, require_user
from src.backend.core.config import settings
from src.backend.graph.state import create_initial_state
from src.backend.graph.workflow_v3 import WorkflowRunnerV3
from src.backend.services.task_store import get_shared_task_store
from src.backend.routers.upload_v2 import get_parsed_upload_context

router = APIRouter(prefix="/analysis", tags=["analysis"])

task_store = get_shared_task_store()

_analysis_queue: Optional[asyncio.Queue[Tuple[str, str]]] = None
_analysis_workers: List[asyncio.Task] = []
_queued_task_ids: set[str] = set()
_queue_lock: Optional[asyncio.Lock] = None


def _request_to_dict(request: "AnalysisRequest") -> Dict[str, Any]:
    if hasattr(request, "model_dump"):
        return request.model_dump()
    return request.dict()


def _append_task_event(task_id: str, event: str, payload: Dict[str, Any], owner_id: Optional[str] = None) -> None:
    task_store.append_event(task_id, event, payload, owner_id=owner_id)


def _normalize_stream_payload(event: str, payload: Dict[str, Any]) -> Dict[str, Any]:
    if event == "quality_report":
        return {
            "score": payload.get("score", payload.get("overall_score", payload.get("overall_quality_score", 0))),
            "issues": payload.get("issues", payload.get("total_issues", 0)),
            "timestamp": payload.get("timestamp", datetime.now().isoformat()),
        }
    return payload


def _contains_fallback_marker(value: Any) -> bool:
    markers = ("fallback", "mock", "local-fallback", "data/output", "placeholder", "占位")
    if not isinstance(value, str):
        return False
    lowered = value.lower()
    return any(marker in lowered for marker in markers)


def _collect_data_sources(result: Dict[str, Any]) -> List[str]:
    sources: List[str] = []

    def visit(value: Any) -> None:
        if isinstance(value, dict):
            for key, item in value.items():
                if key in {"data_sources", "source_reports", "sources"} and isinstance(item, list):
                    sources.extend(str(source) for source in item)
                elif key in {"data_source", "source", "source_file", "parser_version"} and item:
                    sources.append(str(item))
                else:
                    visit(item)
        elif isinstance(value, list):
            for item in value:
                visit(item)

    visit(result)
    deduped: List[str] = []
    for source in sources:
        if source not in deduped:
            deduped.append(source)
    return deduped


def _collect_quality_signals(result: Dict[str, Any]) -> Dict[str, bool]:
    signals = {
        "fallback_used": False,
        "mock_used": False,
    }

    def visit(value: Any) -> None:
        if isinstance(value, dict):
            for key, item in value.items():
                normalized_key = str(key).strip().lower()
                if normalized_key in {"fallback_used"} and bool(item):
                    signals["fallback_used"] = True
                    continue
                if normalized_key in {"mock_used"} and bool(item):
                    signals["mock_used"] = True
                    continue
                if normalized_key == "degradation_status" and str(item).strip().lower() == "degraded":
                    signals["fallback_used"] = True
                    continue
                if normalized_key == "mock" and bool(item):
                    signals["mock_used"] = True
                    signals["fallback_used"] = True
                    continue
                if normalized_key in {"data_source", "source", "source_file", "parser_version"} and _contains_fallback_marker(str(item)):
                    signals["fallback_used"] = True
                    if "mock" in str(item).lower():
                        signals["mock_used"] = True
                    continue
                if normalized_key in {"data_sources", "source_reports", "sources"} and isinstance(item, list):
                    for source in item:
                        if _contains_fallback_marker(str(source)):
                            signals["fallback_used"] = True
                            if "mock" in str(source).lower():
                                signals["mock_used"] = True
                    continue
                visit(item)
        elif isinstance(value, list):
            for item in value:
                visit(item)

    visit(result)
    return signals


def _normalize_primary_mode(value: Any) -> Optional[str]:
    if not isinstance(value, str):
        return None
    normalized = value.strip().lower()
    if normalized == "online":
        return "online"
    if normalized in {"offline", "local", "mock_or_local"}:
        return "offline"
    return None


def _resolve_primary_mode(
    request: "AnalysisRequest",
    result: Dict[str, Any],
    preferred_mode: Optional[Any] = None,
) -> str:
    normalized_mode = _normalize_primary_mode(preferred_mode)
    quality_signals = _collect_quality_signals(result)
    if normalized_mode == "offline":
        return "offline"
    if request.use_online_data and not quality_signals["fallback_used"] and not quality_signals["mock_used"]:
        return "online"
    return "offline"


def _build_data_quality(request: "AnalysisRequest", result: Dict[str, Any]) -> Dict[str, Any]:
    quality_signals = _collect_quality_signals(result)
    fallback_used = (not request.use_online_data) or quality_signals["fallback_used"]
    mock_used = (not request.use_online_data) or quality_signals["mock_used"]
    warnings: List[str] = []
    if not request.use_online_data:
        warnings.append("Request explicitly disabled online data; mock/local data may be used.")
    if fallback_used:
        warnings.append("Result contains structured fallback, mock, or placeholder provenance markers.")
    if request.file_id:
        warnings.append("Result includes user-uploaded file context; verify parser confidence before relying on it.")

    return {
        "degradation_status": "degraded" if fallback_used else "normal",
        "fallback_used": fallback_used,
        "mock_used": mock_used,
        "online_data_requested": request.use_online_data,
        "warnings": warnings,
    }


def _build_data_lineage(request: "AnalysisRequest", result: Dict[str, Any]) -> Dict[str, Any]:
    sources = _collect_data_sources(result)
    if request.source:
        sources.append(request.source)
    if request.file_id:
        sources.append(f"uploaded_file:{request.file_id}")

    deduped_sources: List[str] = []
    for source in sources:
        if source not in deduped_sources:
            deduped_sources.append(source)

    return {
        "primary_mode": _resolve_primary_mode(request, result),
        "sources": deduped_sources,
        "file_id": request.file_id,
        "generated_at": datetime.now().isoformat(),
    }


def _build_result_payload(
    task_id: str,
    request: "AnalysisRequest",
    result: Dict[str, Any],
    *,
    selected_model_name: Optional[str] = None,
    company_codes: Optional[List[str]] = None,
) -> Dict[str, Any]:
    payload = dict(result or {})
    payload.setdefault("task_id", task_id)
    payload.setdefault("status", "completed")
    payload.setdefault("query", request.query)
    payload.setdefault("company_codes", company_codes if company_codes is not None else request.company_codes)
    payload.setdefault("user_type", request.user_type)
    if request.source:
        payload.setdefault("source", request.source)
    if request.file_id:
        payload.setdefault("file_id", request.file_id)
    payload.setdefault("completed_at", datetime.now().isoformat())
    payload.setdefault("final_conclusion", payload.get("final_conclusion") or payload.get("financial_summary") or "")
    payload.setdefault("confidence_score", float(payload.get("confidence_score", 0.0) or 0.0))
    payload.setdefault(
        "selected_model",
        {
            "mode": request.model,
            "model_name": selected_model_name or getattr(settings, "OLLAMA_MODEL", ""),
        },
    )
    payload.setdefault("data_lineage", _build_data_lineage(request, payload))
    if isinstance(payload.get("data_lineage"), dict):
        payload["data_lineage"] = dict(payload["data_lineage"])
        payload["data_lineage"]["primary_mode"] = _resolve_primary_mode(
            request,
            payload,
            payload["data_lineage"].get("primary_mode"),
        )
    else:
        payload["data_lineage"] = _build_data_lineage(request, payload)
    payload.setdefault("data_quality", _build_data_quality(request, payload))
    return payload


def _normalize_simulation_params(params: Optional[Dict[str, Any]]) -> Optional[Dict[str, Any]]:
    if not isinstance(params, dict):
        return None

    normalized = {key: value for key, value in params.items() if value not in (None, "")}
    scenarios = normalized.get("scenarios")
    if isinstance(scenarios, str):
        scenarios = [item.strip() for item in scenarios.split(",")]

    if isinstance(scenarios, list):
        numeric_scenarios: List[float] = []
        for scenario in scenarios:
            try:
                numeric_scenarios.append(float(scenario))
            except (TypeError, ValueError):
                continue
        if numeric_scenarios:
            normalized["scenarios"] = numeric_scenarios
        else:
            normalized.pop("scenarios", None)

    if "years" in normalized:
        try:
            normalized["years"] = max(1, int(normalized["years"]))
        except (TypeError, ValueError):
            normalized.pop("years", None)

    return normalized or None


def _has_meaningful_scenarios(scenarios: Optional[List[float]]) -> bool:
    if not isinstance(scenarios, list) or len(scenarios) < 2:
        return False

    rounded = {round(float(value), 6) for value in scenarios}
    if len(rounded) < 2:
        return False

    return any(abs(float(value)) > 1e-9 for value in scenarios)


def _default_scenarios_for_variable(variable: Optional[str]) -> List[float]:
    if variable == "cost_change":
        return [-0.1, 0.05, 0.1, 0.2]
    if variable == "net_margin":
        return [0.02, 0.05, 0.08, 0.12]
    return [-0.1, 0.05, 0.15, 0.25]


def _merge_simulation_params(
    request_params: Optional[Dict[str, Any]],
    inferred_params: Optional[Dict[str, Any]],
) -> Optional[Dict[str, Any]]:
    if not request_params:
        return inferred_params

    merged = dict(request_params)
    fallback = dict(inferred_params or {})

    if not merged.get("scenario_name") and fallback.get("scenario_name"):
        merged["scenario_name"] = fallback["scenario_name"]
    if not merged.get("variable") and fallback.get("variable"):
        merged["variable"] = fallback["variable"]
    if "years" not in merged and "years" in fallback:
        merged["years"] = fallback["years"]
    if "scenario_level" not in merged and "scenario_level" in fallback:
        merged["scenario_level"] = fallback["scenario_level"]

    merged_scenarios = merged.get("scenarios") if isinstance(merged.get("scenarios"), list) else None
    fallback_scenarios = fallback.get("scenarios") if isinstance(fallback.get("scenarios"), list) else None
    if not _has_meaningful_scenarios(merged_scenarios):
        if _has_meaningful_scenarios(fallback_scenarios):
            merged["scenarios"] = fallback_scenarios
        else:
            variable = str(merged.get("variable") or fallback.get("variable") or "").strip() or None
            merged["scenarios"] = _default_scenarios_for_variable(variable)

    return merged or None


class AnalysisRequest(BaseModel):
    query: str
    user_type: str = "investor"
    company_codes: List[str] = Field(default_factory=list)
    use_online_data: bool = True
    model: str = "fast"
    enable_critique: bool = True
    enable_simulation: bool = False
    simulation_params: Optional[Dict[str, Any]] = None
    source: Optional[str] = None
    file_id: Optional[str] = None


class AnalysisResponse(BaseModel):
    task_id: str
    status: str
    message: str


async def start_analysis_workers() -> None:
    global _analysis_queue, _queue_lock

    if _analysis_queue is None:
        _analysis_queue = asyncio.Queue()
    if _queue_lock is None:
        _queue_lock = asyncio.Lock()

    active_workers = [worker for worker in _analysis_workers if not worker.done()]
    _analysis_workers[:] = active_workers

    target_count = max(1, int(settings.ANALYSIS_WORKER_CONCURRENCY))
    while len(_analysis_workers) < target_count:
        worker_index = len(_analysis_workers) + 1
        _analysis_workers.append(asyncio.create_task(_analysis_worker(worker_index)))


async def stop_analysis_workers() -> None:
    for worker in _analysis_workers:
        worker.cancel()
    if _analysis_workers:
        await asyncio.gather(*_analysis_workers, return_exceptions=True)
    _analysis_workers.clear()


async def enqueue_analysis_task(task_id: str, owner_id: str) -> bool:
    await start_analysis_workers()
    assert _analysis_queue is not None
    assert _queue_lock is not None

    async with _queue_lock:
        if task_id in _queued_task_ids:
            return False
        _queued_task_ids.add(task_id)
        await _analysis_queue.put((task_id, owner_id))
        return True


async def recover_analysis_tasks() -> int:
    recoverable_tasks = task_store.list_tasks_by_status(["pending", "running"])
    recovered_count = 0

    for task in recoverable_tasks:
        task_id = task["task_id"]
        owner_id = task["owner_id"]
        if task["status"] == "running":
            task_store.update_task(task_id, owner_id=owner_id, status="pending", error=None)
            task_store.append_event(
                task_id,
                "status",
                {
                    "task_id": task_id,
                    "status": "pending",
                    "message": "Task recovered after service restart and requeued.",
                },
                owner_id=owner_id,
            )
        if await enqueue_analysis_task(task_id, owner_id):
            recovered_count += 1

    return recovered_count


async def _analysis_worker(worker_index: int) -> None:
    assert _analysis_queue is not None
    assert _queue_lock is not None

    while True:
        task_id, owner_id = await _analysis_queue.get()
        try:
            task = task_store.get_task(task_id, owner_id=owner_id)
            if not task or task.get("status") not in {"pending", "running"}:
                continue

            try:
                request = AnalysisRequest(**task.get("request", {}))
            except Exception as exc:
                task_store.update_task(task_id, owner_id=owner_id, status="failed", error=str(exc))
                task_store.append_event(
                    task_id,
                    "error",
                    {
                        "error": f"Invalid persisted analysis request: {exc}",
                        "worker": worker_index,
                    },
                    owner_id=owner_id,
                )
                continue

            await run_analysis(task_id, request, owner_id=owner_id)
        finally:
            async with _queue_lock:
                _queued_task_ids.discard(task_id)
            _analysis_queue.task_done()


@router.post("/submit", response_model=AnalysisResponse)
async def submit_analysis(request: AnalysisRequest, user: AuthenticatedUser = Depends(require_user)):
    task_id = f"task_{datetime.now().strftime('%Y%m%d_%H%M%S')}_{uuid.uuid4().hex[:8]}"
    task_store.create_task(task_id, _request_to_dict(request), owner_id=user.user_id)
    await enqueue_analysis_task(task_id, user.user_id)

    return AnalysisResponse(
        task_id=task_id,
        status="pending",
        message="Analysis task submitted.",
    )


async def run_analysis(task_id: str, request: AnalysisRequest, owner_id: str):
    try:
        task_store.update_task(task_id, owner_id=owner_id, status="running")
        task_store.append_event(task_id, "status", {"task_id": task_id, "status": "running"}, owner_id=owner_id)

        model_selector = ModelSelector()
        model_mode = ModelMode.FAST if request.model == "fast" else ModelMode.PRECISE
        selected_model_config = model_selector.get_model_config(model_mode)
        success, message = model_selector.select_model(model_mode)
        if not success:
            raise RuntimeError(message)
        selected_model_name = selected_model_config.model_name if selected_model_config else getattr(settings, "OLLAMA_MODEL", "")

        loop = asyncio.get_running_loop()

        def emit_workflow_event(event: str, payload: Dict[str, Any]) -> None:
            normalized = _normalize_stream_payload(event, payload)
            loop.call_soon_threadsafe(_append_task_event, task_id, event, normalized, owner_id)

        emit_workflow_event(
            "status",
            {
                "task_id": task_id,
                "status": "model_selected",
                "model_mode": model_mode.value,
                "model_name": selected_model_name,
            },
        )

        upload_context = None
        company_codes = list(request.company_codes)
        if request.file_id:
            upload_context = get_parsed_upload_context(request.file_id, owner_id=owner_id)
            if not upload_context:
                raise RuntimeError(f"Uploaded file is not parsed or unavailable: {request.file_id}")
            uploaded_company_code = upload_context.get("company_code")
            if not company_codes and uploaded_company_code:
                company_codes = [uploaded_company_code]

        workflow_runner = WorkflowRunnerV3(
            use_mock=not request.use_online_data,
            event_callback=emit_workflow_event,
            model_name=selected_model_name,
        )

        request_simulation_params = _normalize_simulation_params(request.simulation_params)
        inferred_simulation_params = infer_simulation_params(request.query)
        selected_simulation_params = _merge_simulation_params(request_simulation_params, inferred_simulation_params)
        simulation_enabled = bool(request.enable_simulation or selected_simulation_params)

        initial_state = create_initial_state(
            query=request.query,
            user_type=request.user_type,
            company_codes=company_codes,
            enable_critique=request.enable_critique,
            enable_simulation=simulation_enabled,
        )
        initial_state["use_online_data"] = request.use_online_data
        initial_state["selected_model_name"] = selected_model_name
        initial_state["source"] = request.source
        initial_state["file_id"] = request.file_id
        initial_state["user_id"] = owner_id
        if upload_context:
            initial_state["uploaded_file_context"] = upload_context
            initial_state["uploaded_financial_data"] = upload_context.get("extracted_data", {})
        if selected_simulation_params:
            initial_state["simulation_params"] = selected_simulation_params

        result = await asyncio.to_thread(workflow_runner.run, initial_state)

        if result.get("error") or str(result.get("status", "")).lower() == "failed":
            raise RuntimeError(result.get("error") or "workflow execution failed")

        result_payload = _build_result_payload(
            task_id,
            request,
            result,
            selected_model_name=selected_model_name,
            company_codes=company_codes,
        )

        task_store.update_task(
            task_id,
            owner_id=owner_id,
            status="completed",
            result=result_payload,
            completed_at=result_payload["completed_at"],
        )
        task_store.append_event(task_id, "complete", {"result": result_payload}, owner_id=owner_id)
    except Exception as exc:
        task_store.update_task(task_id, owner_id=owner_id, status="failed", error=str(exc))
        task_store.append_event(task_id, "error", {"error": str(exc)}, owner_id=owner_id)


@router.get("/stream/{task_id}")
async def stream_analysis(task_id: str, user: AuthenticatedUser = Depends(require_user)):
    if not task_store.task_exists(task_id, owner_id=user.user_id):
        raise_api_error("TASK_NOT_FOUND")

    def to_sse(event: str, payload: Dict[str, Any]) -> str:
        return f"event: {event}\ndata: {json.dumps(payload, ensure_ascii=False)}\n\n"

    async def event_generator() -> AsyncGenerator[str, None]:
        cursor = 0

        while True:
            task = task_store.get_task(task_id, owner_id=user.user_id) or {}
            status = task.get("status", "unknown")
            events = task.get("events", [])

            while cursor < len(events):
                event_item = events[cursor]
                cursor += 1
                yield to_sse(event_item["event"], event_item["data"])

            if status in {"completed", "failed"} and cursor >= len(events):
                break

            await asyncio.sleep(0.1)

    return StreamingResponse(event_generator(), media_type="text/event-stream")


@router.get("/status/{task_id}")
async def get_task_status(task_id: str, user: AuthenticatedUser = Depends(require_user)):
    task = task_store.get_task(task_id, owner_id=user.user_id)
    if not task:
        raise_api_error("TASK_NOT_FOUND")

    return {
        "task_id": task_id,
        "status": task["status"],
        "created_at": task.get("created_at"),
        "completed_at": task.get("completed_at"),
    }


@router.get("/result/{task_id}")
async def get_task_result(task_id: str, user: AuthenticatedUser = Depends(require_user)):
    task = task_store.get_task(task_id, owner_id=user.user_id)
    if not task:
        raise_api_error("TASK_NOT_FOUND")

    if task["status"] != "completed":
        raise_api_error(
            "INVALID_TASK_STATUS",
            message=f"Task result is not ready: {task['status']}",
            details={"task_id": task_id, "status": task["status"]},
        )

    return {
        "task_id": task_id,
        "status": task["status"],
        "result": task.get("result", {}),
    }
