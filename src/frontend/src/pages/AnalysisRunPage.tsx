import { useEffect, useMemo, useRef, useState } from "react";
import { Activity, ArrowLeft, Cpu, Globe2, ShieldCheck } from "lucide-react";
import { Link, useNavigate } from "react-router-dom";

import {
  createAnalysisEventSource,
  getAnalysisTaskResult,
  getAnalysisTaskStatus,
  submitAnalysisTask,
  type AnalysisEventStream,
} from "@/api/analysisApi";
import { saveAnalysisHistory } from "@/api/historyApi";
import AgentTraceLog, { type AgentTraceEntry } from "@/components/analysis/AgentTraceLog";
import AnalysisProgress, { type AnalysisProgressStep, type AnalysisProgressStatus } from "@/components/analysis/AnalysisProgress";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import {
  clearAnalysisRunSession,
  getAnalysisRequestSignature,
  readAnalysisDraft,
  readAnalysisRunSession,
  writeAnalysisRunSession,
  writeLatestAnalysisResult,
} from "@/lib/analysisSession";
import type { AnalysisResult, AnalysisSubmitRequest } from "@/types/apiTypes";

type RunState = "idle" | "running" | "completed" | "failed";
type StepKey = "financial" | "research" | "macro" | "judge" | "simulation" | "critique";
type RunEventName =
  | "agent_start"
  | "agent_complete"
  | "critique_start"
  | "critique_findings"
  | "quality_report"
  | "simulation_start"
  | "simulation_complete"
  | "complete"
  | "error";

interface RunEvent {
  event: RunEventName;
  data: Record<string, unknown>;
}

const streamEventNames: RunEventName[] = [
  "agent_start",
  "agent_complete",
  "critique_start",
  "critique_findings",
  "quality_report",
  "simulation_start",
  "simulation_complete",
  "complete",
  "error",
];

const timeline = [
  { key: "financial" as const, label: "财务分析", description: "财务 Agent 读取报表、指标和异常。" },
  { key: "research" as const, label: "研报分析", description: "研报 Agent 检索并抽取与问题相关的观点。" },
  { key: "macro" as const, label: "宏观分析", description: "宏观 Agent 分析成本、需求和政策传导。" },
  { key: "judge" as const, label: "裁决汇总", description: "裁决 Agent 汇总多方证据并直接回答问题。" },
  { key: "simulation" as const, label: "情景推演", description: "遇到假设或情景类问题时，自动执行 What-if 推演。" },
  { key: "critique" as const, label: "质询复核", description: "质询复核会检查是否真正回答问题，以及证据是否扎实。" },
] as const;

const stepKeyByAgent: Record<string, StepKey> = {
  FinancialAgent: "financial",
  ResearchAgent: "research",
  MacroAgent: "macro",
  JudgeAgent: "judge",
};

function parseRunEvent(event: RunEventName, rawData: string): RunEvent | null {
  try {
    const parsed = JSON.parse(rawData) as Record<string, unknown>;
    return { event, data: parsed };
  } catch {
    return null;
  }
}

function formatTimeLabel(value?: string | null) {
  if (!value) return "--";
  const date = new Date(value);
  return Number.isNaN(date.getTime()) ? value : date.toLocaleTimeString("zh-CN", { hour12: false });
}

function formatAgentLabel(agent?: string | null) {
  if (agent === "FinancialAgent") return "财务 Agent";
  if (agent === "ResearchAgent") return "研报 Agent";
  if (agent === "MacroAgent") return "宏观 Agent";
  if (agent === "JudgeAgent") return "裁决 Agent";
  if (agent === "ScenarioSimulator") return "情景推演";
  if (agent === "Critique") return "质询复核";
  if (agent === "System") return "系统";
  return agent ?? "当前阶段";
}

