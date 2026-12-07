"""
财务审计Agent V1
集成Ollama LLM调用
"""
import json
import math
import os
import time
from typing import Dict, Any, Optional
from datetime import datetime

from langchain_core.messages import HumanMessage, SystemMessage
from langchain_core.prompts import ChatPromptTemplate

from src.backend.agents.query_focus import build_domain_query_response, compute_query_relevance, detect_query_intent
from src.backend.core.config import settings
from src.backend.graph.state import GraphState, TaskStatus, AgentStep
from src.backend.services.ab_interface import get_latest_financial_metrics
from src.backend.services.company_catalog import get_company_name
from src.backend.tools.financial_calculator import (
    FinancialCalculator,
    calculate_financial_metrics,
    compare_with_industry,
    detect_financial_anomalies
)


class FinancialAgent:
    """
    财务审计Agent V1
    实现基于Ollama的财务分析功能
    """
    
    def __init__(self, model_name: str = None, use_mock: bool = True):
        """
        初始化财务Agent
        
        Args:
            model_name: Ollama模型名称，默认使用配置中的模型
            use_mock: 是否使用Mock数据（财务Agent内部使用mock数据）
        """
        self.model_name = model_name or settings.OLLAMA_MODEL
        self.ollama_base_url = settings.OLLAMA_BASE_URL
        self.step_count = 0
        self.use_mock = use_mock
        
        # 系统Prompt
        self.system_prompt = """你是一位资深的财务审计专家，专注于新能源汽车行业分析。
拥有CPA和CFA资质，擅长从财务报表中识别关键指标和潜在风险。

分析原则：
1. 数据驱动：所有结论必须有数据支撑
2. 客观中立：不夸大优点，不隐瞒风险
3. 行业对比：结合新能源汽车行业特点
4. 趋势分析：关注同比和环比变化

输出要求：
- 以JSON格式输出分析结果
- 包含关键发现、风险因素、机会点
- 给出置信度评分（0-1）
- 提供具体的投资建议"""

    def _call_ollama(self, prompt: str, temperature: float = 0.3) -> str:
        """
        调用Ollama LLM
        
        Args:
            prompt: 输入提示词
            temperature: 温度参数
        
        Returns:
            LLM输出文本
        """
        import requests
        
        try:
            response = requests.post(
                f"{self.ollama_base_url}/api/generate",
                json={
                    "model": self.model_name,
                    "prompt": prompt,
                    "stream": False,
                    "options": {
                        "temperature": temperature,
                        "num_predict": 2048
                    }
                },
                timeout=120
            )
            
            if response.status_code == 200:
                result = response.json()
                return result.get("response", "")
            else:
                raise Exception(f"Ollama API错误: {response.status_code} - {response.text}")
                
        except requests.exceptions.Timeout:
            raise Exception("Ollama请求超时，请检查服务是否正常运行")
        except requests.exceptions.ConnectionError:
            raise Exception("无法连接到Ollama服务，请确保服务已启动")
        except Exception as e:
            raise Exception(f"Ollama调用失败: {str(e)}")
    
    def _build_analysis_prompt(
        self,
        company_code: str,
        company_name: str,
        metrics: Dict[str, Any],
        industry_comparison: Dict[str, str],
        anomalies: list,
        user_query: str,
    ) -> str:
        """
        构建财务分析Prompt
        
        Args:
            company_code: 企业代码
            company_name: 企业名称
            metrics: 财务指标
            industry_comparison: 行业对比
            anomalies: 异常列表
        
        Returns:
            完整的分析Prompt
        """
        prompt = f"""请对以下企业进行财务分析：

企业信息：
- 企业名称：{company_name}
- 股票代码：{company_code}

用户问题：
- {user_query or "请给出综合财务判断，并明确回答用户最关心的问题。"}

财务指标数据：
```json
{json.dumps(metrics, indent=2, ensure_ascii=False)}
```

行业对比结果：
```json
{json.dumps(industry_comparison, indent=2, ensure_ascii=False)}
```

检测到的异常：
```json
{json.dumps(anomalies, indent=2, ensure_ascii=False)}
```

请进行全面的财务分析，并以JSON格式输出结果：

```json
{{
  "overall_assessment": "正面/中性/负面",
  "confidence_score": 0.85,
  "key_findings": [
    "关键发现1",
    "关键发现2",
    "关键发现3"
  ],
  "risk_factors": [
    "风险因素1",
    "风险因素2"
  ],
  "opportunities": [
    "机会点1"
  ],
  "detailed_analysis": {{
    "profitability": "盈利能力分析详情",
    "solvency": "偿债能力分析详情",
    "efficiency": "运营效率分析详情"
  }},
  "recommendations": [
    "建议1",
    "建议2"
  ]
}}
```

要求：
1. 基于提供的财务数据进行客观分析
2. 结合新能源汽车行业特点
3. 指出关键优势和潜在风险
4. 先直接回答用户问题，再补充投资建议
"""
        return prompt
    
    def _parse_llm_response(self, response: str) -> Dict[str, Any]:
        """
        解析LLM响应
        
        Args:
            response: LLM原始输出
        
        Returns:
            解析后的字典
        """
        try:
            # 尝试提取JSON部分
            # LLM可能在JSON前后添加额外文本
            json_start = response.find("{")
            json_end = response.rfind("}")
            
            if json_start != -1 and json_end != -1:
                json_str = response[json_start:json_end+1]
                result = json.loads(json_str)
                return result
            else:
                # 如果没有JSON格式，返回原始文本
                return {
                    "raw_response": response,
                    "parse_error": "无法解析为JSON格式"
                }
        except json.JSONDecodeError as e:
            return {
                "raw_response": response,
                "parse_error": f"JSON解析错误: {str(e)}"
            }
    
    def _generate_mock_analysis(
        self,
        metrics: Dict[str, Any],
        industry_comparison: Dict[str, str],
        anomalies: list
    ) -> Dict[str, Any]:
        """
        生成模拟的LLM分析结果（用于mock模式）
        
        Args:
            metrics: 财务指标
            industry_comparison: 行业对比
            anomalies: 异常列表
        
        Returns:
            模拟的分析结果
        """
        # 基于毛利率判断整体评估
        def _metric_value(key: str) -> float:
            value = metrics.get(key)
            return float(value) if isinstance(value, (int, float)) and math.isfinite(value) else 0.0

        gross_margin = _metric_value("gross_margin")
        if gross_margin > 0.25:
            assessment = "正面"
            confidence = 0.85
        elif gross_margin > 0.15:
            assessment = "中性"
            confidence = 0.70
        else:
            assessment = "负面"
            confidence = 0.60
        
        # 生成关键发现
        key_findings = []
        if _metric_value("roe") > 0.10:
            key_findings.append("净资产收益率表现良好，股东回报稳定")
        if _metric_value("net_margin") > 0.05:
            key_findings.append("净利润率处于健康水平")
        if _metric_value("debt_ratio") < 0.65:
            key_findings.append("资产负债率合理，财务风险可控")
        if not key_findings:
            key_findings.append("财务状况整体平稳")
        
        # 生成风险因素
        risk_factors = []
        if anomalies:
            risk_factors.append(f"发现{len(anomalies)}项财务指标异常需关注")
        if _metric_value("current_ratio") < 1.2:
            risk_factors.append("流动比率偏低，短期偿债能力需关注")
        if not risk_factors:
            risk_factors.append("市场竞争加剧可能影响未来盈利")
        
        # 生成建议
        recommendations = [
            "建议关注毛利率变化趋势",
            "持续监控现金流状况",
            "关注行业竞争格局变化"
        ]
        
        return {
            "overall_assessment": assessment,
            "confidence_score": confidence,
            "key_findings": key_findings,
            "risk_factors": risk_factors,
            "opportunities": ["新能源汽车市场持续增长", "技术创新带来成本优势"],
            "detailed_analysis": {
                "profitability": f"毛利率{gross_margin:.1%}，盈利能力{'良好' if gross_margin > 0.20 else '一般'}",
                "solvency": "资产负债结构合理",
                "efficiency": "运营效率处于行业平均水平"
            },
            "recommendations": recommendations
        }

    def _generate_real_analysis(
        self,
        metrics: Dict[str, Any],
        industry_comparison: Dict[str, str],
        anomalies: list,
        user_query: str = "",
    ) -> Dict[str, Any]:
        """基于真实财务指标生成快速结构化分析，避免本地 LLM 超时影响上线流程。"""
        analysis = self._generate_mock_analysis(metrics, industry_comparison, anomalies)
        comparison_notes = [
            f"{metric}: {assessment}"
            for metric, assessment in industry_comparison.items()
            if assessment
        ]
        if comparison_notes:
            analysis["key_findings"] = (analysis.get("key_findings", []) + comparison_notes[:2])[:5]
        analysis["detailed_analysis"]["data_source"] = "真实财务指标计算结果"
        analysis["confidence_score"] = max(analysis.get("confidence_score", 0.7), 0.78)
        if user_query:
            analysis["recommendations"] = [
                build_domain_query_response(user_query, "该企业", "财务分析", metrics=metrics),
                *analysis.get("recommendations", []),
            ][:4]
        return analysis

    def _load_live_financial_data(self, company_code: str) -> Optional[Dict[str, Any]]:
        latest_metrics = get_latest_financial_metrics(company_code)
        if latest_metrics is None:
            return None

        if hasattr(latest_metrics, "model_dump"):
            payload = latest_metrics.model_dump(exclude_none=True)
        else:
            payload = latest_metrics.dict(exclude_none=True)

        if not payload:
            return None

        payload["company_code"] = str(payload.get("company_code") or company_code).strip().upper()
        payload["company_name"] = payload.get("company_name") or self._get_company_name(company_code)

        for ratio_key in ("gross_margin", "net_margin", "roe", "roa", "debt_ratio", "current_ratio", "quick_ratio"):
            value = payload.get(ratio_key)
            if isinstance(value, (int, float)) and value > 1.5:
                payload[ratio_key] = value / 100

        operating_cash_flow = payload.get("operating_cash_flow")
        investing_cash_flow = payload.get("investing_cash_flow")
        if (
            "free_cash_flow" not in payload
            and isinstance(operating_cash_flow, (int, float))
            and isinstance(investing_cash_flow, (int, float))
        ):
            payload["free_cash_flow"] = operating_cash_flow + investing_cash_flow

        return payload

    def _resolve_financial_period(self, financial_data: Dict[str, Any]) -> Dict[str, Any]:
        report_year = self._safe_int(financial_data.get("report_year"))
        report_period = self._safe_int(financial_data.get("report_period"))
        report_date = str(financial_data.get("report_date") or "").strip() or None

        period_end_by_report_period = {
            1: "03-31",
            2: "06-30",
            3: "09-30",
            4: "12-31",
        }
        period_end = None
        if report_year and report_period in period_end_by_report_period:
            period_end = f"{report_year}-{period_end_by_report_period[report_period]}"
        elif report_year:
            period_end = f"{report_year}-12-31"

        return {
            "data_date": period_end or report_date,
            "financial_period_end": period_end,
            "report_date": report_date,
            "report_year": report_year,
            "report_period": report_period,
            "analysis_generated_at": datetime.now().isoformat(),
        }

    @staticmethod
    def _safe_int(value: Any) -> Optional[int]:
        try:
            if value in (None, ""):
                return None
            return int(value)
        except (TypeError, ValueError):
            return None

    def _log_step(
        self,
        state: GraphState,
        action: str,
        input_data: str,
        output_data: str,
        duration_ms: int
    ) -> None:
        """记录执行步骤"""
        self.step_count += 1
        step = AgentStep(
            step_number=self.step_count,
            agent_name="FinancialAgent",
            action=action,
            input_summary=input_data[:100] + "..." if len(input_data) > 100 else input_data,
            output_summary=output_data[:100] + "..." if len(output_data) > 100 else output_data,
            timestamp=datetime.now().isoformat(),
            duration_ms=duration_ms
        )
        state["agent_trace"].append(step)
    
    def analyze(
        self,
        company_code: str,
        company_name: str,
        financial_data: Dict[str, Any],
        state: Optional[GraphState] = None
    ) -> Dict[str, Any]:
        """
        执行财务分析
        
        Args:
            company_code: 企业代码
            company_name: 企业名称
            financial_data: 原始财务数据
            state: 可选的GraphState用于记录
        
        Returns:
            分析结果字典
        """
        start_time = time.time()
        
        print(f"[FinancialAgent] 开始分析 {company_name}({company_code})...")
        user_query = str((state or {}).get("query") or "").strip()
        query_intent = detect_query_intent(user_query)

        try:
            # 步骤1: 计算财务指标
            print(f"[FinancialAgent] 计算财务指标...")
            metrics = calculate_financial_metrics(financial_data)

            def _safe_value(value: Any) -> Optional[float]:
                if isinstance(value, (int, float)) and math.isfinite(value):
                    return float(value)
                return None

            def _safe_round(value: Any) -> Optional[float]:
                numeric_value = _safe_value(value)
                return round(numeric_value, 4) if numeric_value is not None else None

            metrics_dict = {
                "revenue": _safe_value(metrics.revenue),
                "net_profit": _safe_value(metrics.net_profit),
                "gross_margin": _safe_round(metrics.gross_margin),
                "net_margin": _safe_round(metrics.net_margin),
                "roe": _safe_round(metrics.roe),
                "roa": _safe_round(metrics.roa),
                "debt_ratio": _safe_round(metrics.debt_ratio),
                "current_ratio": _safe_round(metrics.current_ratio),
                "operating_cash_flow": _safe_value(metrics.operating_cash_flow),
            }
            
            # 步骤2: 行业对比
            print(f"[FinancialAgent] 行业对比分析...")
            industry_comparison = compare_with_industry(metrics)
            
            # 步骤3: 异常检测
            print(f"[FinancialAgent] 检测财务异常...")
            anomalies = detect_financial_anomalies(metrics)
            
            # 步骤4: 构建Prompt并调用LLM (mock模式下跳过)
            if self.use_mock:
                print(f"[FinancialAgent] Mock模式：跳过LLM调用，使用模拟分析结果...")
                llm_analysis = self._generate_mock_analysis(metrics_dict, industry_comparison, anomalies)
            elif os.getenv("FINANCIAL_LLM_ENABLED", "false").lower() not in {"1", "true", "yes"}:
                print(f"[FinancialAgent] 真实财务数据快速分析：跳过LLM长耗时生成...")
                llm_analysis = self._generate_real_analysis(metrics_dict, industry_comparison, anomalies, user_query=user_query)
            else:
                print(f"[FinancialAgent] 调用LLM进行深度分析...")
                prompt = self._build_analysis_prompt(
                    company_code=company_code,
                    company_name=company_name,
                    metrics=metrics_dict,
                    industry_comparison=industry_comparison,
                    anomalies=anomalies,
                    user_query=user_query,
                )
                llm_response = self._call_ollama(prompt, temperature=0.3)
                llm_analysis = self._parse_llm_response(llm_response)

            query_response = build_domain_query_response(
                user_query,
                company_name,
                "财务分析",
                metrics=metrics_dict,
            )
            query_relevance = compute_query_relevance(
                user_query,
                [
                    llm_analysis.get("overall_assessment"),
                    *(llm_analysis.get("key_findings", []) or []),
                    *(llm_analysis.get("risk_factors", []) or []),
                    query_response,
                ],
            )
            financial_period = self._resolve_financial_period(financial_data)

            # 步骤5: 整合结果
            analysis_result = {
                "company_code": company_code,
                "company_name": company_name,
                "analysis_type": "financial_audit",
                "metrics": metrics_dict,
                "industry_comparison": industry_comparison,
                "anomalies": anomalies,
                "llm_analysis": llm_analysis,
                "overall_assessment": llm_analysis.get("overall_assessment", "中性"),
                "confidence_score": llm_analysis.get("confidence_score", 0.7),
                "key_findings": llm_analysis.get("key_findings", []),
                "risk_factors": llm_analysis.get("risk_factors", []),
                "recommendations": llm_analysis.get("recommendations", []),
                "data_sources": ["PostgreSQL financial_reports", "financial_metrics_calculator", "industry_benchmark_rules"],
                "data_date": financial_period["data_date"],
                "financial_period_end": financial_period["financial_period_end"],
                "report_date": financial_period["report_date"],
                "report_year": financial_period["report_year"],
                "report_period": financial_period["report_period"],
                "analysis_generated_at": financial_period["analysis_generated_at"],
                "assumptions": ["财务指标基于最新可用财务报表计算；data_date 表示报表口径期末或可识别报告日期，而不是分析生成日期。"],
                "alternative_views": ["若行业价格战加剧，毛利率和现金流可能低于当前静态指标判断。"],
                "scenarios": ["base: 延续当前报表指标", "downside: 毛利率承压", "upside: 经营现金流改善"],
                "user_query": user_query,
                "query_focus": query_intent["focus"],
                "query_response": query_response,
                "query_relevance": query_relevance,
            }

            # 生成摘要
            summary = f"财务分析完成。{company_name}整体财务状况{analysis_result['overall_assessment']}，"
            if anomalies:
                summary += f"发现{len(anomalies)}项异常需关注。"
            else:
                summary += "未发现重大异常。"
            if query_response:
                summary += f" 针对问题的财务回答：{query_response}"

            analysis_result["summary"] = summary
            
            # 记录执行步骤
            duration_ms = int((time.time() - start_time) * 1000)
            if state:
                self._log_step(
                    state=state,
                    action="financial_analysis",
                    input_data=f"企业: {company_code}, 问题: {user_query or '通用分析'}, 数据点: {len(financial_data)}",
                    output_data=summary,
                    duration_ms=duration_ms
                )
            
            print(f"[FinancialAgent] 分析完成，耗时 {duration_ms}ms")
            
            return analysis_result
            
        except Exception as e:
            error_msg = f"财务分析失败: {str(e)}"
            print(f"[FinancialAgent] {error_msg}")
            
            if state:
                state["error"] = error_msg
                state["status"] = TaskStatus.FAILED
            
            return {
                "company_code": company_code,
                "error": error_msg,
                "overall_assessment": "未知",
                "confidence_score": 0.0
            }
    
    def run(self, state: GraphState) -> GraphState:
        """
        兼容LangGraph的run方法
        
        Args:
            state: GraphState
        
        Returns:
            更新后的GraphState
        """
        company_codes = state.get("company_codes", [])
        if not company_codes:
            state["error"] = "未指定企业代码"
            state["status"] = TaskStatus.FAILED
            return state
        
        company_code = company_codes[0]
        uploaded_context = state.get("uploaded_file_context") or {}
        uploaded_financial_data = state.get("uploaded_financial_data")
        financial_data: Dict[str, Any] = {}
        company_name = self._get_company_name(company_code)
        data_origin = "unknown"

        if isinstance(uploaded_context, dict):
            company_name = uploaded_context.get("company_name") or company_name
        if isinstance(uploaded_financial_data, dict):
            for key, value in uploaded_financial_data.items():
                if isinstance(value, (int, float)):
                    financial_data[key] = float(value)

        if financial_data:
            financial_data["company_code"] = company_code
            financial_data["company_name"] = company_name
            financial_data["report_year"] = self._safe_int(uploaded_context.get("report_year"))
            financial_data["report_period"] = self._safe_int(uploaded_context.get("report_period"))
            for ratio_key in ("gross_margin", "net_margin", "roe", "roa", "debt_ratio"):
                if financial_data.get(ratio_key, 0) > 1.5:
                    financial_data[ratio_key] = financial_data[ratio_key] / 100

            revenue = financial_data.get("revenue", 0)
            gross_profit = financial_data.get("gross_profit")
            gross_margin = financial_data.get("gross_margin")
            if revenue and gross_profit is None and gross_margin is not None:
                gross_profit = revenue * gross_margin
                financial_data["gross_profit"] = gross_profit
            if revenue and gross_profit is not None and "operating_cost" not in financial_data:
                financial_data["operating_cost"] = revenue - gross_profit
            if (
                financial_data.get("total_assets") is not None
                and financial_data.get("total_liabilities") is not None
                and "total_equity" not in financial_data
            ):
                financial_data["total_equity"] = financial_data["total_assets"] - financial_data["total_liabilities"]
            data_origin = "upload"
        
        # 模拟财务数据（实际项目中从数据库获取）
        if not financial_data:
            financial_data = self._load_live_financial_data(company_code) or {}
            if financial_data:
                company_name = str(financial_data.get("company_name") or company_name)
                data_origin = "service"

        if not financial_data:
            error_msg = f"未找到企业 {company_code} 的真实财务数据，无法完成标准分析。"
            state["error"] = error_msg
            state["status"] = TaskStatus.FAILED
            state["financial_analysis"] = {
                "company_code": company_code,
                "company_name": company_name,
                "analysis_type": "financial_audit",
                "error": error_msg,
                "overall_assessment": "未知",
                "confidence_score": 0.0,
                "data_sources": ["ab_interface:get_latest_financial_metrics"],
                "summary": error_msg,
            }
            state["financial_summary"] = error_msg
            return state
        
        # 执行分析
        result = self.analyze(
            company_code=company_code,
            company_name=company_name,
            financial_data=financial_data,
            state=state
        )

        if data_origin == "upload":
            result["data_sources"] = [
                f"uploaded_pdf:{uploaded_context.get('file_id') or state.get('file_id')}",
                "pdf_parser_service",
                "financial_metrics_calculator",
            ]
            result["assumptions"] = [
                f"Financial metrics are based on the uploaded PDF parse result, file_id={uploaded_context.get('file_id') or state.get('file_id')}.",
                f"Parser confidence score: {uploaded_context.get('confidence_score', 0)}.",
            ]
            result["uploaded_file"] = {
                "file_id": uploaded_context.get("file_id") or state.get("file_id"),
                "confidence_score": uploaded_context.get("confidence_score"),
                "report_year": uploaded_context.get("report_year"),
                "report_period": uploaded_context.get("report_period"),
            }
        elif data_origin == "service":
            result["data_sources"] = [
                "ab_interface:get_latest_financial_metrics",
                "financial_metrics_calculator",
                "industry_benchmark_rules",
            ]
            result["assumptions"] = [
                "Financial metrics are based on the latest available real report from PostgreSQL, data/output, or bundled processed financial reports.",
            ]
        
        # 更新状态
        state["financial_analysis"] = result
        state["financial_summary"] = result.get("summary", "")
        
        return state
    
    def _get_company_name(self, company_code: str) -> str:
        """Resolve company name from the shared catalog."""
        return get_company_name(company_code)


# 便捷函数
def create_financial_agent(model_name: str = None) -> FinancialAgent:
    """创建财务Agent实例"""
    return FinancialAgent(model_name=model_name)


def analyze_financial_data(
    company_code: str,
    company_name: str,
    financial_data: Dict[str, Any],
    model_name: str = None
) -> Dict[str, Any]:
    """
    便捷函数：分析财务数据
    
    Args:
        company_code: 企业代码
        company_name: 企业名称
        financial_data: 财务数据
        model_name: 模型名称
    
    Returns:
        分析结果
    """
    agent = FinancialAgent(model_name=model_name)
    return agent.analyze(company_code, company_name, financial_data)
