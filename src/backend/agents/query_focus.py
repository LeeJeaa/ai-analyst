"""Helpers for making analysis outputs respond to the user's actual question."""

from __future__ import annotations

import html
import re
from typing import Any, Dict, Iterable, Optional


_COUNTERFACTUAL_MARKERS = (
    "如果",
    "假设",
    "若",
    "情景",
    "scenario",
    "what-if",
    "影响",
    "变化",
    "增加",
    "下降",
    "不及预期",
)
_FORECAST_MARKERS = (
    "预测",
    "预计",
    "预判",
    "展望",
    "接下来",
    "未来",
    "后续",
    "趋势",
    "六个月",
    "半年",
    "下半年",
    "12个月",
    "一年",
    "季度",
)
_COST_MARKERS = ("成本", "原材料", "采购", "费用", "价格")
_REVENUE_MARKERS = ("营收", "收入", "销量", "销售额", "需求")
_MARGIN_MARKERS = ("毛利率", "净利率", "利润率", "盈利")
_PERFORMANCE_MARKERS = ("业绩", "盈利", "利润", "收入", "营收", "销量", "经营情况", "经营表现", "经营变量")
_INDUSTRY_MARKERS = ("行业行情", "行业景气", "行业周期", "行业趋势", "行业发展", "发展预测", "景气度", "需求环境")
_RISK_MARKERS = ("风险", "隐患", "压力", " downside ", "风险点")
_MANAGEMENT_MARKERS = ("管理层", "优先", "解决", "动作", "抓手", "经营动作")
_HEALTH_MARKERS = ("经营健康度", "健康度", "现金流", "偿债", "韧性")
_META_RESPONSE_MARKERS = ("这轮回答应围绕", "而不是只复述", "直接回答问题本身")
_COST_UP_MARKERS = ("成本", "原材料", "采购", "费用", "价格")


def _normalize_query(query: Optional[str]) -> str:
    return str(query or "").strip()


def _contains_any(text: str, markers: Iterable[str]) -> bool:
    lowered = text.lower()
    for marker in markers:
        normalized_marker = marker.strip()
        if normalized_marker and normalized_marker.lower() in lowered:
            return True
    return False


def _extract_keywords(query: str) -> list[str]:
    normalized = _normalize_query(query).lower()
    keywords: list[str] = []

    marker_groups = (
        _COST_MARKERS,
        _REVENUE_MARKERS,
        _MARGIN_MARKERS,
        _PERFORMANCE_MARKERS,
        _INDUSTRY_MARKERS,
        _RISK_MARKERS,
        _MANAGEMENT_MARKERS,
        _HEALTH_MARKERS,
    )
    for marker_group in marker_groups:
        for marker in marker_group:
            if marker.strip() and marker.lower() in normalized and marker not in keywords:
                keywords.append(marker)

    for token in re.findall(r"[a-zA-Z]{3,}", normalized):
        if token not in {"what", "with", "that", "from", "have"} and token not in keywords:
            keywords.append(token)

    return keywords[:10]


def _extract_horizon_months(query: str) -> Optional[int]:
    normalized = _normalize_query(query)
    if not normalized:
        return None

    month_match = re.search(r"(\d+)\s*个?月", normalized)
    if month_match:
        try:
            return max(1, int(month_match.group(1)))
        except (TypeError, ValueError):
            return None

    chinese_month_map = {
        "一个月": 1,
        "两个月": 2,
        "二个月": 2,
        "三个月": 3,
        "四个月": 4,
        "五个月": 5,
        "六个月": 6,
        "七个月": 7,
        "八个月": 8,
        "九个月": 9,
        "十个月": 10,
        "十一个月": 11,
        "十二个月": 12,
    }
    for marker, months in chinese_month_map.items():
        if marker in normalized:
            return months

    if "半年" in normalized or "下半年" in normalized:
        return 6
    if "季度" in normalized:
        return 3
    if "一年" in normalized or "12个月" in normalized:
        return 12
    return None


