"""Scenario simulation utilities for operating-impact What-if analysis."""

from dataclasses import dataclass, field
from enum import Enum
from typing import Any, Dict, List, Optional, Sequence, Tuple

import numpy as np


class SimulationType(Enum):
    REVENUE_GROWTH = "revenue_growth"
    COST_CHANGE = "cost_change"
    MARGIN_CHANGE = "margin_change"
    MULTI_FACTOR = "multi_factor"


class ScenarioLevel(Enum):
    PESSIMISTIC = "pessimistic"
    BASELINE = "baseline"
    OPTIMISTIC = "optimistic"


@dataclass
class ScenarioConfig:
    name: str
    description: str
    parameter_changes: Dict[str, float]
    probability: float = 0.33


@dataclass
class SimulationScenario:
    scenario_name: str
    level: ScenarioLevel
    parameter_changes: Dict[str, float]
    projected_revenue: float
    projected_cost: float
    projected_profit: float
    projected_margin: float
    year: int
    revenue_change_pct: float
    cost_change_pct: float
    profit_change_pct: float
    margin_change_bp: float
    operating_signal: str
    cashflow_pressure: str
    confidence_note: str


@dataclass
class SensitivityResult:
    parameter: str
    base_value: float
    elasticity: float
    sensitivity_level: str
    operating_focus: str
    tornado_rank: int
    critical_threshold: Optional[float] = None


@dataclass
class MonteCarloResult:
    mean: float
    std: float
    percentile_5: float
    percentile_95: float
    probability_positive: float
    distribution: List[float] = field(default_factory=list)


@dataclass
class SimulationResult:
    simulation_type: SimulationType
    base_metrics: Dict[str, float]
    scenarios: List[SimulationScenario]
    sensitivity_analysis: List[SensitivityResult]
    monte_carlo: Optional[MonteCarloResult] = None
    recommendations: List[str] = field(default_factory=list)


