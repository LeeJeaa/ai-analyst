import {
  ArrowLeft,
  ArrowRight,
  BarChart3,
  Layers3,
  SlidersHorizontal,
  Sparkles,
} from "lucide-react";
import { useMemo, useState } from "react";
import { Link, useNavigate } from "react-router-dom";

import CompanySearchSelect from "@/components/analysis/CompanySearchSelect";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { useCompanyCatalog } from "@/hooks/useCompanyCatalogV2";
import { normalizeDraft, writeAnalysisDraft } from "@/lib/analysisSession";
import { readStoredRole } from "@/lib/rolePreference";
import { buildSimulationQuestion } from "@/lib/simulationQuestion";
import type { AnalysisResult, UserType } from "@/types/apiTypes";

type SimulationMode = "revenue_growth" | "cost_change";
type ScenarioLevel = "conservative" | "base" | "aggressive";

type ScenarioRecord = Record<string, unknown>;

const latestAnalysisResultStorageKey = "latest-analysis-result-v1";
const glassCardClass =
  "overflow-hidden rounded-[32px] border border-white/15 bg-white/10 shadow-[0_24px_80px_rgba(15,23,42,0.45)] backdrop-blur-2xl";
const glassPanelClass = "rounded-[28px] border border-white/15 bg-white/8 backdrop-blur-xl";

const modeMeta = {
  revenue_growth: {
    label: "收入变化仿真",
    summary: "用于判断销量兑现、价格竞争和扩张节奏变化后，对利润与现金流的影响。",
  },
  cost_change: {
    label: "成本变化仿真",
    summary: "用于判断原材料、费用投放和制造成本波动后，对毛利和经营压力的影响。",
  },
} as const;

const roleLens: Record<UserType, { label: string; summary: string }> = {
  investor: {
    label: "投资者视角",
    summary: "更关注利润兑现、现金流安全边际和关键假设能否被验证。",
  },
  manager: {
    label: "管理层视角",
    summary: "更关注销量兑现、成本传导、库存节奏和资本开支是否匹配。",
  },
  regulator: {
    label: "监管者视角",
    summary: "更关注利润波动、财务韧性和潜在的经营脆弱点。",
  },
};

const scenarioLevelMeta: Record<ScenarioLevel, { label: string; delta: number }> = {
  conservative: { label: "保守场景", delta: 0.06 },
  base: { label: "基准场景", delta: 0.12 },
  aggressive: { label: "进取场景", delta: 0.2 },
};

function isRecord(value: unknown): value is Record<string, unknown> {
  return typeof value === "object" && value !== null && !Array.isArray(value);
}

function readLatestResult(): AnalysisResult | null {
  try {
    const raw = sessionStorage.getItem(latestAnalysisResultStorageKey);
    if (!raw) return null;
    const parsed = JSON.parse(raw) as { result?: AnalysisResult };
    return parsed.result ?? null;
  } catch {
    return null;
  }
}

function readNumber(value: unknown) {
  return typeof value === "number" && Number.isFinite(value) ? value : null;
}

function formatPercentDelta(value: unknown) {
  const numeric = readNumber(value);
  if (numeric === null) return "--";
  const sign = numeric > 0 ? "+" : "";
  return `${sign}${(numeric * 100).toFixed(1)}%`;
}

function formatMarginBp(value: unknown) {
  const numeric = readNumber(value);
  if (numeric === null) return "--";
  const sign = numeric > 0 ? "+" : "";
  return `${sign}${numeric.toFixed(0)}bp`;
}

function formatAmount(value: unknown) {
  const numeric = readNumber(value);
  if (numeric === null) return "--";
  return numeric.toLocaleString("zh-CN", { maximumFractionDigits: 0 });
}

function getScenarioLabel(value: unknown, index: number) {
  return typeof value === "string" && value.trim() ? value : `场景 ${index + 1}`;
}

function buildSimulationQuery(companyName: string, mode: SimulationMode) {
  return buildSimulationQuestion(companyName, mode);
}
function buildScenarioValues(mode: SimulationMode, level: ScenarioLevel) {
  const delta = scenarioLevelMeta[level].delta;
  const downside = mode === "revenue_growth" ? -delta / 2 : 0;
  return [downside, delta / 2, delta].map((value) => Number(value.toFixed(4)));
}

