import { ArrowRight, ShieldCheck, Sparkles, Telescope } from "lucide-react";
import { Link, useNavigate } from "react-router-dom";
import { useEffect, useMemo, useState } from "react";

import RoleSelector from "@/components/analysis/RoleSelector";
import { readStoredRole, writeStoredRole } from "@/lib/rolePreference";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import type { UserType } from "@/types/apiTypes";

const roleProfiles: Record<
  UserType,
  {
    title: string;
    intro: string;
    focus: string[];
    outputStyle: string;
    recommendedFlow: string;
  }
> = {
  investor: {
    title: "投资者视角",
    intro: "适合快速判断企业的成长性、盈利质量和风险收益比。",
    focus: ["营收增速", "净利润质量", "估值与行业预期"],
    outputStyle: "更强调结论、风险提示和可跟踪指标。",
    recommendedFlow: "建议先进入单企业分析，再查看对比分析。",
  },
  manager: {
    title: "管理者视角",
    intro: "适合从经营效率、成本结构和策略动作切入问题。",
    focus: ["经营健康度", "组织执行效率", "改进建议优先级"],
    outputStyle: "更强调归因、改进动作和阶段性建议。",
    recommendedFlow: "建议先进入分析页，再衔接报告页整理行动方案。",
  },
  regulator: {
    title: "监管者视角",
    intro: "适合识别异常信号、合规风险和潜在外部影响。",
    focus: ["数据异常", "合规与政策风险", "外部冲击因素"],
    outputStyle: "更强调风险分级、证据依据和审查重点。",
    recommendedFlow: "建议先进入分析页，再结合报告页输出审查摘要。",
  },
};

const iconMap: Record<UserType, typeof Telescope> = {
  investor: Telescope,
  manager: Sparkles,
  regulator: ShieldCheck,
};

export default function RoleSelectPage() {
  const navigate = useNavigate();
  const [role, setRole] = useState<UserType>(() => readStoredRole() ?? "investor");

  const profile = useMemo(() => roleProfiles[role], [role]);
  const RoleIcon = iconMap[role];

  useEffect(() => {
    writeStoredRole(role);
  }, [role]);

  const handleContinue = () => {
    writeStoredRole(role);
    navigate(`/analysis?role=${role}`);
  };

  return (
    <div className="space-y-6">
      <div className="space-y-3 text-center">
        <Badge className="border border-white/15 bg-white/10 px-3 py-1 text-slate-100 backdrop-blur-md" variant="outline">
          角色设定
        </Badge>
        <div className="space-y-2">
          <h1 className="text-3xl font-semibold tracking-tight text-white md:text-5xl">角色设定</h1>
          <p className="mx-auto max-w-2xl text-sm leading-6 text-slate-300 md:text-base">
            在进入企业分析之前，先确认当前视角。
          </p>
        </div>
      </div>

      <div className="grid gap-4 xl:grid-cols-[1.1fr_0.9fr]">
        <Card className="overflow-hidden rounded-[32px] border border-white/15 bg-white/10 shadow-[0_24px_80px_rgba(15,23,42,0.45)] backdrop-blur-2xl">
          <CardHeader className="border-b border-white/10 pb-5">
            <CardTitle className="text-2xl text-white">选择当前角色</CardTitle>
            <CardDescription className="text-sm leading-6 text-slate-300">
              选择视角后，分析结果会更贴近当前关注重点。
            </CardDescription>
          </CardHeader>

          <CardContent className="space-y-6 p-6">
            <RoleSelector value={role} onChange={setRole} />

            <div className="rounded-[24px] border border-white/15 bg-black/20 p-5">
              <div className="flex items-start gap-4">
                <div className="rounded-2xl border border-white/15 bg-white/10 p-3 backdrop-blur-md">
                  <RoleIcon className="h-5 w-5 text-blue-200" />
                </div>
                <div className="space-y-2">
                  <p className="text-lg font-medium text-white">{profile.title}</p>
                  <p className="text-sm leading-6 text-slate-300">{profile.intro}</p>
                </div>
              </div>

              <div className="mt-5 grid gap-3 md:grid-cols-3">
                {profile.focus.map((item) => (
                  <div key={item} className="rounded-2xl border border-white/10 bg-white/5 p-4">
                    <p className="text-xs uppercase tracking-[0.18em] text-slate-500">关注重点</p>
                    <p className="mt-2 text-sm text-white">{item}</p>
                  </div>
                ))}
              </div>
            </div>

            <div className="flex flex-wrap gap-3">
              <Button
                onClick={handleContinue}
                className="rounded-full border border-white/20 bg-[linear-gradient(135deg,rgba(96,165,250,0.9),rgba(167,139,250,0.85))] text-white shadow-[0_0_0_1px_rgba(255,255,255,0.08),0_0_30px_rgba(96,165,250,0.28)] hover:scale-[1.01] hover:shadow-[0_0_0_1px_rgba(255,255,255,0.12),0_0_36px_rgba(96,165,250,0.38)]"
              >
                带着这个角色进入分析
                <ArrowRight className="h-4 w-4" />
              </Button>
              <Button asChild className="rounded-full border-white/15 bg-white/10 text-white hover:bg-white/15" variant="outline">
                <Link to="/dashboard">返回仪表盘</Link>
              </Button>
            </div>
          </CardContent>
        </Card>

        <Card className="rounded-[28px] border border-white/15 bg-white/8 backdrop-blur-2xl">
          <CardHeader className="p-5">
            <CardTitle className="text-white">角色概览</CardTitle>
            <CardDescription className="text-sm leading-6 text-slate-300">
              展示当前视角的输出偏好与建议流程。
            </CardDescription>
          </CardHeader>

          <CardContent className="space-y-4 p-5 pt-0">
            <div className="rounded-2xl border border-white/10 bg-black/20 p-4">
              <p className="text-xs uppercase tracking-[0.18em] text-slate-500">输出风格</p>
              <p className="mt-2 text-sm leading-6 text-slate-300">{profile.outputStyle}</p>
            </div>

            <div className="rounded-2xl border border-white/10 bg-black/20 p-4">
              <p className="text-xs uppercase tracking-[0.18em] text-slate-500">推荐流程</p>
              <p className="mt-2 text-sm leading-6 text-slate-300">{profile.recommendedFlow}</p>
            </div>

            <div className="rounded-2xl border border-white/10 bg-black/20 p-4">
              <p className="text-xs uppercase tracking-[0.18em] text-slate-500">当前配置</p>
              <div className="mt-2 space-y-1 font-mono text-xs text-slate-200">
                <p>当前角色: "{role}"</p>
                <p>关注重点: {profile.focus.length} 项</p>
                <p>已保存当前选择</p>
                <p>下一步: 进入企业分析</p>
              </div>
            </div>
          </CardContent>
        </Card>
      </div>
    </div>
  );
}
