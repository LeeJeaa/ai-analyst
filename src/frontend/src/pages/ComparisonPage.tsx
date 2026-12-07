import {
  ArrowLeft,
  ArrowUpDown,
  BarChart3,
  Building2,
  Download,
  Layers3,
  LineChart,
  ShieldCheck,
  TriangleAlert,
} from "lucide-react";
import { useMemo, useState } from "react";
import { Link } from "react-router-dom";

import CompanySearchSelect from "@/components/analysis/CompanySearchSelect";
import { FinancialRadarChart, TrendChart } from "@/components/charts";
import { ComparisonTable, type ComparisonTableRow } from "@/components/comparison";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { useComparisonDimensionStatus, type MacroStatusState, type ResearchStatusState } from "@/hooks/useComparisonDimensionStatus";
import { useComparisonFinancialMetrics } from "@/hooks/useComparisonFinancialMetrics";
import { useCompanyCatalog, type CompanyCatalogItem } from "@/hooks/useCompanyCatalogV2";
import { createComparisonReportMarkdown } from "@/lib/comparisonReportExport";
import { cn } from "@/lib/utils";

type DimensionId = "financial" | "research" | "industry_macro";
type MetricUnit = "percent" | "days" | "items";

interface MetricDefinition {
  id: string;
  label: string;
  unit: MetricUnit;
  better: "higher" | "lower";
  description: string;
  chartRange: number;
}

interface DimensionStatus {
  id: DimensionId;
  label: string;
  description: string;
}

interface DimensionComparisonRow extends ComparisonTableRow {
  winner: string;
  diff: number;
  metric: MetricDefinition;
  availableCount: number;
  missingCount: number;
}

const glassCardClass =
  "overflow-hidden rounded-[32px] border border-white/15 bg-white/10 shadow-[0_24px_80px_rgba(15,23,42,0.45)] backdrop-blur-2xl";
const glassPanelClass = "rounded-[28px] border border-white/15 bg-white/8 backdrop-blur-xl";
const defaultCompanyCodes = ["002594", "300750"] as const;

const dimensionStatuses: DimensionStatus[] = [
  { id: "financial", label: "财务对比", description: "直接对比可核验的增长、利润率、ROE 和杠杆指标，不再加工成综合评分。" },
  { id: "research", label: "研报覆盖", description: "只展示覆盖数量、时效和材料完整度，用来判断证据是否足够，不把覆盖度等同于结论。" },
  { id: "industry_macro", label: "行业与宏观", description: "只展示行业资料完整度和宏观指标覆盖情况，用来说明可比口径和证据边界。" },
];

const dimensionMetricDefinitions: Record<DimensionId, MetricDefinition[]> = {
  financial: [
    { id: "revenue_growth", label: "营收增速", unit: "percent", better: "higher", description: "优先使用最近两年同口径年报同比，拿不到时才回退到历史同口径计算。", chartRange: 60 },
    { id: "gross_margin", label: "毛利率", unit: "percent", better: "higher", description: "优先使用最近可比年报的最新值，保持与营收增速同一报告口径。", chartRange: 60 },
    { id: "roe", label: "ROE", unit: "percent", better: "higher", description: "优先使用最近可比年报的最新值，反映股东回报效率。", chartRange: 40 },
    { id: "debt_ratio", label: "资产负债率", unit: "percent", better: "lower", description: "优先使用最近可比年报的最新值，反映杠杆压力。", chartRange: 100 },
  ],
  research: [
    { id: "report_count", label: "研报数量", unit: "items", better: "higher", description: "可检索到的研报篇数。", chartRange: 20 },
    { id: "latest_report_age_days", label: "最新研报距今天数", unit: "days", better: "lower", description: "数值越小，说明材料越新。", chartRange: 365 },
    { id: "headline_available", label: "标题可读项", unit: "items", better: "higher", description: "用来判断最近一篇研报是否具备可读标题。", chartRange: 1 },
    { id: "research_evidence_fields", label: "证据字段完整度", unit: "items", better: "higher", description: "按数量、日期、标题三项是否可用统计。", chartRange: 3 },
  ],
  industry_macro: [
    { id: "company_profile_fields", label: "公司资料完整项", unit: "items", better: "higher", description: "按简称、全称、行业字段是否齐备统计。", chartRange: 3 },
    { id: "macro_indicator_count", label: "宏观指标覆盖数", unit: "items", better: "higher", description: "当前已接入的宏观指标数量。", chartRange: 6 },
    { id: "latest_macro_age_days", label: "宏观数据距今天数", unit: "days", better: "lower", description: "数值越小，说明宏观数据越新。", chartRange: 180 },
    { id: "macro_source_ready", label: "宏观链路可用项", unit: "items", better: "higher", description: "用于说明宏观链路是否返回了可读结果。", chartRange: 1 },
  ],
};

