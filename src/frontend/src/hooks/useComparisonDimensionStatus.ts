import { useEffect, useMemo, useState } from "react";

import { getLatestMacroData } from "@/api/macroApi";
import { getResearchReports } from "@/api/researchApi";

export interface ResearchStatusState {
  status: "loading" | "ready" | "empty" | "error";
  total: number;
  latestPublishDate: string | null;
  headline: string | null;
  message: string | null;
}

export interface MacroStatusState {
  status: "loading" | "ready" | "empty" | "error";
  latestDate: string | null;
  indicatorCount: number;
  indicatorLabels: string[];
  message: string | null;
}

function getErrorMessage(error: unknown, fallback: string) {
  return error instanceof Error && error.message ? error.message : fallback;
}

export function useComparisonDimensionStatus(companyCodes: string[]) {
  const [researchStatus, setResearchStatus] = useState<Record<string, ResearchStatusState>>({});
  const [macroFetchState, setMacroFetchState] = useState<{
    requestKey: string;
    data: MacroStatusState;
  }>({
    requestKey: "",
    data: {
      status: "loading",
      latestDate: null,
      indicatorCount: 0,
      indicatorLabels: [],
      message: null,
    },
  });

  const requestKey = companyCodes
    .filter((code): code is string => typeof code === "string" && Boolean(code.trim()))
    .map((code) => code.trim().toUpperCase())
    .join("|");
  const uniqueCodes = useMemo(() => (requestKey ? [...new Set(requestKey.split("|"))] : []), [requestKey]);
  const macroStatus = useMemo(() => {
    if (!requestKey || macroFetchState.requestKey !== requestKey) {
      return {
        status: "loading",
        latestDate: null,
        indicatorCount: 0,
        indicatorLabels: [],
        message: null,
      } satisfies MacroStatusState;
    }

    return macroFetchState.data;
  }, [macroFetchState, requestKey]);

  useEffect(() => {
    if (uniqueCodes.length === 0) {
      return undefined;
    }

    let active = true;

    void Promise.all(
      uniqueCodes.map(async (companyCode) => {
        try {
          const response = await getResearchReports(companyCode, { page: 1, page_size: 3 });
          const latestPublishDate = response.reports.find((item) => item.publish_date)?.publish_date ?? null;
          const headline = response.reports[0]?.title ?? null;

          return [
            companyCode,
            {
              status: response.total > 0 ? "ready" : "empty",
              total: response.total,
              latestPublishDate,
              headline,
              message: response.total > 0 ? null : "未检索到可用研报。",
            } satisfies ResearchStatusState,
          ] as const;
        } catch (error) {
          return [
            companyCode,
            {
              status: "error",
              total: 0,
              latestPublishDate: null,
              headline: null,
              message: getErrorMessage(error, "研报状态接口不可用。"),
            } satisfies ResearchStatusState,
          ] as const;
        }
      }),
    ).then((entries) => {
      if (!active) {
        return;
      }
      setResearchStatus((current) => ({ ...current, ...Object.fromEntries(entries) }));
    });

    void getLatestMacroData(["CPI", "PPI", "PMI", "interest_rate"])
      .then((response) => {
        if (!active) {
          return;
        }

        const indicatorEntries = Object.entries(response.indicators ?? {});
        setMacroFetchState({
          requestKey,
          data: {
            status: indicatorEntries.length > 0 ? "ready" : "empty",
            latestDate: response.latest_date ?? null,
            indicatorCount: indicatorEntries.length,
            indicatorLabels: indicatorEntries.slice(0, 4).map(([key, value]) => value.indicator_name ?? value.indicator_name_en ?? key),
            message: indicatorEntries.length > 0 ? null : "未取到可用宏观指标。",
          },
        });
      })
      .catch((error) => {
        if (!active) {
          return;
        }
        setMacroFetchState({
          requestKey,
          data: {
            status: "error",
            latestDate: null,
            indicatorCount: 0,
            indicatorLabels: [],
            message: getErrorMessage(error, "宏观状态接口不可用。"),
          },
        });
      });

    return () => {
      active = false;
    };
  }, [requestKey, uniqueCodes]);

  return { researchStatus, macroStatus };
}
