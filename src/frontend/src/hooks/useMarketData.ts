import { useEffect, useState } from "react";

import { getLatestNews, getRealtimeMarket } from "@/api/dataApi";
import type { NewsItem, RealtimePrice } from "@/types/apiTypes";

interface AsyncDataState<T> {
  requestKey: string | null;
  data: T | null;
  error: string | null;
}

function getErrorMessage(error: unknown, fallback: string) {
  return error instanceof Error && error.message ? error.message : fallback;
}

export function useRealtimeMarketSnapshot(companyCode?: string, enabled = true) {
  const [state, setState] = useState<AsyncDataState<RealtimePrice>>({
    requestKey: null,
    data: null,
    error: null,
  });

  useEffect(() => {
    if (!enabled || !companyCode) {
      return undefined;
    }

    let active = true;

    void getRealtimeMarket(companyCode, { preview: true })
      .then((data) => {
        if (!active) return;
        setState({ requestKey: companyCode, data, error: null });
      })
      .catch((error) => {
        if (!active) return;
        setState({
          requestKey: companyCode,
          data: null,
          error: getErrorMessage(error, "实时行情接口暂时不可用。"),
        });
      });

    return () => {
      active = false;
    };
  }, [companyCode, enabled]);

  const data = enabled && companyCode && state.requestKey === companyCode ? state.data : null;
  const error = enabled && companyCode && state.requestKey === companyCode ? state.error : null;
  const loading = Boolean(enabled && companyCode && state.requestKey !== companyCode);

  return { data, error, loading };
}

export function useLatestNewsFeed(companyCode?: string, limit = 3, enabled = true) {
  const requestKey = companyCode ? `${companyCode}:${limit}` : null;
  const [state, setState] = useState<AsyncDataState<NewsItem[]>>({
    requestKey: null,
    data: null,
    error: null,
  });

  useEffect(() => {
    if (!enabled || !companyCode) {
      return undefined;
    }

    let active = true;

    void getLatestNews({ company_code: companyCode, limit })
      .then((data) => {
        if (!active) return;
        setState({ requestKey, data, error: null });
      })
      .catch((error) => {
        if (!active) return;
        setState({
          requestKey,
          data: null,
          error: getErrorMessage(error, "最新新闻接口暂时不可用。"),
        });
      });

    return () => {
      active = false;
    };
  }, [companyCode, enabled, limit, requestKey]);

  const data = enabled && requestKey && state.requestKey === requestKey ? state.data ?? [] : [];
  const error = enabled && requestKey && state.requestKey === requestKey ? state.error : null;
  const loading = Boolean(enabled && requestKey && state.requestKey !== requestKey);

  return { data, error, loading };
}