function daysSince(value?: string | null) {
  if (!value) return undefined;
  const parsed = Date.parse(value);
  if (!Number.isFinite(parsed)) return undefined;
  return Math.max(0, (Date.now() - parsed) / (24 * 60 * 60 * 1000));
}

function isFiniteNumber(value: unknown): value is number {
  return typeof value === "number" && Number.isFinite(value);
}

function average(values: number[]) {
  return values.length ? values.reduce((sum, value) => sum + value, 0) / values.length : undefined;
}

function formatMetricValue(value: number, unit: MetricUnit) {
  if (unit === "percent") return `${value.toFixed(1)}%`;
  if (unit === "days") return `${Math.round(value)} 天`;
  return `${Math.round(value)} 项`;
}

function getResearchMetricValue(metricId: string, status: ResearchStatusState | undefined) {
  if (!status || status.status !== "ready") return undefined;
  switch (metricId) {
    case "report_count":
      return status.total;
    case "latest_report_age_days":
      return daysSince(status.latestPublishDate);
    case "headline_available":
      return status.headline ? 1 : 0;
    case "research_evidence_fields":
      return [status.total > 0, Boolean(status.latestPublishDate), Boolean(status.headline)].filter(Boolean).length;
    default:
      return undefined;
  }
}

function getCompanyProfileFields(company: CompanyCatalogItem) {
  return [Boolean(company.name), Boolean(company.fullName), Boolean(company.industry && company.industry !== "未分类")].filter(Boolean).length;
}

function getMacroMetricValue(metricId: string, company: CompanyCatalogItem, macroStatus: MacroStatusState) {
  switch (metricId) {
    case "company_profile_fields":
      return getCompanyProfileFields(company);
    case "macro_indicator_count":
      return macroStatus.status === "ready" ? macroStatus.indicatorCount : undefined;
    case "latest_macro_age_days":
      return macroStatus.status === "ready" ? daysSince(macroStatus.latestDate) : undefined;
    case "macro_source_ready":
      return macroStatus.status === "ready" ? 1 : 0;
    default:
      return undefined;
  }
}

function normalizeForChart(metric: MetricDefinition, value: number) {
  const ratio = Math.min(Math.max(value / metric.chartRange, 0), 1);
  return Number(((metric.unit === "days" ? 1 - ratio : ratio) * 100).toFixed(1));
}

function createDownload(filename: string, content: string) {
  const blob = new Blob([content], { type: "text/markdown;charset=utf-8" });
  const url = URL.createObjectURL(blob);
  const link = document.createElement("a");
  link.href = url;
  link.download = filename;
  link.click();
  URL.revokeObjectURL(url);
}

function getFallbackCompany(companies: CompanyCatalogItem[], preferredCode: string, excludedCodes: string[] = []) {
  return companies.find((company) => company.code === preferredCode)
    ?? companies.find((company) => !excludedCodes.includes(company.code))
    ?? companies[0]
    ?? null;
}

