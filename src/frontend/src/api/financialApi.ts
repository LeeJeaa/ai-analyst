import { getJson, type QueryParams } from "@/api/apiClient";
import type {
  FinancialCompareQuery,
  FinancialCompareResponse,
  FinancialHistoryQuery,
  FinancialHistoryResponse,
  LatestFinancialMetricsResponse,
} from "@/types/apiTypes";

function toFinancialHistoryQuery(query?: FinancialHistoryQuery): QueryParams | undefined {
  if (!query) {
    return undefined;
  }

  return {
    metrics: query.metrics?.join(","),
    start_date: query.start_date,
    end_date: query.end_date,
  };
}

export function getFinancialHistory(companyCode: string, query?: FinancialHistoryQuery) {
  return getJson<FinancialHistoryResponse>(`/financial/query/${companyCode}`, toFinancialHistoryQuery(query));
}

export function getFinancialComparison(companyCode: string, query: FinancialCompareQuery) {
  return getJson<FinancialCompareResponse>(`/financial/compare/${companyCode}`, {
    metrics: query.metrics?.join(","),
    base_period: query.base_period,
    compare_period: query.compare_period,
  });
}

export function getLatestFinancialMetrics(companyCode: string) {
  return getJson<LatestFinancialMetricsResponse>(`/financial/latest/${companyCode}`);
}
