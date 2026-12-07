import { ArrowRight, Clock3, Newspaper, TrendingUp } from "lucide-react";
import { useMemo, useState } from "react";
import { Link } from "react-router-dom";

import { useLatestNewsFeed, useRealtimeMarketSnapshot } from "@/hooks/useMarketData";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";

type FocusCompany = {
  code: string;
  name: string;
  thesis: string;
};

const glassCardClass =
  "overflow-hidden rounded-[32px] border border-white/15 bg-white/10 shadow-[0_24px_80px_rgba(15,23,42,0.45)] backdrop-blur-2xl";
const glassPanelClass = "rounded-[28px] border border-white/15 bg-white/8 backdrop-blur-xl";

const marketFocusCompanies: FocusCompany[] = [
  { code: "002594", name: "比亚迪", thesis: "整车价格带、出口和新品节奏" },
  { code: "300750", name: "宁德时代", thesis: "电池价格、出海和储能兑现" },
  { code: "600104", name: "上汽集团", thesis: "改革进度、自主销量和盈利修复" },
  { code: "002050", name: "三花智控", thesis: "热管理份额、毛利率和现金转换" },
];

function formatPriceChange(changePercent?: number | null) {
  if (typeof changePercent !== "number" || !Number.isFinite(changePercent)) {
    return 0;
  }
  return Math.abs(changePercent) <= 1 ? changePercent * 100 : changePercent;
}

