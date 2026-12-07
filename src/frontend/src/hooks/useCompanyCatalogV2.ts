import { useEffect, useMemo, useState } from "react";

import { getCompanies } from "@/api/dataApi";
import type { CompanySummary } from "@/types/apiTypes";

export interface CompanyCatalogItem {
  code: string;
  name: string;
  fullName: string;
  industry: string;
}

const fallbackCompanyCatalog: CompanyCatalogItem[] = [
  { code: "002594", name: "比亚迪", fullName: "比亚迪股份有限公司", industry: "新能源整车" },
  { code: "300750", name: "宁德时代", fullName: "宁德时代新能源科技股份有限公司", industry: "动力电池" },
  { code: "000625", name: "长安汽车", fullName: "重庆长安汽车股份有限公司", industry: "整车制造" },
  { code: "601633", name: "长城汽车", fullName: "长城汽车股份有限公司", industry: "整车制造" },
  { code: "601238", name: "广汽集团", fullName: "广州汽车集团股份有限公司", industry: "整车制造" },
  { code: "600104", name: "上汽集团", fullName: "上海汽车集团股份有限公司", industry: "整车制造" },
  { code: "600418", name: "江淮汽车", fullName: "安徽江淮汽车集团股份有限公司", industry: "整车制造" },
  { code: "601127", name: "赛力斯", fullName: "赛力斯集团股份有限公司", industry: "新能源整车" },
  { code: "002050", name: "三花智控", fullName: "浙江三花智能控制股份有限公司", industry: "汽车零部件" },
  { code: "300124", name: "汇川技术", fullName: "深圳市汇川技术股份有限公司", industry: "电驱系统" },
  { code: "601689", name: "拓普集团", fullName: "宁波拓普集团股份有限公司", industry: "汽车零部件" },
  { code: "002126", name: "银轮股份", fullName: "浙江银轮机械股份有限公司", industry: "汽车零部件" },
  { code: "300207", name: "欣旺达", fullName: "欣旺达电子股份有限公司", industry: "动力电池" },
  { code: "688567", name: "孚能科技", fullName: "孚能科技（赣州）股份有限公司", industry: "动力电池" },
  { code: "002074", name: "国轩高科", fullName: "国轩高科股份有限公司", industry: "动力电池" },
  { code: "300014", name: "亿纬锂能", fullName: "惠州亿纬锂能股份有限公司", industry: "动力电池" },
  { code: "002709", name: "天赐材料", fullName: "广州天赐高新材料股份有限公司", industry: "电解液" },
];

function normalizeCompany(item: CompanySummary): CompanyCatalogItem | null {
  const code = item.code.trim();
  const name = item.name.trim();

  if (!code || !name) {
    return null;
  }

  return {
    code,
    name,
    fullName: item.full_name?.trim() || name,
    industry: item.industry?.trim() || "未分类",
  };
}

function mergeCompanyCatalog(primary: CompanyCatalogItem[], fallback: CompanyCatalogItem[]) {
  const merged: CompanyCatalogItem[] = [];
  const seen = new Set<string>();
  const fallbackByCode = new Map(fallback.map((item) => [item.code, item]));

  const pushItem = (item: CompanyCatalogItem) => {
    if (seen.has(item.code)) {
      return;
    }

    const fallbackItem = fallbackByCode.get(item.code);
    merged.push({
      code: item.code,
      name: item.name || fallbackItem?.name || item.code,
      fullName: item.fullName || fallbackItem?.fullName || item.name || item.code,
      industry: item.industry || fallbackItem?.industry || "未分类",
    });
    seen.add(item.code);
  };

  primary.forEach(pushItem);
  fallback.forEach(pushItem);

  return merged;
}

function getErrorMessage(error: unknown) {
  return error instanceof Error && error.message ? error.message : "企业列表接口暂时不可用，已回退到本地目录。";
}

export function useCompanyCatalog(size = 300) {
  const [remoteCompanies, setRemoteCompanies] = useState<CompanyCatalogItem[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    let active = true;

    void getCompanies({ page: 1, size })
      .then((response) => {
        if (!active) {
          return;
        }

        const normalized = response.items
          .map((item) => normalizeCompany(item))
          .filter((item): item is CompanyCatalogItem => item !== null);

        setRemoteCompanies(normalized);
        setError(null);
      })
      .catch((fetchError) => {
        if (!active) {
          return;
        }

        setRemoteCompanies([]);
        setError(getErrorMessage(fetchError));
      })
      .finally(() => {
        if (active) {
          setLoading(false);
        }
      });

    return () => {
      active = false;
    };
  }, [size]);

  const companies = useMemo(
    () => mergeCompanyCatalog(remoteCompanies, fallbackCompanyCatalog),
    [remoteCompanies],
  );

  return {
    companies,
    loading,
    error,
    source: remoteCompanies.length > 0 ? ("api" as const) : ("fallback" as const),
  };
}
