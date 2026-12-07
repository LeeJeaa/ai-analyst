import { Wifi, WifiOff } from "lucide-react";

import { cn } from "@/lib/utils";

interface OnlineSwitchProps {
  checked: boolean;
  onCheckedChange: (checked: boolean) => void;
  disabled?: boolean;
  className?: string;
}

export default function OnlineSwitch({ checked, onCheckedChange, disabled = false, className }: OnlineSwitchProps) {
  return (
    <div className={cn("rounded-[24px] border border-white/15 bg-white/8 p-4 backdrop-blur-lg", className)}>
      <div className="flex items-start justify-between gap-4">
        <div className="space-y-1">
          <p className="text-sm font-medium text-white">联网开关</p>
          <p className="text-xs leading-5 text-slate-300">
            {checked ? "优先使用在线数据。" : "当前为离线模式。"}
          </p>
        </div>

        <button
          type="button"
          role="switch"
          aria-checked={checked}
          aria-label="切换联网模式"
          disabled={disabled}
          onClick={() => onCheckedChange(!checked)}
          className={cn(
            "inline-flex h-10 min-w-[92px] items-center justify-between rounded-full border px-3 text-xs font-medium transition",
            checked
              ? "border-emerald-300/30 bg-emerald-400/15 text-emerald-100"
              : "border-white/15 bg-black/20 text-slate-300",
            disabled && "cursor-not-allowed opacity-60",
          )}
        >
          <span>{checked ? "在线" : "离线"}</span>
          <span
            className={cn(
              "inline-flex h-6 w-6 items-center justify-center rounded-full transition",
              checked ? "bg-emerald-300/20 text-emerald-200" : "bg-white/10 text-slate-300",
            )}
          >
            {checked ? <Wifi className="h-3.5 w-3.5" /> : <WifiOff className="h-3.5 w-3.5" />}
          </span>
        </button>
      </div>

      <div className="mt-4 flex flex-wrap gap-2">
        <span className="rounded-full border border-white/10 bg-black/20 px-3 py-1 text-[11px] text-slate-300">在线行情</span>
        <span className="rounded-full border border-white/10 bg-black/20 px-3 py-1 text-[11px] text-slate-300">实时新闻</span>
        <span className="rounded-full border border-white/10 bg-black/20 px-3 py-1 text-[11px] text-slate-300">本地行情</span>
      </div>
    </div>
  );
}
