"""
LangGraph 工作流 V2
集成三个子Agent和主控判官Agent
"""
from langgraph.graph import StateGraph, END
from langgraph.checkpoint.memory import MemorySaver

from src.backend.graph.state import GraphState, TaskStatus, create_initial_state
from src.backend.graph.nodes import OutputNode

# 导入新的Agent
from src.backend.agents.financial_agent import FinancialAgent
from src.backend.agents.research_agent import ResearchAgent
from src.backend.agents.macro_agent import MacroAgent
from src.backend.agents.judge_agent import JudgeAgent


# ==========================================
# 创建Agent实例
# ==========================================

def create_agents(use_mock: bool = True):
    """创建所有Agent实例"""
    return {
        "financial": FinancialAgent(use_mock=use_mock),
        "research": ResearchAgent(use_mock=use_mock),
        "macro": MacroAgent(use_mock=use_mock),
        "judge": JudgeAgent(),
        "output": OutputNode()
    }


# ==========================================
# Multi-Agent 工作流
# ==========================================

def create_multi_agent_workflow(use_mock: bool = True):
    """
    创建Multi-Agent协作工作流
    
    执行顺序:
    1. FinancialAgent -> 财务分析
    2. ResearchAgent -> 研报分析
    3. MacroAgent -> 宏观分析
    4. JudgeAgent -> 综合裁决
    5. OutputNode -> 生成输出
    """
    workflow = StateGraph(GraphState)
    
    # 创建Agent实例
    agents = create_agents(use_mock=use_mock)
    
    # 添加节点 - 使用Agent的run方法
    workflow.add_node("financial", agents["financial"].run)
    workflow.add_node("research", agents["research"].run)
    workflow.add_node("macro", agents["macro"].run)
    workflow.add_node("judge", agents["judge"].run)
    workflow.add_node("output", agents["output"].run)
    
    # 设置入口点
    workflow.set_entry_point("financial")
    
    # 添加边 - 顺序执行
    workflow.add_edge("financial", "research")
    workflow.add_edge("research", "macro")
    workflow.add_edge("macro", "judge")
    workflow.add_edge("judge", "output")
    workflow.add_edge("output", END)
    
    return workflow.compile()


# ==========================================
# 带错误处理的工作流
# ==========================================

def create_robust_workflow(use_mock: bool = True):
    """
    创建带错误处理的健壮工作流
    """
    workflow = StateGraph(GraphState)
    
    agents = create_agents(use_mock=use_mock)
    
    # 添加节点
    workflow.add_node("financial", agents["financial"].run)
    workflow.add_node("research", agents["research"].run)
    workflow.add_node("macro", agents["macro"].run)
    workflow.add_node("judge", agents["judge"].run)
    workflow.add_node("output", agents["output"].run)
    workflow.add_node("error_handler", lambda state: {**state, "status": TaskStatus.FAILED})
    
    # 设置入口点
    workflow.set_entry_point("financial")
    
    # 添加条件边 - 错误检查
    def check_error(state: GraphState) -> str:
        """检查是否有错误"""
        if state.get("error"):
            return "error"
        return "continue"
    
    # 每个Agent后检查错误
    workflow.add_conditional_edges(
        "financial",
        check_error,
        {"continue": "research", "error": "error_handler"}
    )
    
    workflow.add_conditional_edges(
        "research",
        check_error,
        {"continue": "macro", "error": "error_handler"}
    )
    
    workflow.add_conditional_edges(
        "macro",
        check_error,
        {"continue": "judge", "error": "error_handler"}
    )
    
    workflow.add_conditional_edges(
        "judge",
        check_error,
        {"continue": "output", "error": "error_handler"}
    )
    
    workflow.add_edge("output", END)
    workflow.add_edge("error_handler", END)
    
    return workflow.compile()


# ==========================================
# 工作流运行器 V2
# ==========================================

class MultiAgentWorkflowRunner:
    """Multi-Agent工作流运行器"""
    
    def __init__(self, use_mock: bool = True, robust: bool = False):
        """
        初始化工作流运行器
        
        Args:
            use_mock: 是否使用Mock数据
            robust: 是否使用带错误处理的工作流
        """
        if robust:
            self.workflow = create_robust_workflow(use_mock=use_mock)
        else:
            self.workflow = create_multi_agent_workflow(use_mock=use_mock)
        
        self.use_mock = use_mock
    
    def run(self, state: GraphState, config: dict = None) -> GraphState:
        """
        运行工作流
        
        Args:
            state: 初始状态
            config: 运行配置
        
        Returns:
            最终状态
        """
        print(f"\n{'='*60}")
        print("Starting Multi-Agent Workflow")
        print(f"{'='*60}\n")
        
        # 运行工作流
        result = self.workflow.invoke(state, config=config)
        
        print(f"\n{'='*60}")
        print("Workflow completed")
        print(f"{'='*60}\n")
        
        return result
    
    def stream(self, state: GraphState, config: dict = None):
        """
        流式运行工作流
        
        Args:
            state: 初始状态
            config: 运行配置
        
        Yields:
            每个步骤的状态
        """
        for step in self.workflow.stream(state, config=config):
            yield step


# ==========================================
# 便捷函数
# ==========================================

def run_multi_agent_analysis(
    query: str,
    company_codes: list,
    user_type: str = "investor",
    use_mock: bool = True
) -> GraphState:
    """
    便捷函数：运行Multi-Agent分析
    
    Args:
        query: 用户查询
        company_codes: 企业代码列表
        user_type: 用户类型
        use_mock: 是否使用Mock数据
    
    Returns:
        分析结果状态
    """
    # 创建初始状态
    state = create_initial_state(
        query=query,
        user_type=user_type,
        company_codes=company_codes
    )
    
    # 创建工作流运行器
    runner = MultiAgentWorkflowRunner(use_mock=use_mock)
    
    # 运行工作流
    result = runner.run(state)
    
    return result


# 导出
__all__ = [
    "create_multi_agent_workflow",
    "create_robust_workflow",
    "MultiAgentWorkflowRunner",
    "run_multi_agent_analysis"
]
