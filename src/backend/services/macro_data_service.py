"""宏观数据服务实现。"""

import hashlib
import json
import logging
import os
from pathlib import Path
from datetime import datetime
from typing import Any, Dict, List, Optional, Tuple

import pandas as pd

from .exceptions import MacroDataNotFoundError, OnlineDataError
from .infrastructure.http_client import without_proxy_env

logger = logging.getLogger(__name__)


def _load_use_mock() -> bool:
    env_value = os.getenv("USE_MOCK")
    if env_value is None:
        env_file = Path(__file__).resolve().parents[3] / ".env"
        if env_file.exists():
            for line in env_file.read_text(encoding="utf-8").splitlines():
                if line.startswith("USE_MOCK="):
                    env_value = line.split("=", 1)[1].strip()
                    break
    return str(env_value or "False").lower() in ("true", "1", "yes", "t")


USE_MOCK = _load_use_mock()


class MacroDataService:
    """宏观数据服务，提供查询、批量获取和相关性分析能力。"""

    ONLINE_IMPLEMENTED_INDICATORS = {"CPI", "PPI", "interest_rate"}
    CACHE_VERSION = 1

    INDICATOR_DEFINITIONS: Dict[str, Dict[str, str]] = {
        "CPI": {
            "indicator_name": "居民消费价格指数",
            "indicator_name_en": "Consumer Price Index",
            "unit": "%",
            "frequency": "monthly",
            "category": "价格",
            "description": "反映居民家庭购买消费商品及服务的价格水平变动情况",
            "source": "国家统计局",
        },
        "PPI": {
            "indicator_name": "工业生产者出厂价格指数",
            "indicator_name_en": "Producer Price Index",
            "unit": "%",
            "frequency": "monthly",
            "category": "价格",
            "description": "反映工业企业产品第一次出售时的出厂价格变动趋势",
            "source": "国家统计局",
        },
        "interest_rate": {
            "indicator_name": "贷款市场报价利率",
            "indicator_name_en": "Loan Prime Rate",
            "unit": "%",
            "frequency": "monthly",
            "category": "货币",
            "description": "1年期 LPR 利率",
            "source": "中国人民银行",
        },
        "GDP": {
            "indicator_name": "国内生产总值",
            "indicator_name_en": "Gross Domestic Product",
            "unit": "万亿元",
            "frequency": "quarterly",
            "category": "增长",
            "description": "国内生产总值季度数据",
            "source": "国家统计局",
        },
        "M2": {
            "indicator_name": "广义货币供应量",
            "indicator_name_en": "Broad Money Supply",
            "unit": "%",
            "frequency": "monthly",
            "category": "货币",
            "description": "广义货币供应量增速",
            "source": "中国人民银行",
        },
        "PMI": {
            "indicator_name": "制造业采购经理指数",
            "indicator_name_en": "Purchasing Managers Index",
            "unit": "指数",
            "frequency": "monthly",
            "category": "景气度",
            "description": "反映制造业景气水平",
            "source": "国家统计局",
        },
    }

    def get_indicator_list(self) -> List[Dict[str, Any]]:
        return [
            {
                "indicator_code": code,
                "online_supported": code in self.ONLINE_IMPLEMENTED_INDICATORS,
                **meta,
            }
            for code, meta in self.INDICATOR_DEFINITIONS.items()
        ]

    def get_latest_macro_data(self, indicators: List[str]) -> Dict[str, Any]:
        self._validate_indicator_codes(indicators)
        latest_date = datetime.now().replace(day=1).strftime("%Y-%m-%d")

        if USE_MOCK:
            result: Dict[str, Any] = {
                "latest_date": latest_date,
                "indicators": {},
                "data_source": "mock",
            }
            for code in indicators:
                meta = self.INDICATOR_DEFINITIONS[code]
                series = self._build_mock_macro_series(code, latest_date, latest_date, meta)
                points = series.get("data_points", [])
                latest_value = points[-1]["value"] if points else None
                result["indicators"][code] = {
                    "value": latest_value,
                    **meta,
                }
            return result

        self._ensure_online_supported(indicators)
        result: Dict[str, Any] = {
            "latest_date": latest_date,
            "indicators": {},
            "data_source": "online",
        }
        for code in indicators:
            meta = self.INDICATOR_DEFINITIONS[code]
            series = self.get_macro_data(code, latest_date, latest_date)
            points = series.get("data_points", [])
            if not points:
                raise MacroDataNotFoundError(f"宏观指标 {code} 缺少最新数据")
            result["indicators"][code] = {
                "value": points[-1]["value"],
                **meta,
            }

        return result

    def query_macro_data(self, indicators: List[str], period: Tuple[str, str]) -> pd.DataFrame:
        self._validate_indicator_codes(indicators)

        start_date = datetime.strptime(period[0], "%Y-%m-%d").date()
        end_date = datetime.strptime(period[1], "%Y-%m-%d").date()
        if start_date > end_date:
            raise MacroDataNotFoundError("开始日期不能晚于结束日期")

        dates = []
        current = start_date.replace(day=1)
        while current <= end_date:
            dates.append(current.strftime("%Y-%m-%d"))
            if current.month == 12:
                current = current.replace(year=current.year + 1, month=1)
            else:
                current = current.replace(month=current.month + 1)

        if USE_MOCK:
            return self._build_mock_macro_data(indicators, dates)

        self._ensure_online_supported(indicators)
        cached = self._read_cached_macro_frame(indicators, period[0], period[1])
        if cached is not None:
            return cached

        df = self._fetch_macro_akshare(indicators, dates)
        self._write_cached_macro_frame(indicators, period[0], period[1], df)
        return df

    def get_macro_data(self, indicator_code: str, start_date: str, end_date: str) -> Dict[str, Any]:
        indicator = self.INDICATOR_DEFINITIONS.get(indicator_code)
        if not indicator:
            raise MacroDataNotFoundError(f"不支持的宏观指标: {indicator_code}")

        if USE_MOCK:
            return self._build_mock_macro_series(indicator_code, start_date, end_date, indicator)

        self._ensure_online_supported([indicator_code])
        df = self.query_macro_data([indicator_code], (start_date, end_date))
        if df is None or df.empty or indicator_code not in df.columns:
            raise MacroDataNotFoundError(
                f"宏观指标 {indicator_code} 在 {start_date} ~ {end_date} 区间无可用数据"
            )

        return self._series_from_dataframe(
            df,
            indicator_code,
            start_date,
            end_date,
            "mock" if USE_MOCK else "online",
        )

    def _series_from_dataframe(
        self,
        df: pd.DataFrame,
        indicator_code: str,
        start_date: str,
        end_date: str,
        data_source: str,
    ) -> Dict[str, Any]:
        indicator = self.INDICATOR_DEFINITIONS[indicator_code]
        clean_df = df[["date", indicator_code]].copy().dropna(subset=[indicator_code])
        if clean_df.empty:
            raise MacroDataNotFoundError(
                f"宏观指标 {indicator_code} 在 {start_date} ~ {end_date} 区间无可用数据"
            )

        values = clean_df[indicator_code].tolist()
        dates = clean_df["date"].tolist()
        data_points: List[Dict[str, Any]] = []
        for idx, value in enumerate(values):
            prev_value = values[idx - 1] if idx > 0 else None
            mom_growth = None
            if prev_value not in (None, 0):
                mom_growth = (float(value) - float(prev_value)) / abs(float(prev_value))

            data_points.append(
                {
                    "data_date": str(dates[idx]),
                    "value": float(value),
                    "yoy_growth": None,
                    "mom_growth": mom_growth,
                }
            )

        return {
            "indicator": {"indicator_code": indicator_code, **indicator},
            "data_points": data_points,
            "start_date": start_date,
            "end_date": end_date,
            "data_source": data_source,
        }

    def get_multiple_indicators(
        self,
        indicator_codes: List[str],
        start_date: str,
        end_date: str,
    ) -> Dict[str, Dict[str, Any]]:
        self._validate_indicator_codes(indicator_codes)
        if USE_MOCK:
            return {
                code: self.get_macro_data(code, start_date, end_date)
                for code in indicator_codes
            }

        self._ensure_online_supported(indicator_codes)
        df = self.query_macro_data(indicator_codes, (start_date, end_date))
        return {
            code: self._series_from_dataframe(df, code, start_date, end_date, "online")
            for code in indicator_codes
        }

    @staticmethod
    def _company_metric_candidates_for_indicator(indicator_code: str) -> List[str]:
        metric_map = {
            "CPI": ["revenue", "net_profit"],
            "PPI": ["operating_cost", "gross_profit", "net_profit", "revenue"],
            "interest_rate": ["net_profit", "operating_cash_flow", "revenue"],
        }
        return metric_map.get(indicator_code, ["revenue"])

    @staticmethod
    def _series_changes(values: List[float]) -> List[float]:
        changes: List[float] = []
        for index in range(1, len(values)):
            previous = values[index - 1]
            current = values[index]
            if previous in (None, 0):
                continue
            changes.append((float(current) - float(previous)) / abs(float(previous)))
        return changes

    @staticmethod
    def _period_to_month(value: Any) -> str:
        text = str(value or "").strip().upper()
        if text in {"4", "Q4", "FY", "A"} or "年报" in text:
            return "12"
        if text in {"3", "Q3"} or "三季" in text:
            return "09"
        if text in {"2", "Q2", "H1"} or "半年" in text or "中报" in text:
            return "06"
        if text in {"1", "Q1"} or "一季" in text:
            return "03"
        return "12"

    @classmethod
    def _financial_row_date_key(cls, row: Any) -> str:
        year = row.get("report_year") if hasattr(row, "get") else None
        if year not in (None, ""):
            try:
                return f"{int(year):04d}-{cls._period_to_month(row.get('report_period'))}"
            except (TypeError, ValueError):
                pass

        for field in ("date", "report_date", "data_date"):
            value = row.get(field) if hasattr(row, "get") else None
            parsed = cls._parse_datetime_value(value)
            if parsed is not None:
                return parsed.strftime("%Y-%m")
            text = str(value or "").strip()
            if len(text) >= 7 and text[:4].isdigit():
                return text[:7]
        return ""

    @staticmethod
    def _sort_financial_frame(financial_df: pd.DataFrame) -> pd.DataFrame:
        if {"report_year", "report_period"}.issubset(financial_df.columns):
            sortable = financial_df.copy()
            sortable["_sort_year"] = pd.to_numeric(sortable["report_year"], errors="coerce").fillna(0)
            sortable["_sort_period"] = sortable["report_period"].apply(
                lambda value: int(MacroDataService._period_to_month(value))
            )
            return sortable.sort_values(["_sort_year", "_sort_period"])
        for column in ("date", "report_date", "data_date"):
            if column in financial_df.columns:
                return financial_df.sort_values(column)
        return financial_df

    def calculate_correlation(
        self,
        company_code: str,
        indicators: List[str],
        start_date: str,
        end_date: str,
        preloaded_macro_series: Optional[Dict[str, Dict[str, Any]]] = None,
    ) -> Dict[str, Any]:
        from src.backend.tools.macro_analyzer import MacroAnalyzer
        from src.backend.services.ab_interface import query_financial_data

        self._validate_indicator_codes(indicators)

        if USE_MOCK:
            return self._build_mock_correlation(company_code, indicators, start_date, end_date)

        series_map = preloaded_macro_series or self.get_multiple_indicators(indicators, start_date, end_date)
        metric_codes = sorted(
            {
                metric
                for indicator in indicators
                for metric in self._company_metric_candidates_for_indicator(indicator)
            }
        )
        financial_cache: Dict[str, pd.DataFrame] = {}
        for metric in metric_codes:
            try:
                financial_cache[metric] = query_financial_data(
                    company_code=company_code,
                    metrics=[metric],
                    period=(start_date, end_date),
                )
            except Exception as exc:
                logger.warning("Skip financial metric %s for %s: %s", metric, company_code, exc)
                financial_cache[metric] = pd.DataFrame()
        correlations: List[Dict[str, Any]] = []

        for code, series in series_map.items():
            macro_lookup = {
                str(point.get("data_date"))[:7]: float(point.get("value"))
                for point in series.get("data_points", [])
                if point.get("value") is not None
            }
            selected_metric: Optional[str] = None
            observations: List[Dict[str, float]] = []
            company_series: List[float] = []
            macro_series: List[float] = []
            use_change_series = False

            for metric in self._company_metric_candidates_for_indicator(code):
                financial_df = financial_cache.get(metric)
                if financial_df is None:
                    continue
                if financial_df.empty or metric not in financial_df.columns:
                    continue

                candidate_observations: List[Dict[str, float]] = []
                ordered_financial = self._sort_financial_frame(financial_df)
                for _, row in ordered_financial.iterrows():
                    date_key = self._financial_row_date_key(row)
                    if not date_key:
                        continue
                    company_value = row.get(metric)
                    macro_value = macro_lookup.get(date_key)
                    if pd.isna(company_value) or macro_value is None:
                        continue
                    candidate_observations.append(
                        {
                            "date": date_key,
                            "company_value": float(company_value),
                            "macro_value": float(macro_value),
                        }
                    )

                if len(candidate_observations) < 3:
                    continue

                company_levels = [item["company_value"] for item in candidate_observations]
                macro_levels = [item["macro_value"] for item in candidate_observations]
                candidate_company_series = company_levels
                candidate_macro_series = macro_levels
                candidate_change_series = self._series_changes(company_levels)
                candidate_macro_changes = self._series_changes(macro_levels)
                candidate_use_change_series = (
                    len(candidate_change_series) >= 2
                    and len(candidate_macro_changes) >= 2
                    and len(candidate_change_series) == len(candidate_macro_changes)
                )
                if candidate_use_change_series:
                    candidate_company_series = candidate_change_series
                    candidate_macro_series = candidate_macro_changes

                if len(candidate_company_series) < 2:
                    continue

                selected_metric = metric
                observations = candidate_observations
                company_series = candidate_company_series
                macro_series = candidate_macro_series
                use_change_series = candidate_use_change_series
                break

            if not selected_metric or len(company_series) < 2 or len(macro_series) < 2:
                logger.warning("Skip macro correlation for %s %s due to insufficient aligned observations", company_code, code)
                continue

            corr = MacroAnalyzer.calculate_correlation(macro_series, company_series)
            interpretation, strength = MacroAnalyzer.interpret_correlation(corr)
            impact = MacroAnalyzer.determine_impact(corr, code)
            correlations.append(
                {
                    "indicator": code,
                    "correlation": corr,
                    "interpretation": interpretation,
                    "impact": impact,
                    "strength": strength,
                    "company_metric": selected_metric,
                    "observation_count": len(company_series),
                    "methodology": "aligned_change" if use_change_series else "aligned_level",
                    "aligned_periods": [item["date"] for item in observations[-len(company_series):]],
                }
            )

        if not correlations:
            raise MacroDataNotFoundError(f"企业 {company_code} 缺少足够的真实财务序列用于宏观相关性分析")

        return {
            "company_code": company_code,
            "correlations": correlations,
            "analysis_period": f"{start_date} 至 {end_date}",
            "data_source": "online_macro+company_financial_history",
        }

    @classmethod
    def _macro_cache_dir(cls) -> Path:
        configured = os.getenv("MACRO_CACHE_DIR")
        cache_dir = Path(configured) if configured else Path(__file__).resolve().parents[3] / "data" / "cache" / "macro"
        cache_dir.mkdir(parents=True, exist_ok=True)
        return cache_dir

    @staticmethod
    def _macro_cache_ttl_seconds() -> int:
        raw_value = os.getenv("MACRO_CACHE_TTL_DAYS", "7")
        try:
            days = float(raw_value)
        except ValueError:
            days = 7.0
        return max(0, int(days * 24 * 60 * 60))

    @classmethod
    def _macro_cache_path(cls, indicators: List[str], start_date: str, end_date: str) -> Path:
        payload = {
            "version": cls.CACHE_VERSION,
            "indicators": list(indicators),
            "start_date": start_date,
            "end_date": end_date,
        }
        digest = hashlib.sha256(json.dumps(payload, sort_keys=True).encode("utf-8")).hexdigest()
        return cls._macro_cache_dir() / f"{digest}.json"

    def _read_cached_macro_frame(
        self,
        indicators: List[str],
        start_date: str,
        end_date: str,
    ) -> Optional[pd.DataFrame]:
        ttl_seconds = self._macro_cache_ttl_seconds()
        if ttl_seconds <= 0:
            return None

        cache_path = self._macro_cache_path(indicators, start_date, end_date)
        if not cache_path.exists():
            return None

        try:
            cached = json.loads(cache_path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            return None

        if cached.get("version") != self.CACHE_VERSION:
            return None

        fetched_at = cached.get("fetched_at")
        try:
            fetched_dt = datetime.fromisoformat(str(fetched_at))
        except ValueError:
            return None

        if (datetime.utcnow() - fetched_dt).total_seconds() > ttl_seconds:
            return None

        rows = cached.get("rows")
        if not isinstance(rows, list):
            return None

        df = pd.DataFrame(rows)
        expected_columns = ["date", *indicators]
        if not set(expected_columns).issubset(df.columns):
            return None
        df = df[expected_columns]
        df.attrs["macro_cache_hit"] = True
        return df

    def _write_cached_macro_frame(
        self,
        indicators: List[str],
        start_date: str,
        end_date: str,
        df: pd.DataFrame,
    ) -> None:
        try:
            cache_path = self._macro_cache_path(indicators, start_date, end_date)
            serializable_df = df[["date", *indicators]].copy().astype(object)
            serializable_df = serializable_df.where(pd.notna(serializable_df), None)
            payload = {
                "version": self.CACHE_VERSION,
                "fetched_at": datetime.utcnow().isoformat(),
                "indicators": list(indicators),
                "start_date": start_date,
                "end_date": end_date,
                "rows": serializable_df.to_dict(orient="records"),
            }
            cache_path.write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")
        except Exception as exc:
            logger.warning("写入宏观数据缓存失败: %s", exc)

    def _fetch_macro_akshare(self, indicators: List[str], dates: List[str]) -> pd.DataFrame:
        try:
            with without_proxy_env():
                import akshare as ak
        except ImportError as exc:
            logger.warning("akshare 未安装，无法获取宏观数据: %s", exc)
            raise OnlineDataError("akshare 未安装，无法获取宏观数据")

        fetchers = {
            "CPI": ak.macro_china_cpi_yearly,
            "PPI": ak.macro_china_ppi_yearly,
            "interest_rate": ak.macro_china_lpr,
        }

        indicator_series: Dict[str, List[float]] = {}
        unavailable_indicators: List[str] = []

        for indicator in indicators:
            fetcher = fetchers.get(indicator)
            if fetcher is None:
                unavailable_indicators.append(indicator)
                continue

            try:
                with without_proxy_env():
                    source_df = fetcher()
            except Exception as exc:
                logger.warning("akshare 获取宏观指标 %s 失败: %s", indicator, exc)
                raise OnlineDataError(f"获取宏观指标 {indicator} 失败: {exc}")

            values: List[float] = []
            for date_str in dates:
                date_obj = datetime.strptime(date_str, "%Y-%m-%d")
                if indicator == "interest_rate":
                    values.append(self._match_interest_rate_value(source_df, date_obj))
                else:
                    values.append(self._match_latest_value(source_df, date_obj))

            if all(pd.isna(value) for value in values):
                unavailable_indicators.append(indicator)
            indicator_series[indicator] = values

        if unavailable_indicators:
            raise MacroDataNotFoundError(
                "以下宏观指标暂无可用在线数据: " + ", ".join(unavailable_indicators)
            )

        rows = []
        for idx, date_str in enumerate(dates):
            row = {"date": date_str}
            for indicator in indicators:
                row[indicator] = indicator_series[indicator][idx]
            rows.append(row)

        return pd.DataFrame(rows)

    def _build_mock_macro_data(self, indicators: List[str], dates: List[str]) -> pd.DataFrame:
        base_values = {
            "CPI": 101.5,
            "PPI": 98.7,
            "interest_rate": 0.0345,
            "GDP": 126.0,
            "M2": 8.1,
            "PMI": 50.3,
        }

        rows = []
        for idx, date_str in enumerate(dates):
            row = {"date": date_str}
            for indicator in indicators:
                base_value = base_values.get(indicator)
                if base_value is None:
                    row[indicator] = float("nan")
                    continue

                if indicator == "GDP":
                    row[indicator] = round(base_value + idx * 0.3, 2)
                elif indicator == "interest_rate":
                    row[indicator] = round(base_value + (idx % 3) * 0.0005, 4)
                elif indicator == "PMI":
                    row[indicator] = round(base_value + ((idx % 4) - 1) * 0.2, 1)
                else:
                    row[indicator] = round(base_value + idx * 0.1, 2)
            rows.append(row)

        return pd.DataFrame(rows)

    def _build_mock_macro_series(
        self,
        indicator_code: str,
        start_date: str,
        end_date: str,
        indicator: Dict[str, str],
    ) -> Dict[str, Any]:
        df = self.query_macro_data([indicator_code], (start_date, end_date))
        if df is None or df.empty or indicator_code not in df.columns:
            return {
                "indicator": {"indicator_code": indicator_code, **indicator},
                "data_points": [],
                "start_date": start_date,
                "end_date": end_date,
                "data_source": "mock",
            }

        clean_df = df[["date", indicator_code]].copy().dropna(subset=[indicator_code])
        values = clean_df[indicator_code].tolist()
        dates = clean_df["date"].tolist()
        data_points: List[Dict[str, Any]] = []
        for idx, value in enumerate(values):
            prev_value = values[idx - 1] if idx > 0 else None
            mom_growth = None
            if prev_value not in (None, 0):
                mom_growth = (float(value) - float(prev_value)) / abs(float(prev_value))

            data_points.append(
                {
                    "data_date": str(dates[idx]),
                    "value": float(value),
                    "yoy_growth": None,
                    "mom_growth": mom_growth,
                }
            )

        return {
            "indicator": {"indicator_code": indicator_code, **indicator},
            "data_points": data_points,
            "start_date": start_date,
            "end_date": end_date,
            "data_source": "mock",
        }

    def _build_mock_correlation(
        self,
        company_code: str,
        indicators: List[str],
        start_date: str,
        end_date: str,
    ) -> Dict[str, Any]:
        from src.backend.tools.macro_analyzer import MacroAnalyzer

        correlations: List[Dict[str, Any]] = []
        for idx, code in enumerate(indicators):
            if code not in self.INDICATOR_DEFINITIONS:
                continue

            raw_corr = (((sum(ord(c) for c in f"{company_code}:{code}") % 120) / 100) - 0.6)
            corr = max(min(round(raw_corr, 4), 0.95), -0.95)
            interpretation, strength = MacroAnalyzer.interpret_correlation(corr)
            impact = MacroAnalyzer.determine_impact(corr, code)
            correlations.append(
                {
                    "indicator": code,
                    "correlation": corr,
                    "interpretation": interpretation,
                    "impact": impact,
                    "strength": strength,
                    "rank": idx + 1,
                    "data_source": "mock",
                }
            )

        return {
            "company_code": company_code,
            "correlations": correlations,
            "analysis_period": f"{start_date} 至 {end_date}",
            "data_source": "mock",
        }

    def _validate_indicator_codes(self, indicators: List[str]) -> None:
        if not indicators:
            raise MacroDataNotFoundError("未提供宏观指标")

        invalid_indicators = [
            indicator for indicator in indicators
            if indicator not in self.INDICATOR_DEFINITIONS
        ]
        if invalid_indicators:
            raise MacroDataNotFoundError(
                f"不支持的宏观指标: {', '.join(invalid_indicators)}"
            )

    def _ensure_online_supported(self, indicators: List[str]) -> None:
        unsupported = [
            indicator for indicator in indicators
            if indicator not in self.ONLINE_IMPLEMENTED_INDICATORS
        ]
        if unsupported:
            raise MacroDataNotFoundError(
                "以下宏观指标尚未接入真实在线数据源: " + ", ".join(unsupported)
            )

    @staticmethod
    def _match_latest_value(df, date_obj: datetime) -> float:
        if df is None or df.empty:
            return float("nan")

        value_column = "今值" if "今值" in df.columns else None
        if value_column is None:
            return float("nan")

        date_column = None
        for candidate in ("日期", "date", "TRADE_DATE"):
            if candidate in df.columns:
                date_column = candidate
                break

        if date_column is None:
            return float("nan")

        valid_df = df.dropna(subset=[value_column]).copy()
        if valid_df.empty:
            return float("nan")

        valid_df["_parsed_date"] = valid_df[date_column].apply(MacroDataService._parse_datetime_value)
        valid_df = valid_df.dropna(subset=["_parsed_date"])
        if valid_df.empty:
            return float("nan")

        historical_df = valid_df[valid_df["_parsed_date"] <= date_obj]
        if not historical_df.empty:
            best_match = historical_df.sort_values("_parsed_date").iloc[-1]
        else:
            future_df = valid_df.copy()
            future_df["_diff_days"] = future_df["_parsed_date"].apply(lambda value: abs((value - date_obj).days))
            best_match = future_df.sort_values("_diff_days").iloc[0]

        value = best_match.get(value_column)
        return float(value) if value is not None else float("nan")

    @staticmethod
    def _match_interest_rate_value(df, date_obj: datetime) -> float:
        if df is None or df.empty:
            return float("nan")

        value_column = "LPR1Y" if "LPR1Y" in df.columns else None
        if value_column is None:
            return float("nan")

        date_column = None
        for candidate in ("TRADE_DATE", "日期", "date"):
            if candidate in df.columns:
                date_column = candidate
                break

        valid_df = df.dropna(subset=[value_column]).copy()
        if valid_df.empty:
            return float("nan")

        if date_column is None:
            value = float(valid_df.iloc[0][value_column])
            return value / 100 if value > 1 else value

        best_match = None
        min_diff = float("inf")
        for _, row in valid_df.iterrows():
            parsed_date = MacroDataService._parse_datetime_value(row.get(date_column))
            if parsed_date is None:
                continue

            diff = abs((parsed_date - date_obj).days)
            if diff < min_diff:
                min_diff = diff
                best_match = row

        if best_match is None:
            return float("nan")

        value = float(best_match[value_column])
        return value / 100 if value > 1 else value

    @staticmethod
    def _parse_datetime_value(value) -> Optional[datetime]:
        if value is None:
            return None

        for fmt in ("%Y-%m-%d", "%Y/%m/%d", "%Y%m%d"):
            try:
                return datetime.strptime(str(value), fmt)
            except Exception:
                continue

        try:
            parsed = pd.to_datetime(value, errors="coerce")
        except Exception:
            return None

        if pd.isna(parsed):
            return None
        return parsed.to_pydatetime()


macro_data_service = MacroDataService()
