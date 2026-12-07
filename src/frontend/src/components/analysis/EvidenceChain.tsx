import { Clock3, FileSearch, Link2, ShieldCheck, TriangleAlert } from "lucide-react";
import { useMemo } from "react";

import { Badge } from "@/components/ui/badge";
import { cn } from "@/lib/utils";

type RunState = "idle" | "running" | "completed" | "failed";
export type EvidenceStatus = "verified" | "derived" | "warning";

export interface EvidenceChainEntry {
  id: string;
  section: string;
  title: string;
  sourceLabel: string;
  locationLabel: string;
  excerpt: string;
  confidence: number;
  tags?: string[];
  status?: EvidenceStatus;
  timeLabel?: string;
}

interface EvidenceChainProps {
  entries: EvidenceChainEntry[];
  runState: RunState;
  className?: string;
}

function formatRunStateLabel(runState: RunState) {
  if (runState === "running") return "分析进行中";
  if (runState === "completed") return "分析已完成";
  if (runState === "failed") return "分析失败";
  return "等待开始";
}

const statusMeta: Record<
  EvidenceStatus,
  {
    label: string;
    badgeClassName: string;
    icon: typeof ShieldCheck;
  }
> = {
  verified: {
    label: "已校验",
    badgeClassName: "border-emerald-300/25 bg-emerald-400/15 text-emerald-100",
    icon: ShieldCheck,
  },
  derived: {
    label: "推导结果",
    badgeClassName: "border-sky-300/25 bg-sky-400/15 text-sky-100",
    icon: Link2,
  },
  warning: {
    label: "需关注",
    badgeClassName: "border-rose-300/25 bg-rose-400/15 text-rose-100",
    icon: TriangleAlert,
  },
};

