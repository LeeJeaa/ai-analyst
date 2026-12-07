import { Check, ChevronsUpDown, Search } from "lucide-react";
import { useMemo, useState } from "react";

import type { CompanyCatalogItem } from "@/hooks/useCompanyCatalogV2";
import { cn } from "@/lib/utils";
import { Button } from "@/components/ui/button";
import { Command, CommandEmpty, CommandGroup, CommandInput, CommandItem, CommandList } from "@/components/ui/command";
import { Popover, PopoverContent, PopoverTrigger } from "@/components/ui/popover";

export interface CompanySearchSelectProps {
  companies: CompanyCatalogItem[];
  value?: string | null;
  onChange: (companyCode: string, company: CompanyCatalogItem) => void;
  placeholder?: string;
  disabled?: boolean;
  className?: string;
}

export default function CompanySearchSelect({
  companies,
  value,
  onChange,
  placeholder = "搜索代码、简称或企业名称",
  disabled = false,
  className,
}: CompanySearchSelectProps) {
  const [open, setOpen] = useState(false);

  const selectedCompany = useMemo(
    () => companies.find((company) => company.code === value) ?? null,
    [companies, value],
  );

  return (
    <div className={cn("space-y-3", className)}>
      <Popover open={open} onOpenChange={setOpen}>
        <PopoverTrigger asChild>
          <Button
            disabled={disabled}
            variant="outline"
            className="h-12 w-full justify-between rounded-2xl border-white/15 bg-white/10 px-4 text-left text-slate-100 backdrop-blur-md hover:bg-white/15"
          >
            <span className="flex items-center gap-2 truncate">
              <Search className="h-4 w-4 text-blue-200" />
              {selectedCompany ? `${selectedCompany.name} (${selectedCompany.code})` : placeholder}
            </span>
            <ChevronsUpDown className="h-4 w-4 text-slate-400" />
          </Button>
        </PopoverTrigger>
        <PopoverContent className="w-[var(--radix-popover-trigger-width)] rounded-2xl border-white/15 bg-slate-950/90 p-0 text-white backdrop-blur-xl">
          <Command className="bg-transparent">
            <CommandInput placeholder="输入企业关键词..." className="h-11" />
            <CommandList>
              <CommandEmpty>暂无匹配企业</CommandEmpty>
              <CommandGroup>
                {companies.map((company) => (
                  <CommandItem
                    key={company.code}
                    value={`${company.code} ${company.name} ${company.fullName}`}
                    onSelect={() => {
                      onChange(company.code, company);
                      setOpen(false);
                    }}
                    className="flex items-center justify-between px-3 py-3"
                  >
                    <div className="min-w-0">
                      <p className="truncate text-sm font-medium">{company.name}</p>
                      <p className="truncate text-xs text-slate-400">
                        {company.code} · {company.industry}
                      </p>
                    </div>
                    <Check className={cn("h-4 w-4", value === company.code ? "opacity-100 text-blue-200" : "opacity-0")} />
                  </CommandItem>
                ))}
              </CommandGroup>
            </CommandList>
          </Command>
        </PopoverContent>
      </Popover>
    </div>
  );
}
