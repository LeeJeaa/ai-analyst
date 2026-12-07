"""State definitions for graph workflow."""
from datetime import datetime
from enum import Enum
from operator import add
from typing import Annotated, Any, Dict, List, Optional, TypedDict


class UserType(str, Enum):
    INVESTOR = "investor"
    MANAGER = "manager"
    REGULATOR = "regulator"


class AgentType(str, Enum):
    FINANCIAL = "financial"
    RESEARCH = "research"
    MACRO = "macro"
    JUDGE = "judge"
    CRITIQUE = "critique"


class TaskStatus(str, Enum):
    PENDING = "pending"
    RUNNING = "running"
    COMPLETED = "completed"
    FAILED = "failed"


class Evidence(TypedDict):
    evidence_id: str
    claim: str
    source_type: str
    source_detail: Dict[str, Any]
    confidence: float
    retrieved_at: str


class Conflict(TypedDict):
    conflict_id: str
    agents_involved: List[str]
    conflicting_claims: List[str]
    evidence_strength: Dict[str, float]
    resolution: Optional[str]
    resolved: bool


class AgentStep(TypedDict):
    step_number: int
    agent_name: str
    action: str
    input_summary: str
    output_summary: str
    timestamp: str
    duration_ms: int


class CritiqueItem(TypedDict):
    critique_id: str
    round: int
    dimension: str
    question: str
    severity: str
    target_claim: str
    resolved: bool
    resolution: Optional[str]


class SimulationParams(TypedDict, total=False):
    scenario_name: str
    variable: str
    base_value: float
    scenarios: List[float]
    years: int
    scenario_level: str


class SimulationResult(TypedDict):
    scenario_name: str
    base_value: float
    scenarios: List[Dict[str, Any]]
    sensitivity_analysis: Dict[str, Any]


class AnalysisResult(TypedDict):
    conclusion: str
    confidence: float
    key_factors: List[str]
    risk_level: str
    recommendations: List[str]


class GraphState(TypedDict):
    query: str
    user_type: UserType
    company_codes: List[str]
    use_online_data: bool
    selected_model_name: Optional[str]
    session_id: Optional[str]
    source: Optional[str]
    file_id: Optional[str]
    uploaded_file_context: Optional[Dict[str, Any]]
    uploaded_financial_data: Optional[Dict[str, Any]]

    financial_analysis: Optional[Dict[str, Any]]
    research_analysis: Optional[Dict[str, Any]]
    macro_analysis: Optional[Dict[str, Any]]

    financial_summary: Optional[str]
    research_summary: Optional[str]
    macro_summary: Optional[str]

    conflicts: Annotated[List[Conflict], add]
    consensus_reached: bool
    consensus_result: Optional[AnalysisResult]

    judge_decision: Optional[Dict[str, Any]]
    final_conclusion: Optional[str]
    confidence_score: Optional[float]

    critique_enabled: bool
    critique_rounds: int
    critique_findings: Annotated[List[CritiqueItem], add]
    critique_report: Optional[Dict[str, Any]]
    quality_score: Optional[float]
    quality_report: Optional[Dict[str, Any]]
    needs_revision: bool
    revised_analysis: Optional[Dict[str, Any]]
    revision_notes: Optional[Dict[str, Any]]

    simulation_enabled: bool
    simulation_params: Optional[SimulationParams]
    simulation_results: Optional[SimulationResult]
    simulation_summary: Optional[Dict[str, Any]]

    answer: Optional[str]
    evidence_chain: Annotated[List[Evidence], add]
    key_findings: List[str]
    risk_factors: List[str]
    opportunities: List[str]

    agent_trace: Annotated[List[AgentStep], add]
    execution_trace: Annotated[List[Dict[str, Any]], add]

    status: TaskStatus
    started_at: Optional[str]
    completed_at: Optional[str]
    execution_time_ms: Optional[int]
    error: Optional[str]
    retry_count: int


class FinancialState(TypedDict):
    company_code: str
    financial_data: Dict[str, Any]
    metrics: Dict[str, float]
    anomalies: List[Dict[str, Any]]
    analysis_result: Optional[str]


class ResearchState(TypedDict):
    company_code: str
    query: str
    retrieved_snippets: List[Evidence]
    synthesis: Optional[str]
    sentiment: Optional[str]


class MacroState(TypedDict):
    company_code: str
    indicators: List[str]
    macro_data: Dict[str, Any]
    correlation_result: Optional[str]
    impact_analysis: Optional[str]


def create_initial_state(
    query: str,
    user_type: UserType = UserType.INVESTOR,
    company_codes: Optional[List[str]] = None,
    enable_critique: bool = True,
    enable_simulation: bool = False,
) -> GraphState:
    return GraphState(
        query=query,
        user_type=user_type,
        company_codes=company_codes or [],
        use_online_data=True,
        selected_model_name=None,
        session_id=None,
        source=None,
        file_id=None,
        uploaded_file_context=None,
        uploaded_financial_data=None,

        financial_analysis=None,
        research_analysis=None,
        macro_analysis=None,

        financial_summary=None,
        research_summary=None,
        macro_summary=None,

        conflicts=[],
        consensus_reached=False,
        consensus_result=None,

        judge_decision=None,
        final_conclusion=None,
        confidence_score=None,

        critique_enabled=enable_critique,
        critique_rounds=0,
        critique_findings=[],
        critique_report=None,
        quality_score=None,
        quality_report=None,
        needs_revision=False,
        revised_analysis=None,
        revision_notes=None,

        simulation_enabled=enable_simulation,
        simulation_params=None,
        simulation_results=None,
        simulation_summary=None,

        answer=None,
        evidence_chain=[],
        key_findings=[],
        risk_factors=[],
        opportunities=[],

        agent_trace=[],
        execution_trace=[],

        status=TaskStatus.PENDING,
        started_at=datetime.now().isoformat(),
        completed_at=None,
        execution_time_ms=None,
        error=None,
        retry_count=0,
    )
