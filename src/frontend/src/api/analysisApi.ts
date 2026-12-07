import { buildApiHeaders, buildApiUrl, getJson, postJson } from "@/api/apiClient";
import type {
  AnalysisSubmitRequest,
  AnalysisSubmitResponse,
  AnalysisTaskResultResponse,
  AnalysisTaskStatusResponse,
} from "@/types/apiTypes";

type StreamListener = (event: MessageEvent<string>) => void;

export interface AnalysisEventStream {
  addEventListener(event: string, listener: StreamListener): void;
  close(): void;
}

class FetchAnalysisEventStream implements AnalysisEventStream {
  private readonly controller = new AbortController();
  private readonly listeners = new Map<string, Set<StreamListener>>();
  private readonly taskId: string;
  private buffer = "";
  private closed = false;

  constructor(taskId: string) {
    this.taskId = taskId;
    void this.start();
  }

  addEventListener(event: string, listener: StreamListener) {
    if (!this.listeners.has(event)) {
      this.listeners.set(event, new Set());
    }
    this.listeners.get(event)?.add(listener);
  }

  close() {
    if (this.closed) {
      return;
    }
    this.closed = true;
    this.controller.abort();
  }

  private emit(event: string, data: string) {
    const message = new MessageEvent<string>(event, { data });
    this.listeners.get(event)?.forEach((listener) => listener(message));
  }

  private flushBuffer(finalChunk = false) {
    const normalized = `${this.buffer}`.replace(/\r\n/g, "\n").replace(/\r/g, "\n");
    const parts = normalized.split("\n\n");
    this.buffer = finalChunk ? "" : (parts.pop() ?? "");

    for (const block of finalChunk ? parts.filter(Boolean) : parts) {
      const lines = block.split("\n");
      let eventName = "message";
      const dataLines: string[] = [];

      for (const line of lines) {
        if (!line || line.startsWith(":")) {
          continue;
        }

        const separatorIndex = line.indexOf(":");
        const field = separatorIndex >= 0 ? line.slice(0, separatorIndex) : line;
        const rawValue = separatorIndex >= 0 ? line.slice(separatorIndex + 1) : "";
        const value = rawValue.startsWith(" ") ? rawValue.slice(1) : rawValue;

        if (field === "event" && value) {
          eventName = value;
          continue;
        }

        if (field === "data") {
          dataLines.push(value);
        }
      }

      if (dataLines.length > 0) {
        this.emit(eventName, dataLines.join("\n"));
      }
    }
  }

  private async start() {
    try {
      const response = await fetch(buildApiUrl(`/analysis/stream/${this.taskId}`), {
        method: "GET",
        headers: buildApiHeaders({
          Accept: "text/event-stream",
        }),
        signal: this.controller.signal,
      });

      if (!response.ok) {
        let message = `HTTP ${response.status}`;
        try {
          const payload = (await response.json()) as { error?: { message?: string }; message?: string };
          message = payload.error?.message ?? payload.message ?? message;
        } catch {
          // fall back to the HTTP status text when the stream endpoint doesn't return JSON
        }
        throw new Error(message);
      }

      if (!response.body) {
        throw new Error("分析事件流返回为空。");
      }

      const reader = response.body.getReader();
      const decoder = new TextDecoder();

      while (!this.closed) {
        const { done, value } = await reader.read();
        if (done) {
          break;
        }

        this.buffer += decoder.decode(value, { stream: true });
        this.flushBuffer();
      }

      this.buffer += decoder.decode();
      this.flushBuffer(true);
    } catch (error) {
      if (this.closed || this.controller.signal.aborted) {
        return;
      }
      const message = error instanceof Error ? error.message : "分析事件流失败。";
      this.emit("error", JSON.stringify({ error: message }));
    }
  }
}

export function submitAnalysisTask(payload: AnalysisSubmitRequest) {
  return postJson<AnalysisSubmitResponse, AnalysisSubmitRequest>("/analysis/submit", payload);
}

export function getAnalysisTaskStatus(taskId: string) {
  return getJson<AnalysisTaskStatusResponse>(`/analysis/status/${taskId}`);
}

export function getAnalysisTaskResult(taskId: string, signal?: AbortSignal) {
  return getJson<AnalysisTaskResultResponse>(`/analysis/result/${taskId}`, undefined, signal ? { signal } : undefined);
}

export function buildAnalysisStreamUrl(taskId: string) {
  return buildApiUrl(`/analysis/stream/${taskId}`);
}

export function createAnalysisEventSource(taskId: string) {
  return new FetchAnalysisEventStream(taskId);
}
