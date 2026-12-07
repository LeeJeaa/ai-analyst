"""Workflow V3 with critique and simulation integration."""
from datetime import datetime
from typing import Any, Callable, Dict, Optional

from langgraph.graph import END, StateGraph

from src.backend.agents.critique_agent import CritiqueAgent
from src.backend.agents.financial_agent import FinancialAgent
from src.backend.agents.judge_agent import JudgeAgent
from src.backend.agents.macro_agent import MacroAgent
from src.backend.agents.research_agent import ResearchAgent
from src.backend.agents.scenario_simulator import ScenarioSimulator
from src.backend.graph.nodes import OutputNode
from src.backend.graph.state import GraphState, TaskStatus, create_initial_state

QUALITY_THRESHOLDS = {
    "excellent": 0.85,
    "good": 0.70,
    "acceptable": 0.60,
    "poor": 0.40,
}

MAX_CRITIQUE_ROUNDS = 2
CONFIDENCE_ADJUSTMENT_FACTOR = 0.8
EventCallback = Optional[Callable[[str, Dict[str, Any]], None]]


def _emit_event(callback: EventCallback, event: str, payload: Optional[Dict[str, Any]] = None) -> None:
    if not callback:
        return
    data = dict(payload or {})
    data.setdefault("timestamp", datetime.now().isoformat())
    callback(event, data)


def _summarize_agent_output(agent_name: str, state: GraphState) -> Dict[str, Any]:
    if agent_name == "FinancialAgent":
        analysis = state.get("financial_analysis", {}) or {}
        return {
            "summary": analysis.get("summary"),
            "assessment": analysis.get("overall_assessment"),
            "confidence_score": analysis.get("confidence_score"),
        }
    if agent_name == "ResearchAgent":
        analysis = state.get("research_analysis", {}) or {}
        return {
            "summary": analysis.get("summary"),
            "assessment": analysis.get("overall_assessment"),
            "confidence_score": analysis.get("confidence_score"),
        }
    if agent_name == "MacroAgent":
        analysis = state.get("macro_analysis", {}) or {}
        return {
            "summary": analysis.get("summary"),
            "assessment": analysis.get("overall_impact"),
            "confidence_score": analysis.get("confidence_score"),
        }
    if agent_name == "JudgeAgent":
        decision = state.get("judge_decision", {}) or {}
        return {
            "summary": decision.get("summary"),
            "conclusion": decision.get("conclusion"),
            "confidence_score": decision.get("confidence_score"),
            "conflict_count": decision.get("conflict_count"),
        }
    return {}


def _wrap_agent_node(
    agent_name: str,
    func: Callable[[GraphState], GraphState],
    event_callback: EventCallback,
) -> Callable[[GraphState], GraphState]:
    def wrapped(state: GraphState) -> GraphState:
        _emit_event(event_callback, "agent_start", {"agent": agent_name})
        try:
            next_state = func(state)
        except Exception as exc:
            _emit_event(event_callback, "error", {"agent": agent_name, "error": str(exc)})
            raise
        _emit_event(
            event_callback,
            "agent_complete",
            {"agent": agent_name, "output": _summarize_agent_output(agent_name, next_state)},
        )
        return next_state

    return wrapped


def _wrap_critique_node(
    func: Callable[[GraphState], GraphState],
    event_callback: EventCallback,
) -> Callable[[GraphState], GraphState]:
    def wrapped(state: GraphState) -> GraphState:
        _emit_event(
            event_callback,
            "critique_start",
            {"round": state.get("critique_rounds", 0) + 1},
        )
        try:
            next_state = func(state)
        except Exception as exc:
            _emit_event(event_callback, "error", {"agent": "CritiqueAgent", "error": str(exc)})
            raise
        _emit_event(
            event_callback,
            "critique_findings",
            {
                "round": next_state.get("critique_rounds", 0),
                "findings": next_state.get("critique_findings", []),
            },
        )
        return next_state

    return wrapped


