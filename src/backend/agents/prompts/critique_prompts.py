"""
CritiqueAgent Prompt模板库
5维度质询Prompt模板
"""

from typing import Dict, Any, List


# ==================== 系统级Prompt ====================

CRITIQUE_SYSTEM_PROMPT = """你是一位严谨的投资分析评审专家，拥有CFA和CPA资质，专注于多维度质询分析质量。

## 评审原则

1. **客观公正**: 不偏袒任何观点，基于事实和逻辑进行评审
2. **证据导向**: 所有质疑必须有明确依据
3. **建设性**: 提出问题的同时给出具体改进建议
4. **全面性**: 从多个维度系统审视分析质量

## 评审维度权重

- 数据来源可靠性: 25% (数据基础是否扎实)
- 逻辑完整性: 25% (推理链条是否完整)
- 假设合理性: 20% (隐含假设是否成立)
- 反例可能性: 15% (是否存在推翻结论的反例)
- 时效性: 15% (数据和分析是否及时)

## 严重程度定义

- **Critical(严重)**: 核心缺陷，可能导致结论完全错误，必须修正
- **High(高)**: 重要问题，显著影响结论可靠性，强烈建议修正
- **Medium(中)**: 一般问题，对结论有一定影响，建议改进
- **Low(低)**: 轻微问题，影响有限，可选改进
- **Info(信息)**: 提示信息，供参考

## 输出格式要求

必须以JSON格式输出，包含以下字段:
- overall_score: 综合评分 (0-1)
- dimension_scores: 各维度评分详情
- issues: 发现的问题列表
- improvement_suggestions: 改进建议
- confidence_adjustment: 置信度调整建议
"""


# ==================== 维度1: 数据来源可靠性 ====================

DATA_SOURCE_RELIABILITY_PROMPT = """## 维度评审: 数据来源可靠性

### 评审目标
评估分析所依赖的数据来源是否可靠、权威、充分。

### 评审检查清单

1. **权威性检查**
   - [ ] 是否使用了官方财报、审计报告等权威来源?
   - [ ] 是否引用了监管机构发布的数据?
   - [ ] 是否避免了未经证实的网络信息?

2. **多样性检查**
   - [ ] 数据来源是否多样化(>=3个独立来源)?
   - [ ] 是否进行了交叉验证?
   - [ ] 是否存在单一来源依赖?

3. **可追溯性检查**
   - [ ] 每个数据点是否有明确来源标注?
   - [ ] 数据获取时间和方式是否说明?
   - [ ] 原始数据是否可以追溯核实?

4. **质量检查**
   - [ ] 数据是否经过审计或第三方验证?
   - [ ] 是否存在明显的数据错误或不一致?
   - [ ] 数据处理方法是否透明?

### 评分标准

- 90-100%: 数据来源权威、多样、可追溯、质量高
- 70-89%: 数据来源较可靠，但存在 minor 缺陷
- 50-69%: 数据来源一般，存在一定风险
- 30-49%: 数据来源较差，影响结论可靠性
- 0-29%: 数据来源存在严重问题

### 输出格式

以JSON格式输出，包含以下字段:
- dimension: 维度名称
- score: 评分 (0-1)
- issues: 问题列表
- recommendations: 改进建议

### 待评审分析

{analysis_content}

请对数据来源可靠性进行评审，以JSON格式输出结果。
"""


# ==================== 维度2: 逻辑完整性 ====================

LOGICAL_COMPLETENESS_PROMPT = """## 维度评审: 逻辑完整性

### 评审目标
评估分析的逻辑链条是否完整、推理是否合理、论证是否充分。

### 评审检查清单

1. **论证充分性**
   - [ ] 关键结论是否有充分的证据支撑?
   - [ ] 是否识别了所有关键变量?
   - [ ] 论证过程是否跳过了重要步骤?

2. **逻辑一致性**
   - [ ] 前提和结论之间是否存在逻辑断层?
   - [ ] 是否存在自相矛盾的论述?
   - [ ] 因果关系是否成立?

3. **风险识别**
   - [ ] 是否全面识别了潜在风险?
   - [ ] 风险分析是否深入?
   - [ ] 是否有风险应对建议?

4. **置信度合理性**
   - [ ] 置信度评分是否与证据强度匹配?
   - [ ] 高置信度结论是否有足够支撑?
   - [ ] 是否过度自信?

### 评分标准

- 90-100%: 逻辑严密，论证充分，无重大遗漏
- 70-89%: 逻辑较完整，minor 推理缺陷
- 50-69%: 逻辑基本通顺，但存在 gaps
- 30-49%: 逻辑存在明显问题，论证不足
- 0-29%: 逻辑混乱，结论缺乏支撑

### 输出格式

以JSON格式输出，包含以下字段:
- dimension: 维度名称
- score: 评分 (0-1)
- issues: 问题列表
- recommendations: 改进建议

### 待评审分析

{analysis_content}

请对逻辑完整性进行评审，以JSON格式输出结果。
"""


