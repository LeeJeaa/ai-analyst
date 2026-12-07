import {
  ArrowLeft,
  BarChart3,
  FileText,
  Globe2,
  Newspaper,
  Scale,
  ShieldCheck,
  SlidersHorizontal,
} from "lucide-react";
import { useEffect, useMemo, useState } from "react";
import { Link, useSearchParams } from "react-router-dom";

import { getAnalysisTaskResult } from "@/api/analysisApi";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { readLatestAnalysisResult, writeLatestAnalysisResult } from "@/lib/analysisSession";
import type { AnalysisResult, AnalysisSubmitRequest } from "@/types/apiTypes";

const glassCardClass =
  "overflow-hidden rounded-[32px] border border-white/15 bg-white/10 shadow-[0_24px_80px_rgba(15,23,42,0.45)] backdrop-blur-2xl";
const glassPanelClass = "rounded-[28px] border border-white/15 bg-white/8 backdrop-blur-xl";

type StoredResult = {
  result: AnalysisResult;
  request?: AnalysisSubmitRequest;
  companyName?: string;
  savedAt?: string;
};

type ResultLoadState = "idle" | "loading" | "loaded" | "failed";
type TaskRestoreState = {
  taskId: string;
  stored: StoredResult | null;
  loadState: ResultLoadState;
  error: string | null;
};

function isRecord(value: unknown): value is Record<string, unknown> {
  return typeof value === "object" && value !== null && !Array.isArray(value);
}

function readStoredResult(): StoredResult | null {
  return readLatestAnalysisResult();
}

function readStoredResultForTask(taskId: string): StoredResult | null {
  const stored = readStoredResult();
  if (!stored?.result) {
    return null;
  }
  return stored.result.task_id === taskId ? stored : null;
}

function readStringArray(value: unknown, limit = 6): string[] {
  if (!Array.isArray(value)) return [];
  return value
    .map((item) => (typeof item === "string" ? item.trim() : ""))
    .filter(Boolean)
    .slice(0, limit);
}

function pickSummary(value: unknown, fallback: string) {
  if (typeof value === "string" && value.trim()) return value;
  if (!isRecord(value)) return fallback;

  for (const key of ["detailed_conclusion", "summary", "reasoning", "overall_assessment", "overall_impact"]) {
    const item = value[key];
    if (typeof item === "string" && item.trim()) return item;
  }

  return fallback;
}

function pickList(value: unknown, keys: string[], limit = 4) {
  if (!isRecord(value)) return [];
  for (const key of keys) {
    const list = readStringArray(value[key], limit);
    if (list.length) return list;
  }
  return [];
}

function pickConfidence(value: unknown) {
  if (!isRecord(value)) return null;
  for (const key of ["confidence_score", "confidence"]) {
    const item = value[key];
    if (typeof item === "number" && Number.isFinite(item)) return item <= 1 ? item * 100 : item;
  }
  return null;
}

function pickCompanyNameFromResult(result?: AnalysisResult | null) {
  if (!result) return null;

  const root = result as unknown as Record<string, unknown>;
  for (const key of ["company_name", "companyName"]) {
    const value = root[key];
    if (typeof value === "string" && value.trim()) return value;
  }

  for (const key of ["financial_analysis", "research_analysis", "macro_analysis", "judge_decision"]) {
    const section = root[key];
    if (!isRecord(section)) continue;
    const value = section.company_name ?? section.companyName;
    if (typeof value === "string" && value.trim()) return value;
  }

  return null;
}

function formatPercent(value?: number | null) {
  return typeof value === "number" && Number.isFinite(value) ? `${Math.round(value)}%` : "--";
}

function formatSelectedModel(result?: AnalysisResult | null) {
  const selected = result?.selected_model;
  const mode = selected?.mode === "precise" ? "14B 精准链路" : selected?.mode === "fast" ? "7B 快速链路" : selected?.mode;
  if (selected?.model_name && mode) {
    return `${mode}（${selected.model_name}）`;
  }
  return selected?.model_name ?? mode ?? "未返回";
}

function parseSimulation(value: unknown) {
  if (isRecord(value)) return value;
  if (typeof value !== "string" || !value.trim()) return null;
  try {
    const parsed = JSON.parse(value) as unknown;
    return isRecord(parsed) ? parsed : null;
  } catch {
    return null;
  }
}

