import { cn } from "@/lib/utils";

export interface ScenarioComparisonMetric {
  id: string;
  label: string;
  values: Array<{
    id: string;
    label: string;
    value: number;
    colorClassName?: string;
  }>;
  formatValue?: (value: number) => string;
}

interface ScenarioComparisonChartProps {
  metrics: ScenarioComparisonMetric[];
  className?: string;
}

export default function ScenarioComparisonChart({
  metrics,
  className,
}: ScenarioComparisonChartProps) {
  return (
    <div className={cn("space-y-5", className)}>
      {metrics.map((metric) => {
        const maxValue = Math.max(...metric.values.map((item) => item.value), 1);

        return (
          <div key={metric.id} className="rounded-2xl border border-white/10 bg-black/20 p-4">
            <p className="text-sm font-medium text-white">{metric.label}</p>
            <div className="mt-4 space-y-3">
              {metric.values.map((item, index) => (
                <div key={`${metric.id}-${item.id}`} className="grid grid-cols-[72px_1fr_auto] items-center gap-3">
                  <span className="text-xs text-slate-300">{item.label}</span>
                  <div className="h-2 overflow-hidden rounded-full bg-white/10">
                    <div
                      className={cn(
                        "h-full rounded-full bg-gradient-to-r",
                        item.colorClassName ??
                          (index === 0
                            ? "from-emerald-300 to-cyan-300"
                            : index === 1
                              ? "from-sky-300 to-blue-400"
                              : "from-rose-300 to-orange-300"),
                      )}
                      style={{ width: `${Math.max((item.value / maxValue) * 100, 8)}%` }}
                    />
                  </div>
                  <span className="text-xs text-slate-200">
                    {metric.formatValue ? metric.formatValue(item.value) : item.value.toFixed(1)}
                  </span>
                </div>
              ))}
            </div>
          </div>
        );
      })}
    </div>
  );
}
