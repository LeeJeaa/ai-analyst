import { CheckCircle2, FileText, LoaderCircle, SearchCheck, Upload, XCircle } from "lucide-react";
import { useEffect, useMemo, useRef, useState } from "react";
import { Link } from "react-router-dom";

import { getUploadStatus, uploadFinancialReport } from "@/api/uploadApi";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { readStoredRole } from "@/lib/rolePreference";
import type { ParseStatusResponse, ParsedFinancialData, UploadResponse, UserType } from "@/types/apiTypes";

const glassCardClass =
  "overflow-hidden rounded-[32px] border border-white/15 bg-white/10 shadow-[0_24px_80px_rgba(15,23,42,0.45)] backdrop-blur-2xl";
const glassPanelClass = "rounded-[28px] border border-white/15 bg-white/8 backdrop-blur-xl";
const maxFileSize = 10 * 1024 * 1024;
const previewMetricOrder = ["revenue", "net_profit", "total_assets", "total_liabilities", "gross_margin", "roe"];

type UploadStep = "idle" | "uploading" | "polling" | "parsed" | "error";

function formatBytes(size: number) {
  if (size < 1024) return `${size} B`;
  if (size < 1024 * 1024) return `${(size / 1024).toFixed(1)} KB`;
  return `${(size / (1024 * 1024)).toFixed(2)} MB`;
}

function formatMetricValue(key: string, value: number) {
  if (key.includes("margin") || key.includes("ratio") || key === "roe" || key.includes("percent")) {
    const normalized = Math.abs(value) <= 1.5 ? value * 100 : value;
    return `${normalized.toFixed(1)}%`;
  }

  return value.toLocaleString("zh-CN", { maximumFractionDigits: 2 });
}

function formatMetricLabel(key: string) {
  const labels: Record<string, string> = {
    revenue: "营收",
    net_profit: "净利润",
    total_assets: "总资产",
    total_liabilities: "总负债",
    gross_margin: "毛利率",
    roe: "ROE",
  };

  return labels[key] ?? key;
}

function validateFile(file: File) {
  if (!file.name.toLowerCase().endsWith(".pdf")) return "仅支持 PDF 格式文件。";
  if (file.size > maxFileSize) return "文件大小不能超过 10MB。";
  return null;
}

function getErrorMessage(error: unknown, fallback: string) {
  return error instanceof Error && error.message ? error.message : fallback;
}

