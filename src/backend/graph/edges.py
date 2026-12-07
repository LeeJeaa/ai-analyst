"""
LangGraph 边逻辑定义
定义节点之间的流转条件和路由逻辑
"""
from typing import Literal
from src.backend.graph.state import GraphState, TaskStatus


# ==========================================
# 条件边函数
# ==========================================

def should_continue_analysis(state: GraphState) -> Literal["financial", "research", "macro", "judge"]:
    """
    决定下一个分析的Agent
    根据当前状态决定分析流程
    """
    # 检查各Agent的分析状态
    has_financial = state.get("financial_analysis") is not None
    has_research = state.get("research_analysis") is not None
    has_macro = state.get("macro_analysis") is not None
    
    # 按顺序执行：财务 -> 研报 -> 宏观 -> 裁决
    if not has_financial:
        return "financial"
    elif not has_research:
        return "research"
    elif not has_macro:
        return "macro"
    else:
        return "judge"


def check_consensus(state: GraphState) -> Literal["critique", "output", "retry"]:
    """
    检查是否达成共识
    决定是进入质询阶段还是直接输出
    """
    consensus_reached = state.get("consensus_reached", False)
    critique_enabled = state.get("critique_enabled", True)
    needs_revision = state.get("needs_revision", False)
    retry_count = state.get("retry_count", 0)
    
    # 如果需要修正且重试次数未超过限制
    if needs_revision and retry_count < 3:
        return "retry"
    
    # 如果启用了质询且尚未进行质询
    if critique_enabled and state.get("critique_rounds", 0) == 0:
        return "critique"
    
    # 直接输出
    return "output"


def check_critique_result(state: GraphState) -> Literal["revise", "output"]:
    """
    检查质询结果
    决定是否需要修正或直接输出
    """
    critique_findings = state.get("critique_findings", [])
    
    # 检查是否有严重问题
    has_severe_issues = any(
        finding.get("severity") == "high" and not finding.get("resolved", False)
        for finding in critique_findings
    )
    
    if has_severe_issues:
        state["needs_revision"] = True
        return "revise"
    
    return "output"


def check_error(state: GraphState) -> Literal["continue", "error"]:
    """
    检查是否有错误
    """
    if state.get("error") is not None:
        return "error"
    return "continue"


# ==========================================
# 路由决策函数
# ==========================================

def route_by_user_type(state: GraphState) -> Literal["detailed", "summary", "risk_focus"]:
    """
    根据用户类型路由到不同的处理流程
    """
    user_type = state.get("user_type", "investor")
    
    if user_type == "investor":
        return "detailed"      # 投资者需要详细分析
    elif user_type == "manager":
        return "summary"       # 管理者需要摘要
    elif user_type == "regulator":
        return "risk_focus"    # 监管者关注风险
    else:
        return "detailed"


def route_by_query_type(state: GraphState) -> Literal["single_company", "comparison", "industry"]:
    """
    根据查询类型路由
    """
    query = state.get("query", "").lower()
    company_codes = state.get("company_codes", [])
    
    # 多家企业对比
    if len(company_codes) > 1 or "对比" in query or "比较" in query:
        return "comparison"
    
    # 行业分析
    if "行业" in query or "市场" in query:
        return "industry"
    
    # 单家企业分析
    return "single_company"


# ==========================================
# 工作流控制函数
# ==========================================

def should_run_simulation(state: GraphState) -> Literal["simulate", "skip"]:
    """
    决定是否运行仿真
    """
    simulation_enabled = state.get("simulation_enabled", False)
    
    if simulation_enabled and state.get("simulation_params") is not None:
        return "simulate"
    
    return "skip"


def should_retry(state: GraphState) -> Literal["retry", "giveup"]:
    """
    决定是否重试
    """
    retry_count = state.get("retry_count", 0)
    max_retries = 3
    
    if retry_count < max_retries:
        state["retry_count"] = retry_count + 1
        return "retry"
    
    return "giveup"


# ==========================================
# 并行执行控制
# ==========================================

def parallel_analysis_router(state: GraphState) -> list:
    """
    并行分析路由器
    返回需要并行执行的Agent列表
    """
    agents_to_run = []
    
    if state.get("financial_analysis") is None:
        agents_to_run.append("financial")
    
    if state.get("research_analysis") is None:
        agents_to_run.append("research")
    
    if state.get("macro_analysis") is None:
        agents_to_run.append("macro")
    
    return agents_to_run


def aggregate_parallel_results(state: GraphState) -> GraphState:
    """
    聚合并行分析结果
    """
    # 检查所有并行分析是否完成
    has_financial = state.get("financial_analysis") is not None
    has_research = state.get("research_analysis") is not None
    has_macro = state.get("macro_analysis") is not None
    
    if has_financial and has_research and has_macro:
        print("[Edge] 所有并行分析完成，准备进入裁决阶段")
    
    return state