def detect_query_intent(query: Optional[str]) -> Dict[str, Any]:
    normalized = _normalize_query(query)

    is_counterfactual = _contains_any(normalized, _COUNTERFACTUAL_MARKERS)
    is_forecast = _contains_any(normalized, _FORECAST_MARKERS)
    has_cost = _contains_any(normalized, _COST_MARKERS)
    has_revenue = _contains_any(normalized, _REVENUE_MARKERS)
    has_margin = _contains_any(normalized, _MARGIN_MARKERS)
    has_performance = _contains_any(normalized, _PERFORMANCE_MARKERS)
    has_industry = _contains_any(normalized, _INDUSTRY_MARKERS)
    has_risk = _contains_any(normalized, _RISK_MARKERS)
    asks_management = _contains_any(normalized, _MANAGEMENT_MARKERS)
    asks_health = _contains_any(normalized, _HEALTH_MARKERS)
    asks_priority = "3个问题" in normalized or "三个问题" in normalized or "优先解决" in normalized
    asks_downside = "不及预期" in normalized or "下行" in normalized or "走弱" in normalized
    forecast_horizon_months = _extract_horizon_months(normalized)

    focus = "generic"
    if has_cost and (has_revenue or has_margin or is_counterfactual):
        focus = "cost_change"
    elif asks_management or asks_priority:
        focus = "management_priority"
    elif asks_downside and (has_revenue or asks_health or is_counterfactual):
        focus = "demand_downside"
    elif has_revenue and is_counterfactual:
        focus = "demand_downside"
    elif is_forecast and (has_revenue or has_margin or has_performance or has_industry):
        focus = "forecast_outlook"
    elif has_revenue:
        focus = "revenue_growth"
    elif has_margin:
        focus = "net_margin"
    elif has_risk or asks_health:
        focus = "risk"

    return {
        "query": normalized,
        "keywords": _extract_keywords(normalized),
        "is_counterfactual": is_counterfactual,
        "is_forecast": is_forecast,
        "focus": focus,
        "asks_management": asks_management or asks_priority,
        "asks_health": asks_health,
        "has_industry_context": has_industry,
        "forecast_horizon_months": forecast_horizon_months,
    }


def infer_simulation_params(query: Optional[str]) -> Optional[Dict[str, Any]]:
    intent = detect_query_intent(query)
    if not intent["is_counterfactual"] and intent["focus"] != "forecast_outlook":
        return None

    focus = intent["focus"]
    horizon_months = intent.get("forecast_horizon_months")
    years = 1 if isinstance(horizon_months, int) and horizon_months <= 12 else 3
    if focus == "cost_change":
        return {
            "scenario_name": "成本扰动推演",
            "variable": "cost_change",
            "scenarios": [-0.1, 0.05, 0.1, 0.2],
            "years": 1 if horizon_months is None else years,
        }
    if focus == "net_margin":
        return {
            "scenario_name": "利润率推演",
            "variable": "net_margin",
            "scenarios": [0.02, 0.05, 0.08, 0.12],
            "years": 1 if horizon_months is None else years,
        }
    if focus in {"revenue_growth", "demand_downside"}:
        return {
            "scenario_name": "需求与营收推演",
            "variable": "revenue_growth",
            "scenarios": [-0.2, -0.1, 0.0, 0.1],
            "years": years,
        }
    if focus == "forecast_outlook":
        return {
            "scenario_name": "未来业绩推演",
            "variable": "revenue_growth",
            "scenarios": [-0.12, -0.05, 0.03, 0.08],
            "years": years,
        }

    return {
        "scenario_name": "综合情景推演",
        "variable": "revenue_growth",
        "scenarios": [-0.05, 0.05, 0.15],
        "years": years,
    }


def compute_query_relevance(query: Optional[str], texts: Iterable[Any]) -> float:
    normalized = _normalize_query(query)
    if not normalized:
        return 0.85

    keywords = detect_query_intent(normalized)["keywords"]
    if not keywords:
        return 0.8

    haystack = " ".join(str(item or "") for item in texts).lower()
    if not haystack:
        return 0.35

    hits = sum(1 for keyword in keywords if keyword.lower() in haystack)
    coverage = hits / len(keywords)
    return round(max(0.35, min(0.95, 0.35 + coverage * 0.6)), 4)


def _read_metric(metrics: Dict[str, Any], key: str) -> float:
    value = metrics.get(key, 0)
    try:
        return float(value or 0)
    except (TypeError, ValueError):
        return 0.0


def _format_metric_percent(label: str, value: float) -> str:
    return f"{label}{_format_percent(value)}"


