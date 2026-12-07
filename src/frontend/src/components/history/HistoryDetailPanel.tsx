import { FileText, ShieldCheck, Sparkles, X } from "lucide-react";
import { Link } from "react-router-dom";

import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import type { HistoryDetailResponse } from "@/types/apiTypes";

interface HistoryDetailPanelProps {
  detail: HistoryDetailResponse | null;
  onClose: () => void;
}

function isRecord(value: unknown): value is Record<string, unknown> {
  return typeof value === "object" && value !== null && !Array.isArray(value);
}

function pickSummary(value: unknown, fallback: string) {
  if (!isRecord(value)) {
    return fallback;
  }

  const summaryKeys = ["summary", "query_response", "detailed_conclusion", "conclusion", "message"];
  for (const key of summaryKeys) {
    const candidate = value[key];
    if (typeof candidate === "string" && candidate.trim()) {
      return candidate.trim();
    }
  }

  return fallback;
}

function pickList(value: unknown, keys: string[]) {
  if (!isRecord(value)) {
    return [];
  }

  for (const key of keys) {
    const candidate = value[key];
    if (Array.isArray(candidate)) {
      const items = candidate
        .map((item) => {
          if (typeof item === "string") return item.trim();
          if (isRecord(item)) {
            return String(item.description ?? item.claim ?? item.label ?? item.title ?? "").trim();
          }
          return "";
        })
        .filter(Boolean);
      if (items.length > 0) {
        return items;
      }
    }
  }

  return [];
}

function pickItems(value: unknown) {
  if (!Array.isArray(value)) {
    return [];
  }

  return value
    .map((item) => {
      if (typeof item === "string") {
        return item.trim();
      }
      if (isRecord(item)) {
        return String(item.description ?? item.claim ?? item.summary ?? item.title ?? "").trim();
      }
      return "";
    })
    .filter(Boolean);
}

function formatDateTime(value?: string | null) {
  if (!value) {
    return "--";
  }
  const date = new Date(value);
  return Number.isNaN(date.getTime()) ? value : date.toLocaleString("zh-CN");
}

function formatPercent(value?: number | null) {
  if (typeof value !== "number" || !Number.isFinite(value)) {
    return "--";
  }
  return `${Math.round(value * 100)}%`;
}

