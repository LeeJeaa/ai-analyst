import { getJson, postJson } from "@/api/apiClient";
import type { CurrentModelResponse, ModelsResponse, SelectModelResponse } from "@/types/apiTypes";

export function getAvailableModels() {
  return getJson<ModelsResponse>("/settings/models");
}

export function getCurrentModel() {
  return getJson<CurrentModelResponse>("/settings/models/current");
}

export function selectModel(modelId: string) {
  return postJson<SelectModelResponse, Record<string, never>>(`/settings/models/select/${modelId}`, {});
}