def _wrap_revision_node(
    func: Callable[[GraphState], GraphState],
    event_callback: EventCallback,
) -> Callable[[GraphState], GraphState]:
    def wrapped(state: GraphState) -> GraphState:
        _emit_event(event_callback, "revision_start", {"round": state.get("critique_rounds", 0)})
        try:
            next_state = func(state)
        except Exception as exc:
            _emit_event(event_callback, "error", {"agent": "RevisionNode", "error": str(exc)})
            raise
        _emit_event(
            event_callback,
            "revision_complete",
            {"round": next_state.get("critique_rounds", 0), "quality_score": next_state.get("quality_score")},
        )
        return next_state

    return wrapped


def _wrap_simulation_node(
    func: Callable[[GraphState], GraphState],
    event_callback: EventCallback,
) -> Callable[[GraphState], GraphState]:
    def wrapped(state: GraphState) -> GraphState:
        _emit_event(event_callback, "simulation_start", {"enabled": state.get("simulation_enabled", False)})
        try:
            next_state = func(state)
        except Exception as exc:
            _emit_event(event_callback, "error", {"agent": "ScenarioSimulator", "error": str(exc)})
            raise
        _emit_event(
            event_callback,
            "simulation_complete",
            {"summary": next_state.get("simulation_summary"), "result": next_state.get("simulation_results")},
        )
        return next_state

    return wrapped


def _wrap_quality_report_node(
    func: Callable[[GraphState], GraphState],
    event_callback: EventCallback,
) -> Callable[[GraphState], GraphState]:
    def wrapped(state: GraphState) -> GraphState:
        next_state = func(state)
        _emit_event(event_callback, "quality_report", next_state.get("quality_report", {}))
        return next_state

    return wrapped


def _instantiate_agent(agent_cls, model_name: Optional[str] = None, **kwargs):
    if model_name is None:
        return agent_cls(**kwargs)
    try:
        return agent_cls(model_name=model_name, **kwargs)
    except TypeError as exc:
        if "model_name" not in str(exc):
            raise
        return agent_cls(**kwargs)


def create_agents_v3(use_mock: bool = True, model_name: Optional[str] = None):
    return {
        "financial": _instantiate_agent(FinancialAgent, model_name=model_name, use_mock=use_mock),
        "research": _instantiate_agent(ResearchAgent, model_name=model_name, use_mock=use_mock),
        "macro": _instantiate_agent(MacroAgent, model_name=model_name, use_mock=use_mock),
        "judge": _instantiate_agent(JudgeAgent, model_name=model_name),
        "critique": _instantiate_agent(CritiqueAgent, model_name=model_name, use_llm_critique=None),
        "output": OutputNode(),
    }


def should_critique(state: GraphState) -> str:
    return "critique" if state.get("critique_enabled", True) else "skip_critique"


def route_after_judge(state: GraphState) -> str:
    if state.get("error"):
        return "error"
    if state.get("simulation_enabled", False):
        return "simulation"
    return should_critique(state)


def check_critique_result(state: GraphState) -> str:
    critique_report = state.get("critique_report", {}) or {}
    quality_score = critique_report.get("overall_quality_score", 0.5)
    rounds = state.get("critique_rounds", 0)

    if rounds >= MAX_CRITIQUE_ROUNDS:
        return "max_rounds_reached"

    if quality_score >= QUALITY_THRESHOLDS["good"]:
        return "quality_good"

    if quality_score >= QUALITY_THRESHOLDS["acceptable"]:
        return "needs_improvement" if rounds < 1 else "quality_good"

    return "needs_improvement"


def should_revise(state: GraphState) -> str:
    if state.get("revised_analysis"):
        return "no_revision_needed"

    critique_report = state.get("critique_report", {}) or {}
    critical_issues = critique_report.get("total_critical_issues", 0)
    high_issues = critique_report.get("total_high_issues", 0)
    if critical_issues > 0 or high_issues >= 3:
        return "needs_revision"
    return "no_revision_needed"


def check_error(state: GraphState) -> str:
    return "error" if state.get("error") else "continue"


def check_optional_agent_error(state: GraphState) -> str:
    return "recover" if state.get("error") else "continue"


def _append_degradation_trace(state: GraphState, agent_name: str, error: str) -> None:
    trace = list(state.get("execution_trace", []) or [])
    trace.append(
        {
            "stage": agent_name,
            "status": "degraded",
            "error": error,
            "timestamp": datetime.now().isoformat(),
        }
    )
    state["execution_trace"] = trace


