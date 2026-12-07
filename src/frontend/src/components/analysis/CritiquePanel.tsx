import {
  AlertTriangle,
  ChevronDown,
  ChevronUp,
  Clock3,
  FileWarning,
  Layers3,
  ShieldAlert,
  ShieldCheck,
} from "lucide-react";
import { useMemo, useState } from "react";

import { Badge } from "@/components/ui/badge";
import { cn } from "@/lib/utils";
import type { CritiqueFinding, CritiqueReport, CritiqueSeverity } from "@/types/apiTypes";

type RunState = "idle" | "running" | "completed" | "failed";

export interface CritiqueTimelineItem {
  id: string;
  label: string;
  timeLabel: string;
}

interface CritiquePanelProps {
  round: number | null;
  findings: CritiqueFinding[];
  report?: CritiqueReport;
  qualityScore?: number | null;
  timeline: CritiqueTimelineItem[];
  runState: RunState;
  className?: string;
}

type CritiqueCategory =
  | "data_reliability"
  | "logic_consistency"
  | "timeliness"
  | "risk_coverage"
  | "conclusion_quality"
  | "general_review";

type NormalizedFinding = CritiqueFinding & {
  severity: CritiqueSeverity;
  issueCount: number;
  category: CritiqueCategory;
  categoryLabel: string;
  normalizedScore: number;
};

const severityMeta: Record<
  CritiqueSeverity,
  {
    label: string;
    badgeClassName: string;
    icon: typeof AlertTriangle;
    order: number;
  }
> = {
  critical: {
    label: "严重",
    badgeClassName: "border-rose-300/25 bg-rose-400/15 text-rose-100",
    icon: ShieldAlert,
    order: 0,
  },
  high: {
    label: "高",
    badgeClassName: "border-orange-300/25 bg-orange-400/15 text-orange-100",
    icon: FileWarning,
    order: 1,
  },
  medium: {
    label: "中",
    badgeClassName: "border-amber-300/25 bg-amber-400/15 text-amber-100",
    icon: AlertTriangle,
    order: 2,
  },
  low: {
    label: "低",
    badgeClassName: "border-emerald-300/25 bg-emerald-400/15 text-emerald-100",
    icon: ShieldCheck,
    order: 3,
  },
};

const categoryMeta: Record<
  CritiqueCategory,
  {
    label: string;
    badgeClassName: string;
  }
> = {
  data_reliability: {
    label: "数据可靠性",
    badgeClassName: "border-sky-300/20 bg-sky-400/10 text-sky-100",
  },
  logic_consistency: {
    label: "逻辑一致性",
    badgeClassName: "border-indigo-300/20 bg-indigo-400/10 text-indigo-100",
  },
  timeliness: {
    label: "时效性",
    badgeClassName: "border-cyan-300/20 bg-cyan-400/10 text-cyan-100",
  },
  risk_coverage: {
    label: "风险覆盖",
    badgeClassName: "border-rose-300/20 bg-rose-400/10 text-rose-100",
  },
  conclusion_quality: {
    label: "结论质量",
    badgeClassName: "border-fuchsia-300/20 bg-fuchsia-400/10 text-fuchsia-100",
  },
  general_review: {
    label: "综合复核",
    badgeClassName: "border-slate-300/20 bg-slate-400/10 text-slate-100",
  },
};

function severityFromScore(score: number): CritiqueSeverity {
  if (score < 0.4) return "critical";
  if (score < 0.55) return "high";
  if (score < 0.75) return "medium";
  return "low";
}

function highestSeverity(levels: CritiqueSeverity[]): CritiqueSeverity {
  if (levels.includes("critical")) return "critical";
  if (levels.includes("high")) return "high";
  if (levels.includes("medium")) return "medium";
  return "low";
}

function getCritiqueCategory(dimension: string): CritiqueCategory {
  const source = dimension.toLowerCase();

  if (
    source.includes("数据") ||
    source.includes("来源") ||
    source.includes("evidence") ||
    source.includes("data")
  ) {
    return "data_reliability";
  }

  if (
    source.includes("逻辑") ||
    source.includes("推理") ||
    source.includes("一致") ||
    source.includes("logic") ||
    source.includes("reason")
  ) {
    return "logic_consistency";
  }

  if (source.includes("时效") || source.includes("timeliness") || source.includes("time")) {
    return "timeliness";
  }

  if (source.includes("风险") || source.includes("coverage") || source.includes("risk")) {
    return "risk_coverage";
  }

  if (
    source.includes("结论") ||
    source.includes("判断") ||
    source.includes("quality") ||
    source.includes("judge") ||
    source.includes("conclusion")
  ) {
    return "conclusion_quality";
  }

  return "general_review";
}

