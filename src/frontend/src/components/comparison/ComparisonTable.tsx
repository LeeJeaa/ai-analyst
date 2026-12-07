import { Badge } from "@/components/ui/badge";
import { cn } from "@/lib/utils";

import type { ComparisonTableCompany, ComparisonTableRow, ComparisonValue } from "./types";

interface ComparisonTableProps {
  companies: ComparisonTableCompany[];
  rows: ComparisonTableRow[];
  className?: string;
}

type CellTone = "positive" | "negative" | "neutral" | "missing";

function defaultFormatValue(value: ComparisonValue, unit?: string) {
  if (typeof value !== "number" || !Number.isFinite(value)) {
    return "--";
  }

  const display = Number.isInteger(value) ? `${Math.round(value)}` : value.toFixed(1);
  return unit ? `${display}${unit}` : display;
}

function getBestValue(values: ComparisonValue[], better: "higher" | "lower") {
  const numericValues = values.filter((value): value is number => typeof value === "number" && Number.isFinite(value));
  if (numericValues.length === 0) {
    return null;
  }

  return better === "lower" ? Math.min(...numericValues) : Math.max(...numericValues);
}

function getCellTone(
  value: ComparisonValue,
  better: "higher" | "lower",
  baseline?: ComparisonValue,
  peerValues?: ComparisonValue[],
): CellTone {
  if (typeof value !== "number" || !Number.isFinite(value)) {
    return "missing";
  }

  if (typeof baseline === "number" && Number.isFinite(baseline)) {
    const diff = value - baseline;
    const threshold = Math.max(Math.abs(baseline) * 0.02, 0.1);

    if (Math.abs(diff) <= threshold) {
      return "neutral";
    }

    return better === "lower" ? (value < baseline ? "positive" : "negative") : value > baseline ? "positive" : "negative";
  }

  const bestValue = getBestValue(peerValues ?? [], better);
  if (bestValue === null) {
    return "neutral";
  }

  if (Math.abs(value - bestValue) <= 0.0001) {
    return "positive";
  }

  return "neutral";
}

const toneMeta: Record<
  CellTone,
  {
    cellClassName: string;
    badgeClassName: string;
    label: string;
  }
> = {
  positive: {
    cellClassName: "border-emerald-300/20 bg-emerald-400/10 text-emerald-50",
    badgeClassName: "border-emerald-300/20 bg-emerald-400/10 text-emerald-100",
    label: "相对领先",
  },
  negative: {
    cellClassName: "border-rose-300/20 bg-rose-400/10 text-rose-50",
    badgeClassName: "border-rose-300/20 bg-rose-400/10 text-rose-100",
    label: "相对承压",
  },
  neutral: {
    cellClassName: "border-white/10 bg-white/5 text-slate-100",
    badgeClassName: "border-white/10 bg-white/5 text-slate-300",
    label: "接近均值",
  },
  missing: {
    cellClassName: "border-dashed border-white/10 bg-black/20 text-slate-400",
    badgeClassName: "border-white/10 bg-black/20 text-slate-400",
    label: "缺少数据",
  },
};

export default function ComparisonTable({ companies, rows, className }: ComparisonTableProps) {
  return (
    <div className={cn("overflow-hidden rounded-[28px] border border-white/15 bg-white/8 backdrop-blur-xl", className)}>
      <div className="overflow-x-auto">
        <table className="min-w-full border-collapse">
          <thead>
            <tr className="border-b border-white/10 bg-black/20 text-left text-xs uppercase tracking-[0.18em] text-slate-500">
              <th className="px-5 py-4 font-medium">指标</th>
              {companies.map((company) => (
                <th key={company.id} className="px-5 py-4 font-medium">
                  {company.label}
                </th>
              ))}
              <th className="px-5 py-4 font-medium">可比均值</th>
            </tr>
          </thead>
          <tbody>
            {rows.map((row) => {
              const peerValues = companies.map((company) => row.values[company.id]);
              const formatValue = row.formatValue ?? ((value: ComparisonValue) => defaultFormatValue(value, row.unit));

              return (
                <tr key={row.id} className="border-b border-white/10 last:border-b-0">
                  <td className="px-5 py-4 align-top">
                    <div className="space-y-2">
                      <p className="text-sm font-medium text-white">{row.label}</p>
                      {row.description ? <p className="text-xs leading-5 text-slate-400">{row.description}</p> : null}
                    </div>
                  </td>

                  {companies.map((company) => {
                    const value = row.values[company.id];
                    const tone = getCellTone(value, row.better ?? "higher", row.industryAverage, peerValues);
                    const meta = toneMeta[tone];

                    return (
                      <td key={`${row.id}-${company.id}`} className="px-5 py-4 align-top">
                        <div className={cn("rounded-2xl border p-4", meta.cellClassName)}>
                          <div className="flex items-center justify-between gap-3">
                            <p className="text-base font-medium">{formatValue(value)}</p>
                            <Badge className={cn("border", meta.badgeClassName)} variant="outline">
                              {meta.label}
                            </Badge>
                          </div>
                        </div>
                      </td>
                    );
                  })}

                  <td className="px-5 py-4 align-top">
                    <div className="rounded-2xl border border-white/10 bg-black/20 p-4">
                      <p className="text-base font-medium text-white">{formatValue(row.industryAverage)}</p>
                    </div>
                  </td>
                </tr>
              );
            })}
          </tbody>
        </table>
      </div>
    </div>
  );
}
