"""Shared company catalog helpers used by both backend and frontend."""

from __future__ import annotations

import json
from functools import lru_cache
from pathlib import Path
from typing import Dict, Iterable, List, Optional


PROJECT_ROOT = Path(__file__).resolve().parents[3]
COMPANY_CATALOG_PATH = PROJECT_ROOT / "data" / "companies.json"
OUTPUT_DIR = PROJECT_ROOT / "data" / "output"
NON_COMPANY_OUTPUT_DIRS = {"chroma_storage"}
UNKNOWN_CATEGORY = "\u672a\u5206\u7c7b"
LOCAL_COMPANY_CATEGORY = "\u672c\u5730\u4f01\u4e1a\u8d44\u6599"

FALLBACK_COMPANIES: List[Dict[str, str]] = [
    {"code": "002594", "name": "\u6bd4\u4e9a\u8fea", "full_name": "\u6bd4\u4e9a\u8fea\u80a1\u4efd\u6709\u9650\u516c\u53f8", "industry": "\u65b0\u80fd\u6e90\u6c7d\u8f66", "type": "\u65b0\u80fd\u6e90\u6574\u8f66"},
    {"code": "300750", "name": "\u5b81\u5fb7\u65f6\u4ee3", "full_name": "\u5b81\u5fb7\u65f6\u4ee3\u65b0\u80fd\u6e90\u79d1\u6280\u80a1\u4efd\u6709\u9650\u516c\u53f8", "industry": "\u52a8\u529b\u7535\u6c60", "type": "\u7535\u6c60"},
    {"code": "000625", "name": "\u957f\u5b89\u6c7d\u8f66", "full_name": "\u91cd\u5e86\u957f\u5b89\u6c7d\u8f66\u80a1\u4efd\u6709\u9650\u516c\u53f8", "industry": "\u6574\u8f66\u5236\u9020", "type": "\u4f20\u7edf\u6574\u8f66"},
    {"code": "601633", "name": "\u957f\u57ce\u6c7d\u8f66", "full_name": "\u957f\u57ce\u6c7d\u8f66\u80a1\u4efd\u6709\u9650\u516c\u53f8", "industry": "\u6574\u8f66\u5236\u9020", "type": "\u4f20\u7edf\u6574\u8f66"},
    {"code": "601238", "name": "\u5e7f\u6c7d\u96c6\u56e2", "full_name": "\u5e7f\u5dde\u6c7d\u8f66\u96c6\u56e2\u80a1\u4efd\u6709\u9650\u516c\u53f8", "industry": "\u6574\u8f66\u5236\u9020", "type": "\u4f20\u7edf\u6574\u8f66"},
    {"code": "600104", "name": "\u4e0a\u6c7d\u96c6\u56e2", "full_name": "\u4e0a\u6d77\u6c7d\u8f66\u96c6\u56e2\u80a1\u4efd\u6709\u9650\u516c\u53f8", "industry": "\u6574\u8f66\u5236\u9020", "type": "\u4f20\u7edf\u6574\u8f66"},
    {"code": "600418", "name": "\u6c5f\u6dee\u6c7d\u8f66", "full_name": "\u5b89\u5fbd\u6c5f\u6dee\u6c7d\u8f66\u96c6\u56e2\u80a1\u4efd\u6709\u9650\u516c\u53f8", "industry": "\u6574\u8f66\u5236\u9020", "type": "\u4f20\u7edf\u6574\u8f66"},
    {"code": "601127", "name": "\u8d5b\u529b\u65af", "full_name": "\u8d5b\u529b\u65af\u96c6\u56e2\u80a1\u4efd\u6709\u9650\u516c\u53f8", "industry": "\u6574\u8f66\u5236\u9020", "type": "\u65b0\u80fd\u6e90\u6574\u8f66"},
    {"code": "002050", "name": "\u4e09\u82b1\u667a\u63a7", "full_name": "\u6d59\u6c5f\u4e09\u82b1\u667a\u80fd\u63a7\u5236\u80a1\u4efd\u6709\u9650\u516c\u53f8", "industry": "\u6c7d\u8f66\u96f6\u90e8\u4ef6", "type": "\u96f6\u90e8\u4ef6"},
    {"code": "300124", "name": "\u6c47\u5ddd\u6280\u672f", "full_name": "\u6df1\u5733\u5e02\u6c47\u5ddd\u6280\u672f\u80a1\u4efd\u6709\u9650\u516c\u53f8", "industry": "\u7535\u9a71\u52a8\u7cfb\u7edf", "type": "\u7535\u63a7"},
    {"code": "601689", "name": "\u62d3\u666e\u96c6\u56e2", "full_name": "\u5b81\u6ce2\u62d3\u666e\u96c6\u56e2\u80a1\u4efd\u6709\u9650\u516c\u53f8", "industry": "\u6c7d\u8f66\u96f6\u90e8\u4ef6", "type": "\u96f6\u90e8\u4ef6"},
    {"code": "002126", "name": "\u94f6\u8f6e\u80a1\u4efd", "full_name": "\u6d59\u6c5f\u94f6\u8f6e\u673a\u68b0\u80a1\u4efd\u6709\u9650\u516c\u53f8", "industry": "\u6c7d\u8f66\u96f6\u90e8\u4ef6", "type": "\u96f6\u90e8\u4ef6"},
    {"code": "300207", "name": "\u6b23\u65fa\u8fbe", "full_name": "\u6b23\u65fa\u8fbe\u7535\u5b50\u80a1\u4efd\u6709\u9650\u516c\u53f8", "industry": "\u52a8\u529b\u7535\u6c60", "type": "\u7535\u6c60"},
    {"code": "688567", "name": "\u5b5a\u80fd\u79d1\u6280", "full_name": "\u5b5a\u80fd\u79d1\u6280\uff08\u8d63\u5dde\uff09\u80a1\u4efd\u6709\u9650\u516c\u53f8", "industry": "\u52a8\u529b\u7535\u6c60", "type": "\u7535\u6c60"},
    {"code": "002074", "name": "\u56fd\u8f69\u9ad8\u79d1", "full_name": "\u56fd\u8f69\u9ad8\u79d1\u80a1\u4efd\u6709\u9650\u516c\u53f8", "industry": "\u52a8\u529b\u7535\u6c60", "type": "\u7535\u6c60"},
    {"code": "300014", "name": "\u4ebf\u7eac\u9502\u80fd", "full_name": "\u60e0\u5dde\u4ebf\u7eac\u9502\u80fd\u80a1\u4efd\u6709\u9650\u516c\u53f8", "industry": "\u52a8\u529b\u7535\u6c60", "type": "\u7535\u6c60"},
    {"code": "002709", "name": "\u5929\u8d50\u6750\u6599", "full_name": "\u5e7f\u5dde\u5929\u8d50\u9ad8\u65b0\u6750\u6599\u80a1\u4efd\u6709\u9650\u516c\u53f8", "industry": "\u9502\u7535\u6750\u6599", "type": "\u6750\u6599"},
    {"code": "TSLA", "name": "Tesla", "full_name": "Tesla, Inc.", "industry": "\u667a\u80fd\u7535\u52a8\u8f66", "type": "\u65b0\u80fd\u6e90\u6574\u8f66"},
]


