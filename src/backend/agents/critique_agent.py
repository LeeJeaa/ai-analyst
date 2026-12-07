"""Critique agent with 5-dimension review and optional prompt-driven LLM critique."""
import calendar
import json
import os
import time
from dataclasses import dataclass, field
from datetime import datetime
from enum import Enum
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from src.backend.agents.prompts.critique_prompts import CRITIQUE_SYSTEM_PROMPT, build_comprehensive_prompt
from src.backend.core.config import settings
from src.backend.graph.state import AgentStep, GraphState


def _parse_business_datetime(raw_value: Any) -> Optional[datetime]:
    """Parse ISO timestamps and business dates like YYYY-MM / YYYY-MM-DD."""
    if raw_value in (None, ""):
        return None

    value = str(raw_value).strip()
    if not value:
        return None

    try:
        return datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        pass

    try:
        return datetime.strptime(value, "%Y-%m-%d")
    except ValueError:
        pass

    try:
        dt = datetime.strptime(value, "%Y-%m")
        last_day = calendar.monthrange(dt.year, dt.month)[1]
        return dt.replace(day=last_day)
    except ValueError:
        return None


class CritiqueSeverity(Enum):
    CRITICAL = "critical"
    HIGH = "high"
    MEDIUM = "medium"
    LOW = "low"
    INFO = "info"


class CritiqueStatus(Enum):
    PENDING = "pending"
    RESOLVED = "resolved"
    ACKNOWLEDGED = "acknowledged"
    DISMISSED = "dismissed"


@dataclass
class CritiqueItem:
    critique_id: str
    round_number: int
    dimension: str
    question: str
    severity: CritiqueSeverity
    target_claim: str
    suggestion: str = ""
    resolved: bool = False
    resolution: Optional[str] = None
    evidence_required: List[str] = field(default_factory=list)


@dataclass
class DimensionScore:
    dimension_id: str
    dimension_name: str
    score: float
    weight: float
    issues: List[CritiqueItem] = field(default_factory=list)

    @property
    def weighted_score(self) -> float:
        return self.score * self.weight


@dataclass
class CritiqueResult:
    overall_score: float
    dimension_scores: List[DimensionScore]
    total_issues: int
    critical_issues: int
    high_issues: int
    improvement_suggestions: List[str]
    confidence_adjustment: float


