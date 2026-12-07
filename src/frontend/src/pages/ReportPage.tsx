import { Download, FileText, ListChecks, WandSparkles } from "lucide-react";
import { useEffect, useMemo, useState } from "react";
import { Link, useSearchParams } from "react-router-dom";

import { getAnalysisTaskResult } from "@/api/analysisApi";
import { getHistoryDetail } from "@/api/historyApi";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { readLatestAnalysisResult, writeLatestAnalysisResult, type StoredAnalysisResult } from "@/lib/analysisSession";
import type { AnalysisResult, AnalysisSubmitRequest, HistoryDetailResponse } from "@/types/apiTypes";

const glassCardClass =
  "overflow-hidden rounded-[32px] border border-white/15 bg-white/10 shadow-[0_24px_80px_rgba(15,23,42,0.45)] backdrop-blur-2xl";
const glassPanelClass = "rounded-[28px] border border-white/15 bg-white/8 backdrop-blur-xl";

const reportSections = ["执行摘要", "综合结论", "关键证据", "风险清单", "行动清单", "复核备注"] as const;
const reportTemplates = ["投资备忘录", "经营健康报告", "风险简报"] as const;
const reportTones = ["正式", "管理层视角", "风险优先"] as const;

type ReportLoadState = "idle" | "loading" | "loaded" | "failed";
type ReportRestoreState = {
  requestKey: string;
  snapshot: ReportSnapshot | null;
  loadState: ReportLoadState;
  error: string | null;
};

interface ReportSnapshot extends StoredAnalysisResult {
  taskId?: string;
  historyId?: string;
  sourceLabel: string;
}

function isRecord(value: unknown): value is Record<string, unknown> {
  return typeof value === "object" && value !== null && !Array.isArray(value);
}