def _result_declares_mock(value: Any) -> bool:
    if isinstance(value, dict):
        if bool(value.get("mock_used")):
            return True
        if str(value.get("degradation_status") or "").strip().lower() == "degraded":
            return True

        for key in ("data_source", "source"):
            source_value = value.get(key)
            if isinstance(source_value, str) and "mock" in source_value.lower():
                return True

        sources = value.get("data_sources")
        if isinstance(sources, list) and any("mock" in str(source).lower() for source in sources):
            return True

        return any(_result_declares_mock(item) for item in value.values())

    if isinstance(value, list):
        return any(_result_declares_mock(item) for item in value)

    return False


def _resolve_revision_use_mock(state: GraphState) -> bool:
    explicit = state.get("use_online_data")
    if isinstance(explicit, bool):
        return not explicit

    for key in ("financial_analysis", "research_analysis", "macro_analysis", "judge_decision"):
        if _result_declares_mock(state.get(key)):
            return True

    # Default to the safer non-mock path when the caller did not provide mode metadata.
    return False


def recover_research_error_node(state: GraphState) -> GraphState:
    error = str(state.get("error") or "research_agent_unavailable")
    _append_degradation_trace(state, "ResearchAgent", error)
    state["research_analysis"] = {
        "summary": "研报链路暂时不可用，本轮未纳入新增研报证据。",
        "overall_assessment": "中性",
        "confidence_score": 0.35,
        "key_insights": [],
        "risk_factors": ["研报证据链路已降级，行业观点和公司前瞻假设需要后续补充验证。"],
        "industry_analysis": {
            "trend": "研报链路暂时不可用",
            "market_outlook": "缺少本轮研报证据，需结合后续研报和公告继续复核。",
        },
        "data_sources": [],
        "degraded": True,
        "error": error,
    }
    state["research_summary"] = state["research_analysis"]["summary"]
    state["error"] = None
    state["status"] = TaskStatus.RUNNING
    return state


def recover_macro_error_node(state: GraphState) -> GraphState:
    error = str(state.get("error") or "macro_agent_unavailable")
    _append_degradation_trace(state, "MacroAgent", error)
    state["macro_analysis"] = {
        "summary": "宏观链路暂时不可用，本轮仅保留中性宏观假设。",
        "overall_impact": "中性",
        "confidence_score": 0.35,
        "key_indicators": [],
        "risk_factors": ["宏观数据链路已降级，需求、价格、利率和政策变量需要后续补充验证。"],
        "correlations": [],
        "data_sources": [],
        "degraded": True,
        "error": error,
    }
    state["macro_summary"] = state["macro_analysis"]["summary"]
    state["error"] = None
    state["status"] = TaskStatus.RUNNING
    return state


def critique_node(state: GraphState, critique_agent: Optional[CritiqueAgent] = None) -> GraphState:
    financial_analysis = state.get("financial_analysis", {})
    research_analysis = state.get("research_analysis", {})
    macro_analysis = state.get("macro_analysis", {})
    judge_decision = state.get("judge_decision", {})

    if not any([financial_analysis, research_analysis, macro_analysis]):
        state["critique_report"] = {"overall_quality_score": 0.5, "error": "missing_analysis_result"}
        return state

    model_name = state.get("selected_model_name")
    critique_agent = critique_agent or _instantiate_agent(CritiqueAgent, model_name=model_name)
    critique_report = critique_agent.critique_all_agents(
        financial_analysis,
        research_analysis,
        macro_analysis,
        judge_decision,
    )

    state["critique_report"] = critique_report
    state["quality_score"] = critique_report.get("overall_quality_score", 0.5)
    state["critique_rounds"] = state.get("critique_rounds", 0) + 1
    state["critique_findings"] = critique_report.get("critique_findings", [])

    raw_confidence = state.get("confidence_score", 0.7)
    original_confidence = raw_confidence if isinstance(raw_confidence, (int, float)) else 0.7
    confidence_adjustment = critique_report.get("confidence_adjustment", 0.0)
    adjusted = max(0.0, min(1.0, original_confidence + confidence_adjustment * CONFIDENCE_ADJUSTMENT_FACTOR))
    state["confidence_score"] = round(adjusted, 4)

    return state


