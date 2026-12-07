"""
研报解读Agent V1
实现文本摘要与关键信息提取
集成RAG检索研报内容
"""
import json
import os
import re
import time
from typing import Dict, Any, List, Optional
from datetime import datetime

from src.backend.agents.query_focus import build_domain_query_response, compute_query_relevance, detect_query_intent
from src.backend.core.config import settings
from src.backend.graph.state import GraphState, TaskStatus, AgentStep
from src.backend.services.company_catalog import get_company_name
from src.backend.models.research_data import (
    ResearchSearchQuery,
    MockResearchDataService
)


class ResearchAgent:
    """
    研报解读Agent V1
    实现研报文本分析和关键信息提取
    """
    
    def __init__(self, model_name: str = None, use_mock: bool = True):
        """
        初始化研报Agent
        
        Args:
            model_name: Ollama模型名称
            use_mock: 是否使用Mock数据服务（开发阶段）
        """
        self.model_name = model_name or settings.OLLAMA_MODEL
        self.ollama_base_url = settings.OLLAMA_BASE_URL
        self.step_count = 0
        self.use_mock = use_mock
        
        # 选择数据服务
        if use_mock:
            self.data_service = MockResearchDataService()
        else:
            # 实际项目中使用真实数据服务
            from src.backend.services.research_data_service import ResearchDataService
            self.data_service = ResearchDataService()
        
        # 系统 Prompt
        self.system_prompt = """你是一位资深行业研究分析师，专注于新能源汽车产业链。
请基于命中的研报证据做审慎摘要，不要把目录、术语表、免责声明或表格行当作核心观点。

分析原则：
1. 客观提取：忠实反映研报原意，不凭空补结论
2. 个股优先：企业分析优先使用个股研报和直接提到公司的证据
3. 观点压缩：每条观点用一句话表达，避免大段原文摘录
4. 风险并列：同时呈现正向观点、负向风险和可能的分歧

输出要求：
- 以 JSON 格式输出分析结果
- 包含投资评级、核心观点、风险提示和证据来源
- 给出情感倾向和置信度评分"""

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
                        "num_predict": 2048
                    }
                },
                timeout=120
            )
            
            if response.status_code == 200:
                result = response.json()
                return result.get("response", "")
            else:
                raise Exception(f"Ollama API错误: {response.status_code}")
                
        except Exception as e:
            raise Exception(f"Ollama调用失败: {str(e)}")
    
    async def _search_research_reports(
        self,
        query: str,
        company_code: str = None,
        top_k: int = 5
    ) -> List[Dict[str, Any]]:
        """
        检索研报
        
        Args:
            query: 查询文本
            company_code: 企业代码
            top_k: 返回数量
        
        Returns:
            研报片段列表
        """
        search_query = ResearchSearchQuery(
            query=query,
            company_code=company_code,
            top_k=top_k
        )
        
        result = await self.data_service.search_research_reports(search_query)
        return result.results
    
    def _build_analysis_prompt(
        self,
        report_metadata: Dict[str, Any],
        report_content: str,
        user_query: str
    ) -> str:
        """
        构建研报分析Prompt
        
        Args:
            report_metadata: 研报元数据
            report_content: 研报内容
            user_query: 用户查询
        
        Returns:
            分析Prompt
        """
        prompt = f"""请对以下研报进行深度分析：

研报信息：
- 标题：{report_metadata.get('title', '未知')}
- 作者：{report_metadata.get('author', '未知')}
- 机构：{report_metadata.get('institution', '未知')}
- 发布日期：{report_metadata.get('publish_date', '未知')}
- 类型：{report_metadata.get('report_type', '未知')}
- 页数：{report_metadata.get('page_count', '未知')}

用户关注点：{user_query}

研报内容：
```
{report_content[:3000]}
```

请提取以下信息并以JSON格式输出：

```json
{{
  "investment_rating": {{
    "rating": "买入/增持/中性/减持/未评级",
    "target_price": 目标价格或null,
    "current_price": 当前价格或null,
    "upside_potential": "上涨空间或未知"
  }},
  "key_insights": [
    "核心观点1",
    "核心观点2",
    "核心观点3"
  ],
  "industry_analysis": {{
    "trend": "行业趋势判断",
    "market_outlook": "市场前景"
  }},
  "company_analysis": {{
    "competitive_advantage": "竞争优势",
    "growth_drivers": ["增长点1", "增长点2"],
    "risk_factors": ["风险1", "风险2", "风险3"]
  }},
  "sentiment": {{
    "overall": "positive/neutral/negative",
    "confidence": "high/medium/low",
    "score": 0.8
  }},
  "relevance_to_query": 0.85,
  "confidence_score": 0.82
}}
```

要求：
1. 如果信息缺失，使用null或"未知"
2. 核心观点不超过5条
3. 必须包含风险提示
4. 情感分数范围0-1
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
    
    def _generate_mock_analysis(self, report_metadata: Dict[str, Any]) -> Dict[str, Any]:
        """
        生成模拟的研报分析结果（用于mock模式）
        
        Args:
            report_metadata: 研报元数据
        
        Returns:
            模拟的分析结果
        """
        return {
            "investment_rating": {
                "rating": "增持",
                "target_price": 280.0,
                "current_price": 250.0,
                "upside_potential": "12%"
            },
            "key_insights": [
                "新能源汽车销量持续增长，市场份额扩大",
                "技术创新能力强，产品竞争力提升",
                "成本控制有效，毛利率保持稳定"
            ],
            "industry_analysis": {
                "trend": "行业景气度向上",
                "market_outlook": "未来3年预计保持20%以上增速"
            },
            "company_analysis": {
                "competitive_advantage": "垂直整合能力强，成本控制领先",
                "growth_drivers": ["新车型的推出", "海外市场的扩张"],
                "risk_factors": ["原材料价格波动", "竞争加剧"]
            },
            "sentiment": {
                "overall": "positive",
                "confidence": "high",
                "score": 0.75
            },
            "relevance_to_query": 0.85,
            "confidence_score": 0.78
        }

    def _generate_real_analysis(
        self,
        report_metadata: Dict[str, Any],
        report_content: str,
        search_results: List[Dict[str, Any]],
    ) -> Dict[str, Any]:
        """基于真实研报检索内容生成快速结构化分析，避免本地 LLM 超时阻断主流程。"""
        title = str(report_metadata.get("title") or search_results[0].get("title") or "研报")
        text = report_content or str(report_metadata.get("summary") or "")
        rating = "增持"
        for candidate in ("买入", "增持", "推荐", "中性", "持有", "减持", "卖出"):
            if candidate in text or candidate in title:
                rating = candidate
                break

        positive_keywords = ["增长", "提升", "亮眼", "加速", "买入", "增持", "优势", "扩张", "盈利"]
        negative_keywords = ["下滑", "承压", "风险", "亏损", "下降", "竞争", "价格战"]
        positive_hits = sum(1 for keyword in positive_keywords if keyword in text)
        negative_hits = sum(1 for keyword in negative_keywords if keyword in text)
        sentiment = "正面" if positive_hits >= negative_hits else "中性"

        key_insights = []
        for raw_line in text.splitlines():
            line = raw_line.strip().strip("#").strip()
            if len(line) < 12 or line in key_insights:
                continue
            if any(keyword in line for keyword in ("比亚迪", "销量", "海外", "智能", "电池", "盈利", "竞争")):
                key_insights.append(line[:140])
            if len(key_insights) >= 5:
                break
        if not key_insights:
            key_insights = [f"研报《{title}》已命中真实向量检索结果，可作为本轮投资分析依据。"]

        risk_factors = []
        for raw_line in text.splitlines():
            line = raw_line.strip().strip("#").strip()
            if len(line) < 8 or line in risk_factors:
                continue
            if any(keyword in line for keyword in ("风险", "价格战", "竞争", "下滑", "承压")):
                risk_factors.append(line[:120])
            if len(risk_factors) >= 3:
                break
        if not risk_factors:
            risk_factors = ["需持续跟踪价格竞争、需求波动和海外扩张执行进度。"]

        best_score = max(
            [
                float(item.get("similarity_score") or item.get("relevance_score") or 0)
                for item in search_results
            ]
            or [0.0]
        )
        confidence = 0.76 if best_score > 0 else 0.68

        return {
            "investment_rating": {
                "rating": rating,
                "target_price": None,
                "current_price": None,
                "upside_potential": None,
            },
            "key_insights": key_insights,
            "industry_analysis": {
                "trend": "真实研报检索结果显示行业景气与竞争格局仍需结合销量、价格和智能化进展跟踪。",
                "market_outlook": "以研报内容为依据，新能源车需求和海外拓展仍是核心观察变量。",
            },
            "company_analysis": {
                "competitive_advantage": "研报重点覆盖公司销量、海外扩张、智能化或电池等经营变量。",
                "growth_drivers": key_insights[:3],
                "risk_factors": risk_factors,
            },
            "sentiment": {
                "overall": sentiment,
                "confidence": "medium-high" if confidence >= 0.75 else "medium",
                "score": confidence,
            },
            "relevance_to_query": max(best_score, 0.7),
            "confidence_score": confidence,
        }

    @staticmethod
    def _normalize_evidence_key(text: str) -> str:
        normalized = re.sub(r"\s+", "", str(text or ""))
        normalized = re.sub(r"[^\w\u4e00-\u9fff]", "", normalized)
        return normalized[:80].lower()

    @staticmethod
    def _looks_like_noise(text: str) -> bool:
        line = " ".join(str(text or "").split())
        if len(line) < 14:
            return True
        noise_markers = (
            "目录", "目次", "免责声明", "请务必阅读正文之后", "术语表",
            "_page_", "资料来源", "图表", "单位：", "![](", "重要提示",
            "年度报告", "半年度报告", "第一节", "span id=", "公司研究 |",
            "证券研究报告", "执业证书", "分析师", "请务必阅读", "[Table",
            "Table\\_", "Table_", "投资要点", "核心观点",
        )
        if any(marker in line for marker in noise_markers):
            return True
        low_information_patterns = (
            r"^研究\s+.*(?:HK|SZ|SH|CH|\d{6}).*$",
            r"^月\s*\d+\s*日晚.*(?:财报|公告).*$",
            r"^\d{4}\s*年\s*\d{1,2}\s*月\s*\d{1,2}\s*日.*(?:公司点评|目标价).*$",
            r"^年\s*\d{1,2}\s*月\s*\d{1,2}\s*日.*(?:公司点评|目标价).*$",
            r"^.*(?:买入|增持|推荐|优于大市)\(维持\).*$",
        )
        if any(re.fullmatch(pattern, line, flags=re.IGNORECASE) for pattern in low_information_patterns):
            return True
        if line.startswith("|") or line.endswith("|") or line.count("|") >= 3:
            return True
        return bool(re.fullmatch(r"[\d\W]+", line))

    @staticmethod
    def _clean_claim_seed(text: str) -> str:
        cleaned = re.sub(r"!\[[^\]]*\]\([^)]*\)", " ", str(text or ""))
        cleaned = re.sub(r"<[^>]+>", " ", cleaned)
        cleaned = re.sub(r"\s+", " ", cleaned)
        return cleaned.strip(" ：:；;。")

    @staticmethod
    def _split_claim_sentences(text: str) -> List[str]:
        compact = ResearchAgent._clean_claim_seed(text)
        compact = re.sub(r"^[◆■●\-\d\.\s]+", "", compact)
        parts = re.split(r"(?<=[。！？；;])\s*|(?<=\.)\s+", compact)
        return [part.strip(" ：:；;。") for part in parts if part.strip(" ：:；;。")]

    @classmethod
    def _compress_claim(cls, text: str, max_len: int = 86) -> str:
        sentences = [sentence for sentence in cls._split_claim_sentences(text) if not cls._looks_like_noise(sentence)]
        claim = sentences[0] if sentences else " ".join(str(text or "").split())
        claim = re.sub(r"^(公司|我们认为|报告认为|本报告认为|研报认为)[，,:：\s]*", "", claim)
        claim = claim.strip(" ：:；;。")
        if len(claim) <= max_len:
            return claim
        return claim[: max_len - 1].rstrip("，,；;、 ") + "…"

    @staticmethod
    def _metadata_text(metadata: Dict[str, Any], *keys: str) -> str:
        for key in keys:
            value = metadata.get(key)
            if value:
                return str(value)
        return ""

    @staticmethod
    def _claim_theme(text: str) -> str:
        theme_markers = {
            "盈利修复": ("盈利", "利润", "毛利", "费用", "业绩"),
            "海外扩张": ("海外", "出口", "全球", "欧洲", "东南亚"),
            "新品周期": ("新品", "车型", "产品", "周期", "发布"),
            "技术能力": ("技术", "智驾", "电池", "平台", "研发"),
            "价格竞争": ("价格战", "竞争", "降价", "份额"),
            "需求风险": ("需求", "销量", "不及预期", "回落"),
            "成本风险": ("成本", "原材料", "锂价", "承压"),
        }
        for theme, markers in theme_markers.items():
            if any(marker in text for marker in markers):
                return theme
        return "综合观点"

    @staticmethod
    def _is_company_specific(text: str, title: str, company_name: str) -> bool:
        if company_name and (company_name in text or company_name in title):
            return True
        return any(marker in text for marker in ("公司", "业绩", "盈利", "产品", "销量", "订单", "市占率", "毛利率"))

    @staticmethod
    def _format_evidence_claim(claim: str, source_title: str, publish_date: Optional[str]) -> str:
        if publish_date:
            return f"{claim}（来源：{source_title or '研报'}，{publish_date}）"
        return f"{claim}（来源：{source_title or '研报'}）"

    def _document_fallback_evidence(
        self,
        document: Dict[str, Any],
        positive_markers: tuple[str, ...],
        risk_markers: tuple[str, ...],
        company_name: str,
    ) -> Optional[Dict[str, Any]]:
        metadata = document.get("metadata", {}) or {}
        title = str(metadata.get("title") or document.get("title") or "研报")
        publish_date = metadata.get("publish_date")
        similarity = float(document.get("similarity_score") or document.get("relevance_score") or 0.0)
        seed = (
            self._metadata_text(metadata, "summary", "abstract", "key_points")
            or title
            or str(document.get("content") or "")[:260]
        )
        claim = self._compress_claim(seed, max_len=72)
        if not claim or self._looks_like_noise(claim):
            claim = self._compress_claim(title, max_len=72)
        if not claim:
            return None

        positive_hits = sum(marker in claim or marker in title for marker in positive_markers)
        risk_hits = sum(marker in claim or marker in title for marker in risk_markers)
        evidence_type = "risk" if risk_hits > positive_hits else "positive"
        company_bonus = 1.0 if self._is_company_specific(claim, title, company_name) else 0.0
        return {
            "claim": claim,
            "title": title,
            "publish_date": publish_date,
            "institution": metadata.get("institution"),
            "theme": self._claim_theme(claim),
            "score": max(positive_hits, risk_hits, 1) + similarity + company_bonus,
            "similarity_score": similarity,
            "report_id": metadata.get("report_id") or document.get("report_id"),
            "type": evidence_type,
        }

    def _generate_evidence_analysis(
        self,
        report_documents: List[Dict[str, Any]],
        user_query: str,
        company_name: str = "",
    ) -> Dict[str, Any]:
        if not report_documents:
            return {
                "investment_rating": {"rating": "未知", "target_price": None, "current_price": None, "upside_potential": None},
                "key_insights": [],
                "industry_analysis": {"trend": "暂无足够研报证据", "market_outlook": "暂无足够研报证据"},
                "company_analysis": {"competitive_advantage": "暂无足够研报证据", "growth_drivers": [], "risk_factors": []},
                "conflicting_views": [],
                "sentiment": {"overall": "neutral", "confidence": "low", "score": 0.0},
                "relevance_to_query": 0.0,
                "confidence_score": 0.0,
                "evidence_items": [],
            }

        positive_markers = ("增长", "提升", "改善", "稳健", "领先", "突破", "扩张", "出海", "盈利", "份额", "订单", "回暖")
        risk_markers = ("风险", "承压", "下滑", "亏损", "波动", "价格战", "竞争加剧", "不及预期", "压力", "拖累", "下降", "回落")
        query_tokens = [token for token in re.split(r"[\s,，。；;、]+", user_query or "") if len(token) >= 2]
        positive_candidates: List[Dict[str, Any]] = []
        risk_candidates: List[Dict[str, Any]] = []
        evidence_items: List[Dict[str, Any]] = []
        rating_votes: Dict[str, float] = {}
        seen_claims = set()

        for document in report_documents:
            metadata = document.get("metadata", {})
            content = str(document.get("content") or "")
            title = str(metadata.get("title") or "研报")
            publish_date = metadata.get("publish_date")
            similarity = float(document.get("similarity_score") or document.get("relevance_score") or 0.0)
            report_type = str(metadata.get("report_type") or "")
            report_type_bonus = 1.0 if "个股研报" in report_type else 0.0
            for rating in ("强烈推荐", "买入", "推荐", "增持", "跑赢行业", "持有", "中性", "减持", "卖出"):
                if rating in title or rating in content[:1500]:
                    rating_votes[rating] = rating_votes.get(rating, 0.0) + max(similarity, 0.35)
                    break

            for block in re.split(r"\n{2,}", content):
                compact = " ".join(part.strip().strip("#").strip() for part in block.splitlines() if part.strip())
                if self._looks_like_noise(compact):
                    continue
                for sentence in self._split_claim_sentences(compact):
                    claim = self._compress_claim(sentence)
                    if not claim or self._looks_like_noise(claim):
                        continue
                    normalized = self._normalize_evidence_key(claim)
                    if not normalized or normalized in seen_claims:
                        continue
                    seen_claims.add(normalized)
                    positive_hits = sum(marker in claim for marker in positive_markers)
                    risk_hits = sum(marker in claim for marker in risk_markers)
                    if not positive_hits and not risk_hits:
                        continue
                    query_bonus = sum(token in claim for token in query_tokens)
                    company_bonus = 1.0 if self._is_company_specific(claim, title, company_name) else 0.0
                    item = {
                        "claim": claim,
                        "title": title,
                        "publish_date": publish_date,
                        "institution": metadata.get("institution"),
                        "theme": self._claim_theme(claim),
                        "score": max(positive_hits, risk_hits) + query_bonus + similarity + company_bonus + report_type_bonus,
                        "similarity_score": similarity,
                        "report_id": metadata.get("report_id") or document.get("report_id"),
                    }
                    if positive_hits:
                        positive_candidates.append(item)
                    if risk_hits:
                        risk_candidates.append(item)

        def _pick_diverse(candidates: List[Dict[str, Any]], limit: int) -> List[Dict[str, Any]]:
            candidates = sorted(candidates, key=lambda item: item["score"], reverse=True)
            picked: List[Dict[str, Any]] = []
            used_themes = set()
            for item in candidates:
                theme = item.get("theme") or "综合观点"
                if theme in used_themes and len(picked) < max(2, limit - 1):
                    continue
                picked.append(item)
                used_themes.add(theme)
                if len(picked) >= limit:
                    return picked
            for item in candidates:
                if item not in picked:
                    picked.append(item)
                    if len(picked) >= limit:
                        return picked
            return picked

        fallback_items: List[Dict[str, Any]] = []
        for document in report_documents:
            fallback_item = self._document_fallback_evidence(
                document=document,
                positive_markers=positive_markers,
                risk_markers=risk_markers,
                company_name=company_name,
            )
            if not fallback_item:
                continue
            normalized = self._normalize_evidence_key(fallback_item["claim"])
            if not normalized or normalized in seen_claims:
                continue
            seen_claims.add(normalized)
            fallback_items.append(fallback_item)

        for item in fallback_items:
            if item.get("type") == "risk":
                risk_candidates.append(item)
            else:
                positive_candidates.append(item)

        selected_positive = _pick_diverse(positive_candidates, 5)
        selected_risks = _pick_diverse(risk_candidates, 4)
        key_insights = [self._format_evidence_claim(item["claim"], item["title"], item.get("publish_date")) for item in selected_positive]
        risk_factors = [self._format_evidence_claim(item["claim"], item["title"], item.get("publish_date")) for item in selected_risks]

        if not key_insights and fallback_items:
            key_insights = [
                self._format_evidence_claim(item["claim"], item["title"], item.get("publish_date"))
                for item in fallback_items[:3]
            ]
        if not key_insights:
            first_meta = report_documents[0].get("metadata", {})
            title = str(first_meta.get("title") or "已命中真实研报")
            key_insights = [self._format_evidence_claim(self._compress_claim(title, max_len=72), title, first_meta.get("publish_date"))]
        if not risk_factors:
            first_meta = report_documents[0].get("metadata", {})
            risk_factors = [self._format_evidence_claim("当前命中研报未集中披露明确风险条目，仍需跟踪需求波动、价格竞争和执行进度", str(first_meta.get("title") or "研报"), first_meta.get("publish_date"))]

        for item in selected_positive[:3]:
            evidence_items.append({**{key: item.get(key) for key in ("claim", "theme", "report_id", "title", "publish_date", "institution", "similarity_score")}, "type": "positive"})
        for item in selected_risks[:3]:
            evidence_items.append({**{key: item.get(key) for key in ("claim", "theme", "report_id", "title", "publish_date", "institution", "similarity_score")}, "type": "risk"})
        if not evidence_items:
            for item in fallback_items[:5]:
                evidence_items.append({**{key: item.get(key) for key in ("claim", "theme", "report_id", "title", "publish_date", "institution", "similarity_score")}, "type": item.get("type") or "positive"})
        if not evidence_items and key_insights:
            first_meta = report_documents[0].get("metadata", {})
            evidence_items.append({
                "claim": self._compress_claim(key_insights[0].split("（来源：", 1)[0], max_len=72),
                "theme": "综合观点",
                "report_id": first_meta.get("report_id") or report_documents[0].get("report_id"),
                "title": first_meta.get("title") or "研报",
                "publish_date": first_meta.get("publish_date"),
                "institution": first_meta.get("institution"),
                "similarity_score": report_documents[0].get("similarity_score"),
                "type": "positive",
            })

        positive_themes = {item.get("theme") for item in selected_positive}
        risk_themes = {item.get("theme") for item in selected_risks}
        conflicting_views = [
            f"{theme}同时存在正向证据与风险提示，需结合后续业绩兑现继续验证。"
            for theme in sorted(positive_themes & risk_themes)
            if theme and theme != "综合观点"
        ][:3]

        rating = sorted(rating_votes.items(), key=lambda item: item[1], reverse=True)[0][0] if rating_votes else "中性"
        best_score = max(float(document.get("similarity_score") or document.get("relevance_score") or 0.0) for document in report_documents)
        confidence = min(0.92, 0.56 + 0.07 * min(len(report_documents), 5) + min(best_score, 0.2) + (0.05 if evidence_items else 0))
        sentiment_score = len(selected_positive) - len(selected_risks) * 0.8
        sentiment = "positive" if sentiment_score >= 1.2 else "negative" if sentiment_score <= -1.2 else "neutral"
        source_titles = [str(document.get("metadata", {}).get("title") or "研报") for document in report_documents[:2]]
        source_dates = [str(document.get("metadata", {}).get("publish_date") or "") for document in report_documents if document.get("metadata", {}).get("publish_date")]

        return {
            "investment_rating": {"rating": rating, "target_price": None, "current_price": None, "upside_potential": None},
            "key_insights": key_insights,
            "industry_analysis": {
                "trend": f"综合 {len(report_documents)} 篇研报，行业景气与竞争格局仍围绕需求修复、价格竞争和海外扩张展开。",
                "market_outlook": f"当前主要证据来自《{' / '.join(source_titles)}》等研报，{max(source_dates) if source_dates else '近期'}观点更关注盈利修复与结构性分化。",
            },
            "company_analysis": {"competitive_advantage": key_insights[0], "growth_drivers": key_insights[:3], "risk_factors": risk_factors},
            "conflicting_views": conflicting_views,
            "sentiment": {"overall": sentiment, "confidence": "high" if confidence >= 0.82 else "medium-high" if confidence >= 0.72 else "medium", "score": confidence},
            "relevance_to_query": max(best_score, 0.72 if query_tokens else 0.68),
            "confidence_score": confidence,
            "evidence_items": evidence_items,
        }

    @staticmethod
    def _as_plain_dict(value: Any) -> Dict[str, Any]:
        if not value:
            return {}
        if isinstance(value, dict):
            return dict(value)
        if hasattr(value, "model_dump"):
            return value.model_dump()
        if hasattr(value, "dict"):
            return value.dict()
        return {}

    @staticmethod
    def _read_chunk_text(chunk: Any) -> str:
        if isinstance(chunk, dict):
            return str(chunk.get("content") or "").strip()
        return str(getattr(chunk, "content", "") or "").strip()

    def _build_report_document(
        self,
        search_result: Dict[str, Any],
        metadata: Any,
        content: Any,
    ) -> Optional[Dict[str, Any]]:
        """Build a usable evidence document even when full report chunks are unavailable."""
        report_id = search_result.get("report_id")
        metadata_dict = self._as_plain_dict(metadata)
        metadata_dict.setdefault("report_id", str(report_id) if report_id is not None else "")

        for key in ("title", "source", "publish_date", "report_type", "company_code", "company_name"):
            if not metadata_dict.get(key) and search_result.get(key):
                metadata_dict[key] = search_result.get(key)
        if not metadata_dict.get("institution") and search_result.get("source"):
            metadata_dict["institution"] = search_result.get("source")
        if not metadata_dict.get("summary") and search_result.get("content"):
            metadata_dict["summary"] = search_result.get("content")

        text_parts: List[str] = []
        content_dict = self._as_plain_dict(content)
        raw_chunks = content_dict.get("chunks") if content_dict else getattr(content, "chunks", None)
        if isinstance(raw_chunks, list):
            text_parts.extend(self._read_chunk_text(chunk) for chunk in raw_chunks)

        for key in ("full_text", "abstract", "summary"):
            value = content_dict.get(key) if content_dict else getattr(content, key, None)
            if isinstance(value, str) and value.strip():
                text_parts.append(value.strip())

        for key in ("content", "content_snippet", "summary", "title"):
            value = search_result.get(key)
            if isinstance(value, str) and value.strip():
                text_parts.append(value.strip())

        for key in ("summary", "title"):
            value = metadata_dict.get(key)
            if isinstance(value, str) and value.strip():
                text_parts.append(value.strip())

        seen = set()
        deduped_parts = []
        for part in text_parts:
            normalized = re.sub(r"\s+", " ", part).strip()
            if not normalized or normalized in seen:
                continue
            seen.add(normalized)
            deduped_parts.append(part)

        content_text = "\n".join(deduped_parts).strip()
        if not content_text:
            return None

        return {
            "report_id": report_id,
            "metadata": metadata_dict,
            "content": content_text,
            "similarity_score": float(
                search_result.get("score")
                or search_result.get("similarity_score")
                or search_result.get("relevance_score")
                or 0.0
            ),
        }
    
    def _log_step(self, state: GraphState, action: str, input_data: str, output_data: str, duration_ms: int):
        """记录执行步骤"""
        self.step_count += 1
        step = AgentStep(
            step_number=self.step_count,
            agent_name="ResearchAgent",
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
        query: str,
        state: Optional[GraphState] = None
    ) -> Dict[str, Any]:
        """
        执行研报分析
        
        Args:
            company_code: 企业代码
            company_name: 企业名称
            query: 用户查询
            state: 可选的GraphState
        
        Returns:
            分析结果
        """
        start_time = time.time()
        
        print(f"[ResearchAgent] 开始研报分析 {company_name}({company_code})...")
        query_intent = detect_query_intent(query)
        
        try:
            # 步骤1: 检索相关研报
            print(f"[ResearchAgent] 检索研报...")
            search_results = await self._search_research_reports(
                query=query,
                company_code=company_code,
                top_k=8
            )
            
            if not search_results:
                print(f"[ResearchAgent] 未找到相关研报")
                return {
                    "company_code": company_code,
                    "error": "未找到相关研报",
                    "overall_assessment": "未知",
                    "confidence_score": 0.0
                }
            
            print(f"[ResearchAgent] 找到 {len(search_results)} 篇相关研报")
            
            # 步骤2: 获取多篇研报内容
            report_documents: List[Dict[str, Any]] = []
            for result in search_results:
                report_id = result.get("report_id")
                if report_id is None:
                    continue

                metadata = await self.data_service.get_report_metadata(report_id)
                content = await self.data_service.get_report_content(report_id)
                document = self._build_report_document(result, metadata, content)
                if document:
                    report_documents.append(document)

            if not report_documents:
                raise Exception("无法获取研报内容")

            primary_report = report_documents[0]
            report_id = primary_report["report_id"]
            report_metadata = primary_report["metadata"]
            content_text = "\n\n".join(document["content"][:1800] for document in report_documents)
            
            # 步骤4: 调用LLM分析 (mock模式下跳过)
            if self.use_mock:
                print(f"[ResearchAgent] Mock模式：跳过LLM调用，使用模拟分析结果...")
                llm_analysis = self._generate_mock_analysis(report_metadata)
            elif os.getenv("RESEARCH_LLM_ENABLED", "false").lower() not in {"1", "true", "yes"}:
                print(f"[ResearchAgent] 使用多篇证据化摘要，跳过本地 LLM 长耗时调用")
                llm_analysis = self._generate_evidence_analysis(
                    report_documents=report_documents,
                    user_query=query,
                    company_name=company_name,
                )
            else:
                print(f"[ResearchAgent] 调用LLM分析研报...")
                prompt = self._build_analysis_prompt(
                    report_metadata=report_metadata,
                    report_content=content_text,
                    user_query=query
                )
                llm_response = self._call_ollama(prompt, temperature=0.3)
                llm_analysis = self._parse_llm_response(llm_response)

            query_response = build_domain_query_response(query, company_name, "研报分析")
            query_relevance = compute_query_relevance(
                query,
                [
                    report_metadata.get("title", ""),
                    content_text[:2000],
                    *(llm_analysis.get("key_insights", []) or []),
                    *(llm_analysis.get("company_analysis", {}).get("risk_factors", []) or []),
                    query_response,
                ],
            )
            
            source_reports = [
                {
                    "report_id": document["report_id"],
                    "title": document["metadata"].get("title"),
                    "institution": document["metadata"].get("institution"),
                    "publish_date": document["metadata"].get("publish_date"),
                    "similarity_score": document.get("similarity_score"),
                }
                for document in report_documents[:5]
            ]
            source_dates = [str(item.get("publish_date")) for item in source_reports if item.get("publish_date")]

            # 步骤5: 整合结果
            analysis_result = {
                "company_code": company_code,
                "company_name": company_name,
                "analysis_type": "research_analysis",
                "source_reports": source_reports,
                "llm_analysis": llm_analysis,
                "investment_rating": llm_analysis.get("investment_rating", {}),
                "key_insights": llm_analysis.get("key_insights", []),
                "industry_analysis": llm_analysis.get("industry_analysis", {}),
                "company_analysis": llm_analysis.get("company_analysis", {}),
                "sentiment": llm_analysis.get("sentiment", {}),
                "overall_assessment": llm_analysis.get("sentiment", {}).get("overall", "neutral"),
                "confidence_score": llm_analysis.get("confidence_score", 0.7),
                "relevance_to_query": llm_analysis.get("relevance_to_query", 0.7),
                "risk_factors": llm_analysis.get("company_analysis", {}).get("risk_factors", []),
                "evidence_items": llm_analysis.get("evidence_items", []),
                "conflicting_views": llm_analysis.get("conflicting_views", []),
                "data_sources": (
                    [
                        *(f"research_report:{item['report_id']}" for item in source_reports),
                        "mock_research_data_service",
                        "mock_research_analysis",
                    ]
                    if self.use_mock
                    else [
                        *(f"research_report:{item['report_id']}" for item in source_reports),
                        "local_chroma_vector_search",
                        "PostgreSQL research_reports",
                    ]
                ),
                "mock_used": self.use_mock,
                "degradation_status": "degraded" if self.use_mock else "normal",
                "data_date": max(source_dates) if source_dates else report_metadata.get("publish_date") or datetime.now().date().isoformat(),
                "assumptions": [f"本轮分析综合了 {len(source_reports)} 篇命中研报，未命中的外部报告不会进入本轮判断。"],
                "alternative_views": ["若后续补充更新日期更近、观点冲突更强的研报，情绪判断和评级可能变化。"],
                "scenarios": ["base: 以当前多篇研报共识作为基础情景", "downside: 价格竞争与需求波动超预期", "upside: 海外扩张、盈利修复或技术兑现超预期"],
                "user_query": query,
                "query_focus": query_intent["focus"],
                "query_response": query_response,
                "query_relevance": max(llm_analysis.get("relevance_to_query", 0.0), query_relevance),
            }
            
            # 生成摘要
            sentiment = analysis_result["overall_assessment"]
            key_points_count = len(analysis_result["key_insights"])
            summary = f"研报分析完成。{company_name}共综合{len(source_reports)}篇研报，当前整体情绪为{sentiment}，提取{key_points_count}条证据化观点。"
            if query_response:
                summary += f" 针对问题的回答：{query_response}"
            
            analysis_result["summary"] = summary
            
            # 记录执行步骤
            duration_ms = int((time.time() - start_time) * 1000)
            if state:
                report_refs = ",".join(str(item["report_id"]) for item in source_reports[:3])
                self._log_step(
                    state=state,
                    action="research_analysis",
                    input_data=f"企业: {company_code}, 问题: {query or '通用分析'}, 研报: {report_refs}",
                    output_data=summary,
                    duration_ms=duration_ms
                )
            
            print(f"[ResearchAgent] 分析完成，耗时 {duration_ms}ms")
            
            return analysis_result
            
        except Exception as e:
            error_msg = f"研报分析失败: {str(e)}"
            print(f"[ResearchAgent] {error_msg}")
            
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
        import asyncio
        
        company_codes = state.get("company_codes", [])
        query = state.get("query", "")
        
        if not company_codes:
            state["error"] = "未指定企业代码"
            state["status"] = TaskStatus.FAILED
            return state
        
        company_code = company_codes[0]
        company_name = self._get_company_name(company_code)
        
        # 执行分析（使用asyncio运行异步方法）
        result = asyncio.run(self.analyze(
            company_code=company_code,
            company_name=company_name,
            query=query,
            state=state
        ))
        
        # 更新状态
        state["research_analysis"] = result
        state["research_summary"] = result.get("summary", "")
        
        return state
    
    def _get_company_name(self, company_code: str) -> str:
        """Resolve company name from the shared catalog."""
        return get_company_name(company_code)


# 便捷函数
def create_research_agent(model_name: str = None, use_mock: bool = True) -> ResearchAgent:
    """创建研报Agent实例"""
    return ResearchAgent(model_name=model_name, use_mock=use_mock)


async def analyze_research_report(
    company_code: str,
    company_name: str,
    query: str,
    model_name: str = None
) -> Dict[str, Any]:
    """
    便捷函数：分析研报
    
    Args:
        company_code: 企业代码
        company_name: 企业名称
        query: 查询
        model_name: 模型名称
    
    Returns:
        分析结果
    """
    agent = ResearchAgent(model_name=model_name, use_mock=True)
    return await agent.analyze(company_code, company_name, query)
