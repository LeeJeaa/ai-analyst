"""Financial record sanity checks and conservative repairs."""

from __future__ import annotations

from math import isfinite
from typing import Any, Dict, Optional


RATIO_FIELDS = {"gross_margin", "net_margin", "roe", "roa", "debt_ratio"}
MAX_REASONABLE_REVENUE_YUAN = 1_000_000_000_000_000.0


def _to_number(value: Any) -> Optional[float]:
    if value is None:
        return None
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    return number if isfinite(number) else None


def _normalize_ratio(value: Any) -> Optional[float]:
    number = _to_number(value)
    if number is None:
        return None
    if 1.5 < abs(number) <= 150:
        return number / 100
    return number


def _drop(record: Dict[str, Any], field: str, warnings: list[str], reason: str) -> None:
    if record.get(field) is not None:
        record[field] = None
        warnings.append(f"{field}: {reason}")


def sanitize_financial_record(record: Dict[str, Any]) -> Dict[str, Any]:
    """Return a copy with impossible financial fields removed or recomputed.

    The repair rules are intentionally conservative. When a value looks like a
    parser unit mismatch, we mark it missing instead of inventing a replacement.
    """

    clean = dict(record)
    warnings = list(clean.get("data_quality_warnings") or [])

    for field in RATIO_FIELDS:
        if field in clean:
            clean[field] = _normalize_ratio(clean.get(field))

    revenue = _to_number(clean.get("revenue"))
    operating_cost = _to_number(clean.get("operating_cost"))
    gross_profit = _to_number(clean.get("gross_profit"))
    gross_margin = _to_number(clean.get("gross_margin"))
    operating_profit = _to_number(clean.get("operating_profit"))
    net_profit = _to_number(clean.get("net_profit"))
    total_assets = _to_number(clean.get("total_assets"))
    total_liabilities = _to_number(clean.get("total_liabilities"))
    total_equity = _to_number(clean.get("total_equity"))
    current_assets = _to_number(clean.get("current_assets"))
    current_liabilities = _to_number(clean.get("current_liabilities"))

    if revenue and revenue > MAX_REASONABLE_REVENUE_YUAN:
        _drop(clean, "revenue", warnings, f"implausible scale {revenue:.6g}")
        _drop(clean, "operating_cost", warnings, "depends on implausible revenue")
        _drop(clean, "gross_profit", warnings, "depends on implausible revenue")
        _drop(clean, "gross_margin", warnings, "depends on implausible revenue")
        _drop(clean, "net_margin", warnings, "depends on implausible revenue")
        revenue = None
        operating_cost = None
        gross_profit = None
        gross_margin = None

    if revenue and revenue > 0:
        if gross_margin is None and operating_cost is not None and 0 <= operating_cost <= revenue:
            gross_margin = (revenue - operating_cost) / revenue
            clean["gross_margin"] = gross_margin

        gross_fields_untrusted = False
        if gross_margin is not None and gross_margin > 0.8:
            warnings.append(f"gross_margin: implausible value {gross_margin:.6g}")
            gross_fields_untrusted = True
        if operating_cost is not None and operating_cost > 0 and operating_cost / revenue < 0.02:
            warnings.append(f"operating_cost: implausible cost/revenue {operating_cost / revenue:.6g}")
            gross_fields_untrusted = True
        if gross_profit is not None and gross_profit / revenue > 0.8:
            warnings.append(f"gross_profit: implausible gross_profit/revenue {gross_profit / revenue:.6g}")
            gross_fields_untrusted = True

        if gross_fields_untrusted:
            clean["operating_cost"] = None
            clean["gross_profit"] = None
            clean["gross_margin"] = None
        elif operating_cost is not None and gross_profit is None and 0 <= operating_cost <= revenue:
            clean["gross_profit"] = revenue - operating_cost
        elif gross_profit is not None and operating_cost is None and 0 <= gross_profit <= revenue:
            clean["operating_cost"] = revenue - gross_profit
        elif gross_profit is not None and operating_cost is not None:
            expected_margin = (revenue - operating_cost) / revenue
            if gross_margin is not None and abs(expected_margin - gross_margin) > 0.02:
                _drop(clean, "gross_margin", warnings, "inconsistent with revenue and operating_cost")

        if (
            operating_profit is not None
            and net_profit is not None
            and abs(operating_profit) / revenue < 0.0001
            and abs(net_profit) / revenue > 0.005
            ):
            _drop(clean, "operating_profit", warnings, "too small relative to revenue while net_profit is material")

        if net_profit is not None:
            expected_net_margin = net_profit / revenue
            if clean.get("net_margin") is None or abs(expected_net_margin - (clean.get("net_margin") or 0)) > 0.02:
                clean["net_margin"] = expected_net_margin

    if total_assets and total_assets > 0 and current_assets and current_liabilities:
        if current_assets / total_assets < 0.02 and current_assets * 100 < current_liabilities:
            _drop(clean, "current_assets", warnings, "implausible scale versus total_assets/current_liabilities")
            _drop(clean, "current_ratio", warnings, "depends on implausible current_assets")

    if total_assets and total_assets > 0 and total_liabilities is not None and total_equity is not None:
        balance_gap = abs((total_liabilities + total_equity) - total_assets) / total_assets
        if balance_gap > 0.05:
            _drop(clean, "total_equity", warnings, f"balance equation mismatch {balance_gap:.6g}")
            _drop(clean, "roe", warnings, "depends on inconsistent total_equity")

    if clean.get("data_quality_warnings"):
        warnings = list(dict.fromkeys(warnings))
    if warnings:
        clean["data_quality_warnings"] = list(dict.fromkeys(warnings))

    return clean