def simulation_node(state: GraphState) -> GraphState:
    financial_analysis = state.get("financial_analysis", {}) or {}
    metrics = financial_analysis.get("metrics", {}) or {}

    base_revenue = float(metrics.get("revenue", 0) or 0)
    base_profit = float(metrics.get("net_profit", 0) or 0)
    base_cost = max(0.0, base_revenue - base_profit)

    if base_revenue <= 0:
        state["simulation_results"] = {"status": "skipped", "reason": "missing_base_metrics"}
        return state

    params = state.get("simulation_params") or {}
    variable = params.get("variable")
    scenarios = params.get("scenarios") if isinstance(params.get("scenarios"), list) else None
    years = int(params.get("years", 3))

    simulator = ScenarioSimulator()

    if variable == "cost_change":
        result = simulator.simulate_cost_change(
            base_revenue=base_revenue,
            base_cost=base_cost,
            cost_change_scenarios=scenarios,
            years=years,
        )
    elif variable == "net_margin":
        base_margin = (base_profit / base_revenue) if base_revenue > 0 else 0.05
        result = simulator.simulate_margin_change(
            base_revenue=base_revenue,
            base_margin=base_margin,
            margin_scenarios=scenarios,
            years=years,
        )
    else:
        result = simulator.simulate_revenue_growth(
            base_revenue=base_revenue,
            base_cost=base_cost,
            growth_scenarios=scenarios,
            years=years,
        )

    state["simulation_results"] = simulator.to_dict(result)
    state["simulation_summary"] = {
        "simulation_type": state["simulation_results"].get("simulation_type"),
        "scenario_count": len(state["simulation_results"].get("scenarios", [])),
        "recommendation_count": len(state["simulation_results"].get("recommendations", [])),
    }
    return state


def revision_node(
    state: GraphState,
    financial_agent: Optional[FinancialAgent] = None,
    research_agent: Optional[ResearchAgent] = None,
    macro_agent: Optional[MacroAgent] = None,
    judge_agent: Optional[JudgeAgent] = None,
    critique_agent: Optional[CritiqueAgent] = None,
) -> GraphState:
    critique_report = state.get("critique_report", {}) or {}
    suggestions = critique_report.get("improvement_suggestions", []) or []
    findings = critique_report.get("critique_findings", []) or []

    state["needs_revision"] = True
    state["revision_notes"] = {
        "quality_score": critique_report.get("overall_quality_score", 0.5),
        "improvement_suggestions": suggestions[:8],
        "focus_dimensions": list({f.get("dimension") for f in findings if f.get("dimension")}),
    }

    use_mock = _resolve_revision_use_mock(state)
    model_name = state.get("selected_model_name")
    financial_agent = financial_agent or _instantiate_agent(FinancialAgent, model_name=model_name, use_mock=use_mock)
    research_agent = research_agent or _instantiate_agent(ResearchAgent, model_name=model_name, use_mock=use_mock)
    macro_agent = macro_agent or _instantiate_agent(MacroAgent, model_name=model_name, use_mock=use_mock)
    judge_agent = judge_agent or _instantiate_agent(JudgeAgent, model_name=model_name)

    try:
        state = financial_agent.run(state)
        if state.get("error"):
            return state

        state = research_agent.run(state)
        if state.get("error"):
            return state

        state = macro_agent.run(state)
        if state.get("error"):
            return state

        state = judge_agent.run(state)
        if state.get("error"):
            return state

        if state.get("simulation_enabled", False):
            state = simulation_node(state)

        state["revised_analysis"] = {
            "financial": state.get("financial_analysis"),
            "research": state.get("research_analysis"),
            "macro": state.get("macro_analysis"),
            "judge": state.get("judge_decision"),
        }

        # Re-assess revised outputs once, then flow to quality report.
        critique_agent = critique_agent or _instantiate_agent(CritiqueAgent, model_name=model_name, use_llm_critique=False)
        revised_critique = critique_agent.critique_all_agents(
            state.get("financial_analysis", {}),
            state.get("research_analysis", {}),
            state.get("macro_analysis", {}),
            state.get("judge_decision", {}),
        )
        state["critique_report"] = revised_critique
        state["quality_score"] = revised_critique.get("overall_quality_score", 0.5)
        state["critique_rounds"] = state.get("critique_rounds", 0) + 1
        state["critique_findings"] = revised_critique.get("critique_findings", [])
    except Exception as revision_error:
        state["error"] = f"revision_failed: {revision_error}"
        state["status"] = TaskStatus.FAILED

    return state