function buildScenarioCards(record: ScenarioRecord) {
  return [
    {
      label: "收入变化",
      value: formatPercentDelta(record.revenue_change_pct),
      hint: `预计收入 ${formatAmount(record.projected_revenue)}`,
    },
    {
      label: "利润变化",
      value: formatPercentDelta(record.profit_change_pct),
      hint: `预计利润 ${formatAmount(record.projected_profit)}`,
    },
    {
      label: "利润率变动",
      value: formatMarginBp(record.margin_change_bp),
      hint: typeof record.projected_margin === "number" ? `预计利润率 ${(record.projected_margin as number * 100).toFixed(1)}%` : "--",
    },
    {
      label: "现金流压力",
      value: typeof record.cashflow_pressure === "string" ? record.cashflow_pressure : "--",
      hint: typeof record.operating_signal === "string" ? record.operating_signal : "--",
    },
  ];
}

function parseSimulationRecord(value: unknown) {
  if (isRecord(value)) {
    return value;
  }
  if (typeof value !== "string" || !value.trim()) {
    return null;
  }
  try {
    const parsed = JSON.parse(value) as unknown;
    return isRecord(parsed) ? parsed : null;
  } catch {
    return null;
  }
}

export default function SimulationPageClean() {
  const navigate = useNavigate();
  const storedRole = readStoredRole() ?? "investor";
  const latestResult = readLatestResult();
  const latestSimulation = parseSimulationRecord(latestResult?.simulation_results);
  const scenarioRows = Array.isArray(latestSimulation?.scenarios) ? latestSimulation.scenarios.slice(0, 6) : [];
  const {
    companies: companyCatalog,
    loading: companyCatalogLoading,
    error: companyCatalogError,
    source: companyCatalogSource,
  } = useCompanyCatalog();

  const [companyCode, setCompanyCode] = useState(latestResult?.company_codes?.[0] ?? "002594");
  const [mode, setMode] = useState<SimulationMode>("revenue_growth");
  const [scenarioLevel, setScenarioLevel] = useState<ScenarioLevel>("base");

  const company = useMemo(
    () => companyCatalog.find((item) => item.code === companyCode) ?? companyCatalog[0] ?? null,
    [companyCatalog, companyCode],
  );
  const lens = roleLens[storedRole];
  const simulationParams = useMemo(
    () => ({
      scenario_name: `${modeMeta[mode].label} · ${scenarioLevelMeta[scenarioLevel].label}`,
      variable: mode,
      scenarios: buildScenarioValues(mode, scenarioLevel),
      years: 1,
      scenario_level: scenarioLevel,
    }),
    [mode, scenarioLevel],
  );
  const generatedQuestion = useMemo(() => (company ? buildSimulationQuery(company.name, mode) : ""), [company, mode]);
  const analysisHref = useMemo(() => {
    if (!company) return "/analysis";

    const params = new URLSearchParams({
      role: storedRole,
      company_code: company.code,
      company_name: company.name,
      query: generatedQuestion,
      enable_simulation: "1",
      source: "simulation",
      simulation_variable: simulationParams.variable,
      simulation_scenarios: simulationParams.scenarios.join(","),
      simulation_years: String(simulationParams.years),
      simulation_level: simulationParams.scenario_level,
      simulation_name: simulationParams.scenario_name,
    });
    return `/analysis/question?${params.toString()}`;
  }, [company, generatedQuestion, simulationParams, storedRole]);

  const persistSimulationDraft = () => {
    if (!company) {
      return;
    }

    writeAnalysisDraft(
      normalizeDraft({
        query: generatedQuestion,
        company_codes: [company.code],
        company_name: company.name,
        user_type: storedRole,
        enable_simulation: true,
        simulation_params: simulationParams,
        source: "simulation",
      }),
    );
  };

  const launchSimulationAnalysis = () => {
    if (!company) {
      return;
    }
    persistSimulationDraft();
    navigate(analysisHref);
  };

  const preview = useMemo(() => {
    const delta = scenarioLevelMeta[scenarioLevel].delta;
    if (mode === "revenue_growth") {
      return {
        title: `${modeMeta[mode].label} · ${scenarioLevelMeta[scenarioLevel].label}`,
        revenueImpact: `±${Math.round(delta * 100)}%`,
        profitImpact: `约 ${Math.round(delta * 120)}% 弹性`,
        riskTilt: delta >= 0.15 ? "同步关注库存和资本开支" : "优先验证销量兑现质量",
        summary: `这组仿真会优先回答 ${company?.name ?? "目标企业"} 的需求变化能否真正转化为利润与现金流改善，而不是直接外推出估值。`,
      };
    }

    return {
      title: `${modeMeta[mode].label} · ${scenarioLevelMeta[scenarioLevel].label}`,
      revenueImpact: "收入默认不变",
      profitImpact: `约 ${Math.round(delta * 140)}% 压力/改善`,
      riskTilt: delta >= 0.15 ? "重点盯毛利与回款" : "重点盯降本持续性",
      summary: `这组仿真会优先回答 ${company?.name ?? "目标企业"} 的成本波动会怎样影响利润率、经营现金流和执行节奏。`,
    };
  }, [company?.name, mode, scenarioLevel]);

  return (
    <div className="space-y-6">
      <div className="space-y-3 text-center">
        <Badge className="border border-white/15 bg-white/10 px-3 py-1 text-slate-100 backdrop-blur-md" variant="outline">
          情景仿真
        </Badge>
        <div className="space-y-2">
          <h1 className="text-3xl font-semibold tracking-tight text-white md:text-5xl">经营影响仿真配置</h1>
          <p className="mx-auto max-w-3xl text-sm leading-6 text-slate-300 md:text-base">
            这里不再展示伪精确估值，而是把 What-if 聚焦到收入、利润、利润率、现金流压力和经营执行风险。
          </p>
        </div>
        <div className="flex flex-wrap items-center justify-center gap-3">
          <Button asChild className="rounded-full border-white/15 bg-white/10 text-white hover:bg-white/15" variant="outline">
            <Link to="/dashboard">
              <ArrowLeft className="h-4 w-4" />
              返回仪表盘
            </Link>
          </Button>
          <Button
            className="rounded-full border border-white/20 bg-[linear-gradient(135deg,rgba(96,165,250,0.9),rgba(167,139,250,0.85))] text-white shadow-[0_0_0_1px_rgba(255,255,255,0.08),0_0_30px_rgba(96,165,250,0.28)] hover:scale-[1.01] hover:shadow-[0_0_0_1px_rgba(255,255,255,0.12),0_0_36px_rgba(96,165,250,0.38)]"
            onClick={launchSimulationAnalysis}
            type="button"
          >
            发起新的仿真任务
            <ArrowRight className="h-4 w-4" />
          </Button>
        </div>
      </div>

      <div className="grid gap-4 xl:grid-cols-[1fr_1fr]">
        <Card className={glassCardClass}>
          <CardHeader className="border-b border-white/10 pb-5">
            <div className="flex flex-col gap-4 lg:flex-row lg:items-end lg:justify-between">
              <div className="space-y-3">
                <div className="w-fit rounded-2xl border border-white/15 bg-white/10 p-3 backdrop-blur-md">
                  <SlidersHorizontal className="h-5 w-5 text-blue-200" />
                </div>
                <div className="space-y-2">
                  <CardTitle className="text-2xl text-white">仿真任务配置</CardTitle>
                  <CardDescription className="max-w-2xl text-sm leading-6 text-slate-300">
                    选定企业、变量和场景强度后，系统会自动生成经营影响导向的问题并跳转到分析主链路。
                  </CardDescription>
                </div>
              </div>
              <div className="rounded-[24px] border border-sky-300/20 bg-sky-400/10 p-4">
                <p className="text-xs uppercase tracking-[0.18em] text-sky-200">{lens.label}</p>
                <p className="mt-2 text-sm leading-6 text-slate-200">{lens.summary}</p>
                <p className="mt-2 text-xs leading-5 text-slate-300">
                  企业目录来源：{companyCatalogSource === "api" ? "在线目录" : "本地兜底目录"}
                  {companyCatalogLoading ? " · 加载中" : ""}
                  {companyCatalogError ? ` · ${companyCatalogError}` : ""}
                </p>
              </div>
            </div>
          </CardHeader>

          <CardContent className="space-y-5 p-6">
            <section className={`${glassPanelClass} p-5`}>
              <p className="text-sm font-medium text-white">目标企业</p>
              <div className="mt-4">
                <CompanySearchSelect
                  companies={companyCatalog}
                  value={company?.code ?? null}
                  onChange={(nextCode) => setCompanyCode(nextCode)}
                  placeholder="选择需要做仿真的企业"
                />
              </div>
              {company ? (
                <div className="mt-4 rounded-2xl border border-white/10 bg-black/20 p-4 text-sm leading-6 text-slate-300">
                  当前企业：{company.name}（{company.code}）
                </div>
              ) : null}
            </section>

            <section className={`${glassPanelClass} p-5`}>
              <p className="text-sm font-medium text-white">仿真模式</p>
              <div className="mt-4 grid gap-3 md:grid-cols-2">
                {(Object.entries(modeMeta) as Array<[SimulationMode, (typeof modeMeta)[SimulationMode]]>).map(([key, meta]) => (
                  <button
                    key={key}
                    className={`rounded-2xl border p-4 text-left transition ${
                      key === mode
                        ? "border-blue-300/30 bg-blue-400/10 text-white"
                        : "border-white/10 bg-black/20 text-slate-300 hover:bg-white/10 hover:text-white"
                    }`}
                    onClick={() => setMode(key)}
                    type="button"
                  >
                    <p className="text-sm font-medium">{meta.label}</p>
                    <p className="mt-2 text-xs leading-5 text-slate-300">{meta.summary}</p>
                  </button>
                ))}
              </div>
            </section>

            <section className={`${glassPanelClass} p-5`}>
              <p className="text-sm font-medium text-white">场景强度</p>
              <div className="mt-4 grid gap-3 md:grid-cols-3">
                {(Object.entries(scenarioLevelMeta) as Array<[ScenarioLevel, (typeof scenarioLevelMeta)[ScenarioLevel]]>).map(([key, meta]) => (
                  <button
                    key={key}
                    className={`rounded-2xl border p-4 text-left transition ${
                      key === scenarioLevel
                        ? "border-emerald-300/30 bg-emerald-400/10 text-white"
                        : "border-white/10 bg-black/20 text-slate-300 hover:bg-white/10 hover:text-white"
                    }`}
                    onClick={() => setScenarioLevel(key)}
                    type="button"
                  >
                    <p className="text-sm font-medium">{meta.label}</p>
                    <p className="mt-2 text-xs leading-5 text-slate-300">假设变化幅度：{Math.round(meta.delta * 100)}%</p>
                  </button>
                ))}
              </div>
            </section>

            <section className={`${glassPanelClass} p-5`}>
              <div className="flex items-center gap-3">
                <div className="rounded-2xl border border-white/15 bg-white/10 p-2 backdrop-blur-md">
                  <Sparkles className="h-4 w-4 text-blue-200" />
                </div>
                <div>
                  <p className="text-sm font-medium text-white">将自动生成的问题</p>
                  <p className="mt-1 text-xs text-slate-400">进入分析页后会直接带入这条 What-if 问题，不需要再手动填写。</p>
                </div>
              </div>
              <div className="mt-4 rounded-2xl border border-white/10 bg-black/20 p-4 text-sm leading-6 text-slate-200">
                {generatedQuestion || "请先选择企业。"}
              </div>
            </section>

            <section className={`${glassPanelClass} p-5`}>
              <div className="flex items-center gap-3">
                <div className="rounded-2xl border border-white/15 bg-white/10 p-2 backdrop-blur-md">
                  <Sparkles className="h-4 w-4 text-blue-200" />
                </div>
                <div>
                  <p className="text-sm font-medium text-white">当前场景预览</p>
                  <p className="mt-1 text-xs text-slate-400">这里只用于帮助理解方向，不替代正式分析结果。</p>
                </div>
              </div>
              <div className="mt-4 grid gap-3 sm:grid-cols-3">
                <div className="rounded-2xl border border-white/10 bg-black/20 p-4">
                  <p className="text-xs text-slate-400">收入扰动</p>
                  <p className="mt-2 text-2xl font-semibold text-white">{preview.revenueImpact}</p>
                </div>
                <div className="rounded-2xl border border-white/10 bg-black/20 p-4">
                  <p className="text-xs text-slate-400">利润弹性</p>
                  <p className="mt-2 text-2xl font-semibold text-white">{preview.profitImpact}</p>
                </div>
                <div className="rounded-2xl border border-white/10 bg-black/20 p-4">
                  <p className="text-xs text-slate-400">阅读重点</p>
                  <p className="mt-2 text-base font-semibold text-white">{preview.riskTilt}</p>
                </div>
              </div>
              <p className="mt-4 text-sm leading-6 text-slate-300">{preview.summary}</p>
            </section>
          </CardContent>
        </Card>

        <div className="space-y-4">
          <Card className={glassCardClass}>
            <CardHeader className="border-b border-white/10 pb-5">
              <div className="flex items-center gap-3">
                <div className="rounded-2xl border border-white/15 bg-white/10 p-3 backdrop-blur-md">
                  <BarChart3 className="h-5 w-5 text-blue-200" />
                </div>
                <div>
                  <CardTitle className="text-2xl text-white">最近一次仿真结果</CardTitle>
                  <CardDescription className="text-sm leading-6 text-slate-300">
                    结果只展示经营影响口径，不再对外输出伪精确估值。
                  </CardDescription>
                </div>
              </div>
            </CardHeader>
            <CardContent className="space-y-3 p-6">
              {scenarioRows.length ? (
                scenarioRows.map((scenario, index) => {
                  const record = isRecord(scenario) ? scenario : {};
                  return (
                    <div key={`${getScenarioLabel(record.scenario_name, index)}-${index}`} className="rounded-2xl border border-white/10 bg-black/20 p-4">
                      <p className="text-sm font-medium text-white">{getScenarioLabel(record.scenario_name, index)}</p>
                      <div className="mt-3 grid gap-3 sm:grid-cols-2 xl:grid-cols-4">
                        {buildScenarioCards(record).map((item) => (
                          <div key={`${item.label}-${item.value}`} className="rounded-xl border border-white/10 bg-white/5 p-3">
                            <p className="text-xs text-slate-400">{item.label}</p>
                            <p className="mt-1 text-sm font-medium text-white">{item.value}</p>
                            <p className="mt-2 text-xs leading-5 text-slate-400">{item.hint}</p>
                          </div>
                        ))}
                      </div>
                    </div>
                  );
                })
              ) : (
                <div className="rounded-2xl border border-dashed border-white/10 bg-black/20 p-5 text-sm leading-6 text-slate-300">
                  暂无仿真结果，可以从左侧配置后发起任务。
                </div>
              )}
            </CardContent>
          </Card>

          <Card className={glassPanelClass}>
            <CardHeader className="p-5">
              <div className="flex items-center gap-3">
                <div className="rounded-2xl border border-white/15 bg-white/10 p-3 backdrop-blur-md">
                  <Layers3 className="h-5 w-5 text-blue-200" />
                </div>
                <div>
                  <CardTitle className="text-white">仿真流程</CardTitle>
                  <CardDescription className="text-sm leading-6 text-slate-300">
                    先设定变量，再进入分析任务，最终在结果页查看完整结论。
                  </CardDescription>
                </div>
              </div>
            </CardHeader>
            <CardContent className="space-y-3 p-5 pt-0">
              {[
                "1. 在本页选择企业、仿真模式和场景强度。",
                "2. 发起任务后，分析页会自动带入仿真参数和经营影响问题。",
                "3. 运行完成后，在结果页查看利润、利润率、现金流压力和风险变化。",
              ].map((item) => (
                <div key={item} className="rounded-2xl border border-white/10 bg-black/20 p-4 text-sm leading-6 text-slate-300">
                  {item}
                </div>
              ))}
            </CardContent>
          </Card>
        </div>
      </div>
    </div>
  );
}
