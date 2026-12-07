import { cn } from "@/lib/utils";

export type AnalysisProgressStatus = "pending" | "running" | "completed" | "failed" | "disabled";

export interface AnalysisProgressStep {
  key: string;
  label: string;
  description: string;
  status: AnalysisProgressStatus;
}

interface AnalysisProgressProps {
  steps: AnalysisProgressStep[];
  className?: string;
}

const statusMeta: Record<
  AnalysisProgressStatus,
  {
    badge: string;
    dotClassName: string;
    badgeClassName: string;
    cardClassName: string;
  }
> = {
  pending: {
    badge: "等待中",
    dotClassName: "bg-slate-500",
    badgeClassName: "border-white/10 bg-black/20 text-slate-300",
    cardClassName: "border-white/10 bg-black/20",
  },
  running: {
    badge: "进行中",
    dotClassName: "animate-pulse bg-sky-300",
    badgeClassName: "border-sky-300/25 bg-sky-400/15 text-sky-100",
    cardClassName: "border-sky-300/20 bg-sky-400/10",
  },
  completed: {
    badge: "已完成",
    dotClassName: "bg-emerald-300",
    badgeClassName: "border-emerald-300/25 bg-emerald-400/15 text-emerald-100",
    cardClassName: "border-emerald-300/15 bg-emerald-400/10",
  },
  failed: {
    badge: "失败",
    dotClassName: "bg-rose-300",
    badgeClassName: "border-rose-300/25 bg-rose-400/15 text-rose-100",
    cardClassName: "border-rose-300/15 bg-rose-400/10",
  },
  disabled: {
    badge: "已关闭",
    dotClassName: "bg-slate-700",
    badgeClassName: "border-white/10 bg-black/20 text-slate-500",
    cardClassName: "border-white/5 bg-black/10 opacity-70",
  },
};

export default function AnalysisProgress({ steps, className }: AnalysisProgressProps) {
  const activeSteps = steps.filter((step) => step.status !== "disabled");
  const completedSteps = activeSteps.filter((step) => step.status === "completed").length;

  return (
    <section className={cn("rounded-[28px] border border-white/15 bg-white/8 p-5 backdrop-blur-2xl", className)}>
      <div className="flex items-end justify-between gap-3">
        <div>
          <p className="text-sm text-slate-300">分析进度</p>
          <p className="mt-1 text-lg font-medium text-white">任务执行状态</p>
        </div>
        <p className="rounded-full border border-white/10 bg-black/20 px-3 py-1 text-xs text-slate-300">
          已完成 {completedSteps}/{activeSteps.length}
        </p>
      </div>

      <div className="mt-4 space-y-3">
        {steps.map((step) => {
          const meta = statusMeta[step.status];

          return (
            <div
              key={step.key}
              className={cn("rounded-2xl border p-4 transition", meta.cardClassName)}
            >
              <div className="flex items-start justify-between gap-3">
                <div className="flex items-start gap-3">
                  <span className={cn("mt-1 h-2.5 w-2.5 shrink-0 rounded-full", meta.dotClassName)} />
                  <div>
                    <p className="text-sm font-medium text-white">{step.label}</p>
                    <p className="mt-1 text-xs leading-5 text-slate-300">{step.description}</p>
                  </div>
                </div>
                <span className={cn("rounded-full border px-2.5 py-1 text-[11px]", meta.badgeClassName)}>{meta.badge}</span>
              </div>
            </div>
          );
        })}
      </div>
    </section>
  );
}
