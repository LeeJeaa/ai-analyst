"""A-B integration service facade."""

from __future__ import annotations

import hashlib
import json
import logging
import re
from datetime import date, datetime
from functools import lru_cache
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional, Tuple

import pandas as pd
from sqlalchemy.exc import SQLAlchemyError

from .company_catalog import (
    get_company_by_code,
    get_company_business_type,
    get_company_by_name,
    get_company_name,
    load_company_catalog,
)
from .exceptions import CompanyNotFoundError, FinancialDataNotFoundError
from .financial_quality import sanitize_financial_record
from .infrastructure.db import get_db_session
from .research_metadata import extract_report_metadata, read_text
from ..core.config import settings
from ..models.api_models import (
    FinancialCompareResult,
    FinancialMetricComparisonItem,
    FinancialMetrics,
    ResearchReportDetail,
    ResearchReportItem,
    ResearchReportList,
    ResearchSearchQuery,
    ResearchSearchResult,
)
from ..models.db.financial_models import Company, FinancialReport, ResearchReport

logger = logging.getLogger(__name__)

PROJECT_ROOT = Path(__file__).resolve().parents[3]
DATA_ROOT = PROJECT_ROOT / "data"
OUTPUT_DIR = DATA_ROOT / "output"
PROCESSED_FINANCIAL_DIR = DATA_ROOT / "processed" / "财务报告"
DATA_SAMPLE_DIR = DATA_ROOT / "data_sample"
NON_COMPANY_OUTPUT_DIRS = {"chroma_storage"}
PERIOD_END_BY_CODE = {1: "03-31", 2: "06-30", 3: "09-30", 4: "12-31"}
FINANCIAL_REPORT_TYPE_LABEL = "\u8d22\u52a1\u62a5\u544a"
LOCAL_RESEARCH_SOURCE = "local-markdown"
DB_RESEARCH_SOURCE = "postgresql"
OUTPUT_FALLBACK_SOURCE = "data_output_fallback"
PROCESSED_FINANCIAL_SOURCE = "processed_financial_report_fallback"
DB_FINANCIAL_SOURCE = "postgresql"

FINANCIAL_FIELDS = {
    "revenue",
    "operating_cost",
    "gross_profit",
    "operating_profit",
    "net_profit",
    "total_assets",
    "current_assets",
    "inventory",
    "total_liabilities",
    "current_liabilities",
    "total_equity",
    "operating_cash_flow",
    "investing_cash_flow",
    "financing_cash_flow",
    "gross_margin",
    "net_margin",
    "roe",
    "roa",
    "debt_ratio",
    "current_ratio",
    "quick_ratio",
}
LOWER_IS_BETTER_METRICS = {"debt_ratio", "operating_cost"}
FINANCIAL_QUERY_KEYWORDS = (
    "\u5e74\u62a5",
    "\u534a\u5e74\u62a5",
    "\u5b63\u62a5",
    "\u8d22\u62a5",
    "\u8d22\u52a1",
    "revenue",
    "net profit",
    "gross margin",
    "roe",
)
POSITIVE_SENTIMENT_KEYWORDS = (
    "\u589e\u957f",
    "\u6539\u5584",
    "\u56de\u6696",
    "\u5f3a\u52b2",
    "\u7a81\u7834",
)
NEGATIVE_SENTIMENT_KEYWORDS = (
    "\u4e0b\u6ed1",
    "\u4e0b\u8dcc",
    "\u627f\u538b",
    "\u98ce\u9669",
    "\u4e8f\u635f",
)


def _normalize_company_code(value: Any) -> str:
    return str(value or "").strip().upper()


def _coerce_float(value: Any) -> Optional[float]:
    if value in (None, "", "None"):
        return None
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    if pd.isna(number):
        return None
    return number


def _coerce_int(value: Any) -> Optional[int]:
    if value in (None, "", "None"):
        return None
    try:
        return int(value)
    except (TypeError, ValueError):
        return None


def _parse_report_date(
    value: Any,
    report_year: Optional[int] = None,
    report_period: Optional[int] = None,
) -> Optional[date]:
    if value:
        text = str(value).strip()
        for fmt in ("%Y-%m-%d", "%Y-%m", "%Y/%m/%d", "%Y/%m"):
            try:
                parsed = datetime.strptime(text, fmt)
                return parsed.date().replace(day=1) if fmt in {"%Y-%m", "%Y/%m"} else parsed.date()
            except ValueError:
                continue
    if report_year:
        month_day = PERIOD_END_BY_CODE.get(report_period or 4, "12-31")
        return datetime.strptime(f"{report_year}-{month_day}", "%Y-%m-%d").date()
    return None


def _format_period_label(report_year: Optional[int], report_period: Optional[int]) -> Optional[str]:
    if not report_year:
        return None
    if report_period in PERIOD_END_BY_CODE:
        return f"{report_year}-{PERIOD_END_BY_CODE[report_period]}"
    return str(report_year)


def _complete_financial_record(record: Dict[str, Any]) -> Dict[str, Any]:
    clean = sanitize_financial_record(record)

    revenue = _coerce_float(clean.get("revenue"))
    operating_cost = _coerce_float(clean.get("operating_cost"))
    gross_profit = _coerce_float(clean.get("gross_profit"))
    net_profit = _coerce_float(clean.get("net_profit"))
    total_assets = _coerce_float(clean.get("total_assets"))
    total_liabilities = _coerce_float(clean.get("total_liabilities"))
    total_equity = _coerce_float(clean.get("total_equity"))
    current_assets = _coerce_float(clean.get("current_assets"))
    current_liabilities = _coerce_float(clean.get("current_liabilities"))
    inventory = _coerce_float(clean.get("inventory")) or 0.0

    if revenue and gross_profit is None and operating_cost is not None:
        clean["gross_profit"] = revenue - operating_cost
        gross_profit = clean["gross_profit"]
    if revenue and operating_cost is None and gross_profit is not None:
        clean["operating_cost"] = revenue - gross_profit
    if revenue and clean.get("gross_margin") is None and gross_profit is not None:
        clean["gross_margin"] = gross_profit / revenue
    if revenue and net_profit is not None and clean.get("net_margin") is None:
        clean["net_margin"] = net_profit / revenue
    if total_assets and total_liabilities is not None and total_equity is None:
        clean["total_equity"] = total_assets - total_liabilities
        total_equity = clean["total_equity"]
    if total_assets and total_liabilities is not None and clean.get("debt_ratio") is None:
        clean["debt_ratio"] = total_liabilities / total_assets
    if net_profit is not None and total_equity not in (None, 0) and clean.get("roe") is None:
        clean["roe"] = net_profit / total_equity
    if net_profit is not None and total_assets not in (None, 0) and clean.get("roa") is None:
        clean["roa"] = net_profit / total_assets
    if current_assets is not None and current_liabilities not in (None, 0):
        clean["current_ratio"] = current_assets / current_liabilities
        clean["quick_ratio"] = (current_assets - inventory) / current_liabilities

    return clean


