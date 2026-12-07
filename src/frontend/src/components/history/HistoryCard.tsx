import { Eye, RefreshCw, Star, Trash2 } from "lucide-react";

import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent } from "@/components/ui/card";
import type { HistoryItem, UserType } from "@/types/apiTypes";

const roleLabelMap: Record<UserType, string> = {
  investor: "投资者",
  manager: "管理层",
  regulator: "监管者",
};

interface HistoryCardProps {
  item: HistoryItem;
  onView: (historyId: string) => void;
  onReanalyze: (historyId: string) => void;
  onToggleFavorite: (item: HistoryItem) => void;
  onDelete: (historyId: string) => void;
  busy?: boolean;
}

export default function HistoryCard({
  item,
  onView,
  onReanalyze,
  onToggleFavorite,
  onDelete,
  busy = false,
}: HistoryCardProps) {
  return (
    <Card className="rounded-[28px] border border-white/15 bg-white/8 backdrop-blur-xl">
      <CardContent className="space-y-4 p-5">
        <div className="flex flex-col gap-3 lg:flex-row lg:items-start lg:justify-between">
          <div className="space-y-2">
            <div className="flex flex-wrap items-center gap-2">
              <Badge className="border border-white/10 bg-white/5 text-slate-200" variant="outline">
                {roleLabelMap[item.user_type]}
              </Badge>
              <Badge className="border border-white/10 bg-white/5 text-slate-200" variant="outline">
                {item.company_codes.join(" / ")}
              </Badge>
              <Badge className="border border-white/10 bg-white/5 text-slate-200" variant="outline">
                {new Date(item.created_at).toLocaleString("zh-CN")}
              </Badge>
            </div>
            <p className="text-lg font-medium text-white">{item.query}</p>
            <p className="text-sm leading-6 text-slate-300">{item.final_conclusion}</p>
          </div>

          <div className="rounded-2xl border border-white/10 bg-black/20 px-4 py-3 text-right">
            <p className="text-xs uppercase tracking-[0.18em] text-slate-500">置信度</p>
            <p className="mt-2 text-2xl font-semibold text-white">{Math.round(item.confidence_score * 100)}%</p>
          </div>
        </div>

        <div className="flex flex-wrap gap-3">
          <Button className="rounded-full border-white/15 bg-white/10 text-white hover:bg-white/15" onClick={() => onView(item.history_id)} type="button" variant="outline" disabled={busy}>
            <Eye className="h-4 w-4" />
            查看详情
          </Button>
          <Button className="rounded-full border-white/15 bg-white/10 text-white hover:bg-white/15" onClick={() => onReanalyze(item.history_id)} type="button" variant="outline" disabled={busy}>
            <RefreshCw className="h-4 w-4" />
            重新分析
          </Button>
          <Button className="rounded-full border-white/15 bg-white/10 text-white hover:bg-white/15" onClick={() => onToggleFavorite(item)} type="button" variant="outline" disabled={busy}>
            <Star className={`h-4 w-4 ${item.is_favorite ? "fill-current text-amber-300" : ""}`} />
            {item.is_favorite ? "取消收藏" : "加入收藏"}
          </Button>
          <Button className="rounded-full border-rose-300/20 bg-rose-400/10 text-rose-50 hover:bg-rose-400/20" onClick={() => onDelete(item.history_id)} type="button" variant="outline" disabled={busy}>
            <Trash2 className="h-4 w-4" />
            删除
          </Button>
        </div>
      </CardContent>
    </Card>
  );
}
