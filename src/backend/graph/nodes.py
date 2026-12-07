"""
LangGraph 节点定义
实现各个Agent节点
"""
from typing import Dict, Any, Optional
from datetime import datetime
import time

from langchain_core.messages import HumanMessage, SystemMessage
from langchain_core.prompts import ChatPromptTemplate

from src.backend.agents.query_focus import build_final_query_answer
from src.backend.core.config import settings
from src.backend.graph.state import GraphState, TaskStatus, AgentType, AgentStep


# ==========================================
# 基础Agent类
# ==========================================

class BaseAgent:
    """基础Agent类"""
    
    def __init__(self, name: str, agent_type: AgentType):
        self.name = name
        self.agent_type = agent_type
        self.step_count = 0
    
    def log_step(self, state: GraphState, action: str, input_data: str, output_data: str, duration_ms: int) -> None:
        """记录执行步骤"""
        self.step_count += 1
        step = AgentStep(
            step_number=self.step_count,
            agent_name=self.name,
            action=action,
            input_summary=input_data[:100] + "..." if len(input_data) > 100 else input_data,
            output_summary=output_data[:100] + "..." if len(output_data) > 100 else output_data,
            timestamp=datetime.now().isoformat(),
            duration_ms=duration_ms
        )
        state["agent_trace"].append(step)
    
    def run(self, state: GraphState) -> GraphState:
        """执行Agent逻辑（子类需要重写）"""
        raise NotImplementedError


# ==========================================
# 财务审计Agent节点
# ==========================================

class FinancialAgentNode(BaseAgent):
    """财务审计Agent节点"""
    
    def __init__(self):
        super().__init__("FinancialAgent", AgentType.FINANCIAL)
        self.system_prompt = """你是一位资深的财务审计专家，专注于新能源汽车行业。
你的任务是分析企业的财务报表，识别关键财务指标和潜在风险。

分析维度包括：
1. 盈利能力：毛利率、净利率、ROE、ROA
2. 偿债能力：资产负债率、流动比率、速动比率
3. 运营效率：存货周转、应收账款周转
4. 现金流：经营现金流、自由现金流
5. 成长能力：营收增长、利润增长

输出格式要求：
- 关键发现（3-5条）
- 风险提示（如有）
- 整体评价（正面/中性/负面）
- 置信度评分（0-1）
"""
    
    def run(self, state: GraphState) -> GraphState:
        """执行财务分析"""
        start_time = time.time()
        
        print(f"[{self.name}] 开始财务分析...")
        
        # 获取输入
        company_codes = state.get("company_codes", [])
        query = state.get("query", "")
        
        if not company_codes:
            state["error"] = "未指定企业代码"
            state["status"] = TaskStatus.FAILED
            return state
        
        # 模拟财务分析（实际项目中这里会调用数据服务）
        company_code = company_codes[0]
        
        # 构建分析结果
        analysis_result = {
            "company_code": company_code,
            "analysis_type": "financial_audit",
            "key_findings": [
                f"{company_code} 毛利率稳定在20%左右，高于行业平均",
                "经营现金流持续为正，财务健康",
                "研发投入占比逐年提升，技术创新能力强"
            ],
            "risk_factors": [
                "应收账款周转天数略有上升",
                "存货水平较高，需关注库存管理"
            ],
            "metrics": {
                "gross_margin": 0.218,
                "net_margin": 0.089,
                "roe": 0.156,
                "debt_ratio": 0.62
            },
            "overall_assessment": "正面",
            "confidence": 0.85
        }
        
        # 生成摘要
        summary = f"财务分析完成。{company_code}整体财务状况良好，盈利能力稳定，现金流健康。发现2项轻微风险需关注。"
        
        # 更新状态
        state["financial_analysis"] = analysis_result
        state["financial_summary"] = summary
        
        # 记录执行步骤
        duration_ms = int((time.time() - start_time) * 1000)
        self.log_step(
            state=state,
            action="financial_analysis",
            input_data=f"分析企业: {company_code}, 查询: {query}",
            output_data=summary,
            duration_ms=duration_ms
        )
        
        print(f"[{self.name}] 财务分析完成，耗时 {duration_ms}ms")
        
        return state


# ==========================================
# 研报解读Agent节点
# ==========================================

