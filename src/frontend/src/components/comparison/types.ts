export type ComparisonValue = number | null | undefined;

export interface ComparisonTableCompany {
  id: string;
  label: string;
}

export interface ComparisonTableRow {
  id: string;
  label: string;
  unit?: string;
  better?: "higher" | "lower";
  description?: string;
  values: Record<string, ComparisonValue>;
  industryAverage?: ComparisonValue;
  formatValue?: (value: ComparisonValue) => string;
}
