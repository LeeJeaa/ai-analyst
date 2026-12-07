# src/backend/api/pdf.py
"""PDF upload and parse routes."""

import os
import tempfile
from typing import Any, Dict
from uuid import uuid4

from fastapi import APIRouter, File, HTTPException, UploadFile

if __package__:
    from ..models.api_models import ParsedFinancialData
    from ..services.ab_interface import parse_uploaded_pdf
    from ..services.exceptions import DataServiceError, FileParseError, FileTooLargeError, InvalidFileFormatError
else:  # pragma: no cover - support running from src/backend
    from models.api_models import ParsedFinancialData
    from services.ab_interface import parse_uploaded_pdf
    from services.exceptions import DataServiceError, FileParseError, FileTooLargeError, InvalidFileFormatError

router = APIRouter(prefix="/api/v1/upload", tags=["PDF 上传"])

UPLOAD_TASKS: Dict[str, Dict[str, Any]] = {}


def _set_upload_task(file_id: str, **kwargs) -> Dict[str, Any]:
    task = UPLOAD_TASKS.setdefault(
        file_id,
        {
            "file_id": file_id,
            "status": "pending",
            "progress": 0,
            "parsed_data": None,
            "error_message": None,
            "result": None,
        },
    )
    task.update(kwargs)
    return task


@router.post("/financial-report", response_model=ParsedFinancialData)
@router.post("/parse", response_model=ParsedFinancialData)
async def parse_pdf(file: UploadFile = File(...)):
    """上传并解析财务 PDF 文件。"""
    if not file.filename.endswith(".pdf"):
        raise HTTPException(status_code=400, detail="INVALID_FILE_FORMAT: 仅支持 PDF 文件")

    content = await file.read()
    if len(content) > 10 * 1024 * 1024:
        raise HTTPException(status_code=413, detail="FILE_TOO_LARGE: 文件不能超过 10MB")

    with tempfile.NamedTemporaryFile(suffix=".pdf", delete=False) as tmp:
        tmp.write(content)
        tmp_path = tmp.name

    original_name = os.path.splitext(file.filename)[0]
    file_id = f"{original_name}-{uuid4().hex[:8]}"
    _set_upload_task(file_id, status="uploaded", progress=5, parsed_data=None, error_message=None, result=None)

    def progress_callback(step: str, message: str, progress: int):
        del message
        _set_upload_task(file_id, status=step, progress=progress, error_message=None)

    try:
        _set_upload_task(file_id, status="parsing", progress=10)
        result = await parse_uploaded_pdf(tmp_path, file_id, progress_callback=progress_callback)
        payload = result.model_dump()
        _set_upload_task(file_id, status="parsed", progress=100, parsed_data=payload, result=payload, error_message=None)
        return result
    except (FileTooLargeError, InvalidFileFormatError) as exc:
        _set_upload_task(file_id, status="failed", progress=100, error_message=str(exc))
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except FileParseError as exc:
        _set_upload_task(file_id, status="failed", progress=100, error_message=str(exc))
        raise HTTPException(status_code=500, detail=str(exc)) from exc
    except DataServiceError as exc:
        _set_upload_task(file_id, status="failed", progress=100, error_message=str(exc))
        raise HTTPException(status_code=500, detail=str(exc)) from exc
    finally:
        os.unlink(tmp_path)


@router.get("/status/{file_id}")
async def upload_status(file_id: str):
    """查询上传任务的当前状态。"""
    task = UPLOAD_TASKS.get(file_id)
    if task is None:
        raise HTTPException(status_code=404, detail=f"未找到上传任务 {file_id}")

    return {
        "file_id": task["file_id"],
        "status": task["status"],
        "progress": task["progress"],
        "parsed_data": task["parsed_data"],
        "error_message": task["error_message"],
    }


@router.post("/analyze/{file_id}")
async def analyze_upload(file_id: str):
    """查询上传文件的解析结果并进入分析阶段。"""
    task = UPLOAD_TASKS.get(file_id)
    if task is None:
        raise HTTPException(status_code=404, detail=f"未找到上传任务 {file_id}")

    if task.get("status") != "parsed":
        return {
            "file_id": task["file_id"],
            "status": task["status"],
            "progress": task["progress"],
            "parsed_data": task["parsed_data"],
            "error_message": "文件尚未解析完成，暂时无法进入分析" if task.get("status") != "failed" else task.get("error_message"),
        }

    _set_upload_task(file_id, status="analyzed", progress=100)
    task = UPLOAD_TASKS[file_id]
    return {
        "file_id": task["file_id"],
        "status": task["status"],
        "progress": task["progress"],
        "parsed_data": task["parsed_data"],
        "error_message": task["error_message"],
    }


@router.get("/result/{file_id}")
async def upload_result(file_id: str):
    """读取上传任务的最终解析结果。"""
    task = UPLOAD_TASKS.get(file_id)
    if task is None:
        raise HTTPException(status_code=404, detail=f"未找到上传任务 {file_id}")

    if task.get("result") is None:
        raise HTTPException(status_code=404, detail=f"上传任务 {file_id} 暂无结果")

    return task["result"]