export default function ComparisonPage() {
  const { companies: companyCatalog } = useCompanyCatalog();

  const [companyACode, setCompanyACode] = useState<string>(defaultCompanyCodes[0]);
  const [companyBCode, setCompanyBCode] = useState<string>(defaultCompanyCodes[1]);
  const [companyCCode, setCompanyCCode] = useState<string | null>(null);
  const [dimensionId, setDimensionId] = useState<DimensionId>("financial");

  const selectedCodes = useMemo(
    () => [companyACode, companyBCode, companyCCode].filter((code): code is string => Boolean(code)),
    [companyACode, companyBCode, companyCCode],
  );
  const financialMetricState = useComparisonFinancialMetrics(selectedCodes);
  const { researchStatus, macroStatus } = useComparisonDimensionStatus(selectedCodes);

  const currentDimension = useMemo(
    () => dimensionStatuses.find((dimension) => dimension.id === dimensionId) ?? dimensionStatuses[0],
    [dimensionId],
  );
  const currentMetricDefinitions = dimensionMetricDefinitions[currentDimension.id];

  const companyA = useMemo(
    () => getFallbackCompany(companyCatalog, companyACode, [companyBCode, companyCCode ?? ""]),
    [companyACode, companyBCode, companyCCode, companyCatalog],
  );
  const companyB = useMemo(
    () => getFallbackCompany(companyCatalog, companyBCode, [companyA?.code ?? "", companyCCode ?? ""]),
    [companyA?.code, companyBCode, companyCCode, companyCatalog],
  );
  const companyC = useMemo(
    () => (companyCCode ? getFallbackCompany(companyCatalog, companyCCode, [companyA?.code ?? "", companyB?.code ?? ""]) : null),
    [companyA?.code, companyB?.code, companyCCode, companyCatalog],
  );

  const selectedCompanies = useMemo(
    () => [companyA, companyB, companyC].filter((company): company is CompanyCatalogItem => company !== null),
    [companyA, companyB, companyC],
  );

  const selectableCompanies = (currentCode: string | null, excludedCodes: string[]) =>
    companyCatalog.filter((company) => company.code === currentCode || !excludedCodes.includes(company.code));

  const companyMetrics = (companyCode: string) => financialMetricState[companyCode]?.metrics ?? {};

  const getMetricValue = (company: CompanyCatalogItem, metric: MetricDefinition) => {
    if (currentDimension.id === "financial") {
      return (companyMetrics(company.code) as Record<string, number | undefined>)[metric.id];
    }
    if (currentDimension.id === "research") {
      return getResearchMetricValue(metric.id, researchStatus[company.code]);
    }
    return getMacroMetricValue(metric.id, company, macroStatus);
  };

  const metricRows: DimensionComparisonRow[] = currentMetricDefinitions.map((metric) => {
    const rawValues = selectedCompanies.map((company) => getMetricValue(company, metric));
    const numericValues = rawValues.filter(isFiniteNumber);
    const bestValue = numericValues.length === 0 ? undefined : metric.better === "lower" ? Math.min(...numericValues) : Math.max(...numericValues);
    const winner = isFiniteNumber(bestValue)
      ? selectedCompanies.find((company) => getMetricValue(company, metric) === bestValue)?.name ?? "待补数据"
      : "待补数据";

    return {
      id: metric.id,
      label: metric.label,
      unit: metric.unit === "percent" ? "%" : metric.unit === "days" ? " 天" : " 项",
      better: metric.better,
      description: metric.description,
      values: Object.fromEntries(selectedCompanies.map((company) => [company.code, getMetricValue(company, metric)])),
      winner,
      diff: numericValues.length >= 2 ? Math.max(...numericValues) - Math.min(...numericValues) : 0,
      industryAverage: average(numericValues),
      availableCount: numericValues.length,
      missingCount: rawValues.length - numericValues.length,
      formatValue: (value) => (typeof value === "number" ? formatMetricValue(value, metric.unit) : "--"),
      metric,
    };
  });

  const radarSeries = selectedCompanies.map((company, index) => ({
    id: company.code,
    label: company.name,
    color: ["#7dd3fc", "#6ee7b7", "#f9a8d4"][index] ?? "#cbd5e1",
    values: currentMetricDefinitions.map((metric) => {
      const value = getMetricValue(company, metric);
      return isFiniteNumber(value) ? normalizeForChart(metric, value) : 0;
    }),
  }));

  const trendSeries = selectedCompanies.map((company, index) => ({
    id: `${company.code}-comparison-trend`,
    label: company.name,
    color: ["#7dd3fc", "#6ee7b7", "#f9a8d4"][index] ?? "#cbd5e1",
    values: currentMetricDefinitions.map((metric) => {
      const value = getMetricValue(company, metric);
      return isFiniteNumber(value) ? normalizeForChart(metric, value) : 0;
    }),
  }));

  const availabilityByCompany = selectedCompanies.map((company) => ({
    company,
    availableMetrics: metricRows.filter((row) => isFiniteNumber(row.values[company.code])).length,
  }));
  const leastComparable = [...availabilityByCompany].sort((left, right) => left.availableMetrics - right.availableMetrics)[0];
  const comparableRows = metricRows.filter((row) => row.availableCount >= 2);
  const missingRows = metricRows.filter((row) => row.missingCount > 0);
  const largestGap = [...comparableRows].sort((left, right) => right.diff - left.diff)[0];
  const largestMissingMetric = [...missingRows].sort((left, right) => right.missingCount - left.missingCount)[0];
  const fullyComparableMetrics = metricRows.filter((row) => row.missingCount === 0).length;

  const summaryLine = largestGap
    ? `${currentDimension.label}下差异最大的指标是“${largestGap.label}”，领先方是 ${largestGap.winner}。${
        largestMissingMetric ? `同时要注意 ${largestMissingMetric.label} 仍存在 ${largestMissingMetric.missingCount} 项缺口。` : "当前这一维度的字段口径较完整。"
      }`
    : `当前${currentDimension.label}至少需要两家企业在同一指标上都有数据，暂时不能判断最大差异或领先方。`;

  const handleExport = () => {
    const markdown = createComparisonReportMarkdown({
      title: `企业${currentDimension.label}对比报告`,
      companies: selectedCompanies.map((company) => ({ id: company.code, label: company.name })),
      rows: metricRows,
      summary: `当前页面只输出证据对比，不输出综合评分。${summaryLine}`,
    });

    createDownload(`comparison-${currentDimension.id}-${selectedCompanies.map((company) => company.code).join("-")}.md`, markdown);
  };

  return (
    <div className="space-y-6">
      <div className="space-y-3 text-center">
        <Badge className="border border-white/15 bg-white/10 px-3 py-1 text-slate-100 backdrop-blur-md" variant="outline">
          企业对比
        </Badge>
        <div className="space-y-2">
          <h1 className="text-3xl font-semibold tracking-tight text-white md:text-5xl">证据对比框架</h1>
          <p className="mx-auto max-w-3xl text-sm leading-6 text-slate-300 md:text-base">
            这里不再输出“综合评分”，而是按财务、研报覆盖、行业与宏观三类证据做横向对比，并明确展示缺口与口径边界。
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
            onClick={handleExport}
            type="button"
          >
            导出当前对比报告
            <Download className="h-4 w-4" />
          </Button>
        </div>
      </div>

      <Card className={glassCardClass}>
        <CardHeader className="border-b border-white/10 pb-5">
          <div className="flex flex-col gap-5 lg:flex-row lg:items-end lg:justify-between">
            <div className="space-y-3">
              <div className="w-fit rounded-2xl border border-white/15 bg-white/10 p-3 backdrop-blur-md">
                <Building2 className="h-5 w-5 text-blue-200" />
              </div>
              <div className="space-y-2">
                <CardTitle className="text-2xl text-white">企业选择</CardTitle>
                <CardDescription className="max-w-2xl text-sm leading-6 text-slate-300">
                  选择 2 到 3 家企业后，页面会按财务、研报覆盖、行业与宏观三类证据做横向对比。
                </CardDescription>
              </div>
            </div>

          </div>
        </CardHeader>
        <CardContent className="space-y-5 p-6">
          <div className="grid gap-4 xl:grid-cols-[1fr_1fr_auto_1fr]">
            {[
              { label: "企业 A", company: companyA, slot: "A" as const, excludedCodes: [companyB?.code, companyC?.code].filter(Boolean) as string[] },
              { label: "企业 B", company: companyB, slot: "B" as const, excludedCodes: [companyA?.code, companyC?.code].filter(Boolean) as string[] },
            ].map((item) => (
              <div key={item.label} className={glassPanelClass}>
                <div className="border-b border-white/10 p-5">
                  <div className="flex items-start justify-between gap-3">
                    <div>
                      <p className="text-sm text-slate-300">{item.label}</p>
                      <p className="mt-1 text-xl font-medium text-white">{item.company ? `${item.company.name} (${item.company.code})` : "未选择企业"}</p>
                      <p className="mt-1 text-sm text-slate-400">{item.company?.fullName ?? "请选择企业。"}</p>
                    </div>
                    {item.company ? (
                      <Badge className="border border-white/10 bg-black/20 text-slate-200" variant="outline">
                        {item.company.industry}
                      </Badge>
                    ) : null}
                  </div>
                </div>

                <div className="space-y-4 p-5">
                  <CompanySearchSelect
                    companies={selectableCompanies(item.company?.code ?? null, item.excludedCodes)}
                    value={item.company?.code ?? null}
                    onChange={(companyCode) => {
                      if (item.slot === "A") setCompanyACode(companyCode);
                      else setCompanyBCode(companyCode);
                    }}
                    placeholder={`选择${item.label}`}
                  />

                </div>
              </div>
            ))}

            <div className="flex items-center justify-center">
              <Button
                className="rounded-full border-white/15 bg-white/10 text-white hover:bg-white/15"
                onClick={() => {
                  setCompanyACode(companyBCode);
                  setCompanyBCode(companyACode);
                }}
                type="button"
                variant="outline"
              >
                <ArrowUpDown className="h-4 w-4" />
                交换
              </Button>
            </div>

            <div className={cn(glassPanelClass, !companyC && "border-dashed")}>
              <div className="border-b border-white/10 p-5">
                <div className="flex items-start justify-between gap-3">
                  <div>
                    <p className="text-sm text-slate-300">企业 C（可选）</p>
                    <p className="mt-1 text-xl font-medium text-white">{companyC ? `${companyC.name} (${companyC.code})` : "当前未启用第三家企业"}</p>
                    <p className="mt-1 text-sm text-slate-400">{companyC?.fullName ?? "需要三家对比时再加入。"}</p>
                  </div>
                  {companyC ? (
                    <Badge className="border border-white/10 bg-black/20 text-slate-200" variant="outline">
                      {companyC.industry}
                    </Badge>
                  ) : null}
                </div>
              </div>
              <div className="space-y-4 p-5">
                <CompanySearchSelect
                  companies={selectableCompanies(companyC?.code ?? null, [companyA?.code ?? "", companyB?.code ?? ""])}
                  value={companyC?.code ?? null}
                  onChange={(companyCode) => setCompanyCCode(companyCode)}
                  placeholder="选择第三家企业（可选）"
                />
                <div className="flex flex-wrap gap-2">
                  <Button className="rounded-full border-white/15 bg-white/10 text-white hover:bg-white/15" onClick={() => setCompanyCCode(null)} type="button" variant="outline">
                    清空第三家
                  </Button>
                </div>
              </div>
            </div>
          </div>

          <div className={glassPanelClass}>
            <div className="border-b border-white/10 p-5">
              <div className="flex items-center gap-3">
                <div className="rounded-2xl border border-white/15 bg-white/10 p-2 backdrop-blur-md">
                  <Layers3 className="h-4 w-4 text-blue-200" />
                </div>
                <div>
                  <p className="text-sm font-medium text-white">对比框架</p>
                  <p className="mt-1 text-xs text-slate-400">只开放当前材料可以支撑的三类维度，不再输出综合分和权重模型。</p>
                </div>
              </div>
            </div>

            <div className="grid gap-3 p-5 md:grid-cols-3">
              {dimensionStatuses.map((dimension) => {
                const active = dimension.id === currentDimension.id;
                return (
                  <button
                    key={dimension.id}
                    className={cn(
                      "rounded-2xl border p-4 text-left transition",
                      active ? "border-blue-300/30 bg-blue-400/10 text-white" : "border-white/10 bg-black/20 text-slate-300 hover:bg-white/10 hover:text-white",
                    )}
                    onClick={() => setDimensionId(dimension.id)}
                    type="button"
                  >
                    <div className="flex items-center justify-between gap-3">
                      <p className="text-sm font-medium">{dimension.label}</p>
                      <Badge className="border border-sky-300/20 bg-sky-400/10 text-sky-100" variant="outline">
                        证据视图
                      </Badge>
                    </div>
                    <p className="mt-2 text-xs leading-5">{dimension.description}</p>
                  </button>
                );
              })}
            </div>
          </div>
        </CardContent>
      </Card>

      <div className="grid gap-4 xl:grid-cols-[1.12fr_0.88fr]">
        <Card className={glassCardClass}>
          <CardHeader className="border-b border-white/10 pb-5">
            <div className="flex items-center gap-3">
              <div className="rounded-2xl border border-white/15 bg-white/10 p-3 backdrop-blur-md">
                <BarChart3 className="h-5 w-5 text-blue-200" />
              </div>
              <div>
                <CardTitle className="text-2xl text-white">图形对齐视图</CardTitle>
                <CardDescription className="text-sm leading-6 text-slate-300">图形只用于帮助阅读不同指标的相对位置，内部做了统一缩放，不代表综合评分。</CardDescription>
              </div>
            </div>
          </CardHeader>

          <CardContent className="space-y-5 p-6">
            <div className="rounded-[28px] border border-white/15 bg-white/8 p-5 backdrop-blur-xl">
              <div className="mb-4 flex items-center gap-3">
                <div className="rounded-2xl border border-white/15 bg-white/10 p-2 backdrop-blur-md">
                  <ShieldCheck className="h-4 w-4 text-blue-200" />
                </div>
                <div>
                  <p className="text-sm font-medium text-white">{currentDimension.label}雷达图</p>
                  <p className="mt-1 text-xs text-slate-400">低值更优的指标会做反向缩放，仅用于图形阅读。</p>
                </div>
              </div>

              <FinancialRadarChart
                categories={currentMetricDefinitions.map((metric) => ({ id: metric.id, label: metric.label, maxValue: 100 }))}
                series={radarSeries}
              />
            </div>

            <div className="rounded-[28px] border border-white/15 bg-white/8 p-5 backdrop-blur-xl">
              <div className="mb-4 flex items-center gap-3">
                <div className="rounded-2xl border border-white/15 bg-white/10 p-2 backdrop-blur-md">
                  <LineChart className="h-4 w-4 text-blue-200" />
                </div>
                <div>
                  <p className="text-sm font-medium text-white">可读性对齐图</p>
                  <p className="mt-1 text-xs text-slate-400">把当前维度的原始指标映射到统一坐标轴，方便观察差异分布。</p>
                </div>
              </div>

              <TrendChart
                categories={currentMetricDefinitions.map((metric) => metric.label)}
                series={trendSeries}
                valueFormatter={(value) => `${value.toFixed(1)} / 100`}
              />
            </div>
          </CardContent>
        </Card>
        <Card className={glassPanelClass}>
          <CardHeader className="p-5">
            <div className="flex items-center gap-3">
              <div className="rounded-2xl border border-white/15 bg-white/10 p-3 backdrop-blur-md">
                <ShieldCheck className="h-5 w-5 text-blue-200" />
              </div>
              <div>
                <CardTitle className="text-white">差异摘要</CardTitle>
                <CardDescription className="text-sm leading-6 text-slate-300">这里给出差异最大项、证据缺口和阅读建议，不再输出综合排名。</CardDescription>
              </div>
            </div>
          </CardHeader>

          <CardContent className="space-y-3 p-5 pt-0">
            <div className="rounded-2xl border border-emerald-300/20 bg-emerald-400/10 p-4">
              <p className="text-xs uppercase tracking-[0.18em] text-emerald-200">最大差异</p>
              <p className="mt-2 text-base font-medium text-white">{largestGap?.label ?? "待补数据"}</p>
              <p className="mt-2 text-sm leading-6 text-slate-200">{largestGap ? `${largestGap.winner} 在 ${largestGap.label} 上拉开 ${largestGap.diff.toFixed(1)} 的差距。` : "当前没有足够数据计算最大差异。"}</p>
            </div>

            <div className="rounded-2xl border border-rose-300/20 bg-rose-400/10 p-4">
              <p className="text-xs uppercase tracking-[0.18em] text-rose-100">证据缺口</p>
              <p className="mt-2 text-base font-medium text-white">{largestMissingMetric?.label ?? "待补数据"}</p>
              <p className="mt-2 text-sm leading-6 text-slate-200">{largestMissingMetric ? `${largestMissingMetric.label} 仍有 ${largestMissingMetric.missingCount} 项缺失，结论需要结合原始材料继续复核。` : "当前没有明显的证据缺口。"}</p>
            </div>

            <div className="rounded-2xl border border-sky-300/20 bg-sky-400/10 p-4">
              <p className="text-xs uppercase tracking-[0.18em] text-sky-100">阅读建议</p>
              <p className="mt-2 text-sm leading-6 text-slate-100">{summaryLine}</p>
            </div>

            <div className="rounded-2xl border border-white/10 bg-black/20 p-4">
              <p className="text-xs uppercase tracking-[0.18em] text-slate-500">可比性概览</p>
              <div className={`mt-3 grid gap-3 ${selectedCompanies.length === 3 ? "sm:grid-cols-3" : "sm:grid-cols-2"}`}>
                {availabilityByCompany.map((entry) => (
                  <div key={`${entry.company.code}-availability`} className="rounded-2xl border border-white/10 bg-white/5 p-4">
                    <p className="text-xs text-slate-400">{entry.company.name}</p>
                    <p className="mt-2 text-2xl font-semibold text-white">{entry.availableMetrics}</p>
                    <p className="mt-1 text-xs text-slate-500">可比较指标 {entry.availableMetrics}/{currentMetricDefinitions.length}</p>
                  </div>
                ))}
              </div>
              <p className="mt-3 text-xs leading-5 text-slate-400">完全可比指标 {fullyComparableMetrics}/{currentMetricDefinitions.length}{leastComparable ? ` · 当前证据最少的是 ${leastComparable.company.name}` : ""}</p>
            </div>
          </CardContent>
        </Card>
      </div>

      <Card className={glassCardClass}>
        <CardHeader className="border-b border-white/10 pb-5">
          <div className="flex items-center gap-3">
            <div className="rounded-2xl border border-white/15 bg-white/10 p-3 backdrop-blur-md">
              <Layers3 className="h-5 w-5 text-blue-200" />
            </div>
            <div>
              <CardTitle className="text-2xl text-white">详细{currentDimension.label}表格</CardTitle>
              <CardDescription className="text-sm leading-6 text-slate-300">表格展示当前维度的原始可比字段；缺值保持为 `--`，不使用虚构数据补齐。</CardDescription>
            </div>
          </div>
        </CardHeader>
        <CardContent className="p-6">
          <ComparisonTable companies={selectedCompanies.map((company) => ({ id: company.code, label: company.name }))} rows={metricRows} />
        </CardContent>
      </Card>

      <Card className={glassCardClass}>
        <CardHeader className="border-b border-white/10 pb-5">
          <div className="flex items-center gap-3">
            <div className="rounded-2xl border border-white/15 bg-white/10 p-3 backdrop-blur-md">
              <TriangleAlert className="h-5 w-5 text-blue-200" />
            </div>
            <div>
              <CardTitle className="text-2xl text-white">数据口径</CardTitle>
              <CardDescription className="text-sm leading-6 text-slate-300">这里说明来源、缺口和图形口径，帮助你判断哪些地方可以下结论，哪些地方只能继续验证。</CardDescription>
            </div>
          </div>
        </CardHeader>

        <CardContent className="grid gap-4 p-6 xl:grid-cols-[0.9fr_1.1fr]">
          <div className="rounded-[28px] border border-white/15 bg-white/8 p-5 backdrop-blur-xl">
            <p className="text-xs uppercase tracking-[0.18em] text-slate-500">当前维度</p>
            <p className="mt-3 text-2xl font-semibold text-white">{currentDimension.label}</p>
            <p className="mt-3 text-sm leading-6 text-slate-300">{currentDimension.description}</p>

            <div className={`mt-4 grid gap-3 ${selectedCompanies.length === 3 ? "sm:grid-cols-3" : "sm:grid-cols-2"}`}>
              {availabilityByCompany.map((entry) => (
                <div key={`${entry.company.code}-coverage`} className="rounded-2xl border border-white/10 bg-black/20 p-4">
                  <p className="text-xs text-slate-400">{entry.company.name} 可比较项</p>
                  <p className="mt-2 text-2xl font-semibold text-white">{entry.availableMetrics}</p>
                </div>
              ))}
            </div>
          </div>

          <div className="space-y-3">
            <div className="rounded-[28px] border border-emerald-300/20 bg-emerald-400/10 p-5">
              <p className="text-sm font-medium text-white">页面结论口径</p>
              <p className="mt-3 text-sm leading-6 text-slate-100">当前页面只输出证据对比，不输出综合评分、综合排名或投资结论。</p>
            </div>

            <div className="rounded-[28px] border border-rose-300/20 bg-rose-400/10 p-5">
              <div className="flex items-start gap-3">
                <TriangleAlert className="mt-0.5 h-4 w-4 text-rose-200" />
                <p className="text-sm leading-6 text-rose-50">图形视图为了便于阅读做了统一缩放，只能帮助观察差异方向，不能替代原始指标，更不能被解释成综合评分。</p>
              </div>
            </div>
          </div>
        </CardContent>
      </Card>
    </div>
  );
}