export default function HistoryDetailPanel({ detail, onClose }: HistoryDetailPanelProps) {
  if (!detail) {
    return null;
  }

  const result = detail.result;
  const evidenceItems = pickItems(result.evidence_chain).slice(0, 4);
  const dataSources = result.data_lineage?.sources?.slice(0, 4) ?? [];
  const dataWarnings = result.data_quality?.warnings?.slice(0, 3) ?? [];
  const critiqueIssues = result.critique_report?.total_issues ?? 0;
  const critiqueCritical = result.critique_report?.total_critical_issues ?? 0;
  const critiqueHigh = result.critique_report?.total_high_issues ?? 0;
  const simulationScenarioCount =
    isRecord(result.simulation_results) && Array.isArray(result.simulation_results.scenarios)
      ? result.simulation_results.scenarios.length
      : 0;
  const sections = [
    {
      title: "财务 Agent",
      summary: pickSummary(result.financial_analysis, "未返回财务摘要。"),
      bullets: pickList(result.financial_analysis, ["key_findings", "risk_factors", "recommendations"]),
    },
    {
      title: "研报 Agent",
      summary: pickSummary(result.research_analysis, "未返回研报摘要。"),
      bullets: pickList(result.research_analysis, ["key_insights", "risk_factors", "source_reports"]),
    },
    {
      title: "宏观 Agent",
      summary: pickSummary(result.macro_analysis, "未返回宏观摘要。"),
      bullets: pickList(result.macro_analysis, ["key_findings", "risk_factors", "scenarios"]),
    },
    {
      title: "裁决 Agent",
      summary: pickSummary(result.judge_decision, "未返回裁决摘要。"),
      bullets: pickList(result.judge_decision, ["key_factors", "evidence_descriptions", "recommended_actions"]),
    },
  ];

  return (
    <Card className="rounded-[28px] border border-white/15 bg-white/8 backdrop-blur-xl">
      <CardHeader className="border-b border-white/10 pb-5">
        <div className="flex items-start justify-between gap-3">
          <div>
            <CardTitle className="text-white">历史详情</CardTitle>
            <CardDescription className="mt-1 text-sm leading-6 text-slate-300">
              {detail.query}
            </CardDescription>
          </div>
          <Button className="rounded-full border-white/15 bg-white/10 text-white hover:bg-white/15" onClick={onClose} type="button" variant="outline">
            <X className="h-4 w-4" />
            关闭
          </Button>
        </div>
      </CardHeader>
      <CardContent className="max-h-[72vh] space-y-4 overflow-auto p-5">
        <div className="grid gap-3 sm:grid-cols-2">
          <div className="rounded-2xl border border-white/10 bg-black/20 p-4">
            <p className="text-xs uppercase tracking-[0.18em] text-slate-500">企业代码</p>
            <p className="mt-2 text-white">{detail.company_codes.join(" / ")}</p>
          </div>
          <div className="rounded-2xl border border-white/10 bg-black/20 p-4">
            <p className="text-xs uppercase tracking-[0.18em] text-slate-500">创建时间</p>
            <p className="mt-2 text-white">{formatDateTime(detail.created_at)}</p>
          </div>
          <div className="rounded-2xl border border-white/10 bg-black/20 p-4">
            <p className="text-xs uppercase tracking-[0.18em] text-slate-500">综合置信度</p>
            <p className="mt-2 text-white">{formatPercent(result.confidence_score)}</p>
          </div>
          <div className="rounded-2xl border border-white/10 bg-black/20 p-4">
            <p className="text-xs uppercase tracking-[0.18em] text-slate-500">数据质量</p>
            <p className="mt-2 text-white">
              {result.data_quality?.degradation_status === "degraded" ? "已降级" : "正常"}
            </p>
          </div>
        </div>

        <div className="rounded-2xl border border-white/10 bg-black/20 p-4">
          <p className="text-xs uppercase tracking-[0.18em] text-slate-500">最终结论</p>
          <p className="mt-2 text-sm leading-6 text-slate-200">{result.final_conclusion}</p>
        </div>

        <div className="grid gap-3 md:grid-cols-2">
          <div className="rounded-2xl border border-emerald-300/20 bg-emerald-400/10 p-4">
            <div className="flex items-center gap-2 text-emerald-100">
              <ShieldCheck className="h-4 w-4" />
              <p className="text-sm font-medium">质询复核</p>
            </div>
            <p className="mt-3 text-sm leading-6 text-slate-100">
              总问题 {critiqueIssues} 项，严重 {critiqueCritical} 项，高优先级 {critiqueHigh} 项。
            </p>
          </div>
          <div className="rounded-2xl border border-sky-300/20 bg-sky-400/10 p-4">
            <div className="flex items-center gap-2 text-sky-100">
              <Sparkles className="h-4 w-4" />
              <p className="text-sm font-medium">仿真结果</p>
            </div>
            <p className="mt-3 text-sm leading-6 text-slate-100">
              {simulationScenarioCount > 0 ? `已返回 ${simulationScenarioCount} 个情景。` : "本轮未返回仿真情景。"}
            </p>
          </div>
        </div>

        <div className="space-y-3">
          {sections.map((section) => (
            <div key={section.title} className="rounded-2xl border border-white/10 bg-black/20 p-4">
              <div className="flex items-center justify-between gap-3">
                <p className="text-sm font-medium text-white">{section.title}</p>
                <Badge className="border border-white/10 bg-white/5 text-slate-200" variant="outline">
                  {section.bullets.length} 条要点
                </Badge>
              </div>
              <p className="mt-3 text-sm leading-6 text-slate-200">{section.summary}</p>
              {section.bullets.length ? (
                <div className="mt-3 space-y-2">
                  {section.bullets.slice(0, 3).map((item) => (
                    <p key={`${section.title}-${item}`} className="text-xs leading-5 text-slate-400">
                      - {item}
                    </p>
                  ))}
                </div>
              ) : null}
            </div>
          ))}
        </div>

        <div className="rounded-2xl border border-white/10 bg-black/20 p-4">
          <p className="text-xs uppercase tracking-[0.18em] text-slate-500">证据链与来源</p>
          <div className="mt-3 space-y-3">
            <div>
              <p className="text-sm font-medium text-white">证据链</p>
              {evidenceItems.length ? (
                <div className="mt-2 space-y-2">
                  {evidenceItems.map((item) => (
                    <p key={item} className="text-xs leading-5 text-slate-300">
                      - {item}
                    </p>
                  ))}
                </div>
              ) : (
                <p className="mt-2 text-xs leading-5 text-slate-400">未返回可展示的证据链条目。</p>
              )}
            </div>
            <div>
              <p className="text-sm font-medium text-white">数据来源</p>
              {dataSources.length ? (
                <div className="mt-2 flex flex-wrap gap-2">
                  {dataSources.map((source) => (
                    <Badge key={source} className="border border-white/10 bg-white/5 text-slate-200" variant="outline">
                      {source}
                    </Badge>
                  ))}
                </div>
              ) : (
                <p className="mt-2 text-xs leading-5 text-slate-400">未返回数据来源。</p>
              )}
            </div>
            {dataWarnings.length ? (
              <div>
                <p className="text-sm font-medium text-white">质量提醒</p>
                <div className="mt-2 space-y-2">
                  {dataWarnings.map((warning) => (
                    <p key={warning} className="text-xs leading-5 text-amber-100">
                      - {warning}
                    </p>
                  ))}
                </div>
              </div>
            ) : null}
          </div>
        </div>

        <Button asChild className="rounded-2xl border-white/15 bg-white/10 text-white hover:bg-white/15" type="button" variant="outline">
          <Link to={`/report?history_id=${encodeURIComponent(detail.history_id)}`}>
            查看报告页
            <FileText className="h-4 w-4" />
          </Link>
        </Button>
      </CardContent>
    </Card>
  );
}
