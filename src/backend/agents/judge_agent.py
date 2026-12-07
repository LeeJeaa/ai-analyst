"""
主控判官Agent V2
优化争议解决机制，实现证据强度评分和加权仲裁
支持多轮争议迭代和置信度阈值判断
"""
import calendar
import json
import time
from typing import Dict, Any, List, Optional, Tuple
from datetime import datetime
from collections import Counter
from dataclasses import dataclass, field
from enum import Enum

from src.backend.agents.query_focus import build_domain_query_response, compute_query_relevance, detect_query_intent
from src.backend.core.config import settings
from src.backend.graph.state import GraphState, TaskStatus, AgentStep, Conflict
from src.backend.services.company_catalog import get_company_name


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


class EvidenceSource(Enum):
    """证据来源类型"""
    FINANCIAL_STATEMENT = "financial_statement"  # 财务报表（最可靠）
    AUDIT_REPORT = "audit_report"                # 审计报告
    RESEARCH_REPORT = "research_report"          # 研报
    MACRO_DATA = "macro_data"                    # 宏观数据
    INDUSTRY_DATA = "industry_data"              # 行业数据
    NEWS = "news"                                # 新闻
    EXPERT_OPINION = "expert_opinion"            # 专家观点


@dataclass
class EvidenceScore:
    """证据评分结构"""
    source_quality: float = 0.0      # 来源质量 (0-1)
    data_recency: float = 0.0        # 数据时效性 (0-1)
    methodology_rigor: float = 0.0   # 方法论严谨性 (0-1)
    cross_validation: float = 0.0    # 交叉验证程度 (0-1)
    sample_size: float = 0.0         # 样本量充足度 (0-1)

    @property
    def overall_score(self) -> float:
        """计算综合证据强度分数"""
        weights = {
            'source_quality': 0.30,
            'data_recency': 0.20,
            'methodology_rigor': 0.25,
            'cross_validation': 0.15,
            'sample_size': 0.10
        }
        total = (
            self.source_quality * weights['source_quality'] +
            self.data_recency * weights['data_recency'] +
            self.methodology_rigor * weights['methodology_rigor'] +
            self.cross_validation * weights['cross_validation'] +
            self.sample_size * weights['sample_size']
        )
        return round(min(max(total, 0.0), 1.0), 4)


@dataclass
class AgentEvidence:
    """Agent的证据信息"""
    agent_name: str
    assessment: str
    confidence: float
    evidence_score: EvidenceScore
    supporting_data: List[Dict] = field(default_factory=list)
    key_claims: List[str] = field(default_factory=list)


@dataclass
class DisputeRound:
    """争议轮次记录"""
    round_number: int
    conflicts: List[Conflict]
    agent_evidence: Dict[str, AgentEvidence]
    resolution: Optional[str] = None
    confidence: float = 0.0
    resolved: bool = False