function normalizeResult(value: unknown): AnalysisResult {
  if (!value || typeof value !== "object") {
    return { final_conclusion: "分析结果为空。", confidence_score: 0 };
  }
  const raw = value as Record<string, unknown>;
  return {
    ...raw,
    final_conclusion: String(raw.final_conclusion ?? raw.answer ?? "分析已完成。"),
    confidence_score: typeof raw.confidence_score === "number" ? raw.confidence_score : 0,
  } as AnalysisResult;
}

export default function AnalysisRunPage() {
  const navigate = useNavigate();
  const [draft] = useState(() => readAnalysisDraft());
  const [runState, setRunState] = useState<RunState>("idle");
  const [statusMessage, setStatusMessage] = useState("等待提交");
  const [qualityScore, setQualityScore] = useState<number | null>(null);
  const [events, setEvents] = useState<RunEvent[]>([]);
  const [result, setResult] = useState<AnalysisResult | null>(null);
  const [historyMessage, setHistoryMessage] = useState<string | null>(null);

  const eventSourceRef = useRef<AnalysisEventStream | null>(null);
  const statusPollerRef = useRef<number | null>(null);
  const seenEventKeysRef = useRef(new Set<string>());
  const runSessionRef = useRef(readAnalysisRunSession());
  const historySaveKeyRef = useRef<string | null>(null);
  const bootstrapSignatureRef = useRef<string | null>(null);

  const request = useMemo<AnalysisSubmitRequest | null>(() => (draft ? {
    query: draft.query,
    user_type: draft.user_type,
    company_codes: draft.company_codes,
    use_online_data: draft.use_online_data,
    model: draft.model,
    enable_critique: draft.enable_critique,
    enable_simulation: draft.enable_simulation,
    simulation_params: draft.simulation_params,
    source: draft.source,
    file_id: draft.file_id,
  } : null), [draft]);

  const requestSignature = request ? getAnalysisRequestSignature(request) : "";
  const activeCompanyName = draft?.company_name ?? request?.company_codes[0] ?? "目标企业";

  useEffect(() => {
    return () => {
      eventSourceRef.current?.close();
      if (statusPollerRef.current !== null) {
        window.clearInterval(statusPollerRef.current);
      }
    };
  }, []);

  useEffect(() => {
    if (!request) {
      return;
    }
    if (bootstrapSignatureRef.current === requestSignature) {
      return;
    }
    bootstrapSignatureRef.current = requestSignature;

    const attachToTask = (taskId: string) => {
      eventSourceRef.current?.close();
      const source = createAnalysisEventSource(taskId);
      eventSourceRef.current = source;

      streamEventNames.forEach((eventName) => {
        source.addEventListener(eventName, (messageEvent) => {
          const parsed = parseRunEvent(eventName, (messageEvent as MessageEvent<string>).data);
          if (!parsed) return;

          const eventKey = `${parsed.event}:${JSON.stringify(parsed.data)}`;
          if (seenEventKeysRef.current.has(eventKey)) {
            return;
          }
          seenEventKeysRef.current.add(eventKey);

          setEvents((current) => [...current, parsed]);

          if (parsed.event === "agent_start") {
            setStatusMessage(`正在执行 ${formatAgentLabel((parsed.data.agent as string) ?? null)}...`);
          }
          if (parsed.event === "quality_report") {
            const score = parsed.data.score;
            setQualityScore(typeof score === "number" ? score : null);
            setStatusMessage("复核评分已更新。");
          }
          if (parsed.event === "simulation_start") {
            setStatusMessage("正在执行情景推演...");
          }
          if (parsed.event === "complete") {
            const nextResult = { ...normalizeResult(parsed.data.result), task_id: taskId };
            setResult(nextResult);
            setRunState("completed");
            eventSourceRef.current?.close();
            if (statusPollerRef.current !== null) {
              window.clearInterval(statusPollerRef.current);
              statusPollerRef.current = null;
            }
            clearAnalysisRunSession();
            writeLatestAnalysisResult({
              result: nextResult,
              request,
              companyName: activeCompanyName,
              savedAt: String(parsed.data.timestamp ?? new Date().toISOString()),
            });
            setStatusMessage("分析完成，正在跳转结果页...");
            window.setTimeout(() => navigate(`/analysis/result?task_id=${encodeURIComponent(taskId)}`), 260);
          }
          if (parsed.event === "error") {
            setRunState("failed");
            setStatusMessage(String(parsed.data.error ?? "分析执行失败"));
          }
        });
      });
    };

    const startPolling = (taskId: string) => {
      if (statusPollerRef.current !== null) {
        window.clearInterval(statusPollerRef.current);
      }

      const poll = async () => {
        try {
          const status = await getAnalysisTaskStatus(taskId);
          setStatusMessage(`任务状态：${status.status}`);

          if (status.status === "completed") {
            const payload = await getAnalysisTaskResult(taskId);
            const nextResult = { ...normalizeResult(payload.result), task_id: payload.task_id };
            setResult(nextResult);
            setRunState("completed");
            eventSourceRef.current?.close();
            if (statusPollerRef.current !== null) {
              window.clearInterval(statusPollerRef.current);
              statusPollerRef.current = null;
            }
            clearAnalysisRunSession();
            writeLatestAnalysisResult({
              result: nextResult,
              request,
              companyName: activeCompanyName,
              savedAt: status.completed_at ?? new Date().toISOString(),
            });
            window.setTimeout(() => navigate(`/analysis/result?task_id=${encodeURIComponent(taskId)}`), 260);
          }

          if (status.status === "failed") {
            setRunState("failed");
          }
        } catch {
          setStatusMessage("状态轮询暂时失败，正在重试。");
        }
      };

      void poll();
      statusPollerRef.current = window.setInterval(() => void poll(), 2500);
    };

    const bootstrap = async () => {
      try {
        const existingSession = runSessionRef.current;
        if (existingSession && existingSession.requestSignature === requestSignature) {
          setRunState("running");
          setStatusMessage(existingSession.statusMessage ?? "正在恢复任务...");
          attachToTask(existingSession.taskId);
          startPolling(existingSession.taskId);
          return;
        }

        setRunState("running");
        setStatusMessage("正在提交任务...");
        const response = await submitAnalysisTask(request);
        const nextSession = {
          taskId: response.task_id,
          request,
          requestSignature,
          companyName: activeCompanyName,
          createdAt: new Date().toISOString(),
          submissionMessage: response.message,
          statusMessage: `任务状态：${response.status}`,
        };
        runSessionRef.current = nextSession;
        writeAnalysisRunSession(nextSession);
        setStatusMessage(`任务状态：${response.status}`);
        attachToTask(response.task_id);
        startPolling(response.task_id);
      } catch (error) {
        bootstrapSignatureRef.current = null;
        setRunState("failed");
        setStatusMessage(error instanceof Error ? error.message : "分析任务提交失败。");
      }
    };

    void bootstrap();
  }, [activeCompanyName, navigate, request, requestSignature]);

  useEffect(() => {
    if (!request || !result) {
      return;
    }

    const idempotencyKey = result.task_id
      ? `analysis-task:${result.task_id}`
      : `analysis-request:${requestSignature}:${result.final_conclusion}`;
    if (historySaveKeyRef.current === idempotencyKey) {
      return;
    }
    historySaveKeyRef.current = idempotencyKey;

    void saveAnalysisHistory({
      idempotency_key: idempotencyKey,
      query: request.query,
      company_codes: request.company_codes,
      user_type: request.user_type ?? "investor",
      result,
    })
      .then((response) => setHistoryMessage(`历史记录已自动保存（${response.history_id}）。`))
      .catch(() => {
        historySaveKeyRef.current = null;
        setHistoryMessage("历史记录自动保存失败，但不影响当前结果查看。");
      });
  }, [request, requestSignature, result]);

  const progressSteps = useMemo<AnalysisProgressStep[]>(() => {
    const statuses = new Map<StepKey, AnalysisProgressStatus>(timeline.map((item) => [item.key, "pending"]));
    if (!(request?.enable_simulation ?? false) && !request?.query.includes("如果")) {
      statuses.set("simulation", "disabled");
    }
    if (!(request?.enable_critique ?? true)) {
      statuses.set("critique", "disabled");
    }

    for (const event of events) {
      if (event.event === "agent_start") {
        const key = stepKeyByAgent[String(event.data.agent ?? "")];
        if (key) statuses.set(key, "running");
      }
      if (event.event === "agent_complete") {
        const key = stepKeyByAgent[String(event.data.agent ?? "")];
        if (key) statuses.set(key, "completed");
      }
      if (event.event === "simulation_start") statuses.set("simulation", "running");
      if (event.event === "simulation_complete") statuses.set("simulation", "completed");
      if (event.event === "critique_start") statuses.set("critique", "running");
      if (event.event === "quality_report") statuses.set("critique", "completed");
      if (event.event === "error") {
        const running = timeline.find((item) => statuses.get(item.key) === "running");
        if (running) statuses.set(running.key, "failed");
      }
    }

    return timeline.map((item) => ({
      key: item.key,
      label: item.label,
      description: item.description,
      status: statuses.get(item.key) ?? "pending",
    }));
  }, [events, request]);

  const traceEntries = useMemo<AgentTraceEntry[]>(() => {
    const base: AgentTraceEntry[] = [
      {
        id: "request",
        timeLabel: "已提交",
        agentLabel: "系统",
        title: "任务创建完成",
        message: request
          ? `${activeCompanyName} · ${request.use_online_data ? "在线数据" : "离线数据"} · ${request.enable_critique ? "开启复核" : "关闭复核"}`
          : "尚未读取到任务请求。",
        tone: "success",
      },
    ];

    events.forEach((event, index) => {
      if (event.event === "agent_start") {
        base.push({
          id: `start-${index}`,
          timeLabel: formatTimeLabel(String(event.data.timestamp ?? "")),
          agentLabel: formatAgentLabel(String(event.data.agent ?? "")),
          title: "开始执行",
          message: `正在处理 ${formatAgentLabel(String(event.data.agent ?? ""))}。`,
          tone: "warning",
        });
      }
      if (event.event === "agent_complete") {
        base.push({
          id: `complete-${index}`,
          timeLabel: formatTimeLabel(String(event.data.timestamp ?? "")),
          agentLabel: formatAgentLabel(String(event.data.agent ?? "")),
          title: "阶段完成",
          message: JSON.stringify(event.data.output ?? {}, null, 0).slice(0, 180) || "已返回阶段结果。",
          tone: "success",
        });
      }
      if (event.event === "simulation_start") {
        base.push({
          id: `simulation-start-${index}`,
          timeLabel: formatTimeLabel(String(event.data.timestamp ?? "")),
          agentLabel: "情景推演",
          title: "情景推演启动",
          message: "问题被识别为假设或影响类问题，系统开始执行 What-if 推演。",
          tone: "warning",
        });
      }
      if (event.event === "simulation_complete") {
        base.push({
          id: `simulation-complete-${index}`,
          timeLabel: formatTimeLabel(String(event.data.timestamp ?? "")),
          agentLabel: "情景推演",
          title: "情景推演完成",
          message: "仿真结果已返回，结果页会展示关键场景结论。",
          tone: "success",
        });
      }
      if (event.event === "quality_report") {
        base.push({
          id: `quality-${index}`,
          timeLabel: formatTimeLabel(String(event.data.timestamp ?? "")),
          agentLabel: "质询复核",
          title: "复核完成",
          message: `当前流程内质量分 ${Math.round((Number(event.data.score ?? 0) || 0) * 100)}%。这表示证据与逻辑覆盖度，不等于事实绝对正确率。`,
          tone: "neutral",
        });
      }
      if (event.event === "error") {
        base.push({
          id: `error-${index}`,
          timeLabel: formatTimeLabel(String(event.data.timestamp ?? "")),
          agentLabel: "系统",
          title: "任务异常",
          message: String(event.data.error ?? "执行失败"),
          tone: "error",
        });
      }
    });

    return base;
  }, [activeCompanyName, events, request]);

  if (!request) {
    return (
      <div className="relative min-h-screen overflow-hidden bg-slate-950 px-4 py-10 text-white">
        <div className="absolute inset-0 bg-[radial-gradient(circle_at_20%_18%,rgba(96,165,250,0.18),transparent_24%),linear-gradient(180deg,#020617_0%,#0f172a_100%)]" />
        <div className="relative mx-auto max-w-3xl">
          <Card className="rounded-[30px] border border-white/15 bg-white/10 backdrop-blur-2xl">
            <CardContent className="space-y-5 p-8 text-center">
              <h1 className="text-2xl font-semibold text-white">还没有待执行的分析任务</h1>
              <p className="text-sm leading-6 text-slate-300">请先回到创建页，完成企业、问题和模式设置。</p>
              <Button asChild className="rounded-full bg-sky-500 text-white hover:bg-sky-400">
                <Link to="/analysis">
                  <ArrowLeft className="h-4 w-4" />
                  返回创建页
                </Link>
              </Button>
            </CardContent>
          </Card>
        </div>
      </div>
    );
  }

  return (
    <div className="relative min-h-screen overflow-hidden bg-slate-950 px-4 py-8 text-white">
      <div className="absolute inset-0 bg-[radial-gradient(circle_at_15%_18%,rgba(56,189,248,0.16),transparent_24%),radial-gradient(circle_at_82%_16%,rgba(16,185,129,0.14),transparent_20%),linear-gradient(180deg,#020617_0%,#0f172a_100%)]" />
      <div className="relative mx-auto max-w-7xl space-y-6">
        <div className="grid gap-4 xl:grid-cols-[1.08fr_0.92fr]">
          <Card className="rounded-[30px] border border-white/15 bg-white/10 shadow-[0_24px_80px_rgba(15,23,42,0.45)] backdrop-blur-2xl">
            <CardHeader className="border-b border-white/10 pb-5">
              <div className="flex flex-wrap items-start justify-between gap-4">
                <div className="space-y-3">
                  <Badge className="w-fit border border-white/15 bg-white/10 text-slate-100" variant="outline">
                    运行状态页
                  </Badge>
                  <div>
                    <CardTitle className="text-3xl text-white">{activeCompanyName} 正在分析</CardTitle>
                    <CardDescription className="mt-2 max-w-3xl text-sm leading-6 text-slate-300">
                      这一页只展示运行状态、Agent 过程和在线链路信息。结果完成后会自动跳到独立结果页。
                    </CardDescription>
                  </div>
                </div>
                <Button asChild className="rounded-full border-white/15 bg-white/10 text-white hover:bg-white/15" variant="outline">
                  <Link to="/analysis/options">
                    <ArrowLeft className="h-4 w-4" />
                    返回修改任务
                  </Link>
                </Button>
              </div>
            </CardHeader>
            <CardContent className="space-y-5 p-6">
              <div className="grid gap-4 md:grid-cols-3">
                <div className="rounded-[24px] border border-white/10 bg-black/20 p-4">
                  <p className="text-xs uppercase tracking-[0.18em] text-slate-500">当前状态</p>
                  <p className="mt-3 text-2xl font-semibold text-white">{runState === "running" ? "分析中" : runState === "completed" ? "已完成" : runState === "failed" ? "失败" : "等待中"}</p>
                  <p className="mt-2 text-xs leading-5 text-slate-400">{statusMessage}</p>
                </div>
                <div className="rounded-[24px] border border-white/10 bg-black/20 p-4">
                  <p className="text-xs uppercase tracking-[0.18em] text-slate-500">联网状态</p>
                  <p className="mt-3 text-2xl font-semibold text-white">{request.use_online_data ? "在线" : "离线"}</p>
                  <p className="mt-2 text-xs leading-5 text-slate-400">{request.use_online_data ? "会读取实时行情、新闻和在线数据源。" : "仅使用离线或本地数据完成分析。"}</p>
                </div>
                <div className="rounded-[24px] border border-white/10 bg-black/20 p-4">
                  <p className="text-xs uppercase tracking-[0.18em] text-slate-500">流程内质量分</p>
                  <p className="mt-3 text-2xl font-semibold text-white">{qualityScore !== null ? `${Math.round(qualityScore * 100)}%` : "--"}</p>
                  <p className="mt-2 text-xs leading-5 text-slate-400">这表示证据和逻辑覆盖度，不等于事实 100% 正确。</p>
                </div>
              </div>

              <div className="rounded-[26px] border border-white/10 bg-black/20 p-5">
                <p className="text-sm font-medium text-white">本轮问题</p>
                <p className="mt-2 text-base leading-7 text-slate-200">{request.query}</p>
                <div className="mt-4 flex flex-wrap gap-2 text-xs text-slate-300">
                  <span className="rounded-full border border-white/10 bg-white/5 px-3 py-1">企业：{activeCompanyName}</span>
                  <span className="rounded-full border border-white/10 bg-white/5 px-3 py-1">角色：{request.user_type}</span>
              <span className="rounded-full border border-white/10 bg-white/5 px-3 py-1">质询复核：{request.enable_critique ? "开启" : "关闭"}</span>
              <span className="rounded-full border border-white/10 bg-white/5 px-3 py-1">情景推演：{request.enable_simulation ? "开启" : "按问题自动判断"}</span>
                </div>
              </div>

              <AnalysisProgress steps={progressSteps} />
            </CardContent>
          </Card>

          <div className="space-y-4">
            <Card className="rounded-[30px] border border-white/15 bg-white/10 shadow-[0_24px_80px_rgba(15,23,42,0.45)] backdrop-blur-2xl">
              <CardHeader className="border-b border-white/10 pb-5">
                <div className="flex items-center gap-3">
                  <div className="rounded-2xl border border-white/10 bg-white/10 p-2">
                    <Activity className="h-4 w-4 text-sky-200" />
                  </div>
                  <div>
                    <CardTitle className="text-xl text-white">执行进度</CardTitle>
                    <CardDescription className="text-slate-300">展示任务状态、Agent 事件和复核进度。</CardDescription>
                  </div>
                </div>
              </CardHeader>
              <CardContent className="space-y-3 p-6 text-sm leading-6 text-slate-300">
                <div className="rounded-2xl border border-white/10 bg-black/20 p-4">
                  <div className="flex items-start gap-3">
                    <Cpu className="mt-0.5 h-4 w-4 text-blue-200" />
                    <p>Agent 会按财务、研报、宏观、裁决、情景推演和复核依次推进。</p>
                  </div>
                </div>
                <div className="rounded-2xl border border-white/10 bg-black/20 p-4">
                  <div className="flex items-start gap-3">
                    <Globe2 className="mt-0.5 h-4 w-4 text-emerald-200" />
                    <p>如果你的问题包含“如果、假设、影响、变化”等词，系统会优先尝试情景推演，而不是只做公司概览。</p>
                  </div>
                </div>
                <div className="rounded-2xl border border-white/10 bg-black/20 p-4">
                  <div className="flex items-start gap-3">
                    <ShieldCheck className="mt-0.5 h-4 w-4 text-amber-200" />
                    <p>复核分是流程内评分，不是“事实绝对正确率”。如果结果没有真正回答你的问题，分数会被拉低。</p>
                  </div>
                </div>
                {historyMessage ? <p className="text-xs text-slate-400">{historyMessage}</p> : null}
              </CardContent>
            </Card>

            <AgentTraceLog entries={traceEntries} />
          </div>
        </div>
      </div>
    </div>
  );
}
