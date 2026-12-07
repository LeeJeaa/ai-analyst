import { Gauge, Zap } from "lucide-react";

import { cn } from "@/lib/utils";
import type { ModelInfo, ModelOption } from "@/types/apiTypes";

interface ModelSelectorProps {
  models: ModelInfo[];
  value: ModelOption;
  onChange: (value: ModelOption) => void;
  disabled?: boolean;
  className?: string;
}

const fallbackDescriptions: Record<ModelOption, string> = {
  fast: "响应更快，适合快速预览、试跑和日常问答。",
  precise: "分析更深，适合正式结论、复杂问题和报告生成。",
};

const iconByModel: Record<string, typeof Zap> = {
  fast: Zap,
  precise: Gauge,
};

function getModelBadgeLabel(modelId: string) {
  if (modelId === "fast") return "快速模式";
  if (modelId === "precise") return "精准模式";
  return "自定义模型";
}

export default function ModelSelector({ models, value, onChange, disabled = false, className }: ModelSelectorProps) {
  return (
    <div className={cn("space-y-3", className)}>
      <p className="text-sm font-medium text-slate-100">模型选择</p>
      <div className="grid gap-3 md:grid-cols-2">
        {models.map((model) => {
          const modelOption = String(model.id);
          const active = value === modelOption;
          const Icon = iconByModel[modelOption] ?? Zap;

          return (
            <button
              key={model.id}
              type="button"
              disabled={disabled || !model.is_available}
              onClick={() => onChange(modelOption)}
              className={cn(
                "rounded-2xl border p-4 text-left backdrop-blur-xl transition",
                active
                  ? "border-white/30 bg-white/16 shadow-[0_0_0_1px_rgba(255,255,255,0.08),0_0_30px_rgba(96,165,250,0.15)]"
                  : "border-white/10 bg-white/6 hover:bg-white/10",
                (disabled || !model.is_available) && "cursor-not-allowed opacity-60",
              )}
            >
              <div className="flex items-start justify-between gap-3">
                <div className="rounded-2xl border border-white/15 bg-white/10 p-2 backdrop-blur-md">
                  <Icon className="h-4 w-4 text-blue-200" />
                </div>
                <span className="rounded-full border border-white/10 bg-black/20 px-3 py-1 text-[11px] text-slate-300">
                  {getModelBadgeLabel(modelOption)}
                </span>
              </div>

              <p className="mt-4 text-base font-medium text-white">{model.name}</p>
              <p className="mt-2 text-xs leading-5 text-slate-300">
                {model.description || fallbackDescriptions[modelOption] || "后端返回的可用模型。"}
              </p>

              <div className="mt-4 flex flex-wrap gap-2 text-[11px] text-slate-300">
                {model.parameters ? (
                  <span className="rounded-full border border-white/10 bg-black/20 px-3 py-1">{model.parameters}</span>
                ) : null}
                <span className="rounded-full border border-white/10 bg-black/20 px-3 py-1">
                  {model.is_available ? "可用" : "不可用"}
                </span>
                {typeof model.avg_response_time === "number" ? (
                  <span className="rounded-full border border-white/10 bg-black/20 px-3 py-1">
                    预计 {model.avg_response_time.toFixed(1)}s
                  </span>
                ) : null}
              </div>
            </button>
          );
        })}
      </div>
    </div>
  );
}
