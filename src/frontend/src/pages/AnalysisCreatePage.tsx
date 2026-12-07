import { startTransition, useDeferredValue, useEffect, useMemo, useState } from "react";
import { ArrowLeft, ArrowRight, BarChart3, Newspaper, Sparkles } from "lucide-react";
import { useLocation, useNavigate, useParams, useSearchParams } from "react-router-dom";

import CompanySearchSelect from "@/components/analysis/CompanySearchSelect";
import OnlineSwitch from "@/components/analysis/OnlineSwitch";
import RoleSelector from "@/components/analysis/RoleSelector";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Checkbox } from "@/components/ui/checkbox";
import { Label } from "@/components/ui/label";
import { Textarea } from "@/components/ui/textarea";
import { useCompanyCatalog } from "@/hooks/useCompanyCatalogV2";
import { useLatestNewsFeed, useRealtimeMarketSnapshot } from "@/hooks/useMarketData";
import {
  type AnalysisDraft,
  getAnalysisRequestSignature,
  normalizeDraft,
  readAnalysisDraft,
  writeAnalysisDraft,
} from "@/lib/analysisSession";
import { buildSimulationQuestionFromParams } from "@/lib/simulationQuestion";
import { readStoredModel, readStoredOnlinePreference } from "@/lib/settingsPreference";
import type { SimulationParams, UserType } from "@/types/apiTypes";

type CreateStep = 1 | 2 | 3;

function isLikelyCompanyCode(value?: string | null) {
  return Boolean(value && /^[A-Za-z0-9]{4,8}$/.test(value.trim()));
}

function inferStepFromPath(pathname: string): CreateStep {
  if (pathname.endsWith("/question")) return 2;
  if (pathname.endsWith("/options")) return 3;
  return 1;
}

function getStepHref(step: CreateStep) {
  if (step === 2) return "/analysis/question";
  if (step === 3) return "/analysis/options";
  return "/analysis";
}

function buildStepHref(step: CreateStep, draft: AnalysisDraft) {
  const pathname = getStepHref(step);
  const params = new URLSearchParams();

  if (draft.user_type) params.set("role", draft.user_type);
  if (draft.company_codes[0]) params.set("company_code", draft.company_codes[0]);
  if (draft.company_name?.trim()) params.set("company_name", draft.company_name.trim());
  if (draft.query.trim()) params.set("query", draft.query.trim());
  if (draft.enable_simulation) params.set("enable_simulation", "1");
  if (draft.source?.trim()) params.set("source", draft.source.trim());
  if (draft.file_id?.trim()) params.set("file_id", draft.file_id.trim());

  const simulationParams = draft.simulation_params;
  if (simulationParams?.variable?.trim()) params.set("simulation_variable", simulationParams.variable.trim());
  if (simulationParams?.scenario_name?.trim()) params.set("simulation_name", simulationParams.scenario_name.trim());
  if (simulationParams?.scenario_level?.trim()) params.set("simulation_level", simulationParams.scenario_level.trim());
  if (simulationParams?.years) params.set("simulation_years", String(simulationParams.years));
  if (simulationParams?.scenarios?.length) params.set("simulation_scenarios", simulationParams.scenarios.join(","));

  const queryString = params.toString();
  return queryString ? `${pathname}?${queryString}` : pathname;
}

function inferUserType(...candidates: Array<string | null | undefined>): UserType {
  for (const candidate of candidates) {
    if (candidate === "investor" || candidate === "manager" || candidate === "regulator") {
      return candidate;
    }
  }
  return "investor";
}

function formatUserTypeLabel(userType?: UserType | null) {
  if (userType === "manager") return "管理者";
  if (userType === "regulator") return "监管者";
  return "投资者";
}

function looksLikeScenarioQuestion(query: string) {
  return ["如果", "假设", "若", "情景", "what-if", "scenario", "影响", "变化", "增加", "下降"].some((keyword) =>
    query.toLowerCase().includes(keyword.toLowerCase()),
  );
}