def _normalize_code(value: object) -> str:
    return str(value or "").strip().upper()


def _read_company_catalog_file() -> Dict[str, Dict[str, str]]:
    if not COMPANY_CATALOG_PATH.exists():
        return {}

    for encoding in ("utf-8", "utf-8-sig", "gb18030", "gbk"):
        try:
            payload = json.loads(COMPANY_CATALOG_PATH.read_text(encoding=encoding))
        except (OSError, UnicodeDecodeError, json.JSONDecodeError):
            continue
        if isinstance(payload, dict):
            return payload

    return {}


def _iter_output_company_names() -> Iterable[str]:
    if not OUTPUT_DIR.exists():
        return []

    names: List[str] = []
    for child in OUTPUT_DIR.iterdir():
        if child.is_dir() and child.name not in NON_COMPANY_OUTPUT_DIRS:
            company_name = child.name.strip()
            if company_name:
                names.append(company_name)
    return names


def _merge_company(items_by_code: Dict[str, Dict[str, str]], item: Dict[str, str]) -> None:
    code = _normalize_code(item.get("code"))
    name = str(item.get("name") or "").strip()
    if not code or not name:
        return

    full_name = str(item.get("full_name") or name).strip() or name
    industry = str(item.get("industry") or item.get("type") or UNKNOWN_CATEGORY).strip() or UNKNOWN_CATEGORY
    business_type = str(item.get("type") or industry).strip() or industry
    items_by_code[code] = {
        "code": code,
        "name": name,
        "full_name": full_name,
        "industry": industry,
        "type": business_type,
    }