def _extract_percent_change(query: str, markers: Iterable[str]) -> Optional[float]:
    normalized = _normalize_query(query)
    if not normalized:
        return None

    generic_match = re.search(r"(?:增加|提升|上升|上涨|提高)\s*(\d+(?:\.\d+)?)\s*%", normalized)
    if generic_match:
        try:
            return float(generic_match.group(1)) / 100
        except (TypeError, ValueError):
            return None

    for marker in markers:
        pattern = rf"{re.escape(marker)}[^，。；;,.%]{{0,12}}?(\d+(?:\.\d+)?)\s*%"
        match = re.search(pattern, normalized)
        if match:
            try:
                return float(match.group(1)) / 100
            except (TypeError, ValueError):
                return None
    return None


def _is_meta_response(text: Optional[str]) -> bool:
    return any(marker in str(text or "") for marker in _META_RESPONSE_MARKERS)


def _format_amount(value: float) -> str:
    if not value:
        return "暂无"
    abs_value = abs(value)
    if abs_value >= 100_000_000:
        return f"{value / 100_000_000:.1f}亿元"
    if abs_value >= 10_000:
        return f"{value / 10_000:.1f}万元"
    return f"{value:,.0f}元"


def _format_percent(value: float) -> str:
    if not value:
        return "暂无"
    return f"{value:.1%}"


def _format_horizon_text(months: Optional[int]) -> str:
    if not months:
        return "未来一段时间"
    if months == 6:
        return "未来六个月"
    if months == 12:
        return "未来一年"
    return f"未来{months}个月"


def _clean_evidence_text(text: Any, max_len: int = 76) -> str:
    cleaned = str(text or "")
    cleaned = html.unescape(cleaned)
    cleaned = re.sub(r"!\[[^\]]*\]\([^)]*\)", " ", cleaned)
    cleaned = re.sub(r"</?sup[^>]*>", " ", cleaned, flags=re.IGNORECASE)
    cleaned = re.sub(r"<[^>]+>", " ", cleaned)
    cleaned = cleaned.replace("**", " ").replace("__", " ").replace("`", " ")
    cleaned = cleaned.replace("\ufffd", " ")
    cleaned = " ".join(cleaned.split())
    if not cleaned or _is_meta_response(cleaned):
        return ""
    metric_labels = {
        "net_margin": "净利率",
        "gross_margin": "毛利率",
        "roe": "净资产收益率",
        "debt_ratio": "资产负债率",
        "current_ratio": "流动比率",
    }
    assessment_labels = {
        "below_average": "低于行业均值",
        "above_average": "高于行业均值",
        "good": "表现较好",
        "high_risk": "风险偏高",
        "average": "处于行业均值附近",
    }
    metric_match = re.fullmatch(r"([A-Za-z_]+)\s*:\s*([A-Za-z_]+)", cleaned)
    if metric_match:
        metric_name = metric_labels.get(metric_match.group(1), metric_match.group(1))
        assessment = assessment_labels.get(metric_match.group(2), metric_match.group(2))
        return f"{metric_name}{assessment}"
    cleaned = re.sub(r"^[A-Za-z]+Agent[：:]\s*", "", cleaned)
    cleaned = cleaned.strip(" ，,；;。")
    if len(cleaned) <= max_len:
        return cleaned
    return cleaned[: max_len - 1].rstrip("，,；;、 ") + "…"


def _pick_clean_items(items: Any, limit: int) -> list[str]:
    if not isinstance(items, list):
        return []
    picked: list[str] = []
    for item in items:
        cleaned = _clean_evidence_text(item)
        if cleaned and cleaned not in picked:
            picked.append(cleaned)
        if len(picked) >= limit:
            break
    return picked


def _append_clean_item(target: list[str], value: Any, limit: int) -> None:
    if len(target) >= limit:
        return
    if isinstance(value, list):
        for item in value:
            _append_clean_item(target, item, limit)
            if len(target) >= limit:
                return
        return
    cleaned = _clean_evidence_text(value)
    if cleaned and cleaned not in target:
        target.append(cleaned)