function formatSourceName(source?: string | null) {
  const labels: Record<string, string> = {
    eastmoney: "东方财富",
    tencent: "腾讯行情",
    sina: "新浪行情",
    akshare: "AkShare",
    "local-fallback": "本地兜底价格",
    mock_fallback: "本地行情",
  };
  return source ? labels[source] ?? source : "--";
}

function formatTimeLabel(value?: string | null) {
  if (!value) return "--";
  const date = new Date(value);
  return Number.isNaN(date.getTime()) ? value : date.toLocaleString("zh-CN", { hour12: false });
}

function formatModelLabel(model?: string | null) {
  if (model === "precise") {
    return "模型：14B 精准链路";
  }
  return "模型：7B 快速链路";
}

function parseSimulationParams(params: URLSearchParams): SimulationParams | null {
  const variable = params.get("simulation_variable")?.trim();
  const scenarioName = params.get("simulation_name")?.trim();
  const scenarioLevel = params.get("simulation_level")?.trim();
  const scenarios = (params.get("simulation_scenarios") ?? "")
    .split(",")
    .map((value) => Number(value.trim()))
    .filter(Number.isFinite);
  const yearsRaw = params.get("simulation_years");
  const years = yearsRaw ? Number(yearsRaw) : null;

  if (!variable && !scenarioName && !scenarioLevel && scenarios.length === 0 && years === null) {
    return null;
  }

  return {
    ...(scenarioName ? { scenario_name: scenarioName } : {}),
    ...(variable ? { variable } : {}),
    ...(scenarios.length ? { scenarios } : {}),
    ...(years !== null && Number.isFinite(years) && years > 0 ? { years: Math.round(years) } : {}),
    ...(scenarioLevel ? { scenario_level: scenarioLevel } : {}),
  };
}

function buildSimulationPrefillQuestion(subject: string, simulationParams: SimulationParams | null) {
  return buildSimulationQuestionFromParams(subject, simulationParams);
}

function isLegacyGenericSimulationQuestion(query?: string | null) {
  return Boolean(query?.includes("当前的关键变量变化做情景仿真，并比较不同情景下的经营影响"));
}

const exampleQuestions = [
  "如果原材料成本增加 10%，营收、利润率和管理动作会怎样变化？",
  "如果需求不及预期，未来 2-3 年经营健康度会如何变化？",
  "从管理层视角看，公司当前最该优先解决的 3 个问题是什么？",
];

