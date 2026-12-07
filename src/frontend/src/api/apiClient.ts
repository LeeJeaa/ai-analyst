import type { ApiErrorResponse } from "@/types/apiTypes";

type Primitive = string | number | boolean;
type QueryValue = Primitive | null | undefined | Array<Primitive>;
export type QueryParams = Record<string, QueryValue>;

function trimTrailingSlash(value: string) {
  return value.endsWith("/") ? value.slice(0, -1) : value;
}

const API_HOST = trimTrailingSlash(import.meta.env.VITE_API_BASE_URL ?? "");
const API_PREFIX = import.meta.env.VITE_API_PREFIX ?? "/api/v1";
const API_KEY = readOptionalEnv(import.meta.env.VITE_API_KEY);
const API_AUTH_TOKEN = readOptionalEnv(import.meta.env.VITE_API_AUTH_TOKEN);

export const API_HOST_URL = API_HOST;
export const API_BASE_URL = `${API_HOST}${API_PREFIX}`;

function readOptionalEnv(value: unknown) {
  return typeof value === "string" && value.trim() ? value.trim() : undefined;
}

export class ApiClientError extends Error {
  readonly status: number;
  readonly payload?: ApiErrorResponse;

  constructor(message: string, status: number, payload?: ApiErrorResponse) {
    super(message);
    this.name = "ApiClientError";
    this.status = status;
    this.payload = payload;
  }
}

function appendQueryParams(url: URL, query?: QueryParams) {
  if (!query) {
    return url;
  }

  for (const [key, rawValue] of Object.entries(query)) {
    if (rawValue === null || rawValue === undefined) {
      continue;
    }

    if (Array.isArray(rawValue)) {
      for (const value of rawValue) {
        url.searchParams.append(key, String(value));
      }
      continue;
    }

    url.searchParams.set(key, String(rawValue));
  }

  return url;
}

function buildUrl(base: string, path: string, query?: QueryParams) {
  const normalizedPath = path.startsWith("/") ? path : `/${path}`;
  const url = `${base}${normalizedPath}`;
  if (base.startsWith("http://") || base.startsWith("https://")) {
    return appendQueryParams(new URL(url), query).toString();
  }

  const [pathname, existingQuery = ""] = url.split("?", 2);
  const params = new URLSearchParams(existingQuery);
  if (query) {
    for (const [key, rawValue] of Object.entries(query)) {
      if (rawValue === null || rawValue === undefined) {
        continue;
      }
      if (Array.isArray(rawValue)) {
        for (const value of rawValue) {
          params.append(key, String(value));
        }
        continue;
      }
      params.set(key, String(rawValue));
    }
  }
  const queryString = params.toString();
  return queryString ? `${pathname}?${queryString}` : pathname;
}

function isRecord(value: unknown): value is Record<string, unknown> {
  return typeof value === "object" && value !== null;
}

function readString(value: unknown) {
  return typeof value === "string" && value.trim() ? value : undefined;
}

function extractErrorMessage(payload: ApiErrorResponse | undefined, status: number) {
  if (!payload) {
    return `HTTP ${status}`;
  }

  const nestedError = isRecord(payload.error) ? payload.error : undefined;
  return (
    readString(nestedError?.message) ??
    readString(nestedError?.detail) ??
    readString(payload.message) ??
    readString(payload.detail) ??
    `HTTP ${status}`
  );
}

export function buildApiUrl(path: string, query?: QueryParams) {
  return buildUrl(API_BASE_URL, path, query);
}

export function buildHostUrl(path: string, query?: QueryParams) {
  return buildUrl(API_HOST_URL, path, query);
}

export function buildApiHeaders(defaultHeaders?: HeadersInit, overrideHeaders?: HeadersInit) {
  const headers = new Headers(defaultHeaders);
  const overrides = overrideHeaders ? new Headers(overrideHeaders) : undefined;
  const hasCallerAuth =
    headers.has("Authorization") ||
    headers.has("X-API-Key") ||
    Boolean(overrides?.has("Authorization") || overrides?.has("X-API-Key"));

  if (API_AUTH_TOKEN && !hasCallerAuth) {
    headers.set("Authorization", `Bearer ${API_AUTH_TOKEN}`);
  } else if (API_KEY && !hasCallerAuth) {
    headers.set("X-API-Key", API_KEY);
  }

  if (overrides) {
    overrides.forEach((value, key) => {
      headers.set(key, value);
    });
  }

  return headers;
}

async function parseResponse<T>(response: Response): Promise<T> {
  if (response.ok) {
    if (response.status === 204) {
      return undefined as T;
    }

    return (await response.json()) as T;
  }

  let payload: ApiErrorResponse | undefined;

  try {
    payload = (await response.json()) as ApiErrorResponse;
  } catch {
    payload = undefined;
  }

  const message = extractErrorMessage(payload, response.status);
  throw new ApiClientError(message, response.status, payload);
}

async function requestJsonByUrl<T>(url: string, init?: RequestInit): Promise<T> {
  const response = await fetch(url, {
    ...init,
    headers: buildApiHeaders(
      {
        Accept: "application/json",
        ...(init?.body instanceof FormData ? {} : { "Content-Type": "application/json" }),
      },
      init?.headers,
    ),
  });

  return parseResponse<T>(response);
}

async function requestJson<T>(path: string, init?: RequestInit, query?: QueryParams): Promise<T> {
  return requestJsonByUrl<T>(buildApiUrl(path, query), init);
}

export function getJson<T>(path: string, query?: QueryParams, init?: RequestInit) {
  return requestJson<T>(path, { ...init, method: "GET" }, query);
}

export function getJsonAtHost<T>(path: string, query?: QueryParams) {
  return requestJsonByUrl<T>(buildHostUrl(path, query), { method: "GET" });
}

export function postJson<TResponse, TRequest>(path: string, body: TRequest, query?: QueryParams) {
  return requestJson<TResponse>(
    path,
    {
      method: "POST",
      body: JSON.stringify(body),
    },
    query,
  );
}

export function deleteJson<TResponse>(path: string, query?: QueryParams) {
  return requestJson<TResponse>(path, { method: "DELETE" }, query);
}

export function postFormData<TResponse>(path: string, formData: FormData, query?: QueryParams) {
  return requestJson<TResponse>(
    path,
    {
      method: "POST",
      body: formData,
    },
    query,
  );
}