def _collect_forward_context(
    research_analysis: Optional[Dict[str, Any]],
    macro_analysis: Optional[Dict[str, Any]],
) -> Dict[str, list[str]]:
    drivers: list[str] = []
    risks: list[str] = []
    macro_notes: list[str] = []

    research = research_analysis or {}
    if isinstance(research, dict):
        industry = research.get("industry_analysis") if isinstance(research.get("industry_analysis"), dict) else {}
        company = research.get("company_analysis") if isinstance(research.get("company_analysis"), dict) else {}
        _append_clean_item(drivers, industry.get("trend"), 4)
        _append_clean_item(drivers, industry.get("market_outlook"), 4)
        _append_clean_item(drivers, research.get("key_insights"), 4)
        _append_clean_item(drivers, company.get("growth_drivers"), 4)
        _append_clean_item(risks, company.get("risk_factors"), 4)
        _append_clean_item(risks, research.get("risk_factors"), 4)
        _append_clean_item(risks, research.get("conflicting_views"), 4)

    macro = macro_analysis or {}
    if isinstance(macro, dict):
        llm = macro.get("llm_analysis") if isinstance(macro.get("llm_analysis"), dict) else {}
        outlook = llm.get("industry_outlook") if isinstance(llm.get("industry_outlook"), dict) else {}
        _append_clean_item(macro_notes, macro.get("key_findings"), 4)
        _append_clean_item(macro_notes, outlook.get("short_term"), 4)
        _append_clean_item(macro_notes, outlook.get("medium_term"), 4)
        _append_clean_item(drivers, outlook.get("growth_drivers"), 4)
        _append_clean_item(risks, macro.get("risk_factors"), 4)
        _append_clean_item(risks, outlook.get("risk_factors"), 4)

    return {
        "drivers": drivers[:4],
        "risks": risks[:4],
        "macro_notes": macro_notes[:4],
    }


def _build_generic_metric_summary(metrics: Dict[str, Any]) -> str:
    revenue = _read_metric(metrics, "revenue")
    net_profit = _read_metric(metrics, "net_profit")
    net_margin = _read_metric(metrics, "net_margin")
    roe = _read_metric(metrics, "roe")
    debt_ratio = _read_metric(metrics, "debt_ratio")

    parts = [
        f"收入约{_format_amount(revenue)}",
        f"净利润约{_format_amount(net_profit)}",
        f"净利率{_format_percent(net_margin)}",
        f"ROE {_format_percent(roe)}",
        f"资产负债率{_format_percent(debt_ratio)}",
    ]
    return "、".join(parts)


def _build_generic_investment_answer(
    query: str,
    company_name: str,
    *,
    metrics: Dict[str, Any],
    judge_decision: Optional[Dict[str, Any]] = None,
) -> str:
    decision = judge_decision or {}
    final_decision = decision.get("final_decision") if isinstance(decision.get("final_decision"), dict) else {}
    conclusion = (
        decision.get("conclusion")
        or final_decision.get("conclusion")
        or decision.get("overall_assessment")
        or "审慎关注"
    )
    confidence = decision.get("confidence_score") or final_decision.get("confidence")
    risk_level = decision.get("risk_level") or final_decision.get("risk_level")
    risk_level_label = {
        "low": "低",
        "medium": "中",
        "high": "高",
        "critical": "高",
    }.get(str(risk_level or "").lower(), risk_level)
    key_factors = _pick_clean_items(
        decision.get("key_factors") or final_decision.get("key_factors") or decision.get("investment_thesis"),
        3,
    )
    risk_factors = _pick_clean_items(decision.get("risk_factors") or final_decision.get("risk_factors"), 3)
    metric_summary = _build_generic_metric_summary(metrics)

    confidence_text = ""
    try:
        confidence_value = float(confidence)
        if confidence_value:
            confidence_text = f"，当前置信度约{confidence_value:.0%}"
    except (TypeError, ValueError):
        confidence_text = ""

    risk_text = f"，风险等级为{risk_level_label}" if risk_level_label else ""
    factor_text = "；主要支撑是：" + "；".join(key_factors) if key_factors else ""
    risk_factor_text = "；需要重点跟踪：" + "；".join(risk_factors) if risk_factors else ""

    return (
        f"针对“{query}”，{company_name}当前综合判断为“{conclusion}”{confidence_text}{risk_text}。"
        f"财务侧最新可用指标显示{metric_summary}{factor_text}{risk_factor_text}。"
        f"因此更适合把它作为需要继续验证盈利质量、负债压力和外部需求变化的标的，而不是只凭单一研报评级或宏观信号做结论。"
    )


