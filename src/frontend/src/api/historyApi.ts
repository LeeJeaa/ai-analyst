import { deleteJson, getJson, postJson, type QueryParams } from "@/api/apiClient";
import type {
  HistoryDetailResponse,
  HistoryListResponse,
  SaveHistoryRequest,
  SaveHistoryResponse,
  ToggleFavoriteRequest,
} from "@/types/apiTypes";

export interface HistoryListQuery {
  page?: number;
  size?: number;
  user_id?: number;
  company_code?: string;
  user_type?: string;
  is_favorite?: boolean;
  search?: string;
}

function toHistoryQuery(query?: HistoryListQuery): QueryParams | undefined {
  if (!query) {
    return undefined;
  }

  return { ...query };
}

export function saveAnalysisHistory(payload: SaveHistoryRequest) {
  return postJson<SaveHistoryResponse, SaveHistoryRequest>("/history/save", payload);
}

export function getHistoryList(query?: HistoryListQuery) {
  return getJson<HistoryListResponse>("/history/list", toHistoryQuery(query));
}

export function getHistoryDetail(historyId: string) {
  return getJson<HistoryDetailResponse>(`/history/detail/${historyId}`);
}

export function toggleHistoryFavorite(historyId: string, payload: ToggleFavoriteRequest) {
  return postJson<{ history_id: string; is_favorite: boolean }, ToggleFavoriteRequest>(
    `/history/favorite/${historyId}`,
    payload,
  );
}

export function deleteHistoryRecord(historyId: string) {
  return deleteJson<{ history_id: string; message: string }>(`/history/${historyId}`);
}