def _build_local_financial_report(company_code: str, report_year: int) -> Dict[str, Any]:
    """Build a deterministic degraded fallback financial record.

    This is only used when no formal database or parsed output record is
    available. The provenance fields are intentionally explicit so downstream
    consumers never confuse local fallback values with audited source data.
    """
    normalized = _normalize_company_code(company_code)
    seed = sum(ord(char) for char in normalized)
    scale = 0.82 + (seed % 37) / 100
    revenue = round(1_000_000_000 * scale, 2)
    gross_margin = 0.18 + (seed % 9) / 100
    net_margin = 0.045 + (seed % 7) / 100
    total_assets = round(revenue * 1.75, 2)
    total_liabilities = round(total_assets * (0.42 + (seed % 11) / 100), 2)
    total_equity = total_assets - total_liabilities
    net_profit = round(revenue * net_margin, 2)

    record = {
        "company_code": normalized,
        "company_name": get_company_name(normalized),
        "report_year": int(report_year),
        "report_period": 4,
        "report_type": "annual",
        "report_date": f"{int(report_year)}-12-31",
        "revenue": revenue,
        "operating_cost": round(revenue * (1 - gross_margin), 2),
        "gross_profit": round(revenue * gross_margin, 2),
        "net_profit": net_profit,
        "total_assets": total_assets,
        "current_assets": round(total_assets * 0.58, 2),
        "inventory": round(total_assets * 0.12, 2),
        "total_liabilities": total_liabilities,
        "current_liabilities": round(total_liabilities * 0.62, 2),
        "total_equity": round(total_equity, 2),
        "operating_cash_flow": round(net_profit * 1.1, 2),
        "investing_cash_flow": round(-revenue * 0.08, 2),
        "financing_cash_flow": round(revenue * 0.02, 2),
        "data_source": "local-fallback",
        "degradation_status": "degraded",
        "fallback_used": True,
        "source_file": "local-fallback://financial_report",
        "parser_version": "local-fallback-v1",
    }
    return _complete_financial_record(record)


def _record_float(record: Dict[str, Any], field: str) -> Optional[float]:
    return _coerce_float(record.get(field))


def _financial_metrics_from_record(record: Dict[str, Any]) -> FinancialMetrics:
    report = _complete_financial_record(dict(record))
    payload: Dict[str, Any] = {
        "company_code": _normalize_company_code(report.get("company_code")),
        "company_name": report.get("company_name"),
        "report_year": _coerce_int(report.get("report_year")),
        "report_period": _coerce_int(report.get("report_period")),
        "report_date": report.get("report_date")
        or _format_period_label(_coerce_int(report.get("report_year")), _coerce_int(report.get("report_period"))),
        "data_source": report.get("data_source"),
        "degradation_status": report.get("degradation_status"),
        "fallback_used": bool(report.get("fallback_used")),
        "source_file": report.get("source_file"),
        "parser_version": report.get("parser_version"),
    }
    for field in FINANCIAL_FIELDS:
        payload[field] = _record_float(report, field)
    return FinancialMetrics(**payload)


def _company_known(company_code: str) -> bool:
    normalized = _normalize_company_code(company_code)
    if not normalized:
        return False
    return any(item["code"] == normalized for item in load_company_catalog())


def _resolve_output_company_dir(company_code: str) -> Optional[Path]:
    company = get_company_by_code(company_code)
    if company:
        candidate = OUTPUT_DIR / company["name"]
        if candidate.exists():
            return candidate

    normalized = _normalize_company_code(company_code)
    if not OUTPUT_DIR.exists():
        return None

    for child in OUTPUT_DIR.iterdir():
        if child.is_dir() and child.name not in NON_COMPANY_OUTPUT_DIRS and child.name.strip() == normalized:
            return child
    return None


def _jsonl_payloads(path: Path) -> List[Dict[str, Any]]:
    for encoding in ("utf-8", "utf-8-sig", "gb18030", "gbk"):
        try:
            text = path.read_text(encoding=encoding)
        except UnicodeDecodeError:
            continue
        except OSError:
            return []
        items: List[Dict[str, Any]] = []
        for line in text.splitlines():
            stripped = line.strip()
            if not stripped:
                continue
            try:
                payload = json.loads(stripped)
            except json.JSONDecodeError:
                continue
            if isinstance(payload, dict):
                items.append(payload)
        return items
    return []


def _json_payload(path: Path) -> Dict[str, Any]:
    for encoding in ("utf-8", "utf-8-sig", "gb18030", "gbk"):
        try:
            payload = json.loads(path.read_text(encoding=encoding))
        except (OSError, UnicodeDecodeError, json.JSONDecodeError):
            continue
        return payload if isinstance(payload, dict) else {}
    return {}


def _number_from_text(value: str) -> Optional[float]:
    text = str(value or "").replace(",", "").replace("\u3000", "").strip()
    text = re.sub(r"<[^>]+>", "", text)
    match = re.search(r"-?\d+(?:\.\d+)?", text)
    if not match:
        return None
    try:
        return float(match.group(0))
    except ValueError:
        return None


def _scale_number(value: Optional[float], context: str) -> Optional[float]:
    if value is None:
        return None
    context = context or ""
    if "亿元" in context or "亿" in context:
        return value * 100_000_000
    if "万元" in context or "万" in context:
        return value * 10_000
    if "百万元" in context or "百萬" in context:
        return value * 1_000_000
    if "千元" in context:
        return value * 1_000
    if "鐧句竾" in context:
        return value * 1_000_000
    if "涓囧厓" in context:
        return value * 10_000
    if "浜垮厓" in context:
        return value * 100_000_000
    if "鍗冨厓" in context:
        return value * 1_000
    return value


PROCESSED_METRIC_LABELS = {
    "revenue": ("营业收入", "營業收入", "收益", "钀ヤ笟鏀跺叆", "營業額", "钀ヤ笟棰"),
    "net_profit": ("净利润", "母公司拥有人应占溢利", "归属于上市公司股东的净利润", "鍑€鍒", "姣嶅叕鍙告嫢鏈変汉搴斿崰婧㈠埄"),
    "operating_cash_flow": ("经营活动产生的现金流量净额", "经营现金流", "缁忚惀娲诲姩浜х敓鐨勭幇閲戞祦閲忓噣"),
    "total_assets": ("总资产", "资产总额", "鎬昏祫浜"),
    "total_equity": ("净资产", "所有者权益", "歸屬母公司所有者權益", "鍑€璧"),
    "roe": ("加权平均净资产收益率", "ROE", "鍔犳潈骞冲潎鍑€璧勪骇鏀剁泭鐜"),
}