def _pick_downside_revenue_scenario(simulation_results: Optional[Dict[str, Any]]) -> Optional[Dict[str, Any]]:
    scenarios = simulation_results.get("scenarios") if isinstance(simulation_results, dict) else None
    if not isinstance(scenarios, list):
        return None

    downside_scenarios = []
    for item in scenarios:
        if not isinstance(item, dict):
            continue
        revenue_growth = float(((item.get("parameter_changes") or {}).get("revenue_growth", 0) or 0))
        if revenue_growth < 0:
            downside_scenarios.append(item)

    if not downside_scenarios:
        return None
    return sorted(
        downside_scenarios,
        key=lambda item: float(((item.get("parameter_changes") or {}).get("revenue_growth", 0) or 0)),
    )[0]


def _pick_cost_up_scenario(
    simulation_results: Optional[Dict[str, Any]],
    target_change: Optional[float] = None,
) -> Optional[Dict[str, Any]]:
    scenarios = simulation_results.get("scenarios") if isinstance(simulation_results, dict) else None
    if not isinstance(scenarios, list):
        return None

    cost_up_scenarios = []
    for item in scenarios:
        if not isinstance(item, dict):
            continue
        cost_change = float(((item.get("parameter_changes") or {}).get("cost_change", 0) or 0))
        if cost_change > 0:
            cost_up_scenarios.append(item)

    if not cost_up_scenarios:
        return None
    if target_change is not None:
        return sorted(
            cost_up_scenarios,
            key=lambda item: abs(float(((item.get("parameter_changes") or {}).get("cost_change", 0) or 0)) - target_change),
        )[0]
    return sorted(
        cost_up_scenarios,
        key=lambda item: float(((item.get("parameter_changes") or {}).get("cost_change", 0) or 0)),
    )[-1]


def _pick_balanced_scenario(simulation_results: Optional[Dict[str, Any]]) -> Optional[Dict[str, Any]]:
    scenarios = simulation_results.get("scenarios") if isinstance(simulation_results, dict) else None
    if not isinstance(scenarios, list):
        return None

    candidates = [item for item in scenarios if isinstance(item, dict)]
    if not candidates:
        return None

    def score(item: Dict[str, Any]) -> float:
        changes = item.get("parameter_changes") or {}
        if not isinstance(changes, dict):
            return 999.0
        return sum(abs(float(value or 0)) for value in changes.values())

    return sorted(candidates, key=score)[0]


