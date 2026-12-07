// Derived from origin/feature/agent docs on 2026-04-05.
// B-C response shapes are intentionally conservative where the contract is not fully frozen.

export type UserType = "investor" | "manager" | "regulator";
export type ModelOption = string;
export type AnalysisStatus = "pending" | "running" | "completed" | "failed";
export type UploadStatus = "uploaded" | "parsing" | "parsed" | "error";
export type RiskLevel = "low" | "medium" | "high";
export type CritiqueSeverity = "critical" | "high" | "medium" | "low";
export type AgentName =
  | "FinancialAgent"
  | "ResearchAgent"
  | "MacroAgent"
  | "JudgeAgent"
  | "CritiqueAgent";

export interface AnalysisSubmitRequest {
  query: string;
  user_type?: UserType;
  company_codes: string[];
  use_online_data?: boolean;
  model?: ModelOption;
  enable_critique?: boolean;
  enable_simulation?: boolean;
  simulation_params?: SimulationParams | null;
  source?: string;
  file_id?: string | null;
}

export interface SimulationParams {
  scenario_name?: string;
  variable?: "revenue_growth" | "cost_change" | "net_margin" | string;
  scenarios?: number[];
  years?: number;
  scenario_level?: string;
}

export interface AnalysisSubmitResponse {
  task_id: string;
  status: AnalysisStatus;
  message: string;
}

export interface AnalysisTaskStatusResponse {
  task_id: string;
  status: AnalysisStatus;
  created_at: string;
  completed_at?: string | null;
}

export interface AnalysisTaskResultResponse {
  task_id: string;
  status: AnalysisStatus;
  result: AnalysisResult;
}

export interface CritiqueIssue {
  id: string;
  question: string;
  severity: CritiqueSeverity;
  suggestion: string;
}

export interface DimensionScore {
  dimension: string;
  score: number;
  weight: number;
  issues: CritiqueIssue[];
}

export interface AgentCritique {
  score: number;
  issues: number;
  critical: number;
  high: number;
  dimension_scores: DimensionScore[];
}

export interface CritiqueReport {
  overall_quality_score: number;
  total_issues?: number;
  total_critical_issues: number;
  total_high_issues: number;
  confidence_adjustment?: number;
  critique_findings?: Array<{
    critique_id: string;
    round: number;
    dimension: string;
    question: string;
    severity: string;
    target_claim?: string;
    resolved?: boolean;
    resolution?: string | null;
  }>;
  agent_critiques: Record<string, AgentCritique>;
  improvement_suggestions: string[];
  recommendations: string[];
}

export interface AnalysisResult {
  task_id?: string;
  status?: AnalysisStatus;
  query?: string;
  company_codes?: string[];
  user_type?: UserType;
  financial_analysis?: unknown;
  research_analysis?: unknown;
  macro_analysis?: unknown;
  judge_decision?: unknown;
  simulation_results?: unknown;
  simulation_summary?: unknown;
  answer?: string;
  final_conclusion: string;
  confidence_score: number;
  critique_report?: CritiqueReport;
  quality_report?: unknown;
  quality_score?: number;
  evidence_chain?: unknown[];
  execution_trace?: unknown[];
  agent_trace?: unknown[];
  created_at?: string;
  completed_at?: string;
  execution_time_ms?: number;
  data_lineage?: {
    primary_mode?: string;
    sources?: string[];
    file_id?: string | null;
    generated_at?: string;
  };
  data_quality?: {
    degradation_status?: "normal" | "degraded";
    fallback_used?: boolean;
    mock_used?: boolean;
    online_data_requested?: boolean;
    warnings?: string[];
  };
  selected_model?: {
    mode?: string;
    model_name?: string;
  };
}

export interface AgentStartEventPayload {
  agent: AgentName | string;
  timestamp: string;
}

export interface AgentCompleteEventPayload {
  agent: AgentName | string;
  output: unknown;
  timestamp: string;
}