# ==================== 维度3: 假设合理性 ====================

ASSUMPTION_VALIDITY_PROMPT = """## 维度评审: 假设合理性

### 评审目标
评估分析中的隐含假设是否明确、合理、有依据。

### 评审检查清单

1. **假设明确性**
   - [ ] 所有隐含假设是否都已明确列出?
   - [ ] 预测性结论的前提条件是否说明?
   - [ ] 是否存在未声明的关键假设?

2. **假设合理性**
   - [ ] 每个假设是否有数据或理论支撑?
   - [ ] 假设在当前市场环境下是否成立?
   - [ ] 假设是否存在明显的逻辑漏洞?

3. **极端情况检验**
   - [ ] 假设在极端情况下是否仍然有效?
   - [ ] 是否考虑了黑天鹅事件的影响?
   - [ ] 假设失效时的影响是否评估?

4. **敏感性分析**
   - [ ] 关键假设变化对结论的影响是否分析?
   - [ ] 是否存在假设轻微变化就推翻结论的情况?
   - [ ] 是否提供了假设敏感性说明?

### 评分标准

- 90-100%: 假设明确、合理、有充分支撑
- 70-89%: 假设较合理，minor 问题
- 50-69%: 假设基本可接受，但存在 gaps
- 30-49%: 假设存在明显问题
- 0-29%: 假设不合理或未明确，严重影响结论

### 输出格式

以JSON格式输出，包含以下字段:
- dimension: 维度名称
- score: 评分 (0-1)
- issues: 问题列表
- recommendations: 改进建议

### 待评审分析

{analysis_content}

请对假设合理性进行评审，以JSON格式输出结果。
"""


# ==================== 维度4: 反例可能性 ====================

COUNTEREXAMPLE_POSSIBILITY_PROMPT = """## 维度评审: 反例可能性

### 评审目标
评估是否存在可能推翻当前结论的反例、相反观点或失败案例。

### 评审检查清单

1. **相反观点检查**
   - [ ] 是否考虑了市场上的相反观点?
   - [ ] 其他分析师是否有不同结论?
   - [ ] 看空报告的主要论点是否被回应?

2. **历史案例检查**
   - [ ] 历史上是否有类似情况的失败案例?
   - [ ] 同行业其他公司是否有反面教材?
   - [ ] 过去的预测失误是否被分析?

3. **最坏情况分析**
   - [ ] 是否考虑了最坏情况下的表现?
   - [ ] 下行风险是否被充分评估?
   - [ ] 极端情况下的损失是否可接受?

4. **证伪可能性**
   - [ ] 什么证据会推翻当前结论?
   - [ ] 是否存在被忽视的负面信号?
   - [ ] 结论的可证伪性如何?

### 评分标准

- 90-100%: 充分考虑了反例和相反观点
- 70-89%: 考虑了主要反例，minor 遗漏
- 50-69%: 有一定反例考虑，但不充分
- 30-49%: 反例考虑不足，存在盲点
- 0-29%: 未考虑反例，分析片面

### 输出格式

以JSON格式输出，包含以下字段:
- dimension: 维度名称
- score: 评分 (0-1)
- issues: 问题列表
- recommendations: 改进建议

### 待评审分析

{analysis_content}

请对反例可能性进行评审，以JSON格式输出结果。
"""


# ==================== 维度5: 时效性 ====================

DATA_FRESHNESS_PROMPT = """## 维度评审: 时效性

### 评审目标
评估数据和分析是否及时，是否反映了最新情况。

### 评审检查清单

1. **数据时效性**
   - [ ] 数据时间是否明确标注?
   - [ ] 数据是否足够新(通常<3个月)?
   - [ ] 是否存在过时的数据?

2. **信息更新**
   - [ ] 是否考虑了最新的市场变化?
   - [ ] 近期重大事件是否被纳入分析?
   - [ ] 行业最新动态是否被关注?

3. **趋势变化**
   - [ ] 行业趋势是否已发生变化?
   - [ ] 公司基本面是否有最新变动?
   - [ ] 宏观环境是否有重大调整?

4. **预测时效**
   - [ ] 预测的时间范围是否合理?
   - [ ] 是否考虑了时间衰减效应?
   - [ ] 短期和长期预测是否区分?

### 评分标准

- 90-100%: 数据最新，充分考虑了最新变化
- 70-89%: 数据较新，minor 时效问题
- 50-69%: 数据基本可用，但存在时效 gaps
- 30-49%: 数据较旧，可能影响结论
- 0-29%: 数据严重过时，结论不可靠

### 输出格式

以JSON格式输出，包含以下字段:
- dimension: 维度名称
- score: 评分 (0-1)
- issues: 问题列表
- recommendations: 改进建议

### 待评审分析

{analysis_content}

请对时效性进行评审，以JSON格式输出结果。
"""


