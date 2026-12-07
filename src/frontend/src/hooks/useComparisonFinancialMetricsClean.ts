import { useEffect, useMemo, useState } from "react";

import { getFinancialHistory, getLatestFinancialMetrics } from "@/api/financialApi";
import type { FinancialHistoryItem, LatestFinancialMetricsResponse } from "@/types/apiTypes";

export interface RealFinancialMetrics {
  revenue_growth?: number;
  gross_margin?: number;
  roe?: number;
  debt_ratio?: number;
}

export interface FinancialMetricState {
  metrics: RealFinancialMetrics;
  source: "real" | "partial" | "fallback";
  error: string | null;
}

function normalizePercent(value?: number | null) {
  if (typeof value !== "number" || !Number.isFinite(value)) {
    return undefined;
  }

  return Math.abs(value) <= 1.5 ? value * 100 : value;
}

function toPeriodOrder(value?: string | number) {
  if (typeof value === "number" && Number.isFinite(value)) {
    return value;
  }

  switch (String(value ?? "").trim()) {
    case "年报":
    case "Q4":
    case "4":
      return 4;
    case "三季报":
    case "Q3":
    case "3":
      return 3;
    case "半年报":
    case "中报":
    case "H1":
    case "Q2":
    case "2":
      return 2;
    case "一季报":
    case "Q1":
    case "1":
      return 1;
    default:
      return 0;
  }
}

function toDateRank(item: FinancialHistoryItem) {
  if (typeof item.report_year === "number" && Number.isFinite(item.report_year)) {
    return item.report_year * 10 + toPeriodOrder(item.report_period);
  }

  if (typeof item.date === "string" && item.date.trim()) {
    const parsed = Date.parse(item.date);
    if (Number.isFinite(parsed)) {
      return parsed;
    }
  }

  return 0;
}

function computeRevenueGrowth(history: FinancialHistoryItem[]) {
  const sorted = [...history]
    .filter((item) => typeof item.revenue === "number" && Number.isFinite(item.revenue) && item.revenue > 0)
    .sort((left, right) => toDateRank(right) - toDateRank(left));

  const latest = sorted[0]?.revenue;
  const previous = sorted[1]?.revenue;

  if (typeof latest !== "number" || typeof previous !== "number" || previous <= 0) {
    return undefined;
  }

  return ((latest - previous) / previous) * 100;
}

function readGrossMargin(latest: LatestFinancialMetricsResponse) {
  const direct = normalizePercent(latest.gross_margin);
  if (typeof direct === "number") {
    return direct;
  }

  if (
    typeof latest.gross_profit === "number" &&
    Number.isFinite(latest.gross_profit) &&
    typeof latest.revenue === "number" &&
    Number.isFinite(latest.revenue) &&
    latest.revenue > 0
  ) {
    return (latest.gross_profit / latest.revenue) * 100;
  }

  return undefined;
}

function summarizeSource(metrics: RealFinancialMetrics) {
  const availableCount = Object.values(metrics).filter((value) => typeof value === "number" && Number.isFinite(value)).length;

  if (availableCount === 4) {
    return "real" as const;
  }

  if (availableCount > 0) {
    return "partial" as const;
  }

  return "fallback" as const;
}

function getErrorMessage(error: unknown, fallback: string) {
  return error instanceof Error && error.message ? error.message : fallback;
}

export function useComparisonFinancialMetrics(companyCodes: string[]) {
  const [state, setState] = useState<Record<string, FinancialMetricState>>({});

  const requestKey = companyCodes
    .filter((code): code is string => typeof code === "string" && Boolean(code.trim()))
    .map((code) => code.trim().toUpperCase())
    .join("|");
  const uniqueCodes = useMemo(
    () => (requestKey ? [...new Set(requestKey.split("|"))] : []),
    [requestKey],
  );

  useEffect(() => {
    if (uniqueCodes.length === 0) {
      return undefined;
    }

    let active = true;

    void Promise.all(
      uniqueCodes.map(async (companyCode) => {
        const [historyResult, latestResult] = await Promise.allSettled([
          getFinancialHistory(companyCode, { metrics: ["revenue"] }),
          getLatestFinancialMetrics(companyCode),
        ]);

        const metrics: RealFinancialMetrics = {};
        const errors: string[] = [];

        if (historyResult.status === "fulfilled") {
          metrics.revenue_growth = computeRevenueGrowth(historyResult.value.data);
          if (metrics.revenue_growth === undefined) {
            errors.push("历史营收数据不足，无法计算营收增长。");
          }
        } else {
          errors.push(getErrorMessage(historyResult.reason, "财务历史接口不可用。"));
        }

        if (latestResult.status === "fulfilled") {
          metrics.gross_margin = readGrossMargin(latestResult.value);
          metrics.roe = normalizePercent(latestResult.value.roe);
          metrics.debt_ratio = normalizePercent(latestResult.value.debt_ratio);

          if (metrics.gross_margin === undefined) {
            errors.push("毛利率暂不可用。");
          }
          if (metrics.roe === undefined) {
            errors.push("ROE 暂不可用。");
          }
          if (metrics.debt_ratio === undefined) {
            errors.push("负债率暂不可用。");
          }
        } else {
          errors.push(getErrorMessage(latestResult.reason, "最新财务接口不可用。"));
        }

        return [
          companyCode,
          {
            metrics,
            source: summarizeSource(metrics),
            error: errors.length > 0 ? errors.join("；") : null,
          } satisfies FinancialMetricState,
        ] as const;
      }),
    ).then((entries) => {
      if (!active) return;

      setState((current) => ({
        ...current,
        ...Object.fromEntries(entries),
      }));
    });

    return () => {
      active = false;
    };
  }, [requestKey, uniqueCodes]);

  return state;
}