def build_domain_query_response(
    query: Optional[str],
    company_name: str,
    domain: str,
    *,
    metrics: Optional[Dict[str, Any]] = None,
    simulation_results: Optional[Dict[str, Any]] = None,
    research_analysis: Optional[Dict[str, Any]] = None,
    macro_analysis: Optional[Dict[str, Any]] = None,
) -> str:
    normalized = _normalize_query(query)
    if not normalized:
        return ""

    intent = detect_query_intent(normalized)
    metrics = metrics or {}
    horizon_text = _format_horizon_text(intent.get("forecast_horizon_months"))

    revenue = _read_metric(metrics, "revenue")
    gross_margin = _read_metric(metrics, "gross_margin")
    net_margin = _read_metric(metrics, "net_margin")
    debt_ratio = _read_metric(metrics, "debt_ratio")
    current_ratio = _read_metric(metrics, "current_ratio")
    roe = _read_metric(metrics, "roe")

    if intent["focus"] == "management_priority":
        priority_1 = "守住盈利和现金流"
        priority_2 = "处理需求、价格竞争和销量兑现"
        priority_3 = "把资本开支与库存节奏压到更稳"

        if current_ratio and current_ratio < 1.2:
            priority_1 = "先稳住现金流、周转和短期偿债能力"
        if gross_margin and gross_margin < 0.18:
            priority_2 = "优先修复产品结构和毛利率"
        if debt_ratio and debt_ratio > 0.65:
            priority_3 = "控制负债扩张和资本开支节奏"
        elif current_ratio and current_ratio < 1.5:
            priority_3 = "把资本开支、库存和现金转换节奏压到更稳"

        return (
            f"针对“{normalized}”，{company_name}当前最该优先解决的 3 个问题不是一个笼统的投资评级，"
            f"而是：1. {priority_1}；2. {priority_2}；3. {priority_3}。"
            f"从已拿到的经营指标看，{_format_metric_percent('毛利率', gross_margin)}、{_format_metric_percent('净利率', net_margin)}、{_format_metric_percent('ROE ', roe)}、{_format_metric_percent('资产负债率', debt_ratio)}，"
            f"说明真正要管的是盈利质量、价格竞争下的销量兑现，以及扩张节奏对现金流的挤压。"
        )

    if intent["focus"] == "cost_change":
        requested_cost_change = _extract_percent_change(normalized, _COST_UP_MARKERS)
        requested_cost_text = f"成本上升 {requested_cost_change:.0%}" if requested_cost_change else "成本上升"
        scenario = _pick_cost_up_scenario(simulation_results, requested_cost_change)
        if scenario:
            scenario_cost_change = float(((scenario.get("parameter_changes") or {}).get("cost_change", 0) or 0))
            projected_margin = float(scenario.get("projected_margin", 0) or 0)
            projected_profit = float(scenario.get("projected_profit", 0) or 0)
            return (
                f"针对“{normalized}”，{company_name}在{requested_cost_text}情景下，营收不会因为成本本身自动增加，"
                f"更先受到冲击的是利润率。当前推演里匹配成本情景下预测利润率约 {projected_margin:.1%}，"
                f"预测利润约 {projected_profit:,.0f}，对应成本扰动约 {scenario_cost_change:.0%}。"
                f"需要注意，本轮仿真把该扰动按总成本口径处理；若问题只指原材料成本，真实冲击应再按原材料成本占比折算。"
                f"如果企业试图通过提价转嫁成本，营收名义值可能稳住，但销量和需求承接会变成新的压力点。"
                f"管理动作应放在三件事上：先拆清原材料、采购和产品结构的成本来源，再测算提价/促销对销量的影响，最后收紧费用、库存和资本开支节奏以保护现金流。"
            )

        return (
            f"针对“{normalized}”，从{domain}角度看，成本上升首先会压缩{company_name}的毛利率和净利率，"
            f"只有在提价顺利或销量结构改善时，营收才可能部分对冲成本压力。"
            f"当前静态指标显示{_format_metric_percent('毛利率', gross_margin)}、{_format_metric_percent('净利率', net_margin)}，因此成本扰动对利润的冲击通常快于对营收的冲击。"
            f"管理动作应优先围绕采购锁价、产品结构/定价、费用和库存现金流四条线展开。"
        )

    if intent["focus"] == "demand_downside":
        downside = _pick_downside_revenue_scenario(simulation_results)
        if downside:
            projected_revenue = float(downside.get("projected_revenue", 0) or 0)
            projected_profit = float(downside.get("projected_profit", 0) or 0)
            projected_margin = float(downside.get("projected_margin", 0) or 0)
            return (
                f"针对“{normalized}”，如果需求不及预期，{company_name}未来 2-3 年经营健康度会先从收入增速放缓，"
                f"再传导到利润率、现金流和资本开支纪律。当前下行情景里预测收入约 {projected_revenue:,.0f}，"
                f"利润约 {projected_profit:,.0f}，利润率约 {projected_margin:.1%}。"
                f"这意味着经营健康度不会一下子失控，但会从“扩张型健康”转向“保守型健康”，管理层要更关注库存、价格战和现金回笼。"
            )

        return (
            f"针对“{normalized}”，如果需求不及预期，{company_name}未来 2-3 年的经营健康度通常会按“收入增速放缓 -> 毛利率承压 -> 现金流走弱 -> 扩张收缩”这条路径变化。"
            f"当前收入基数约 {revenue:,.0f}，毛利率约 {gross_margin:.1%}，净利率约 {net_margin:.1%}，"
            f"因此真正需要盯住的是销量兑现、价格折让和费用弹性，而不是只看短期评级。"
        )

    if intent["focus"] == "forecast_outlook":
        forward_context = _collect_forward_context(research_analysis, macro_analysis)
        driver_text = (
            f"支撑变量包括：{'；'.join(forward_context['drivers'])}。"
            if forward_context["drivers"]
            else "核心变量是行业需求、销量兑现、价格竞争、成本弹性和产品结构。"
        )
        risk_text = (
            f"反向假设包括：{'；'.join(forward_context['risks'])}。"
            if forward_context["risks"]
            else "反向假设是价格战加剧、需求走弱或成本重新上行。"
        )
        macro_text = (
            f"宏观侧需要结合：{'；'.join(forward_context['macro_notes'])}。"
            if forward_context["macro_notes"]
            else ""
        )
        scenario = _pick_balanced_scenario(simulation_results)
        if scenario:
            projected_revenue = float(scenario.get("projected_revenue", 0) or 0)
            projected_profit = float(scenario.get("projected_profit", 0) or 0)
            projected_margin = float(scenario.get("projected_margin", 0) or 0)
            return (
                f"针对“{normalized}”，更直接的回答应是看{horizon_text}的业绩方向，而不是复述当前投资评级。"
                f"结合现有行业与经营基线，{company_name}{horizon_text}更可能呈现“收入先看需求和销量、利润更受价格与成本弹性影响”的波动式变化。"
                f"当前基准推演里预测收入约 {_format_amount(projected_revenue)}，预测利润约 {_format_amount(projected_profit)}，预测利润率约 {projected_margin:.1%}。"
                f"{driver_text}{macro_text}{risk_text}"
            )

        if net_margin and net_margin <= 0.03:
            outlook = "利润弹性偏弱、业绩更容易先承压"
        elif gross_margin and gross_margin >= 0.2 and roe and roe >= 0.08:
            outlook = "业绩有望温和改善，但改善速度仍取决于需求兑现"
        else:
            outlook = "业绩大概率区间波动，难言单边上修"

        return (
            f"针对“{normalized}”，更合适的回答不是当前综合判断，而是{horizon_text}{company_name}{outlook}。"
            f"现有财务基线显示收入约 {revenue:,.0f}、毛利率约 {gross_margin:.1%}、净利率约 {net_margin:.1%}、ROE 约 {roe:.1%}。"
            f"这意味着只要行业景气、销量和产品结构改善能够兑现，收入端会先稳住，利润端再逐步修复。"
            f"{driver_text}{macro_text}{risk_text}"
        )

    if intent["focus"] == "revenue_growth":
        return (
            f"针对“{normalized}”，{company_name}的营收变化要结合销量、单价和产品结构一起看。"
            f"当前口径下收入基数约 {revenue:,.0f}，如果需求走弱或价格战加剧，营收增速会先放缓，"
            f"再传导到利润和估值。"
        )

    if intent["focus"] == "net_margin":
        return (
            f"针对“{normalized}”，{company_name}当前净利率约 {net_margin:.1%}。"
            f"利润率变化通常由成本、售价和费用率共同驱动，如果成本端恶化而售价无法同步传导，利润弹性会被明显放大。"
        )

    if intent["focus"] == "risk":
        return (
            f"针对“{normalized}”，需要重点跟踪{company_name}的成本波动、价格竞争、需求兑现和负债约束。"
            f"当前资产负债率约 {debt_ratio:.1%}、流动比率约 {current_ratio:.2f}，若外部环境恶化，经营韧性会成为关键分水岭。"
        )

    metric_summary = _build_generic_metric_summary(metrics)
    return (
        f"针对“{normalized}”，从{domain}角度看，{company_name}应按盈利质量、负债压力和经营兑现三条线审慎判断。"
        f"当前已取得的关键指标为：{metric_summary}。"
        f"若后续研报、宏观和财务证据继续一致改善，结论可上修；若价格竞争、需求或现金流走弱，应降低判断强度。"
    )