function normalizeFindings(findings: CritiqueFinding[], report?: CritiqueReport): NormalizedFinding[] {
  const merged = new Map<string, NormalizedFinding>();

  for (const finding of findings) {
    const issueSeverities = (finding.issues ?? []).map((item) => item.severity);
    const severity = issueSeverities.length ? highestSeverity(issueSeverities) : severityFromScore(finding.score);
    const category = getCritiqueCategory(finding.dimension);

    merged.set(finding.dimension, {
      ...finding,
      severity,
      issueCount: finding.issues?.length ?? 0,
      category,
      categoryLabel: categoryMeta[category].label,
      normalizedScore: Math.round(finding.score * 100),
    });
  }

  if (report) {
    for (const critique of Object.values(report.agent_critiques)) {
      for (const dimensionScore of critique.dimension_scores) {
        const issueSeverities = dimensionScore.issues.map((item) => item.severity);
        const severity = issueSeverities.length ? highestSeverity(issueSeverities) : severityFromScore(dimensionScore.score);
        const category = getCritiqueCategory(dimensionScore.dimension);
        const existing = merged.get(dimensionScore.dimension);

        merged.set(dimensionScore.dimension, {
          dimension: dimensionScore.dimension,
          score: existing?.score ?? dimensionScore.score,
          weight: existing?.weight ?? dimensionScore.weight,
          issues: existing?.issues?.length ? existing.issues : dimensionScore.issues,
          severity,
          issueCount: (existing?.issues?.length ?? dimensionScore.issues.length) || 0,
          category,
          categoryLabel: categoryMeta[category].label,
          normalizedScore: Math.round((existing?.score ?? dimensionScore.score) * 100),
        });
      }
    }
  }

  return [...merged.values()].sort((a, b) => {
    const severityDiff = severityMeta[a.severity].order - severityMeta[b.severity].order;
    if (severityDiff !== 0) {
      return severityDiff;
    }

    return a.normalizedScore - b.normalizedScore;
  });
}

function getRunStateLabel(runState: RunState): string {
  switch (runState) {
    case "running":
      return "质询进行中";
    case "completed":
      return "质询已完成";
    case "failed":
      return "质询失败";
    default:
      return "等待质询事件";
  }
}

