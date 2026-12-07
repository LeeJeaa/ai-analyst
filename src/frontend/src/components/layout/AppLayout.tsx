import { BarChart3, FileText, History, LayoutDashboard, Settings2, SlidersHorizontal, Upload } from "lucide-react";
import { NavLink, Outlet } from "react-router-dom";

import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { cn } from "@/lib/utils";

const navigationItems = [
  { to: "/dashboard", label: "仪表盘", icon: LayoutDashboard },
  { to: "/comparison", label: "对比分析", icon: BarChart3 },
  { to: "/simulation", label: "情景仿真", icon: SlidersHorizontal },
  { to: "/history", label: "历史记录", icon: History },
  { to: "/settings", label: "系统设置", icon: Settings2 },
  { to: "/upload", label: "文件上传", icon: Upload },
  { to: "/report", label: "报告生成", icon: FileText },
];

export default function AppLayout() {
  return (
    <div className="relative min-h-screen overflow-hidden bg-slate-950 text-slate-100">
      <div className="absolute inset-0 bg-[radial-gradient(circle_at_18%_18%,rgba(96,165,250,0.24),transparent_24%),radial-gradient(circle_at_82%_16%,rgba(167,139,250,0.16),transparent_20%),radial-gradient(circle_at_50%_100%,rgba(34,197,94,0.12),transparent_28%),linear-gradient(180deg,#020617_0%,#0f172a_100%)]" />
      <div className="absolute inset-0 bg-[linear-gradient(rgba(255,255,255,0.03)_1px,transparent_1px),linear-gradient(90deg,rgba(255,255,255,0.03)_1px,transparent_1px)] bg-[size:24px_24px]" />

      <header className="sticky top-0 z-40 px-4 pt-4">
        <div className="mx-auto max-w-7xl rounded-[32px] border border-white/15 bg-slate-950/45 shadow-[0_24px_80px_rgba(15,23,42,0.4)] backdrop-blur-2xl">
          <div className="flex flex-col gap-4 px-5 py-4 lg:flex-row lg:items-center lg:justify-between">
            <div className="space-y-2">
              <div className="flex items-center gap-2">
                <Badge className="border border-white/15 bg-white/10 px-3 py-1 text-slate-100 backdrop-blur-md" variant="outline">
                  企业分析系统
                </Badge>
              </div>
              <div>
                <p className="text-lg font-semibold tracking-tight text-white">新能源企业智能分析</p>
                <p className="text-sm text-slate-400">覆盖分析、对比、仿真、上传与报告输出。</p>
              </div>
            </div>

            <div className="flex flex-wrap items-center gap-2">
              {navigationItems.map((item) => {
                const Icon = item.icon;

                return (
                  <NavLink
                    key={item.to}
                    className={({ isActive }) =>
                      cn(
                        "inline-flex items-center gap-2 rounded-full border px-4 py-2 text-sm backdrop-blur-xl transition",
                        isActive
                          ? "border-white/25 bg-white/14 text-white shadow-[0_0_0_1px_rgba(255,255,255,0.06),0_0_28px_rgba(96,165,250,0.16)]"
                          : "border-white/10 bg-white/6 text-slate-300 hover:bg-white/10 hover:text-white",
                      )
                    }
                    to={item.to}
                  >
                    <Icon className="h-4 w-4" />
                    {item.label}
                  </NavLink>
                );
              })}

              <Button
                asChild
                className="rounded-full border border-white/20 bg-[linear-gradient(135deg,rgba(96,165,250,0.9),rgba(167,139,250,0.85))] text-white shadow-[0_0_0_1px_rgba(255,255,255,0.08),0_0_30px_rgba(96,165,250,0.28)] hover:scale-[1.01] hover:shadow-[0_0_0_1px_rgba(255,255,255,0.12),0_0_36px_rgba(96,165,250,0.38)]"
              >
                <NavLink to="/analysis">进入分析</NavLink>
              </Button>
            </div>
          </div>
        </div>
      </header>

      <main className="relative mx-auto max-w-7xl px-4 py-8">
        <Outlet />
      </main>
    </div>
  );
}
