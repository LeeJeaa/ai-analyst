import { Cpu, ExternalLink, Radio, RotateCw, Settings2 } from "lucide-react";
import { useEffect, useMemo, useState } from "react";
import { Link } from "react-router-dom";

import ModelSelector from "@/components/analysis/ModelSelector";
import OnlineSwitch from "@/components/analysis/OnlineSwitch";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { getAvailableModels, selectModel } from "@/api/settingsApi";
import { readAnalysisDraft, writeAnalysisDraft } from "@/lib/analysisSession";
import { readStoredRole } from "@/lib/rolePreference";
import {
  readStoredModel,
  readStoredOnlinePreference,
  writeStoredModel,
  writeStoredOnlinePreference,
} from "@/lib/settingsPreference";
import type { ModelInfo, ModelOption, UserType } from "@/types/apiTypes";

const glassCardClass =
  "overflow-hidden rounded-[32px] border border-white/15 bg-white/10 shadow-[0_24px_80px_rgba(15,23,42,0.45)] backdrop-blur-2xl";
const glassPanelClass = "rounded-[28px] border border-white/15 bg-white/8 backdrop-blur-xl";

const fallbackModels: ModelInfo[] = [
  {
    id: "fast",
    name: "qwen2.5:7b",
    description: "响应更快，适合快速预览和试跑。",
    parameters: "7B",
    avg_response_time: 2.5,
    accuracy_score: 0.75,
    is_available: true,
  },
  {
    id: "precise",
    name: "qwen2.5:14b",
    description: "分析更深，适合正式分析和报告生成。",
    parameters: "14B",
    avg_response_time: 8,
    accuracy_score: 0.9,
    is_available: true,
  },
];

const roleLabelMap: Record<UserType, string> = {
  investor: "投资者",
  manager: "管理层",
  regulator: "监管视角",
};

function getModelModeLabel(modelId: string) {
  if (modelId === "fast") return "快速模式";
  if (modelId === "precise") return "精准模式";
  return "自定义模型";
}

function getErrorMessage(error: unknown, fallback: string) {
  return error instanceof Error && error.message ? error.message : fallback;
}