def _extract_metric_from_text(text: str, labels: Tuple[str, ...]) -> Optional[float]:
    lines = text.splitlines()
    for line in lines:
        if not any(label in line for label in labels):
            continue
        cells = [cell.strip() for cell in line.split("|") if cell.strip()]
        search_items = cells if len(cells) > 1 else [line]
        for item in search_items:
            if any(label in item for label in labels):
                continue
            value = _number_from_text(item)
            if value is not None:
                return _scale_number(value, line)

    for label in labels:
        index = text.find(label)
        if index < 0:
            continue
        window = text[index:index + 260]
        value = _number_from_text(window[len(label):])
        if value is not None:
            return _scale_number(value, window)
    return None


def _processed_report_path_to_company(path: Path) -> Optional[Dict[str, str]]:
    stem = path.stem
    if stem.endswith("_meta"):
        return None
    company_name = re.sub(r"[-_ ]?20\d{2}.*$", "", stem).strip()
    if not company_name:
        return None
    return get_company_by_name(company_name)


def _processed_record_from_file(path: Path, company: Dict[str, str]) -> Optional[Dict[str, Any]]:
    match = re.search(r"(20\d{2})", path.stem)
    if not match:
        return None

    payload = _json_payload(path) if path.suffix.lower() == ".json" else {}
    text = str(payload.get("full_text") or "")
    if not text:
        try:
            text = path.read_text(encoding="utf-8")
        except OSError:
            return None

    report_year = int(match.group(1))
    report_period = 2 if "半年报" in str(path.parent) else 4
    record: Dict[str, Any] = {
        "company_code": company["code"],
        "company_name": company["name"],
        "report_year": report_year,
        "report_period": report_period,
        "report_type": "semiannual" if report_period == 2 else "annual",
        "report_date": _format_period_label(report_year, report_period),
        "source_file": str(path.relative_to(DATA_ROOT)),
        "parser_version": str((payload.get("metadata") or {}).get("parser") or "processed-markdown"),
        "data_source": PROCESSED_FINANCIAL_SOURCE,
        "fallback_used": True,
    }

    for field, labels in PROCESSED_METRIC_LABELS.items():
        value = _extract_metric_from_text(text, labels)
        if value is not None:
            record[field] = value

    for money_field in (
        "revenue",
        "net_profit",
        "operating_cash_flow",
        "total_assets",
        "total_equity",
    ):
        value = _coerce_float(record.get(money_field))
        if value is not None and abs(value) < 1_000_000:
            record.pop(money_field, None)

    for ratio_field in ("roe", "roa", "gross_margin", "net_margin", "debt_ratio"):
        value = _coerce_float(record.get(ratio_field))
        if value is not None and abs(value) > 1:
            record[ratio_field] = value / 100

    if "revenue" not in record:
        return None

    return _complete_financial_record(record)


def _load_financial_records_from_processed(company_code: str) -> List[Dict[str, Any]]:
    company = get_company_by_code(company_code)
    if not company or not PROCESSED_FINANCIAL_DIR.exists():
        return []

    records: List[Dict[str, Any]] = []
    for path in sorted(PROCESSED_FINANCIAL_DIR.rglob("*")):
        if not path.is_file() or path.suffix.lower() not in {".json", ".md"} or path.stem.endswith("_meta"):
            continue
        path_company = _processed_report_path_to_company(path)
        if not path_company or path_company["code"] != company["code"]:
            continue
        record = _processed_record_from_file(path, company)
        if record:
            records.append(record)

    deduped: Dict[Tuple[int, int], Dict[str, Any]] = {}
    for record in records:
        key = (_coerce_int(record.get("report_year")) or 0, _coerce_int(record.get("report_period")) or 0)
        existing = deduped.get(key)
        if existing is None or str(record.get("source_file", "")).endswith(".json"):
            deduped[key] = record
    return list(deduped.values())


def _output_record_to_standard(company_code: str, payload: Dict[str, Any], source_path: Path) -> Dict[str, Any]:
    normalized_code = _normalize_company_code(company_code)
    record: Dict[str, Any] = {
        "company_code": normalized_code,
        "company_name": get_company_name(normalized_code),
        "report_year": _coerce_int(payload.get("report_year")),
        "report_period": _coerce_int(payload.get("report_period")),
        "report_type": payload.get("report_type") or "annual",
        "report_date": str(payload.get("report_date") or "").strip() or None,
        "source_file": str(payload.get("source_file") or source_path.name),
        "parser_version": payload.get("parser_version"),
        "data_source": OUTPUT_FALLBACK_SOURCE,
        "fallback_used": True,
    }
    for field in FINANCIAL_FIELDS:
        if field in payload:
            record[field] = payload.get(field)
    return _complete_financial_record(record)


def _financial_report_model_to_standard(report: FinancialReport, company_name: Optional[str] = None) -> Dict[str, Any]:
    record: Dict[str, Any] = {
        "company_code": _normalize_company_code(report.company_code),
        "company_name": company_name or get_company_name(report.company_code),
        "report_year": report.report_year,
        "report_period": report.report_period,
        "report_type": report.report_type,
        "report_date": report.report_date.isoformat() if report.report_date else None,
        "source_file": report.source_file,
        "parser_version": report.parser_version,
        "data_source": DB_FINANCIAL_SOURCE,
        "fallback_used": False,
    }
    for field in FINANCIAL_FIELDS:
        if hasattr(report, field):
            record[field] = getattr(report, field)
    return _complete_financial_record(record)


def _financial_record_sort_key(record: Dict[str, Any]) -> Tuple[int, int, date]:
    report_year = _coerce_int(record.get("report_year")) or 0
    report_period = _coerce_int(record.get("report_period")) or 0
    parsed_date = _parse_report_date(record.get("report_date"), report_year, report_period) or date.min
    return (report_year, report_period, parsed_date)


def _load_financial_records_from_db(company_code: str) -> List[Dict[str, Any]]:
    normalized = _normalize_company_code(company_code)
    try:
        with get_db_session() as session:
            company_name = None
            try:
                company = session.query(Company).filter(Company.stock_code == normalized).one_or_none()
                if company is not None:
                    company_name = str(company.stock_name or company.company_name or "").strip() or None
            except Exception:
                company_name = None

            reports = (
                session.query(FinancialReport)
                .filter(FinancialReport.company_code == normalized)
                .order_by(
                    FinancialReport.report_year.desc(),
                    FinancialReport.report_period.desc(),
                    FinancialReport.report_date.desc(),
                )
                .all()
            )
            return [_financial_report_model_to_standard(report, company_name=company_name) for report in reports]
    except SQLAlchemyError as exc:
        logger.debug("financial db query failed for %s: %s", normalized, exc)
        return []
    except Exception as exc:
        logger.debug("financial db query failed for %s: %s", normalized, exc)
        return []


