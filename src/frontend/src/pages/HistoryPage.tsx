import { Clock3, History as HistoryIcon, Search, TriangleAlert } from "lucide-react";
import { useEffect, useMemo, useState } from "react";
import { useNavigate } from "react-router-dom";

import {
  deleteHistoryRecord,
  getHistoryDetail,
  getHistoryList,
  toggleHistoryFavorite,
  type HistoryListQuery,
} from "@/api/historyApi";
import { HistoryCard, HistoryDetailPanel } from "@/components/history";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import type { HistoryDetailResponse, HistoryItem, UserType } from "@/types/apiTypes";

const glassCardClass =
  "overflow-hidden rounded-[32px] border border-white/15 bg-white/10 shadow-[0_24px_80px_rgba(15,23,42,0.45)] backdrop-blur-2xl";
const glassPanelClass = "rounded-[28px] border border-white/15 bg-white/8 backdrop-blur-xl";

const roleOptions: Array<{ value: "all" | UserType; label: string }> = [
  { value: "all", label: "全部角色" },
  { value: "investor", label: "投资者" },
  { value: "manager", label: "管理层" },
  { value: "regulator", label: "监管者" },
];

export default function HistoryPage() {
  const navigate = useNavigate();
  const [search, setSearch] = useState("");
  const [roleFilter, setRoleFilter] = useState<"all" | UserType>("all");
  const [favoriteOnly, setFavoriteOnly] = useState(false);
  const [page, setPage] = useState(1);
  const [items, setItems] = useState<HistoryItem[]>([]);
  const [total, setTotal] = useState(0);
  const [loading, setLoading] = useState(true);
  const [message, setMessage] = useState<string | null>(null);
  const [detail, setDetail] = useState<HistoryDetailResponse | null>(null);
  const [busyId, setBusyId] = useState<string | null>(null);

  const pageSize = 8;
  const totalPages = Math.max(Math.ceil(total / pageSize), 1);

  const query = useMemo<HistoryListQuery>(
    () => ({
      page,
      size: pageSize,
      user_type: roleFilter === "all" ? undefined : roleFilter,
      is_favorite: favoriteOnly || undefined,
      search: search.trim() || undefined,
    }),
    [favoriteOnly, page, roleFilter, search],
  );

  useEffect(() => {
    let active = true;

    setLoading(true);
    setMessage(null);

    void getHistoryList(query)
      .then((response) => {
        if (!active) {
          return;
        }

        setItems(response.items);
        setTotal(response.total);
      })
      .catch((error) => {
        if (!active) {
          return;
        }

        setItems([]);
        setTotal(0);
        setMessage(error instanceof Error ? error.message : "历史记录接口暂时不可用。");
      })
      .finally(() => {
        if (active) {
          setLoading(false);
        }
      });

    return () => {
      active = false;
    };
  }, [query]);

  const handleView = async (historyId: string) => {
    setBusyId(historyId);
    try {
      const response = await getHistoryDetail(historyId);
      setDetail(response);
      setMessage(null);
    } catch (error) {
      setMessage(error instanceof Error ? error.message : "历史详情加载失败。");
    } finally {
      setBusyId(null);
    }
  };

  const handleToggleFavorite = async (item: HistoryItem) => {
    setBusyId(item.history_id);
    try {
      await toggleHistoryFavorite(item.history_id, { is_favorite: !item.is_favorite });
      setItems((current) =>
        current.map((entry) =>
          entry.history_id === item.history_id ? { ...entry, is_favorite: !entry.is_favorite } : entry,
        ),
      );
      setMessage(item.is_favorite ? "已取消收藏。" : "已加入收藏。");
    } catch (error) {
      setMessage(error instanceof Error ? error.message : "收藏状态更新失败。");
    } finally {
      setBusyId(null);
    }
  };

  const handleDelete = async (historyId: string) => {
    setBusyId(historyId);
    try {
      await deleteHistoryRecord(historyId);
      setItems((current) => current.filter((item) => item.history_id !== historyId));
      setTotal((current) => Math.max(current - 1, 0));
      setMessage("历史记录已删除。");
      if (detail?.history_id === historyId) {
        setDetail(null);
      }
    } catch (error) {
      setMessage(error instanceof Error ? error.message : "删除历史记录失败。");
    } finally {
      setBusyId(null);
    }
  };

  const handleReanalyze = async (historyId: string) => {
    setBusyId(historyId);
    try {
      const response = detail?.history_id === historyId ? detail : await getHistoryDetail(historyId);
      const searchParams = new URLSearchParams({
        source: "history",
        role: response.user_type,
        user_type: response.user_type,
        query: response.query,
      });

      response.company_codes.forEach((code) => {
        searchParams.append("company_codes", code);
      });

      navigate(`/analysis?${searchParams.toString()}`);
    } catch (error) {
      setMessage(error instanceof Error ? error.message : "重新分析参数获取失败。");
    } finally {
      setBusyId(null);
    }
  };

  return (
    <div className="space-y-6">
      <div className="space-y-3 text-center">
        <Badge className="border border-white/15 bg-white/10 px-3 py-1 text-slate-100 backdrop-blur-md" variant="outline">
          历史记录
        </Badge>
        <div className="space-y-2">
          <h1 className="text-3xl font-semibold tracking-tight text-white md:text-5xl">分析历史</h1>
          <p className="mx-auto max-w-2xl text-sm leading-6 text-slate-300 md:text-base">
            查看往次分析结果、收藏内容，并从历史记录快速发起新一轮分析。
          </p>
        </div>
      </div>

      <Card className={glassCardClass}>
        <CardHeader className="border-b border-white/10 pb-5">
          <div className="flex flex-col gap-4 lg:flex-row lg:items-end lg:justify-between">
            <div className="space-y-3">
              <div className="w-fit rounded-2xl border border-white/15 bg-white/10 p-3 backdrop-blur-md">
                <HistoryIcon className="h-5 w-5 text-blue-200" />
              </div>
              <div>
                <CardTitle className="text-2xl text-white">历史筛选区</CardTitle>
                <CardDescription className="text-sm leading-6 text-slate-300">
                  支持按关键词、角色和收藏状态筛选。
                </CardDescription>
              </div>
            </div>
            <div className="rounded-[24px] border border-amber-300/20 bg-amber-400/10 p-4 text-sm leading-6 text-amber-50">
              当前暂不支持批量清空。
            </div>
          </div>
        </CardHeader>

        <CardContent className="grid gap-4 p-6 xl:grid-cols-[1.1fr_0.9fr]">
          <div className="space-y-4">
            <div className={glassPanelClass}>
              <div className="border-b border-white/10 p-5">
                <p className="text-sm font-medium text-white">筛选栏</p>
                <p className="mt-1 text-xs leading-5 text-slate-400">按条件快速定位历史记录。</p>
              </div>
              <div className="space-y-4 p-5">
                <label className="block space-y-2">
                  <span className="text-sm font-medium text-slate-100">搜索</span>
                  <div className="flex items-center gap-2 rounded-2xl border border-white/15 bg-white/10 px-4 backdrop-blur-md">
                    <Search className="h-4 w-4 text-blue-200" />
                    <input
                      className="h-12 w-full bg-transparent text-sm text-white outline-none placeholder:text-slate-400"
                      placeholder="按企业代码或问题关键词搜索"
                      value={search}
                      onChange={(event) => {
                        setPage(1);
                        setSearch(event.target.value);
                      }}
                    />
                  </div>
                </label>

                <div className="space-y-2">
                  <p className="text-sm font-medium text-slate-100">角色筛选</p>
                  <div className="flex flex-wrap gap-2">
                    {roleOptions.map((option) => (
                      <button
                        key={option.value}
                        className={`rounded-full border px-3 py-1.5 text-xs transition ${
                          option.value === roleFilter
                            ? "border-white/25 bg-white/15 text-white"
                            : "border-white/10 bg-black/20 text-slate-300 hover:bg-white/10 hover:text-white"
                        }`}
                        onClick={() => {
                          setPage(1);
                          setRoleFilter(option.value);
                        }}
                        type="button"
                      >
                        {option.label}
                      </button>
                    ))}
                  </div>
                </div>

                <div className="flex items-center justify-between gap-3 rounded-2xl border border-white/10 bg-black/20 p-4">
                  <div>
                    <p className="text-sm font-medium text-white">仅看收藏</p>
                    <p className="mt-1 text-xs text-slate-400">只显示已收藏的分析记录。</p>
                  </div>
                  <Button className="rounded-full border-white/15 bg-white/10 text-white hover:bg-white/15" onClick={() => setFavoriteOnly((current) => !current)} type="button" variant="outline">
                    {favoriteOnly ? "已开启" : "未开启"}
                  </Button>
                </div>

                <div className="flex items-center justify-between rounded-2xl border border-white/10 bg-black/20 p-4 text-sm text-slate-300">
                  <span>共 {total} 条记录</span>
                  <span>第 {page} / {totalPages} 页</span>
                </div>
              </div>
            </div>

            <div className="space-y-4">
              {loading ? (
                <div className="rounded-[28px] border border-white/15 bg-white/8 p-5 text-sm text-slate-300 backdrop-blur-xl">
                  正在加载历史记录...
                </div>
              ) : items.length === 0 ? (
                <div className="rounded-[28px] border border-white/15 bg-white/8 p-5 text-sm text-slate-300 backdrop-blur-xl">
                  当前筛选条件下没有历史记录。
                </div>
              ) : (
                items.map((item) => (
                  <HistoryCard
                    key={item.history_id}
                    item={item}
                    onView={handleView}
                    onReanalyze={handleReanalyze}
                    onToggleFavorite={handleToggleFavorite}
                    onDelete={handleDelete}
                    busy={busyId === item.history_id}
                  />
                ))
              )}
            </div>

            <div className="flex items-center justify-between gap-3">
              <Button
                className="rounded-full border-white/15 bg-white/10 text-white hover:bg-white/15"
                disabled={page <= 1}
                onClick={() => setPage((current) => Math.max(current - 1, 1))}
                type="button"
                variant="outline"
              >
                上一页
              </Button>
              <Button
                className="rounded-full border-white/15 bg-white/10 text-white hover:bg-white/15"
                disabled={page >= totalPages}
                onClick={() => setPage((current) => Math.min(current + 1, totalPages))}
                type="button"
                variant="outline"
              >
                下一页
              </Button>
            </div>
          </div>

          <div className="space-y-4">
            <Card className={glassPanelClass}>
              <CardHeader className="p-5">
                <div className="flex items-center gap-3">
                  <div className="rounded-2xl border border-white/15 bg-white/10 p-2 backdrop-blur-md">
                    <Clock3 className="h-4 w-4 text-blue-200" />
                  </div>
                  <div>
                    <CardTitle className="text-white">详情与重分析</CardTitle>
                    <CardDescription className="text-sm leading-6 text-slate-300">
                      查看分析详情，并从历史记录快速发起新一轮分析。
                    </CardDescription>
                  </div>
                </div>
              </CardHeader>
              <CardContent className="space-y-4 p-5 pt-0">
                {message ? (
                  <div className="rounded-2xl border border-rose-300/20 bg-rose-400/10 p-4 text-sm leading-6 text-rose-50">
                    <span className="inline-flex items-start gap-2">
                      <TriangleAlert className="mt-0.5 h-4 w-4" />
                      {message}
                    </span>
                  </div>
                ) : null}
                <HistoryDetailPanel detail={detail} onClose={() => setDetail(null)} />
                {!detail ? (
                  <div className="rounded-2xl border border-white/10 bg-black/20 p-4 text-sm leading-6 text-slate-300">
                    从左侧列表选择一条记录后，这里会显示详情；重分析会直接跳转到分析页，并自动预填参数。
                  </div>
                ) : null}
              </CardContent>
            </Card>
          </div>
        </CardContent>
      </Card>
    </div>
  );
}