@lru_cache(maxsize=1)
def load_company_catalog() -> List[Dict[str, str]]:
    items_by_code: Dict[str, Dict[str, str]] = {}

    for company in FALLBACK_COMPANIES:
        _merge_company(items_by_code, company)

    raw_catalog = _read_company_catalog_file()
    for name, info in raw_catalog.items():
        if not isinstance(info, dict):
            continue
        code = _normalize_code(info.get("code"))
        if not code or code not in items_by_code:
            _merge_company(items_by_code, {**info, "name": str(name).strip()})

    known_names = {item["name"] for item in items_by_code.values()}
    for company_name in _iter_output_company_names():
        if company_name in known_names:
            continue
        _merge_company(
            items_by_code,
            {
                "code": company_name,
                "name": company_name,
                "full_name": company_name,
                "industry": LOCAL_COMPANY_CATEGORY,
                "type": LOCAL_COMPANY_CATEGORY,
            },
        )

    return sorted(items_by_code.values(), key=lambda item: (item["name"], item["code"]))


def get_company_by_code(company_code: str) -> Optional[Dict[str, str]]:
    normalized_code = _normalize_code(company_code)
    return next((item for item in load_company_catalog() if item["code"] == normalized_code), None)


def get_company_by_name(company_name: str) -> Optional[Dict[str, str]]:
    normalized_name = str(company_name or "").strip()
    if not normalized_name:
        return None
    return next(
        (
            item
            for item in load_company_catalog()
            if item["name"] == normalized_name or item["full_name"] == normalized_name
        ),
        None,
    )


def get_company_name(company_code: str) -> str:
    company = get_company_by_code(company_code)
    return company["name"] if company else f"\u4f01\u4e1a{_normalize_code(company_code) or company_code}"


def get_company_business_type(company_code: str, company_name: Optional[str] = None) -> str:
    company = get_company_by_code(company_code)
    if company:
        business_type = company.get("type") or ""
        industry = company.get("industry") or ""
        if business_type in {"\u96f6\u90e8\u4ef6", "\u7535\u6c60", "\u6750\u6599", "\u7535\u63a7"} and industry:
            return industry
        return business_type or industry or UNKNOWN_CATEGORY

    name = str(company_name or "")
    if any(keyword in name for keyword in ("\u5b81\u5fb7", "\u4ebf\u7eac", "\u6b23\u65fa\u8fbe", "\u56fd\u8f69", "\u5b5a\u80fd")):
        return "\u52a8\u529b\u7535\u6c60"
    if any(keyword in name for keyword in ("\u4e09\u82b1", "\u62d3\u666e", "\u94f6\u8f6e")):
        return "\u6c7d\u8f66\u96f6\u90e8\u4ef6"
    return "\u6574\u8f66\u5236\u9020"


__all__ = [
    "get_company_by_code",
    "get_company_by_name",
    "get_company_business_type",
    "get_company_name",
    "load_company_catalog",
]
