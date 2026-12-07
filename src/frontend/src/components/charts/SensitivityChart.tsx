import { cn } from "@/lib/utils";

export interface SensitivityChartItem {
  id: string;
  label: string;
  positive: number;
  negative: number;
}

interface SensitivityChartProps {
  items: SensitivityChartItem[];
  className?: string;
}

export default function SensitivityChart({
  items,
  className,
}: SensitivityChartProps) {
  const maxFactor = Math.max(...items.flatMap((item) => [item.positive, item.negative]), 1);

  return (
    <div className={cn("space-y-3", className)}>
      {items.map((item) => (
        <div key={item.id} className="rounded-2xl border border-white/10 bg-black/20 p-4">
          <div className="flex items-center justify-between gap-3">
            <p className="text-sm font-medium text-white">{item.label}</p>
            <div className="flex items-center gap-3 text-xs text-slate-300">
              <span>+{item.positive}%</span>
              <span>-{item.negative}%</span>
            </div>
          </div>

          <div className="mt-4 grid grid-cols-[1fr_16px_1fr] items-center gap-2">
            <div className="flex justify-end">
              <div
                className="h-2 rounded-full bg-gradient-to-l from-rose-300 to-orange-300"
                style={{ width: `${Math.max((item.negative / maxFactor) * 100, 8)}%` }}
              />
            </div>
            <div className="h-4 w-px justify-self-center bg-white/20" />
            <div>
              <div
                className="h-2 rounded-full bg-gradient-to-r from-emerald-300 to-cyan-300"
                style={{ width: `${Math.max((item.positive / maxFactor) * 100, 8)}%` }}
              />
            </div>
          </div>
        </div>
      ))}
    </div>
  );
}
