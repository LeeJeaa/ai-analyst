"""Upload routes for financial report parsing."""
import asyncio
import hashlib
import uuid
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, Optional, Tuple

from fastapi import APIRouter, Depends, File, UploadFile
from pydantic import BaseModel

from src.backend.core.api_errors import raise_api_error, success_response
from src.backend.core.auth import AuthenticatedUser, require_user
from src.backend.core.config import settings
from src.backend.services.company_catalog import get_company_by_code, load_company_catalog
from src.backend.services.pdf_parser_service import pdf_parser_service
from src.backend.services.upload_store import get_shared_upload_store

router = APIRouter(prefix="/upload", tags=["upload"])

UPLOAD_DIR = (Path(settings.DATA_DIR) / "uploads").resolve()
UPLOAD_DIR.mkdir(parents=True, exist_ok=True)
MAX_UPLOAD_BYTES = 10 * 1024 * 1024
ALLOWED_PDF_MIME_TYPES = {"application/pdf", "application/x-pdf"}

upload_store = get_shared_upload_store()

_parse_queue: Optional[asyncio.Queue[Tuple[str, str]]] = None
_parse_workers: list[asyncio.Task] = []
_queued_parse_ids: set[str] = set()
_parse_queue_lock: Optional[asyncio.Lock] = None


class UploadResponse(BaseModel):
    file_id: str
    filename: str
    status: str
    message: str


class ParseStatusResponse(BaseModel):
    file_id: str
    status: str
    progress: int
    parsed_data: Optional[dict]
    error_message: Optional[str]


def _safe_filename(filename: str) -> str:
    normalized = filename.replace("\\", "/").split("/")[-1].strip()
    return normalized[:180]


def _safe_owner_dir(owner_id: str) -> Path:
    digest = hashlib.sha256(owner_id.encode("utf-8")).hexdigest()[:16]
    path = UPLOAD_DIR / digest
    path.mkdir(parents=True, exist_ok=True)
    return path


def _validate_pdf_upload(filename: str, content_type: Optional[str], contents: bytes) -> str:
    safe_name = _safe_filename(filename)
    if not safe_name:
        raise_api_error("FILE_UPLOAD_FAILED", message="Filename is required.")

    if not safe_name.lower().endswith(".pdf"):
        raise_api_error("UNSUPPORTED_FILE_TYPE", details={"filename": safe_name})

    if content_type and content_type.lower() not in ALLOWED_PDF_MIME_TYPES:
        raise_api_error(
            "UNSUPPORTED_FILE_TYPE",
            message="Only PDF uploads are allowed.",
            details={"filename": safe_name, "content_type": content_type},
        )

    if not contents:
        raise_api_error("FILE_UPLOAD_FAILED", message="Uploaded file is empty.", details={"filename": safe_name})

    if len(contents) > MAX_UPLOAD_BYTES:
        raise_api_error(
            "FILE_UPLOAD_FAILED",
            message="File size exceeds 10MB limit.",
            details={"filename": safe_name},
        )

    if not contents.startswith(b"%PDF-"):
        raise_api_error(
            "UNSUPPORTED_FILE_TYPE",
            message="File content is not a valid PDF header.",
            details={"filename": safe_name},
        )

    if b"%%EOF" not in contents[-4096:]:
        raise_api_error(
            "FILE_UPLOAD_FAILED",
            message="PDF appears truncated or malformed.",
            details={"filename": safe_name},
        )

    return safe_name


def _guess_company_code(filename: str) -> Optional[str]:
    normalized_filename = filename.lower()
    for company in load_company_catalog():
        code = str(company.get("code") or "").strip().upper()
        candidates = {
            code,
            str(company.get("name") or "").strip(),
            str(company.get("full_name") or "").strip(),
        }
        for candidate in candidates:
            if candidate and candidate.lower() in normalized_filename:
                return code
    return None