export default function CritiquePanel({
  round,
  findings,
  report,
  qualityScore,
  timeline,
  runState,
  className,
}: CritiquePanelProps) {
  const [expandedDimension, setExpandedDimension] = useState<string | null>(null);

  const normalizedFindings = useMemo(() => normalizeFindings(findings, report), [findings, report]);
  const scoreValue = Math.round((report?.overall_quality_score ?? qualityScore ?? 0) * 100);
  const totalIssues = normalizedFindings.reduce((total, item) => total + item.issueCount, 0);
  const recommendationCount = report?.recommendations.length ?? 0;
  const severityCounts = useMemo(
    () =>
      normalizedFindings.reduce<Record<CritiqueSeverity, number>>(
        (counts, item) => {
          counts[item.severity] += 1;
          return counts;
        },
        { critical: 0, high: 0, medium: 0, low: 0 },
      ),
    [normalizedFindings],
  );
  const categorySummary = useMemo(() => {
    const counts = new Map<CritiqueCategory, number>();

    for (const item of normalizedFindings) {
      counts.set(item.category, (counts.get(item.category) ?? 0) + 1);
    }

    return [...counts.entries()]
      .sort((a, b) => b[1] - a[1])
      .map(([category, count]) => ({
        category,
        count,
        label: categoryMeta[category].label,
        badgeClassName: categoryMeta[category].badgeClassName,
      }));
  }, [normalizedFindings]);

  return (
    <section className={cn("rounded-[28px] border border-white/15 bg-white/8 p-5 backdrop-blur-2xl", className)}>
      <div className="flex items-start justify-between gap-4">
        <div>
          <p className="text-sm text-slate-300">质询面板</p>
          <p className="mt-1 text-lg font-medium text-white">
            {round ? `第 ${round} 轮质询` : "等待质询轮次"} · {getRunStateLabel(runState)}
          </p>
          <p className="mt-2 text-xs leading-5 text-slate-400">
            这里汇总当前质询发现、问题分级、时间线和改进建议，便于快速判断结果是否可靠。
          </p>
        </div>
        <div className="text-right">
          <p className="text-xs uppercase tracking-[0.18em] text-slate-500">建议数</p>
          <p className="mt-2 text-xl font-medium text-white">{recommendationCount}</p>
        </div>
      </div>

      <div className="mt-5 grid gap-3 md:grid-cols-4">
        <div className="rounded-2xl border border-white/10 bg-black/20 p-4">
          <p className="text-xs uppercase tracking-[0.16em] text-slate-500">质量分</p>
          <p className="mt-3 text-2xl font-semibold text-white">{scoreValue}</p>
        </div>
        <div className="rounded-2xl border border-white/10 bg-black/20 p-4">
          <p className="text-xs uppercase tracking-[0.16em] text-slate-500">问题数</p>
          <p className="mt-3 text-2xl font-semibold text-white">{totalIssues}</p>
        </div>
        {(Object.keys(severityMeta) as CritiqueSeverity[]).slice(0, 2).map((severity) => (
          <div key={severity} className="rounded-2xl border border-white/10 bg-black/20 p-4">
            <Badge className={cn("border text-[11px]", severityMeta[severity].badgeClassName)} variant="outline">
              {severityMeta[severity].label}
            </Badge>
            <p className="mt-3 text-2xl font-semibold text-white">{severityCounts[severity]}</p>
          </div>
        ))}
      </div>

      <div className="mt-5 grid gap-3 md:grid-cols-2">
        {(Object.keys(severityMeta) as CritiqueSeverity[]).slice(2).map((severity) => (
          <div key={severity} className="rounded-2xl border border-white/10 bg-black/20 p-4">
            <div className="flex items-center justify-between gap-3">
              <Badge className={cn("border text-[11px]", severityMeta[severity].badgeClassName)} variant="outline">
                {severityMeta[severity].label}
              </Badge>
              <span className="text-xl font-semibold text-white">{severityCounts[severity]}</span>
            </div>
          </div>
        ))}
      </div>

      <div className="mt-5 space-y-3">
        <div>
          <p className="text-sm font-medium text-white">问题分布</p>
          <p className="mt-1 text-xs text-slate-400">按质询维度汇总，便于快速定位当前最需要修正的方向。</p>
        </div>

        {categorySummary.length === 0 ? (
          <div className="rounded-2xl border border-white/10 bg-black/20 p-4 text-sm text-slate-300">
            暂无质询结果。
          </div>
        ) : (
          <div className="flex flex-wrap gap-2">
            {categorySummary.map((item) => (
              <Badge key={item.category} className={cn("border text-xs", item.badgeClassName)} variant="outline">
                {item.label} · {item.count}
              </Badge>
            ))}
          </div>
        )}
      </div>

      <div className="mt-5 space-y-3">
        <div>
          <p className="text-sm font-medium text-white">质询发现列表</p>
          <p className="mt-1 text-xs text-slate-400">按严重程度排序展示评分、分类和可执行的修正建议。</p>
        </div>

        {normalizedFindings.length === 0 ? (
          <div className="rounded-2xl border border-white/10 bg-black/20 p-4 text-sm text-slate-300">
            暂无质询结果。
          </div>
        ) : (
          normalizedFindings.map((item) => {
            const meta = severityMeta[item.severity];
            const Icon = meta.icon;
            const expanded = expandedDimension === item.dimension;

            return (
              <div key={item.dimension} className="rounded-2xl border border-white/10 bg-black/20 p-4">
                <div className="flex items-start justify-between gap-3">
                  <div className="min-w-0">
                    <div className="flex flex-wrap items-center gap-2">
                      <div className="rounded-2xl border border-white/10 bg-white/5 p-2">
                        <Icon className="h-4 w-4 text-white" />
                      </div>
                      <p className="text-sm font-medium text-white">{item.dimension}</p>
                      <Badge className={cn("border text-[11px]", meta.badgeClassName)} variant="outline">
                        {meta.label}
                      </Badge>
                      <Badge
                        className={cn("border text-[11px]", categoryMeta[item.category].badgeClassName)}
                        variant="outline"
                      >
                        {item.categoryLabel}
                      </Badge>
                    </div>
                    <div className="mt-3 h-2 overflow-hidden rounded-full bg-white/10">
                      <div
                        className="h-full rounded-full bg-[linear-gradient(90deg,rgba(251,113,133,0.92),rgba(96,165,250,0.9),rgba(34,197,94,0.88))]"
                        style={{ width: `${Math.max(item.normalizedScore, 6)}%` }}
                      />
                    </div>
                    <div className="mt-2 flex flex-wrap gap-3 text-xs text-slate-400">
                      <span>评分：{item.normalizedScore}</span>
                      <span>问题数：{item.issueCount}</span>
                      {typeof item.weight === "number" ? <span>权重：{item.weight}</span> : null}
                    </div>
                  </div>

                  <button
                    type="button"
                    onClick={() => setExpandedDimension(expanded ? null : item.dimension)}
                    className="inline-flex items-center gap-1 rounded-full border border-white/10 bg-white/5 px-3 py-1 text-xs text-slate-300 transition hover:bg-white/10 hover:text-white"
                  >
                    {expanded ? "收起" : "展开"}
                    {expanded ? <ChevronUp className="h-3.5 w-3.5" /> : <ChevronDown className="h-3.5 w-3.5" />}
                  </button>
                </div>

                {expanded ? (
                  <div className="mt-4 space-y-3 border-t border-white/10 pt-4">
                    {item.issues?.length ? (
                      item.issues.map((issue) => (
                        <div key={issue.id} className="rounded-2xl border border-white/10 bg-white/5 p-4">
                          <div className="flex items-center justify-between gap-3">
                            <p className="text-sm font-medium text-white">{issue.question}</p>
                            <Badge
                              className={cn("border text-[11px]", severityMeta[issue.severity].badgeClassName)}
                              variant="outline"
                            >
                              {severityMeta[issue.severity].label}
                            </Badge>
                          </div>
                          <p className="mt-2 text-sm leading-6 text-slate-300">{issue.suggestion}</p>
                        </div>
                      ))
                    ) : (
                      <div className="rounded-2xl border border-white/10 bg-white/5 p-4 text-sm text-slate-300">
                        当前仅展示评分与分类结果，尚未生成逐条问题建议。
                      </div>
                    )}
                  </div>
                ) : null}
              </div>
            );
          })
        )}
      </div>

      <div className="mt-5 space-y-3">
        <div className="flex items-center gap-2">
          <Clock3 className="h-4 w-4 text-blue-200" />
          <div>
            <p className="text-sm font-medium text-white">轮次与时间线</p>
            <p className="mt-1 text-xs text-slate-400">查看质询过程中各关键事件的发生顺序。</p>
          </div>
        </div>

        {timeline.length === 0 ? (
          <div className="rounded-2xl border border-white/10 bg-black/20 p-4 text-sm text-slate-300">
            尚未进入质询阶段。
          </div>
        ) : (
          <div className="space-y-2">
            {timeline.map((item, index) => (
              <div key={item.id} className="flex items-start gap-3 rounded-2xl border border-white/10 bg-black/20 p-4">
                <div className="relative flex h-8 w-8 shrink-0 items-center justify-center rounded-full border border-white/15 bg-white/10 text-xs text-white">
                  {index + 1}
                  {index < timeline.length - 1 ? (
                    <span className="absolute left-1/2 top-8 h-4 w-px -translate-x-1/2 bg-white/10" />
                  ) : null}
                </div>
                <div className="min-w-0">
                  <p className="text-sm font-medium text-white">{item.label}</p>
                  <p className="mt-1 text-xs text-slate-400">{item.timeLabel}</p>
                </div>
              </div>
            ))}
          </div>
        )}
      </div>

      {report?.recommendations.length ? (
        <div className="mt-5 rounded-2xl border border-white/10 bg-black/20 p-4">
          <div className="flex items-center gap-2">
            <Layers3 className="h-4 w-4 text-blue-200" />
            <p className="text-sm font-medium text-white">改进建议</p>
          </div>
          <div className="mt-3 flex flex-wrap gap-2">
            {report.recommendations.map((item) => (
              <Badge key={item} className="border border-white/10 bg-white/5 text-slate-200" variant="outline">
                {item}
              </Badge>
            ))}
          </div>
        </div>
      ) : null}
    </section>
  );
}
