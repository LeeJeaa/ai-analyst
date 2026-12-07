"""
LangGraph 工作流定义
实现Sequential顺序执行工作流
"""
from langgraph.graph import StateGraph, END
from langgraph.checkpoint.memory import MemorySaver

from src.backend.graph.state import GraphState, TaskStatus, create_initial_state
from src.backend.graph.nodes import (
    FinancialAgentNode,
    ResearchAgentNode,
    MacroAgentNode,
    JudgeAgentNode,
    OutputNode
)
from src.backend.graph.edges import (
    should_continue_analysis,
    check_consensus,
    check_error
)


# ==========================================
# Sequential 顺序工作流
# ==========================================

def create_sequential_workflow():
    """
    创建Sequential顺序执行工作流
    
    执行顺序:
    1. FinancialAgent -> 财务分析
    2. ResearchAgent -> 研报分析
    3. MacroAgent -> 宏观分析
    4. JudgeAgent -> 综合裁决
    5. OutputNode -> 生成输出
    """
    # 创建工作流图
    workflow = StateGraph(GraphState)
    
    # 创建节点实例
    financial_agent = FinancialAgentNode()
    research_agent = ResearchAgentNode()
    macro_agent = MacroAgentNode()
    judge_agent = JudgeAgentNode()
    output_node = OutputNode()
    
    # 添加节点
    workflow.add_node("financial", financial_agent.run)
    workflow.add_node("research", research_agent.run)
    workflow.add_node("macro", macro_agent.run)
    workflow.add_node("judge", judge_agent.run)
    workflow.add_node("output", output_node.run)
    workflow.add_node("error_handler", lambda state: {**state, "status": TaskStatus.FAILED})
    
    # 设置入口点
    workflow.set_entry_point("financial")
    
    # 添加边 - 顺序执行
    workflow.add_edge("financial", "research")
    workflow.add_edge("research", "macro")
    workflow.add_edge("macro", "judge")
    workflow.add_edge("judge", "output")
    workflow.add_edge("output", END)
    
    # 添加错误处理边
    workflow.add_conditional_edges(
        "financial",
        check_error,
        {
            "continue": "research",
            "error": "error_handler"
        }
    )
    
    workflow.add_conditional_edges(
        "research",
        check_error,
        {
            "continue": "macro",
            "error": "error_handler"
        }
    )
    
    workflow.add_conditional_edges(
        "macro",
        check_error,
        {
            "continue": "judge",
            "error": "error_handler"
        }
    )
    
    workflow.add_edge("error_handler", END)
    
    # 编译工作流
    return workflow.compile()


# ==========================================
# Conditional 条件路由工作流
# ==========================================

def create_conditional_workflow():
    """
    创建带条件路由的工作流
    
    特点:
    - 根据状态动态决定下一个节点
    - 支持错误处理和重试
    """
    workflow = StateGraph(GraphState)
    
    # 创建节点
    financial_agent = FinancialAgentNode()
    research_agent = ResearchAgentNode()
    macro_agent = MacroAgentNode()
    judge_agent = JudgeAgentNode()
    output_node = OutputNode()
    
    # 添加节点
    workflow.add_node("financial", financial_agent.run)
    workflow.add_node("research", research_agent.run)
    workflow.add_node("macro", macro_agent.run)
    workflow.add_node("judge", judge_agent.run)
    workflow.add_node("output", output_node.run)
    
    # 设置入口点
    workflow.set_entry_point("financial")
    
    # 添加条件边 - 动态路由
    workflow.add_conditional_edges(
        "financial",
        should_continue_analysis,
        {
            "financial": "financial",
            "research": "research",
            "macro": "macro",
            "judge": "judge"
        }
    )
    
    workflow.add_conditional_edges(
        "research",
        should_continue_analysis,
        {
            "financial": "financial",
            "research": "research",
            "macro": "macro",
            "judge": "judge"
        }
    )
    
    workflow.add_conditional_edges(
        "macro",
        should_continue_analysis,
        {
            "financial": "financial",
            "research": "research",
            "macro": "macro",
            "judge": "judge"
        }
    )
    
    workflow.add_edge("judge", "output")
    workflow.add_edge("output", END)
    
    return workflow.compile()


# ==========================================
# 带记忆的工作流
# ==========================================

def create_memory_workflow():
    """
    创建带记忆功能的工作流
    
    特点:
    - 支持多轮对话
    - 可以访问历史状态
    """
    workflow = StateGraph(GraphState)
    
    # 创建节点
    financial_agent = FinancialAgentNode()
    research_agent = ResearchAgentNode()
    macro_agent = MacroAgentNode()
    judge_agent = JudgeAgentNode()
    output_node = OutputNode()
    
    # 添加节点
    workflow.add_node("financial", financial_agent.run)
    workflow.add_node("research", research_agent.run)
    workflow.add_node("macro", macro_agent.run)
    workflow.add_node("judge", judge_agent.run)
    workflow.add_node("output", output_node.run)
    
    # 设置入口点
    workflow.set_entry_point("financial")
    
    # 添加边
    workflow.add_edge("financial", "research")
    workflow.add_edge("research", "macro")
    workflow.add_edge("macro", "judge")
    workflow.add_edge("judge", "output")
    workflow.add_edge("output", END)
    
    # 添加记忆功能
    memory = MemorySaver()
    
    return workflow.compile(checkpointer=memory)


# ==========================================
# 工作流运行器
# ==========================================

class WorkflowRunner:
    """工作流运行器"""
    
    def __init__(self, workflow_type: str = "sequential"):
        """
        初始化工作流运行器
        
        Args:
            workflow_type: 工作流类型 ("sequential" | "conditional" | "memory")
        """
        if workflow_type == "sequential":
            self.workflow = create_sequential_workflow()
        elif workflow_type == "conditional":
            self.workflow = create_conditional_workflow()
        elif workflow_type == "memory":
            self.workflow = create_memory_workflow()
        else:
            raise ValueError(f"Unknown workflow type: {workflow_type}")
        
        self.workflow_type = workflow_type
    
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
        print(f"Starting {self.workflow_type} workflow")
        print(f"{'='*60}\n")
        
        # 运行工作流
        result = self.workflow.invoke(state, config=config)
        
        print(f"\n{'='*60}")
        print(f"Workflow completed")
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

def run_analysis(
    query: str,
    company_codes: list,
    user_type: str = "investor",
    workflow_type: str = "sequential"
) -> GraphState:
    """
    便捷函数：运行分析
    
    Args:
        query: 用户查询
        company_codes: 企业代码列表
        user_type: 用户类型
        workflow_type: 工作流类型
    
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
    runner = WorkflowRunner(workflow_type=workflow_type)
    
    # 运行工作流
    result = runner.run(state)
    
    return result


# 导出
__all__ = [
    "create_sequential_workflow",
    "create_conditional_workflow",
    "create_memory_workflow",
    "WorkflowRunner",
    "run_analysis"
]