def _load_financial_records_from_output(company_code: str) -> List[Dict[str, Any]]:
    company_dir = _resolve_output_company_dir(company_code)
    if not company_dir or not company_dir.exists():
        return []

    records: List[Dict[str, Any]] = []
    for path in sorted(company_dir.glob("*.jsonl")):
        for payload in _jsonl_payloads(path):
            records.append(_output_record_to_standard(company_code, payload, path))
    return records


def _get_all_financial_records(company_code: str) -> List[Dict[str, Any]]:
    normalized = _normalize_company_code(company_code)
    if not normalized:
        return []

    db_records = _load_financial_records_from_db(normalized)
    if db_records:
        return sorted(db_records, key=_financial_record_sort_key, reverse=True)

    output_records = _load_financial_records_from_output(normalized)
    if output_records:
        return sorted(output_records, key=_financial_record_sort_key, reverse=True)

    processed_records = _load_financial_records_from_processed(normalized)
    return sorted(processed_records, key=_financial_record_sort_key, reverse=True)


def _record_in_period(record: Dict[str, Any], period: Tuple[str, str]) -> bool:
    start = _parse_report_date(period[0])
    end = _parse_report_date(period[1])
    report_dt = _parse_report_date(
        record.get("report_date"),
        _coerce_int(record.get("report_year")),
        _coerce_int(record.get("report_period")),
    )
    if report_dt is None:
        return True
    if start and report_dt < start:
        return False
    if end and report_dt > end:
        return False
    return True


def query_financial_data(company_code: str, metrics: List[str], period: Tuple[str, str]) -> pd.DataFrame:
    normalized = _normalize_company_code(company_code)
    if not _company_known(normalized):
        raise CompanyNotFoundError(normalized)

    records = [record for record in _get_all_financial_records(normalized) if _record_in_period(record, period)]
    columns = ["company_code", "company_name", "report_year", "report_period", "report_date", *metrics]
    if not records:
        return pd.DataFrame(columns=columns)

    rows: List[Dict[str, Any]] = []
    for record in sorted(records, key=_financial_record_sort_key):
        row = {
            "company_code": normalized,
            "company_name": record.get("company_name") or get_company_name(normalized),
            "report_year": record.get("report_year"),
            "report_period": record.get("report_period"),
            "report_date": record.get("report_date")
            or _format_period_label(_coerce_int(record.get("report_year")), _coerce_int(record.get("report_period"))),
        }
        for metric in metrics:
            row[metric] = record.get(metric)
        rows.append(row)
    return pd.DataFrame(rows, columns=columns)


def get_latest_financial_metrics(company_code: str) -> Optional[FinancialMetrics]:
    normalized = _normalize_company_code(company_code)
    if not _company_known(normalized):
        return None

    records = _get_all_financial_records(normalized)
    if not records:
        return None

    latest = dict(records[0])
    latest.setdefault("company_code", normalized)
    latest.setdefault("company_name", get_company_name(normalized))
    latest.setdefault("data_source", DB_FINANCIAL_SOURCE)
    latest.setdefault("fallback_used", False)
    return _financial_metrics_from_record(latest)


def _extract_year(period: str) -> Optional[int]:
    match = re.search(r"20\d{2}", str(period or ""))
    return int(match.group(0)) if match else None


def _latest_report_for_year(records: List[Dict[str, Any]], target_year: int) -> Optional[Dict[str, Any]]:
    candidates = [record for record in records if _coerce_int(record.get("report_year")) == target_year]
    if not candidates:
        return None
    return sorted(candidates, key=_financial_record_sort_key, reverse=True)[0]


def compare_financial_metrics(
    company_code: str,
    metrics: List[str],
    base_period: str,
    compare_period: str,
) -> FinancialCompareResult:
    normalized = _normalize_company_code(company_code)
    if not _company_known(normalized):
        raise CompanyNotFoundError(normalized)

    base_year = _extract_year(base_period)
    compare_year = _extract_year(compare_period)
    if base_year is None or compare_year is None:
        raise FinancialDataNotFoundError("\u65e0\u6cd5\u89e3\u6790\u5bf9\u6bd4\u5e74\u4efd")

    records = _get_all_financial_records(normalized)
    base_record = _latest_report_for_year(records, base_year)
    compare_record = _latest_report_for_year(records, compare_year)
    if not base_record or not compare_record:
        raise FinancialDataNotFoundError("\u5bf9\u6bd4\u5e74\u4efd\u7f3a\u5c11\u8d22\u52a1\u6570\u636e")

    comparisons: List[FinancialMetricComparisonItem] = []
    improved = 0
    deteriorated = 0

    for metric in metrics:
        base_value = _coerce_float(base_record.get(metric))
        compare_value = _coerce_float(compare_record.get(metric))
        change_amount = None
        change_percent = None
        if base_value is not None and compare_value is not None:
            change_amount = compare_value - base_value
            if base_value != 0:
                change_percent = change_amount / abs(base_value)
            if metric in LOWER_IS_BETTER_METRICS:
                if change_amount < 0:
                    improved += 1
                elif change_amount > 0:
                    deteriorated += 1
            else:
                if change_amount > 0:
                    improved += 1
                elif change_amount < 0:
                    deteriorated += 1

        comparisons.append(
            FinancialMetricComparisonItem(
                metric=metric,
                base_value=base_value,
                compare_value=compare_value,
                change_amount=change_amount,
                change_percent=change_percent,
            )
        )

    return FinancialCompareResult(
        company_code=normalized,
        company_name=base_record.get("company_name") or get_company_name(normalized),
        base_period=base_period,
        compare_period=compare_period,
        comparisons=comparisons,
        summary={
            "improved_metrics": improved,
            "deteriorated_metrics": deteriorated,
            "base_label": _format_period_label(base_year, _coerce_int(base_record.get("report_period"))),
            "compare_label": _format_period_label(compare_year, _coerce_int(compare_record.get("report_period"))),
        },
    )


def _safe_read_file_text(path: Path) -> str:
    try:
        return read_text(path)
    except OSError:
        return ""


def _normalize_search_text(value: Any) -> str:
    return re.sub(r"\s+", " ", str(value or "")).strip().lower()


def _tokenize_query(query: str) -> List[str]:
    tokens = re.findall(r"[A-Za-z0-9]+|[\u4e00-\u9fff]{2,}", str(query or ""))
    return [token.lower() for token in tokens if token.strip()]