def _model_to_dict(value: Any) -> Dict[str, Any]:
    if hasattr(value, "model_dump"):
        return value.model_dump()
    if hasattr(value, "dict"):
        return value.dict()
    return dict(value or {})


def _company_name_from_code(company_code: Optional[str]) -> Optional[str]:
    if not company_code:
        return None
    company = get_company_by_code(company_code)
    return company["name"] if company else None


def _enrich_parsed_data(parsed_data: Dict[str, Any], filename: str) -> Dict[str, Any]:
    company_code = parsed_data.get("company_code") or _guess_company_code(filename)
    company_name = parsed_data.get("company_name") or _company_name_from_code(company_code)

    return {
        **parsed_data,
        "company_code": company_code,
        "company_name": company_name,
    }


async def _finish_parse(file_id: str, owner_id: str) -> None:
    task = upload_store.get_upload(file_id, owner_id=owner_id)
    if not task:
        return

    upload_store.update_upload(file_id, owner_id=owner_id, status="parsing", progress=20, error_message=None)

    def progress_callback(step: str, message: str, progress: int) -> None:
        upload_store.update_upload(file_id, owner_id=owner_id, status="parsing", progress=progress)
        upload_store.append_log(file_id, f"{step}: {message}", owner_id=owner_id)

    try:
        def parse_file():
            current_task = upload_store.get_upload(file_id, owner_id=owner_id) or task
            return asyncio.run(
                pdf_parser_service.parse_pdf(
                    current_task["file_path"],
                    file_id,
                    progress_callback=progress_callback,
                    source_filename=current_task["filename"],
                )
            )

        parsed_model = await asyncio.to_thread(parse_file)
        current_task = upload_store.get_upload(file_id, owner_id=owner_id) or task
        upload_store.update_upload(
            file_id,
            owner_id=owner_id,
            parsed_data=_enrich_parsed_data(_model_to_dict(parsed_model), current_task["filename"]),
            status="parsed",
            progress=100,
            error_message=None,
        )
    except Exception as exc:
        upload_store.update_upload(
            file_id,
            owner_id=owner_id,
            parsed_data=None,
            status="error",
            progress=100,
            error_message=str(exc),
        )


async def start_upload_parse_workers() -> None:
    global _parse_queue, _parse_queue_lock

    if _parse_queue is None:
        _parse_queue = asyncio.Queue()
    if _parse_queue_lock is None:
        _parse_queue_lock = asyncio.Lock()

    active_workers = [worker for worker in _parse_workers if not worker.done()]
    _parse_workers[:] = active_workers

    target_count = max(1, int(settings.UPLOAD_PARSE_WORKER_CONCURRENCY))
    while len(_parse_workers) < target_count:
        _parse_workers.append(asyncio.create_task(_upload_parse_worker()))


async def stop_upload_parse_workers() -> None:
    for worker in _parse_workers:
        worker.cancel()
    if _parse_workers:
        await asyncio.gather(*_parse_workers, return_exceptions=True)
    _parse_workers.clear()


async def enqueue_upload_parse(file_id: str, owner_id: str) -> bool:
    await start_upload_parse_workers()
    assert _parse_queue is not None
    assert _parse_queue_lock is not None

    async with _parse_queue_lock:
        if file_id in _queued_parse_ids:
            return False
        _queued_parse_ids.add(file_id)
        await _parse_queue.put((file_id, owner_id))
        return True


async def recover_upload_parse_tasks() -> int:
    recoverable_tasks = upload_store.list_uploads_by_status(["uploaded", "parsing"])
    recovered_count = 0

    for task in recoverable_tasks:
        file_id = task["file_id"]
        owner_id = task["owner_id"]
        if task["status"] == "parsing":
            upload_store.update_upload(
                file_id,
                owner_id=owner_id,
                status="uploaded",
                progress=min(int(task.get("progress", 20) or 20), 95),
                error_message=None,
            )
            upload_store.append_log(file_id, "system: recovered after service restart and requeued", owner_id=owner_id)
        if await enqueue_upload_parse(file_id, owner_id):
            recovered_count += 1

    return recovered_count


