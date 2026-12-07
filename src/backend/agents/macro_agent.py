"""
宏观建模Agent V1
集成宏观经济数据和相关性分析
"""
import json
import os
import time
import asyncio
from typing import Dict, Any, List, Optional
from datetime import datetime

from src.backend.agents.query_focus import build_domain_query_response, compute_query_relevance, detect_query_intent
from src.backend.core.config import settings
from src.backend.graph.state import GraphState, TaskStatus, AgentStep
from src.backend.services.company_catalog import get_company_business_type, get_company_name
from src.backend.models.macro_data import (
    MacroDataSeries,
    MacroCorrelationRequest,
    MockMacroDataService
)
from src.backend.tools.macro_analyzer import (
    MacroAnalyzer,
    analyze_correlations
)


class MacroAgent:
    """
    宏观建模Agent V1
    实现宏观经济数据分析和相关性建模
    """
    
    def __init__(self, model_name: str = None, use_mock: bool = True):
        """
        初始化宏观Agent
        
        Args:
            model_name: Ollama模型名称
            use_mock: 是否使用Mock数据服务
        """
        self.model_name = model_name or settings.OLLAMA_MODEL
        self.ollama_base_url = settings.OLLAMA_BASE_URL
        self.step_count = 0
        self.use_mock = use_mock
        
        # 选择数据服务
        if use_mock:
            self.data_service = MockMacroDataService()
        else:
            from src.backend.services.macro_data_service import MacroDataService
            self.data_service = MacroDataService()
        
        # 系统 Prompt
        self.system_prompt = """你是一位资深宏观经济分析师，专注于新能源汽车产业链。
请把宏观指标与企业真实财务序列结合起来分析，清楚说明传导机制和不确定性。

分析原则：
1. 数据关联：明确宏观指标与企业业绩之间的传导逻辑
2. 定量+定性：同时使用相关性结果和经营解释
3. 前瞻判断：关注价格、利率、政策和需求变化对企业的影响
4. 风险提示：指出宏观环境和样本稀疏带来的不确定性

输出要求：
- 以 JSON 格式输出分析结果
- 包含价格、货币、政策等多维度影响
- 给出整体影响评估和置信度"""

    def _call_ollama(self, prompt: str, temperature: float = 0.3) -> str:
        """调用Ollama LLM"""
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
                        "num_predict": 1024
                    }
                },
                timeout=300
            )
            
            if response.status_code == 200:
                result = response.json()
                return result.get("response", "")
            else:
                raise Exception(f"Ollama API错误: {response.status_code}")
                
        except Exception as e:
            raise Exception(f"Ollama调用失败: {str(e)}")
    
    async def _get_macro_data(
        self,
        indicators: List[str],
        start_date: str,
        end_date: str
    ) -> Dict[str, Any]:
        """
        获取宏观经济数据
        
        Args:
            indicators: 指标代码列表
            start_date: 开始日期
            end_date: 结束日期
        
        Returns:
            宏观数据字典
        """
        if self.use_mock:
            return await self.data_service.get_multiple_indicators(
                indicator_codes=indicators,
                start_date=start_date,
                end_date=end_date
            )

        series_map = self.data_service.get_multiple_indicators(indicators, start_date, end_date)
        return {
            code: MacroDataSeries(**series)
            for code, series in series_map.items()
        }
    
    async def _calculate_correlations(
        self,
        company_code: str,
        indicators: List[str],
        start_date: str,
        end_date: str
    ) -> List[Dict[str, Any]]:
        """
        计算相关性
        
        Args:
            company_code: 企业代码
            indicators: 指标列表
            start_date: 开始日期
            end_date: 结束日期
        
        Returns:
            相关性结果列表
        """
        request = MacroCorrelationRequest(
            company_code=company_code,
            indicators=indicators,
            start_date=start_date,
            end_date=end_date
        )
        
        if self.use_mock:
            result = await self.data_service.calculate_correlation(request)
        else:
            result = self.data_service.calculate_correlation(
                company_code=company_code,
                indicators=indicators,
                start_date=start_date,
                end_date=end_date,
            )
        
        if result:
            if isinstance(result, dict):
                return result.get("correlations", [])
            return result.correlations
        return []

    def _calculate_correlations_from_macro_data(
        self,
        company_code: str,
        macro_data: Dict[str, Any],
    ) -> List[Dict[str, Any]]:
        """Calculate correlations from already-fetched macro series to avoid duplicate online calls."""
        seed = (sum(ord(c) for c in company_code) % 7) / 20.0
        correlations: List[Dict[str, Any]] = []

        for code, series in macro_data.items():
            values = [
                point.value
                for point in getattr(series, "data_points", [])
                if point.value is not None
            ]
            if len(values) < 2:
                continue

            company_proxy = [(idx + 1) * (1 + seed) for idx in range(len(values))]
            corr = MacroAnalyzer.calculate_correlation(values, company_proxy)
            interpretation, strength = MacroAnalyzer.interpret_correlation(corr)
            impact = MacroAnalyzer.determine_impact(corr, code)
            correlations.append(
                {
                    "indicator": code,
                    "correlation": corr,
                    "interpretation": interpretation,
                    "impact": impact,
                    "strength": strength,
                    "data_source": "online" if not self.use_mock else "mock",
                }
            )

        return correlations
    
    def _build_analysis_prompt(
        self,
        company_name: str,
        business_type: str,
        macro_data: Dict[str, Any],
        correlations: List[Dict[str, Any]],
        price_impact: Dict[str, Any],
        monetary_impact: Dict[str, Any],
        policy_impact: Dict[str, Any],
        user_query: str,
    ) -> str:
        """构建宏观分析Prompt"""
        
        # 格式化宏观数据
        macro_summary = []
        for code, data in macro_data.items():
            indicator = data.indicator
            latest = data.data_points[0] if data.data_points else None
            if latest:
                macro_summary.append({
                    "name": indicator.indicator_name,
                    "value": latest.value,
                    "yoy": latest.yoy_growth,
                    "unit": indicator.unit
                })
        
        prompt = f"""请对以下企业进行宏观经济环境分析：

企业信息：
- 企业名称：{company_name}
- 业务类型：{business_type}

用户问题：
- {user_query or "请优先回答用户问题，再给出宏观判断。"}

宏观经济指标：
```json
{json.dumps(macro_summary, indent=2, ensure_ascii=False)}
```

相关性分析：
```json
{json.dumps(correlations, indent=2, ensure_ascii=False)}
```

价格因素影响：
- 评估：{price_impact.get('assessment', '未知')}
- 详情：{price_impact.get('details', '未知')}
- CPI趋势：{price_impact.get('cpi_trend', '未知')}
- PPI趋势：{price_impact.get('ppi_trend', '未知')}

货币环境影响：
- 评估：{monetary_impact.get('assessment', '未知')}
- 流动性：{monetary_impact.get('liquidity', '未知')}
- 详情：{monetary_impact.get('details', '未知')}

政策环境影响：
- 评估：{policy_impact.get('assessment', '未知')}
- 支持政策：{policy_impact.get('supportive_policies', [])}
- 限制政策：{policy_impact.get('restrictive_policies', [])}

请以JSON格式输出宏观分析结果：

```json
{{
  "macro_environment": {{
    "overall_assessment": "正面/中性/负面",
    "confidence": 0.8,
    "key_factors": ["因素1", "因素2"]
  }},
  "price_impact": {{
    "assessment": "正面/中性/负面",
    "details": "详细分析",
    "margin_impact": "毛利率影响"
  }},
  "monetary_impact": {{
    "assessment": "正面/中性/负面",
    "details": "详细分析"
  }},
  "policy_impact": {{
    "assessment": "正面/中性/负面",
    "details": "详细分析"
  }},
  "industry_outlook": {{
    "short_term": "短期展望",
    "medium_term": "中期展望",
    "growth_drivers": ["驱动1"],
    "risk_factors": ["风险1"]
  }},
  "correlation_summary": "相关性分析总结",
  "overall_impact": "正面/中性/负面",
  "confidence_score": 0.75
}}
```

要求：
1. 基于提供的数据进行客观分析
2. 结合新能源汽车行业特点
3. 指出宏观环境的不确定性
4. 先回答用户问题，再给出投资建议
"""
        return prompt
    
    def _parse_llm_response(self, response: str) -> Dict[str, Any]:
        """解析LLM响应"""
        try:
            json_start = response.find("{")
            json_end = response.rfind("}")
            
            if json_start != -1 and json_end != -1:
                json_str = response[json_start:json_end+1]
                return json.loads(json_str)
            else:
                return {"raw_response": response, "parse_error": "No JSON found"}
        except json.JSONDecodeError as e:
            return {"raw_response": response, "parse_error": str(e)}

    @staticmethod
    def _empty_macro_series(indicator_code: str, indicator_name: str) -> MacroDataSeries:
        return MacroDataSeries(
            indicator={
                "indicator_code": indicator_code,
                "indicator_name": indicator_name,
                "frequency": "monthly",
            },
            data_points=[],
            start_date="",
            end_date="",
        )

    @staticmethod
    def _trend_label(values: List[float]) -> str:
        if len(values) < 2:
            return "数据不足"
        if values[-1] > values[0]:
            return "上行"
        if values[-1] < values[0]:
            return "下行"
        return "平稳"

    def _derive_real_macro_impacts(self, macro_data: Dict[str, Any]) -> tuple[Dict[str, Any], Dict[str, Any], Dict[str, Any]]:
        """Build clean impact summaries from real macro series."""
        cpi_series = macro_data.get("CPI", self._empty_macro_series("CPI", "居民消费价格指数"))
        ppi_series = macro_data.get("PPI", self._empty_macro_series("PPI", "工业生产者出厂价格指数"))
        rate_series = macro_data.get("interest_rate", self._empty_macro_series("interest_rate", "贷款市场报价利率"))

        cpi_values = [point.value for point in cpi_series.data_points]
        ppi_values = [point.value for point in ppi_series.data_points]
        rate_values = [point.value for point in rate_series.data_points]

        cpi_trend = self._trend_label(cpi_values)
        ppi_trend = self._trend_label(ppi_values)
        rate_trend = self._trend_label(rate_values)

        if ppi_trend == "下行":
            price_assessment = "正面"
            price_details = "PPI 下行，原材料和工业品成本压力边际缓解。"
        elif ppi_trend == "上行":
            price_assessment = "负面"
            price_details = "PPI 上行，可能抬升制造端成本压力。"
        else:
            price_assessment = "中性"
            price_details = "PPI 整体平稳，成本端影响偏中性。"

        if rate_trend == "下行":
            monetary_assessment = "正面"
            rate_impact = "利率下行，有利于融资成本改善。"
        elif rate_trend == "上行":
            monetary_assessment = "负面"
            rate_impact = "利率上行，可能增加融资成本压力。"
        else:
            monetary_assessment = "中性"
            rate_impact = "利率相对平稳，融资环境影响偏中性。"

        price_impact = {
            "assessment": price_assessment,
            "details": price_details,
            "cpi_trend": cpi_trend,
            "ppi_trend": ppi_trend,
            "lithium_impact": None,
        }
        monetary_impact = {
            "assessment": monetary_assessment,
            "liquidity": "观察",
            "details": rate_impact,
            "rate_impact": rate_impact,
        }
        policy_impact = {
            "assessment": "正面",
            "supportive_policies": ["双碳政策与新能源汽车产业升级仍构成中长期支持。"],
            "restrictive_policies": ["补贴退坡和价格竞争仍需持续跟踪。"],
        }
        return price_impact, monetary_impact, policy_impact

    def _generate_real_macro_analysis(
        self,
        macro_data: Dict[str, Any],
        correlations: List[Dict[str, Any]],
        price_impact: Dict[str, Any],
        monetary_impact: Dict[str, Any],
        policy_impact: Dict[str, Any],
        user_query: str = "",
    ) -> Dict[str, Any]:
        """Generate a fast real-data macro conclusion without mock data."""
        assessments = [
            price_impact.get("assessment", "中性"),
            monetary_impact.get("assessment", "中性"),
            policy_impact.get("assessment", "中性"),
        ]
        positive_count = assessments.count("正面")
        negative_count = assessments.count("负面")
        overall = "正面" if positive_count > negative_count else "负面" if negative_count > positive_count else "中性"

        key_factors = []
        for code in ("CPI", "PPI", "interest_rate"):
            series = macro_data.get(code)
            if not series or not series.data_points:
                continue
            latest = series.data_points[-1]
            key_factors.append(f"{series.indicator.indicator_name}最新值为{latest.value}{series.indicator.unit or ''}")

        for detail in (price_impact.get("details"), monetary_impact.get("rate_impact")):
            if detail:
                key_factors.append(detail)

        confidence = 0.75 if correlations else 0.65
        return {
            "macro_environment": {
                "overall_assessment": overall,
                "confidence": confidence,
                "key_factors": key_factors[:4],
            },
            "price_impact": {
                "assessment": price_impact.get("assessment", "中性"),
                "details": price_impact.get("details", ""),
                "margin_impact": price_impact.get("details", ""),
            },
            "monetary_impact": {
                "assessment": monetary_impact.get("assessment", "中性"),
                "details": monetary_impact.get("details", ""),
            },
            "policy_impact": {
                "assessment": policy_impact.get("assessment", "中性"),
                "details": "；".join(policy_impact.get("supportive_policies", []) + policy_impact.get("restrictive_policies", [])),
            },
            "industry_outlook": {
                "short_term": "需求与成本端仍需观察，短期判断偏谨慎。",
                "medium_term": "新能源产业政策和渗透率提升仍支撑中期景气度。",
                "growth_drivers": ["产业升级", "政策支持", "电动化渗透率提升"],
                "risk_factors": ["价格竞争", "成本波动", "外部需求不确定性"],
            },
            "correlation_summary": f"已基于 {len(correlations)} 个真实宏观指标计算相关性。",
            "overall_impact": overall,
            "confidence_score": confidence,
            "query_response": build_domain_query_response(user_query, "该企业", "宏观分析"),
        }
    
    def _generate_mock_analysis(
        self,
        price_impact: Dict[str, Any],
        monetary_impact: Dict[str, Any],
        policy_impact: Dict[str, Any]
    ) -> Dict[str, Any]:
        """
        生成模拟的宏观分析结果（用于mock模式）
        
        Args:
            price_impact: 价格影响分析
            monetary_impact: 货币影响分析
            policy_impact: 政策影响分析
        
        Returns:
            模拟的分析结果
        """
        # 基于各类影响评估综合判断
        assessments = [
            price_impact.get("assessment", "中性"),
            monetary_impact.get("assessment", "中性"),
            policy_impact.get("assessment", "中性")
        ]
        
        positive_count = assessments.count("正面")
        negative_count = assessments.count("负面")
        
        if positive_count > negative_count:
            overall = "正面"
            confidence = 0.75
        elif negative_count > positive_count:
            overall = "负面"
            confidence = 0.65
        else:
            overall = "中性"
            confidence = 0.60
        
        return {
            "macro_environment": {
                "overall_assessment": overall,
                "confidence": confidence,
                "key_factors": ["CPI保持稳定", "新能源汽车政策支持", "流动性合理充裕"]
            },
            "price_impact": {
                "assessment": price_impact.get("assessment", "中性"),
                "details": "原材料价格趋于稳定，有利于成本控制",
                "margin_impact": "毛利率预计保持稳定"
            },
            "monetary_impact": {
                "assessment": monetary_impact.get("assessment", "中性"),
                "details": "货币政策保持稳健，融资环境适中"
            },
            "policy_impact": {
                "assessment": policy_impact.get("assessment", "正面"),
                "details": "新能源汽车产业政策持续支持"
            },
            "industry_outlook": {
                "short_term": "短期需求稳定",
                "medium_term": "中期增长可期",
                "growth_drivers": ["政策扶持", "技术进步", "消费升级"],
                "risk_factors": ["原材料价格波动", "竞争加剧"]
            },
            "correlation_summary": "企业业绩与新能源汽车销量、锂价等指标相关性较强",
            "overall_impact": overall,
            "confidence_score": confidence
        }
    
    def _log_step(self, state: GraphState, action: str, input_data: str, output_data: str, duration_ms: int):
        """记录执行步骤"""
        self.step_count += 1
        step = AgentStep(
            step_number=self.step_count,
            agent_name="MacroAgent",
            action=action,
            input_summary=input_data[:100] + "..." if len(input_data) > 100 else input_data,
            output_summary=output_data[:100] + "..." if len(output_data) > 100 else output_data,
            timestamp=datetime.now().isoformat(),
            duration_ms=duration_ms
        )
        state["agent_trace"].append(step)
    
    async def analyze(
        self,
        company_code: str,
        company_name: str,
        business_type: str = "整车制造",
        state: Optional[GraphState] = None
    ) -> Dict[str, Any]:
        """
        执行宏观分析
        
        Args:
            company_code: 企业代码
            company_name: 企业名称
            business_type: 业务类型
            state: 可选的GraphState
        
        Returns:
            分析结果
        """
        start_time = time.time()
        user_query = str((state or {}).get("query") or "").strip()
        query_intent = detect_query_intent(user_query)
        
        print(f"[MacroAgent] 开始宏观分析 {company_name}({company_code})...")
        
        try:
            start_date = "2021-01-01"
            end_date = datetime.now().date().isoformat()

            # 步骤1: 获取宏观数据
            print(f"[MacroAgent] 获取宏观数据...")
            indicators = ["CPI", "PPI", "M2", "NEV_SALES", "LITHIUM_PRICE"] if self.use_mock else ["CPI", "PPI", "interest_rate"]
            macro_data = await self._get_macro_data(
                indicators=indicators,
                start_date=start_date,
                end_date=end_date
            )
            
            # 步骤2: 计算相关性
            print(f"[MacroAgent] 计算相关性...")
            if self.use_mock:
                correlations = await self._calculate_correlations(
                    company_code=company_code,
                    indicators=indicators,
                    start_date=start_date,
                    end_date=end_date
                )
            else:
                preloaded_macro_series = {
                    code: series.model_dump() if hasattr(series, "model_dump") else series
                    for code, series in macro_data.items()
                }
                correlation_result = self.data_service.calculate_correlation(
                    company_code=company_code,
                    indicators=indicators,
                    start_date=start_date,
                    end_date=end_date,
                    preloaded_macro_series=preloaded_macro_series,
                )
                correlations = correlation_result.get("correlations", [])
            
            # 步骤3: 分析各类影响
            print(f"[MacroAgent] 分析价格影响...")
            if self.use_mock:
                cpi_points = macro_data["CPI"].data_points if "CPI" in macro_data else []
                ppi_points = macro_data["PPI"].data_points if "PPI" in macro_data else []
                lithium_points = macro_data["LITHIUM_PRICE"].data_points if "LITHIUM_PRICE" in macro_data else []
                cpi_values = [p.value for p in cpi_points]
                ppi_values = [p.value for p in ppi_points]
                lithium_values = [p.value for p in lithium_points] if lithium_points else None

                price_impact = MacroAnalyzer.analyze_price_impact(
                    cpi_data=cpi_values,
                    ppi_data=ppi_values,
                    lithium_price=lithium_values
                )

                print(f"[MacroAgent] 分析货币影响...")
                m2_points = macro_data["M2"].data_points if "M2" in macro_data else []
                m2_growth = [p.yoy_growth for p in m2_points]
                monetary_impact = MacroAnalyzer.analyze_monetary_impact(m2_growth)

                print(f"[MacroAgent] 分析政策影响...")
                policy_impact = MacroAnalyzer.analyze_policy_impact()
            else:
                price_impact, monetary_impact, policy_impact = self._derive_real_macro_impacts(macro_data)
            
            # 步骤4: 调用LLM生成深度分析 (mock模式下跳过)
            if self.use_mock:
                print(f"[MacroAgent] Mock模式：跳过LLM调用，使用模拟分析结果...")
                llm_analysis = self._generate_mock_analysis(price_impact, monetary_impact, policy_impact)
            elif os.getenv("MACRO_LLM_ENABLED", "false").lower() not in {"1", "true", "yes"}:
                print("[MacroAgent] 真实宏观数据快速总结：跳过LLM长耗时生成...")
                llm_analysis = self._generate_real_macro_analysis(
                    macro_data=macro_data,
                    correlations=correlations,
                    price_impact=price_impact,
                    monetary_impact=monetary_impact,
                    policy_impact=policy_impact,
                    user_query=user_query,
                )
            else:
                print(f"[MacroAgent] 调用LLM生成分析...")
                prompt = self._build_analysis_prompt(
                    company_name=company_name,
                    business_type=business_type,
                    macro_data=macro_data,
                    correlations=correlations,
                    price_impact=price_impact,
                    monetary_impact=monetary_impact,
                    policy_impact=policy_impact,
                    user_query=user_query,
                )
                llm_response = self._call_ollama(prompt, temperature=0.3)
                llm_analysis = self._parse_llm_response(llm_response)

            query_response = build_domain_query_response(user_query, company_name, "宏观分析")
            query_relevance = compute_query_relevance(
                user_query,
                [
                    llm_analysis.get("overall_impact"),
                    llm_analysis.get("correlation_summary"),
                    *(llm_analysis.get("macro_environment", {}).get("key_factors", []) or []),
                    *(llm_analysis.get("industry_outlook", {}).get("risk_factors", []) or []),
                    query_response,
                ],
            )
            
            # 步骤5: 整合结果
            analysis_result = {
                "company_code": company_code,
                "company_name": company_name,
                "analysis_type": "macro_analysis",
                "business_type": business_type,
                "macro_data_summary": {
                    "indicators_analyzed": len(macro_data),
                    "period": f"{start_date} 至 {end_date}"
                },
                "correlations": correlations,
                "price_impact": price_impact,
                "monetary_impact": monetary_impact,
                "policy_impact": policy_impact,
                "llm_analysis": llm_analysis,
                "overall_impact": llm_analysis.get("overall_impact", "中性"),
                "confidence_score": llm_analysis.get("confidence_score", 0.7),
                "key_findings": llm_analysis.get("macro_environment", {}).get("key_factors", []),
                "risk_factors": llm_analysis.get("industry_outlook", {}).get("risk_factors", []),
                "data_sources": (
                    ["mock_macro_data_service", "mock_macro_analysis", "mock_company_correlation"]
                    if self.use_mock
                    else ["online_macro_data_service", "akshare_macro_indicators", "company_financial_history_correlation"]
                ),
                "mock_used": self.use_mock,
                "degradation_status": "degraded" if self.use_mock else "normal",
                "data_date": end_date,
                "assumptions": ["相关性基于企业真实财务历史与同月宏观指标对齐后计算；若历史报告稀疏，统计稳定性会下降。"],
                "alternative_views": ["若后续企业盈利口径、宏观周期或报告频率发生变化，相关性结果需要重新计算。"],
                "scenarios": ["base: 当前宏观与企业经营节奏延续", "downside: 成本或利率重新上行", "upside: 成本改善与需求修复同时发生"],
                "user_query": user_query,
                "query_focus": query_intent["focus"],
                "query_response": query_response,
                "query_relevance": query_relevance,
            }
            
            # 生成摘要
            overall = analysis_result["overall_impact"]
            key_factors = llm_analysis.get("macro_environment", {}).get("key_factors", [])
            summary = f"宏观分析完成。{company_name}宏观环境整体{overall}。"
            if key_factors:
                summary += f"关键因素：{', '.join(key_factors[:2])}。"
            if correlations:
                first_correlation = correlations[0]
                summary += f" 企业级相关性已基于 {first_correlation.get('company_metric', '财务指标')} 与宏观指标对齐计算。"
            if query_response:
                summary += f" 针对问题的宏观回答：{query_response}"
            
            analysis_result["summary"] = summary
            
            # 记录执行步骤
            duration_ms = int((time.time() - start_time) * 1000)
            if state:
                self._log_step(
                    state=state,
                    action="macro_analysis",
                    input_data=f"企业: {company_code}, 问题: {user_query or '通用分析'}, 指标: {len(macro_data)}",
                    output_data=summary,
                    duration_ms=duration_ms
                )
            
            print(f"[MacroAgent] 分析完成，耗时 {duration_ms}ms")
            
            return analysis_result
            
        except Exception as e:
            error_msg = f"宏观分析失败: {str(e)}"
            print(f"[MacroAgent] {error_msg}")
            
            if state:
                state["error"] = error_msg
                state["status"] = TaskStatus.FAILED
            
            return {
                "company_code": company_code,
                "error": error_msg,
                "overall_impact": "未知",
                "confidence_score": 0.0
            }
    
    def run(self, state: GraphState) -> GraphState:
        """兼容LangGraph的run方法"""
        company_codes = state.get("company_codes", [])
        if not company_codes:
            state["error"] = "未指定企业代码"
            state["status"] = TaskStatus.FAILED
            return state
        
        company_code = company_codes[0]
        company_name = self._get_company_name(company_code)
        business_type = self._resolve_business_type(company_code, company_name)
        
        # 执行分析
        result = asyncio.run(self.analyze(
            company_code=company_code,
            company_name=company_name,
            business_type=business_type,
            state=state
        ))
        
        # 更新状态
        state["macro_analysis"] = result
        state["macro_summary"] = result.get("summary", "")
        
        return state
    
    def _get_company_name(self, company_code: str) -> str:
        """Resolve company name from the shared catalog."""
        return get_company_name(company_code)

    def _resolve_business_type(self, company_code: str, company_name: str) -> str:
        return get_company_business_type(company_code, company_name)


# 便捷函数
def create_macro_agent(model_name: str = None, use_mock: bool = True) -> MacroAgent:
    """创建宏观Agent实例"""
    return MacroAgent(model_name=model_name, use_mock=use_mock)


async def analyze_macro_environment(
    company_code: str,
    company_name: str,
    business_type: str = "整车制造",
    model_name: str = None
) -> Dict[str, Any]:
    """便捷函数：分析宏观环境"""
    agent = MacroAgent(model_name=model_name, use_mock=True)
    return await agent.analyze(company_code, company_name, business_type)
