import { getJson, type QueryParams } from "@/api/apiClient";
import type { ResearchReportListResponse } from "@/types/apiTypes";

export interface ResearchListQuery {
  page?: number;
  page_size?: number;
  report_type?: string;
}

function toResearchListQuery(query?: ResearchListQuery): QueryParams | undefined {
  if (!query) {
    return undefined;
  }

  return {
    page: query.page,
    page_size: query.page_size,
    report_type: query.report_type,
  };
}

export function getResearchReports(companyCode: string, query?: ResearchListQuery) {
  return getJson<ResearchReportListResponse>(`/research/company/${companyCode}`, toResearchListQuery(query));
}