class CritiqueAgent:
    CRITIQUE_DIMENSIONS = [
        {"id": "data_source_reliability", "name": "data_source_reliability", "weight": 0.25},
        {"id": "logical_completeness", "name": "logical_completeness", "weight": 0.25},
        {"id": "assumption_validity", "name": "assumption_validity", "weight": 0.20},
        {"id": "counterexample_possibility", "name": "counterexample_possibility", "weight": 0.15},
        {"id": "data_freshness", "name": "data_freshness", "weight": 0.15},
    ]

    SCORE_THRESHOLDS = {
        "excellent": 0.85,
        "good": 0.70,
        "acceptable": 0.60,
        "poor": 0.40,
    }

    CONFIDENCE_ADJUSTMENT = {
        "critical": -0.30,
        "high": -0.15,
        "medium": -0.05,
        "low": -0.02,
        "info": 0.0,
    }
    MAX_AGGREGATED_CONFIDENCE_PENALTY = -0.35

    def __init__(self, model_name: str = None, use_llm_critique: Optional[bool] = None):
        self.model_name = model_name or settings.OLLAMA_MODEL
        self.ollama_base_url = settings.OLLAMA_BASE_URL
        self.step_count = 0
        self._llm_available: Optional[bool] = None
        if use_llm_critique is None:
            env_value = os.getenv("CRITIQUE_LLM_ENABLED")
            self.use_llm_critique = (
                str(env_value).lower() in {"1", "true", "yes"}
                if env_value is not None
                else bool(getattr(settings, "CRITIQUE_USE_LLM", False))
            )
        else:
            self.use_llm_critique = bool(use_llm_critique)
        self.prompt_template_path = Path(__file__).resolve().parents[1] / "prompts" / "critique_analysis.txt"
        self.system_prompt = CRITIQUE_SYSTEM_PROMPT

    def _call_ollama(self, prompt: str, temperature: float = 0.2) -> str:
        import requests

        response = requests.post(
            f"{self.ollama_base_url}/api/generate",
            json={
                "model": self.model_name,
                "prompt": prompt,
                "stream": False,
                "options": {"temperature": temperature, "num_predict": 2048},
            },
            timeout=120,
        )
        if response.status_code != 200:
            raise Exception(f"Ollama API error: {response.status_code}")
        return response.json().get("response", "")

    def _can_use_llm_critique(self) -> bool:
        if not self.use_llm_critique:
            return False
        if self._llm_available is not None:
            return self._llm_available

        import requests

        try:
            resp = requests.get(f"{self.ollama_base_url}/api/tags", timeout=1.5)
            self._llm_available = resp.status_code == 200
        except Exception:
            self._llm_available = False
        return self._llm_available

    def _safe_json_extract(self, text: str) -> Optional[Dict[str, Any]]:
        if not text:
            return None
        start = text.find("{")
        end = text.rfind("}")
        if start == -1 or end == -1 or end <= start:
            return None
        try:
            return json.loads(text[start : end + 1])
        except Exception:
            return None

    def _build_llm_critique_prompt(self, agent_name: str, analysis_result: Dict[str, Any]) -> str:
        analysis_json = json.dumps(analysis_result, ensure_ascii=False, indent=2)
        if self.prompt_template_path.exists():
            template = self.prompt_template_path.read_text(encoding="utf-8")
            return (
                template
                .replace("{agent_name}", agent_name)
                .replace("{analysis_json}", analysis_json)
            )
        return build_comprehensive_prompt(agent_name=agent_name, analysis=analysis_result)

    def _normalize_dimension_id(self, raw: str) -> str:
        value = str(raw or "").strip().lower()
        valid = {d["id"] for d in self.CRITIQUE_DIMENSIONS}
        return value if value in valid else "logical_completeness"

    def _dimension_weight(self, dimension_id: str) -> float:
        for d in self.CRITIQUE_DIMENSIONS:
            if d["id"] == dimension_id:
                return d["weight"]
        return 0.2

    def _parse_llm_dimension_scores(self, llm_json: Dict[str, Any]) -> List[DimensionScore]:
        scores: List[DimensionScore] = []
        for raw_dim in llm_json.get("dimension_scores", []) or []:
            dim_id = self._normalize_dimension_id(raw_dim.get("dimension", ""))
            dim_score = max(0.0, min(1.0, float(raw_dim.get("score", 0.5))))
            issues: List[CritiqueItem] = []
            for idx, raw_issue in enumerate(raw_dim.get("issues", []) or []):
                sev = str(raw_issue.get("severity", "medium")).lower()
                if sev == "critical":
                    severity = CritiqueSeverity.CRITICAL
                elif sev == "high":
                    severity = CritiqueSeverity.HIGH
                elif sev == "low":
                    severity = CritiqueSeverity.LOW
                elif sev == "info":
                    severity = CritiqueSeverity.INFO
                else:
                    severity = CritiqueSeverity.MEDIUM

                issues.append(
                    CritiqueItem(
                        critique_id=f"{dim_id}_{idx+1}",
                        round_number=1,
                        dimension=dim_id,
                        question=str(raw_issue.get("question", "")),
                        severity=severity,
                        target_claim=str(raw_issue.get("target_claim", "analysis_result")),
                        suggestion=str(raw_issue.get("suggestion", "")),
                    )
                )

            scores.append(
                DimensionScore(
                    dimension_id=dim_id,
                    dimension_name=dim_id,
                    score=dim_score,
                    weight=self._dimension_weight(dim_id),
                    issues=issues,
                )
            )

        if not scores:
            raise ValueError("no dimension scores")
        return scores

    def _llm_critique(self, analysis_result: Dict[str, Any], agent_name: str) -> Optional[CritiqueResult]:
        if not self._can_use_llm_critique():
            return None

        prompt = self._build_llm_critique_prompt(agent_name, analysis_result)
        full_prompt = f"{self.system_prompt}\n\n{prompt}"
        llm_raw = self._call_ollama(full_prompt, temperature=0.2)
        llm_json = self._safe_json_extract(llm_raw)
        if not llm_json:
            return None

        dimension_scores = self._parse_llm_dimension_scores(llm_json)
        total_issues = sum(len(ds.issues) for ds in dimension_scores)
        critical_issues = sum(
            1 for ds in dimension_scores for issue in ds.issues if issue.severity == CritiqueSeverity.CRITICAL
        )
        high_issues = sum(
            1 for ds in dimension_scores for issue in ds.issues if issue.severity == CritiqueSeverity.HIGH
        )

        raw_overall = llm_json.get("overall_score")
        if isinstance(raw_overall, (int, float)):
            overall_score = max(0.0, min(1.0, float(raw_overall)))
            _, confidence_adjustment = self._calculate_overall_score(dimension_scores)
        else:
            overall_score, confidence_adjustment = self._calculate_overall_score(dimension_scores)

        raw_adjustment = llm_json.get("confidence_adjustment")
        if isinstance(raw_adjustment, (int, float)):
            confidence_adjustment = max(-0.5, min(0.0, float(raw_adjustment)))

        suggestions = llm_json.get("improvement_suggestions")
        if not isinstance(suggestions, list):
            suggestions = self._generate_improvement_suggestions(dimension_scores)

        return CritiqueResult(
            overall_score=round(overall_score, 4),
            dimension_scores=dimension_scores,
            total_issues=total_issues,
            critical_issues=critical_issues,
            high_issues=high_issues,
            improvement_suggestions=suggestions[:10],
            confidence_adjustment=round(confidence_adjustment, 4),
        )

    def _evaluate_data_source_reliability(self, analysis_result: Dict[str, Any], evidence_chain: List[Dict]) -> DimensionScore:
        issues: List[CritiqueItem] = []
        score = 1.0

        data_sources = analysis_result.get("data_sources", []) or []
        if not data_sources:
            if analysis_result.get("source_reports"):
                data_sources = ["source_reports", "research_vector_search"]
            elif analysis_result.get("metrics"):
                data_sources = ["financial_metrics", "PostgreSQL financial_reports"]
            elif analysis_result.get("macro_data_summary") or analysis_result.get("correlations"):
                data_sources = ["online_macro_data", "macro_correlation_rules"]
            elif analysis_result.get("evidence_scores") or analysis_result.get("final_decision"):
                data_sources = ["agent_evidence_scores", "judge_weighted_arbitration"]
        if not data_sources:
            issues.append(
                CritiqueItem(
                    critique_id="ds_001",
                    round_number=1,
                    dimension="data_source_reliability",
                    question="Missing explicit data sources",
                    severity=CritiqueSeverity.HIGH,
                    target_claim="analysis_result",
                    suggestion="List all data sources",
                    evidence_required=["data_source_list"],
                )
            )
            score -= 0.3
        elif len(data_sources) < 3:
            issues.append(
                CritiqueItem(
                    critique_id="ds_002",
                    round_number=1,
                    dimension="data_source_reliability",
                    question="Too few independent data sources",
                    severity=CritiqueSeverity.MEDIUM,
                    target_claim="analysis_result",
                    suggestion="Add cross-source validation",
                )
            )
            score -= 0.15

        authorities = [
            "annual",
            "audit",
            "regulator",
            "official",
            "financial_report",
            "financial_reports",
            "research_report",
            "research_reports",
            "postgresql",
            "akshare",
            "macro_data_service",
            "price_service",
            "news_service",
            "vector_search",
            "chroma",
            "年报",
            "审计",
            "监管",
            "交易所",
            "财报",
            "研报",
        ]
        has_authoritative = any(any(key in str(src).lower() for key in authorities) for src in data_sources)
        if not has_authoritative:
            issues.append(
                CritiqueItem(
                    critique_id="ds_003",
                    round_number=1,
                    dimension="data_source_reliability",
                    question="No authoritative source found",
                    severity=CritiqueSeverity.HIGH,
                    target_claim="analysis_result",
                    suggestion="Include annual report / audit / regulator data",
                )
            )
            score -= 0.25

        if not analysis_result.get("data_date"):
            issues.append(
                CritiqueItem(
                    critique_id="ds_004",
                    round_number=1,
                    dimension="data_source_reliability",
                    question="Data timestamp missing",
                    severity=CritiqueSeverity.MEDIUM,
                    target_claim="analysis_result",
                    suggestion="Add clear data timestamp",
                )
            )
            score -= 0.1

        return DimensionScore(
            dimension_id="data_source_reliability",
            dimension_name="data_source_reliability",
            score=max(0.0, score),
            weight=0.25,
            issues=issues,
        )

    def _evaluate_logical_completeness(self, analysis_result: Dict[str, Any]) -> DimensionScore:
        issues: List[CritiqueItem] = []
        score = 1.0

        user_query = str(analysis_result.get("user_query") or "").strip()
        query_response = str(analysis_result.get("query_response") or "").strip()
        query_relevance = analysis_result.get("query_relevance")

        final_decision = analysis_result.get("final_decision", {}) or {}
        key_findings = (
            analysis_result.get("key_findings", [])
            or analysis_result.get("key_insights", [])
            or analysis_result.get("key_indicators", [])
            or analysis_result.get("investment_thesis", [])
            or analysis_result.get("evidence_descriptions", [])
            or final_decision.get("key_factors", [])
        )
        if not key_findings:
            issues.append(
                CritiqueItem(
                    critique_id="lc_001",
                    round_number=1,
                    dimension="logical_completeness",
                    question="Missing key findings",
                    severity=CritiqueSeverity.CRITICAL,
                    target_claim="analysis_result",
                    suggestion="Provide key findings supporting conclusion",
                )
            )
            score -= 0.4
        elif len(key_findings) < 2:
            issues.append(
                CritiqueItem(
                    critique_id="lc_002",
                    round_number=1,
                    dimension="logical_completeness",
                    question="Insufficient key findings",
                    severity=CritiqueSeverity.MEDIUM,
                    target_claim="analysis_result",
                    suggestion="Add more supporting findings",
                )
            )
            score -= 0.15

        risk_factors = analysis_result.get("risk_factors", []) or []
        if not risk_factors:
            issues.append(
                CritiqueItem(
                    critique_id="lc_003",
                    round_number=1,
                    dimension="logical_completeness",
                    question="No risk factors identified",
                    severity=CritiqueSeverity.HIGH,
                    target_claim="analysis_result",
                    suggestion="Add explicit risk analysis",
                )
            )
            score -= 0.25

        confidence = float(analysis_result.get("confidence_score", 0.5) or 0.5)
        if confidence > 0.9 and len(key_findings) < 3:
            issues.append(
                CritiqueItem(
                    critique_id="lc_004",
                    round_number=1,
                    dimension="logical_completeness",
                    question="Confidence appears too high for current evidence",
                    severity=CritiqueSeverity.MEDIUM,
                    target_claim=f"confidence={confidence:.2f}",
                    suggestion="Reduce confidence or add stronger evidence",
                )
            )
            score -= 0.15

        if user_query and not query_response:
            issues.append(
                CritiqueItem(
                    critique_id="lc_005",
                    round_number=1,
                    dimension="logical_completeness",
                    question="Analysis does not explicitly answer the user's question",
                    severity=CritiqueSeverity.HIGH,
                    target_claim=user_query,
                    suggestion="Add a direct answer section tied to the user's question",
                )
            )
            score -= 0.2
        elif user_query and isinstance(query_relevance, (int, float)) and float(query_relevance) < 0.7:
            issues.append(
                CritiqueItem(
                    critique_id="lc_006",
                    round_number=1,
                    dimension="logical_completeness",
                    question="Answer is weakly aligned with the user's question",
                    severity=CritiqueSeverity.MEDIUM,
                    target_claim=user_query,
                    suggestion="Tighten the answer around the user's requested variable and causal path",
                )
            )
            score -= 0.12

        return DimensionScore(
            dimension_id="logical_completeness",
            dimension_name="logical_completeness",
            score=max(0.0, score),
            weight=0.25,
            issues=issues,
        )

    def _evaluate_assumption_validity(self, analysis_result: Dict[str, Any]) -> DimensionScore:
        issues: List[CritiqueItem] = []
        score = 1.0

        assumptions = analysis_result.get("assumptions", []) or []
        if not assumptions:
            issues.append(
                CritiqueItem(
                    critique_id="av_001",
                    round_number=1,
                    dimension="assumption_validity",
                    question="Assumptions are not explicit",
                    severity=CritiqueSeverity.MEDIUM,
                    target_claim="analysis_result",
                    suggestion="List explicit assumptions",
                )
            )
            score -= 0.2

        conclusion = str(
            analysis_result.get("conclusion")
            or analysis_result.get("overall_assessment")
            or analysis_result.get("overall_impact")
            or ""
        )
        prediction_keywords = ["预测", "预计", "将", "future", "will", "project"]
        if any(k in conclusion.lower() for k in prediction_keywords) and not assumptions:
            issues.append(
                CritiqueItem(
                    critique_id="av_002",
                    round_number=1,
                    dimension="assumption_validity",
                    question="Predictive conclusion lacks assumptions",
                    severity=CritiqueSeverity.HIGH,
                    target_claim=conclusion,
                    suggestion="Add assumptions and scenario constraints",
                )
            )
            score -= 0.25

        return DimensionScore(
            dimension_id="assumption_validity",
            dimension_name="assumption_validity",
            score=max(0.0, score),
            weight=0.20,
            issues=issues,
        )

    def _evaluate_counterexample_possibility(self, analysis_result: Dict[str, Any]) -> DimensionScore:
        issues: List[CritiqueItem] = []
        score = 1.0

        if not (analysis_result.get("alternative_views", []) or []):
            issues.append(
                CritiqueItem(
                    critique_id="cp_001",
                    round_number=1,
                    dimension="counterexample_possibility",
                    question="No opposite views or counterexamples considered",
                    severity=CritiqueSeverity.MEDIUM,
                    target_claim="analysis_result",
                    suggestion="Add opposite views and rebuttal",
                )
            )
            score -= 0.2

        if not (analysis_result.get("scenarios", []) or []):
            issues.append(
                CritiqueItem(
                    critique_id="cp_002",
                    round_number=1,
                    dimension="counterexample_possibility",
                    question="No scenario analysis provided",
                    severity=CritiqueSeverity.LOW,
                    target_claim="analysis_result",
                    suggestion="Add best/base/worst scenarios",
                )
            )
            score -= 0.1

        return DimensionScore(
            dimension_id="counterexample_possibility",
            dimension_name="counterexample_possibility",
            score=max(0.0, score),
            weight=0.15,
            issues=issues,
        )

    def _evaluate_data_freshness(self, analysis_result: Dict[str, Any]) -> DimensionScore:
        issues: List[CritiqueItem] = []
        score = 1.0

        data_date = analysis_result.get("data_date")
        if data_date:
            data_dt = _parse_business_datetime(data_date)
            if data_dt:
                days_old = (datetime.now() - data_dt.replace(tzinfo=None)).days if data_dt.tzinfo else (datetime.now() - data_dt).days
                if days_old > 180:
                    issues.append(
                        CritiqueItem(
                            critique_id="df_001",
                            round_number=1,
                            dimension="data_freshness",
                            question=f"Data is stale ({days_old} days old)",
                            severity=CritiqueSeverity.HIGH,
                            target_claim="analysis_result",
                            suggestion="Update to latest data",
                        )
                    )
                    score -= 0.3
                elif days_old > 90:
                    issues.append(
                        CritiqueItem(
                            critique_id="df_002",
                            round_number=1,
                            dimension="data_freshness",
                            question=f"Data is relatively old ({days_old} days old)",
                            severity=CritiqueSeverity.MEDIUM,
                            target_claim="analysis_result",
                            suggestion="Refresh recent data",
                        )
                    )
                    score -= 0.15
        else:
            issues.append(
                CritiqueItem(
                    critique_id="df_003",
                    round_number=1,
                    dimension="data_freshness",
                    question="Data date is missing",
                    severity=CritiqueSeverity.MEDIUM,
                    target_claim="analysis_result",
                    suggestion="Add data timestamp",
                )
            )
            score -= 0.15

        return DimensionScore(
            dimension_id="data_freshness",
            dimension_name="data_freshness",
            score=max(0.0, score),
            weight=0.15,
            issues=issues,
        )

    def _calculate_overall_score(self, dimension_scores: List[DimensionScore]) -> Tuple[float, float]:
        total_weight = sum(ds.weight for ds in dimension_scores)
        weighted_sum = sum(ds.weighted_score for ds in dimension_scores)
        overall_score = weighted_sum / total_weight if total_weight > 0 else 0.5

        confidence_adjustment = 0.0
        for ds in dimension_scores:
            for issue in ds.issues:
                confidence_adjustment += self.CONFIDENCE_ADJUSTMENT.get(issue.severity.value, 0.0)

        confidence_adjustment = max(-0.5, min(0.0, confidence_adjustment))
        return round(overall_score, 4), round(confidence_adjustment, 4)

    def _generate_improvement_suggestions(self, dimension_scores: List[DimensionScore]) -> List[str]:
        suggestions: List[str] = []
        for ds in dimension_scores:
            for issue in ds.issues:
                if issue.severity in (CritiqueSeverity.CRITICAL, CritiqueSeverity.HIGH):
                    item = f"[{ds.dimension_name}] {issue.suggestion}"
                    if item not in suggestions:
                        suggestions.append(item)

        for ds in dimension_scores:
            if ds.score < 0.7:
                item = f"Improve {ds.dimension_name} (score={ds.score:.0%})"
                if item not in suggestions:
                    suggestions.append(item)

        return suggestions[:10]

    def _aggregate_confidence_adjustment(self, critiques: Dict[str, CritiqueResult]) -> float:
        if not critiques:
            return 0.0

        average_adjustment = sum(c.confidence_adjustment for c in critiques.values()) / len(critiques)
        return round(max(self.MAX_AGGREGATED_CONFIDENCE_PENALTY, min(0.0, average_adjustment)), 4)

    def critique(
        self,
        analysis_result: Dict[str, Any],
        evidence_chain: Optional[List[Dict]] = None,
        agent_name: str = "Unknown",
    ) -> CritiqueResult:
        print(f"[CritiqueAgent] start critique for {agent_name}")
        evidence_chain = evidence_chain or []

        # Day10: prompt template-driven LLM critique first, rule fallback.
        try:
            llm_result = self._llm_critique(analysis_result, agent_name)
            if llm_result is not None:
                return llm_result
        except Exception as llm_error:
            print(f"[CritiqueAgent] llm critique fallback: {llm_error}")

        dimension_scores = [
            self._evaluate_data_source_reliability(analysis_result, evidence_chain),
            self._evaluate_logical_completeness(analysis_result),
            self._evaluate_assumption_validity(analysis_result),
            self._evaluate_counterexample_possibility(analysis_result),
            self._evaluate_data_freshness(analysis_result),
        ]

        overall_score, confidence_adjustment = self._calculate_overall_score(dimension_scores)
        total_issues = sum(len(ds.issues) for ds in dimension_scores)
        critical_issues = sum(
            1 for ds in dimension_scores for issue in ds.issues if issue.severity == CritiqueSeverity.CRITICAL
        )
        high_issues = sum(
            1 for ds in dimension_scores for issue in ds.issues if issue.severity == CritiqueSeverity.HIGH
        )

        return CritiqueResult(
            overall_score=overall_score,
            dimension_scores=dimension_scores,
            total_issues=total_issues,
            critical_issues=critical_issues,
            high_issues=high_issues,
            improvement_suggestions=self._generate_improvement_suggestions(dimension_scores),
            confidence_adjustment=confidence_adjustment,
        )

    def critique_all_agents(
        self,
        financial_analysis: Dict[str, Any],
        research_analysis: Dict[str, Any],
        macro_analysis: Dict[str, Any],
        judge_decision: Dict[str, Any],
    ) -> Dict[str, Any]:
        critiques: Dict[str, CritiqueResult] = {}

        if financial_analysis:
            critiques["financial"] = self.critique(financial_analysis, [], "FinancialAgent")
        if research_analysis:
            critiques["research"] = self.critique(research_analysis, [], "ResearchAgent")
        if macro_analysis:
            critiques["macro"] = self.critique(macro_analysis, [], "MacroAgent")
        if judge_decision:
            critiques["judge"] = self.critique(judge_decision, [], "JudgeAgent")

        if critiques:
            avg_score = sum(c.overall_score for c in critiques.values()) / len(critiques)
            total_critical = sum(c.critical_issues for c in critiques.values())
            total_high = sum(c.high_issues for c in critiques.values())
            total_issues = sum(c.total_issues for c in critiques.values())
            total_adjustment = self._aggregate_confidence_adjustment(critiques)
        else:
            avg_score, total_critical, total_high, total_issues, total_adjustment = 0.5, 0, 0, 0, 0.0

        all_suggestions: List[str] = []
        critique_findings: List[Dict[str, Any]] = []

        for agent_name, critique in critiques.items():
            for suggestion in critique.improvement_suggestions:
                tagged = f"[{agent_name}] {suggestion}"
                if tagged not in all_suggestions:
                    all_suggestions.append(tagged)

            for ds in critique.dimension_scores:
                for issue in ds.issues:
                    severity = issue.severity.value
                    if severity == "critical":
                        severity = "high"
                    elif severity == "info":
                        severity = "low"

                    critique_findings.append(
                        {
                            "critique_id": f"{agent_name}_{issue.critique_id}",
                            "round": issue.round_number,
                            "dimension": ds.dimension_id,
                            "question": issue.question,
                            "severity": severity,
                            "target_claim": issue.target_claim,
                            "resolved": issue.resolved,
                            "resolution": issue.resolution,
                        }
                    )

        return {
            "overall_quality_score": round(avg_score, 4),
            "total_issues": total_issues,
            "total_critical_issues": total_critical,
            "total_high_issues": total_high,
            "confidence_adjustment": total_adjustment,
            "critique_findings": critique_findings,
            "agent_critiques": {
                name: {
                    "score": c.overall_score,
                    "issues": c.total_issues,
                    "critical": c.critical_issues,
                    "high": c.high_issues,
                    "confidence_adjustment": c.confidence_adjustment,
                    "dimension_scores": [
                        {
                            "dimension": ds.dimension_name,
                            "score": ds.score,
                            "weight": ds.weight,
                            "issues": [
                                {
                                    "id": issue.critique_id,
                                    "question": issue.question,
                                    "severity": issue.severity.value,
                                    "suggestion": issue.suggestion,
                                }
                                for issue in ds.issues
                            ],
                        }
                        for ds in c.dimension_scores
                    ],
                }
                for name, c in critiques.items()
            },
            "improvement_suggestions": all_suggestions[:15],
            "recommendations": self._generate_final_recommendations(critiques),
        }

    def _generate_final_recommendations(self, critiques: Dict[str, CritiqueResult]) -> List[str]:
        recommendations: List[str] = []

        total_critical = sum(c.critical_issues for c in critiques.values())
        if total_critical > 0:
            recommendations.append(f"Fix critical issues first: {total_critical}")

        low_dims = set()
        for c in critiques.values():
            for ds in c.dimension_scores:
                if ds.score < 0.6:
                    low_dims.add(ds.dimension_name)
        if low_dims:
            recommendations.append(f"Low-score dimensions: {', '.join(sorted(low_dims))}")

        total_adjustment = self._aggregate_confidence_adjustment(critiques)
        if total_adjustment < -0.3:
            recommendations.append("Overall confidence should be lowered until more evidence is added")

        if not recommendations:
            recommendations.append("Quality is acceptable for current release")

        return recommendations

    def _log_step(self, state: GraphState, action: str, input_data: str, output_data: str, duration_ms: int):
        self.step_count += 1
        step = AgentStep(
            step_number=self.step_count,
            agent_name="CritiqueAgent",
            action=action,
            input_summary=input_data[:100] + "..." if len(input_data) > 100 else input_data,
            output_summary=output_data[:100] + "..." if len(output_data) > 100 else output_data,
            timestamp=datetime.now().isoformat(),
            duration_ms=duration_ms,
        )
        state["agent_trace"].append(step)

    def run(self, state: GraphState) -> GraphState:
        start_time = time.time()

        financial_analysis = state.get("financial_analysis", {})
        research_analysis = state.get("research_analysis", {})
        macro_analysis = state.get("macro_analysis", {})
        judge_decision = state.get("judge_decision", {})

        critique_report = self.critique_all_agents(
            financial_analysis,
            research_analysis,
            macro_analysis,
            judge_decision,
        )

        state["critique_report"] = critique_report
        state["quality_score"] = critique_report.get("overall_quality_score", 0.5)

        duration_ms = int((time.time() - start_time) * 1000)
        self._log_step(
            state=state,
            action="critique_all",
            input_data=f"analysis_count={len([x for x in [financial_analysis, research_analysis, macro_analysis, judge_decision] if x])}",
            output_data=f"quality={critique_report.get('overall_quality_score', 0):.0%}",
            duration_ms=duration_ms,
        )
        return state


def create_critique_agent(model_name: str = None, use_llm_critique: Optional[bool] = None) -> CritiqueAgent:
    return CritiqueAgent(model_name=model_name, use_llm_critique=use_llm_critique)


def critique_analysis(analysis_result: Dict[str, Any], agent_name: str = "Unknown") -> CritiqueResult:
    agent = CritiqueAgent()
    return agent.critique(analysis_result, agent_name=agent_name)
