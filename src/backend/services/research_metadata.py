from __future__ import annotations

import json
import re
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, Iterable, Optional, Tuple

_INSTITUTION_SUFFIXES = (
    "\u8bc1\u5238\u7814\u7a76\u6240",
    "\u8bc1\u5238\u80a1\u4efd\u6709\u9650\u516c\u53f8",
    "\u8bc1\u5238\u6709\u9650\u516c\u53f8",
    "\u56fd\u9645\u8bc1\u5238",
    "\u8bc1\u5238",
    "\u6295\u987e",
    "\u57fa\u91d1",
    "\u8d44\u672c",
    "\u94f6\u884c",
    "\u7814\u7a76\u6240",
    "\u7814\u7a76\u9662",
)
_INSTITUTION_PATTERN = re.compile(
    r"([\u4e00-\u9fffA-Za-z]{2,40}(?:\u8bc1\u5238\u7814\u7a76\u6240|\u8bc1\u5238\u80a1\u4efd\u6709\u9650\u516c\u53f8|\u8bc1\u5238\u6709\u9650\u516c\u53f8|\u56fd\u9645\u8bc1\u5238|\u8bc1\u5238|\u6295\u987e|\u57fa\u91d1|\u8d44\u672c|\u94f6\u884c|\u7814\u7a76\u6240|\u7814\u7a76\u9662))"
)
_ENGLISH_INSTITUTION_PATTERN = re.compile(
    r"\b([A-Z][A-Za-z&.,'() /-]{3,90}(?:Securities|Research|Capital|Bank|Markets Limited|Global Markets Limited|Investments|Financial|Brokerage))\b"
)
_AUTHOR_PATTERN = re.compile(
    r"(?:\u8bc1\u5238\u5206\u6790\u5e08|\u5206\u6790\u5e08|\u4f5c\u8005|\u7814\u7a76\u5458|\u8054\u7cfb\u4eba|Analyst)[:\uff1a\s]*([\u4e00-\u9fffA-Za-z\u00b7]{2,30})"
)
_AUTHOR_EXCLUSIONS = {
    "\u58f0\u660e",
    "\u548c\u8054\u7cfb\u65b9\u5f0f",
    "\u8054\u7cfb\u65b9\u5f0f",
    "\u63d0\u793a",
    "\u98ce\u9669",
    "\u8bc4\u7ea7",
    "Certification",
}
_DATE_PATTERNS = (
    re.compile(r"(?P<year>20\d{2})\s*\u5e74\s*(?P<month>\d{1,2})\s*\u6708\s*(?:(?P<day>\d{1,2})\s*\u65e5)?"),
    re.compile(r"(?P<year>20\d{2})[-/.](?P<month>\d{1,2})(?:[-/.](?P<day>\d{1,2}))?"),
    re.compile(r"(?P<month_name>Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Sept|Oct|Nov|Dec)[a-z]*\s+(?P<day>\d{1,2}),?\s+(?P<year>20\d{2})", re.I),
    re.compile(r"(?P<day>\d{1,2})\s+(?P<month_name>Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Sept|Oct|Nov|Dec)[a-z]*,?\s+(?P<year>20\d{2})", re.I),
)
_MARKDOWN_IMAGE_PATTERN = re.compile(r"!\[[^\]]*\]\([^)]+\)")
_HTML_TAG_PATTERN = re.compile(r"<[^>]+>")
_WHITESPACE_PATTERN = re.compile(r"\s+")
_CHINESE_DATE_PATTERN = re.compile(
    r"(?P<year>[\u96f6\u3007\u4e00\u4e8c\u4e09\u56db\u4e94\u516d\u4e03\u516b\u4e5d]{4})\s*\u5e74\s*(?P<month>[\u4e00\u4e8c\u4e09\u56db\u4e94\u516d\u4e03\u516b\u4e5d\u5341]{1,3})\s*\u6708(?:\s*(?P<day>[\u4e00\u4e8c\u4e09\u56db\u4e94\u516d\u4e03\u516b\u4e5d\u5341]{1,3})\s*\u65e5)?"
)
_EMAIL_PATTERN = re.compile(r"[A-Za-z0-9._%+-]+@([A-Za-z0-9.-]+)")
_EMAIL_DOMAIN_TO_INSTITUTION = {
    "gjzq.com.cn": "\u56fd\u91d1\u8bc1\u5238\u7814\u7a76\u6240",
    "dwzq.com.cn": "\u4e1c\u5434\u8bc1\u5238",
    "bocichina.com": "\u4e2d\u94f6\u56fd\u9645\u8bc1\u5238\u80a1\u4efd\u6709\u9650\u516c\u53f8",
    "cmschina.com": "\u62db\u5546\u8bc1\u5238",
    "htsc.com": "\u534e\u6cf0\u8bc1\u5238",
    "swhyresearch.com": "\u7533\u4e07\u5b8f\u6e90\u7814\u7a76",
    "bocomgroup.com": "\u4ea4\u94f6\u56fd\u9645\u8bc1\u5238\u6709\u9650\u516c\u53f8",
    "avicsec.com": "\u4e2d\u822a\u8bc1\u5238\u7814\u7a76\u6240",
    "tpyzq.com": "\u592a\u5e73\u6d0b\u8bc1\u5238\u80a1\u4efd\u6709\u9650\u516c\u53f8",
    "capital.com.tw": "\u7fa4\u76ca\u8bc1\u5238(\u9999\u6e2f)\u6709\u9650\u516c\u53f8",
    "huajinsc.cn": "\u534e\u91d1\u8bc1\u5238\u7814\u7a76\u6240",
    "questauto.com.cn": "QuestAuto",
    "autothinker.net": "\u79d1\u745e\u54a8\u8be2",
    "cpcaauto.com": "\u4e2d\u56fd\u6c7d\u8f66\u6d41\u901a\u534f\u4f1a\u4e58\u7528\u8f66\u5e02\u573a\u4fe1\u606f\u8054\u5e2d\u5206\u4f1a",
    "sxtauto.com.cn": "\u4e2d\u56fd\u6c7d\u8f66\u6d41\u901a\u534f\u4f1a\u4e58\u7528\u8f66\u5e02\u573a\u4fe1\u606f\u8054\u5e2d\u5206\u4f1a",
}
_TEXT_ALIAS_TO_INSTITUTION = {
    "CMBIGM": "CMB International Global Markets Limited",
    "CMB International Global Markets Limited": "CMB International Global Markets Limited",
    "\u4e2d\u94f6\u56fd\u9645": "\u4e2d\u94f6\u56fd\u9645\u8bc1\u5238\u80a1\u4efd\u6709\u9650\u516c\u53f8",
    "\u56fd\u91d1\u8bc1\u5238": "\u56fd\u91d1\u8bc1\u5238\u7814\u7a76\u6240",
    "\u4e1c\u5434\u8bc1\u5238": "\u4e1c\u5434\u8bc1\u5238",
    "BOCM": "\u4ea4\u94f6\u56fd\u9645\u8bc1\u5238\u6709\u9650\u516c\u53f8",
    "\u4ea4\u94f6\u56fd\u9645\u7814\u7a76": "\u4ea4\u94f6\u56fd\u9645\u8bc1\u5238\u6709\u9650\u516c\u53f8",
    "\u4ea4\u94f6\u56fd\u9645\u8bc1\u5238\u6709\u9650\u516c\u53f8": "\u4ea4\u94f6\u56fd\u9645\u8bc1\u5238\u6709\u9650\u516c\u53f8",
    "\u4e2d\u822a\u8bc1\u5238\u7814\u7a76\u6240": "\u4e2d\u822a\u8bc1\u5238\u7814\u7a76\u6240",
    "\u592a\u5e73\u6d0b\u8bc1\u5238": "\u592a\u5e73\u6d0b\u8bc1\u5238\u80a1\u4efd\u6709\u9650\u516c\u53f8",
    "\u592a\u5e73\u6d0b\u8bc1\u5238\u80a1\u4efd\u6709\u9650\u516c\u53f8": "\u592a\u5e73\u6d0b\u8bc1\u5238\u80a1\u4efd\u6709\u9650\u516c\u53f8",
    "\u534e\u91d1\u8bc1\u5238\u7814\u7a76\u6240": "\u534e\u91d1\u8bc1\u5238\u7814\u7a76\u6240",
    "\u534e\u91d1\u8bc1\u5238\u80a1\u4efd\u6709\u9650\u516c\u53f8": "\u534e\u91d1\u8bc1\u5238\u7814\u7a76\u6240",
    "\u7fa4\u76ca\u8bc1\u5238(\u9999\u6e2f)\u6709\u9650\u516c\u53f8": "\u7fa4\u76ca\u8bc1\u5238(\u9999\u6e2f)\u6709\u9650\u516c\u53f8",
    "\u6c7d\u8f66\u4e4b\u5bb6\u7814\u7a76\u9662": "\u6c7d\u8f66\u4e4b\u5bb6\u7814\u7a76\u9662",
    "\u5361\u601d\u4f18\u6d3e\u4ea7\u4e1a\u7814\u7a76\u9662": "\u5361\u601d\u4f18\u6d3e\u4ea7\u4e1a\u7814\u7a76\u9662",
    "QuestMobile\u7814\u7a76\u9662": "QuestMobile\u7814\u7a76\u9662",
    "QuestAuto": "QuestAuto",
    "Autothinker": "\u79d1\u745e\u54a8\u8be2",
    "\u79d1\u745e\u54a8\u8be2": "\u79d1\u745e\u54a8\u8be2",
    "\u4e2d\u56fd\u6c7d\u8f66\u6d41\u901a\u534f\u4f1a\u4e58\u7528\u8f66\u5e02\u573a\u4fe1\u606f\u8054\u5e2d\u5206\u4f1a": "\u4e2d\u56fd\u6c7d\u8f66\u6d41\u901a\u534f\u4f1a\u4e58\u7528\u8f66\u5e02\u573a\u4fe1\u606f\u8054\u5e2d\u5206\u4f1a",
    "\u4e58\u7528\u8f66\u5e02\u573a\u4fe1\u606f\u8054\u5e2d\u5206\u4f1a": "\u4e2d\u56fd\u6c7d\u8f66\u6d41\u901a\u534f\u4f1a\u4e58\u7528\u8f66\u5e02\u573a\u4fe1\u606f\u8054\u5e2d\u5206\u4f1a",
}