export default function UploadWorkbenchPageClean() {
  const inputRef = useRef<HTMLInputElement | null>(null);
  const storedRole = (readStoredRole() ?? "investor") as UserType;
  const [selectedFile, setSelectedFile] = useState<File | null>(null);
  const [uploadInfo, setUploadInfo] = useState<UploadResponse | null>(null);
  const [statusInfo, setStatusInfo] = useState<ParseStatusResponse | null>(null);
  const [parsedData, setParsedData] = useState<ParsedFinancialData | null>(null);
  const [step, setStep] = useState<UploadStep>("idle");
  const [errorMessage, setErrorMessage] = useState<string | null>(null);
  const [isDragOver, setIsDragOver] = useState(false);

  const analysisParams = new URLSearchParams({
    role: storedRole,
    source: "upload",
    query: parsedData?.company_name
      ? `请基于上传财报解析结果分析 ${parsedData.company_name} 的财务健康度，并结合在线数据给出投资或经营建议。`
      : "请基于上传财报解析结果分析企业财务健康度，并结合在线数据给出建议。",
  });
  if (uploadInfo?.file_id) analysisParams.set("file_id", uploadInfo.file_id);
  if (parsedData?.company_code) analysisParams.set("company_code", parsedData.company_code);
  const analysisEntryHref = `/analysis?${analysisParams.toString()}`;

  const previewEntries = useMemo(() => {
    if (!parsedData) return [];
    const orderedKeys = previewMetricOrder.filter((key) => key in parsedData.extracted_data);
    const remainingKeys = Object.keys(parsedData.extracted_data).filter((key) => !orderedKeys.includes(key));
    return [...orderedKeys, ...remainingKeys].slice(0, 8).map((key) => ({
      key,
      label: formatMetricLabel(key),
      value: parsedData.extracted_data[key],
    }));
  }, [parsedData]);

  useEffect(() => {
    const fileId = uploadInfo?.file_id;
    if (!fileId || step === "parsed" || step === "error") return undefined;

    let cancelled = false;
    const syncStatus = async () => {
      try {
        const nextStatus = await getUploadStatus(fileId);
        if (cancelled) return;

        setStatusInfo(nextStatus);
        if (nextStatus.parsed_data) setParsedData(nextStatus.parsed_data);

        if (nextStatus.status === "parsed") {
          setStep("parsed");
          if (!nextStatus.parsed_data) setErrorMessage("解析已完成，但后端未返回 parsed_data，无法展示预览。");
          return;
        }

        if (nextStatus.status === "error") {
          setStep("error");
          setErrorMessage(nextStatus.error_message ?? "文件解析失败。");
          return;
        }

        setStep("polling");
      } catch (error) {
        if (!cancelled) {
          setStep("error");
          setErrorMessage(getErrorMessage(error, "解析状态轮询失败。"));
        }
      }
    };

    void syncStatus();
    const timer = window.setInterval(() => void syncStatus(), 2500);
    return () => {
      cancelled = true;
      window.clearInterval(timer);
    };
  }, [step, uploadInfo?.file_id]);

  const resetState = (file: File | null) => {
    setSelectedFile(file);
    setUploadInfo(null);
    setStatusInfo(null);
    setParsedData(null);
    setErrorMessage(null);
    setStep("idle");
  };

  const processFile = async (file: File) => {
    const validationError = validateFile(file);
    if (validationError) {
      resetState(null);
      setErrorMessage(validationError);
      setStep("error");
      return;
    }

    resetState(file);
    setStep("uploading");
    try {
      const response = await uploadFinancialReport(file);
      setUploadInfo(response);
      setStatusInfo({
        file_id: response.file_id,
        status: response.status,
        progress: response.status === "uploaded" ? 10 : response.status === "parsing" ? 25 : response.status === "parsed" ? 100 : 0,
        parsed_data: response.parsed_data ?? null,
        error_message: null,
      });
      if (response.parsed_data) setParsedData(response.parsed_data);
      setStep(response.status === "parsed" ? "parsed" : response.status === "error" ? "error" : "polling");
      if (response.status === "error") setErrorMessage(response.message);
    } catch (error) {
      setStep("error");
      setErrorMessage(getErrorMessage(error, "文件上传失败。"));
    }
  };

  const progress = statusInfo?.progress ?? (step === "uploading" ? 15 : step === "parsed" ? 100 : 0);
  const canEnterAnalysis = step === "parsed" && Boolean(uploadInfo?.file_id) && Boolean(parsedData);

  return (
    <div className="space-y-6">
      <div className="space-y-3 text-center">
        <Badge className="border border-white/15 bg-white/10 px-3 py-1 text-slate-100 backdrop-blur-md" variant="outline">
          财报上传
        </Badge>
        <div className="space-y-2">
          <h1 className="text-3xl font-semibold tracking-tight text-white md:text-5xl">上传财报</h1>
          <p className="mx-auto max-w-2xl text-sm leading-6 text-slate-300 md:text-base">
            上传 PDF，解析财务字段，并带入企业分析流程。
          </p>
        </div>
      </div>

      <Card className={glassCardClass}>
        <CardHeader className="border-b border-white/10 pb-5">
          <CardTitle className="flex items-center gap-3 text-2xl text-white">
            <Upload className="h-5 w-5 text-blue-200" />
            上传与解析
          </CardTitle>
          <CardDescription className="text-sm leading-6 text-slate-300">
            支持拖拽或点击上传 PDF，最大 {formatBytes(maxFileSize)}。
          </CardDescription>
        </CardHeader>

        <CardContent className="grid gap-4 p-6 xl:grid-cols-[1.05fr_0.95fr]">
          <div className="space-y-4">
            <section
              className={`${glassPanelClass} border-dashed p-5 transition ${isDragOver ? "border-sky-300/40 bg-sky-400/10" : ""}`}
              onDragEnter={(event) => {
                event.preventDefault();
                setIsDragOver(true);
              }}
              onDragLeave={(event) => {
                event.preventDefault();
                setIsDragOver(false);
              }}
              onDragOver={(event) => event.preventDefault()}
              onDrop={(event) => {
                event.preventDefault();
                setIsDragOver(false);
                const file = event.dataTransfer.files?.[0];
                if (file) void processFile(file);
              }}
            >
              <div className="flex flex-col items-center justify-center gap-4 py-10 text-center">
                <div className="rounded-3xl border border-white/15 bg-white/10 p-4">
                  <Upload className="h-8 w-8 text-blue-200" />
                </div>
                <div className="space-y-2">
                  <p className="text-lg font-medium text-white">拖拽 PDF 到这里，或点击上传</p>
                  <p className="text-sm leading-6 text-slate-300">解析成功后会显示财务字段预览，并可直接进入分析页。</p>
                </div>
                <Button className="rounded-full bg-sky-500 text-white hover:bg-sky-400" onClick={() => inputRef.current?.click()} type="button">
                  选择文件
                </Button>
                <input
                  ref={inputRef}
                  accept=".pdf,application/pdf"
                  className="hidden"
                  onChange={(event) => {
                    const file = event.target.files?.[0];
                    if (file) void processFile(file);
                    event.target.value = "";
                  }}
                  type="file"
                />
              </div>
            </section>

            <section className={`${glassPanelClass} p-5`}>
              <div className="flex items-start justify-between gap-3">
                <div>
                  <p className="text-sm font-medium text-white">当前文件</p>
                  <p className="mt-2 text-sm text-slate-300">{selectedFile?.name ?? "尚未选择文件"}</p>
                  {selectedFile ? <p className="mt-1 text-xs text-slate-400">{formatBytes(selectedFile.size)}</p> : null}
                </div>
                <Badge className="border border-white/10 bg-white/5 text-slate-200" variant="outline">{step}</Badge>
              </div>
              <div className="mt-4 h-2 overflow-hidden rounded-full bg-white/10">
                <div className="h-full rounded-full bg-[linear-gradient(90deg,rgba(96,165,250,0.95),rgba(34,197,94,0.9))]" style={{ width: `${Math.max(progress, 5)}%` }} />
              </div>
              <div className="mt-3 flex flex-wrap gap-2 text-xs text-slate-400">
                {uploadInfo?.file_id ? <span className="rounded-full border border-white/10 bg-white/5 px-3 py-1">任务 ID：{uploadInfo.file_id}</span> : null}
                {statusInfo?.status ? <span className="rounded-full border border-white/10 bg-white/5 px-3 py-1">状态：{statusInfo.status}</span> : null}
                <span className="rounded-full border border-white/10 bg-white/5 px-3 py-1">进度：{progress}%</span>
              </div>
              {step === "uploading" || step === "polling" ? (
                <p className="mt-4 inline-flex items-center gap-2 rounded-2xl border border-sky-300/20 bg-sky-400/10 px-4 py-3 text-sm text-sky-50">
                  <LoaderCircle className="h-4 w-4 animate-spin" />
                  {step === "uploading" ? "文件上传中..." : "正在解析并轮询状态..."}
                </p>
              ) : null}
              {step === "parsed" ? (
                <p className="mt-4 inline-flex items-center gap-2 rounded-2xl border border-emerald-300/20 bg-emerald-400/10 px-4 py-3 text-sm text-emerald-50">
                  <CheckCircle2 className="h-4 w-4" />
                  解析完成，可以进入分析页。
                </p>
              ) : null}
              {step === "error" && errorMessage ? (
                <p className="mt-4 inline-flex items-center gap-2 rounded-2xl border border-rose-300/20 bg-rose-400/10 px-4 py-3 text-sm text-rose-50">
                  <XCircle className="h-4 w-4" />
                  {errorMessage}
                </p>
              ) : null}
            </section>
          </div>

          <div className="space-y-4">
            <Card className={glassPanelClass}>
              <CardHeader className="p-5">
                <CardTitle className="flex items-center gap-3 text-white">
                  <SearchCheck className="h-5 w-5 text-blue-200" />
                  解析结果预览
                </CardTitle>
                <CardDescription className="text-sm leading-6 text-slate-300">展示后端提取出的核心财务字段。</CardDescription>
              </CardHeader>
              <CardContent className="space-y-4 p-5 pt-0">
                {parsedData ? (
                  <>
                    <div className="grid gap-3 sm:grid-cols-2">
                      <div className="rounded-2xl border border-white/10 bg-black/20 p-4">
                        <p className="text-xs uppercase tracking-[0.18em] text-slate-500">公司</p>
                        <p className="mt-2 text-base font-medium text-white">{parsedData.company_name ?? "未识别"}</p>
                        <p className="mt-1 text-xs text-slate-400">{parsedData.company_code ?? "代码未识别"}</p>
                      </div>
                      <div className="rounded-2xl border border-white/10 bg-black/20 p-4">
                        <p className="text-xs uppercase tracking-[0.18em] text-slate-500">报告期</p>
                        <p className="mt-2 text-base font-medium text-white">{parsedData.report_year ?? "--"} / {parsedData.report_period ?? "--"}</p>
                        <p className="mt-1 text-xs text-slate-400">解析置信度 {Math.round(parsedData.confidence_score * 100)}%</p>
                      </div>
                    </div>
                    <div className="grid gap-3 sm:grid-cols-2">
                      {previewEntries.map((entry) => (
                        <div key={entry.key} className="rounded-2xl border border-white/10 bg-white/5 p-4">
                          <p className="text-xs uppercase tracking-[0.18em] text-slate-500">{entry.label}</p>
                          <p className="mt-2 text-base font-medium text-white">{formatMetricValue(entry.key, entry.value)}</p>
                        </div>
                      ))}
                    </div>
                    {parsedData.parsing_log.length > 0 ? (
                      <div className="rounded-2xl border border-white/10 bg-black/20 p-4">
                        <p className="text-xs uppercase tracking-[0.18em] text-slate-500">解析日志</p>
                        <div className="mt-3 space-y-2">
                          {parsedData.parsing_log.slice(0, 4).map((item) => (
                            <p key={item} className="rounded-2xl border border-white/10 bg-white/5 px-4 py-3 text-sm text-slate-200">{item}</p>
                          ))}
                        </div>
                      </div>
                    ) : null}
                  </>
                ) : (
                  <div className="rounded-2xl border border-dashed border-white/10 bg-black/20 p-4 text-sm leading-6 text-slate-300">
                    上传并解析完成后，这里会显示公司、报告期、核心财务字段和解析日志。
                  </div>
                )}
              </CardContent>
            </Card>

            <Card className={glassPanelClass}>
              <CardHeader className="p-5">
                <CardTitle className="flex items-center gap-3 text-white">
                  <FileText className="h-5 w-5 text-blue-200" />
                  下一步
                </CardTitle>
                <CardDescription className="text-sm leading-6 text-slate-300">把上传文件上下文带入正式分析页。</CardDescription>
              </CardHeader>
              <CardContent className="space-y-4 p-5 pt-0">
                <div className="rounded-2xl border border-sky-300/20 bg-sky-400/10 p-4 text-sm leading-6 text-sky-50">
                  上传结果会带入分析任务，包含 source=upload、file_id、企业代码和自动生成的问题。
                </div>
                {canEnterAnalysis ? (
                  <Button asChild className="w-full rounded-2xl bg-sky-500 text-white hover:bg-sky-400">
                    <Link to={analysisEntryHref}>
                      进入分析页
                      <FileText className="h-4 w-4" />
                    </Link>
                  </Button>
                ) : (
                  <Button className="w-full rounded-2xl bg-slate-500/60 text-white" disabled type="button">
                    上传成功后进入分析页
                    <FileText className="h-4 w-4" />
                  </Button>
                )}
              </CardContent>
            </Card>
          </div>
        </CardContent>
      </Card>
    </div>
  );
}