def _query_is_financial(query: str) -> bool:
    text = _normalize_search_text(query)
    return any(keyword in text for keyword in FINANCIAL_QUERY_KEYWORDS)


def _match_company_from_text(text: str) -> Optional[Dict[str, str]]:
    haystack = _normalize_search_text(text)
    for company in load_company_catalog():
        if _normalize_search_text(company["name"]) in haystack:
            return company
        if _normalize_search_text(company["full_name"]) in haystack:
            return company
        if _normalize_search_text(company["code"]) in haystack:
            return company
    return None


def _infer_report_type(path: Path, metadata: Dict[str, Any]) -> str:
    document_category = str(metadata.get("document_category") or "").strip().lower()
    title = path.stem.lower()
    joined_parts = "/".join(part.lower() for part in path.parts)
    if "\u8d22\u52a1\u62a5\u544a" in document_category or any(token in title for token in ("\u5e74\u62a5", "\u534a\u5e74\u62a5", "\u5b63\u62a5")):
        return FINANCIAL_REPORT_TYPE_LABEL
    if "\u884c\u4e1a" in joined_parts:
        return "\u884c\u4e1a\u7814\u62a5"
    if "\u4e2a\u80a1" in joined_parts:
        return "\u4e2a\u80a1\u7814\u62a5"
    return "\u7814\u62a5"


def _build_content_snippet(text: str, limit: int = 220) -> str:
    normalized = re.sub(r"\s+", " ", text).strip()
    return normalized[:limit]


def _stable_report_id(prefix: str, key: str) -> str:
    digest = hashlib.md5(key.encode("utf-8", errors="ignore")).hexdigest()[:16]
    return f"{prefix}:{digest}"


@lru_cache(maxsize=1)
def _load_local_markdown_reports() -> List[Dict[str, Any]]:
    if not DATA_SAMPLE_DIR.exists():
        return []

    reports: List[Dict[str, Any]] = []
    for path in DATA_SAMPLE_DIR.rglob("*.md"):
        metadata = extract_report_metadata(path)
        content = _safe_read_file_text(path)
        company = _match_company_from_text(f"{path.stem} {' '.join(path.parts)} {content[:300]}")
        company_code = company["code"] if company else None
        company_name = company["name"] if company else None
        publish_date = str(metadata.get("publish_date") or "").strip() or None
        reports.append(
            {
                "report_id": _stable_report_id("local", str(path.relative_to(DATA_SAMPLE_DIR))),
                "title": path.stem,
                "author": metadata.get("author"),
                "institution": metadata.get("institution"),
                "publish_date": publish_date,
                "date": publish_date,
                "report_type": _infer_report_type(path, metadata),
                "summary": _build_content_snippet(content, 180),
                "content_snippet": _build_content_snippet(content, 240),
                "content": content,
                "source": LOCAL_RESEARCH_SOURCE,
                "file_path": str(path),
                "source_file": str(metadata.get("source_file") or path.name),
                "parser": metadata.get("parser"),
                "page_count": _coerce_int(metadata.get("page_count")),
                "company_code": company_code,
                "company_name": company_name,
                "industry": get_company_business_type(company_code or "", company_name) if company_name else None,
                "created_at": metadata.get("created_at"),
            }
        )
    return reports


def _db_report_to_dict(report: Any) -> Dict[str, Any]:
    report_id_value = getattr(report, "id", None)
    report_id = f"db:{report_id_value}" if report_id_value is not None else _stable_report_id("db", getattr(report, "title", "report"))
    company_code = _normalize_company_code(getattr(report, "company_code", None)) or None
    company_name = get_company_name(company_code) if company_code else None
    publish_date = str(getattr(report, "publish_date", "") or "").strip() or None
    return {
        "report_id": report_id,
        "title": getattr(report, "title", None) or "",
        "author": getattr(report, "author", None),
        "institution": getattr(report, "institution", None),
        "publish_date": publish_date,
        "date": publish_date,
        "report_type": getattr(report, "report_type", None) or "\u7814\u62a5",
        "summary": getattr(report, "summary", None),
        "content_snippet": getattr(report, "summary", None),
        "source": DB_RESEARCH_SOURCE,
        "file_path": getattr(report, "file_path", None),
        "source_file": getattr(report, "source_file", None),
        "parser": getattr(report, "parser", None),
        "page_count": _coerce_int(getattr(report, "page_count", None)),
        "company_code": company_code,
        "company_name": company_name,
        "industry": get_company_business_type(company_code or "", company_name) if company_name else None,
        "created_at": getattr(report, "created_at", None),
        "content": None,
    }


def _fetch_db_research_reports(company_code: Optional[str] = None, limit: int = 40) -> List[Dict[str, Any]]:
    try:
        with get_db_session() as session:
            query = session.query(ResearchReport)
            if company_code:
                query = query.filter(ResearchReport.company_code == company_code)
            reports = query.order_by(ResearchReport.created_at.desc()).limit(limit).all()
            return [_db_report_to_dict(report) for report in reports]
    except Exception as exc:
        logger.debug("research db query failed for %s: %s", company_code, exc)
        return []


def _report_is_financial(report: Dict[str, Any]) -> bool:
    report_type = _normalize_search_text(report.get("report_type"))
    title = _normalize_search_text(report.get("title"))
    file_path = _normalize_search_text(report.get("file_path"))
    return (
        "\u8d22\u52a1\u62a5\u544a" in report_type
        or any(token in title for token in ("\u5e74\u62a5", "\u534a\u5e74\u62a5", "\u5b63\u62a5"))
        or "financial" in file_path
    )


def _keyword_hits(tokens: List[str], *texts: Any) -> int:
    haystack = _normalize_search_text(" ".join(str(text or "") for text in texts))
    return sum(1 for token in tokens if token in haystack)


def _publish_date_score(value: Any) -> float:
    text = str(value or "").strip()
    for fmt in ("%Y-%m-%d", "%Y-%m"):
        try:
            parsed = datetime.strptime(text, fmt)
            return min((parsed.year - 2020) * 0.03 + parsed.month * 0.002, 0.25)
        except ValueError:
            continue
    return 0.0


def _score_research_report(report: Dict[str, Any], query_text: str, company_code: Optional[str]) -> float:
    tokens = _tokenize_query(query_text)
    score = float(report.get("similarity_score") or report.get("relevance_score") or 0.0)
    score += _keyword_hits(tokens, report.get("title"), report.get("summary"), report.get("content_snippet")) * 0.12

    normalized_company = _normalize_company_code(company_code)
    report_company = _normalize_company_code(report.get("company_code"))
    if normalized_company and report_company == normalized_company:
        score += 1.2

    if _query_is_financial(query_text):
        if _report_is_financial(report):
            score += 0.4
    else:
        if _report_is_financial(report):
            score -= 1.1
        if report_company == normalized_company and normalized_company:
            score += 0.6
        report_type = _normalize_search_text(report.get("report_type"))
        if any(token in report_type for token in ("\u4e2a\u80a1", "\u6df1\u5ea6", "\u70b9\u8bc4", "\u4e8b\u4ef6")):
            score += 0.4

    score += _publish_date_score(report.get("publish_date") or report.get("date"))
    return round(score, 6)