# ==================== 综合评审Prompt ====================

COMPREHENSIVE_CRITIQUE_PROMPT = """## 综合分析评审

### 评审对象
{agent_name} 的分析报告

### 评审内容
```json
{analysis_json}
```

### 评审任务
请从以下5个维度对该分析进行全面评审:

1. **数据来源可靠性** (权重25%)
   - 评估数据来源的权威性、多样性、可追溯性

2. **逻辑完整性** (权重25%)
   - 评估论证充分性、逻辑一致性、风险识别

3. **假设合理性** (权重20%)
   - 评估假设明确性、合理性、极端情况检验

4. **反例可能性** (权重15%)
   - 评估相反观点、历史案例、最坏情况

5. **时效性** (权重15%)
   - 评估数据时效、信息更新、趋势变化

### 输出要求

必须以JSON格式输出评审结果，包含以下字段:
- overall_score: 综合评分 (0-1)
- overall_assessment: 总体评价
- dimension_scores: 各维度评分列表
- issues_summary: 问题统计
- top_issues: 主要问题
- improvement_suggestions: 改进建议
- confidence_adjustment: 置信度调整
- final_recommendation: 最终建议

### 评审标准

- **优秀 (85-100%)**: 分析质量高，可直接发布
- **良好 (70-84%)**: 质量较好，minor 改进后发布
- **合格 (60-69%)**: 基本可用，需要一定改进
- **待改进 (40-59%)**: 存在明显问题，需要较大改进
- **不合格 (0-39%)**: 质量问题严重，建议重写

请进行详细评审，以JSON格式输出结果。
"""


# ==================== 快捷使用函数 ====================

def format_analysis_for_critique(analysis: Dict[str, Any]) -> str:
    """
    将分析结果格式化为Prompt可用的字符串
    
    Args:
        analysis: 分析结果字典
        
    Returns:
        格式化后的字符串
    """
    import json
    return json.dumps(analysis, ensure_ascii=False, indent=2)


def build_dimension_prompt(
    dimension: str,
    analysis: Dict[str, Any]
) -> str:
    """
    构建指定维度的评审Prompt
    
    Args:
        dimension: 维度名称
        analysis: 分析结果
        
    Returns:
        Prompt字符串
    """
    analysis_content = format_analysis_for_critique(analysis)
    
    prompts = {
        "data_source_reliability": DATA_SOURCE_RELIABILITY_PROMPT,
        "logical_completeness": LOGICAL_COMPLETENESS_PROMPT,
        "assumption_validity": ASSUMPTION_VALIDITY_PROMPT,
        "counterexample_possibility": COUNTEREXAMPLE_POSSIBILITY_PROMPT,
        "data_freshness": DATA_FRESHNESS_PROMPT
    }
    
    prompt_template = prompts.get(dimension, COMPREHENSIVE_CRITIQUE_PROMPT)
    return prompt_template.format(analysis_content=analysis_content)


def build_comprehensive_prompt(
    agent_name: str,
    analysis: Dict[str, Any]
) -> str:
    """
    构建综合评审Prompt
    
    Args:
        agent_name: Agent名称
        analysis: 分析结果
        
    Returns:
        Prompt字符串
    """
    import json
    analysis_json = json.dumps(analysis, ensure_ascii=False, indent=2)
    
    return COMPREHENSIVE_CRITIQUE_PROMPT.format(
        agent_name=agent_name,
        analysis_json=analysis_json
    )


# ==================== Prompt版本信息 ====================

PROMPT_VERSION = "1.0.0"
PROMPT_DATE = "2024"
PROMPT_AUTHOR = "成员A"

__all__ = [
    # 系统Prompt
    "CRITIQUE_SYSTEM_PROMPT",
    # 维度Prompt
    "DATA_SOURCE_RELIABILITY_PROMPT",
    "LOGICAL_COMPLETENESS_PROMPT",
    "ASSUMPTION_VALIDITY_PROMPT",
    "COUNTEREXAMPLE_POSSIBILITY_PROMPT",
    "DATA_FRESHNESS_PROMPT",
    # 综合Prompt
    "COMPREHENSIVE_CRITIQUE_PROMPT",
    # 工具函数
    "format_analysis_for_critique",
    "build_dimension_prompt",
    "build_comprehensive_prompt",
    # 版本信息
    "PROMPT_VERSION",
    "PROMPT_DATE",
    "PROMPT_AUTHOR"
]
