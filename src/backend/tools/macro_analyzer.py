"""
宏观经济分析工具
实现简单的相关性分析逻辑
"""
from typing import Dict, List, Optional, Tuple, Any
from dataclasses import dataclass
import math


@dataclass
class CorrelationResult:
    """相关性分析结果"""
    indicator: str                          # 指标名称
    correlation: float                      # 相关系数 (-1 到 1)
    interpretation: str                     # 解释说明
    impact: str                             # 影响方向：正面/负面/中性
    strength: str                           # 相关强度：强/中/弱


class MacroAnalyzer:
    """
    宏观经济分析器
    实现宏观指标与企业指标的相关性分析
    """
    
    # 新能源汽车行业宏观敏感性配置
    INDUSTRY_SENSITIVITY = {
        "整车制造": {
            "upstream_sensitivity": "中",      # 对原材料价格敏感度
            "downstream_sensitivity": "高",    # 对消费者需求敏感度
            "key_indicators": ["CPI", "PPI", "NEV_SALES", "M2"]
        },
        "动力电池": {
            "upstream_sensitivity": "高",      # 对锂、钴等原材料敏感
            "downstream_sensitivity": "中",
            "key_indicators": ["PPI", "LITHIUM_PRICE", "NEV_SALES"]
        },
        "零部件": {
            "upstream_sensitivity": "中",
            "downstream_sensitivity": "中",
            "key_indicators": ["PPI", "PMI", "NEV_SALES"]
        }
    }
    
    @staticmethod
    def calculate_correlation(x: List[float], y: List[float]) -> float:
        """
        计算皮尔逊相关系数
        
        Args:
            x: 第一个数据序列
            y: 第二个数据序列
        
        Returns:
            相关系数 (-1 到 1)
        """
        if len(x) != len(y) or len(x) < 2:
            return 0.0
        
        n = len(x)
        
        # 计算均值
        mean_x = sum(x) / n
        mean_y = sum(y) / n
        
        # 计算协方差和标准差
        numerator = sum((x[i] - mean_x) * (y[i] - mean_y) for i in range(n))
        denominator_x = math.sqrt(sum((xi - mean_x) ** 2 for xi in x))
        denominator_y = math.sqrt(sum((yi - mean_y) ** 2 for yi in y))
        
        if denominator_x == 0 or denominator_y == 0:
            return 0.0
        
        correlation = numerator / (denominator_x * denominator_y)
        return max(-1.0, min(1.0, correlation))  # 限制在[-1, 1]范围内
    
    @staticmethod
    def interpret_correlation(correlation: float) -> Tuple[str, str]:
        """
        解释相关系数
        
        Args:
            correlation: 相关系数
        
        Returns:
            (解释说明, 相关强度)
        """
        abs_corr = abs(correlation)
        
        if abs_corr >= 0.7:
            strength = "强"
        elif abs_corr >= 0.3:
            strength = "中等"
        else:
            strength = "弱"
        
        if correlation > 0.7:
            interpretation = "强正相关"
        elif correlation > 0.3:
            interpretation = "中等正相关"
        elif correlation > 0.1:
            interpretation = "弱正相关"
        elif correlation > -0.1:
            interpretation = "几乎无相关"
        elif correlation > -0.3:
            interpretation = "弱负相关"
        elif correlation > -0.7:
            interpretation = "中等负相关"
        else:
            interpretation = "强负相关"
        
        return interpretation, strength
    
    @staticmethod
    def determine_impact(correlation: float, indicator: str) -> str:
        """
        判断影响方向
        
        Args:
            correlation: 相关系数
            indicator: 指标名称
        
        Returns:
            影响方向：正面/负面/中性
        """
        # 价格类指标（PPI、原材料价格）：负相关通常是正面（成本下降）
        price_indicators = ["PPI", "LITHIUM_PRICE", "CPI"]
        
        # 需求类指标（销量、M2）：正相关是正面
        demand_indicators = ["NEV_SALES", "M2", "PMI"]
        
        if abs(correlation) < 0.3:
            return "中性"
        
        if indicator in price_indicators:
            # 价格下降（负相关）对企业通常是正面
            return "正面" if correlation < -0.3 else "负面"
        elif indicator in demand_indicators:
            # 需求上升（正相关）对企业通常是正面
            return "正面" if correlation > 0.3 else "负面"
        else:
            return "中性"
    
    @classmethod
    def analyze_correlations(
        cls,
        company_business: str,
        correlations: List[Dict[str, float]]
    ) -> List[CorrelationResult]:
        """
        分析多个指标的相关性
        
        Args:
            company_business: 企业业务类型
            correlations: 指标和相关性系数的列表
        
        Returns:
            相关性分析结果列表
        """
        results = []
        
        for item in correlations:
            indicator = item.get("indicator", "")
            correlation = item.get("correlation", 0.0)
            
            interpretation, strength = cls.interpret_correlation(correlation)
            impact = cls.determine_impact(correlation, indicator)
            
            results.append(CorrelationResult(
                indicator=indicator,
                correlation=correlation,
                interpretation=interpretation,
                impact=impact,
                strength=strength
            ))
        
        return results
    
    @classmethod
    def get_sensitivity_assessment(cls, business_type: str) -> Dict[str, str]:
        """
        获取行业敏感性评估
        
        Args:
            business_type: 业务类型
        
        Returns:
            敏感性评估
        """
        sensitivity = cls.INDUSTRY_SENSITIVITY.get(business_type, {
            "upstream_sensitivity": "中",
            "downstream_sensitivity": "中",
            "key_indicators": ["CPI", "PPI", "PMI"]
        })
        
        return {
            "upstream": sensitivity["upstream_sensitivity"],
            "downstream": sensitivity["downstream_sensitivity"],
            "key_indicators": sensitivity["key_indicators"]
        }
    
    @staticmethod
    def analyze_price_impact(
        cpi_data: List[float],
        ppi_data: List[float],
        lithium_price: Optional[List[float]] = None
    ) -> Dict[str, Any]:
        """
        分析价格因素影响
        
        Args:
            cpi_data: CPI数据序列
            ppi_data: PPI数据序列
            lithium_price: 碳酸锂价格数据（可选）
        
        Returns:
            价格影响分析
        """
        # 计算趋势
        cpi_trend = "上升" if cpi_data[-1] > cpi_data[0] else "下降" if cpi_data[-1] < cpi_data[0] else "平稳"
        ppi_trend = "上升" if ppi_data[-1] > ppi_data[0] else "下降" if ppi_data[-1] < ppi_data[0] else "平稳"
        
        # 判断影响
        if ppi_trend == "下降":
            impact = "正面"
            details = "PPI下降，原材料成本压力缓解"
        elif ppi_trend == "上升":
            impact = "负面"
            details = "PPI上升，原材料成本压力增加"
        else:
            impact = "中性"
            details = "PPI平稳，成本压力稳定"
        
        # 锂价影响（如果提供）
        lithium_impact = None
        if lithium_price:
            lithium_trend = "上升" if lithium_price[-1] > lithium_price[0] else "下降"
            if lithium_trend == "下降":
                lithium_impact = "电池成本下降，利好电池企业"
            else:
                lithium_impact = "电池成本上升，压缩利润空间"
        
        return {
            "assessment": impact,
            "details": details,
            "cpi_trend": cpi_trend,
            "ppi_trend": ppi_trend,
            "lithium_impact": lithium_impact
        }
    
    @staticmethod
    def analyze_monetary_impact(
        m2_growth: List[float],
        interest_rate_trend: str = "stable"
    ) -> Dict[str, Any]:
        """
        分析货币环境影响
        
        Args:
            m2_growth: M2增速数据
            interest_rate_trend: 利率趋势
        
        Returns:
            货币影响分析
        """
        avg_growth = sum(m2_growth) / len(m2_growth) if m2_growth else 0
        
        if avg_growth > 0.08:
            liquidity = "宽松"
            impact = "正面"
            details = "M2增速较高，市场流动性充裕，有利于消费和投资"
        elif avg_growth > 0.06:
            liquidity = "适度"
            impact = "中性"
            details = "M2增速适度，流动性合理"
        else:
            liquidity = "偏紧"
            impact = "负面"
            details = "M2增速较低，市场流动性偏紧"
        
        # 利率影响
        if interest_rate_trend == "下降":
            rate_impact = "融资成本下降，利好企业和消费者"
        elif interest_rate_trend == "上升":
            rate_impact = "融资成本上升，增加财务负担"
        else:
            rate_impact = "利率稳定，融资成本可控"
        
        return {
            "assessment": impact,
            "liquidity": liquidity,
            "details": details,
            "rate_impact": rate_impact
        }
    
    @staticmethod
    def analyze_policy_impact(
        subsidy_level: str = "退坡",
        dual_carbon_policy: bool = True
    ) -> Dict[str, Any]:
        """
        分析政策影响
        
        Args:
            subsidy_level: 补贴水平
            dual_carbon_policy: 双碳政策是否持续
        
        Returns:
            政策影响分析
        """
        supportive = []
        restrictive = []
        
        # 补贴政策
        if subsidy_level == "退坡":
            restrictive.append("补贴逐步退坡，价格竞争力下降")
        elif subsidy_level == "维持":
            supportive.append("补贴政策维持，继续刺激需求")
        else:
            supportive.append("补贴增加，强力刺激市场")
        
        # 双碳政策
        if dual_carbon_policy:
            supportive.append("双碳政策持续推进，长期利好新能源行业")
            supportive.append("燃油车限制政策趋严，新能源替代加速")
        
        # 判断整体影响
        if len(supportive) > len(restrictive):
            overall = "正面"
        elif len(restrictive) > len(supportive):
            overall = "负面"
        else:
            overall = "中性"
        
        return {
            "assessment": overall,
            "supportive_policies": supportive,
            "restrictive_policies": restrictive
        }


# 便捷函数
def calculate_correlation(x: List[float], y: List[float]) -> float:
    """计算相关系数"""
    return MacroAnalyzer.calculate_correlation(x, y)


def analyze_correlations(
    business_type: str,
    correlations: List[Dict[str, float]]
) -> List[CorrelationResult]:
    """分析宏观影响"""
    return MacroAnalyzer.analyze_correlations(business_type, correlations)