export interface CritiqueStartEventPayload {
  round: number;
  timestamp: string;
}

export interface CritiqueFinding {
  dimension: string;
  score: number;
  weight?: number;
  issues?: CritiqueIssue[];
}

export interface CritiqueFindingsEventPayload {
  findings: CritiqueFinding[];
  timestamp: string;
}

export interface QualityReportEventPayload {
  score: number;
  issues: number;
  timestamp: string;
}

export interface AnalysisCompleteEventPayload {
  result: AnalysisResult;
  timestamp: string;
}

export interface AnalysisErrorEventPayload {
  error: string;
  timestamp: string;
}

export type AnalysisSseEventName =
  | "agent_start"
  | "agent_complete"
  | "critique_start"
  | "critique_findings"
  | "quality_report"
  | "complete"
  | "error";

export type AnalysisSseEvent =
  | { event: "agent_start"; data: AgentStartEventPayload }
  | { event: "agent_complete"; data: AgentCompleteEventPayload }
  | { event: "critique_start"; data: CritiqueStartEventPayload }
  | { event: "critique_findings"; data: CritiqueFindingsEventPayload }
  | { event: "quality_report"; data: QualityReportEventPayload }
  | { event: "complete"; data: AnalysisCompleteEventPayload }
  | { event: "error"; data: AnalysisErrorEventPayload };

export interface ParsedFinancialData {
  file_id: string;
  company_name?: string;
  company_code?: string;
  report_year?: number;
  report_period?: number;
  extracted_data: Record<string, number>;
  confidence_score: number;
  parsing_log: string[];
}

export interface UploadResponse {
  file_id: string;
  filename: string;
  status: UploadStatus;
  parsed_data?: ParsedFinancialData;
  message: string;
}

export interface ParseStatusResponse {
  file_id: string;
  status: UploadStatus;
  progress: number;
  parsed_data?: ParsedFinancialData | null;
  error_message?: string | null;
}

export type UploadResultResponse = ParsedFinancialData;

export interface UploadedFileAnalysisRequest {
  file_id: string;
  query: string;
  user_type?: UserType;
  model?: ModelOption;
}

export interface SaveHistoryRequest {
  user_id?: number;
  idempotency_key?: string;
  query: string;
  company_codes: string[];
  user_type: UserType;
  result: AnalysisResult;
}

export interface SaveHistoryResponse {
  history_id: string;
  message: string;
}

export interface HistoryItem {
  history_id: string;
  query: string;
  company_codes: string[];
  user_type: UserType;
  final_conclusion: string;
  confidence_score: number;
  created_at: string;
  is_favorite: boolean;
}

export interface HistoryListResponse {
  total: number;
  page: number;
  size: number;
  total_pages?: number;
  items: HistoryItem[];
}

export interface HistoryDetailResponse {
  history_id: string;
  query: string;
  company_codes: string[];
  user_type: UserType;
  result: AnalysisResult;
  created_at: string;
  updated_at?: string;
  is_favorite: boolean;
  tags?: string[];
  notes?: string;
}

export type HistoryFavoritesResponse = HistoryListResponse;

export interface HistoryReanalyzeResponse {
  query: string;
  company_codes: string[];
  user_type: UserType;
}

export interface ToggleFavoriteRequest {
  is_favorite: boolean;
}

export interface ModelInfo {
  id: string;
  name: string;
  description: string;
  parameters?: string;
  avg_response_time?: number;
  accuracy_score?: number;
  is_available: boolean;
}

export interface ModelsResponse {
  models: ModelInfo[];
}

export interface CurrentModelResponse {
  mode: string;
  model_name: string;
  description: string;
  status: string;
}

export interface SelectModelResponse {
  success: boolean;
  message: string;
  data: {
    current_model: {
      mode: string;
      model_name: string;
      description?: string;
      status?: string;
    };
  };
}