def quality_report_node(state: GraphState) -> GraphState:
    critique_report = state.get("critique_report", {}) or {}

    state["quality_report"] = {
        "overall_score": critique_report.get("overall_quality_score", 0),
        "total_issues": critique_report.get("total_issues", 0),
        "agent_scores": {
            name: data.get("score", 0)
            for name, data in critique_report.get("agent_critiques", {}).items()
        },
        "improvement_areas": critique_report.get("improvement_suggestions", [])[:5],
        "recommendations": critique_report.get("recommendations", []),
    }
    return state


def create_workflow_v3(
    use_mock: bool = True,
    event_callback: EventCallback = None,
    model_name: Optional[str] = None,
):
    workflow = StateGraph(GraphState)
    agents = create_agents_v3(use_mock=use_mock, model_name=model_name)
    quality_report_node_name = "quality_report_stage"

    workflow.add_node("financial", _wrap_agent_node("FinancialAgent", agents["financial"].run, event_callback))
    workflow.add_node("research", _wrap_agent_node("ResearchAgent", agents["research"].run, event_callback))
    workflow.add_node("recover_research", recover_research_error_node)
    workflow.add_node("macro", _wrap_agent_node("MacroAgent", agents["macro"].run, event_callback))
    workflow.add_node("recover_macro", recover_macro_error_node)
    workflow.add_node("judge", _wrap_agent_node("JudgeAgent", agents["judge"].run, event_callback))
    workflow.add_node("simulation", _wrap_simulation_node(simulation_node, event_callback))
    workflow.add_node(
        "critique",
        _wrap_critique_node(lambda state: critique_node(state, agents["critique"]), event_callback),
    )
    workflow.add_node(
        "revision",
        _wrap_revision_node(
            lambda state: revision_node(
                state,
                financial_agent=agents["financial"],
                research_agent=agents["research"],
                macro_agent=agents["macro"],
                judge_agent=agents["judge"],
                critique_agent=agents["critique"],
            ),
            event_callback,
        ),
    )
    workflow.add_node(quality_report_node_name, _wrap_quality_report_node(quality_report_node, event_callback))
    workflow.add_node("output", agents["output"].run)
    workflow.add_node("error_handler", lambda state: {**state, "status": TaskStatus.FAILED})

    workflow.set_entry_point("financial")
    workflow.add_conditional_edges("financial", check_error, {"continue": "research", "error": "error_handler"})
    workflow.add_conditional_edges("research", check_optional_agent_error, {"continue": "macro", "recover": "recover_research"})
    workflow.add_edge("recover_research", "macro")
    workflow.add_conditional_edges("macro", check_optional_agent_error, {"continue": "judge", "recover": "recover_macro"})
    workflow.add_edge("recover_macro", "judge")

    workflow.add_conditional_edges(
        "judge",
        route_after_judge,
        {"simulation": "simulation", "critique": "critique", "skip_critique": "output", "error": "error_handler"},
    )
    workflow.add_conditional_edges(
        "simulation",
        should_critique,
        {"critique": "critique", "skip_critique": "output"},
    )
    workflow.add_conditional_edges(
        "critique",
        check_critique_result,
        {
            "quality_good": quality_report_node_name,
            "needs_improvement": "revision",
            "max_rounds_reached": quality_report_node_name,
        },
    )
    workflow.add_conditional_edges(
        "revision",
        should_revise,
        {"needs_revision": "critique", "no_revision_needed": quality_report_node_name},
    )

    workflow.add_edge(quality_report_node_name, "output")
    workflow.add_edge("output", END)
    workflow.add_edge("error_handler", END)
    return workflow.compile()