export default function EvidenceChain({ entries, runState, className }: EvidenceChainProps) {
  const sectionSummary = useMemo(() => {
    const counts = new Map<string, number>();

    for (const entry of entries) {
      counts.set(entry.section, (counts.get(entry.section) ?? 0) + 1);
    }

    return [...counts.entries()]
      .map(([section, count]) => ({ section, count }))
      .sort((a, b) => b.count - a.count);
  }, [entries]);

  const averageConfidence = useMemo(() => {
    if (entries.length === 0) {
      return null;
    }

    return Math.round(entries.reduce((sum, item) => sum + item.confidence, 0) / entries.length);
  }, [entries]);

  return (
    <section className={cn("rounded-[28px] border border-white/15 bg-white/8 p-5 backdrop-blur-2xl", className)}>
      <div className="flex items-start justify-between gap-4">
        <div>
          <p className="text-sm text-slate-300">证据链面板</p>
          <p className="mt-1 text-lg font-medium text-white">证据链</p>
          <p className="mt-2 text-xs leading-5 text-slate-400">
            展示结论对应的来源、定位和可信度。
          </p>
        </div>
        <div className="text-right">
          <p className="text-xs uppercase tracking-[0.18em] text-slate-500">状态</p>
          <p className="mt-1 text-sm font-medium text-white">{formatRunStateLabel(runState)}</p>
        </div>
      </div>

      <div className="mt-4 grid gap-3 md:grid-cols-3">
        <div className="rounded-2xl border border-white/10 bg-black/20 p-4">
          <p className="text-xs uppercase tracking-[0.18em] text-slate-500">证据条目</p>
          <p className="mt-2 text-xl font-medium text-white">{entries.length}</p>
        </div>
        <div className="rounded-2xl border border-white/10 bg-black/20 p-4">
          <p className="text-xs uppercase tracking-[0.18em] text-slate-500">覆盖区块</p>
          <p className="mt-2 text-xl font-medium text-white">{sectionSummary.length}</p>
        </div>
        <div className="rounded-2xl border border-white/10 bg-black/20 p-4">
          <p className="text-xs uppercase tracking-[0.18em] text-slate-500">平均可信度</p>
          <p className="mt-2 text-xl font-medium text-white">{averageConfidence === null ? "--" : `${averageConfidence}%`}</p>
        </div>
      </div>

      <div className="mt-5 space-y-3">
        <div>
          <p className="text-sm font-medium text-white">覆盖分类</p>
          <p className="mt-1 text-xs text-slate-400">
            按分析模块查看证据分布。
          </p>
        </div>

        {sectionSummary.length === 0 ? (
          <div className="rounded-2xl border border-white/10 bg-black/20 p-4 text-sm text-slate-300">
            暂无证据条目。
          </div>
        ) : (
          <div className="flex flex-wrap gap-2">
            {sectionSummary.map((item) => (
              <Badge key={item.section} className="border border-white/10 bg-white/5 text-slate-200" variant="outline">
                {item.section} · {item.count}
              </Badge>
            ))}
          </div>
        )}
      </div>

      <div className="mt-5 space-y-3">
        <div className="flex items-center gap-2">
          <FileSearch className="h-4 w-4 text-blue-200" />
          <div>
            <p className="text-sm font-medium text-white">证据链时间线</p>
            <p className="mt-1 text-xs text-slate-400">
              按时间查看证据与结论的对应关系。
            </p>
          </div>
        </div>

        {entries.length === 0 ? (
          <div className="rounded-2xl border border-white/10 bg-black/20 p-4 text-sm text-slate-300">
            暂无证据条目。
          </div>
        ) : (
          <div className="space-y-3">
            {entries.map((entry, index) => {
              const meta = statusMeta[entry.status ?? "derived"];
              const Icon = meta.icon;

              return (
                <div key={entry.id} className="flex items-start gap-3 rounded-2xl border border-white/10 bg-black/20 p-4">
                  <div className="relative flex h-8 w-8 shrink-0 items-center justify-center rounded-full border border-white/15 bg-white/10 text-xs text-white">
                    {index + 1}
                    {index < entries.length - 1 ? (
                      <span className="absolute left-1/2 top-8 h-4 w-px -translate-x-1/2 bg-white/10" />
                    ) : null}
                  </div>

                  <div className="min-w-0 flex-1 space-y-3">
                    <div className="flex flex-wrap items-center gap-2">
                      <p className="text-sm font-medium text-white">{entry.title}</p>
                      <Badge className={cn("border text-[11px]", meta.badgeClassName)} variant="outline">
                        <Icon className="mr-1 h-3 w-3" />
                        {meta.label}
                      </Badge>
                      <Badge className="border border-white/10 bg-white/5 text-slate-200" variant="outline">
                        {entry.section}
                      </Badge>
                    </div>

                    <p className="text-sm leading-6 text-slate-300">{entry.excerpt}</p>

                    <div className="grid gap-3 md:grid-cols-[1fr_auto]">
                      <div className="space-y-2">
                        <div className="flex flex-wrap gap-3 text-xs text-slate-400">
                          <span>来源：{entry.sourceLabel}</span>
                          <span>定位：{entry.locationLabel}</span>
                        </div>
                        <div className="h-2 overflow-hidden rounded-full bg-white/10">
                          <div
                            className="h-full rounded-full bg-[linear-gradient(90deg,rgba(96,165,250,0.95),rgba(34,197,94,0.9))]"
                            style={{ width: `${Math.max(entry.confidence, 8)}%` }}
                          />
                        </div>
                      </div>

                      <div className="text-left md:text-right">
                        <p className="text-xs uppercase tracking-[0.18em] text-slate-500">可信度</p>
                        <p className="mt-1 text-lg font-medium text-white">{Math.round(entry.confidence)}%</p>
                        {entry.timeLabel ? (
                          <p className="mt-1 inline-flex items-center gap-1 text-xs text-slate-400">
                            <Clock3 className="h-3 w-3" />
                            {entry.timeLabel}
                          </p>
                        ) : null}
                      </div>
                    </div>

                    {entry.tags?.length ? (
                      <div className="flex flex-wrap gap-2">
                        {entry.tags.map((tag) => (
                          <Badge key={`${entry.id}-${tag}`} className="border border-white/10 bg-white/5 text-slate-200" variant="outline">
                            {tag}
                          </Badge>
                        ))}
                      </div>
                    ) : null}
                  </div>
                </div>
              );
            })}
          </div>
        )}
      </div>
    </section>
  );
}