function parseStructuredRecord(value: unknown) {
  if (isRecord(value)) return value;
  if (typeof value !== "string" || !value.trim()) return null;
  try {
    const parsed = JSON.parse(value) as unknown;
    return isRecord(parsed) ? parsed : null;
  } catch {
    return null;
  }
}

function parseStructuredArray(value: unknown) {
  if (Array.isArray(value)) return value;
  if (typeof value !== "string" || !value.trim()) return [];
  try {
    const parsed = JSON.parse(value) as unknown;
    return Array.isArray(parsed) ? parsed : [];
  } catch {
    return [];
  }
}

function extractScenarioRows(simulation: Record<string, unknown> | null, result?: AnalysisResult | null) {
  if (!simulation) {
    return [];
  }

  const directScenarios = Array.isArray(simulation.scenarios) ? simulation.scenarios : parseStructuredArray(simulation.scenarios);
  if (directScenarios.length > 0) {
    return directScenarios.slice(0, 5);
  }

  const nestedResult = parseStructuredRecord(simulation.result);
  const nestedScenarios = nestedResult
    ? Array.isArray(nestedResult.scenarios)
      ? nestedResult.scenarios
      : parseStructuredArray(nestedResult.scenarios)
    : [];
  if (nestedScenarios.length > 0) {
    return nestedScenarios.slice(0, 5);
  }

  const nestedSummary = parseStructuredRecord(result?.simulation_summary);
  const summaryScenarios = nestedSummary
    ? Array.isArray(nestedSummary.scenarios)
      ? nestedSummary.scenarios
      : parseStructuredArray(nestedSummary.scenarios)
    : [];
  if (summaryScenarios.length > 0) {
    return summaryScenarios.slice(0, 5);
  }

  return [];
}

function normalizeCritiqueEntries(value: unknown): Array<[string, unknown]> {
  const critiqueReport = parseStructuredRecord(value);
  if (!critiqueReport) {
    return [];
  }

  const agentCritiques = parseStructuredRecord(critiqueReport.agent_critiques);
  if (agentCritiques) {
    return Object.entries(agentCritiques);
  }

  const findings = parseStructuredArray(critiqueReport.critique_findings);
  if (findings.length > 0) {
    return [["Overall", { critique_findings: findings, recommendations: critiqueReport.recommendations }]];
  }

  const recommendations = readStringArray(critiqueReport.recommendations, 6);
  if (recommendations.length > 0) {
    return [["Overall", { recommendations }]];
  }

  return [];
}

function readCritiqueHighlights(critiqueRecord: Record<string, unknown>) {
  const direct = pickList(critiqueRecord, ["recommendations", "key_findings"], 3);
  if (direct.length > 0) {
    return direct;
  }

  const issueObjects = parseStructuredArray(critiqueRecord.issues)
    .map((item) => (isRecord(item) ? item : null))
    .filter((item): item is Record<string, unknown> => Boolean(item))
    .map((item) => {
      const question = typeof item.question === "string" ? item.question : "";
      const suggestion = typeof item.suggestion === "string" ? item.suggestion : "";
      return [question, suggestion].filter(Boolean).join("：");
    })
    .filter(Boolean);
  if (issueObjects.length > 0) {
    return issueObjects.slice(0, 3);
  }

  const findings = parseStructuredArray(critiqueRecord.critique_findings)
    .map((item) => (isRecord(item) ? item : null))
    .filter((item): item is Record<string, unknown> => Boolean(item))
    .map((item) => {
      const question = typeof item.question === "string" ? item.question : "";
      const severity = typeof item.severity === "string" ? item.severity : "";
      return severity ? `[${severity}] ${question}` : question;
    })
    .filter(Boolean);
  return findings.slice(0, 3);
}

function readDimensionScoreRows(critiqueRecord: Record<string, unknown>) {
  const dimensionScores = parseStructuredArray(critiqueRecord.dimension_scores)
    .map((item) => (isRecord(item) ? item : null))
    .filter((item): item is Record<string, unknown> => Boolean(item))
    .map((item) => ({
      dimension: typeof item.dimension === "string" ? item.dimension : "",
      score: typeof item.score === "number" ? item.score : null,
    }))
    .filter((item) => item.dimension);

  if (dimensionScores.length > 0) {
    return dimensionScores;
  }

  const legacyObject = parseStructuredRecord(critiqueRecord.dimension_scores);
  if (!legacyObject) {
    return [];
  }
  return Object.entries(legacyObject).map(([dimension, score]) => ({
    dimension,
    score: typeof score === "number" ? score : null,
  }));
}

