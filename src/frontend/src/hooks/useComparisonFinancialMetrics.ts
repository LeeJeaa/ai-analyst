import { useEffect, useMemo, useState } from "react";

import { getFinancialComparison, getFinancialHistory, getLatestFinancialMetrics } from "@/api/financialApi";
import type {
  FinancialCompareResponse,
  FinancialHistoryItem,
  LatestFinancialMetricsResponse,
} from "@/types/apiTypes";

export interface RealFinancialMetrics {
  revenue_growth?: number;
  gross_margin?: number;
  roe?: number;
  debt_ratio?: number;
}

export interface FinancialMetricState {
  metrics: RealFinancialMetrics;
  source: "real" | "partial" | "fallback";
  sourceDetail: string | null;
  degradationStatus: "normal" | "degraded" | null;
  error: string | null;
}

type LatestComparableMetricId = "gross_margin" | "roe" | "debt_ratio";

function readMetricNumber(value: unknown) {
  if (typeof value === "number" && Number.isFinite(value)) {
    return value;
  }

  if (typeof value === "string" && value.trim()) {
    const numeric = Number(value.trim());
    return Number.isFinite(numeric) ? numeric : undefined;
  }

  return undefined;
}

function normalizePercent(value?: number | null) {
  if (typeof value !== "number" || !Number.isFinite(value)) {
    return undefined;
  }

  return Math.abs(value) <= 1.5 ? value * 100 : value;
}

function toPeriodOrder(value?: string | number) {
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

  if (typeof item.report_date === "string" && item.report_date.trim()) {
    const parsed = Date.parse(item.report_date);
    if (Number.isFinite(parsed)) {
      return parsed;
    }
  }

  if (typeof item.date === "string" && item.date.trim()) {
    const parsed = Date.parse(item.date);
    if (Number.isFinite(parsed)) {
      return parsed;
    }
  }

  return 0;
}

function toComparablePeriodKey(value?: string | number) {
  const order = toPeriodOrder(value);
  if (order === 4) return "annual";
  if (order === 3) return "q3";
  if (order === 2) return "h1";
  if (order === 1) return "q1";
  return "unknown";
}

function sortHistoryRows(history: FinancialHistoryItem[]) {
  return [...history].sort((left, right) => toDateRank(right) - toDateRank(left));
}

function getLatestHistoryRow(history: FinancialHistoryItem[]) {
  const sorted = sortHistoryRows(history);
  const latestAnnual = sorted.find((item) => toComparablePeriodKey(item.report_period) === "annual");
  return latestAnnual ?? sorted[0] ?? null;
}

function readHistoryMetric(history: FinancialHistoryItem[], field: keyof FinancialHistoryItem) {
  const latestRow = getLatestHistoryRow(history);
  return latestRow ? readMetricNumber(latestRow[field]) : undefined;
}

function computeRevenueGrowth(history: FinancialHistoryItem[]) {
  const sorted = [...history]
    .filter((item) => {
      const revenue = readMetricNumber(item.revenue);
      return typeof revenue === "number" && revenue > 0;
    })
    .sort((left, right) => toDateRank(right) - toDateRank(left));

  const calculate = (rows: FinancialHistoryItem[]) => {
    const latest = readMetricNumber(rows[0]?.revenue);
    const previous = readMetricNumber(rows[1]?.revenue);

    if (typeof latest !== "number" || typeof previous !== "number" || previous <= 0) {
      return undefined;
    }

    const growth = ((latest - previous) / previous) * 100;
    return Math.abs(growth) > 300 ? undefined : growth;
  };

  const groups = new Map<string, FinancialHistoryItem[]>();
  sorted.forEach((item) => {
    const key = toComparablePeriodKey(item.report_period);
    if (key === "unknown") {
      return;
    }
    groups.set(key, [...(groups.get(key) ?? []), item]);
  });

  const annualRows = groups.get("annual");
  if (annualRows && annualRows.length >= 2) {
    return calculate(annualRows);
  }

  const latestPeriodKey = sorted[0] ? toComparablePeriodKey(sorted[0].report_period) : "unknown";
  const latestPeriodRows = groups.get(latestPeriodKey);
  if (latestPeriodRows && latestPeriodRows.length >= 2) {
    return calculate(latestPeriodRows);
  }

  const comparableGroups = [...groups.values()]
    .filter((rows) => rows.length >= 2)
    .sort((left, right) => toDateRank(right[0]) - toDateRank(left[0]));
  if (comparableGroups.length > 0) {
    return calculate(comparableGroups[0]);
  }

  return undefined;
}