async def _upload_parse_worker() -> None:
    assert _parse_queue is not None
    assert _parse_queue_lock is not None

    while True:
        file_id, owner_id = await _parse_queue.get()
        try:
            task = upload_store.get_upload(file_id, owner_id=owner_id)
            if task and task.get("status") != "parsed":
                await _finish_parse(file_id, owner_id)
        finally:
            async with _parse_queue_lock:
                _queued_parse_ids.discard(file_id)
            _parse_queue.task_done()


def get_parsed_upload_context(file_id: str, owner_id: Optional[str] = None) -> Optional[Dict[str, Any]]:
    task = upload_store.get_upload(file_id, owner_id=owner_id)
    if not task or task.get("status") != "parsed":
        return None

    parsed_data = task.get("parsed_data")
    return dict(parsed_data) if isinstance(parsed_data, dict) else None


def _ensure_task(file_id: str, owner_id: str) -> Dict[str, Any]:
    task = upload_store.get_upload(file_id, owner_id=owner_id)
    if not task:
        raise_api_error("FILE_NOT_FOUND", details={"file_id": file_id})
    return task


async def _trigger_parse(file_id: str, owner_id: str) -> Dict[str, Any]:
    task = _ensure_task(file_id, owner_id)
    if task["status"] in {"parsing", "parsed"}:
        return task

    await enqueue_upload_parse(file_id, owner_id)
    return task


@router.post("/financial-report", response_model=UploadResponse)
async def upload_financial_report(
    file: UploadFile = File(...),
    user: AuthenticatedUser = Depends(require_user),
):
    contents = await file.read()
    filename = _validate_pdf_upload(file.filename or "", file.content_type, contents)

    file_id = f"file_{datetime.now().strftime('%Y%m%d_%H%M%S')}_{uuid.uuid4().hex[:8]}"
    file_path = _safe_owner_dir(user.user_id) / f"{file_id}.pdf"

    try:
        with open(file_path, "wb") as handle:
            handle.write(contents)
    except Exception as exc:
        raise_api_error("FILE_UPLOAD_FAILED", details={"filename": filename, "reason": str(exc)})

    upload_store.create_upload(file_id, user.user_id, filename, str(file_path))
    await _trigger_parse(file_id, user.user_id)

    return UploadResponse(
        file_id=file_id,
        filename=filename,
        status="uploaded",
        message="File uploaded successfully.",
    )


@router.get("/status/{file_id}", response_model=ParseStatusResponse)
async def get_parse_status(file_id: str, user: AuthenticatedUser = Depends(require_user)):
    task = _ensure_task(file_id, user.user_id)
    return ParseStatusResponse(
        file_id=file_id,
        status=task["status"],
        progress=task.get("progress", 0),
        parsed_data=task.get("parsed_data"),
        error_message=task.get("error_message"),
    )


@router.post("/parse/{file_id}")
async def start_parsing(file_id: str, user: AuthenticatedUser = Depends(require_user)):
    task = await _trigger_parse(file_id, user.user_id)
    return success_response(
        {
            "file_id": file_id,
            "status": task["status"],
        },
        message="Parse started.",
    )


@router.post("/analyze/{file_id}")
async def analyze_uploaded_file(file_id: str, user: AuthenticatedUser = Depends(require_user)):
    task = await _trigger_parse(file_id, user.user_id)
    return success_response(
        {
            "file_id": file_id,
            "status": task["status"],
        },
        message="Analyze started.",
    )


@router.get("/result/{file_id}")
async def get_parse_result(file_id: str, user: AuthenticatedUser = Depends(require_user)):
    task = _ensure_task(file_id, user.user_id)
    if task["status"] != "parsed":
        raise_api_error(
            "FILE_PARSE_FAILED",
            message=f"File is not parsed yet: {task['status']}",
            details={"file_id": file_id, "status": task["status"]},
        )

    return task.get("parsed_data", {})
