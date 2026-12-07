import { Badge } from "@/components/ui/badge";
import { cn } from "@/lib/utils";

export interface FinancialComparisonMetric {
  id: string;
  label: string;
  unit?: string;
  better?: "higher" | "lower";
  description?: string;
  values: Array<{ label: string; value: number; colorClassName?: string }>;
  formatValue?: (value: number) => string;
}

interface FinancialComparisonChartProps {
  metrics: FinancialComparisonMetric[];
  className?: string;
}

function defaultFormatValue(value: number, unit?: string) {
  const display = Number.isInteger(value) ? `${Math.round(value)}` : value.toFixed(1);
  return unit ? `${display}${unit}` : display;
}

export default function FinancialComparisonChart({
  metrics,
  className,
}: FinancialComparisonChartProps) {
  return (
    <div className={cn("space-y-4", className)}>
      {metrics.map((metric) => {
        const [seriesA, seriesB] = metric.values;
        if (!seriesA || !seriesB) {
          return null;
        }
        const maxValue = Math.max(seriesA.value, seriesB.value, 1);
        const diff = Math.abs(seriesA.value - seriesB.value);
        const winner =
          seriesA.value === seriesB.value
            ? "tie"
            : metric.better === "lower"
              ? seriesA.value < seriesB.value
                ? seriesA.label
                : seriesB.label
              : seriesA.value > seriesB.value
                ? seriesA.label
                : seriesB.label;
        const formatValue = metric.formatValue ?? ((value: number) => defaultFormatValue(value, metric.unit));

        return (
          <div key={metric.id} className="rounded-2xl border border-white/10 bg-black/20 p-4">
            <div className="flex items-center justify-between gap-3">
              <div>
                <p className="text-sm font-medium text-white">{metric.label}</p>
                <p className="mt-1 text-xs text-slate-400">
                  {metric.description ??
                    `${metric.better === "lower" ? "数值越低越优" : "数值越高越优"}，当前差值 ${diff.toFixed(1)}${metric.unit ?? ""}`}
                </p>
              </div>
              <Badge className="border border-white/10 bg-white/5 text-slate-100" variant="outline">
                {winner === "tie" ? "持平" : `${winner} 领先`}
              </Badge>
            </div>

            <div className="mt-4 space-y-3">
              {[seriesA, seriesB].map((item, index) => (
                <div key={`${metric.id}-${item.label}`} className="grid grid-cols-[72px_1fr_auto] items-center gap-3">
                  <span className="text-xs text-slate-300">{item.label}</span>
                  <div className="h-2 overflow-hidden rounded-full bg-white/10">
                    <div
                      className={cn(
                        "h-full rounded-full bg-gradient-to-r",
                        item.colorClassName ??
                          (index === 0 ? "from-sky-300 to-blue-400" : "from-emerald-300 to-cyan-300"),
                      )}
                      style={{ width: `${Math.max((item.value / maxValue) * 100, 8)}%` }}
                    />
                  </div>
                  <span className="text-xs text-slate-100">{formatValue(item.value)}</span>
                </div>
              ))}
            </div>
          </div>
        );
      })}
    </div>
  );
}
