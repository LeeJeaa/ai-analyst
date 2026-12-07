"""研报数据真实服务实现。"""

from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional

from src.backend.models.research_data import (
    ResearchReportContent,
    ResearchReportMetadata,
    ResearchSearchQuery,
    ResearchSearchResult,
)
from src.backend.models.api_models import ResearchSearchQuery as InternalResearchSearchQuery
from src.backend.models.db.financial_models import Company, ResearchReport
from src.backend.services.ab_interface import (
    get_db_session,
    search_research_reports as _search_reports,
)
from src.backend.services.research_metadata import extract_report_metadata
from src.backend.services.research_report_service import ResearchReportService

PROJECT_ROOT = Path(__file__).resolve().parents[3]
DATA_SAMPLE_DIR = PROJECT_ROOT / "data" / "data_sample"


def _looks_corrupted(value: Optional[str]) -> bool:
    if not value:
        return False
    text = str(value)
    return "?" in text and text.count("?") >= max(3, len(text) // 5)


def _read_text(path: Path) -> str:
    for encoding in ("utf-8", "utf-8-sig", "gbk", "gb18030"):
        try:
            return path.read_text(encoding=encoding)
        except UnicodeDecodeError:
            continue
    return path.read_text(encoding="utf-8", errors="ignore")


def _resolve_report_source_path(report: ResearchReport) -> Optional[Path]:
    raw_path = Path(str(report.file_path)) if report.file_path else None
    if raw_path and raw_path.exists():
        return raw_path

    if not DATA_SAMPLE_DIR.exists():
        return None

    raw_text = str(report.file_path or report.title or "")
    parser_hint = None
    for candidate in ("marker", "pymupdf"):
        if candidate in raw_text.lower():
            parser_hint = candidate
            break

    title_prefix = ""
    for char in str(report.title or ""):
        if char.isalnum():
            title_prefix += char
        else:
            break

    candidates = list(DATA_SAMPLE_DIR.rglob("*.md"))
    if parser_hint:
        parser_candidates = [path for path in candidates if parser_hint in [part.lower() for part in path.parts]]
        if parser_candidates:
            candidates = parser_candidates

    if title_prefix:
        prefixed = [path for path in candidates if path.stem.startswith(title_prefix)]
        if prefixed:
            candidates = prefixed

    return candidates[0] if candidates else None


def _derive_title(report: ResearchReport, source_path: Optional[Path]) -> str:
    if not _looks_corrupted(report.title):
        return report.title
    return source_path.stem if source_path else report.title


def _derive_summary(report: ResearchReport, source_path: Optional[Path]) -> Optional[str]:
    if report.summary and not _looks_corrupted(report.summary):
        return report.summary
    if not source_path:
        return report.summary

    text = _read_text(source_path)
    lines = [
        line.strip(" #\t")
        for line in text.splitlines()
        if line.strip()
        and not line.strip().startswith("|")
        and not line.strip().startswith("![](")
        and "重要提示" not in line
        and "目录" not in line
        and "免责声明" not in line
    ]
    summary = " ".join(lines[:4]).strip()
    return summary[:500] if summary else report.summary


def _load_runtime_metadata(report: Optional[ResearchReport], source_path: Optional[Path]) -> Dict[str, Any]:
    if not report:
        return {}
    target_path = source_path or (Path(str(report.file_path)) if report.file_path else None)
    if not target_path or not str(target_path).lower().endswith(".md") or not target_path.exists():
        return {}
    try:
        return extract_report_metadata(target_path, report_type=report.report_type)
    except Exception:
        return {}


def _is_financial_report(report_type: Optional[str], source_path: Optional[Path]) -> bool:
    text = str(report_type or "")
    if "财务报告" in text or "年报" in text or "半年报" in text:
        return True
    if source_path and "财务报告" in str(source_path):
        return True
    return False


def _normalize_report_metadata_fields(
    report_type: Optional[str],
    source_path: Optional[Path],
    publish_date: Optional[str],
    institution: Optional[str],
) -> tuple[Optional[str], Optional[str]]:
    normalized_publish_date = publish_date
    normalized_institution = institution
    if normalized_institution:
        institution_text = str(normalized_institution).strip()
        valid_suffixes = ("证券", "证券研究所", "证券股份有限公司", "研究所", "银行", "基金")
        if len(institution_text) > 18 or not institution_text.endswith(valid_suffixes):
            normalized_institution = None
    if _is_financial_report(report_type, source_path):
        normalized_institution = None
        if normalized_publish_date and normalized_publish_date.endswith("-01-01"):
            normalized_publish_date = None
    return normalized_publish_date, normalized_institution


class ResearchDataService:
    """研报数据服务真实实现。"""
    
    @staticmethod
    async def search_research_reports(query: ResearchSearchQuery) -> ResearchSearchResult:
        """语义检索研报，底层复用现有 A/B 对接实现。"""
        started_at = datetime.now()

        internal_query = InternalResearchSearchQuery(
            query=query.query,
            company_code=query.company_code,
            top_k=query.top_k,
        )
        internal_result = await _search_reports(internal_query)

        results: List[Dict[str, Any]] = []
        for item in internal_result.results:
            results.append({
                "report_id": item.report_id,
                "title": item.title,
                "content": item.content or item.content_snippet,
                "page": None,
                "score": item.similarity_score if item.similarity_score is not None else item.relevance_score,
                "source": item.source,
            })

        elapsed_ms = int((datetime.now() - started_at).total_seconds() * 1000)
        return ResearchSearchResult(
            results=results,
            total_found=getattr(internal_result, "total", len(results)),
            query_time_ms=elapsed_ms,
        )
    
    @staticmethod
    async def get_report_metadata(report_id: str) -> Optional[ResearchReportMetadata]:
        """获取研报元数据。"""
        try:
            report_id_int = int(report_id)
        except (TypeError, ValueError):
            return None

        with get_db_session() as session:
            service = ResearchReportService(db_session=session)
            report_dict = service.get_report_by_id(report_id_int)
            if not report_dict:
                return None

            company = None
            company_code = report_dict.get("company_code")
            if company_code:
                company = session.query(Company).filter(Company.stock_code == company_code).first()

            report_obj = session.query(ResearchReport).filter(ResearchReport.id == report_id_int).first()
            source_path = _resolve_report_source_path(report_obj) if report_obj else None
            runtime_meta = _load_runtime_metadata(report_obj, source_path)
            created_at = report_dict.get("created_at")
            publish_date = (
                report_dict.get("publish_date")
                or getattr(report_obj, "publish_date", None)
                or runtime_meta.get("publish_date")
            )
            author = report_dict.get("author") or getattr(report_obj, "author", None) or runtime_meta.get("author")
            institution = (
                report_dict.get("institution")
                or getattr(report_obj, "institution", None)
                or runtime_meta.get("institution")
            )
            publish_date, institution = _normalize_report_metadata_fields(
                report_dict.get("report_type"),
                source_path,
                publish_date,
                institution,
            )
            page_count = (
                report_dict.get("page_count")
                or getattr(report_obj, "page_count", None)
                or runtime_meta.get("page_count")
            )

            return ResearchReportMetadata(
                report_id=str(report_dict["id"]),
                title=_derive_title(report_obj, source_path) if report_obj else report_dict["title"],
                author=author,
                institution=institution,
                publish_date=publish_date,
                report_type=report_dict.get("report_type"),
                company_code=company_code,
                company_name=(company.company_name or company.stock_name) if company else None,
                industry=company.industry if company else None,
                page_count=page_count,
                summary=_derive_summary(report_obj, source_path) if report_obj else report_dict.get("summary"),
                file_path=str(source_path) if source_path else report_dict.get("file_path"),
                file_size=None,
                sentiment=None,
                key_points=None,
            )
    
    @staticmethod
    async def get_report_content(report_id: str) -> Optional[ResearchReportContent]:
        """获取研报内容。"""
        try:
            report_id_int = int(report_id)
        except (TypeError, ValueError):
            return None

        with get_db_session() as session:
            report = session.query(ResearchReport).filter(ResearchReport.id == report_id_int).first()
            if not report:
                return None

            source_path = _resolve_report_source_path(report)
            if source_path:
                raw_text = _read_text(source_path)
            elif hasattr(report, "content") and getattr(report, "content"):
                raw_text = getattr(report, "content")
            else:
                raw_text = _derive_summary(report, source_path) or report.summary or ""

            paragraphs = [p.strip() for p in raw_text.split("\n\n") if p and p.strip()]
            chunks = [
                {
                    "chunk_id": f"{report_id}_P{i + 1}",
                    "page": None,
                    "content": para,
                    "type": "text",
                    "position": i + 1,
                }
                for i, para in enumerate(paragraphs)
            ]

            return ResearchReportContent(
                report_id=report_id,
                chunks=chunks,
                abstract=_derive_summary(report, source_path),
                investment_highlights=None,
                risk_warnings=None,
                tables=None,
                full_text=raw_text or None,
            )
    
    @staticmethod
    async def list_reports_by_company(
        company_code: str,
        limit: int = 10
    ) -> List[ResearchReportMetadata]:
        """获取企业研报列表。"""
        with get_db_session() as session:
            company = session.query(Company).filter(Company.stock_code == company_code).first()
            if not company:
                return []

            service = ResearchReportService(db_session=session)
            reports = service.search_reports_by_company(stock_code=company_code, limit=limit)

            result: List[ResearchReportMetadata] = []
            for report_dict in reports:
                report_obj = session.query(ResearchReport).filter(ResearchReport.id == report_dict["id"]).first()
                source_path = _resolve_report_source_path(report_obj) if report_obj else None
                runtime_meta = _load_runtime_metadata(report_obj, source_path)
                created_at = report_dict.get("created_at")
                publish_date = (
                    report_dict.get("publish_date")
                    or getattr(report_obj, "publish_date", None)
                    or runtime_meta.get("publish_date")
                )
                institution = (
                    report_dict.get("institution")
                    or getattr(report_obj, "institution", None)
                    or runtime_meta.get("institution")
                )
                publish_date, institution = _normalize_report_metadata_fields(
                    report_dict.get("report_type"),
                    source_path,
                    publish_date,
                    institution,
                )
                result.append(ResearchReportMetadata(
                    report_id=str(report_dict["id"]),
                    title=_derive_title(report_obj, source_path) if report_obj else report_dict["title"],
                    author=report_dict.get("author") or getattr(report_obj, "author", None) or runtime_meta.get("author"),
                    institution=institution,
                    publish_date=publish_date,
                    report_type=report_dict.get("report_type"),
                    company_code=company_code,
                    company_name=company.company_name or company.stock_name,
                    industry=company.industry,
                    page_count=(
                        report_dict.get("page_count")
                        or getattr(report_obj, "page_count", None)
                        or runtime_meta.get("page_count")
                    ),
                    summary=_derive_summary(report_obj, source_path) if report_obj else report_dict.get("summary"),
                    file_path=str(source_path) if source_path else report_dict.get("file_path"),
                    file_size=None,
                    sentiment=None,
                    key_points=None,
                )
                )

            return result