function formatDimensionName(value: string) {
  const labels: Record<string, string> = {
    data_source_reliability: "数据源可靠性",
    logical_completeness: "逻辑完整性",
    assumption_validity: "假设有效性",
    counterexample_possibility: "反例覆盖",
    data_freshness: "数据新鲜度",
  };
  return labels[value] ?? value;
}

function getScenarioLabel(name: unknown, index: number) {
  return typeof name === "string" && name.trim() ? name : `场景 ${index + 1}`;
}

function formatScenarioValue(record: Record<string, unknown>, kind: "revenue" | "profit" | "margin" | "signal") {
  if (kind === "revenue") {
    return typeof record.revenue_change_pct === "number"
      ? `${record.revenue_change_pct > 0 ? "+" : ""}${(record.revenue_change_pct * 100).toFixed(1)}%`
      : String(record.projected_revenue ?? "--");
  }
  if (kind === "profit") {
    return typeof record.profit_change_pct === "number"
      ? `${record.profit_change_pct > 0 ? "+" : ""}${(record.profit_change_pct * 100).toFixed(1)}%`
      : String(record.projected_profit ?? "--");
  }
  if (kind === "margin") {
    return typeof record.margin_change_bp === "number"
      ? `${record.margin_change_bp > 0 ? "+" : ""}${record.margin_change_bp.toFixed(0)}bp`
      : String(record.projected_margin ?? "--");
  }
  return typeof record.operating_signal === "string" ? record.operating_signal : "--";
}

