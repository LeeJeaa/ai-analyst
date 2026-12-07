"""
财务指标计算工具
实现基础财务指标计算逻辑
"""
from typing import Dict, List, Optional, Tuple
from dataclasses import dataclass
import math


@dataclass
class FinancialMetrics:
    """财务指标数据结构"""
    # 盈利能力
    revenue: float = 0.0                    # 营业收入
    net_profit: float = 0.0                 # 净利润
    gross_profit: float = 0.0               # 毛利润
    gross_margin: float = 0.0               # 毛利率
    net_margin: float = 0.0                 # 净利率
    roe: float = 0.0                        # 净资产收益率
    roa: float = 0.0                        # 总资产收益率
    
    # 偿债能力
    total_assets: float = 0.0               # 总资产
    total_liabilities: float = 0.0          # 总负债
    total_equity: float = 0.0               # 所有者权益
    debt_ratio: float = 0.0                 # 资产负债率
    current_ratio: float = 0.0              # 流动比率
    quick_ratio: float = 0.0                # 速动比率
    
    # 运营效率
    operating_cash_flow: float = 0.0        # 经营现金流
    free_cash_flow: float = 0.0             # 自由现金流
    inventory: float = 0.0                  # 存货
    accounts_receivable: float = 0.0        # 应收账款
    
    # 成长能力
    revenue_growth: float = 0.0             # 营收增长率
    profit_growth: float = 0.0              # 利润增长率


