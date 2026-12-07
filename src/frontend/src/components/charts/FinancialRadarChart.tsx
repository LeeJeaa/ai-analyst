import { Badge } from "@/components/ui/badge";
import { cn } from "@/lib/utils";

export interface FinancialRadarCategory {
  id: string;
  label: string;
  maxValue?: number;
}

export interface FinancialRadarSeries {
  id: string;
  label: string;
  color: string;
  values: Array<number | null>;
}

interface FinancialRadarChartProps {
  categories: FinancialRadarCategory[];
  series: FinancialRadarSeries[];
  className?: string;
}

function polarToPoint(angle: number, radius: number) {
  const x = 50 + Math.cos(angle) * radius;
  const y = 50 + Math.sin(angle) * radius;
  return { x, y };
}

function buildPolygon(points: Array<{ x: number; y: number }>) {
  return points.map((point) => `${point.x},${point.y}`).join(" ");
}

export default function FinancialRadarChart({ categories, series, className }: FinancialRadarChartProps) {
  const numericValues = series.flatMap((item) => item.values.filter((value): value is number => typeof value === "number"));
  const fallbackMax = Math.max(...numericValues, 100);

  const labelPoints = categories.map((category, index) => {
    const angle = -Math.PI / 2 + (index / Math.max(categories.length, 1)) * Math.PI * 2;
    const point = polarToPoint(angle, 42);
    return {
      ...category,
      point,
    };
  });

  const polygons = series.map((item) => {
    const points = categories.map((category, index) => {
      const angle = -Math.PI / 2 + (index / Math.max(categories.length, 1)) * Math.PI * 2;
      const rawValue = item.values[index];
      const maxValue = category.maxValue ?? fallbackMax;
      const normalized = typeof rawValue === "number" ? Math.min(Math.max(rawValue / Math.max(maxValue, 1), 0), 1) : 0;
      return polarToPoint(angle, normalized * 30);
    });

    return {
      ...item,
      points,
      polygon: buildPolygon(points),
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
        <svg aria-hidden="true" className="w-full overflow-visible" viewBox="0 0 100 100">
          {[0.25, 0.5, 0.75, 1].map((ratio) => {
            const ringPoints = categories.map((_, index) => {
              const angle = -Math.PI / 2 + (index / Math.max(categories.length, 1)) * Math.PI * 2;
              return polarToPoint(angle, ratio * 30);
            });

            return (
              <polygon
                key={ratio}
                points={buildPolygon(ringPoints)}
                fill="none"
                stroke="rgba(255,255,255,0.10)"
                strokeWidth="0.6"
              />
            );
          })}

          {labelPoints.map((item) => (
            <line
              key={`${item.id}-axis`}
              x1="50"
              x2={item.point.x}
              y1="50"
              y2={item.point.y}
              stroke="rgba(255,255,255,0.12)"
              strokeWidth="0.6"
            />
          ))}

          {polygons.map((item) => (
            <g key={item.id}>
              <polygon fill={item.color} fillOpacity="0.16" points={item.polygon} stroke={item.color} strokeWidth="1.4" />
              {item.points.map((point, index) => (
                <circle key={`${item.id}-${categories[index]?.id ?? index}`} cx={point.x} cy={point.y} fill={item.color} r="1.6" />
              ))}
            </g>
          ))}

          {labelPoints.map((item) => (
            <text
              key={item.id}
              fill="rgba(226,232,240,0.9)"
              fontSize="3.2"
              textAnchor={item.point.x < 42 ? "end" : item.point.x > 58 ? "start" : "middle"}
              x={item.point.x}
              y={item.point.y}
            >
              {item.label}
            </text>
          ))}
        </svg>
      </div>
    </div>
  );
}