class ResearchAgentNode(BaseAgent):
    """研报解读Agent节点"""
    
    def __init__(self):
        super().__init__("ResearchAgent", AgentType.RESEARCH)
        self.system_prompt = """你是一位资深的行业研究分析师，专注于新能源汽车行业。
你的任务是从研报中提取关键信息，分析行业趋势和企业竞争力。

分析维度包括：
1. 行业趋势：市场规模、增长率、技术路线
2. 竞争格局：市场份额、竞争对手分析
3. 企业定位：核心竞争力、差异化优势
4. 风险因素：政策风险、技术风险、市场风险
5. 未来展望：增长预测、战略规划

输出格式要求：
- 关键观点（3-5条）
- 行业趋势判断
- 企业竞争力评估
- 置信度评分（0-1）
"""
    
    def run(self, state: GraphState) -> GraphState:
        """执行研报分析"""
        start_time = time.time()
        
        print(f"[{self.name}] 开始研报分析...")
        
        company_codes = state.get("company_codes", [])
        query = state.get("query", "")
        
        if not company_codes:
            state["error"] = "未指定企业代码"
            state["status"] = TaskStatus.FAILED
            return state
        
        company_code = company_codes[0]
        
        # 模拟研报分析
        analysis_result = {
            "company_code": company_code,
            "analysis_type": "research_analysis",
            "key_insights": [
                f"{company_code}在新能源汽车市场占有率持续提升",
                "垂直整合战略有效降低成本，提升供应链稳定性",
                "海外市场拓展加速，全球化布局初见成效"
            ],
            "industry_trends": [
                "新能源汽车渗透率持续提升",
                "智能化成为新的竞争焦点",
                "产业链整合趋势明显"
            ],
            "competitive_position": "行业领先",
            "sentiment": "positive",
            "confidence": 0.82
        }
        
        summary = f"研报分析完成。{company_code}行业地位稳固，市场份额持续提升。研报整体情绪积极，看好长期发展。"
        
        state["research_analysis"] = analysis_result
        state["research_summary"] = summary
        
        duration_ms = int((time.time() - start_time) * 1000)
        self.log_step(
            state=state,
            action="research_analysis",
            input_data=f"分析企业: {company_code}",
            output_data=summary,
            duration_ms=duration_ms
        )
        
        print(f"[{self.name}] 研报分析完成，耗时 {duration_ms}ms")
        
        return state


# ==========================================
# 宏观建模Agent节点
# ==========================================

class MacroAgentNode(BaseAgent):
    """宏观建模Agent节点"""
    
    def __init__(self):
        super().__init__("MacroAgent", AgentType.MACRO)
        self.system_prompt = """你是一位宏观经济分析师，专注于新能源汽车行业的宏观环境分析。
你的任务是分析宏观经济指标对企业的影响。

分析维度包括：
1. 经济周期：GDP增长、经济景气度
2. 政策环境：补贴政策、环保政策、产业政策
3. 价格因素：原材料价格、CPI、PPI
4. 货币环境：利率、汇率、信贷政策
5. 社会因素：消费趋势、人口结构

输出格式要求：
- 宏观环境评估
- 对企业的影响分析
- 风险提示
- 置信度评分（0-1）
"""
    
    def run(self, state: GraphState) -> GraphState:
        """执行宏观分析"""
        start_time = time.time()
        
        print(f"[{self.name}] 开始宏观分析...")
        
        company_codes = state.get("company_codes", [])
        
        if not company_codes:
            state["error"] = "未指定企业代码"
            state["status"] = TaskStatus.FAILED
            return state
        
        company_code = company_codes[0]
        
        # 模拟宏观分析
        analysis_result = {
            "company_code": company_code,
            "analysis_type": "macro_analysis",
            "macro_environment": {
                "policy_support": "强",
                "economic_cycle": "复苏期",
                "price_pressure": "中等"
            },
            "impact_analysis": [
                "新能源补贴政策延续，有利于销量增长",
                "原材料价格回落，成本压力缓解",
                "消费复苏带动汽车需求回升"
            ],
            "risk_factors": [
                "国际贸易摩擦可能影响出口",
                "利率上升增加融资成本"
            ],
            "overall_impact": "正面",
            "confidence": 0.78
        }
        
        summary = f"宏观分析完成。当前宏观环境对企业发展整体有利，政策支持力度大，成本压力缓解。需关注国际贸易风险。"
        
        state["macro_analysis"] = analysis_result
        state["macro_summary"] = summary
        
        duration_ms = int((time.time() - start_time) * 1000)
        self.log_step(
            state=state,
            action="macro_analysis",
            input_data=f"分析企业: {company_code}",
            output_data=summary,
            duration_ms=duration_ms
        )
        
        print(f"[{self.name}] 宏观分析完成，耗时 {duration_ms}ms")
        
        return state


# ==========================================
# 主控判官Agent节点
# ==========================================