def _dedupe_reports(reports: Iterable[Dict[str, Any]]) -> List[Dict[str, Any]]:
    deduped: List[Dict[str, Any]] = []
    seen: set[str] = set()
    for report in reports:
        report_id = str(report.get("report_id") or "").strip()
        title = str(report.get("title") or "").strip()
        file_path = str(report.get("file_path") or "").strip()
        key = report_id or f"{title}|{file_path}"
        if not key or key in seen:
            continue
        seen.add(key)
        deduped.append(report)
    return deduped


def _to_search_result_item(report: Dict[str, Any], relevance_score: float) -> ResearchReportItem:
    publish_date = str(report.get("publish_date") or report.get("date") or "").strip() or None
    return ResearchReportItem(
        report_id=str(report.get("report_id") or "") or None,
        title=str(report.get("title") or "\u7814\u62a5"),
        author=report.get("author"),
        date=publish_date,
        publish_date=publish_date,
        report_type=report.get("report_type"),
        summary=report.get("summary"),
        content=report.get("content") or report.get("content_snippet"),
        content_snippet=report.get("content_snippet"),
        relevance_score=relevance_score,
        similarity_score=float(report.get("similarity_score") or relevance_score),
        source=report.get("source") or report.get("institution") or LOCAL_RESEARCH_SOURCE,
    )


def _to_report_detail(report: Dict[str, Any]) -> ResearchReportDetail:
    content = report.get("content")
    if not content and report.get("file_path"):
        content = _safe_read_file_text(Path(str(report["file_path"])))

    key_points: List[str] = []
    if content:
        for line in str(content).splitlines():
            stripped = line.strip().lstrip("-*0123456789. ")
            if len(stripped) >= 12:
                key_points.append(stripped)
            if len(key_points) >= 5:
                break

    sentiment_text = f"{report.get('title') or ''} {report.get('summary') or ''}"
    positive_hits = sum(1 for keyword in POSITIVE_SENTIMENT_KEYWORDS if keyword in sentiment_text)
    negative_hits = sum(1 for keyword in NEGATIVE_SENTIMENT_KEYWORDS if keyword in sentiment_text)
    sentiment = "neutral"
    if positive_hits > negative_hits:
        sentiment = "positive"
    elif negative_hits > positive_hits:
        sentiment = "negative"

    company_code = _normalize_company_code(report.get("company_code")) or None
    company_name = report.get("company_name") or (get_company_name(company_code) if company_code else None)
    return ResearchReportDetail(
        report_id=str(report.get("report_id") or "") or None,
        title=report.get("title"),
        source=report.get("source") or report.get("institution") or LOCAL_RESEARCH_SOURCE,
        content=content,
        summary=report.get("summary"),
        report_type=report.get("report_type"),
        publish_date=report.get("publish_date") or report.get("date"),
        company_code=company_code,
        company_name=company_name,
        industry=report.get("industry") or get_company_business_type(company_code or "", company_name),
        page_count=_coerce_int(report.get("page_count")),
        file_path=report.get("file_path"),
        sentiment=sentiment,
        key_points=key_points,
    )


def _find_local_report_by_id(report_id: str) -> Optional[Dict[str, Any]]:
    return next((report for report in _load_local_markdown_reports() if report.get("report_id") == report_id), None)


def _find_db_report_by_id(report_id: str) -> Optional[Dict[str, Any]]:
    report_id_int: Optional[int] = None
    if report_id.startswith("db:"):
        report_id_int = _coerce_int(report_id.split(":", 1)[1])
    elif str(report_id).isdigit():
        report_id_int = int(report_id)
    if report_id_int is None:
        return None

    try:
        with get_db_session() as session:
            report = session.query(ResearchReport).filter(ResearchReport.id == report_id_int).one_or_none()
            return _db_report_to_dict(report) if report is not None else None
    except Exception as exc:
        logger.debug("research db detail failed for %s: %s", report_id, exc)
        return None


LOCAL_VECTOR_RECORDS_FILE = "local_vector_records.json"
LOCAL_VECTOR_EMBEDDINGS_FILE = "local_vector_embeddings.npy"
LOCAL_VECTOR_SOURCE = "local_chroma_vector_search"


def _resolve_project_path(value: str | Path) -> Path:
    path = Path(value)
    return path if path.is_absolute() else PROJECT_ROOT / path


def _candidate_chroma_dirs() -> List[Path]:
    candidates = [
        _resolve_project_path(settings.CHROMA_PERSIST_DIR),
        OUTPUT_DIR / "chroma_storage",
    ]
    unique: List[Path] = []
    seen: set[str] = set()
    for candidate in candidates:
        key = str(candidate.resolve()) if candidate.exists() else str(candidate)
        if key in seen:
            continue
        seen.add(key)
        if (
            (candidate / "chroma.sqlite3").exists()
            or (candidate / LOCAL_VECTOR_RECORDS_FILE).exists()
            and (candidate / LOCAL_VECTOR_EMBEDDINGS_FILE).exists()
        ):
            unique.append(candidate)
    return unique


def _read_chroma_collection_name(persist_dir: Path) -> str:
    manifest_path = persist_dir / "embedding_manifest.json"
    try:
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        collection_name = str(manifest.get("collection_name") or "").strip()
        if collection_name:
            return collection_name
    except Exception:
        pass
    return "financial_docs"


def _similarity_from_distance(distance: Any) -> Optional[float]:
    number = _coerce_float(distance)
    if number is None:
        return None
    return round(max(0.0, 1.0 - number), 6)


def _vector_metadata_value(metadata: Dict[str, Any], *keys: str) -> Optional[str]:
    for key in keys:
        value = str(metadata.get(key) or "").strip()
        if value:
            return value
    return None


