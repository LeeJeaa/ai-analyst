"""新闻服务。"""

import logging
import os
from pathlib import Path
from datetime import datetime
from typing import List, Set

import pandas as pd

from ..models.db.financial_models import Company
from ..models.api_models import NewsItem
from .exceptions import OnlineDataError
from .infrastructure.http_client import without_proxy_env
from .infrastructure.db import get_db_session
from .mock_data_service import MockDataService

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


class NewsService:
    async def get_latest_news(self, company_code: str, limit: int = 5) -> List[NewsItem]:
        if USE_MOCK:
            company = next((c for c in MockDataService.get_mock_companies() if c["stock_code"] == company_code), None)
            company_name = company["stock_name"] if company else company_code
            now = datetime.now().isoformat()
            mock_items = [
                NewsItem(
                    title=f"{company_name}产销与新品节奏跟踪",
                    summary=f"本地联调使用的模拟新闻，聚焦{company_name}近期产销、价格与技术迭代进展。",
                    source="mock-news",
                    publish_time=now,
                    url=None,
                    sentiment="neutral",
                ),
                NewsItem(
                    title=f"{company_name}供应链与盈利能力观察",
                    summary=f"本地联调使用的模拟新闻，帮助前后端验证新闻列表、时间排序和情感字段。",
                    source="mock-news",
                    publish_time=now,
                    url=None,
                    sentiment="positive",
                ),
            ]
            return mock_items[:limit]

        try:
            with without_proxy_env():
                import akshare as ak
                df = ak.stock_news_em(symbol=company_code)
            if df is None or df.empty:
                return []

            sorted_df = df.copy()
            if "发布时间" in sorted_df.columns:
                sorted_df["_publish_time"] = pd.to_datetime(
                    sorted_df["发布时间"], errors="coerce"
                )
                sorted_df = sorted_df.sort_values(
                    "_publish_time", ascending=False, na_position="last"
                )

            company_terms = self._get_company_terms(company_code)
            candidates = [
                self._row_to_news(row)
                for _, row in sorted_df.head(max(limit * 8, 30)).iterrows()
            ]
            ranked = sorted(
                candidates,
                key=lambda item: self._news_relevance_score(item, company_terms),
                reverse=True,
            )
            filtered = [
                item
                for item in ranked
                if self._news_relevance_score(item, company_terms) > 0
            ]
            pool = filtered or ranked
            direct_title_matches = [
                item
                for item in pool
                if any(term in (item.title or "") for term in company_terms)
            ]
            focused_related = [
                item
                for item in pool
                if item not in direct_title_matches and not self._is_list_like_news(item.title or "")
            ]
            fallback_list_like = [
                item
                for item in pool
                if item not in direct_title_matches and item not in focused_related
            ]
            focused_results = direct_title_matches + focused_related
            if focused_results:
                return focused_results[:limit]
            return fallback_list_like[:limit]
        except ImportError as exc:
            logger.warning("akshare 未安装，无法获取财经新闻: %s", exc)
            raise OnlineDataError("akshare 未安装，无法获取财经新闻")
        except Exception as exc:
            logger.warning("财经新闻获取失败: %s", exc)
            raise OnlineDataError(f"财经新闻获取失败: {exc}")

    def _get_company_terms(self, company_code: str) -> Set[str]:
        terms = {company_code}
        try:
            with get_db_session() as session:
                company = (
                    session.query(Company)
                    .filter(Company.stock_code == company_code)
                    .one_or_none()
                )
                if company:
                    terms.update(
                        term
                        for term in (company.stock_name, company.company_name)
                        if term and str(term).strip()
                    )
        except Exception as exc:
            logger.debug("公司新闻关键词读取失败，使用股票代码兜底: %s", exc)
        return {term.strip() for term in terms if term and term.strip()}

    def _row_to_news(self, row) -> NewsItem:
        title = str(row.get("新闻标题", ""))
        summary = str(row.get("新闻内容", ""))[:300]
        return NewsItem(
            title=title,
            summary=summary,
            source=str(row.get("文章来源", "eastmoney")),
            publish_time=self._normalize_publish_time(row.get("发布时间")),
            url=str(row.get("新闻链接", "")) or None,
            sentiment=self._infer_sentiment(title, summary),
        )

    @staticmethod
    def _news_relevance_score(item: NewsItem, company_terms: Set[str]) -> int:
        title = item.title or ""
        summary = item.summary or ""
        score = 0
        for term in company_terms:
            if term in title:
                score += 5
            if term in summary:
                score += 2

        if NewsService._is_list_like_news(title):
            score -= 5
        if any(term in title for term in company_terms):
            score += 2
        return score

    @staticmethod
    def _is_list_like_news(title: str) -> bool:
        list_like_keywords = [
            "名单", "附股", "机构调研", "社保基金", "持有", "抱团", "家公司",
            "这些股", "概念股", "概念涨", "板块", "个股", "主力资金",
            "资金净流入", "资金流入榜", "龙虎榜", "融资客", "主力动向",
        ]
        return any(keyword in title for keyword in list_like_keywords)

    @staticmethod
    def _normalize_publish_time(value) -> str:
        if value is None or str(value).strip() == "":
            return datetime.now().isoformat()

        parsed = pd.to_datetime(value, errors="coerce")
        if pd.isna(parsed):
            return str(value)
        return parsed.isoformat()

    @staticmethod
    def _infer_sentiment(title: str, summary: str) -> str:
        text = f"{title} {summary}".lower()
        positive_keywords = [
            "增长", "上涨", "创新高", "利好", "强劲", "改善", "回暖", "突破",
            "increase", "growth", "beat", "surge", "strong",
        ]
        negative_keywords = [
            "下滑", "下跌", "亏损", "利空", "承压", "疲弱", "风险", "下降",
            "decline", "drop", "loss", "weak", "risk",
        ]

        positive_hits = sum(1 for keyword in positive_keywords if keyword in text)
        negative_hits = sum(1 for keyword in negative_keywords if keyword in text)

        if positive_hits > negative_hits:
            return "positive"
        if negative_hits > positive_hits:
            return "negative"
        return "neutral"


news_service = NewsService()