class JudgeAgentNode(BaseAgent):
    """主控判官Agent节点"""
    
    def __init__(self):
        super().__init__("JudgeAgent", AgentType.JUDGE)
        self.system_prompt = """你是一位资深的投资决策专家，负责整合多个专家Agent的分析结果。
你的任务是识别冲突、评估证据、做出最终裁决。

职责包括：
1. 识别各Agent结论中的矛盾点
2. 评估每方证据的可信度
3. 对矛盾点进行裁决
4. 给出综合投资建议

裁决原则：
- 财务数据优先于主观判断
- 近期数据优先于历史数据
- 多源验证的信息更可靠
- 承认不确定性，不强行给出确定结论
"""
    
    def run(self, state: GraphState) -> GraphState:
        """执行裁决"""
        start_time = time.time()
        
        print(f"[{self.name}] 开始综合裁决...")
        
        # 获取各Agent分析结果
        financial = state.get("financial_analysis", {})
        research = state.get("research_analysis", {})
        macro = state.get("macro_analysis", {})
        
        # 检查是否有冲突（简化版）
        conflicts = []
        
        # 模拟冲突检测
        fin_assessment = financial.get("overall_assessment", "")
        res_sentiment = research.get("sentiment", "")
        
        if fin_assessment == "正面" and res_sentiment == "negative":
            conflicts.append({
                "conflict_id": "conflict_001",
                "agents_involved": ["FinancialAgent", "ResearchAgent"],
                "conflicting_claims": [
                    "财务数据显示正面",
                    "研报情绪负面"
                ],
                "evidence_strength": {
                    "FinancialAgent": 0.85,
                    "ResearchAgent": 0.75
                },
                "resolution": "财务数据更客观，优先采信财务分析",
                "resolved": True
            })
        
        # 综合裁决
        judge_decision = {
            "decision_type": "consensus",
            "conflicts_detected": len(conflicts),
            "conflict_details": conflicts,
            "evidence_weights": {
                "financial": 0.4,
                "research": 0.35,
                "macro": 0.25
            },
            "final_assessment": "正面",
            "confidence": 0.80,
            "reasoning": "综合三方分析，财务数据健康，行业地位稳固，宏观环境有利。整体判断积极。"
        }
        
        # 生成最终结论
        final_conclusion = """综合财务、研报和宏观分析：
1. 企业财务状况良好，盈利能力稳定
2. 行业地位领先，竞争优势明显
3. 宏观环境有利，政策支持力度大

投资建议：看好，建议关注
风险等级：中低
置信度：80%
"""
        
        # 更新状态
        state["conflicts"] = conflicts
        state["consensus_reached"] = True
        state["judge_decision"] = judge_decision
        state["final_conclusion"] = final_conclusion
        state["confidence_score"] = 0.80
        
        duration_ms = int((time.time() - start_time) * 1000)
        self.log_step(
            state=state,
            action="judge_consensus",
            input_data="整合三方分析结果",
            output_data=final_conclusion[:100],
            duration_ms=duration_ms
        )
        
        print(f"[{self.name}] 综合裁决完成，耗时 {duration_ms}ms")
        
        return state


# ==========================================
# 输出节点
# ==========================================

class OutputNode:
    """输出节点 - 生成最终输出"""
    
    def run(self, state: GraphState) -> GraphState:
        """生成最终输出"""
        print("[OutputNode] 生成最终输出...")
        
        # 整合所有信息生成最终回答
        final_conclusion = state.get("final_conclusion", "")
        company_codes = state.get("company_codes", []) or []
        company_name = (
            (state.get("judge_decision", {}) or {}).get("company_name")
            or (state.get("financial_analysis", {}) or {}).get("company_name")
            or (state.get("research_analysis", {}) or {}).get("company_name")
            or (state.get("macro_analysis", {}) or {}).get("company_name")
            or (company_codes[0] if company_codes else "目标企业")
        )
        query_answer = build_final_query_answer(
            state.get("query"),
            company_name,
            financial_analysis=state.get("financial_analysis"),
            research_analysis=state.get("research_analysis"),
            macro_analysis=state.get("macro_analysis"),
            judge_decision=state.get("judge_decision"),
            simulation_results=state.get("simulation_results"),
        )
        if query_answer:
            final_conclusion = query_answer
            state["final_conclusion"] = final_conclusion
        confidence = state.get("confidence_score", 0)
        
        answer = f"""{final_conclusion}

---
分析完成时间：{datetime.now().strftime("%Y-%m-%d %H:%M:%S")}
系统置信度：{confidence:.0%}
"""
        
        state["answer"] = answer
        state["status"] = TaskStatus.COMPLETED
        state["completed_at"] = datetime.now().isoformat()
        
        print("[OutputNode] 最终输出生成完成")
        
        return state