export default function SettingsPage() {
  const [models, setModels] = useState<ModelInfo[]>(fallbackModels);
  const [modelsLoading, setModelsLoading] = useState(true);
  const [modelsError, setModelsError] = useState<string | null>(null);
  const [selectedModel, setSelectedModel] = useState<ModelOption>(() => readStoredModel() ?? "fast");
  const [onlineEnabled, setOnlineEnabled] = useState<boolean>(() => readStoredOnlinePreference() ?? true);
  const [syncMessage, setSyncMessage] = useState<string | null>(null);
  const [savingModel, setSavingModel] = useState(false);

  const currentRole = readStoredRole() ?? "investor";
  const selectedModelInfo = useMemo(
    () => models.find((item) => String(item.id) === selectedModel) ?? fallbackModels[0],
    [models, selectedModel],
  );

  useEffect(() => {
    writeStoredOnlinePreference(onlineEnabled);
  }, [onlineEnabled]);

  useEffect(() => {
    let active = true;

    void getAvailableModels()
      .then((response) => {
        if (!active) return;
        if (response.models.length > 0) {
          setModels(response.models);
          setModelsError(null);
          return;
        }
        setModels(fallbackModels);
        setModelsError("模型列表暂时不可用，已回退到默认模型描述。");
      })
      .catch((error) => {
        if (!active) return;
        setModels(fallbackModels);
        setModelsError(getErrorMessage(error, "模型列表暂时不可用，已回退到默认模型描述。"));
      })
      .finally(() => {
        if (active) setModelsLoading(false);
      });

    return () => {
      active = false;
    };
  }, []);

  const handleModelChange = async (nextModel: ModelOption) => {
    setSelectedModel(nextModel);
    writeStoredModel(nextModel);
    const existingDraft = readAnalysisDraft();
    if (existingDraft) {
      writeAnalysisDraft({ ...existingDraft, model: nextModel });
    }
    setSyncMessage(null);
    setSavingModel(true);

    try {
      const response = await selectModel(nextModel);
      const modelName = response.data.current_model.model_name;
      setSyncMessage(`已切换到 ${modelName}。后续分析会按该模式发起请求。`);
      setModelsError(null);
    } catch (error) {
      setModelsError(getErrorMessage(error, "模型切换失败，请检查后端是否已安装对应模型。"));
      setSyncMessage("本地偏好已保存，但后端未确认切换成功。若你选择的是 14B，请重点检查 Ollama 是否已安装该模型。");
    } finally {
      setSavingModel(false);
    }
  };

  return (
    <div className="space-y-6">
      <div className="space-y-3 text-center">
        <Badge className="border border-white/15 bg-white/10 px-3 py-1 text-slate-100 backdrop-blur-md" variant="outline">
          系统设置
        </Badge>
        <div className="space-y-2">
          <h1 className="text-3xl font-semibold tracking-tight text-white md:text-5xl">系统设置</h1>
          <p className="mx-auto max-w-2xl text-sm leading-6 text-slate-300 md:text-base">
            在这里统一管理模型、联网模式和当前角色入口。模型设置会同时写入本地偏好，并尝试同步到后端。
          </p>
        </div>
      </div>

      <Card className={glassCardClass}>
        <CardHeader className="border-b border-white/10 pb-5">
          <div className="flex items-center gap-3">
            <div className="rounded-2xl border border-white/15 bg-white/10 p-3 backdrop-blur-md">
              <Settings2 className="h-5 w-5 text-blue-200" />
            </div>
            <div>
              <CardTitle className="text-2xl text-white">偏好设置</CardTitle>
              <CardDescription className="text-sm leading-6 text-slate-300">
                这里的选择会影响后续分析链路和结果页展示。
              </CardDescription>
            </div>
          </div>
        </CardHeader>

        <CardContent className="grid gap-4 p-6 xl:grid-cols-[1.1fr_0.9fr]">
          <div className="space-y-4">
            <div className={glassPanelClass}>
              <div className="border-b border-white/10 p-5">
                <div className="flex items-center gap-3">
                  <div className="rounded-2xl border border-white/15 bg-white/10 p-2 backdrop-blur-md">
                    <Cpu className="h-4 w-4 text-blue-200" />
                  </div>
                  <div>
                    <p className="text-sm font-medium text-white">模型设置</p>
                    <p className="mt-1 text-xs text-slate-400">快速模式更快，精准模式会优先走 14B 链路。</p>
                  </div>
                </div>
              </div>

              <div className="space-y-4 p-5">
                <div className="rounded-2xl border border-white/10 bg-black/20 p-4">
                  <p className="text-xs uppercase tracking-[0.18em] text-slate-500">当前模型</p>
                  <p className="mt-2 text-lg font-medium text-white">{selectedModelInfo.name}</p>
                  <p className="mt-2 text-sm leading-6 text-slate-300">{selectedModelInfo.description}</p>
                  <div className="mt-3 flex flex-wrap gap-2 text-xs text-slate-400">
                    <span className="rounded-full border border-white/10 bg-white/5 px-3 py-1">模式：{getModelModeLabel(selectedModel)}</span>
                    <span className="rounded-full border border-white/10 bg-white/5 px-3 py-1">参数：{selectedModelInfo.parameters ?? "未返回"}</span>
                    {typeof selectedModelInfo.avg_response_time === "number" ? (
                      <span className="rounded-full border border-white/10 bg-white/5 px-3 py-1">预计耗时：{selectedModelInfo.avg_response_time.toFixed(1)}s</span>
                    ) : null}
                  </div>
                </div>

                <ModelSelector models={models} value={selectedModel} onChange={(value) => void handleModelChange(value)} disabled={savingModel} />

                {modelsLoading ? (
                  <div className="rounded-2xl border border-white/10 bg-black/20 p-4 text-sm text-slate-300">正在获取模型列表...</div>
                ) : null}
                {savingModel ? (
                  <div className="rounded-2xl border border-sky-300/20 bg-sky-400/10 p-4 text-sm text-sky-50">正在同步模型选择...</div>
                ) : null}
                {modelsError ? (
                  <div className="rounded-2xl border border-amber-300/20 bg-amber-400/10 p-4 text-sm text-amber-50">{modelsError}</div>
                ) : null}
                {syncMessage ? (
                  <div className="rounded-2xl border border-sky-300/20 bg-sky-400/10 p-4 text-sm text-sky-50">{syncMessage}</div>
                ) : null}
              </div>
            </div>

            <div className={glassPanelClass}>
              <div className="border-b border-white/10 p-5">
                <div className="flex items-center gap-3">
                  <div className="rounded-2xl border border-white/15 bg-white/10 p-2 backdrop-blur-md">
                    <Radio className="h-4 w-4 text-blue-200" />
                  </div>
                  <div>
                    <p className="text-sm font-medium text-white">数据设置</p>
                    <p className="mt-1 text-xs text-slate-400">控制默认是否优先请求在线数据。</p>
                  </div>
                </div>
              </div>

              <div className="space-y-4 p-5">
                <OnlineSwitch checked={onlineEnabled} onCheckedChange={setOnlineEnabled} />
                <div className="rounded-2xl border border-white/10 bg-black/20 p-4 text-sm leading-6 text-slate-300">
                  {onlineEnabled ? "当前默认优先走在线数据主链路。" : "当前默认优先走离线/本地链路。"}
                </div>
              </div>
            </div>
          </div>

          <div className="space-y-4">
            <Card className={glassPanelClass}>
              <CardHeader className="p-5">
                <CardTitle className="text-white">角色入口</CardTitle>
                <CardDescription className="text-sm leading-6 text-slate-300">
                  查看当前角色，并快速切换回角色选择页。
                </CardDescription>
              </CardHeader>
              <CardContent className="space-y-4 p-5 pt-0">
                <div className="rounded-2xl border border-white/10 bg-black/20 p-4">
                  <p className="text-xs uppercase tracking-[0.18em] text-slate-500">当前角色</p>
                  <p className="mt-2 text-lg font-medium text-white">{roleLabelMap[currentRole]}</p>
                </div>
                <Button asChild className="w-full rounded-2xl border-white/15 bg-white/10 text-white hover:bg-white/15" variant="outline">
                  <Link to="/role-select">
                    前往角色页
                    <ExternalLink className="h-4 w-4" />
                  </Link>
                </Button>
              </CardContent>
            </Card>

            <Card className={glassPanelClass}>
              <CardHeader className="p-5">
                <CardTitle className="text-white">当前配置</CardTitle>
                <CardDescription className="text-sm leading-6 text-slate-300">
                  这里显示会传入分析请求的关键偏好。
                </CardDescription>
              </CardHeader>
              <CardContent className="space-y-3 p-5 pt-0">
                <div className="rounded-2xl border border-white/10 bg-black/20 p-4 font-mono text-xs text-slate-200">
                  <p>model: "{selectedModel}"</p>
                  <p>online: {onlineEnabled ? "true" : "false"}</p>
                  <p>role: "{currentRole}"</p>
                </div>
                <Button asChild className="w-full rounded-2xl border-white/15 bg-white/10 text-white hover:bg-white/15" variant="outline">
                  <Link to="/analysis">回到分析页</Link>
                </Button>
                <Button asChild className="w-full rounded-2xl border-white/15 bg-white/10 text-white hover:bg-white/15" variant="outline">
                  <Link to="/dashboard">
                    返回首页
                    <RotateCw className="h-4 w-4" />
                  </Link>
                </Button>
              </CardContent>
            </Card>
          </div>
        </CardContent>
      </Card>
    </div>
  );
}
