import { Badge } from "@/components/ui/badge";
import { cn } from "@/lib/utils";

export interface TrendChartSeries {
  id: string;
  label: string;
  values: Array<number | null>;
  color: string;
}

interface TrendChartProps {
  categories: string[];
  series: TrendChartSeries[];
  height?: number;
  valueFormatter?: (value: number) => string;
  className?: string;
}

interface PlotPoint {
  x: number;
  y: number;
  value: number;
}

function buildPath(points: PlotPoint[]) {
  if (points.length === 0) {
    return "";
  }

  return points.map((point, index) => `${index === 0 ? "M" : "L"} ${point.x} ${point.y}`).join(" ");
}

export default function TrendChart({
  categories,
  series,
  height = 260,
  valueFormatter = (value) => `${value.toFixed(1)}`,
  className,
}: TrendChartProps) {
  const numericValues = series.flatMap((item) =>
    item.values.filter((value): value is number => typeof value === "number"),
  );
  const rawMin = numericValues.length ? Math.min(...numericValues) : 0;
  const rawMax = numericValues.length ? Math.max(...numericValues) : 100;
  const minValue = rawMin === rawMax ? rawMin - 10 : rawMin;
  const maxValue = rawMin === rawMax ? rawMax + 10 : rawMax;
  const chartWidth = 100;
  const chartHeight = 100;
  const steps = Math.max(categories.length - 1, 1);

  const toY = (value: number) => {
    const normalized = (value - minValue) / Math.max(maxValue - minValue, 1);
    return 88 - normalized * 76;
  };

  const seriesPlots = series.map((item) => {
    const points = item.values.reduce<PlotPoint[]>((collection, value, index) => {
      if (typeof value !== "number") {
        return collection;
      }

      collection.push({
        x: 8 + (index / steps) * 84,
        y: toY(value),
        value,
      });

      return collection;
    }, []);

    return {
      ...item,
      points,
      path: buildPath(points),
    };
  });

  return (
    <div className={cn("space-y-4", className)}>
      <div className="flex flex-wrap gap-2">
        {series.map((item) => (
          <Badge key={item.id} className="border border-white/10 bg-white/5 text-slate-200" variant="outline">
            <span className="mr-2 inline-block h-2.5 w-2.5 rounded-full" style={{ backgroundColor: item.color }} />
            {item.label}
          </Badge>
        ))}
      </div>

      <div className="rounded-[28px] border border-white/10 bg-black/20 p-4">
        <div className="grid gap-4 lg:grid-cols-[auto_1fr]">
          <div className="flex flex-col justify-between text-[11px] text-slate-500">
            {[maxValue, (maxValue + minValue) / 2, minValue].map((value) => (
              <span key={value}>{valueFormatter(value)}</span>
            ))}
          </div>

          <div>
            <svg
              aria-hidden="true"
              className="w-full overflow-visible"
              style={{ height }}
              viewBox={`0 0 ${chartWidth} ${chartHeight}`}
            >
              {[24, 50, 76].map((line) => (
                <line
                  key={line}
                  x1="8"
                  x2="92"
                  y1={line}
                  y2={line}
                  stroke="rgba(255,255,255,0.12)"
                  strokeDasharray="2 3"
                  strokeWidth="0.6"
                />
              ))}

              {seriesPlots.map((item) => (
                <g key={item.id}>
                  <path
                    d={item.path}
                    fill="none"
                    stroke={item.color}
                    strokeLinecap="round"
                    strokeLinejoin="round"
                    strokeWidth="2"
                  />
                  {item.points.map((point) => (
                    <g key={`${item.id}-${point.x}`}>
                      <circle cx={point.x} cy={point.y} fill={item.color} r="1.9" />
                      <circle cx={point.x} cy={point.y} fill="rgba(255,255,255,0.25)" r="3.1" />
                    </g>
                  ))}
                </g>
              ))}
            </svg>

            <div className="mt-3 grid gap-2 text-center text-[11px] text-slate-400" style={{ gridTemplateColumns: `repeat(${categories.length}, minmax(0, 1fr))` }}>
              {categories.map((item) => (
                <span key={item}>{item}</span>
              ))}
            </div>
          </div>
        </div>

        <div className="mt-4 grid gap-3 md:grid-cols-2">
          {seriesPlots.map((item) => {
            const latest = [...item.values].reverse().find((value): value is number => typeof value === "number");

            return (
              <div key={`${item.id}-summary`} className="rounded-2xl border border-white/10 bg-white/5 p-4">
                <p className="text-xs uppercase tracking-[0.18em] text-slate-500">{item.label}</p>
                <p className="mt-2 text-lg font-medium text-white">
                  {typeof latest === "number" ? valueFormatter(latest) : "--"}
                </p>
              </div>
            );
          })}
        </div>
      </div>
    </div>
  );
}