def build_final_query_answer(
    query: Optional[str],
    company_name: str,
    *,
    financial_analysis: Optional[Dict[str, Any]] = None,
    research_analysis: Optional[Dict[str, Any]] = None,
    macro_analysis: Optional[Dict[str, Any]] = None,
    judge_decision: Optional[Dict[str, Any]] = None,
    simulation_results: Optional[Dict[str, Any]] = None,
) -> str:
    normalized = _normalize_query(query)
    if not normalized:
        return ""

    financial_metrics = (financial_analysis or {}).get("metrics", {}) or {}
    domain_response = build_domain_query_response(
        normalized,
        company_name,
        "综合裁决",
        metrics=financial_metrics,
        simulation_results=simulation_results,
        research_analysis=research_analysis,
        macro_analysis=macro_analysis,
    )
    judge_response = str((judge_decision or {}).get("query_response") or "").strip()
    judge_relevance = compute_query_relevance(normalized, [judge_response]) if judge_response else 0.0
    intent = detect_query_intent(normalized)

    if intent["focus"] == "generic":
        return _build_generic_investment_answer(
            normalized,
            company_name,
            metrics=financial_metrics,
            judge_decision=judge_decision,
        )

    if judge_response and judge_relevance >= 0.72 and not _is_meta_response(judge_response):
        return judge_response

    if domain_response:
        return domain_response

    return "" if _is_meta_response(judge_response) else judge_response