export default function AnalysisCreatePage() {
  const location = useLocation();
  const navigate = useNavigate();
  const [searchParams] = useSearchParams();
  const { code } = useParams();
  const currentStep = inferStepFromPath(location.pathname);
  const searchParamsKey = searchParams.toString();
  const storedDraft = useMemo(() => readAnalysisDraft(), [location.pathname, searchParamsKey]);

  const prefilledDraft = useMemo<AnalysisDraft>(() => {
    const params = new URLSearchParams(searchParamsKey);
    const simulationParams = parseSimulationParams(params);
    const hasEnableSimulationParam = params.has("enable_simulation");
    const enableSimulationFromParams = params.get("enable_simulation") === "1" || params.get("enable_simulation") === "true";
    const multiCompanyCodes = params
      .getAll("company_codes")
      .flatMap((value) => value.split(","))
      .map((value) => value.trim().toUpperCase())
      .filter(isLikelyCompanyCode);
    const companyCodeFromParams =
      params.get("company_code") ??
      params.get("code") ??
      code ??
      multiCompanyCodes[0] ??
      storedDraft?.company_codes?.[0] ??
      "";
    const companyNameFromParams = params.get("company_name")?.trim() ?? storedDraft?.company_name ?? "";
    const companyCodes = multiCompanyCodes.length > 0
      ? multiCompanyCodes
      : isLikelyCompanyCode(companyCodeFromParams)
        ? [companyCodeFromParams.toUpperCase()]
        : storedDraft?.company_codes ?? [];
    const effectiveSimulationParams = simulationParams ?? storedDraft?.simulation_params ?? null;
    const questionSubject = companyNameFromParams || storedDraft?.company_name || companyCodes[0] || "目标企业";
    const simulationPrefillQuestion = buildSimulationPrefillQuestion(questionSubject, effectiveSimulationParams);
    const migratedSimulationQuestion =
      storedDraft?.source === "simulation" && isLegacyGenericSimulationQuestion(storedDraft.query)
        ? buildSimulationPrefillQuestion(questionSubject, storedDraft.simulation_params ?? { variable: "revenue_growth" })
        : null;
    const queryFromParams = params.get("query")?.trim();
    const query =
      queryFromParams ||
      migratedSimulationQuestion ||
      storedDraft?.query ||
      simulationPrefillQuestion ||
      "请围绕经营变量和关键假设回答我的问题，而不是只做公司现况综述。";

    return normalizeDraft({
      query,
      company_codes: companyCodes,
      company_name: companyNameFromParams,
      user_type: inferUserType(params.get("user_type"), params.get("role"), storedDraft?.user_type),
      use_online_data: storedDraft?.use_online_data ?? readStoredOnlinePreference() ?? true,
      model: readStoredModel() ?? storedDraft?.model ?? "fast",
      enable_critique: storedDraft?.enable_critique ?? true,
      enable_simulation:
        hasEnableSimulationParam ? enableSimulationFromParams : (storedDraft?.enable_simulation ?? Boolean(simulationParams)),
      simulation_params: effectiveSimulationParams,
      source: params.get("source") ?? storedDraft?.source ?? "default",
      file_id: params.get("file_id") ?? storedDraft?.file_id ?? null,
    });
  }, [code, searchParamsKey, storedDraft]);

  const [draft, setDraft] = useState<AnalysisDraft>(prefilledDraft);
  const deferredQuery = useDeferredValue(draft.query);
  const scenarioQuestion = looksLikeScenarioQuestion(deferredQuery);
  const canonicalDraftSimulationQuestion = useMemo(() => {
    if (draft.source !== "simulation" || !draft.simulation_params) {
      return null;
    }
    const subject = draft.company_name || draft.company_codes[0] || "目标企业";
    return buildSimulationQuestionFromParams(subject, draft.simulation_params);
  }, [draft.company_codes, draft.company_name, draft.simulation_params, draft.source]);

  useEffect(() => {
    setDraft(prefilledDraft);
  }, [prefilledDraft]);

  useEffect(() => {
    if (!canonicalDraftSimulationQuestion) {
      return;
    }
    setDraft((current) => {
      if (current.query === canonicalDraftSimulationQuestion) {
        return current;
      }
      if (current.source !== "simulation" || !current.simulation_params) {
        return current;
      }
      if (current.query.trim() && !isLegacyGenericSimulationQuestion(current.query)) {
        return current;
      }
      return { ...current, query: canonicalDraftSimulationQuestion };
    });
  }, [canonicalDraftSimulationQuestion]);

  useEffect(() => {
    writeAnalysisDraft(draft);
  }, [draft]);

  const { companies, loading: companiesLoading, error: companiesError, source: companySource } = useCompanyCatalog();
  const selectedCompany = useMemo(
    () => companies.find((item) => item.code === draft.company_codes[0]) ?? null,
    [companies, draft.company_codes],
  );

  const marketSnapshot = useRealtimeMarketSnapshot(draft.company_codes[0], draft.use_online_data ?? true);
  const latestNews = useLatestNewsFeed(draft.company_codes[0], 3, draft.use_online_data ?? true);
  const normalizedChangePercent =
    marketSnapshot.data && Math.abs(marketSnapshot.data.change_percent) <= 1
      ? marketSnapshot.data.change_percent * 100
      : marketSnapshot.data?.change_percent ?? 0;
  const pricePositive = normalizedChangePercent >= 0;
  const draftSignature = getAnalysisRequestSignature(draft);

  const goToStep = (step: CreateStep) => {
    startTransition(() => {
      writeAnalysisDraft(draft);
      navigate(buildStepHref(step, draft));
    });
  };

  const canGoQuestion = Boolean(draft.company_codes[0]);
  const canGoOptions = Boolean(draft.query.trim());
  const canLaunch = Boolean(draft.company_codes[0] && draft.query.trim());

  return (
    <div className="relative min-h-screen overflow-hidden bg-slate-950 px-4 py-8 text-white">
      <div className="absolute inset-0 bg-[radial-gradient(circle_at_15%_16%,rgba(56,189,248,0.16),transparent_24%),radial-gradient(circle_at_84%_14%,rgba(16,185,129,0.15),transparent_20%),linear-gradient(180deg,#020617_0%,#0f172a_100%)]" />
      <div className="relative mx-auto max-w-7xl space-y-6">
        <div className="grid gap-4 xl:grid-cols-[1.15fr_0.85fr]">
          <Card className="overflow-hidden rounded-[30px] border border-white/15 bg-white/10 shadow-[0_24px_80px_rgba(15,23,42,0.45)] backdrop-blur-2xl">
            <CardHeader className="border-b border-white/10 pb-5">
              <div className="flex flex-wrap items-start justify-between gap-4">
                <div className="space-y-3">
                  <Badge className="w-fit border border-white/15 bg-white/10 text-slate-100" variant="outline">
                    创建分析任务
                  </Badge>
                  <div>
                    <CardTitle className="text-3xl text-white">创建分析任务</CardTitle>
                    <CardDescription className="mt-2 max-w-3xl text-sm leading-6 text-slate-300">
                      依次选择企业、输入问题、确认运行配置。
                    </CardDescription>
                  </div>
                </div>
                <div className="flex flex-wrap gap-2 text-xs text-slate-300">
                  <span className="rounded-full border border-white/10 bg-black/20 px-3 py-1">
                    {formatModelLabel(draft.model)}
                  </span>
                  <span className="rounded-full border border-white/10 bg-black/20 px-3 py-1">公司目录：{companySource}</span>
                  <span className="rounded-full border border-white/10 bg-black/20 px-3 py-1">请求签名字数：{draftSignature.length}</span>
                </div>
              </div>
            </CardHeader>
            <CardContent className="space-y-6 p-6">
              <div className="grid gap-3 md:grid-cols-3">
                {[
                  { step: 1 as const, title: "选择企业", description: "先锁定分析对象。" },
                  { step: 2 as const, title: "输入问题", description: "写清楚你要回答的问题。" },
                  { step: 3 as const, title: "运行配置", description: "确认角色、数据和复核。" },
                ].map((item) => {
                  const active = currentStep === item.step;
                  const done = currentStep > item.step;
                  return (
                    <button
                      key={item.step}
                      className={`rounded-[24px] border p-4 text-left transition ${
                        active
                          ? "border-sky-300/35 bg-sky-400/12"
                          : done
                            ? "border-emerald-300/25 bg-emerald-400/10"
                            : "border-white/10 bg-black/20"
                      }`}
                      onClick={() => goToStep(item.step)}
                      type="button"
                    >
                      <p className="text-xs uppercase tracking-[0.18em] text-slate-400">第 {item.step} 步</p>
                      <p className="mt-2 text-lg font-medium text-white">{item.title}</p>
                      <p className="mt-1 text-sm leading-6 text-slate-300">{item.description}</p>
                    </button>
                  );
                })}
              </div>

              {currentStep === 1 ? (
                <section className="space-y-5">
                  <div className="space-y-2">
                    <Label className="text-sm font-medium text-slate-100">选择企业</Label>
                    <CompanySearchSelect
                      companies={companies}
                      disabled={companiesLoading}
                      value={draft.company_codes[0] ?? null}
                      onChange={(companyCode, company) =>
                        setDraft((current) => ({ ...current, company_codes: [companyCode], company_name: company.name }))
                      }
                    />
                    <p className="text-xs leading-5 text-slate-400">
                      支持按代码、简称和企业全称搜索。单企业分析只保留一个主企业。
                    </p>
                    {companiesError ? <p className="text-xs text-rose-300">{companiesError}</p> : null}
                  </div>

                  <div className="grid gap-4 lg:grid-cols-[1fr_0.9fr]">
                    <div className="rounded-[26px] border border-white/10 bg-black/20 p-5">
                      <p className="text-sm font-medium text-white">已选企业</p>
                      {selectedCompany ? (
                        <div className="mt-4 space-y-3">
                          <div className="flex items-center gap-3">
                            <div className="rounded-2xl border border-white/10 bg-white/10 p-3">
                              <BarChart3 className="h-5 w-5 text-blue-200" />
                            </div>
                            <div>
                              <p className="text-xl font-semibold text-white">{selectedCompany.name}</p>
                              <p className="text-sm text-slate-300">
                                {selectedCompany.code} · {selectedCompany.industry || "未分类"}
                              </p>
                            </div>
                          </div>
                          <p className="text-sm leading-7 text-slate-300">
                            下一步直接写问题。建议写成“变量 + 影响路径 + 结果维度”。
                          </p>
                        </div>
                      ) : (
                        <p className="mt-4 text-sm leading-6 text-slate-400">还没选企业。选中后这里会显示企业概览、行情和新闻。</p>
                      )}
                    </div>

                    <div className="grid gap-4">
                      <div className="rounded-[26px] border border-white/10 bg-black/20 p-5">
                        <p className="text-xs uppercase tracking-[0.18em] text-slate-500">最新价（行情接口返回）</p>
                        {marketSnapshot.data ? (
                          <>
                            <p className="mt-3 text-3xl font-semibold text-white">¥{marketSnapshot.data.current_price.toFixed(2)}</p>
                            <p className={`mt-2 text-sm ${pricePositive ? "text-emerald-300" : "text-rose-300"}`}>
                              {pricePositive ? "+" : ""}
                              {marketSnapshot.data.change_amount.toFixed(2)} / {normalizedChangePercent.toFixed(2)}%
                            </p>
                            <p className="mt-3 text-xs leading-5 text-slate-400">
                              显示的是企业选择页的最新价预览。在线接口可用时显示最近一次返回的最新成交价/最新价；
                              如果在线接口暂时不可用，会立即切换为本地兜底价格，不再阻塞企业选择。来源：
                              {formatSourceName(marketSnapshot.data.data_source)}，更新时间：
                              {formatTimeLabel(marketSnapshot.data.update_time)}。
                            </p>
                          </>
                        ) : (
                          <p className="mt-3 text-sm leading-6 text-slate-400">
                            {draft.use_online_data ? marketSnapshot.error ?? "正在拉取最新行情..." : "当前为离线模式，提交后会使用离线/本地数据。"}
                          </p>
                        )}
                      </div>

                      <div className="rounded-[26px] border border-white/10 bg-black/20 p-5">
                        <div className="flex items-center gap-2">
                          <Newspaper className="h-4 w-4 text-sky-200" />
                          <p className="text-sm font-medium text-white">最新相关新闻</p>
                        </div>
                        <div className="mt-4 space-y-3">
                          {latestNews.data.length ? (
                            latestNews.data.map((item) => (
                              <div key={`${item.source}-${item.publish_time}-${item.title}`} className="rounded-2xl border border-white/10 bg-white/5 p-3">
                                <p className="text-sm font-medium text-white">{item.title}</p>
                                <p className="mt-1 text-xs leading-5 text-slate-400">{item.summary}</p>
                              </div>
                            ))
                          ) : (
                            <p className="text-sm leading-6 text-slate-400">
                              {draft.use_online_data ? latestNews.error ?? "正在拉取相关新闻..." : "离线模式下不主动抓取新闻。"}
                            </p>
                          )}
                        </div>
                      </div>
                    </div>
                  </div>
                </section>
              ) : null}

              {currentStep === 2 ? (
                <section className="space-y-5">
                  <div className="space-y-2">
                    <Label className="text-sm font-medium text-slate-100">问题输入</Label>
                    <Textarea
                      className="min-h-[220px] rounded-[26px] border-white/15 bg-white/10 text-white placeholder:text-slate-400"
                      placeholder="例如：如果原材料成本提升 10%，公司营收、毛利率和后续经营动作会如何变化？"
                      value={draft.query}
                      onChange={(event) => setDraft((current) => ({ ...current, query: event.target.value }))}
                    />
                    <p className="text-xs leading-5 text-slate-400">越具体，后面的裁决和复核越容易围绕你的问题展开。</p>
                  </div>

                  {scenarioQuestion ? (
                    <div className="rounded-[24px] border border-amber-300/20 bg-amber-400/10 p-4">
                      <div className="flex items-start gap-3">
                        <Sparkles className="mt-0.5 h-4 w-4 text-amber-200" />
                        <div>
                          <p className="text-sm font-medium text-amber-50">已识别为情景/假设类问题</p>
                          <p className="mt-1 text-xs leading-5 text-amber-100/85">提交后会优先按情景推演处理，不会只做公司概述。</p>
                        </div>
                      </div>
                    </div>
                  ) : null}

                  <div className="grid gap-3 md:grid-cols-3">
                    {exampleQuestions.map((example) => (
                      <button
                        key={example}
                        className="rounded-[24px] border border-white/10 bg-black/20 p-4 text-left text-sm leading-6 text-slate-300 transition hover:border-sky-300/25 hover:bg-white/5"
                        onClick={() => setDraft((current) => ({ ...current, query: example }))}
                        type="button"
                      >
                        {example}
                      </button>
                    ))}
                  </div>
                </section>
              ) : null}

              {currentStep === 3 ? (
                <section className="space-y-5">
                  <RoleSelector value={draft.user_type ?? "investor"} onChange={(value) => setDraft((current) => ({ ...current, user_type: value }))} />
                  <OnlineSwitch checked={draft.use_online_data ?? true} onCheckedChange={(checked) => setDraft((current) => ({ ...current, use_online_data: checked }))} />

                  <div className="grid gap-4 md:grid-cols-2">
                    <label className="flex items-start gap-3 rounded-[24px] border border-white/10 bg-black/20 p-4">
                      <Checkbox
                        checked={draft.enable_critique ?? true}
                        className="mt-0.5"
                        onCheckedChange={(checked) => setDraft((current) => ({ ...current, enable_critique: Boolean(checked) }))}
                      />
                      <span>
                        <span className="block text-sm font-medium text-white">启用质询复核</span>
                        <span className="mt-1 block text-xs leading-5 text-slate-400">给出数据源、逻辑、假设、反例和时效性的流程内质量评分。</span>
                      </span>
                    </label>

                    <label className="flex items-start gap-3 rounded-[24px] border border-white/10 bg-black/20 p-4">
                      <Checkbox
                        checked={draft.enable_simulation ?? scenarioQuestion}
                        className="mt-0.5"
                        onCheckedChange={(checked) => setDraft((current) => ({ ...current, enable_simulation: Boolean(checked) }))}
                      />
                      <span>
                        <span className="block text-sm font-medium text-white">启用情景推演</span>
                        <span className="mt-1 block text-xs leading-5 text-slate-400">适合“如果/假设/变化/影响”类问题，会尝试走情景仿真链路。</span>
                      </span>
                    </label>
                  </div>

                  <div className="rounded-[26px] border border-white/10 bg-black/20 p-5">
                    <p className="text-sm font-medium text-white">提交前预览</p>
                    <div className="mt-4 grid gap-3 md:grid-cols-2">
                      <div className="rounded-2xl border border-white/10 bg-white/5 p-4">
                        <p className="text-xs text-slate-400">分析对象</p>
                        <p className="mt-2 text-sm font-medium text-white">{selectedCompany?.name ?? draft.company_codes[0] ?? "--"}</p>
                      </div>
                      <div className="rounded-2xl border border-white/10 bg-white/5 p-4">
                        <p className="text-xs text-slate-400">角色视角</p>
                        <p className="mt-2 text-sm font-medium text-white">{formatUserTypeLabel(draft.user_type)}</p>
                      </div>
                      <div className="rounded-2xl border border-white/10 bg-white/5 p-4 md:col-span-2">
                        <p className="text-xs text-slate-400">问题</p>
                        <p className="mt-2 text-sm leading-6 text-slate-200">{draft.query || "--"}</p>
                      </div>
                    </div>
                  </div>
                </section>
              ) : null}

              <div className="flex flex-wrap justify-between gap-3">
                <Button
                  className="rounded-full border-white/15 bg-white/10 text-white hover:bg-white/15"
                  disabled={currentStep === 1}
                  onClick={() => goToStep((currentStep - 1) as CreateStep)}
                  type="button"
                  variant="outline"
                >
                  <ArrowLeft className="h-4 w-4" />
                  上一步
                </Button>

                {currentStep < 3 ? (
                  <Button
                    className="rounded-full bg-sky-500 text-white hover:bg-sky-400"
                    disabled={(currentStep === 1 && !canGoQuestion) || (currentStep === 2 && !canGoOptions)}
                    onClick={() => goToStep((currentStep + 1) as CreateStep)}
                    type="button"
                  >
                    下一步
                    <ArrowRight className="h-4 w-4" />
                  </Button>
                ) : (
                  <Button
                    className="rounded-full bg-[linear-gradient(135deg,rgba(56,189,248,0.95),rgba(16,185,129,0.92))] text-white hover:opacity-95"
                    disabled={!canLaunch}
                    onClick={() => {
                      writeAnalysisDraft(draft);
                      navigate("/analysis/run");
                    }}
                    type="button"
                  >
                    提交并进入运行页
                    <ArrowRight className="h-4 w-4" />
                  </Button>
                )}
              </div>
            </CardContent>
          </Card>

          <Card className="overflow-hidden rounded-[30px] border border-white/15 bg-white/10 shadow-[0_24px_80px_rgba(15,23,42,0.45)] backdrop-blur-2xl">
            <CardHeader className="border-b border-white/10 pb-5">
              <CardTitle className="text-2xl text-white">任务摘要</CardTitle>
              <CardDescription className="text-slate-300">提交前确认企业、问题与运行配置。</CardDescription>
            </CardHeader>
            <CardContent className="space-y-4 p-6">
              <div className="rounded-[24px] border border-white/10 bg-black/20 p-4">
                <p className="text-xs uppercase tracking-[0.18em] text-slate-500">企业</p>
                <p className="mt-2 text-base font-medium text-white">{selectedCompany?.name ?? draft.company_codes[0] ?? "尚未选择"}</p>
                <p className="mt-1 text-xs leading-6 text-slate-400">
                  {selectedCompany ? `${selectedCompany.code} · ${selectedCompany.industry || "未分类"}` : "先选择企业，再继续填写问题。"}
                </p>
              </div>

              <div className="rounded-[24px] border border-white/10 bg-black/20 p-4">
                <p className="text-xs uppercase tracking-[0.18em] text-slate-500">问题</p>
                <p className="mt-2 text-sm leading-6 text-slate-200">{draft.query || "尚未输入问题"}</p>
              </div>

              <div className="rounded-[24px] border border-white/10 bg-black/20 p-4">
                <p className="text-xs uppercase tracking-[0.18em] text-slate-500">运行配置</p>
                <div className="mt-3 flex flex-wrap gap-2 text-xs text-slate-300">
                  <span className="rounded-full border border-white/10 bg-white/5 px-3 py-1">{draft.use_online_data ? "在线数据" : "离线数据"}</span>
                  <span className="rounded-full border border-white/10 bg-white/5 px-3 py-1">{draft.enable_critique ? "质询复核已开启" : "质询复核已关闭"}</span>
                  <span className="rounded-full border border-white/10 bg-white/5 px-3 py-1">{draft.enable_simulation || scenarioQuestion ? "情景推演已开启" : "情景推演已关闭"}</span>
                </div>
              </div>

              <div className="rounded-[24px] border border-amber-300/15 bg-amber-400/8 p-4">
                <p className="text-sm font-medium text-amber-50">复核评分</p>
                <p className="mt-1 text-xs leading-6 text-amber-100/85">
                  后面的“复核证据评分”表示流程内的数据源、逻辑、假设、反例与时效性覆盖度，不等于“事实 100% 绝对正确”。
                </p>
              </div>
            </CardContent>
          </Card>
        </div>
      </div>
    </div>
  );
}
