import { getJson, type QueryParams } from "@/api/apiClient";
import type { MacroLatestResponse } from "@/types/apiTypes";

function toMacroLatestQuery(indicators?: string[]): QueryParams | undefined {
  if (!indicators || indicators.length === 0) {
    return undefined;
  }

  return { indicators };
}

export function getLatestMacroData(indicators?: string[]) {
  return getJson<MacroLatestResponse>("/macro/latest", toMacroLatestQuery(indicators));
}