export interface RealtimePrice {
  company_code: string;
  company_name: string;
  current_price: number;
  change_amount: number;
  change_percent: number;
  volume: number;
  turnover: number;
  update_time: string;
  data_source: string;
}

export interface NewsItem {
  title: string;
  summary: string;
  source: string;
  publish_time: string;
  url?: string | null;
  sentiment?: string | null;
}

export interface ApiErrorBody {
  code?: string | number;
  message?: string;
  detail?: string;
}

export interface ApiErrorResponse {
  code?: string | number;
  message?: string;
  detail?: string;
  data?: unknown;
  error?: ApiErrorBody | null;
}

// Provisional: the frozen doc defines the query parameters for /api/v1/companies
// but does not fully pin the response payload shape.
export interface CompanySummary {
  code: string;
  name: string;
  full_name?: string;
  industry?: string;
}

export interface CompaniesQuery {
  industry?: string;
  keyword?: string;
  page?: number;
  size?: number;
}

export interface CompaniesResponse {
  total?: number;
  page?: number;
  size?: number;
  items: CompanySummary[];
}

export interface LatestNewsQuery {
  company_code?: string;
  limit?: number;
}

export interface FinancialHistoryQuery {
  metrics?: string[];
  start_date?: string;
  end_date?: string;
}

export interface FinancialCompareQuery {
  metrics?: string[];
  base_period: string;
  compare_period: string;
}

export interface FinancialHistoryItem {
  date?: string;
  report_date?: string;
  company_code?: string;
  company_name?: string;
  report_year?: number;
  report_period?: string | number;
  revenue?: number;
  gross_profit?: number;
  gross_margin?: number;
  net_profit?: number;
  total_assets?: number;
  total_liabilities?: number;
  total_equity?: number;
  roe?: number;
  debt_ratio?: number;
}

export interface FinancialHistoryResponse {
  company_code: string;
  total: number;
  data: FinancialHistoryItem[];
}

export interface FinancialMetricComparisonItem {
  metric: string;
  base_value?: number | null;
  compare_value?: number | null;
  change_amount?: number | null;
  change_percent?: number | null;
}

export interface FinancialCompareResponse {
  company_code: string;
  company_name?: string;
  base_period: string;
  compare_period: string;
  comparisons: FinancialMetricComparisonItem[];
  summary?: {
    base_label?: string;
    compare_label?: string;
    improved_metrics?: number;
    deteriorated_metrics?: number;
    [key: string]: unknown;
  };
}

export interface LatestFinancialMetricsResponse {
  company_code: string;
  company_name?: string;
  report_year?: number;
  report_period?: string | number;
  report_date?: string;
  revenue?: number;
  net_profit?: number;
  gross_profit?: number;
  gross_margin?: number;
  operating_profit?: number;
  total_assets?: number;
  total_liabilities?: number;
  total_equity?: number;
  roe?: number;
  roa?: number;
  debt_ratio?: number;
  current_ratio?: number;
  data_source?: string;
  degradation_status?: "normal" | "degraded" | string;
  fallback_used?: boolean;
  source_file?: string;
  parser_version?: string;
}

export interface ResearchReportDetailItem {
  report_id?: string;
  title?: string;
  source?: string;
  summary?: string;
  publish_date?: string;
  company_code?: string;
  company_name?: string;
  report_type?: string;
  file_path?: string;
}

export interface ResearchReportListResponse {
  total: number;
  page: number;
  page_size: number;
  reports: ResearchReportDetailItem[];
}

export interface MacroIndicatorSnapshotResponse {
  value?: number;
  indicator_name?: string;
  indicator_name_en?: string;
  unit?: string;
  frequency?: string;
  category?: string;
  description?: string;
  source?: string;
}

export interface MacroLatestResponse {
  latest_date?: string;
  indicators: Record<string, MacroIndicatorSnapshotResponse>;
}