def _vector_hit_to_report(
    chroma_id: str,
    document: str,
    metadata: Dict[str, Any],
    similarity_score: Optional[float],
) -> Dict[str, Any]:
    title = _vector_metadata_value(metadata, "title", "source") or chroma_id
    company_code = _normalize_company_code(_vector_metadata_value(metadata, "company_code", "company"))
    report_key = _vector_metadata_value(metadata, "report_id", "source", "title") or chroma_id
    publish_date = _vector_metadata_value(metadata, "publish_date", "date", "year")
    snippet = _build_content_snippet(document, 240)
    return {
        "report_id": f"vector:{report_key}",
        "title": title,
        "publish_date": publish_date,
        "date": publish_date,
        "report_type": _vector_metadata_value(metadata, "report_type", "category") or "\u7814\u62a5",
        "summary": _build_content_snippet(document, 180),
        "content_snippet": snippet,
        "content": snippet,
        "source": LOCAL_VECTOR_SOURCE,
        "similarity_score": similarity_score,
        "relevance_score": similarity_score,
        "company_code": company_code or None,
        "company_name": get_company_name(company_code) if company_code else None,
        "source_file": metadata.get("source"),
        "chroma_id": chroma_id,
    }


def _query_chroma_collection(persist_dir: Path, query_text: str, company_code: Optional[str], limit: int) -> List[Dict[str, Any]]:
    if _is_legacy_chroma_store(persist_dir):
        return []

    try:
        import chromadb

        client = chromadb.PersistentClient(path=str(persist_dir))
        collection = client.get_collection(_read_chroma_collection_name(persist_dir))
        query_kwargs: Dict[str, Any] = {"query_texts": [query_text], "n_results": limit}
        if company_code:
            query_kwargs["where"] = {"company": company_code}
        try:
            results = collection.query(**query_kwargs)
        except Exception:
            if "where" not in query_kwargs:
                raise
            query_kwargs.pop("where", None)
            results = collection.query(**query_kwargs)
    except Exception as exc:
        logger.debug("Chroma vector search failed for %s: %s", persist_dir, exc)
        return []

    reports: List[Dict[str, Any]] = []
    documents = (results.get("documents") or [[]])[0]
    metadatas = (results.get("metadatas") or [[]])[0]
    distances = (results.get("distances") or [[]])[0]
    ids = (results.get("ids") or [[]])[0]
    for index, document in enumerate(documents):
        metadata = metadatas[index] if index < len(metadatas) and isinstance(metadatas[index], dict) else {}
        hit_company = _normalize_company_code(_vector_metadata_value(metadata, "company_code", "company"))
        if company_code and hit_company != company_code:
            continue
        distance = distances[index] if index < len(distances) else None
        chroma_id = str(ids[index]) if index < len(ids) else _stable_report_id("chroma", str(document))
        reports.append(_vector_hit_to_report(chroma_id, str(document or ""), metadata, _similarity_from_distance(distance)))
    return reports[:limit]


@lru_cache(maxsize=4)
def _load_local_vector_store(persist_dir_text: str) -> Tuple[List[Dict[str, Any]], Any]:
    persist_dir = Path(persist_dir_text)
    records_path = persist_dir / LOCAL_VECTOR_RECORDS_FILE
    embeddings_path = persist_dir / LOCAL_VECTOR_EMBEDDINGS_FILE
    records = json.loads(records_path.read_text(encoding="utf-8"))

    import numpy as np

    embeddings = np.load(str(embeddings_path), mmap_mode="r")
    return records, embeddings


def _hash_char_3gram_embedding(text: str, dimensions: int):
    import numpy as np

    normalized = re.sub(r"\s+", "", str(text or "").lower())
    vector = np.zeros(dimensions, dtype="float32")
    if not normalized:
        return vector

    tokens = [normalized[index : index + 3] for index in range(max(len(normalized) - 2, 1))]
    for token in tokens:
        digest = hashlib.md5(token.encode("utf-8", errors="ignore")).digest()
        bucket = int.from_bytes(digest[:4], "little") % dimensions
        vector[bucket] += 1.0

    norm = float(np.linalg.norm(vector))
    if norm > 0:
        vector /= norm
    return vector


def _local_vector_search(persist_dir: Path, query_text: str, company_code: Optional[str], limit: int) -> List[Dict[str, Any]]:
    try:
        records, embeddings = _load_local_vector_store(str(persist_dir))
        query_embedding = _hash_char_3gram_embedding(query_text, int(embeddings.shape[1]))
        if float(query_embedding.sum()) == 0.0:
            return []

        import numpy as np

        scores = embeddings @ query_embedding
        candidate_count = min(len(records), max(limit * 20, 100))
        candidate_indexes = np.argpartition(scores, -candidate_count)[-candidate_count:]
        ranked_indexes = candidate_indexes[np.argsort(scores[candidate_indexes])[::-1]]
    except Exception as exc:
        logger.debug("local vector search failed for %s: %s", persist_dir, exc)
        return []

    reports: List[Dict[str, Any]] = []
    seen: set[str] = set()
    normalized_company = _normalize_company_code(company_code)
    for raw_index in ranked_indexes:
        index = int(raw_index)
        record = records[index]
        metadata = record.get("metadata") if isinstance(record.get("metadata"), dict) else {}
        hit_company = _normalize_company_code(_vector_metadata_value(metadata, "company_code", "company"))
        if normalized_company and hit_company != normalized_company:
            continue

        chroma_id = str(record.get("id") or _stable_report_id("local-vector", str(index)))
        report_key = _vector_metadata_value(metadata, "report_id", "source", "title") or chroma_id
        if report_key in seen:
            continue
        seen.add(report_key)

        score = round(float(scores[index]), 6)
        reports.append(_vector_hit_to_report(chroma_id, str(record.get("document") or ""), metadata, score))
        if len(reports) >= limit:
            break
    return reports


def _vector_search_chroma(query_text: str, company_code: Optional[str] = None, limit: int = 10) -> List[Dict[str, Any]]:
    query_text = str(query_text or "").strip()
    if not query_text:
        return []

    normalized_company = _normalize_company_code(company_code) or None
    for persist_dir in _candidate_chroma_dirs():
        chroma_results = _query_chroma_collection(persist_dir, query_text, normalized_company, limit)
        if chroma_results:
            return chroma_results
        local_results = _local_vector_search(persist_dir, query_text, normalized_company, limit)
        if local_results:
            return local_results
    return []


def _is_legacy_chroma_store(persist_dir: Path) -> bool:
    sqlite_file = Path(persist_dir) / "chroma.sqlite3"
    if not sqlite_file.exists():
        return False

    try:
        import sqlite3

        with sqlite3.connect(str(sqlite_file)) as conn:
            rows = conn.execute("PRAGMA table_info(collections)").fetchall()
            columns = {row[1] for row in rows}
            if not columns:
                return False

            row = conn.execute("SELECT config_json_str, schema_str FROM collections LIMIT 1").fetchone()
            payloads = [item for item in (row or ()) if isinstance(item, str) and item.strip()]
            for payload in payloads:
                try:
                    decoded = json.loads(payload)
                except json.JSONDecodeError:
                    continue
                if (
                    isinstance(decoded, dict)
                    and "_type" not in decoded
                    and any(key in decoded for key in ("defaults", "keys", "legacy_configs"))
                ):
                    return True

            if payloads:
                return False
            return "topic" not in columns and bool({"config_json_str", "schema_str"} & columns)
    except Exception as exc:
        logger.debug("failed to inspect Chroma schema compatibility: %s", exc)
        return False


