import { cn } from "@/lib/utils";

export type AgentTraceTone = "neutral" | "success" | "warning" | "error";

export interface AgentTraceEntry {
  id: string;
  timeLabel: string;
  agentLabel: string;
  title: string;
  message: string;
  tone?: AgentTraceTone;
}

interface AgentTraceLogProps {
  entries: AgentTraceEntry[];
  className?: string;
}

const toneMeta: Record<
  AgentTraceTone,
  {
    badgeClassName: string;
    borderClassName: string;
  }
> = {
  neutral: {
    badgeClassName: "border-white/10 bg-black/20 text-slate-300",
    borderClassName: "border-white/10",
  },
  success: {
    badgeClassName: "border-emerald-300/25 bg-emerald-400/15 text-emerald-100",
    borderClassName: "border-emerald-300/15",
  },
  warning: {
    badgeClassName: "border-amber-300/25 bg-amber-400/15 text-amber-100",
    borderClassName: "border-amber-300/15",
  },
  error: {
    badgeClassName: "border-rose-300/25 bg-rose-400/15 text-rose-100",
    borderClassName: "border-rose-300/15",
  },
};

export default function AgentTraceLog({ entries, className }: AgentTraceLogProps) {
  return (
    <section className={cn("rounded-[28px] border border-white/15 bg-white/8 p-5 backdrop-blur-2xl", className)}>
      <div>
        <p className="text-sm text-slate-300">Agent 日志</p>
        <p className="mt-1 text-lg font-medium text-white">过程展示与状态说明</p>
      </div>

      <div className="mt-4 max-h-[340px] space-y-3 overflow-auto pr-1">
        {entries.map((entry) => {
          const tone = toneMeta[entry.tone ?? "neutral"];

          return (
            <div
              key={entry.id}
              className={cn("rounded-2xl border bg-black/20 p-4", tone.borderClassName)}
            >
              <div className="flex items-center justify-between gap-3">
                <p className="text-sm font-medium text-white">{entry.title}</p>
                <span className={cn("rounded-full border px-2.5 py-1 text-[11px]", tone.badgeClassName)}>{entry.timeLabel}</span>
              </div>
              <p className="mt-2 text-xs uppercase tracking-[0.18em] text-slate-500">{entry.agentLabel}</p>
              <p className="mt-2 text-sm leading-6 text-slate-300">{entry.message}</p>
            </div>
          );
        })}
      </div>
    </section>
  );
}