def read_text(path: Path) -> str:
    for encoding in ("utf-8", "utf-8-sig", "gb18030", "gbk"):
        try:
            return path.read_text(encoding=encoding)
        except UnicodeDecodeError:
            continue
    return path.read_text(encoding="utf-8", errors="ignore")


def load_meta_json(md_path: Path) -> Dict[str, Any]:
    meta_path = md_path.parent / f"{md_path.stem}_meta.json"
    if not meta_path.exists():
        return {}
    try:
        return json.loads(meta_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {}


def _normalize_text(text: Optional[str]) -> str:
    if not text:
        return ""
    cleaned = str(text)
    cleaned = _MARKDOWN_IMAGE_PATTERN.sub(" ", cleaned)
    cleaned = cleaned.replace("<br>", " ").replace("<br/>", " ").replace("<br />", " ")
    cleaned = cleaned.replace("\\_", "_")
    cleaned = cleaned.replace("*", " ").replace("#", " ").replace("`", " ")
    cleaned = _HTML_TAG_PATTERN.sub(" ", cleaned)
    cleaned = cleaned.replace("|", " ").replace("_", " ")
    cleaned = _WHITESPACE_PATTERN.sub(" ", cleaned)
    return cleaned.strip(" :\uff1a-\u2014()\uff08\uff09[]\u3010\u3011")


def _iter_candidate_texts(md_path: Path, meta: Dict[str, Any], markdown_text: str) -> Iterable[str]:
    custom_meta = meta.get("_custom_meta", {}) if isinstance(meta, dict) else {}
    marker_metadata = meta.get("marker_metadata", {}) if isinstance(meta, dict) else {}
    seen = set()

    def _yield(value: Optional[str]) -> Iterable[str]:
        raw = str(value or "").strip()
        normalized = _normalize_text(raw)
        for item in (raw, normalized):
            if item and item not in seen:
                seen.add(item)
                yield item

    for value in (
        str(custom_meta.get("source_file") or ""),
        str(custom_meta.get("document_category") or ""),
        md_path.stem,
    ):
        yield from _yield(value)

    toc_items = marker_metadata.get("table_of_contents", []) if isinstance(marker_metadata, dict) else []
    for item in toc_items[:40]:
        if isinstance(item, dict):
            yield from _yield(item.get("title"))

    lines = markdown_text.splitlines()
    for line in lines[:180]:
        yield from _yield(line)

    tail_start = max(len(lines) - 160, 180)
    for line in lines[tail_start:]:
        yield from _yield(line)

    keyword_tokens = (
        "@",
        "\u7814\u7a76\u6240",
        "\u7814\u7a76\u9662",
        "\u8bc1\u5238",
        "\u6295\u987e",
        "\u57fa\u91d1",
        "\u8d44\u672c",
        "\u94f6\u884c",
        "\u53d1\u5e03\u65e5\u671f",
        "\u62a5\u544a\u65e5\u671f",
    )
    for line in lines:
        if any(token in line for token in keyword_tokens):
            yield from _yield(line)


def _month_name_to_number(value: Optional[str]) -> Optional[int]:
    mapping = {
        "jan": 1,
        "feb": 2,
        "mar": 3,
        "apr": 4,
        "may": 5,
        "jun": 6,
        "jul": 7,
        "aug": 8,
        "sep": 9,
        "sept": 9,
        "oct": 10,
        "nov": 11,
        "dec": 12,
    }
    if not value:
        return None
    return mapping.get(str(value).strip().lower())


def _parse_chinese_number(value: Optional[str]) -> Optional[int]:
    if not value:
        return None
    digits = {
        "\u96f6": 0,
        "\u3007": 0,
        "\u4e00": 1,
        "\u4e8c": 2,
        "\u4e09": 3,
        "\u56db": 4,
        "\u4e94": 5,
        "\u516d": 6,
        "\u4e03": 7,
        "\u516b": 8,
        "\u4e5d": 9,
    }
    text = str(value).strip()
    if not text:
        return None
    if all(char in digits for char in text) and len(text) >= 2:
        return int("".join(str(digits[char]) for char in text))
    if text == "\u5341":
        return 10
    if text.startswith("\u5341") and len(text) == 2 and text[1] in digits:
        return 10 + digits[text[1]]
    if text.endswith("\u5341") and len(text) == 2 and text[0] in digits:
        return digits[text[0]] * 10
    if "\u5341" in text and len(text) == 3 and text[0] in digits and text[2] in digits:
        return digits[text[0]] * 10 + digits[text[2]]
    if text in digits:
        return digits[text]
    return None


def _looks_like_financial_report(report_type: Optional[str]) -> bool:
    text = str(report_type or "").strip().lower()
    return "\u8d22\u52a1\u62a5\u544a" in text or "financial_report" in text or "financial report" in text


def _choose_best_institution(texts: Iterable[str]) -> Optional[str]:
    for text in texts:
        clean = _normalize_text(text)
        if not clean:
            continue

        for alias, institution in _TEXT_ALIAS_TO_INSTITUTION.items():
            if alias in clean:
                return institution

        for match in _INSTITUTION_PATTERN.finditer(clean):
            candidate = match.group(1).strip(" :\uff1a()\uff08\uff09[]\u3010\u3011")
            if len(candidate) < 2 or len(candidate) > 24:
                continue
            if candidate in {"\u56fd\u9645", "\u6295\u8d44", "\u7814\u7a76"}:
                continue
            if any(word in candidate for word in ("\u5206\u6790\u5e08", "\u8bc4\u7ea7", "\u6309\u7167", "\u5229\u6da6\u5206\u914d", "\u8d44\u672c\u516c\u79ef", "\u53c2\u4e0e\u5229\u6da6")):
                continue
            if any(candidate.endswith(suffix) for suffix in _INSTITUTION_SUFFIXES):
                return candidate

        match = _ENGLISH_INSTITUTION_PATTERN.search(clean)
        if match:
            return match.group(1).strip(" :\uff1a()\uff08\uff09[]\u3010\u3011")

        for domain in _EMAIL_PATTERN.findall(clean):
            lowered = domain.lower()
            for suffix, institution in _EMAIL_DOMAIN_TO_INSTITUTION.items():
                if lowered.endswith(suffix):
                    return institution

    return None


def _choose_best_author(texts: Iterable[str]) -> Optional[str]:
    for text in texts:
        clean = _normalize_text(text)
        if not clean:
            continue
        match = _AUTHOR_PATTERN.search(clean)
        if match:
            candidate = match.group(1).strip(" :\uff1a()\uff08\uff09[]\u3010\u3011")
            if 1 < len(candidate) <= 20 and candidate not in _AUTHOR_EXCLUSIONS:
                return candidate
    return None


def parse_publish_date(raw_text: Optional[str]) -> Tuple[Optional[str], Optional[datetime]]:
    if not raw_text:
        return None, None

    text = _normalize_text(raw_text)
    for pattern in _DATE_PATTERNS:
        match = pattern.search(text)
        if not match:
            continue

        year = int(match.group("year"))
        month = match.groupdict().get("month")
        month_name = match.groupdict().get("month_name")
        month_value = int(month) if month else _month_name_to_number(month_name)
        if not month_value or month_value < 1 or month_value > 12:
            continue

        day_value = match.groupdict().get("day")
        if day_value:
            day = int(day_value)
            try:
                dt = datetime(year, month_value, day)
            except ValueError:
                continue
            return dt.strftime("%Y-%m-%d"), dt

        dt = datetime(year, month_value, 1)
        return dt.strftime("%Y-%m"), dt

    chinese_match = _CHINESE_DATE_PATTERN.search(text)
    if chinese_match:
        year = _parse_chinese_number(chinese_match.group("year"))
        month = _parse_chinese_number(chinese_match.group("month"))
        day = _parse_chinese_number(chinese_match.group("day"))
        if year and month and 1 <= month <= 12:
            if day:
                try:
                    dt = datetime(year, month, day)
                except ValueError:
                    dt = datetime(year, month, 1)
                    return dt.strftime("%Y-%m"), dt
                return dt.strftime("%Y-%m-%d"), dt
            dt = datetime(year, month, 1)
            return dt.strftime("%Y-%m"), dt

    return None, None


def _publish_date_context_score(text: Optional[str]) -> int:
    clean = _normalize_text(text)
    if not clean:
        return -100

    score = 0
    if re.fullmatch(r"20\d{2}[-/.]\d{1,2}(?:[-/.]\d{1,2})?", clean):
        score += 8
    if re.fullmatch(r"20\d{2}\s*\u5e74\s*\d{1,2}\s*\u6708(?:\s*\d{1,2}\s*\u65e5)?", clean):
        score += 8
    if len(clean) <= 24 and any(token in clean for token in ("\u5e74", "\u6708", "\u65e5")):
        score += 5

    positive_tokens = (
        "\u53d1\u5e03\u65e5\u671f",
        "\u62a5\u544a\u65e5\u671f",
        "\u8bc1\u5238\u7814\u7a76\u62a5\u544a",
        "\u7814\u7a76\u62a5\u544a",
        "\u70b9\u8bc4\u62a5\u544a",
        "\u66f4\u65b0\u62a5\u544a",
        "\u516c\u53f8\u4e8b\u4ef6\u70b9\u8bc4",
    )
    negative_tokens = (
        "\u514d\u8d23\u58f0\u660e",
        "\u9002\u5f53\u6027",
        "\u6b63\u5f0f\u5b9e\u65bd",
        "\u6279\u51c6\u8bbe\u7acb",
        "\u672c\u62a5\u544a\u4ec5\u4f9b",
        "\u7b7e\u7ea6\u5ba2\u6237",
        "\u8bbe\u7acb",
        "\u6ce8\u518c",
        "\u6210\u7acb",
    )
    score += sum(3 for token in positive_tokens if token in clean)
    score -= sum(8 for token in negative_tokens if token in clean)
    return score


def extract_publish_date(texts: Iterable[str]) -> Tuple[Optional[str], Optional[datetime]]:
    best_date: Optional[str] = None
    best_dt: Optional[datetime] = None
    best_score: Optional[int] = None

    for text in texts:
        parsed_text, parsed_dt = parse_publish_date(text)
        if not parsed_dt:
            continue

        score = _publish_date_context_score(text)
        if score < 0:
            continue

        if best_score is None or score > best_score or (score == best_score and best_dt is not None and parsed_dt < best_dt):
            best_date = parsed_text
            best_dt = parsed_dt
            best_score = score

    return best_date, best_dt


def _infer_publish_date_from_filename(md_path: Path, meta: Dict[str, Any]) -> Tuple[Optional[str], Optional[datetime]]:
    custom_meta = meta.get("_custom_meta", {}) if isinstance(meta, dict) else {}
    for value in (str(custom_meta.get("source_file") or ""), md_path.stem):
        parsed_text, parsed_dt = parse_publish_date(value)
        if parsed_dt:
            return parsed_text, parsed_dt
    return None, None


def extract_report_metadata(md_path: Path, report_type: Optional[str] = None) -> Dict[str, Any]:
    markdown_text = read_text(md_path)
    meta = load_meta_json(md_path)
    custom_meta = meta.get("_custom_meta", {}) if isinstance(meta, dict) else {}
    marker_metadata = meta.get("marker_metadata", {}) if isinstance(meta, dict) else {}
    normalized_report_type = str(custom_meta.get("document_category") or report_type or "")

    candidate_texts = list(_iter_candidate_texts(md_path, meta, markdown_text))
    publish_date, publish_dt = extract_publish_date(candidate_texts)
    if publish_dt is None:
        publish_date, publish_dt = _infer_publish_date_from_filename(md_path, meta)

    institution = _choose_best_institution(candidate_texts)
    author = _choose_best_author(candidate_texts)

    if _looks_like_financial_report(normalized_report_type):
        institution = None
        author = None

    page_count = custom_meta.get("page_count")
    if not isinstance(page_count, int):
        page_stats = marker_metadata.get("page_stats", []) if isinstance(marker_metadata, dict) else []
        page_count = len(page_stats) if isinstance(page_stats, list) and page_stats else None

    parsed_at_raw = custom_meta.get("parsed_at")
    parsed_at = None
    if parsed_at_raw:
        try:
            parsed_at = datetime.fromisoformat(str(parsed_at_raw))
        except ValueError:
            parsed_at = None

    created_at = publish_dt or parsed_at or datetime.utcnow()

    return {
        "title": md_path.stem,
        "author": author,
        "institution": institution,
        "publish_date": publish_date,
        "page_count": page_count,
        "source_file": str(custom_meta.get("source_file") or ""),
        "parser": str(custom_meta.get("parser") or ""),
        "document_category": normalized_report_type,
        "created_at": created_at,
    }