def _coerce_research_candidate(item: Any) -> Dict[str, Any]:
    if isinstance(item, dict):
        result = dict(item)
    else:
        result = dict(getattr(item, "__dict__", {}))
        if not result:
            result = {
                key: getattr(item, key)
                for key in dir(item)
                if not key.startswith("_") and not callable(getattr(item, key))
            }
    if "report_id" not in result and result.get("id") is not None:
        result["report_id"] = f"db:{result['id']}"
    if "date" not in result and result.get("publish_date"):
        result["date"] = result.get("publish_date")
    if "source" not in result:
        result["source"] = result.get("institution") or LOCAL_RESEARCH_SOURCE
    return result


async def search_research_reports(query: ResearchSearchQuery) -> ResearchSearchResult:
    query_text = str(query.query or "").strip()
    company_code = _normalize_company_code(query.company_code)
    limit = max(1, int(query.top_k or 10))
    candidate_k = max(limit * 4, 20)

    vector_results = [_coerce_research_candidate(item) for item in _vector_search_chroma(query_text, company_code or None, candidate_k)]
    db_results = [_coerce_research_candidate(item) for item in _fetch_db_research_reports(company_code or None, candidate_k)]
    local_results = [
        report
        for report in _load_local_markdown_reports()
        if not company_code or _normalize_company_code(report.get("company_code")) == company_code
    ]

    combined = _dedupe_reports([*db_results, *vector_results, *local_results])
    scored: List[Tuple[float, Dict[str, Any]]] = []
    for report in combined:
        score = _score_research_report(report, query_text, company_code or None)
        if score <= 0 and query_text:
            continue
        scored.append((score, report))

    scored.sort(key=lambda item: item[0], reverse=True)
    return ResearchSearchResult(
        query=query_text,
        total=len(scored),
        results=[_to_search_result_item(report, score) for score, report in scored[:limit]],
    )


def list_research_reports(
    company_code: str,
    page: int = 1,
    page_size: int = 10,
    report_type: Optional[str] = None,
) -> ResearchReportList:
    normalized = _normalize_company_code(company_code)
    if not _company_known(normalized):
        raise CompanyNotFoundError(normalized)

    all_reports = _dedupe_reports(
        [
            *_fetch_db_research_reports(normalized, max(page_size * page, 40)),
            *[
                report
                for report in _load_local_markdown_reports()
                if _normalize_company_code(report.get("company_code")) == normalized
            ],
        ]
    )

    if report_type:
        report_type_text = _normalize_search_text(report_type)
        all_reports = [report for report in all_reports if report_type_text in _normalize_search_text(report.get("report_type"))]

    all_reports.sort(
        key=lambda report: (
            _publish_date_score(report.get("publish_date") or report.get("date")),
            _normalize_search_text(report.get("title")),
        ),
        reverse=True,
    )

    start = max(page - 1, 0) * page_size
    end = start + page_size
    return ResearchReportList(
        total=len(all_reports),
        page=page,
        page_size=page_size,
        reports=[_to_report_detail(report) for report in all_reports[start:end]],
    )


def get_research_report_detail(report_id: str) -> Optional[ResearchReportDetail]:
    report = _find_local_report_by_id(report_id) or _find_db_report_by_id(report_id)
    if report is None:
        return None
    return _to_report_detail(report)


def query_macro_data(indicators: List[str], period: Tuple[str, str]):
    from .macro_data_service import macro_data_service

    return macro_data_service.query_macro_data(indicators, period)


def get_latest_macro_data(indicators: List[str]):
    from .macro_data_service import macro_data_service

    return macro_data_service.get_latest_macro_data(indicators)


async def get_realtime_price(company_code: str, preview: bool = False):
    from .price_service import price_service

    return await price_service.get_realtime_price(company_code, preview=preview)


async def get_latest_news(company_code: str, limit: int = 5):
    from .news_service import news_service

    return await news_service.get_latest_news(company_code, limit=limit)


async def parse_uploaded_pdf(
    file_path: str,
    file_id: str,
    progress_callback=None,
    source_filename: Optional[str] = None,
):
    from .pdf_parser_service import pdf_parser_service

    return await pdf_parser_service.parse_pdf(
        file_path,
        file_id,
        progress_callback=progress_callback,
        source_filename=source_filename,
    )


def save_query_history(
    query_type: str,
    query_params: Dict[str, Any],
    result_summary: Optional[Dict[str, Any]] = None,
    result_count: Optional[int] = None,
    user_id: Optional[str] = None,
    ip_address: Optional[str] = None,
    duration_ms: Optional[float] = None,
    company_code: Optional[str] = None,
) -> int:
    from .query_history_service import query_history_service

    return query_history_service.save_query_history(
        query_type=query_type,
        query_params=query_params,
        result_summary=result_summary,
        result_count=result_count,
        user_id=user_id,
        ip_address=ip_address,
        duration_ms=duration_ms,
        company_code=company_code,
    )


def get_query_history(
    query_type: Optional[str] = None,
    user_id: Optional[str] = None,
    limit: int = 20,
    offset: int = 0,
):
    from .query_history_service import query_history_service

    return query_history_service.get_query_history(query_type=query_type, user_id=user_id, limit=limit, offset=offset)


def get_query_history_detail(history_id: int):
    from .query_history_service import query_history_service

    return query_history_service.get_query_history_detail(history_id)


def toggle_query_history_favorite(history_id: int) -> Optional[bool]:
    from .query_history_service import query_history_service

    return query_history_service.toggle_query_history_favorite(history_id)


def delete_query_history(history_id: int) -> bool:
    from .query_history_service import query_history_service

    return query_history_service.delete_query_history(history_id)


__all__ = [
    "_build_local_financial_report",
    "_financial_metrics_from_record",
    "_is_legacy_chroma_store",
    "_vector_search_chroma",
    "compare_financial_metrics",
    "delete_query_history",
    "get_db_session",
    "get_latest_financial_metrics",
    "get_latest_macro_data",
    "get_latest_news",
    "get_query_history",
    "get_query_history_detail",
    "get_realtime_price",
    "get_research_report_detail",
    "list_research_reports",
    "parse_uploaded_pdf",
    "query_financial_data",
    "query_macro_data",
    "save_query_history",
    "search_research_reports",
    "toggle_query_history_favorite",
]