export default function AnalysisResultPageClean() {
  const [searchParams] = useSearchParams();
  const taskId = searchParams.get("task_id")?.trim() ?? "";
  const cachedStored = useMemo(() => (taskId ? readStoredResultForTask(taskId) : readStoredResult()), [taskId]);
  const [restoreState, setRestoreState] = useState<TaskRestoreState | null>(null);

  useEffect(() => {
    if (!taskId) {
      return;
    }

    const controller = new AbortController();

    void getAnalysisTaskResult(taskId, controller.signal)
      .then((payload) => {
        const current = readStoredResultForTask(taskId);
        const nextStored: StoredResult = {
          result: payload.result,
          request: current?.request,
          companyName: current?.companyName ?? pickCompanyNameFromResult(payload.result) ?? payload.result.company_codes?.[0],
          savedAt: payload.result.completed_at,
        };
        setRestoreState({
          taskId,
          stored: nextStored,
          loadState: "loaded",
          error: null,
        });
        writeLatestAnalysisResult(nextStored);
      })
      .catch((error) => {
        if (controller.signal.aborted) {
          return;
        }
        setRestoreState({
          taskId,
          stored: readStoredResultForTask(taskId),
          loadState: "failed",
          error: error instanceof Error ? error.message : "无法从后端恢复分析结果。",
        });
      });

    return () => controller.abort();
  }, [taskId]);

  const activeRestoreState = restoreState?.taskId === taskId ? restoreState : null;
  const stored = taskId ? activeRestoreState?.stored ?? cachedStored : cachedStored;
  const loadState = taskId ? activeRestoreState?.loadState ?? "loading" : stored ? "loaded" : "idle";
  const loadError = taskId ? activeRestoreState?.error ?? null : null;
  const result = stored?.result ?? null;
  const companyName = stored?.companyName ?? pickCompanyNameFromResult(result) ?? result?.company_codes?.[0] ?? "目标企业";
  const userQuestion = stored?.request?.query ?? result?.query ?? "";

  if (loadState === "loading" && !result) {
    return (
      <div className="relative min-h-screen overflow-hidden bg-slate-950 px-4 py-10 text-white">
        <div className="absolute inset-0 bg-[radial-gradient(circle_at_20%_20%,rgba(96,165,250,0.18),transparent_24%),linear-gradient(180deg,#020617_0%,#0f172a_100%)]" />
        <div className="relative mx-auto max-w-4xl">
          <Card className={glassCardClass}>
            <CardContent className="space-y-5 p-8 text-center">
              <Badge className="border border-sky-300/20 bg-sky-400/10 text-sky-100" variant="outline">
                正在恢复结果
              </Badge>
              <h1 className="text-3xl font-semibold text-white">正在按任务编号读取分析结果</h1>
              <p className="text-sm leading-6 text-slate-300">任务 ID：{taskId}</p>
            </CardContent>
          </Card>
        </div>
      </div>
    );
  }

  if (!result) {
    return (
      <div className="relative min-h-screen overflow-hidden bg-slate-950 px-4 py-10 text-white">
        <div className="absolute inset-0 bg-[radial-gradient(circle_at_20%_20%,rgba(96,165,250,0.18),transparent_24%),linear-gradient(180deg,#020617_0%,#0f172a_100%)]" />
        <div className="relative mx-auto max-w-4xl">
          <Card className={glassCardClass}>
            <CardContent className="space-y-5 p-8 text-center">
              <Badge className="border border-amber-300/20 bg-amber-400/10 text-amber-100" variant="outline">
                暂无结果
              </Badge>
              <h1 className="text-3xl font-semibold text-white">还没有可展示的分析结果</h1>
              <p className="text-sm leading-6 text-slate-300">{loadError ?? "请先完成一轮分析任务，完成后会自动跳转到这里。"}</p>
              <Button asChild className="rounded-full bg-sky-500 text-white hover:bg-sky-400">
                <Link to="/analysis">返回分析页</Link>
              </Button>
            </CardContent>
          </Card>
        </div>
      </div>
    );
  }

  const directAnswer = result.final_conclusion || result.answer || "本轮未返回可展示的综合回答。";

  const sections = [
    {
      id: "financial",
      title: "财务证据",
      icon: BarChart3,
      summary: pickSummary(result.financial_analysis, "财务分析暂未返回摘要。"),
      bullets: pickList(result.financial_analysis, ["key_findings", "recommendations", "risk_factors"]),
      confidence: pickConfidence(result.financial_analysis),
    },
    {
      id: "research",
      title: "研报证据",
      icon: Newspaper,
      summary: pickSummary(result.research_analysis, "研报分析暂未返回摘要。"),
      bullets: pickList(result.research_analysis, ["key_insights", "risk_factors", "scenarios"]),
      confidence: pickConfidence(result.research_analysis),
    },
    {
      id: "macro",
      title: "宏观证据",
      icon: Globe2,
      summary: pickSummary(result.macro_analysis, "宏观分析暂未返回摘要。"),
      bullets: pickList(result.macro_analysis, ["key_findings", "risk_factors", "scenarios"]),
      confidence: pickConfidence(result.macro_analysis),
    },
    {
      id: "judge",
      title: "裁决依据",
      icon: Scale,
      summary: pickSummary(result.judge_decision, directAnswer),
      bullets: pickList(result.judge_decision, ["investment_thesis", "evidence_descriptions", "action_plan", "recommendations"]),
      confidence: pickConfidence(result.judge_decision),
    },
  ];

  const simulation = parseSimulation(result.simulation_results);
  const scenarioRows = extractScenarioRows(simulation, result);
  const critiques = normalizeCritiqueEntries(result.critique_report);
  const judgeDecision = isRecord(result.judge_decision) ? result.judge_decision : {};
  const actionPlan = readStringArray(judgeDecision.action_plan, 4);
  const riskFactors = readStringArray(judgeDecision.risk_factors, 5);
  return (
    <div className="relative min-h-screen overflow-hidden bg-slate-950 px-4 py-10 text-white">
      <div className="absolute inset-0 bg-[radial-gradient(circle_at_18%_12%,rgba(96,165,250,0.24),transparent_22%),radial-gradient(circle_at_82%_18%,rgba(34,197,94,0.16),transparent_20%),linear-gradient(180deg,#020617_0%,#0f172a_100%)]" />
      <div className="relative mx-auto max-w-7xl space-y-6">
        <div className="flex flex-col gap-4 lg:flex-row lg:items-end lg:justify-between">
          <div className="space-y-3">
            <Badge className="w-fit border border-white/15 bg-white/10 px-3 py-1 text-slate-100" variant="outline">
              独立分析结果页
            </Badge>
            <div>
              <p className="text-sm uppercase tracking-[0.2em] text-slate-400">最终回答</p>
              <h1 className="mt-2 max-w-5xl text-2xl font-semibold tracking-tight text-white md:text-3xl">{companyName}</h1>
              <p className="mt-3 text-sm leading-6 text-slate-300">
                完成时间：{result.completed_at ?? stored?.savedAt ?? "--"} · 综合置信度 {formatPercent(result.confidence_score * 100)} · 质量评分 {formatPercent((result.quality_score ?? 0) * 100)} · 实际模型 {formatSelectedModel(result)}
              </p>
            </div>
          </div>
          <div className="flex flex-wrap gap-3">
            <Button asChild className="rounded-full border-white/15 bg-white/10 text-white hover:bg-white/15" variant="outline">
              <Link to="/analysis">
                <ArrowLeft className="h-4 w-4" />
                重新分析
              </Link>
            </Button>
            <Button asChild className="rounded-full bg-sky-500 text-white hover:bg-sky-400">
              <Link to={taskId ? `/report?task_id=${encodeURIComponent(taskId)}` : "/report"}>
                生成报告
                <FileText className="h-4 w-4" />
              </Link>
            </Button>
          </div>
        </div>

        <Card className={glassCardClass}>
          <CardHeader className="border-b border-white/10 pb-5">
            <div className="flex items-center gap-3">
              <div className="rounded-2xl border border-white/15 bg-white/10 p-3">
                <ShieldCheck className="h-5 w-5 text-blue-200" />
              </div>
              <div>
                <CardTitle className="text-2xl text-white">结论拆解</CardTitle>
                <CardDescription className="text-slate-300">把结果拆成直接回答、证据、行动和风险，方便快速复核。</CardDescription>
              </div>
            </div>
          </CardHeader>
          <CardContent className="grid gap-4 p-6 lg:grid-cols-4">
            {userQuestion ? (
              <section className={`${glassPanelClass} p-5 lg:col-span-4`}>
                <p className="text-xs uppercase tracking-[0.18em] text-slate-500">你的问题</p>
                <p className="mt-3 text-base leading-7 text-slate-200">{userQuestion}</p>
              </section>
            ) : null}
            <section className={`${glassPanelClass} p-5 lg:col-span-4`}>
              <p className="text-sm text-slate-300">综合回答</p>
              <p className="mt-3 text-lg font-medium leading-8 text-white md:text-xl">{directAnswer}</p>
              <p className="mt-3 text-sm leading-7 text-slate-300">顶部结论优先回答问题本身，下面再展开证据、行动和风险。</p>
            </section>
            {sections.map((section) => {
              const Icon = section.icon;
              return (
                <section key={section.id} className={`${glassPanelClass} p-5`}>
                  <div className="flex items-start justify-between gap-3">
                    <div className="rounded-2xl border border-white/15 bg-white/10 p-2">
                      <Icon className="h-4 w-4 text-blue-200" />
                    </div>
                    <Badge className="border border-white/10 bg-black/20 text-slate-200" variant="outline">
                      {formatPercent(section.confidence)}
                    </Badge>
                  </div>
                  <h2 className="mt-4 text-lg font-semibold text-white">{section.title}</h2>
                  <p className="mt-3 text-sm leading-6 text-slate-300">{section.summary}</p>
                  <div className="mt-4 space-y-2">
                    {section.bullets.slice(0, 4).map((item) => (
                      <p key={item} className="rounded-2xl border border-white/10 bg-black/20 px-4 py-3 text-sm leading-6 text-slate-200">
                        {item}
                      </p>
                    ))}
                  </div>
                </section>
              );
            })}
          </CardContent>
        </Card>

        <div className="grid gap-4 xl:grid-cols-[1.1fr_0.9fr]">
          <Card className={glassCardClass}>
            <CardHeader className="border-b border-white/10 pb-5">
              <CardTitle className="flex items-center gap-3 text-2xl text-white">
                <SlidersHorizontal className="h-5 w-5 text-blue-200" />
                情景仿真结果
              </CardTitle>
              <CardDescription className="text-slate-300">这里直接展示各情景的经营影响，不再对外展示伪精确估值。</CardDescription>
            </CardHeader>
            <CardContent className="space-y-3 p-6">
              {scenarioRows.length ? (
                scenarioRows.map((scenario, index) => {
                  const record = isRecord(scenario) ? scenario : {};
                  return (
                    <div key={`${getScenarioLabel(record.scenario_name, index)}-${index}`} className="rounded-2xl border border-white/10 bg-black/20 p-4">
                      <p className="text-sm font-medium text-white">{getScenarioLabel(record.scenario_name, index)}</p>
                      <div className="mt-3 grid gap-3 sm:grid-cols-2 xl:grid-cols-4">
                        {[
                          { key: "revenue", label: "收入变化", value: formatScenarioValue(record, "revenue") },
                          { key: "profit", label: "利润变化", value: formatScenarioValue(record, "profit") },
                          { key: "margin", label: "利润率变动", value: formatScenarioValue(record, "margin") },
                          { key: "signal", label: "经营提示", value: formatScenarioValue(record, "signal") },
                        ].map((item) => (
                          <div key={item.key} className="rounded-xl border border-white/10 bg-white/5 p-3">
                            <p className="text-xs text-slate-400">{item.label}</p>
                            <p className="mt-1 text-sm font-medium text-white">{item.value}</p>
                          </div>
                        ))}
                      </div>
                    </div>
                  );
                })
              ) : (
                <div className="rounded-2xl border border-dashed border-white/10 bg-black/20 p-5 text-sm leading-6 text-slate-300">本轮未返回仿真结果。你可以从情景仿真页重新发起带 `enable_simulation` 的分析任务。</div>
              )}
            </CardContent>
          </Card>

          <div className="space-y-4">
            <Card className={glassCardClass}>
              <CardHeader className="border-b border-white/10 pb-5">
                <CardTitle className="text-2xl text-white">行动建议</CardTitle>
                <CardDescription className="text-slate-300">把结论落到执行层，而不是只停留在判断词。</CardDescription>
              </CardHeader>
              <CardContent className="space-y-3 p-6">
                {actionPlan.length ? actionPlan.map((item) => (
                  <div key={item} className="rounded-2xl border border-white/10 bg-black/20 p-4 text-sm leading-6 text-slate-200">{item}</div>
                )) : (
                  <div className="rounded-2xl border border-dashed border-white/10 bg-black/20 p-4 text-sm leading-6 text-slate-300">本轮尚未形成结构化行动建议。</div>
                )}
              </CardContent>
            </Card>

            <Card className={glassCardClass}>
              <CardHeader className="border-b border-white/10 pb-5">
                <CardTitle className="text-2xl text-white">风险清单</CardTitle>
                <CardDescription className="text-slate-300">把反向因素单独拉出来，便于继续验证。</CardDescription>
              </CardHeader>
              <CardContent className="space-y-3 p-6">
                {riskFactors.length ? riskFactors.map((item) => (
                  <div key={item} className="rounded-2xl border border-rose-300/20 bg-rose-400/10 p-4 text-sm leading-6 text-rose-50">{item}</div>
                )) : (
                  <div className="rounded-2xl border border-dashed border-white/10 bg-black/20 p-4 text-sm leading-6 text-slate-300">本轮尚未形成结构化风险清单。</div>
                )}
              </CardContent>
            </Card>
          </div>
        </div>

        {critiques.length ? (
          <Card className={glassCardClass}>
            <CardHeader className="border-b border-white/10 pb-5">
              <CardTitle className="text-2xl text-white">复核评语</CardTitle>
              <CardDescription className="text-slate-300">展示流程内部对数据、逻辑和假设的复核意见。</CardDescription>
            </CardHeader>
            <CardContent className="grid gap-4 p-6 md:grid-cols-2 xl:grid-cols-3">
              {critiques.map(([agentName, critique]) => {
                const critiqueRecord = (isRecord(critique) ? critique : {}) as Record<string, unknown>;
                const critiqueSummary =
                  typeof critiqueRecord.score === "number"
                    ? `复核评分 ${formatPercent(critiqueRecord.score <= 1 ? critiqueRecord.score * 100 : critiqueRecord.score)}`
                    : "暂未返回结构化复核评语。";
                const critiqueFindings = readCritiqueHighlights(critiqueRecord);
                const dimensionScores = readDimensionScoreRows(critiqueRecord);
                return (
                  <section key={agentName} className={`${glassPanelClass} p-5`}>
                    <p className="text-sm font-medium text-white">{agentName}</p>
                    <p className="mt-3 text-sm leading-6 text-slate-300">{critiqueSummary}</p>
                    <div className="mt-4 space-y-2">
                      {critiqueFindings.map((item) => (
                        <p key={item} className="rounded-2xl border border-white/10 bg-black/20 px-4 py-3 text-sm leading-6 text-slate-200">{item}</p>
                      ))}
                    </div>
                    {dimensionScores.length ? (
                      <div className="mt-4 grid gap-2">
                        {dimensionScores.map((item) => (
                          <div key={item.dimension} className="rounded-2xl border border-white/10 bg-white/5 px-3 py-2 text-xs text-slate-300">
                            {formatDimensionName(item.dimension)}：{typeof item.score === "number" ? formatPercent(item.score <= 1 ? item.score * 100 : item.score) : "--"}
                          </div>
                        ))}
                      </div>
                    ) : null}
                  </section>
                );
              })}
            </CardContent>
          </Card>
        ) : null}
      </div>
    </div>
  );
}
