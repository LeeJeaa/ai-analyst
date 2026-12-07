"""Shared API error definitions and helpers."""
from dataclasses import dataclass
from typing import Any, Dict, Optional


@dataclass(frozen=True)
class ErrorDefinition:
    status_code: int
    code: str
    message: str
    biz_code: Optional[int] = None


ERROR_DEFINITIONS: Dict[str, ErrorDefinition] = {
    "ANALYSIS_FAILED": ErrorDefinition(500, "ANALYSIS_FAILED", "分析失败", 4001),
    "LLM_SERVICE_ERROR": ErrorDefinition(502, "LLM_SERVICE_ERROR", "LLM服务错误", 4002),
    "TIMEOUT": ErrorDefinition(504, "TIMEOUT", "任务超时", 4003),
    "FILE_UPLOAD_FAILED": ErrorDefinition(500, "FILE_UPLOAD_FAILED", "文件上传失败", 5001),
    "FILE_PARSE_FAILED": ErrorDefinition(500, "FILE_PARSE_FAILED", "文件解析失败", 5002),
    "UNSUPPORTED_FILE_TYPE": ErrorDefinition(400, "UNSUPPORTED_FILE_TYPE", "不支持的文件类型", 5003),
    "HISTORY_NOT_FOUND": ErrorDefinition(404, "HISTORY_NOT_FOUND", "历史记录不存在", 6001),
    "ONLINE_DATA_ERROR": ErrorDefinition(502, "ONLINE_DATA_ERROR", "在线数据获取失败", 6002),
    "TASK_NOT_FOUND": ErrorDefinition(404, "TASK_NOT_FOUND", "任务不存在"),
    "INVALID_TASK_STATUS": ErrorDefinition(400, "INVALID_TASK_STATUS", "任务状态不允许当前操作"),
    "FILE_NOT_FOUND": ErrorDefinition(404, "FILE_NOT_FOUND", "文件不存在"),
    "INVALID_MODEL_ID": ErrorDefinition(400, "INVALID_MODEL_ID", "无效的模型ID"),
    "BAD_REQUEST": ErrorDefinition(400, "BAD_REQUEST", "请求参数错误"),
    "UNAUTHENTICATED": ErrorDefinition(401, "UNAUTHENTICATED", "Authentication is required."),
    "FORBIDDEN": ErrorDefinition(403, "FORBIDDEN", "You do not have access to this resource."),
    "AUTH_NOT_CONFIGURED": ErrorDefinition(503, "AUTH_NOT_CONFIGURED", "API authentication is not configured."),
}


class ApiError(Exception):
    def __init__(
        self,
        definition: ErrorDefinition,
        message: Optional[str] = None,
        details: Optional[Dict[str, Any]] = None,
    ):
        self.definition = definition
        self.payload = {
            "success": False,
            "error": {
                "biz_code": definition.biz_code,
                "code": definition.code,
                "message": message or definition.message,
                "details": details or {},
            },
        }
        super().__init__(self.payload["error"]["message"])

    @property
    def status_code(self) -> int:
        return self.definition.status_code


def raise_api_error(key: str, message: Optional[str] = None, details: Optional[Dict[str, Any]] = None) -> None:
    definition = ERROR_DEFINITIONS[key]
    raise ApiError(definition, message=message, details=details)


def success_response(data: Optional[Dict[str, Any]] = None, message: str = "success") -> Dict[str, Any]:
    return {
        "success": True,
        "message": message,
        "data": data or {},
    }
