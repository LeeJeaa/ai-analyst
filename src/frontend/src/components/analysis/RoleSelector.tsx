import { cn } from "@/lib/utils";
import type { UserType } from "@/types/apiTypes";

const roleOptions: Array<{ value: UserType; label: string; hint: string }> = [
  { value: "investor", label: "投资者", hint: "关注投资价值、收益空间与关键风险。" },
  { value: "manager", label: "管理者", hint: "关注经营健康度、行业对标与改进动作。" },
  { value: "regulator", label: "监管者", hint: "关注异常信号、合规风险与审查重点。" },
];

interface RoleSelectorProps {
  value: UserType;
  onChange: (value: UserType) => void;
  disabled?: boolean;
  className?: string;
}

export default function RoleSelector({ value, onChange, disabled = false, className }: RoleSelectorProps) {
  return (
    <div className={cn("space-y-3", className)}>
      <p className="text-sm font-medium text-slate-100">用户类型</p>
      <div className="grid gap-3 md:grid-cols-3">
        {roleOptions.map((option) => {
          const active = value === option.value;

          return (
            <button
              key={option.value}
              type="button"
              disabled={disabled}
              onClick={() => onChange(option.value)}
              className={cn(
                "rounded-2xl border px-4 py-4 text-left backdrop-blur-xl transition",
                active
                  ? "border-white/30 bg-white/16 shadow-[0_0_0_1px_rgba(255,255,255,0.08),0_0_30px_rgba(96,165,250,0.15)]"
                  : "border-white/10 bg-white/6 hover:bg-white/10",
                disabled && "cursor-not-allowed opacity-60",
              )}
            >
              <p className="font-medium text-white">{option.label}</p>
              <p className="mt-1 text-xs leading-5 text-slate-300">{option.hint}</p>
            </button>
          );
        })}
      </div>
    </div>
  );
}