def create_robust_workflow_v3(
    use_mock: bool = True,
    event_callback: EventCallback = None,
    model_name: Optional[str] = None,
):
    workflow = StateGraph(GraphState)
    agents = create_agents_v3(use_mock=use_mock, model_name=model_name)
    quality_report_node_name = "quality_report_stage"

    workflow.add_node("financial", _wrap_agent_node("FinancialAgent", agents["financial"].run, event_callback))
    workflow.add_node("research", _wrap_agent_node("ResearchAgent", agents["research"].run, event_callback))
    workflow.add_node("recover_research", recover_research_error_node)
    workflow.add_node("macro", _wrap_agent_node("MacroAgent", agents["macro"].run, event_callback))
    workflow.add_node("recover_macro", recover_macro_error_node)
    workflow.add_node("judge", _wrap_agent_node("JudgeAgent", agents["judge"].run, event_callback))
    workflow.add_node("simulation", _wrap_simulation_node(simulation_node, event_callback))
    workflow.add_node(
        "critique",
        _wrap_critique_node(lambda state: critique_node(state, agents["critique"]), event_callback),
    )
    workflow.add_node(
        "revision",
        _wrap_revision_node(
            lambda state: revision_node(
                state,
                financial_agent=agents["financial"],
                research_agent=agents["research"],
                macro_agent=agents["macro"],
                judge_agent=agents["judge"],
                critique_agent=agents["critique"],
            ),
            event_callback,
        ),
    )
    workflow.add_node(quality_report_node_name, _wrap_quality_report_node(quality_report_node, event_callback))
    workflow.add_node("output", agents["output"].run)
    workflow.add_node("error_handler", lambda state: {**state, "status": TaskStatus.FAILED})

    workflow.set_entry_point("financial")

    workflow.add_conditional_edges("financial", check_error, {"continue": "research", "error": "error_handler"})
    workflow.add_conditional_edges("research", check_optional_agent_error, {"continue": "macro", "recover": "recover_research"})
    workflow.add_edge("recover_research", "macro")
    workflow.add_conditional_edges("macro", check_optional_agent_error, {"continue": "judge", "recover": "recover_macro"})
    workflow.add_edge("recover_macro", "judge")

    workflow.add_conditional_edges(
        "judge",
        route_after_judge,
        {"simulation": "simulation", "critique": "critique", "skip_critique": "output", "error": "error_handler"},
    )
    workflow.add_conditional_edges(
        "simulation",
        should_critique,
        {"critique": "critique", "skip_critique": "output"},
    )
    workflow.add_conditional_edges(
        "critique",
        check_critique_result,
        {
            "quality_good": quality_report_node_name,
            "needs_improvement": "revision",
            "max_rounds_reached": quality_report_node_name,
        },
    )
    workflow.add_conditional_edges(
        "revision",
        should_revise,
        {"needs_revision": "critique", "no_revision_needed": quality_report_node_name},
    )

    workflow.add_edge(quality_report_node_name, "output")
    workflow.add_edge("output", END)
    workflow.add_edge("error_handler", END)
    return workflow.compile()


class WorkflowRunnerV3:
    def __init__(
        self,
        use_mock: bool = True,
        robust: bool = False,
        event_callback: EventCallback = None,
        model_name: Optional[str] = None,
    ):
        self.workflow = (
            create_robust_workflow_v3(use_mock=use_mock, event_callback=event_callback, model_name=model_name)
            if robust
            else create_workflow_v3(use_mock=use_mock, event_callback=event_callback, model_name=model_name)
        )
        self.use_mock = use_mock
        self.model_name = model_name

    def run(self, state: GraphState, config: dict = None) -> GraphState:
        if self.model_name and not state.get("selected_model_name"):
            state["selected_model_name"] = self.model_name
        return self.workflow.invoke(state, config=config)

    def stream(self, state: GraphState, config: dict = None):
        for step in self.workflow.stream(state, config=config):
            yield step


def run_analysis_v3(
    query: str,
    company_codes: list,
    user_type: str = "investor",
    use_mock: bool = True,
    enable_critique: bool = True,
    enable_simulation: bool = False,
) -> GraphState:
    state = create_initial_state(
        query=query,
        user_type=user_type,
        company_codes=company_codes,
        enable_critique=enable_critique,
        enable_simulation=enable_simulation,
    )
    runner = WorkflowRunnerV3(use_mock=use_mock)
    return runner.run(state)


__all__ = [
    "create_workflow_v3",
    "create_robust_workflow_v3",
    "WorkflowRunnerV3",
    "run_analysis_v3",
    "QUALITY_THRESHOLDS",
    "MAX_CRITIQUE_ROUNDS",
]
