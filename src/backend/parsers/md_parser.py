"""Lightweight Markdown/text financial report extractor.

The PDF service converts PDF pages into text first. This module keeps the
second step deterministic: it extracts common financial fields from that text
instead of returning canned upload data.
"""

from __future__ import annotations

import re
from typing import Any, Dict, Iterable, Optional


MetricPatterns = Dict[str, Iterable[str]]

METRIC_PATTERNS: MetricPatterns = {
    "revenue": (
        r"营业收入",
        r"营业总收入",
        r"operating\s+revenue",
        r"revenue",
    ),
    "operating_cost": (
        r"营业成本",
        r"operating\s+cost",
        r"cost\s+of\s+sales",
    ),
    "gross_profit": (
        r"毛利",
        r"gross\s+profit",
    ),
    "operating_profit": (
        r"营业利润",
        r"operating\s+profit",
    ),
    "net_profit": (
        r"归属于上市公司股东的净利润",
        r"净利润",
        r"net\s+profit",
    ),
    "total_assets": (
        r"资产总计",
        r"总资产",
        r"total\s+assets",
    ),
    "current_assets": (
        r"流动资产合计",
        r"current\s+assets",
    ),
    "total_liabilities": (
        r"负债合计",
        r"总负债",
        r"total\s+liabilities",
    ),
    "current_liabilities": (
        r"流动负债合计",
        r"current\s+liabilities",
    ),
    "total_equity": (
        r"所有者权益合计",
        r"股东权益合计",
        r"total\s+equity",
    ),
    "operating_cash_flow": (
        r"经营活动产生的现金流量净额",
        r"net\s+cash\s+flows?\s+from\s+operating",
        r"operating\s+cash\s+flow",
    ),
    "investing_cash_flow": (
        r"投资活动产生的现金流量净额",
        r"net\s+cash\s+flows?\s+from\s+investing",
    ),
    "financing_cash_flow": (
        r"筹资活动产生的现金流量净额",
        r"net\s+cash\s+flows?\s+from\s+financing",
    ),
    "gross_margin": (
        r"毛利率",
        r"gross\s+margin",
    ),
    "net_margin": (
        r"净利率",
        r"net\s+margin",
    ),
    "roe": (
        r"加权平均净资产收益率",
        r"净资产收益率",
        r"\bROE\b",
    ),
    "roa": (
        r"总资产收益率",
        r"\bROA\b",
    ),
    "debt_ratio": (
        r"资产负债率",
        r"debt\s+ratio",
    ),
    "current_ratio": (
        r"流动比率",
        r"current\s+ratio",
    ),
}

RATIO_KEYS = {"gross_margin", "net_margin", "roe", "roa", "debt_ratio"}
NUMBER_PATTERN = r"\(?-?\d[\d,]*(?:\.\d+)?%?\)?"


def _detect_unit_factor(text: str) -> float:
    head = text[:4000]
    if re.search(r"单位[：:]\s*(人民币)?\s*百万元|unit[s]?\s*:\s*rmb\s*million", head, re.I):
        return 1_000_000.0
    if re.search(r"单位[：:]\s*(人民币)?\s*万元", head):
        return 10_000.0
    if re.search(r"单位[：:]\s*(人民币)?\s*千元|rmb'?000|rmb\s*thousand", head, re.I):
        return 1_000.0
    return 1.0


def _parse_number(raw: str, unit_factor: float, is_ratio: bool) -> Optional[float]:
    token = raw.strip()
    if not token:
        return None

    negative = token.startswith("(") and token.endswith(")")
    token = token.strip("()").replace(",", "")
    is_percent = token.endswith("%")
    token = token.rstrip("%")

    try:
        value = float(token)
    except ValueError:
        return None

    if negative:
        value = -value
    if is_ratio:
        return value / 100 if is_percent or abs(value) > 1.5 else value
    return value * unit_factor


def _extract_metric(text: str, labels: Iterable[str], unit_factor: float, is_ratio: bool) -> Optional[float]:
    for label in labels:
        pattern = rf"(?:{label})[^\n\r]{{0,80}}?({NUMBER_PATTERN})"
        for match in re.finditer(pattern, text, re.I):
            value = _parse_number(match.group(1), unit_factor, is_ratio)
            if value is not None:
                return value
    return None


def _first_match(text: str, pattern: str) -> Optional[str]:
    match = re.search(pattern, text, re.I)
    return match.group(1).strip() if match else None


def _coerce_year(value: Any) -> Optional[int]:
    try:
        return int(value)
    except (TypeError, ValueError):
        return None


def _infer_report_period(text: str, metadata: Dict[str, Any]) -> Optional[int]:
    if metadata.get("report_period"):
        return metadata["report_period"]
    head = text[:2000]
    if re.search(r"第一季度|Q1", head, re.I):
        return 1
    if re.search(r"半年度|半年度报告|H1", head, re.I):
        return 2
    if re.search(r"第三季度|Q3", head, re.I):
        return 3
    if re.search(r"年度报告|annual\s+report", head, re.I):
        return 4
    return None


def extract_financial_report(text: str, metadata: Dict[str, Any], target_year: str) -> Dict[str, Any]:
    unit_factor = _detect_unit_factor(text)
    result: Dict[str, Any] = {
        "company_name": metadata.get("company_name")
        or _first_match(text, r"(?:股票简称|证券简称|公司简称)[：:\s]+([^\s，,。]{2,40})"),
        "company_code": metadata.get("company_code")
        or _first_match(text, r"(?:股票代码|证券代码|stock\s+code)[：:\s]+([A-Z0-9.]{2,12})"),
        "report_year": metadata.get("report_year")
        or _coerce_year(target_year),
        "report_period": _infer_report_period(text, metadata),
    }

    for metric_key, labels in METRIC_PATTERNS.items():
        value = _extract_metric(text, labels, unit_factor, metric_key in RATIO_KEYS)
        if value is not None:
            result[metric_key] = value

    revenue = result.get("revenue")
    gross_margin = result.get("gross_margin")
    gross_profit = result.get("gross_profit")
    total_assets = result.get("total_assets")
    total_liabilities = result.get("total_liabilities")

    if revenue and gross_margin is not None and gross_profit is None:
        result["gross_profit"] = revenue * gross_margin
        gross_profit = result["gross_profit"]
    if revenue and gross_profit is not None and "operating_cost" not in result:
        result["operating_cost"] = revenue - gross_profit
    if total_assets and total_liabilities is not None and "total_equity" not in result:
        result["total_equity"] = total_assets - total_liabilities

    return result