class JudgeAgentV2:
    """
    主控判官Agent V2
    实现优化的争议解决机制：
    1. 证据强度评分机制
    2. 加权仲裁算法
    3. 多轮争议迭代
    4. 置信度阈值判断
    """

    # 证据来源质量评分标准
    SOURCE_QUALITY_SCORES = {
        EvidenceSource.FINANCIAL_STATEMENT: 0.95,
        EvidenceSource.AUDIT_REPORT: 0.90,
        EvidenceSource.MACRO_DATA: 0.85,
        EvidenceSource.RESEARCH_REPORT: 0.75,
        EvidenceSource.INDUSTRY_DATA: 0.70,
        EvidenceSource.NEWS: 0.50,
        EvidenceSource.EXPERT_OPINION: 0.60
    }

    # Agent基础权重配置
    AGENT_BASE_WEIGHTS = {
        'FinancialAgent': 1.2,    # 财务数据更客观
        'ResearchAgent': 1.0,
        'MacroAgent': 1.0
    }

    # 置信度阈值配置
    CONFIDENCE_THRESHOLDS = {
        'high': 0.80,      # 高置信度阈值
        'medium': 0.60,    # 中等置信度阈值
        'low': 0.40,       # 低置信度阈值
        'minimum': 0.50    # 最低可接受置信度
    }

    # 最大争议迭代轮数
    MAX_DISPUTE_ROUNDS = 3

    def __init__(self, model_name: str = None):
        """
        初始化判官Agent V2

        Args:
            model_name: Ollama模型名称
        """
        self.model_name = model_name or settings.OLLAMA_MODEL
        self.ollama_base_url = settings.OLLAMA_BASE_URL
        self.step_count = 0
        self.dispute_history: List[DisputeRound] = []

        # 系统Prompt V2 - 增强争议解决指导
        self.system_prompt = """你是一位资深的投资决策专家，负责整合多Agent分析结果并解决争议。

裁决原则（按优先级排序）：
1. 证据强度优先：证据强度高的Agent结论优先采信
2. 财务数据优先：财务Agent的数据客观性权重更高
3. 一致性原则：采信多数Agent的共同结论
4. 风险提示：必须考虑所有Agent提出的风险
5. 不确定性承认：置信度低时明确说明不确定性

争议解决策略：
- 当证据强度差异 > 0.2 时，采信证据更强的Agent
- 当证据强度相近时，采用加权投票
- 当置信度 < 0.5 时，标记为"需要更多信息"

输出要求：
- 以JSON格式输出裁决结果
- 说明争议点和解决方案
- 给出置信度评分 (0-1)
- 提供明确的投资建议
- 列出关键证据支持"""

    def _call_ollama(self, prompt: str, temperature: float = 0.2) -> str:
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

    def _calculate_evidence_score(
        self,
        agent_name: str,
        analysis: Dict[str, Any]
    ) -> EvidenceScore:
        """
        计算证据强度评分

        评分维度：
        1. 来源质量 (30%): 数据来源的可靠性
        2. 数据时效性 (20%): 数据的更新程度
        3. 方法论严谨性 (25%): 分析方法的科学性
        4. 交叉验证 (15%): 是否有多源验证
        5. 样本量 (10%): 数据样本的充足程度

        Args:
            agent_name: Agent名称
            analysis: 分析结果

        Returns:
            EvidenceScore对象
        """
        score = EvidenceScore()

        # 根据Agent类型设置基础来源质量
        if agent_name == "FinancialAgent":
            score.source_quality = self.SOURCE_QUALITY_SCORES[EvidenceSource.FINANCIAL_STATEMENT]
            score.methodology_rigor = 0.90  # 财务分析方法成熟
            score.sample_size = 0.85        # 财务报表数据完整
        elif agent_name == "ResearchAgent":
            score.source_quality = self.SOURCE_QUALITY_SCORES[EvidenceSource.RESEARCH_REPORT]
            score.methodology_rigor = 0.75
            score.sample_size = 0.70
        elif agent_name == "MacroAgent":
            score.source_quality = self.SOURCE_QUALITY_SCORES[EvidenceSource.MACRO_DATA]
            score.methodology_rigor = 0.80
            score.sample_size = 0.80
        else:
            score.source_quality = 0.60
            score.methodology_rigor = 0.70
            score.sample_size = 0.60

        # 从分析结果中提取时效性信息
        data_date = analysis.get("data_date", "")
        if data_date:
            data_dt = _parse_business_datetime(data_date)
            if data_dt:
                days_old = (datetime.now() - data_dt.replace(tzinfo=None)).days if data_dt.tzinfo else (datetime.now() - data_dt).days
                if days_old <= 30:
                    score.data_recency = 0.95
                elif days_old <= 90:
                    score.data_recency = 0.80
                elif days_old <= 180:
                    score.data_recency = 0.60
                else:
                    score.data_recency = 0.40
            else:
                score.data_recency = 0.70
        else:
            score.data_recency = 0.70  # 默认中等时效性

        # 交叉验证程度：检查是否有多个数据源支持
        data_sources = analysis.get("data_sources", [])
        if len(data_sources) >= 3:
            score.cross_validation = 0.90
        elif len(data_sources) == 2:
            score.cross_validation = 0.75
        elif len(data_sources) == 1:
            score.cross_validation = 0.50
        else:
            score.cross_validation = 0.60

        return score

    def _calculate_weighted_confidence(
        self,
        agent_evidence: Dict[str, AgentEvidence]
    ) -> Dict[str, float]:
        """
        计算加权置信度

        公式: 加权置信度 = 基础置信度 × 证据强度 × Agent权重

        Args:
            agent_evidence: 各Agent的证据信息

        Returns:
            各Agent的加权置信度字典
        """
        weighted_confidences = {}

        for agent_name, evidence in agent_evidence.items():
            base_weight = self.AGENT_BASE_WEIGHTS.get(agent_name, 1.0)
            evidence_strength = evidence.evidence_score.overall_score

            # 加权计算
            weighted_conf = evidence.confidence * evidence_strength * base_weight
            weighted_confidences[agent_name] = round(min(weighted_conf, 1.0), 4)

        return weighted_confidences

    def _detect_conflicts_v2(
        self,
        financial_analysis: Dict[str, Any],
        research_analysis: Dict[str, Any],
        macro_analysis: Dict[str, Any]
    ) -> Tuple[List[Conflict], Dict[str, AgentEvidence]]:
        """
        V2争议识别 - 增强版，包含证据强度评估

        Args:
            financial_analysis: 财务分析结果
            research_analysis: 研报分析结果
            macro_analysis: 宏观分析结果

        Returns:
            (争议列表, Agent证据字典)
        """
        conflicts = []
        agent_evidence = {}

        # 标准化评估
        def normalize_assessment(assessment: str) -> str:
            if not assessment:
                return "未知"
            assessment = str(assessment).lower()
            if assessment in ["正面", "positive", "good", "bullish"]:
                return "正面"
            elif assessment in ["负面", "negative", "bad", "bearish"]:
                return "负面"
            else:
                return "中性"

        # 获取各Agent评估
        fin_assessment = normalize_assessment(
            financial_analysis.get("overall_assessment", "未知")
        )
        res_assessment = normalize_assessment(
            research_analysis.get("overall_assessment", "未知")
        )
        mac_assessment = normalize_assessment(
            macro_analysis.get("overall_impact", "未知")
        )

        # 获取置信度
        fin_conf = financial_analysis.get("confidence_score", 0.8)
        res_conf = research_analysis.get("confidence_score", 0.7)
        mac_conf = macro_analysis.get("confidence_score", 0.7)

        # 计算证据强度评分
        fin_evidence = self._calculate_evidence_score("FinancialAgent", financial_analysis)
        res_evidence = self._calculate_evidence_score("ResearchAgent", research_analysis)
        mac_evidence = self._calculate_evidence_score("MacroAgent", macro_analysis)

        # 构建Agent证据对象
        agent_evidence["FinancialAgent"] = AgentEvidence(
            agent_name="FinancialAgent",
            assessment=fin_assessment,
            confidence=fin_conf,
            evidence_score=fin_evidence,
            supporting_data=financial_analysis.get("key_findings", []),
            key_claims=financial_analysis.get("risk_factors", [])
        )
        agent_evidence["ResearchAgent"] = AgentEvidence(
            agent_name="ResearchAgent",
            assessment=res_assessment,
            confidence=res_conf,
            evidence_score=res_evidence,
            supporting_data=research_analysis.get("key_insights", []),
            key_claims=research_analysis.get("risk_factors", [])
        )
        agent_evidence["MacroAgent"] = AgentEvidence(
            agent_name="MacroAgent",
            assessment=mac_assessment,
            confidence=mac_conf,
            evidence_score=mac_evidence,
            supporting_data=macro_analysis.get("key_indicators", []),
            key_claims=macro_analysis.get("risk_factors", [])
        )

        # 检查整体评估分歧
        assessments = [fin_assessment, res_assessment, mac_assessment]
        unique_assessments = set(a for a in assessments if a != "未知")

        if len(unique_assessments) > 1:
            # 存在分歧，创建详细冲突记录
            conflict_views = []
            evidence_strength = {}

            for agent_name, evidence in agent_evidence.items():
                if evidence.assessment != "未知":
                    conflict_views.append(
                        f"{agent_name}: {evidence.assessment} "
                        f"(置信度: {evidence.confidence:.2f}, "
                        f"证据强度: {evidence.evidence_score.overall_score:.2f})"
                    )
                    evidence_strength[agent_name] = evidence.evidence_score.overall_score

            conflicts.append(Conflict(
                conflict_id=f"conflict_assessment_{len(conflicts)+1}",
                agents_involved=["FinancialAgent", "ResearchAgent", "MacroAgent"],
                conflicting_claims=conflict_views,
                evidence_strength=evidence_strength,
                resolution=None,
                resolved=False
            ))

        # 检查风险因素分歧
        fin_risks = set(financial_analysis.get("risk_factors", []))
        res_risks = set(research_analysis.get("risk_factors", []))
        mac_risks = set(macro_analysis.get("risk_factors", []))

        all_risks = fin_risks | res_risks | mac_risks
        common_risks = fin_risks & res_risks & mac_risks

        if len(all_risks) > len(common_risks) + 2:  # 存在显著分歧
            risk_conflict_views = []
            if fin_risks - common_risks:
                risk_conflict_views.append(f"财务Agent识别: {list(fin_risks - common_risks)[:2]}")
            if res_risks - common_risks:
                risk_conflict_views.append(f"研报Agent识别: {list(res_risks - common_risks)[:2]}")
            if mac_risks - common_risks:
                risk_conflict_views.append(f"宏观Agent识别: {list(mac_risks - common_risks)[:2]}")

            conflicts.append(Conflict(
                conflict_id=f"conflict_risk_{len(conflicts)+1}",
                agents_involved=["FinancialAgent", "ResearchAgent", "MacroAgent"],
                conflicting_claims=risk_conflict_views,
                evidence_strength={
                    "FinancialAgent": fin_evidence.overall_score,
                    "ResearchAgent": res_evidence.overall_score,
                    "MacroAgent": mac_evidence.overall_score
                },
                resolution=None,
                resolved=False
            ))

        return conflicts, agent_evidence

    def _normalize_legacy_assessment(self, assessment: Any) -> str:
        """Normalize legacy judge labels used by older tests and callers."""
        if not assessment:
            return "中性"

        value = str(assessment).strip().lower()
        if value in {"正面", "positive", "good", "bullish", "看好"}:
            return "正面"
        if value in {"负面", "negative", "bad", "bearish", "看空"}:
            return "负面"
        return "中性"

    def _detect_conflicts(
        self,
        financial_analysis: Dict[str, Any],
        research_analysis: Dict[str, Any],
        macro_analysis: Dict[str, Any]
    ) -> List[Conflict]:
        """Backward-compatible conflict API retained for legacy integration tests."""
        conflicts, _ = self._detect_conflicts_v2(
            financial_analysis,
            research_analysis,
            macro_analysis,
        )
        return conflicts

    def _majority_vote(
        self,
        financial_analysis: Dict[str, Any],
        research_analysis: Dict[str, Any],
        macro_analysis: Dict[str, Any]
    ) -> Tuple[str, float]:
        """Backward-compatible majority vote API retained for legacy callers."""
        votes = [
            self._normalize_legacy_assessment(financial_analysis.get("overall_assessment")),
            self._normalize_legacy_assessment(research_analysis.get("overall_assessment")),
            self._normalize_legacy_assessment(macro_analysis.get("overall_impact")),
        ]
        confidences = [
            float(financial_analysis.get("confidence_score", 0.7) or 0.0),
            float(research_analysis.get("confidence_score", 0.7) or 0.0),
            float(macro_analysis.get("confidence_score", 0.7) or 0.0),
        ]

        vote_counts = Counter(votes)
        majority, count = vote_counts.most_common(1)[0]
        agreeing_confidences = [
            confidence for vote, confidence in zip(votes, confidences)
            if vote == majority
        ]
        base_confidence = sum(agreeing_confidences) / len(agreeing_confidences)
        consensus_bonus = 0.15 if count == len(votes) else 0.0

        return majority, round(min(base_confidence + consensus_bonus, 0.95), 4)

    def _weighted_arbitration(
        self,
        agent_evidence: Dict[str, AgentEvidence],
        weighted_confidences: Dict[str, float]
    ) -> Tuple[str, float, str]:
        """
        V2加权仲裁算法

        基于证据强度和加权置信度的智能仲裁

        Args:
            agent_evidence: Agent证据信息
            weighted_confidences: 加权置信度

        Returns:
            (最终结论, 综合置信度, 仲裁理由)
        """
        # 评估到分数映射
        assessment_scores = {
            '正面': 1.0,
            'positive': 1.0,
            '中性': 0.5,
            'neutral': 0.5,
            '负面': 0.0,
            'negative': 0.0,
            '未知': 0.5
        }

        # 计算加权得分
        weighted_sum = 0.0
        total_weight = 0.0
        max_evidence_diff = 0.0

        # 找出证据强度最高和最低的Agent
        evidence_scores = {
            name: ev.evidence_score.overall_score
            for name, ev in agent_evidence.items()
        }
        if evidence_scores:
            max_evidence_diff = max(evidence_scores.values()) - min(evidence_scores.values())

        for agent_name, evidence in agent_evidence.items():
            assessment = evidence.assessment
            score = assessment_scores.get(assessment, 0.5)
            weight = weighted_confidences.get(agent_name, 0.5)

            weighted_sum += score * weight
            total_weight += weight

        # 计算最终分数
        if total_weight > 0:
            final_score = weighted_sum / total_weight
        else:
            final_score = 0.5

        # 映射回结论
        if final_score > 0.65:
            conclusion = "正面"
        elif final_score < 0.35:
            conclusion = "负面"
        else:
            conclusion = "中性"

        # 计算综合置信度
        avg_confidence = sum(weighted_confidences.values()) / len(weighted_confidences) if weighted_confidences else 0.5

        # 如果证据强度差异大，提高置信度（因为裁决更明确）
        if max_evidence_diff > 0.2:
            confidence_adjustment = 1.1
        else:
            confidence_adjustment = 0.9  # 证据相近时降低置信度

        final_confidence = min(avg_confidence * confidence_adjustment, 0.95)

        # 生成仲裁理由
        if max_evidence_diff > 0.2:
            strongest_agent = max(evidence_scores.items(), key=lambda x: x[1])
            reasoning = f"基于证据强度差异({max_evidence_diff:.2f})，采信{strongest_agent[0]}(强度{strongest_agent[1]:.2f})"
        else:
            reasoning = f"证据强度相近，基于加权投票({final_score:.2f})得出结论"

        return conclusion, round(final_confidence, 4), reasoning

    def _check_confidence_threshold(
        self,
        confidence: float,
        threshold_type: str = "minimum"
    ) -> Tuple[bool, str]:
        """
        置信度阈值判断

        Args:
            confidence: 当前置信度
            threshold_type: 阈值类型

        Returns:
            (是否通过阈值, 说明信息)
        """
        threshold = self.CONFIDENCE_THRESHOLDS.get(threshold_type, 0.50)

        if confidence >= self.CONFIDENCE_THRESHOLDS['high']:
            return True, f"高置信度({confidence:.2f} >= {self.CONFIDENCE_THRESHOLDS['high']})"
        elif confidence >= self.CONFIDENCE_THRESHOLDS['medium']:
            return True, f"中等置信度({confidence:.2f} >= {self.CONFIDENCE_THRESHOLDS['medium']})"
        elif confidence >= threshold:
            return True, f"低置信度但可接受({confidence:.2f} >= {threshold})"
        else:
            return False, f"置信度过低({confidence:.2f} < {threshold})，需要更多信息"

    def _resolve_conflicts_iterative(
        self,
        conflicts: List[Conflict],
        agent_evidence: Dict[str, AgentEvidence],
        financial_analysis: Dict[str, Any],
        research_analysis: Dict[str, Any],
        macro_analysis: Dict[str, Any]
    ) -> Tuple[List[DisputeRound], str, float]:
        """
        多轮争议迭代解决

        Args:
            conflicts: 初始争议列表
            agent_evidence: Agent证据信息
            financial_analysis: 财务分析
            research_analysis: 研报分析
            macro_analysis: 宏观分析

        Returns:
            (争议轮次历史, 最终结论, 最终置信度)
        """
        self.dispute_history = []
        current_conflicts = conflicts.copy()

        for round_num in range(1, self.MAX_DISPUTE_ROUNDS + 1):
            print(f"[JudgeAgent V2] 争议解决第 {round_num} 轮...")

            # 计算加权置信度
            weighted_confidences = self._calculate_weighted_confidence(agent_evidence)

            # 执行加权仲裁
            conclusion, confidence, reasoning = self._weighted_arbitration(
                agent_evidence, weighted_confidences
            )

            # 检查是否所有争议已解决
            all_resolved = len(current_conflicts) == 0 or all(
                c.get("resolved", False) for c in current_conflicts
            )

            # 检查置信度阈值
            passed_threshold, threshold_msg = self._check_confidence_threshold(confidence)

            # 记录本轮争议
            dispute_round = DisputeRound(
                round_number=round_num,
                conflicts=current_conflicts,
                agent_evidence=agent_evidence.copy(),
                resolution=reasoning if all_resolved or passed_threshold else None,
                confidence=confidence,
                resolved=passed_threshold
            )
            self.dispute_history.append(dispute_round)

            print(f"[JudgeAgent V2] 第 {round_num} 轮: 结论={conclusion}, 置信度={confidence:.2f}")
            print(f"[JudgeAgent V2] 阈值检查: {threshold_msg}")

            # 如果已解决且置信度达标，结束迭代
            if passed_threshold:
                print(f"[JudgeAgent V2] 争议在第 {round_num} 轮解决")
                break

            # 如果置信度仍然很低且还有轮次，尝试细化分析
            if not passed_threshold and round_num < self.MAX_DISPUTE_ROUNDS:
                # 在真实场景中，这里可以请求Agent补充证据
                print(f"[JudgeAgent V2] 置信度不足，准备下一轮细化...")

                # 标记当前争议为部分解决
                for conflict in current_conflicts:
                    conflict["resolution"] = f"第{round_num}轮: {reasoning}"
                    conflict["resolved"] = False

        # 返回最终结果
        final_round = self.dispute_history[-1] if self.dispute_history else None
        if final_round:
            return (
                self.dispute_history,
                conclusion,
                final_round.confidence
            )
        else:
            return self.dispute_history, "中性", 0.5

    def _generate_final_decision(
        self,
        company_name: str,
        conclusion: str,
        confidence: float,
        agent_evidence: Dict[str, AgentEvidence],
        financial_analysis: Dict[str, Any],
        research_analysis: Dict[str, Any],
        macro_analysis: Dict[str, Any],
        user_query: str = "",
    ) -> Dict[str, Any]:
        """
        生成最终裁决决定

        Args:
            company_name: 企业名称
            conclusion: 最终结论
            confidence: 置信度
            agent_evidence: Agent证据信息
            financial_analysis: 财务分析
            research_analysis: 研报分析
            macro_analysis: 宏观分析

        Returns:
            裁决决定字典
        """
        # 将结论映射为投资建议
        conclusion_map = {
            "正面": "增持",
            "负面": "减持",
            "中性": "中性"
        }

        recommendation = conclusion_map.get(conclusion, "中性")

        # 根据置信度确定风险等级
        if confidence > 0.8:
            risk_level = "low"
        elif confidence > 0.6:
            risk_level = "medium"
        else:
            risk_level = "high"

        # 收集所有风险因素
        all_risks = []
        all_risks.extend(financial_analysis.get("risk_factors", []))
        all_risks.extend(research_analysis.get("risk_factors", []))
        all_risks.extend(macro_analysis.get("risk_factors", []))

        # 去重并限制数量
        unique_risks = list(set(all_risks))[:5]

        # 收集关键因素
        key_factors = []
        key_factors.extend(financial_analysis.get("key_findings", [])[:2])
        key_factors.extend(research_analysis.get("key_insights", [])[:2])

        # 生成证据链摘要
        evidence_summary = []
        for agent_name, evidence in agent_evidence.items():
            evidence_summary.append({
                "agent": agent_name,
                "assessment": evidence.assessment,
                "confidence": evidence.confidence,
                "evidence_strength": evidence.evidence_score.overall_score,
                "key_claims": evidence.key_claims[:2]
            })

        # 生成建议
        recommendations = [
            f"建议{recommendation}，基于多维度分析(置信度: {confidence:.0%})",
            "关注财务健康状况和行业发展趋势"
        ]

        if confidence < 0.6:
            recommendations.append("置信度较低，建议获取更多数据后再做决策")

        if unique_risks:
            recommendations.append(f"注意风险因素: {', '.join(unique_risks[:3])}")

        thesis_points = key_factors[:4] if key_factors else ["当前结论主要来自财务、研报和宏观三类信号的加权仲裁。"]
        aggregated_data_sources = list(
            dict.fromkeys(
                [
                    *financial_analysis.get("data_sources", []),
                    *research_analysis.get("data_sources", []),
                    *macro_analysis.get("data_sources", []),
                    "judge_weighted_arbitration",
                ]
            )
        )
        evidence_descriptions = [
            f"{item['agent']}：{item['assessment']}，证据强度{item['evidence_strength']:.0%}，置信度{item['confidence']:.0%}"
            for item in evidence_summary
        ]
        action_plan = [
            f"{recommendation}但分批执行，避免单次决策过度依赖当前模型结论。",
            "优先复核现金流、毛利率、研报风险提示和宏观成本变量。",
            "若后续价格战、需求或利率数据恶化，应重新触发分析并下调仓位/策略强度。",
        ]
        query_response = build_domain_query_response(
            user_query,
            company_name,
            "综合裁决",
            metrics=financial_analysis.get("metrics", {}),
        )
        query_relevance = compute_query_relevance(
            user_query,
            [
                *key_factors,
                *unique_risks,
                *evidence_descriptions,
                query_response,
            ],
        )
        detailed_conclusion = (
            f"{company_name}当前综合建议为“{recommendation}”，不是单纯因为单一 Agent 给出正面信号，"
            f"而是基于 {len(evidence_summary)} 类证据加权后形成的判断。"
            f"本轮置信度为 {confidence:.0%}，风险等级为 {risk_level}。"
            f"主要依据包括：{'；'.join(thesis_points[:3])}。"
            f"需要跟踪的反向因素包括：{('；'.join(unique_risks[:3]) if unique_risks else '价格竞争、需求波动和数据更新滞后')}。"
        )
        if query_response:
            detailed_conclusion = f"{query_response} {detailed_conclusion}"

        return {
            "final_decision": {
                "conclusion": recommendation,
                "confidence": confidence,
                "key_factors": key_factors if key_factors else ["财务状况良好", "行业前景向好"],
                "risk_level": risk_level,
                "investment_horizon": "medium",
                "evidence_chain": evidence_summary
            },
            "detailed_conclusion": detailed_conclusion,
            "investment_thesis": thesis_points,
            "evidence_descriptions": evidence_descriptions,
            "action_plan": action_plan,
            "risk_factors": unique_risks,
            "data_sources": aggregated_data_sources,
            "data_date": datetime.now().date().isoformat(),
            "assumptions": ["三类 Agent 的置信度与证据强度可用于加权仲裁。"],
            "alternative_views": ["若研报或宏观信号与财务信号持续背离，应降低结论强度。"],
            "scenarios": ["base: 维持当前建议", "downside: 数据恶化时转为中性/减持", "upside: 财务和研报同步改善时增强建议"],
            "reasoning": f"基于加权仲裁算法，综合各Agent证据强度得出结论。",
            "recommendations": recommendations,
            "user_query": user_query,
            "query_focus": detect_query_intent(user_query)["focus"] if user_query else "generic",
            "query_response": query_response,
            "query_relevance": query_relevance,
        }

    def _log_step(self, state: GraphState, action: str, input_data: str, output_data: str, duration_ms: int):
        """记录执行步骤"""
        self.step_count += 1
        step = AgentStep(
            step_number=self.step_count,
            agent_name="JudgeAgentV2",
            action=action,
            input_summary=input_data[:100] + "..." if len(input_data) > 100 else input_data,
            output_summary=output_data[:100] + "..." if len(output_data) > 100 else output_data,
            timestamp=datetime.now().isoformat(),
            duration_ms=duration_ms
        )
        state["agent_trace"].append(step)

    def make_judgment(
        self,
        company_code: str,
        company_name: str,
        financial_analysis: Dict[str, Any],
        research_analysis: Dict[str, Any],
        macro_analysis: Dict[str, Any],
        state: Optional[GraphState] = None
    ) -> Dict[str, Any]:
        """
        V2综合裁决 - 优化的争议解决机制

        Args:
            company_code: 企业代码
            company_name: 企业名称
            financial_analysis: 财务分析
            research_analysis: 研报分析
            macro_analysis: 宏观分析
            state: 可选的GraphState

        Returns:
            裁决结果
        """
        start_time = time.time()
        print(f"[JudgeAgent V2] 开始综合裁决 {company_name}({company_code})...")

        try:
            user_query = str((state or {}).get("query") or "").strip()
            # 步骤1: 识别争议并计算证据强度
            print(f"[JudgeAgent V2] 识别争议并评估证据强度...")
            conflicts, agent_evidence = self._detect_conflicts_v2(
                financial_analysis, research_analysis, macro_analysis
            )
            print(f"[JudgeAgent V2] 发现 {len(conflicts)} 个争议")

            # 打印证据强度
            for agent_name, evidence in agent_evidence.items():
                print(f"  - {agent_name}: 证据强度={evidence.evidence_score.overall_score:.2f}, "
                      f"置信度={evidence.confidence:.2f}, 评估={evidence.assessment}")

            # 步骤2: 多轮争议迭代解决
            print(f"[JudgeAgent V2] 开始多轮争议解决...")
            dispute_history, conclusion, confidence = self._resolve_conflicts_iterative(
                conflicts, agent_evidence,
                financial_analysis, research_analysis, macro_analysis
            )
            print(f"[JudgeAgent V2] 争议解决完成，共{len(dispute_history)}轮")
            print(f"[JudgeAgent V2] 最终结论: {conclusion}, 置信度: {confidence:.2f}")

            # 步骤3: 生成最终裁决
            print(f"[JudgeAgent V2] 生成最终裁决...")
            decision = self._generate_final_decision(
                company_name=company_name,
                conclusion=conclusion,
                confidence=confidence,
                agent_evidence=agent_evidence,
                financial_analysis=financial_analysis,
                research_analysis=research_analysis,
                macro_analysis=macro_analysis,
                user_query=user_query,
            )

            # 步骤4: 整合结果
            final_decision = decision.get("final_decision", {})

            # 检查置信度阈值
            passed_threshold, threshold_msg = self._check_confidence_threshold(confidence)

            judgment_result = {
                "company_code": company_code,
                "company_name": company_name,
                "analysis_type": "judge_consensus_v2",
                "version": "2.0",
                "conflicts_detected": conflicts,
                "conflict_count": len(conflicts),
                "dispute_rounds": len(dispute_history),
                "consensus_reached": (
                    len(conflicts) == 0 or
                    (len(dispute_history) > 0 and dispute_history[-1].resolved)
                ),
                "confidence_threshold_passed": passed_threshold,
                "threshold_message": threshold_msg,
                "final_decision": final_decision,
                "conclusion": final_decision.get("conclusion", conclusion),
                "confidence_score": final_decision.get("confidence", confidence),
                "risk_level": final_decision.get("risk_level", "medium"),
                "investment_horizon": final_decision.get("investment_horizon", "medium"),
                "key_factors": final_decision.get("key_factors", []),
                "detailed_conclusion": decision.get("detailed_conclusion", ""),
                "investment_thesis": decision.get("investment_thesis", []),
                "evidence_descriptions": decision.get("evidence_descriptions", []),
                "action_plan": decision.get("action_plan", []),
                "risk_factors": decision.get("risk_factors", []),
                "data_sources": decision.get("data_sources", []),
                "data_date": decision.get("data_date"),
                "assumptions": decision.get("assumptions", []),
                "alternative_views": decision.get("alternative_views", []),
                "scenarios": decision.get("scenarios", []),
                "recommendations": decision.get("recommendations", []),
                "user_query": decision.get("user_query", user_query),
                "query_focus": decision.get("query_focus", "generic"),
                "query_response": decision.get("query_response", ""),
                "query_relevance": decision.get("query_relevance"),
                "reasoning": decision.get("reasoning", ""),
                "evidence_scores": {
                    name: {
                        "overall": ev.evidence_score.overall_score,
                        "source_quality": ev.evidence_score.source_quality,
                        "data_recency": ev.evidence_score.data_recency,
                        "methodology_rigor": ev.evidence_score.methodology_rigor,
                        "cross_validation": ev.evidence_score.cross_validation
                    }
                    for name, ev in agent_evidence.items()
                },
                "dispute_history": [
                    {
                        "round": r.round_number,
                        "confidence": r.confidence,
                        "resolved": r.resolved,
                        "resolution": r.resolution
                    }
                    for r in dispute_history
                ]
            }

            # 生成摘要
            summary = (f"综合裁决完成(V2)。{company_name}投资建议：{judgment_result['conclusion']}，"
                      f"置信度{judgment_result['confidence_score']:.0%}，风险等级{judgment_result['risk_level']}。")
            if conflicts:
                summary += f"识别{len(conflicts)}个争议，经{len(dispute_history)}轮迭代解决。"
            if not passed_threshold:
                summary += "【注意】置信度较低，建议谨慎决策。"

            judgment_result["summary"] = summary

            # 记录执行步骤
            duration_ms = int((time.time() - start_time) * 1000)
            if state:
                self._log_step(
                    state=state,
                    action="judge_consensus_v2",
                    input_data=f"企业: {company_code}, 问题: {user_query or '通用分析'}, 争议: {len(conflicts)}, 轮次: {len(dispute_history)}",
                    output_data=summary,
                    duration_ms=duration_ms
                )

            print(f"[JudgeAgent V2] 裁决完成，耗时 {duration_ms}ms")

            return judgment_result

        except Exception as e:
            error_msg = f"裁决失败: {str(e)}"
            print(f"[JudgeAgent V2] {error_msg}")
            import traceback
            traceback.print_exc()

            if state:
                state["error"] = error_msg
                state["status"] = TaskStatus.FAILED

            return {
                "company_code": company_code,
                "error": error_msg,
                "conclusion": "未知",
                "confidence_score": 0.0,
                "version": "2.0"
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

        # 获取三个Agent的分析结果
        financial_analysis = state.get("financial_analysis", {})
        research_analysis = state.get("research_analysis", {})
        macro_analysis = state.get("macro_analysis", {})

        # 检查是否有分析结果
        if not financial_analysis or not research_analysis or not macro_analysis:
            state["error"] = "缺少必要的分析结果"
            state["status"] = TaskStatus.FAILED
            return state

        # 执行裁决
        result = self.make_judgment(
            company_code=company_code,
            company_name=company_name,
            financial_analysis=financial_analysis,
            research_analysis=research_analysis,
            macro_analysis=macro_analysis,
            state=state
        )

        # 更新状态
        state["judge_decision"] = result
        state["final_conclusion"] = result.get("detailed_conclusion") or result.get("summary") or result.get("conclusion", "")
        state["confidence_score"] = result.get("confidence_score", 0)
        state["consensus_reached"] = result.get("consensus_reached", False)
        state["conflicts"] = result.get("conflicts_detected", [])

        return state

    def _get_company_name(self, company_code: str) -> str:
        """Resolve company name from the shared catalog."""
        return get_company_name(company_code)


# 保持向后兼容 - JudgeAgent别名
JudgeAgent = JudgeAgentV2


# 便捷函数
def create_judge_agent(model_name: str = None) -> JudgeAgentV2:
    """创建判官Agent V2实例"""
    return JudgeAgentV2(model_name=model_name)


def make_consensus_judgment(
    company_code: str,
    company_name: str,
    financial_analysis: Dict[str, Any],
    research_analysis: Dict[str, Any],
    macro_analysis: Dict[str, Any],
    model_name: str = None
) -> Dict[str, Any]:
    """便捷函数：做出综合裁决"""
    agent = JudgeAgentV2(model_name=model_name)
    return agent.make_judgment(
        company_code, company_name,
        financial_analysis, research_analysis, macro_analysis
    )