function cleanText(value?: string | null) {
  if (!value) return "";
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

function MarketSnapshotCard({
  company,
  active,
  onSelect,
}: {
  company: FocusCompany;
  active: boolean;
  onSelect: (company: FocusCompany) => void;
}) {
  const marketSnapshot = useRealtimeMarketSnapshot(company.code);
  const changePercent = formatPriceChange(marketSnapshot.data?.change_percent ?? null);
  const positive = changePercent >= 0;
  const companyName = marketSnapshot.data?.company_name ?? company.name;

  return (
    <button
      type="button"
      onClick={() => onSelect(company)}
      className={`rounded-[26px] border p-5 text-left transition ${
        active
          ? "border-sky-300/35 bg-sky-400/12 shadow-[0_0_0_1px_rgba(125,211,252,0.12)]"
          : "border-white/10 bg-black/20 hover:bg-white/10"
      }`}
    >
      <div className="flex items-start justify-between gap-3">
        <div>
          <p className="text-xs uppercase tracking-[0.18em] text-slate-500">市场速览</p>
          <p className="mt-2 text-lg font-semibold text-white">
            {companyName} ({company.code})
          </p>
        </div>
        <Badge className="border border-white/10 bg-white/5 text-slate-200" variant="outline">
          {marketSnapshot.loading ? "加载中" : marketSnapshot.error ? "接口异常" : "实时数据"}
        </Badge>
      </div>

      <p className="mt-3 text-sm leading-6 text-slate-300">关注点：{company.thesis}</p>

      {marketSnapshot.data ? (
        <div className="mt-4 grid gap-3 sm:grid-cols-2">
          <div className="rounded-2xl border border-white/10 bg-white/5 p-4">
            <p className="text-xs text-slate-400">最新价</p>
            <p className="mt-2 text-2xl font-semibold text-white">¥{marketSnapshot.data.current_price.toFixed(2)}</p>
          </div>
          <div className="rounded-2xl border border-white/10 bg-white/5 p-4">
            <p className="text-xs text-slate-400">涨跌幅</p>
            <p className={`mt-2 text-2xl font-semibold ${positive ? "text-emerald-300" : "text-rose-300"}`}>
              {positive ? "+" : ""}
              {changePercent.toFixed(2)}%
            </p>
          </div>
        </div>
      ) : (
        <div className="mt-4 rounded-2xl border border-white/10 bg-white/5 p-4 text-sm leading-6 text-slate-300">
          {marketSnapshot.loading ? "正在拉取实时行情..." : marketSnapshot.error ?? "暂无行情数据。"}
        </div>
      )}

      <div className="mt-4 flex flex-wrap gap-2 text-xs text-slate-400">
        {marketSnapshot.data?.update_time ? (
          <span className="rounded-full border border-white/10 bg-white/5 px-3 py-1">更新时间：{marketSnapshot.data.update_time}</span>
        ) : null}
        {marketSnapshot.data?.data_source ? (
          <span className="rounded-full border border-white/10 bg-white/5 px-3 py-1">来源：{marketSnapshot.data.data_source}</span>
        ) : null}
      </div>
    </button>
  );
}

export default function DashboardPage() {
  const [activeCompanyCode, setActiveCompanyCode] = useState(marketFocusCompanies[0].code);
  const activeCompany = useMemo(
    () => marketFocusCompanies.find((item) => item.code === activeCompanyCode) ?? marketFocusCompanies[0],
    [activeCompanyCode],
  );
  const latestNewsFeed = useLatestNewsFeed(activeCompany.code, 4);

  return (
    <div className="space-y-6">
      <div className="space-y-3 text-center">
        <Badge className="border border-white/15 bg-white/10 px-3 py-1 text-slate-100 backdrop-blur-md" variant="outline">
          首页
        </Badge>
        <div className="space-y-2">
          <h1 className="text-3xl font-semibold tracking-tight text-white md:text-5xl">企业分析中心</h1>
          <p className="mx-auto max-w-2xl text-sm leading-6 text-slate-300 md:text-base">
            从首页直接进入分析、对比、仿真与报告，同时先看几家重点公司的市场速览，不再只固定展示单一企业。
          </p>
        </div>
      </div>

      <Card className={glassCardClass}>
        <CardHeader className="border-b border-white/10 pb-5">
          <div className="flex flex-col gap-5 lg:flex-row lg:items-end lg:justify-between">
            <div className="space-y-4">
              <Badge className="w-fit border-emerald-400/30 bg-emerald-500/10 text-emerald-300" variant="outline">
                快速入口
              </Badge>
              <div className="space-y-2">
                <CardTitle className="text-3xl text-white md:text-4xl">开始分析</CardTitle>
                <CardDescription className="max-w-2xl text-sm leading-6 text-slate-300">
                先看重点企业状态，再跳转到单企业分析、对比分析、情景仿真或报告生成。
                </CardDescription>
              </div>
            </div>

            <div className={`${glassPanelClass} p-4 text-sm leading-6 text-slate-300 lg:min-w-[360px]`}>
              当前市场速览默认覆盖 {marketFocusCompanies.length} 家重点公司，点击任一公司卡片即可切换右侧新闻跟踪对象。
            </div>
          </div>
        </CardHeader>
        <CardContent className="flex flex-wrap gap-3 p-6">
          <Button
            asChild
            className="rounded-full border border-white/20 bg-[linear-gradient(135deg,rgba(96,165,250,0.9),rgba(167,139,250,0.85))] text-white shadow-[0_0_0_1px_rgba(255,255,255,0.08),0_0_30px_rgba(96,165,250,0.28)] hover:scale-[1.01] hover:shadow-[0_0_0_1px_rgba(255,255,255,0.12),0_0_36px_rgba(96,165,250,0.38)]"
          >
            <Link to="/analysis">
              开始分析
              <ArrowRight className="h-4 w-4" />
            </Link>
          </Button>
          <Button asChild className="rounded-full border-white/15 bg-white/10 text-white hover:bg-white/15" variant="outline">
            <Link to="/comparison">打开对比页</Link>
          </Button>
          <Button asChild className="rounded-full border-white/15 bg-white/10 text-white hover:bg-white/15" variant="outline">
            <Link to="/simulation">打开仿真页</Link>
          </Button>
          <Button asChild className="rounded-full border-white/15 bg-white/10 text-white hover:bg-white/15" variant="outline">
            <Link to="/report">打开报告页</Link>
          </Button>
        </CardContent>
      </Card>

      <section className="grid gap-4 xl:grid-cols-[1.15fr_0.85fr]">
        <Card className={glassPanelClass}>
          <CardHeader className="p-5">
            <div className="flex items-center gap-3">
              <div className="rounded-2xl border border-white/15 bg-white/10 p-3 backdrop-blur-md">
                <TrendingUp className="h-5 w-5 text-blue-200" />
              </div>
              <div>
                <CardTitle className="text-white">市场速览</CardTitle>
                <CardDescription className="text-sm leading-6 text-slate-300">
                  重点公司分卡展示，避免首页只固定停留在单一企业。
                </CardDescription>
              </div>
            </div>
          </CardHeader>
          <CardContent className="grid gap-4 p-5 pt-0 md:grid-cols-2">
            {marketFocusCompanies.map((company) => (
              <MarketSnapshotCard
                key={company.code}
                company={company}
                active={company.code === activeCompany.code}
                onSelect={(nextCompany) => setActiveCompanyCode(nextCompany.code)}
              />
            ))}
          </CardContent>
        </Card>

        <Card className={glassPanelClass}>
          <CardHeader className="p-5">
            <div className="flex items-center gap-3">
              <div className="rounded-2xl border border-white/15 bg-white/10 p-3 backdrop-blur-md">
                <Newspaper className="h-5 w-5 text-blue-200" />
              </div>
              <div>
                <CardTitle className="text-white">最新新闻摘要</CardTitle>
                <CardDescription className="text-sm leading-6 text-slate-300">
                  当前跟踪：{activeCompany.name}（{activeCompany.code}）
                </CardDescription>
              </div>
            </div>
          </CardHeader>
          <CardContent className="space-y-3 p-5 pt-0">
            <div className="rounded-2xl border border-white/10 bg-black/20 p-4 text-sm leading-6 text-slate-300">
              <p className="font-medium text-white">当前新闻焦点</p>
              <p className="mt-2">{activeCompany.thesis}</p>
            </div>

            {latestNewsFeed.loading ? (
              <div className="rounded-2xl border border-white/10 bg-black/20 p-4 text-sm text-slate-300">正在获取最新新闻...</div>
            ) : latestNewsFeed.error ? (
              <div className="rounded-2xl border border-rose-300/20 bg-rose-400/10 p-4 text-sm text-rose-50">{latestNewsFeed.error}</div>
            ) : latestNewsFeed.data.length === 0 ? (
              <div className="rounded-2xl border border-white/10 bg-black/20 p-4 text-sm text-slate-300">暂无新闻数据。</div>
            ) : (
              latestNewsFeed.data.map((item) => (
                <div key={`${item.title}-${item.publish_time}`} className="rounded-2xl border border-white/10 bg-black/20 p-4">
                  <div className="flex items-start justify-between gap-3">
                    <p className="text-sm font-medium leading-6 text-white">{cleanText(item.title)}</p>
                    <Badge className="border border-white/10 bg-white/5 text-slate-200" variant="outline">
                      {cleanText(item.sentiment) || "未标注"}
                    </Badge>
                  </div>
                  {item.summary ? <p className="mt-2 text-sm leading-6 text-slate-300">{cleanText(item.summary)}</p> : null}
                  <div className="mt-3 flex flex-wrap items-center gap-2 text-xs text-slate-400">
                    <span className="rounded-full border border-white/10 bg-white/5 px-3 py-1">{cleanText(item.source) || "未知来源"}</span>
                    <span className="inline-flex items-center gap-1 rounded-full border border-white/10 bg-white/5 px-3 py-1">
                      <Clock3 className="h-3 w-3" />
                      {item.publish_time || "时间未返回"}
                    </span>
                  </div>
                </div>
              ))
            )}
          </CardContent>
        </Card>
      </section>
    </div>
  );
}
