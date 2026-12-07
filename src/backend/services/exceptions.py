"""Shared service exceptions for the A-B integration layer."""


class DataServiceError(Exception):
    """Base exception for backend service errors."""

    def __init__(self, code: int, message: str, detail: str = ""):
        self.code = code
        self.message = message
        self.detail = detail
        super().__init__(f"[{code}] {message}: {detail}" if detail else f"[{code}] {message}")


class CompanyNotFoundError(DataServiceError):
    def __init__(self, company_code: str = ""):
        super().__init__(1001, "COMPANY_NOT_FOUND", f"未找到企业: {company_code}")


class FileNotFoundError(DataServiceError):
    def __init__(self, detail: str = ""):
        super().__init__(1002, "FILE_NOT_FOUND", detail)


class FinancialDataNotFoundError(DataServiceError):
    def __init__(self, detail: str = ""):
        super().__init__(1003, "FINANCIAL_DATA_NOT_FOUND", detail)


class ResearchReportNotFoundError(DataServiceError):
    def __init__(self, detail: str = ""):
        super().__init__(2001, "RESEARCH_REPORT_NOT_FOUND", detail)


class MacroDataNotFoundError(DataServiceError):
    def __init__(self, detail: str = ""):
        super().__init__(3001, "MACRO_DATA_NOT_FOUND", detail)


class TaskNotFoundError(DataServiceError):
    def __init__(self, task_id: str = ""):
        super().__init__(4001, "TASK_NOT_FOUND", f"未找到任务 ID: {task_id}")


class HistoryNotFoundError(DataServiceError):
    def __init__(self, detail: str = ""):
        super().__init__(4002, "HISTORY_NOT_FOUND", detail)


class InvalidModelError(DataServiceError):
    def __init__(self, model: str = ""):
        super().__init__(4003, "INVALID_MODEL", f"无效模型: {model}")


class FileTooLargeError(DataServiceError):
    def __init__(self, detail: str = "文件不能超过 10MB"):
        super().__init__(5001, "FILE_TOO_LARGE", detail)


class FileParseError(DataServiceError):
    def __init__(self, detail: str = ""):
        super().__init__(5002, "FILE_PARSE_FAILED", detail)


class InvalidFileFormatError(DataServiceError):
    def __init__(self, detail: str = "仅支持 PDF 文件"):
        super().__init__(5003, "INVALID_FILE_FORMAT", detail)


class OnlineDataError(DataServiceError):
    def __init__(self, detail: str = ""):
        super().__init__(6002, "ONLINE_DATA_ERROR", detail)