function getComparisonYearPair(history: FinancialHistoryItem[]) {
  const annualRows = [...history]
    .filter((item) => toComparablePeriodKey(item.report_period) === "annual")
    .sort((left, right) => toDateRank(right) - toDateRank(left));

  const years = annualRows
    .map((item) => item.report_year)
    .filter((year): year is number => typeof year === "number" && Number.isFinite(year));

  const uniqueYears = [...new Set(years)];
  if (uniqueYears.length < 2) {
    return null;
  }

  return {
    compareYear: uniqueYears[0],
    baseYear: uniqueYears[1],
  };
}

function extractRevenueGrowthFromComparison(response?: FinancialCompareResponse | null) {
  const item = response?.comparisons?.find((comparison) => comparison.metric === "revenue");
  const changePercent = readMetricNumber(item?.change_percent);
  if (typeof changePercent !== "number") {
    return undefined;
  }

  const normalized = Math.abs(changePercent) <= 3 ? changePercent * 100 : changePercent;
  return Math.abs(normalized) > 300 ? undefined : normalized;
}

function extractLatestMetricFromComparison(
  response: FinancialCompareResponse | null | undefined,
  metric: LatestComparableMetricId,
) {
  const item = response?.comparisons?.find((comparison) => comparison.metric === metric);
  return normalizePercent(readMetricNumber(item?.compare_value));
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

function isFallbackMetricsResponse(latest?: LatestFinancialMetricsResponse) {
  if (!latest) {
    return false;
  }

  if (latest.fallback_used || latest.degradation_status === "degraded") {
    return true;
  }

  const sourceText = [latest.data_source, latest.source_file, latest.parser_version].join(" ").toLowerCase();
  return ["fallback", "local", "mock", "output"].some((token) => sourceText.includes(token));
}

function summarizeSource(metrics: RealFinancialMetrics, usedFallbackData: boolean) {
  const availableCount = Object.values(metrics).filter((value) => typeof value === "number" && Number.isFinite(value)).length;

  if (usedFallbackData) {
    return "fallback" as const;
  }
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

function getHistoryWindow() {
  const currentYear = new Date().getFullYear();
  return {
    start_date: `${currentYear - 6}-01-01`,
    end_date: `${currentYear + 1}-12-31`,
  };
}

export function useComparisonFinancialMetrics(companyCodes: string[]) {
  const [state, setState] = useState<Record<string, FinancialMetricState>>({});

  const requestKey = companyCodes
    .filter((code): code is string => typeof code === "string" && Boolean(code.trim()))
    .map((code) => code.trim().toUpperCase())
    .join("|");
  const uniqueCodes = useMemo(() => (requestKey ? [...new Set(requestKey.split("|"))] : []), [requestKey]);

  useEffect(() => {
    if (uniqueCodes.length === 0) {
      return undefined;
    }

    let active = true;

    void Promise.all(
      uniqueCodes.map(async (companyCode) => {
        const historyWindow = getHistoryWindow();
        const [historyResult, latestResult] = await Promise.allSettled([
          getFinancialHistory(companyCode, {
            metrics: ["revenue", "gross_margin", "roe", "debt_ratio"],
            ...historyWindow,
          }),
          getLatestFinancialMetrics(companyCode),
        ]);

        const metrics: RealFinancialMetrics = {};
        const errors: string[] = [];
        let comparisonResponse: FinancialCompareResponse | null = null;
        let usedFallbackData = false;

        if (historyResult.status === "fulfilled") {
          const comparisonYears = getComparisonYearPair(historyResult.value.data);
          if (comparisonYears) {
            try {
              const comparison = await getFinancialComparison(companyCode, {
                metrics: ["revenue", "gross_margin", "roe", "debt_ratio"],
                base_period: String(comparisonYears.baseYear),
                compare_period: String(comparisonYears.compareYear),
              });
              comparisonResponse = comparison;
              metrics.revenue_growth = extractRevenueGrowthFromComparison(comparison);
              metrics.gross_margin = extractLatestMetricFromComparison(comparison, "gross_margin");
              metrics.roe = extractLatestMetricFromComparison(comparison, "roe");
              metrics.debt_ratio = extractLatestMetricFromComparison(comparison, "debt_ratio");
            } catch (error) {
              errors.push(getErrorMessage(error, "营收同比接口不可用。"));
            }
          }

          if (metrics.revenue_growth === undefined) {
            metrics.revenue_growth = computeRevenueGrowth(historyResult.value.data);
          }
          if (metrics.gross_margin === undefined) {
            metrics.gross_margin = normalizePercent(readHistoryMetric(historyResult.value.data, "gross_margin"));
          }
          if (metrics.roe === undefined) {
            metrics.roe = normalizePercent(readHistoryMetric(historyResult.value.data, "roe"));
          }
          if (metrics.debt_ratio === undefined) {
            metrics.debt_ratio = normalizePercent(readHistoryMetric(historyResult.value.data, "debt_ratio"));
          }
          if (metrics.revenue_growth === undefined) {
            errors.push("历史营收数据不足，无法计算营收增速。");
          }
        } else {
          errors.push(getErrorMessage(historyResult.reason, "财务历史接口不可用。"));
        }

        if (latestResult.status === "fulfilled") {
          const latestIsFallback = isFallbackMetricsResponse(latestResult.value);
          if (metrics.gross_margin === undefined) {
            metrics.gross_margin = readGrossMargin(latestResult.value);
            if (metrics.gross_margin !== undefined && latestIsFallback) {
              usedFallbackData = true;
            }
          }
          if (metrics.roe === undefined) {
            metrics.roe = normalizePercent(latestResult.value.roe);
            if (metrics.roe !== undefined && latestIsFallback) {
              usedFallbackData = true;
            }
          }
          if (metrics.debt_ratio === undefined) {
            metrics.debt_ratio = normalizePercent(latestResult.value.debt_ratio);
            if (metrics.debt_ratio !== undefined && latestIsFallback) {
              usedFallbackData = true;
            }
          }

          if (metrics.gross_margin === undefined) {
            errors.push("毛利率暂不可用。");
          }
          if (metrics.roe === undefined) {
            errors.push("ROE 暂不可用。");
          }
          if (metrics.debt_ratio === undefined) {
            errors.push("资产负债率暂不可用。");
          }
        } else {
          errors.push(getErrorMessage(latestResult.reason, "最新财务接口不可用。"));
        }

        return [
          companyCode,
          {
            metrics,
            source:
              historyResult.status === "fulfilled" || latestResult.status === "fulfilled"
                ? summarizeSource(metrics, usedFallbackData)
                : "fallback",
            sourceDetail:
              comparisonResponse?.summary?.compare_label ??
              (latestResult.status === "fulfilled"
                ? latestResult.value.report_date ??
                  latestResult.value.data_source ??
                  latestResult.value.source_file ??
                  latestResult.value.parser_version ??
                  null
                : null),
            degradationStatus:
              latestResult.status === "fulfilled"
                ? latestResult.value.degradation_status === "degraded"
                  ? "degraded"
                  : latestResult.value.degradation_status === "normal"
                    ? "normal"
                    : isFallbackMetricsResponse(latestResult.value)
                      ? "degraded"
                      : "normal"
                : null,
            error: errors.length > 0 ? errors.join("；") : null,
          } satisfies FinancialMetricState,
        ] as const;
      }),
    ).then((entries) => {
      if (!active) return;
      setState((current) => ({ ...current, ...Object.fromEntries(entries) }));
    });

    return () => {
      active = false;
    };
  }, [requestKey, uniqueCodes]);

  return state;
}
