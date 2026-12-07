import { getJson, postFormData } from "@/api/apiClient";
import type {
  ParseStatusResponse,
  UploadResponse,
} from "@/types/apiTypes";

export function uploadFinancialReport(file: File) {
  const formData = new FormData();
  formData.append("file", file);

  return postFormData<UploadResponse>("/upload/financial-report", formData);
}

export function getUploadStatus(fileId: string) {
  return getJson<ParseStatusResponse>(`/upload/status/${fileId}`);
}
