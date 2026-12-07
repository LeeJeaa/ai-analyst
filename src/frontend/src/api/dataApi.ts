import { getJson, type QueryParams } from "@/api/apiClient";
import type {
  CompaniesQuery,
  CompaniesResponse,
  CompanySummary,
  LatestNewsQuery,
  NewsItem,
  RealtimePrice,
} from "@/types/apiTypes";

function toCompaniesQuery(query?: CompaniesQuery): QueryParams | undefined {
  if (!query) return undefined;
  return { ...query };
}

function toLatestNewsQuery(query?: LatestNewsQuery): QueryParams | undefined {
  if (!query) return undefined;
  return { ...query };
}

function readString(record: Record<string, unknown>, keys: string[]) {
  for (const key of keys) {
    const value = record[key];
    if (typeof value === "string" && value.trim()) {
      return value;
    }
  }
  return undefined;
}

function readNumber(record: Record<string, unknown>, keys: string[]) {
  for (const key of keys) {
    const value = record[key];
    if (typeof value === "number" && Number.isFinite(value)) {
      return value;
    }
    if (typeof value === "string" && value.trim()) {
      const parsed = Number(value);
      if (Number.isFinite(parsed)) {
        return parsed;
      }
    }
  }
  return undefined;
}

function normalizeCompany(raw: unknown): CompanySummary | null {
  if (!raw || typeof raw !== "object") return null;

  const record = raw as Record<string, unknown>;
  const code = readString(record, ["code", "stock_code", "company_code", "symbol"]);
  const name = readString(record, ["name", "stock_name", "company_name", "short_name"]);

  if (!code || !name) return null;

  return {
    code,
    name,
    full_name: readString(record, ["full_name", "company_name", "name"]),
    industry: readString(record, ["industry", "industry_name", "sector"]),
  };
}

function normalizeCompaniesResponse(payload: unknown, query?: CompaniesQuery): CompaniesResponse {
  let itemsSource: unknown[] = [];
  let total: number | undefined;
  let page = query?.page;
  let size = query?.size;

  if (Array.isArray(payload)) {
    itemsSource = payload;
  } else if (payload && typeof payload === "object") {
    const record = payload as Record<string, unknown>;

    if (Array.isArray(record.items)) {
      itemsSource = record.items;
    } else if (Array.isArray(record.list)) {
      itemsSource = record.list;
    } else if (Array.isArray(record.data)) {
      itemsSource = record.data;
    } else if (Array.isArray(record.companies)) {
      itemsSource = record.companies;
    }

    total = readNumber(record, ["total", "count"]);
    page = readNumber(record, ["page", "current_page"]) ?? page;
    size = readNumber(record, ["size", "page_size"]) ?? size;
  }

  const items = itemsSource
    .map((item) => normalizeCompany(item))
    .filter((item): item is CompanySummary => item !== null);

  return { total, page, size, items };
}

function normalizeRealtimePrice(payload: unknown): RealtimePrice {
  if (!payload || typeof payload !== "object") {
    throw new Error("实时行情响应结构无效。");
  }

  const record = payload as Record<string, unknown>;
  const company_code = readString(record, ["company_code", "code", "stock_code"]);
  const company_name = readString(record, ["company_name", "name", "stock_name"]);
  const current_price = readNumber(record, ["current_price", "price", "latest_price"]);
  const change_amount = readNumber(record, ["change_amount", "change", "price_change"]);
  const change_percent = readNumber(record, ["change_percent", "pct_chg", "percent_change"]);
  const volume = readNumber(record, ["volume"]);
  const turnover = readNumber(record, ["turnover", "amount"]);
  const update_time = readString(record, ["update_time", "timestamp", "updated_at"]);
  const data_source = readString(record, ["data_source", "source"]);

  if (
    !company_code ||
    !company_name ||
    current_price === undefined ||
    change_amount === undefined ||
    change_percent === undefined ||
    volume === undefined ||
    turnover === undefined ||
    !update_time ||
    !data_source
  ) {
    throw new Error("实时行情响应缺少必要字段。");
  }

  return {
    company_code,
    company_name,
    current_price,
    change_amount,
    change_percent,
    volume,
    turnover,
    update_time,
    data_source,
  };
}

function normalizeNewsItem(raw: unknown): NewsItem | null {
  if (!raw || typeof raw !== "object") return null;

  const record = raw as Record<string, unknown>;
  const title = readString(record, ["title", "headline"]);
  if (!title) return null;

  return {
    title,
    summary: readString(record, ["summary", "description", "content"]) ?? "",
    source: readString(record, ["source", "media"]) ?? "未知来源",
    publish_time: readString(record, ["publish_time", "published_at", "date"]) ?? "",
    url: readString(record, ["url", "link"]) ?? null,
    sentiment: readString(record, ["sentiment"]) ?? null,
  };
}

function normalizeNewsResponse(payload: unknown): NewsItem[] {
  let itemsSource: unknown[] = [];

  if (Array.isArray(payload)) {
    itemsSource = payload;
  } else if (payload && typeof payload === "object") {
    const record = payload as Record<string, unknown>;
    if (Array.isArray(record.items)) {
      itemsSource = record.items;
    } else if (Array.isArray(record.list)) {
      itemsSource = record.list;
    } else if (Array.isArray(record.data)) {
      itemsSource = record.data;
    }
  }

  return itemsSource
    .map((item) => normalizeNewsItem(item))
    .filter((item): item is NewsItem => item !== null);
}

export async function getCompanies(query?: CompaniesQuery) {
  const payload = await getJson<unknown>("/companies", toCompaniesQuery(query));
  return normalizeCompaniesResponse(payload, query);
}

export async function getRealtimeMarket(companyCode: string, options?: { preview?: boolean }) {
  const payload = await getJson<unknown>(`/market/realtime/${companyCode}`, {
    preview: options?.preview ? 1 : undefined,
  });
  return normalizeRealtimePrice(payload);
}

export async function getRealtimePrice(companyCode: string) {
  return getRealtimeMarket(companyCode);
}

export async function getLatestNews(query?: LatestNewsQuery) {
  const payload = await getJson<unknown>("/news/latest", toLatestNewsQuery(query));
  return normalizeNewsResponse(payload);
}
