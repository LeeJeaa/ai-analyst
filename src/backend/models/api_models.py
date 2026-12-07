"""
A-B integration data models.
"""

from typing import Any, Dict, List, Optional
from pydantic import BaseModel, ConfigDict, Field


# ==========================================
# Financial models
# ==========================================

class FinancialMetrics(BaseModel):
    """Latest financial metrics from B-layer."""

    # base info
    company_code: str
    company_name: Optional[str] = None
    report_year: Optional[int] = None
    report_period: Optional[int] = None  # 1=Q1, 2=H1, 3=Q3, 4=Annual
    report_date: Optional[str] = None

    # income statement
    revenue: Optional[float] = None
    operating_cost: Optional[float] = None
    gross_profit: Optional[float] = None
    operating_profit: Optional[float] = None
    net_profit: Optional[float] = None

    # balance sheet
    total_assets: Optional[float] = None
    current_assets: Optional[float] = None
    inventory: Optional[float] = None
    total_liabilities: Optional[float] = None
    current_liabilities: Optional[float] = None
    total_equity: Optional[float] = None

    # cashflow
    operating_cash_flow: Optional[float] = None
    investing_cash_flow: Optional[float] = None
    financing_cash_flow: Optional[float] = None

    # ratios (decimal style, e.g. 0.2196 = 21.96%)
    gross_margin: Optional[float] = None
    net_margin: Optional[float] = None
    roe: Optional[float] = None
    roa: Optional[float] = None
    debt_ratio: Optional[float] = None
    current_ratio: Optional[float] = None
    quick_ratio: Optional[float] = None
    data_source: Optional[str] = None
    degradation_status: Optional[str] = None
    fallback_used: bool = False
    source_file: Optional[str] = None
    parser_version: Optional[str] = None


# ==========================================
# Research models
# ==========================================

class ResearchSearchQuery(BaseModel):
    """Research search query."""

    query: str = Field(..., description="search query text")
    company_code: Optional[str] = Field(None, description="optional company code")
    top_k: int = Field(10, description="top-k results")


class ResearchReportItem(BaseModel):
    """Research report item (compatible with both old/new contracts)."""

    # v2 compact fields
    report_id: Optional[str] = None
    content: Optional[str] = None
    relevance_score: Optional[float] = None

    # legacy extended fields
    title: str
    author: Optional[str] = None
    date: Optional[str] = None  # backward-compatible alias for publish date
    publish_date: Optional[str] = None  # YYYY-MM
    report_type: Optional[str] = None
    summary: Optional[str] = None
    content_snippet: Optional[str] = None
    similarity_score: Optional[float] = None
    source: Optional[str] = None


class ResearchSearchResult(BaseModel):
    """Research search response."""

    query: str
    total: int
    results: List[ResearchReportItem] = Field(default_factory=list)


# ==========================================
# Online data models
# ==========================================

class RealtimePrice(BaseModel):
    """Realtime price."""

    company_code: str
    company_name: str
    current_price: float
    change_amount: float
    change_percent: float  # decimal format, e.g. 0.0523 = 5.23%
    volume: int
    turnover: float
    update_time: str  # ISO 8601
    data_source: str


class NewsItem(BaseModel):
    """Financial news item."""

    title: str
    summary: str
    source: str
    publish_time: str  # ISO 8601
    url: Optional[str] = None
    sentiment: Optional[str] = None  # positive | neutral | negative


# ==========================================
# File parsing models
# ==========================================

class ParsedFinancialData(BaseModel):
    """Parsed financial data from uploaded files."""

    file_id: str
    company_name: Optional[str] = None
    company_code: Optional[str] = None
    report_year: Optional[int] = None
    report_period: Optional[int] = None  # 1=Q1, 2=Q2, 3=Q3, 4=Annual
    extracted_data: Dict[str, float] = Field(default_factory=dict)
    confidence_score: float = 0.0  # 0-1
    parsing_log: List[str] = Field(default_factory=list)


class FinancialMetricComparisonItem(BaseModel):
    """Single financial metric comparison item."""

    model_config = ConfigDict(extra="allow")

    metric: str
    base_value: Optional[float] = None
    compare_value: Optional[float] = None
    change_amount: Optional[float] = None
    change_percent: Optional[float] = None


class FinancialCompareResult(BaseModel):
    """Financial comparison response."""

    model_config = ConfigDict(extra="allow")

    company_code: str
    company_name: Optional[str] = None
    base_period: Optional[str] = None
    compare_period: Optional[str] = None
    comparisons: List[FinancialMetricComparisonItem] = Field(default_factory=list)
    summary: Optional[Dict[str, Any]] = None


class MacroIndicatorSnapshot(BaseModel):
    """Latest macro indicator snapshot."""

    model_config = ConfigDict(extra="allow")

    value: Optional[float] = None
    indicator_name: Optional[str] = None
    indicator_name_en: Optional[str] = None
    unit: Optional[str] = None
    frequency: Optional[str] = None
    category: Optional[str] = None
    description: Optional[str] = None
    source: Optional[str] = None


class MacroDataLatest(BaseModel):
    """Latest macro data response."""

    model_config = ConfigDict(extra="allow")

    latest_date: Optional[str] = None
    indicators: Dict[str, MacroIndicatorSnapshot] = Field(default_factory=dict)


class QueryHistoryItem(BaseModel):
    """Single history record."""

    id: int
    query_type: str
    query_params: Dict[str, Any]
    result_summary: Optional[Dict[str, Any]] = None
    result_count: Optional[int] = None
    user_id: Optional[str] = None
    query_time: str
    duration_ms: Optional[float] = None
    company_code: Optional[str] = None
    is_favorite: bool = False


class QueryHistoryResponse(BaseModel):
    """History list response."""

    total: int
    histories: List[QueryHistoryItem] = Field(default_factory=list)


class SaveHistoryRequest(BaseModel):
    """History save request."""

    query_type: str
    query_params: Dict[str, Any]
    result_summary: Optional[Dict[str, Any]] = None
    result_count: Optional[int] = None
    user_id: Optional[str] = None
    ip_address: Optional[str] = None
    duration_ms: Optional[float] = None
    company_code: Optional[str] = None


class HistoryDetailResponse(QueryHistoryItem):
    """History detail response."""

    model_config = ConfigDict(extra="allow")


class ResearchReportDetail(BaseModel):
    """Research report detail."""

    model_config = ConfigDict(extra="allow")

    report_id: Optional[str] = None
    title: Optional[str] = None
    source: Optional[str] = None
    content: Optional[str] = None
    summary: Optional[str] = None
    report_type: Optional[str] = None
    publish_date: Optional[str] = None
    company_code: Optional[str] = None
    company_name: Optional[str] = None
    industry: Optional[str] = None
    page_count: Optional[int] = None
    file_path: Optional[str] = None
    sentiment: Optional[str] = None
    key_points: List[str] = Field(default_factory=list)


class ResearchReportList(BaseModel):
    """Research report list response."""

    model_config = ConfigDict(extra="allow")

    total: int = 0
    page: int = 1
    page_size: int = 10
    reports: List[ResearchReportDetail] = Field(default_factory=list)


class QueryHistoryRequest(BaseModel):
    """History query request."""

    query_type: Optional[str] = None
    user_id: Optional[str] = None
    limit: int = 20
    offset: int = 0