class ScenarioSimulator:
    """Single-variable simulator focused on operating impact, not valuation."""

    INDUSTRY_BENCHMARKS = {
        "net_margin": {"avg": 0.05, "good": 0.10},
        "revenue_growth": {"avg": 0.15, "good": 0.25},
        "cost_growth": {"avg": 0.10, "good": 0.08},
    }

    def __init__(self) -> None:
        self.simulation_count = 0

    def simulate_revenue_growth(
        self,
        base_revenue: float,
        base_cost: float,
        growth_scenarios: Optional[Sequence[float]] = None,
        years: int = 3,
        net_margin_assumption: Optional[float] = None,
    ) -> SimulationResult:
        self.simulation_count += 1
        growth_scenarios = list(growth_scenarios or [-0.10, 0.05, 0.15, 0.25])

        base_profit = base_revenue - base_cost
        base_margin = (
            net_margin_assumption
            if net_margin_assumption is not None
            else (base_profit / base_revenue if base_revenue > 0 else 0.0)
        )
        base_metrics = self._base_metrics(base_revenue, base_cost)

        scenarios = [
            self._build_revenue_scenario(
                base_revenue=base_revenue,
                base_margin=base_margin,
                base_cost=base_cost,
                base_profit=base_profit,
                growth=growth,
                years=years,
            )
            for growth in growth_scenarios
        ]

        sensitivity = self._calculate_sensitivity(
            parameter="revenue_growth",
            base_value=base_revenue,
            parameter_values=growth_scenarios,
            profit_changes=[scenario.profit_change_pct for scenario in scenarios],
            critical_threshold=0.0,
            operating_focus="优先验证销量兑现、价格竞争和扩产节奏是否同步匹配。",
        )

        recommendations = self._generate_revenue_recommendations(scenarios, base_profit)

        return SimulationResult(
            simulation_type=SimulationType.REVENUE_GROWTH,
            base_metrics=base_metrics,
            scenarios=scenarios,
            sensitivity_analysis=[sensitivity],
            recommendations=recommendations,
        )

    def simulate_cost_change(
        self,
        base_revenue: float,
        base_cost: float,
        cost_change_scenarios: Optional[Sequence[float]] = None,
        years: int = 3,
    ) -> SimulationResult:
        self.simulation_count += 1
        cost_change_scenarios = list(cost_change_scenarios or [-0.15, -0.05, 0.05, 0.15])

        base_profit = base_revenue - base_cost
        base_metrics = self._base_metrics(base_revenue, base_cost)

        scenarios = [
            self._build_cost_scenario(
                base_revenue=base_revenue,
                base_cost=base_cost,
                base_profit=base_profit,
                cost_change=cost_change,
                years=years,
            )
            for cost_change in cost_change_scenarios
        ]

        sensitivity = self._calculate_sensitivity(
            parameter="cost_change",
            base_value=base_cost,
            parameter_values=cost_change_scenarios,
            profit_changes=[scenario.profit_change_pct for scenario in scenarios],
            critical_threshold=0.05,
            operating_focus="重点观察原材料、折旧和费用投放是否快于收入兑现。",
        )

        recommendations = self._generate_cost_recommendations(scenarios)

        return SimulationResult(
            simulation_type=SimulationType.COST_CHANGE,
            base_metrics=base_metrics,
            scenarios=scenarios,
            sensitivity_analysis=[sensitivity],
            recommendations=recommendations,
        )

    def simulate_margin_change(
        self,
        base_revenue: float,
        base_margin: float,
        margin_scenarios: Optional[Sequence[float]] = None,
        years: int = 3,
    ) -> SimulationResult:
        self.simulation_count += 1
        margin_scenarios = list(margin_scenarios or [0.02, 0.05, 0.10, 0.15])

        base_profit = base_revenue * base_margin
        base_cost = base_revenue - base_profit
        base_metrics = self._base_metrics(base_revenue, base_cost)

        scenarios = [
            self._build_margin_scenario(
                base_revenue=base_revenue,
                base_cost=base_cost,
                base_profit=base_profit,
                base_margin=base_margin,
                margin=margin,
                years=years,
            )
            for margin in margin_scenarios
        ]

        sensitivity = self._calculate_sensitivity(
            parameter="net_margin",
            base_value=base_margin,
            parameter_values=[margin - base_margin for margin in margin_scenarios],
            profit_changes=[scenario.profit_change_pct for scenario in scenarios],
            critical_threshold=0.01,
            operating_focus="优先修复产品结构、价格纪律和产能利用率。",
        )

        recommendations = self._generate_margin_recommendations(scenarios, base_margin)

        return SimulationResult(
            simulation_type=SimulationType.MARGIN_CHANGE,
            base_metrics=base_metrics,
            scenarios=scenarios,
            sensitivity_analysis=[sensitivity],
            recommendations=recommendations,
        )

    def monte_carlo_simulation(
        self,
        base_revenue: float,
        base_cost: float,
        revenue_uncertainty: Tuple[float, float] = (-0.20, 0.30),
        cost_uncertainty: Tuple[float, float] = (-0.10, 0.20),
        n_simulations: int = 1000,
        years: int = 3,
    ) -> MonteCarloResult:
        base_profit = base_revenue - base_cost
        base_margin = base_profit / base_revenue if base_revenue > 0 else 0.0
        revenue_mid = (revenue_uncertainty[0] + revenue_uncertainty[1]) / 2
        cost_mid = (cost_uncertainty[0] + cost_uncertainty[1]) / 2
        revenue_sigma = max((revenue_uncertainty[1] - revenue_uncertainty[0]) / 4, 0.01)
        cost_sigma = max((cost_uncertainty[1] - cost_uncertainty[0]) / 4, 0.01)

        results: List[float] = []
        for _ in range(n_simulations):
            revenue_growth = float(np.clip(np.random.normal(revenue_mid, revenue_sigma), *revenue_uncertainty))
            cost_change = float(np.clip(np.random.normal(cost_mid, cost_sigma), *cost_uncertainty))

            projected_revenue = base_revenue * ((1 + revenue_growth) ** years)
            revenue_based_profit = projected_revenue * base_margin
            projected_cost = max(projected_revenue - revenue_based_profit, 0.0) * ((1 + cost_change) ** years)
            projected_profit = projected_revenue - projected_cost
            results.append(projected_profit)

        results_array = np.array(results)
        return MonteCarloResult(
            mean=float(np.mean(results_array)),
            std=float(np.std(results_array)),
            percentile_5=float(np.percentile(results_array, 5)),
            percentile_95=float(np.percentile(results_array, 95)),
            probability_positive=float(np.sum(results_array > 0) / len(results_array)),
            distribution=results_array.tolist()[:100],
        )

    def _base_metrics(self, base_revenue: float, base_cost: float) -> Dict[str, float]:
        base_profit = base_revenue - base_cost
        base_margin = base_profit / base_revenue if base_revenue > 0 else 0.0
        return {
            "revenue": round(base_revenue, 2),
            "cost": round(base_cost, 2),
            "profit": round(base_profit, 2),
            "margin": round(base_margin, 4),
        }

    def _build_revenue_scenario(
        self,
        *,
        base_revenue: float,
        base_margin: float,
        base_cost: float,
        base_profit: float,
        growth: float,
        years: int,
    ) -> SimulationScenario:
        projected_revenue = base_revenue * ((1 + growth) ** years)
        projected_profit = projected_revenue * base_margin
        projected_cost = max(projected_revenue - projected_profit, 0.0)
        projected_margin = projected_profit / projected_revenue if projected_revenue > 0 else 0.0

        return SimulationScenario(
            scenario_name=self._format_revenue_scenario_name(growth),
            level=self._level_for_revenue_growth(growth),
            parameter_changes={"revenue_growth": growth},
            projected_revenue=round(projected_revenue, 2),
            projected_cost=round(projected_cost, 2),
            projected_profit=round(projected_profit, 2),
            projected_margin=round(projected_margin, 4),
            year=years,
            revenue_change_pct=round(self._safe_pct_change(projected_revenue, base_revenue), 4),
            cost_change_pct=round(self._safe_pct_change(projected_cost, base_cost), 4),
            profit_change_pct=round(self._safe_pct_change(projected_profit, base_profit), 4),
            margin_change_bp=round((projected_margin - base_margin) * 10000, 1),
            operating_signal=self._describe_revenue_signal(growth),
            cashflow_pressure=self._describe_expansion_pressure(growth),
            confidence_note="仅基于收入变化单变量推演，未纳入价格、汇率和产能约束。",
        )

    def _build_cost_scenario(
        self,
        *,
        base_revenue: float,
        base_cost: float,
        base_profit: float,
        cost_change: float,
        years: int,
    ) -> SimulationScenario:
        projected_revenue = base_revenue
        projected_cost = base_cost * ((1 + cost_change) ** years)
        projected_profit = projected_revenue - projected_cost
        projected_margin = projected_profit / projected_revenue if projected_revenue > 0 else 0.0
        base_margin = base_profit / base_revenue if base_revenue > 0 else 0.0

        return SimulationScenario(
            scenario_name=self._format_cost_scenario_name(cost_change),
            level=self._level_for_cost_change(cost_change),
            parameter_changes={"cost_change": cost_change},
            projected_revenue=round(projected_revenue, 2),
            projected_cost=round(projected_cost, 2),
            projected_profit=round(projected_profit, 2),
            projected_margin=round(projected_margin, 4),
            year=years,
            revenue_change_pct=0.0,
            cost_change_pct=round(self._safe_pct_change(projected_cost, base_cost), 4),
            profit_change_pct=round(self._safe_pct_change(projected_profit, base_profit), 4),
            margin_change_bp=round((projected_margin - base_margin) * 10000, 1),
            operating_signal=self._describe_cost_signal(cost_change),
            cashflow_pressure=(
                "成本上行时现金消耗更快，需同步管理库存、采购和费用节奏。"
                if cost_change > 0
                else "成本回落有助于利润修复，但仍需确认降本是否可持续。"
            ),
            confidence_note="仅基于成本变化单变量推演，未纳入收入联动和价格传导。",
        )

    def _build_margin_scenario(
        self,
        *,
        base_revenue: float,
        base_cost: float,
        base_profit: float,
        base_margin: float,
        margin: float,
        years: int,
    ) -> SimulationScenario:
        projected_revenue = base_revenue
        projected_profit = projected_revenue * margin
        projected_cost = projected_revenue - projected_profit

        return SimulationScenario(
            scenario_name=f"净利率 {margin:.1%}",
            level=self._level_for_margin(margin, base_margin),
            parameter_changes={"net_margin": margin},
            projected_revenue=round(projected_revenue, 2),
            projected_cost=round(projected_cost, 2),
            projected_profit=round(projected_profit, 2),
            projected_margin=round(margin, 4),
            year=years,
            revenue_change_pct=0.0,
            cost_change_pct=round(self._safe_pct_change(projected_cost, base_cost), 4),
            profit_change_pct=round(self._safe_pct_change(projected_profit, base_profit), 4),
            margin_change_bp=round((margin - base_margin) * 10000, 1),
            operating_signal=self._describe_margin_signal(margin, base_margin),
            cashflow_pressure=(
                "利润率修复时经营现金流通常更稳。"
                if margin >= base_margin
                else "利润率承压时需要同步压缩库存和资本开支。"
            ),
            confidence_note="仅基于利润率变化单变量推演，适合判断结构修复，不适合外推估值。",
        )

    def _calculate_sensitivity(
        self,
        *,
        parameter: str,
        base_value: float,
        parameter_values: Sequence[float],
        profit_changes: Sequence[float],
        operating_focus: str,
        critical_threshold: Optional[float] = None,
    ) -> SensitivityResult:
        elasticities: List[float] = []
        for parameter_value, profit_change in zip(parameter_values, profit_changes):
            if abs(parameter_value) < 1e-9:
                continue
            elasticities.append(abs(profit_change / parameter_value))

        elasticity = float(np.mean(elasticities)) if elasticities else 0.0
        if elasticity >= 2:
            sensitivity_level = "high"
        elif elasticity >= 1:
            sensitivity_level = "medium"
        else:
            sensitivity_level = "low"

        return SensitivityResult(
            parameter=parameter,
            base_value=round(base_value, 4),
            elasticity=round(elasticity, 2),
            sensitivity_level=sensitivity_level,
            operating_focus=operating_focus,
            tornado_rank=0,
            critical_threshold=critical_threshold,
        )

    def _generate_revenue_recommendations(
        self,
        scenarios: Sequence[SimulationScenario],
        base_profit: float,
    ) -> List[str]:
        if not scenarios:
            return ["缺少情景输入，暂时无法形成经营建议。"]

        best = max(scenarios, key=lambda item: item.projected_profit)
        worst = min(scenarios, key=lambda item: item.projected_profit)
        recommendations = [
            f"先盯销量兑现。最差情景下利润较基准变动 {worst.profit_change_pct:+.0%}，收入弹性会直接放大到利润端。",
            f"再看扩张节奏。若进入 {best.scenario_name}，要同步核对库存、资本开支和回款是否跟上。",
        ]
        if base_profit <= 0:
            recommendations.append("当前基准利润偏弱，What-if 结果更适合用来判断扭亏难度，而不是外推高弹性。")
        return recommendations

    def _generate_cost_recommendations(self, scenarios: Sequence[SimulationScenario]) -> List[str]:
        if not scenarios:
            return ["缺少情景输入，暂时无法形成经营建议。"]

        worst = min(scenarios, key=lambda item: item.projected_profit)
        best = max(scenarios, key=lambda item: item.projected_profit)
        return [
            f"优先守毛利。{worst.scenario_name} 下利润率变化 {worst.margin_change_bp:+.0f}bp，说明成本传导是关键变量。",
            f"同步看采购与费用纪律。{best.scenario_name} 只能说明降本空间，不代表降本一定可持续。",
        ]

    def _generate_margin_recommendations(
        self,
        scenarios: Sequence[SimulationScenario],
        base_margin: float,
    ) -> List[str]:
        if not scenarios:
            return ["缺少情景输入，暂时无法形成经营建议。"]

        best = max(scenarios, key=lambda item: item.projected_margin)
        worst = min(scenarios, key=lambda item: item.projected_margin)
        return [
            f"优先修复产品结构和价格纪律。利润率从 {base_margin:.1%} 走到 {best.projected_margin:.1%} 时，利润弹性会明显改善。",
            f"若落入 {worst.scenario_name}，应先压库存和资本开支，避免利润率下滑继续侵蚀现金流。",
        ]

    def _format_revenue_scenario_name(self, growth: float) -> str:
        direction = "增长" if growth >= 0 else "下滑"
        return f"收入{direction} {abs(growth):.0%}"

    def _format_cost_scenario_name(self, cost_change: float) -> str:
        direction = "上升" if cost_change >= 0 else "下降"
        return f"成本{direction} {abs(cost_change):.0%}"

    def _level_for_revenue_growth(self, growth: float) -> ScenarioLevel:
        if growth <= 0:
            return ScenarioLevel.PESSIMISTIC
        if growth >= 0.12:
            return ScenarioLevel.OPTIMISTIC
        return ScenarioLevel.BASELINE

    def _level_for_cost_change(self, cost_change: float) -> ScenarioLevel:
        if cost_change >= 0.10:
            return ScenarioLevel.PESSIMISTIC
        if cost_change < 0:
            return ScenarioLevel.OPTIMISTIC
        return ScenarioLevel.BASELINE

    def _level_for_margin(self, margin: float, base_margin: float) -> ScenarioLevel:
        if margin < base_margin:
            return ScenarioLevel.PESSIMISTIC
        if margin > base_margin:
            return ScenarioLevel.OPTIMISTIC
        return ScenarioLevel.BASELINE

    def _describe_revenue_signal(self, growth: float) -> str:
        if growth <= 0:
            return "需求走弱时，利润和回款通常同步承压。"
        if growth >= 0.15:
            return "需求放量会改善利润，但要验证产能、交付和回款是否匹配。"
        return "温和增长更适合验证销量兑现质量，而不是追求激进扩张。"

    def _describe_expansion_pressure(self, growth: float) -> str:
        if growth >= 0.15:
            return "high"
        if growth >= 0.05:
            return "medium"
        return "low"

    def _describe_cost_signal(self, cost_change: float) -> str:
        if cost_change > 0:
            return "成本抬升会直接挤压利润率，优先观察提价与降本是否同步。"
        return "成本回落有助于利润修复，但仍需确认是否来自可持续改善。"

    def _describe_margin_signal(self, margin: float, base_margin: float) -> str:
        if margin > base_margin:
            return "利润率修复通常对应产品结构改善或价格竞争缓和。"
        if margin < base_margin:
            return "利润率下滑往往意味着价格压力、低毛利产品占比上升或成本传导失效。"
        return "利润率维持基准，重点继续验证收入兑现与费用节奏。"

    def _safe_pct_change(self, current_value: float, base_value: float) -> float:
        if abs(base_value) < 1e-9:
            if abs(current_value) < 1e-9:
                return 0.0
            return 1.0 if current_value > 0 else -1.0
        return (current_value - base_value) / abs(base_value)

    def to_dict(self, result: SimulationResult) -> Dict[str, Any]:
        return {
            "simulation_type": result.simulation_type.value,
            "base_metrics": result.base_metrics,
            "scenarios": [
                {
                    "scenario_name": scenario.scenario_name,
                    "level": scenario.level.value,
                    "parameter_changes": scenario.parameter_changes,
                    "projected_revenue": scenario.projected_revenue,
                    "projected_cost": scenario.projected_cost,
                    "projected_profit": scenario.projected_profit,
                    "projected_margin": scenario.projected_margin,
                    "year": scenario.year,
                    "revenue_change_pct": scenario.revenue_change_pct,
                    "cost_change_pct": scenario.cost_change_pct,
                    "profit_change_pct": scenario.profit_change_pct,
                    "margin_change_bp": scenario.margin_change_bp,
                    "operating_signal": scenario.operating_signal,
                    "cashflow_pressure": scenario.cashflow_pressure,
                    "confidence_note": scenario.confidence_note,
                }
                for scenario in result.scenarios
            ],
            "sensitivity_analysis": [
                {
                    "parameter": sensitivity.parameter,
                    "base_value": sensitivity.base_value,
                    "elasticity": sensitivity.elasticity,
                    "sensitivity_level": sensitivity.sensitivity_level,
                    "operating_focus": sensitivity.operating_focus,
                    "tornado_rank": sensitivity.tornado_rank,
                    "critical_threshold": sensitivity.critical_threshold,
                }
                for sensitivity in result.sensitivity_analysis
            ],
            "monte_carlo": {
                "mean": result.monte_carlo.mean,
                "std": result.monte_carlo.std,
                "percentile_5": result.monte_carlo.percentile_5,
                "percentile_95": result.monte_carlo.percentile_95,
                "probability_positive": result.monte_carlo.probability_positive,
            }
            if result.monte_carlo
            else None,
            "recommendations": result.recommendations,
        }


def create_simulator() -> ScenarioSimulator:
    return ScenarioSimulator()


def run_revenue_simulation(
    base_revenue: float,
    base_cost: float,
    growth_rates: Optional[Sequence[float]] = None,
) -> SimulationResult:
    simulator = ScenarioSimulator()
    return simulator.simulate_revenue_growth(base_revenue, base_cost, growth_rates)


def run_cost_simulation(
    base_revenue: float,
    base_cost: float,
    cost_changes: Optional[Sequence[float]] = None,
) -> SimulationResult:
    simulator = ScenarioSimulator()
    return simulator.simulate_cost_change(base_revenue, base_cost, cost_changes)