class FinancialCalculator:
    """财务指标计算器"""
    
    # 新能源行业参考指标（用于对标）
    INDUSTRY_BENCHMARKS = {
        "gross_margin": {"avg": 0.18, "good": 0.25, "excellent": 0.30},
        "net_margin": {"avg": 0.05, "good": 0.08, "excellent": 0.12},
        "roe": {"avg": 0.08, "good": 0.12, "excellent": 0.15},
        "roa": {"avg": 0.04, "good": 0.06, "excellent": 0.08},
        "debt_ratio": {"avg": 0.60, "good": 0.50, "excellent": 0.40},
        "current_ratio": {"avg": 1.2, "good": 1.5, "excellent": 2.0},
    }
    
    @staticmethod
    def calculate_gross_margin(revenue: float, cost: float) -> float:
        """计算毛利率"""
        if revenue == 0:
            return 0.0
        return (revenue - cost) / revenue
    
    @staticmethod
    def calculate_net_margin(net_profit: float, revenue: float) -> float:
        """计算净利率"""
        if revenue == 0:
            return 0.0
        return net_profit / revenue
    
    @staticmethod
    def calculate_roe(net_profit: float, equity: float) -> float:
        """计算ROE（净资产收益率）"""
        if equity == 0:
            return 0.0
        return net_profit / equity
    
    @staticmethod
    def calculate_roa(net_profit: float, total_assets: float) -> float:
        """计算ROA（总资产收益率）"""
        if total_assets == 0:
            return 0.0
        return net_profit / total_assets
    
    @staticmethod
    def calculate_debt_ratio(total_liabilities: float, total_assets: float) -> float:
        """计算资产负债率"""
        if total_assets == 0:
            return 0.0
        return total_liabilities / total_assets
    
    @staticmethod
    def calculate_current_ratio(current_assets: float, current_liabilities: float) -> float:
        """计算流动比率"""
        if current_liabilities == 0:
            return 0.0
        return current_assets / current_liabilities
    
    @staticmethod
    def calculate_quick_ratio(current_assets: float, inventory: float, current_liabilities: float) -> float:
        """计算速动比率"""
        if current_liabilities == 0:
            return 0.0
        return (current_assets - inventory) / current_liabilities
    
    @staticmethod
    def calculate_growth_rate(current: float, previous: float) -> float:
        """计算增长率"""
        if previous == 0:
            return 0.0
        return (current - previous) / previous
    
    @classmethod
    def calculate_all_metrics(cls, data: Dict) -> FinancialMetrics:
        """
        计算所有财务指标
        
        Args:
            data: 原始财务数据字典
        
        Returns:
            FinancialMetrics 对象
        """
        metrics = FinancialMetrics()
        
        # 基础数据
        metrics.revenue = data.get("revenue", 0.0)
        metrics.net_profit = data.get("net_profit", 0.0)
        metrics.gross_profit = data.get("gross_profit", 0.0)
        metrics.total_assets = data.get("total_assets", 0.0)
        metrics.total_liabilities = data.get("total_liabilities", 0.0)
        metrics.total_equity = data.get("total_equity", 0.0)
        metrics.operating_cash_flow = data.get("operating_cash_flow", 0.0)
        metrics.free_cash_flow = data.get("free_cash_flow", 0.0)
        metrics.inventory = data.get("inventory", 0.0)
        metrics.accounts_receivable = data.get("accounts_receivable", 0.0)
        
        # 计算盈利能力指标
        if data.get("gross_margin") is not None:
            metrics.gross_margin = data["gross_margin"]
        elif metrics.revenue > 0 and data.get("operating_cost") is not None:
            cost = data["operating_cost"]
            metrics.gross_margin = cls.calculate_gross_margin(metrics.revenue, cost)
        else:
            metrics.gross_margin = math.nan
        
        if "net_margin" in data:
            metrics.net_margin = data["net_margin"]
        elif metrics.revenue > 0:
            metrics.net_margin = cls.calculate_net_margin(metrics.net_profit, metrics.revenue)
        
        if "roe" in data:
            metrics.roe = data["roe"]
        elif metrics.total_equity > 0:
            metrics.roe = cls.calculate_roe(metrics.net_profit, metrics.total_equity)
        
        if "roa" in data:
            metrics.roa = data["roa"]
        elif metrics.total_assets > 0:
            metrics.roa = cls.calculate_roa(metrics.net_profit, metrics.total_assets)
        
        # 计算偿债能力指标
        if "debt_ratio" in data:
            metrics.debt_ratio = data["debt_ratio"]
        elif metrics.total_assets > 0:
            metrics.debt_ratio = cls.calculate_debt_ratio(
                metrics.total_liabilities, metrics.total_assets
            )
        
        if data.get("current_ratio") is not None:
            metrics.current_ratio = data["current_ratio"]
        else:
            current_assets = data.get("current_assets")
            current_liabilities = data.get("current_liabilities")
            if current_assets is not None and current_liabilities is not None and current_liabilities > 0:
                metrics.current_ratio = cls.calculate_current_ratio(
                    current_assets, current_liabilities
                )
            else:
                metrics.current_ratio = math.nan

        if data.get("quick_ratio") is not None:
            metrics.quick_ratio = data["quick_ratio"]
        else:
            current_assets = data.get("current_assets")
            current_liabilities = data.get("current_liabilities")
            if current_assets is not None and current_liabilities is not None and current_liabilities > 0:
                metrics.quick_ratio = cls.calculate_quick_ratio(
                    current_assets, metrics.inventory, current_liabilities
                )
            else:
                metrics.quick_ratio = math.nan
        
        # 计算成长能力指标
        if "revenue_growth" in data:
            metrics.revenue_growth = data["revenue_growth"]
        
        if "profit_growth" in data:
            metrics.profit_growth = data["profit_growth"]
        
        return metrics
    
    @classmethod
    def compare_with_industry(cls, metrics: FinancialMetrics) -> Dict[str, str]:
        """
        与行业平均水平对比
        
        Args:
            metrics: 财务指标
        
        Returns:
            对比结果字典
        """
        comparisons = {}
        
        # 毛利率对比
        if math.isfinite(metrics.gross_margin) and metrics.gross_margin >= cls.INDUSTRY_BENCHMARKS["gross_margin"]["excellent"]:
            comparisons["gross_margin"] = "excellent"
        elif math.isfinite(metrics.gross_margin) and metrics.gross_margin >= cls.INDUSTRY_BENCHMARKS["gross_margin"]["good"]:
            comparisons["gross_margin"] = "good"
        elif math.isfinite(metrics.gross_margin) and metrics.gross_margin >= cls.INDUSTRY_BENCHMARKS["gross_margin"]["avg"]:
            comparisons["gross_margin"] = "average"
        elif math.isfinite(metrics.gross_margin):
            comparisons["gross_margin"] = "below_average"
        
        # 净利率对比
        if metrics.net_margin >= cls.INDUSTRY_BENCHMARKS["net_margin"]["excellent"]:
            comparisons["net_margin"] = "excellent"
        elif metrics.net_margin >= cls.INDUSTRY_BENCHMARKS["net_margin"]["good"]:
            comparisons["net_margin"] = "good"
        elif metrics.net_margin >= cls.INDUSTRY_BENCHMARKS["net_margin"]["avg"]:
            comparisons["net_margin"] = "average"
        else:
            comparisons["net_margin"] = "below_average"
        
        # ROE对比
        if metrics.roe >= cls.INDUSTRY_BENCHMARKS["roe"]["excellent"]:
            comparisons["roe"] = "excellent"
        elif metrics.roe >= cls.INDUSTRY_BENCHMARKS["roe"]["good"]:
            comparisons["roe"] = "good"
        elif metrics.roe >= cls.INDUSTRY_BENCHMARKS["roe"]["avg"]:
            comparisons["roe"] = "average"
        else:
            comparisons["roe"] = "below_average"
        
        # 资产负债率对比（越低越好）
        if metrics.debt_ratio <= cls.INDUSTRY_BENCHMARKS["debt_ratio"]["excellent"]:
            comparisons["debt_ratio"] = "excellent"
        elif metrics.debt_ratio <= cls.INDUSTRY_BENCHMARKS["debt_ratio"]["good"]:
            comparisons["debt_ratio"] = "good"
        elif metrics.debt_ratio <= cls.INDUSTRY_BENCHMARKS["debt_ratio"]["avg"]:
            comparisons["debt_ratio"] = "average"
        else:
            comparisons["debt_ratio"] = "high_risk"
        
        return comparisons
    
    @staticmethod
    def detect_anomalies(metrics: FinancialMetrics) -> List[Dict]:
        """
        检测财务异常
        
        Args:
            metrics: 财务指标
        
        Returns:
            异常列表
        """
        anomalies = []
        
        # 异常1: 净利润为负
        if metrics.net_profit < 0:
            anomalies.append({
                "type": "loss",
                "severity": "high",
                "metric": "net_profit",
                "value": metrics.net_profit,
                "description": "企业处于亏损状态"
            })
        
        # 异常2: 资产负债率过高
        if metrics.debt_ratio > 0.80:
            anomalies.append({
                "type": "high_leverage",
                "severity": "high",
                "metric": "debt_ratio",
                "value": metrics.debt_ratio,
                "description": "资产负债率过高，财务风险较大"
            })
        elif metrics.debt_ratio > 0.70:
            anomalies.append({
                "type": "high_leverage",
                "severity": "medium",
                "metric": "debt_ratio",
                "value": metrics.debt_ratio,
                "description": "资产负债率偏高，需关注偿债能力"
            })
        
        # 异常3: 流动比率过低
        if math.isfinite(metrics.current_ratio) and metrics.current_ratio < 1.0:
            anomalies.append({
                "type": "liquidity_risk",
                "severity": "high",
                "metric": "current_ratio",
                "value": metrics.current_ratio,
                "description": "流动比率低于1，短期偿债压力大"
            })
        
        # 异常4: 经营现金流为负
        if metrics.operating_cash_flow < 0:
            anomalies.append({
                "type": "cash_flow",
                "severity": "medium",
                "metric": "operating_cash_flow",
                "value": metrics.operating_cash_flow,
                "description": "经营现金流为负，造血能力不足"
            })
        
        # 异常5: 毛利率异常低
        if math.isfinite(metrics.gross_margin) and metrics.gross_margin < 0.10:
            anomalies.append({
                "type": "low_margin",
                "severity": "medium",
                "metric": "gross_margin",
                "value": metrics.gross_margin,
                "description": "毛利率过低，产品竞争力可能不足"
            })
        
        return anomalies


# 便捷函数
def calculate_financial_metrics(data: Dict) -> FinancialMetrics:
    """便捷函数：计算财务指标"""
    return FinancialCalculator.calculate_all_metrics(data)


def compare_with_industry(metrics: FinancialMetrics) -> Dict[str, str]:
    """便捷函数：行业对比"""
    return FinancialCalculator.compare_with_industry(metrics)


def detect_financial_anomalies(metrics: FinancialMetrics) -> List[Dict]:
    """便捷函数：检测异常"""
    return FinancialCalculator.detect_anomalies(metrics)