function cleanText(value: unknown) {
  if (typeof value !== "string") return "";
  return value
    .replace(/!\[[^\]]*\]\([^)]*\)/g, " ")
    .replace(/<\/?sup[^>]*>/gi, " ")
    .replace(/<[^>]+>/g, " ")
    .replace(/\*\*/g, "")
    .replace(/__/g, "")
    .replace(/`/g, "")
    .replace(/\s+/g, " ")
    .trim();
}

function readStringList(value: unknown) {
  if (!Array.isArray(value)) return [];
  return value
    .map((item) => {
      if (typeof item === "string") return cleanText(item);
      if (isRecord(item)) return cleanText(item.description ?? item.claim ?? item.summary ?? item.title);
      return "";
    })
    .filter((item): item is string => Boolean(item));
}

function fromStored(payload: StoredAnalysisResult | null): ReportSnapshot | null {
  if (!payload?.result) return null;
  return {
    ...payload,
    taskId: payload.result.task_id,
    sourceLabel: "浏览器缓存",
  };
}

function readStoredSnapshotForTask(taskId: string): ReportSnapshot | null {
  const snapshot = fromStored(readLatestAnalysisResult());
  if (!snapshot?.result) return null;
  return snapshot.result.task_id === taskId ? snapshot : null;
}

function buildRequestFromResult(result: AnalysisResult): AnalysisSubmitRequest | undefined {
  if (!result.query || !result.company_codes?.length) return undefined;
  return {
    query: result.query,
    company_codes: result.company_codes,
    user_type: result.user_type,
  };
}

function buildRequestFromHistory(detail: HistoryDetailResponse): AnalysisSubmitRequest {
  return {
    query: detail.query,
    company_codes: detail.company_codes,
    user_type: detail.user_type,
  };
}

function fromTaskResult(taskId: string, result: AnalysisResult, fallback: StoredAnalysisResult | null): ReportSnapshot {
  return {
    result,
    request: fallback?.request ?? buildRequestFromResult(result),
    companyName: fallback?.companyName ?? result.company_codes?.[0],
    savedAt: result.completed_at ?? fallback?.savedAt,
    taskId,
    sourceLabel: "后端任务结果",
  };
}

function fromHistoryDetail(detail: HistoryDetailResponse): ReportSnapshot {
  return {
    result: detail.result,
    request: buildRequestFromHistory(detail),
    companyName: detail.company_codes[0],
    savedAt: detail.updated_at ?? detail.created_at,
    taskId: detail.result.task_id,
    historyId: detail.history_id,
    sourceLabel: "历史归档",
  };
}

function collectEvidence(result: AnalysisResult | null) {
  if (!result) return [];

  const judge = isRecord(result.judge_decision) ? result.judge_decision : {};
  const financial = isRecord(result.financial_analysis) ? readStringList(result.financial_analysis.key_findings) : [];
  const research = isRecord(result.research_analysis) ? readStringList(result.research_analysis.key_insights) : [];
  const macro = isRecord(result.macro_analysis) ? readStringList(result.macro_analysis.key_findings) : [];

  return [
    ...readStringList(judge.evidence_descriptions),
    ...readStringList(judge.investment_thesis),
    ...financial,
    ...research,
    ...macro,
  ].slice(0, 10);
}

function createDownload(filename: string, content: string) {
  const blob = new Blob([content], { type: "text/markdown;charset=utf-8" });
  const url = URL.createObjectURL(blob);
  const link = document.createElement("a");
  link.href = url;
  link.download = filename;
  link.click();
  URL.revokeObjectURL(url);
}

export default function ReportPage() {
  const [searchParams] = useSearchParams();
  const taskId = searchParams.get("task_id")?.trim() ?? "";
  const historyId = searchParams.get("history_id")?.trim() ?? "";
  const requestKey = taskId ? `task:${taskId}` : historyId ? `history:${historyId}` : "";
  const cachedSnapshot = useMemo(() => {
    if (taskId) return readStoredSnapshotForTask(taskId);
    if (historyId) return null;
    return fromStored(readLatestAnalysisResult());
  }, [historyId, taskId]);
  const [restoreState, setRestoreState] = useState<ReportRestoreState | null>(null);

  useEffect(() => {
    if (!taskId && !historyId) return;

    const controller = new AbortController();

    if (taskId) {
      void getAnalysisTaskResult(taskId, controller.signal)
        .then((payload) => {
          const matchedStored = readStoredSnapshotForTask(taskId);
          const nextSnapshot = fromTaskResult(taskId, payload.result, matchedStored);
          setRestoreState({ requestKey, snapshot: nextSnapshot, loadState: "loaded", error: null });
          writeLatestAnalysisResult({
            result: nextSnapshot.result,
            request: nextSnapshot.request,
            companyName: nextSnapshot.companyName,
            savedAt: nextSnapshot.savedAt,
          });
        })
        .catch((error) => {
          if (controller.signal.aborted) return;
          setRestoreState({
            requestKey,
            snapshot: readStoredSnapshotForTask(taskId),
            loadState: "failed",
        error: error instanceof Error ? error.message : "无法根据任务 ID 恢复结果。",
          });
        });

      return () => controller.abort();
    }

    void getHistoryDetail(historyId)
      .then((detail) => {
        if (controller.signal.aborted) return;
        const nextSnapshot = fromHistoryDetail(detail);
        setRestoreState({ requestKey, snapshot: nextSnapshot, loadState: "loaded", error: null });
        writeLatestAnalysisResult({
          result: nextSnapshot.result,
          request: nextSnapshot.request,
          companyName: nextSnapshot.companyName,
          savedAt: nextSnapshot.savedAt,
        });
      })
      .catch((error) => {
        if (controller.signal.aborted) return;
        setRestoreState({
          requestKey,
          snapshot: null,
          loadState: "failed",
        error: error instanceof Error ? error.message : "无法根据历史记录 ID 恢复结果。",
        });
      });

    return () => controller.abort();
  }, [historyId, requestKey, taskId]);

  const activeRestoreState = restoreState?.requestKey === requestKey ? restoreState : null;
  const snapshot = requestKey ? activeRestoreState?.snapshot ?? cachedSnapshot : cachedSnapshot;
  const loadState = requestKey ? activeRestoreState?.loadState ?? "loading" : snapshot ? "loaded" : "idle";
  const loadError = requestKey ? activeRestoreState?.error ?? null : null;
  const latestResult = snapshot?.result ?? null;
  const judge = useMemo<Record<string, unknown>>(
    () => (isRecord(latestResult?.judge_decision) ? latestResult.judge_decision : {}),
    [latestResult],
  );
  const evidence = useMemo(() => collectEvidence(latestResult), [latestResult]);
  const actions = useMemo(
    () => readStringList(judge.action_plan).concat(readStringList(judge.recommendations)).slice(0, 8),
    [judge],
  );
  const risks = useMemo(() => readStringList(judge.risk_factors).slice(0, 8), [judge]);
  const selectedModelName = latestResult?.selected_model?.model_name ?? "未返回";
  const selectedModelMode = latestResult?.selected_model?.mode === "precise" ? "精准模式" : latestResult?.selected_model?.mode === "fast" ? "快速模式" : "未标注";

  const defaultCompanyName = snapshot?.companyName ?? latestResult?.company_codes?.[0] ?? "目标企业";
  const [template, setTemplate] = useState<(typeof reportTemplates)[number]>("投资备忘录");
  const [tone, setTone] = useState<(typeof reportTones)[number]>("正式");
  const [companyName, setCompanyName] = useState(defaultCompanyName);
  const [reportTitle, setReportTitle] = useState("企业分析报告");
  const [notes, setNotes] = useState("重点保留结论、证据、风险和下一步动作。");
  const [selectedSections, setSelectedSections] = useState<string[]>([...reportSections]);

  useEffect(() => {
    setCompanyName(defaultCompanyName);
  }, [defaultCompanyName]);

  const markdown = useMemo(() => {
    const lines = [
      `# ${reportTitle}`,
      "",
      `- 企业：${companyName || latestResult?.company_codes?.[0] || "未返回"}`,
      `- 模板：${template}`,
      `- 语气：${tone}`,
      `- 生成时间：${new Date().toLocaleString("zh-CN")}`,
      `- 结果来源：${snapshot?.sourceLabel ?? "手动草稿"}`,
      `- 标识：${snapshot?.taskId ?? snapshot?.historyId ?? "未关联"}`,
      `- 模型模式：${selectedModelMode}`,
      `- 实际模型：${selectedModelName}`,
      "",
    ];

    if (selectedSections.includes("执行摘要")) {
      lines.push("## 执行摘要", "", cleanText(latestResult?.final_conclusion) || notes, "");
    }
    if (selectedSections.includes("综合结论")) {
      lines.push("## 综合结论", "", cleanText(judge.detailed_conclusion ?? latestResult?.final_conclusion) || "暂无正式结论。", "");
    }
    if (selectedSections.includes("关键证据")) {
      lines.push("## 关键证据", "", ...(evidence.length ? evidence.map((item) => `- ${item}`) : ["- 暂无结构化证据。"]), "");
    }
    if (selectedSections.includes("风险清单")) {
      lines.push("## 风险清单", "", ...(risks.length ? risks.map((item) => `- ${item}`) : ["- 暂无结构化风险。"]), "");
    }
    if (selectedSections.includes("行动清单")) {
      lines.push("## 行动清单", "", ...(actions.length ? actions.map((item) => `- ${item}`) : ["- 暂无结构化行动项。"]), "");
    }
    if (selectedSections.includes("复核备注")) {
      lines.push(
        "## 复核备注",
        "",
        `- 质量分：${latestResult?.quality_score ? `${Math.round(latestResult.quality_score * 100)}%` : "未返回"}`,
        `- 置信度：${latestResult ? `${Math.round(latestResult.confidence_score * 100)}%` : "未返回"}`,
        `- 备注：${cleanText(notes) || "无"}`,
        "",
      );
    }

    return lines.join("\n");
  }, [actions, companyName, evidence, judge, latestResult, notes, reportTitle, risks, selectedSections, selectedModelMode, selectedModelName, snapshot, template, tone]);

  const resultLink = snapshot?.taskId ? `/analysis/result?task_id=${encodeURIComponent(snapshot.taskId)}` : "/analysis/result";

  const toggleSection = (section: string) => {
    setSelectedSections((current) =>
      current.includes(section) ? current.filter((item) => item !== section) : [...current, section],
    );
  };

  if (loadState === "loading" && !latestResult) {
    return (
      <div className="space-y-6">
        <Card className={glassCardClass}>
          <CardContent className="space-y-4 p-8 text-center">
            <Badge className="border border-sky-300/20 bg-sky-400/10 text-sky-100" variant="outline">
              正在恢复报告数据
            </Badge>
            <h1 className="text-3xl font-semibold text-white">正在从后端恢复可追溯结果</h1>
              <p className="text-sm leading-6 text-slate-300">{taskId ? `任务 ID：${taskId}` : `历史记录 ID：${historyId}`}</p>
          </CardContent>
        </Card>
      </div>
    );
  }

  if (!latestResult) {
    return (
      <div className="space-y-6">
        <Card className={glassCardClass}>
          <CardContent className="space-y-4 p-8 text-center">
            <Badge className="border border-amber-300/20 bg-amber-400/10 text-amber-50" variant="outline">
              缺少分析结果
            </Badge>
            <h1 className="text-3xl font-semibold text-white">当前没有可用于生成报告的分析结果</h1>
            <p className="text-sm leading-6 text-slate-300">{loadError ?? "请先运行分析，或从历史记录进入本页。"}</p>
            <div className="flex justify-center">
              <Button asChild className="rounded-2xl bg-sky-500 text-white hover:bg-sky-400">
                <Link to="/analysis">前往分析页</Link>
              </Button>
            </div>
          </CardContent>
        </Card>
      </div>
    );
  }

  return (
    <div className="space-y-6">
      <div className="space-y-3 text-center">
        <Badge className="border border-white/15 bg-white/10 px-3 py-1 text-slate-100 backdrop-blur-md" variant="outline">
          报告生成
        </Badge>
        <div className="space-y-2">
          <h1 className="text-3xl font-semibold tracking-tight text-white md:text-5xl">生成分析报告</h1>
          <p className="mx-auto max-w-2xl text-sm leading-6 text-slate-300 md:text-base">
            基于可恢复的分析结果或历史记录，生成一份可下载、可复核、可继续编辑的中文 Markdown 报告。
          </p>
        </div>
      </div>

      <div className="grid gap-4 xl:grid-cols-[0.95fr_1.05fr]">
        <Card className={glassCardClass}>
          <CardHeader className="border-b border-white/10 pb-5">
            <CardTitle className="flex items-center gap-3 text-2xl text-white">
              <WandSparkles className="h-5 w-5 text-blue-200" />
              报告设置
            </CardTitle>
            <CardDescription className="text-sm leading-6 text-slate-300">
              来源：{snapshot?.sourceLabel}
                    {snapshot?.taskId ? ` · 任务 ID：${snapshot.taskId}` : ""}
                    {snapshot?.historyId ? ` · 历史记录 ID：${snapshot.historyId}` : ""}
              {loadError ? ` · ${loadError}` : ""}
            </CardDescription>
          </CardHeader>
          <CardContent className="space-y-4 p-6">
            <div className={`${glassPanelClass} space-y-3 p-4`}>
              <label className="text-sm font-medium text-white" htmlFor="report-title">报告标题</label>
              <input id="report-title" className="w-full rounded-2xl border border-white/10 bg-black/20 px-4 py-3 text-sm text-white outline-none" value={reportTitle} onChange={(event) => setReportTitle(event.target.value)} />
            </div>

            <div className={`${glassPanelClass} space-y-3 p-4`}>
              <label className="text-sm font-medium text-white" htmlFor="company-name">企业名称</label>
              <input id="company-name" className="w-full rounded-2xl border border-white/10 bg-black/20 px-4 py-3 text-sm text-white outline-none" value={companyName} onChange={(event) => setCompanyName(event.target.value)} />
            </div>

            <div className={`${glassPanelClass} space-y-3 p-4`}>
              <p className="text-sm font-medium text-white">报告模板</p>
              <div className="grid gap-2 sm:grid-cols-3">
                {reportTemplates.map((item) => (
                  <button key={item} className={`rounded-2xl border px-3 py-3 text-sm ${template === item ? "border-sky-300/40 bg-sky-400/15 text-white" : "border-white/10 bg-black/20 text-slate-300"}`} onClick={() => setTemplate(item)} type="button">
                    {item}
                  </button>
                ))}
              </div>
            </div>

            <div className={`${glassPanelClass} space-y-3 p-4`}>
              <p className="text-sm font-medium text-white">表达语气</p>
              <div className="grid gap-2 sm:grid-cols-3">
                {reportTones.map((item) => (
                  <button key={item} className={`rounded-2xl border px-3 py-3 text-sm ${tone === item ? "border-emerald-300/40 bg-emerald-400/15 text-white" : "border-white/10 bg-black/20 text-slate-300"}`} onClick={() => setTone(item)} type="button">
                    {item}
                  </button>
                ))}
              </div>
            </div>

            <div className={`${glassPanelClass} space-y-3 p-4`}>
              <p className="text-sm font-medium text-white">章节选择</p>
              <div className="grid gap-2 sm:grid-cols-2">
                {reportSections.map((section) => {
                  const active = selectedSections.includes(section);
                  return (
                    <button key={section} className={`rounded-2xl border px-3 py-3 text-left text-sm ${active ? "border-sky-300/40 bg-sky-400/15 text-white" : "border-white/10 bg-black/20 text-slate-300"}`} onClick={() => toggleSection(section)} type="button">
                      {section}
                    </button>
                  );
                })}
              </div>
            </div>

            <div className={`${glassPanelClass} space-y-3 p-4`}>
              <label className="text-sm font-medium text-white" htmlFor="report-notes">补充备注</label>
              <textarea id="report-notes" className="min-h-28 w-full rounded-2xl border border-white/10 bg-black/20 px-4 py-3 text-sm text-white outline-none" value={notes} onChange={(event) => setNotes(event.target.value)} />
            </div>

            <div className="flex flex-col gap-3 sm:flex-row">
              <Button className="h-12 flex-1 rounded-2xl bg-sky-500 text-white hover:bg-sky-400" onClick={() => createDownload(`${companyName || "analysis"}-report.md`, markdown)} type="button">
                下载 Markdown
                <Download className="h-4 w-4" />
              </Button>
              <Button asChild className="h-12 flex-1 rounded-2xl border-white/15 bg-white/10 text-white hover:bg-white/15" variant="outline">
                <Link to={resultLink}>查看分析结果</Link>
              </Button>
            </div>
          </CardContent>
        </Card>

        <div className="space-y-4">
          <Card className={glassCardClass}>
            <CardHeader className="border-b border-white/10 pb-5">
              <CardTitle className="flex items-center gap-3 text-2xl text-white">
                <FileText className="h-5 w-5 text-blue-200" />
                报告预览
              </CardTitle>
              <CardDescription className="text-sm leading-6 text-slate-300">
                导出前先看一遍摘要、结论、证据、风险和动作是否符合当前用途。
              </CardDescription>
            </CardHeader>
            <CardContent className="space-y-4 p-6">
              <div className={`${glassPanelClass} space-y-2 p-4`}>
                <p className="text-xs uppercase tracking-[0.18em] text-slate-500">标题</p>
                <p className="text-xl font-semibold text-white">{reportTitle}</p>
                <p className="text-sm text-slate-300">{companyName}</p>
              </div>

              <div className={`${glassPanelClass} space-y-3 p-4`}>
                <div className="flex flex-wrap gap-2">
                  <Badge className="border border-white/10 bg-black/20 text-slate-200" variant="outline">
                    {template}
                  </Badge>
                  <Badge className="border border-white/10 bg-black/20 text-slate-200" variant="outline">
                    {tone}
                  </Badge>
                  <Badge className="border border-white/10 bg-black/20 text-slate-200" variant="outline">
                    {selectedSections.length} sections
                  </Badge>
                </div>
                <div className="rounded-2xl border border-white/10 bg-black/20 p-4">
                  <pre className="whitespace-pre-wrap break-words text-sm leading-7 text-slate-200">{markdown}</pre>
                </div>
              </div>

              <div className="grid gap-3">
                <div className={`${glassPanelClass} p-4`}>
                  <p className="text-xs uppercase tracking-[0.18em] text-slate-500">实际模型</p>
                  <p className="mt-2 text-lg font-medium text-white">{selectedModelName}</p>
                  <p className="mt-1 text-xs text-slate-400">{selectedModelMode}</p>
                </div>
              </div>

              <div className={`${glassPanelClass} space-y-3 p-4`}>
                <div className="flex items-center gap-2 text-white">
                  <ListChecks className="h-4 w-4 text-blue-200" />
                  <p className="text-sm font-medium">摘要预览</p>
                </div>
                <p className="text-sm leading-7 text-slate-300">{cleanText(latestResult.final_conclusion) || "暂无结论。"}</p>
              </div>

              <div className={`${glassPanelClass} space-y-3 p-4`}>
                <p className="text-sm font-medium text-white">关键证据</p>
                <div className="space-y-2">
                  {(evidence.length ? evidence : ["暂无结构化证据。"]).slice(0, 6).map((item) => (
                    <p key={item} className="rounded-2xl border border-white/10 bg-black/20 px-4 py-3 text-sm leading-6 text-slate-200">
                      {item}
                    </p>
                  ))}
                </div>
              </div>

              <div className="grid gap-4 lg:grid-cols-2">
                <div className={`${glassPanelClass} space-y-3 p-4`}>
                  <p className="text-sm font-medium text-white">风险清单</p>
                  <div className="space-y-2">
                    {(risks.length ? risks : ["暂无结构化风险。"]).slice(0, 5).map((item) => (
                      <p key={item} className="rounded-2xl border border-white/10 bg-black/20 px-4 py-3 text-sm leading-6 text-slate-200">
                        {item}
                      </p>
                    ))}
                  </div>
                </div>
                <div className={`${glassPanelClass} space-y-3 p-4`}>
                  <p className="text-sm font-medium text-white">行动清单</p>
                  <div className="space-y-2">
                    {(actions.length ? actions : ["暂无结构化行动项。"]).slice(0, 5).map((item) => (
                      <p key={item} className="rounded-2xl border border-white/10 bg-black/20 px-4 py-3 text-sm leading-6 text-slate-200">
                        {item}
                      </p>
                    ))}
                  </div>
                </div>
              </div>
            </CardContent>
          </Card>

        </div>
      </div>
    </div>
  );
}
