"""
股价服务
封装实时股价获取、多源降级与缓存逻辑。
"""

import logging
import os
import json
from pathlib import Path
from datetime import datetime, timedelta
from typing import Dict, Optional, Tuple

from sqlalchemy.exc import SQLAlchemyError

from .mock_data_service import MockDataService
from .infrastructure.db import get_db_session
from .infrastructure.http_client import online_fetcher, without_proxy_env
from .exceptions import CompanyNotFoundError
from ..models.api_models import RealtimePrice
from ..models.db.financial_models import Company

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
COMPANY_CATALOG_PATH = Path(__file__).resolve().parents[3] / "data" / "companies.json"


def _read_company_catalog() -> Dict[str, Dict[str, str]]:
    if not COMPANY_CATALOG_PATH.exists():
        return {}

    for encoding in ("utf-8", "utf-8-sig", "gbk", "gb18030"):
        try:
            payload = json.loads(COMPANY_CATALOG_PATH.read_text(encoding=encoding))
        except (OSError, UnicodeDecodeError, json.JSONDecodeError):
            continue

        if isinstance(payload, dict):
            return payload

    return {}


def _lookup_local_company_name(company_code: str) -> Optional[str]:
    normalized_code = str(company_code).strip().upper()

    company = next(
        (item for item in MockDataService.get_mock_companies() if item.get("stock_code") == normalized_code),
        None,
    )
    if company:
        return str(company.get("stock_name") or company.get("company_name") or normalized_code)

    for company_name, info in _read_company_catalog().items():
        if not isinstance(info, dict):
            continue
        if str(info.get("code", "")).strip().upper() == normalized_code:
            return str(company_name).strip() or normalized_code

    return None


def _local_realtime_price(company_code: str, company_name: str) -> RealtimePrice:
    digits = [int(ch) for ch in str(company_code) if ch.isdigit()]
    seed = sum((index + 1) * digit for index, digit in enumerate(digits)) or 42
    base_price = 12 + (seed % 1600) / 10
    change_percent = round((((seed % 501) - 250) / 10000), 4)
    change_amount = round(base_price * change_percent, 2)
    current_price = round(max(base_price + change_amount, 0.01), 2)

    return RealtimePrice(
        company_code=str(company_code).strip().upper(),
        company_name=company_name,
        current_price=current_price,
        change_amount=change_amount,
        change_percent=change_percent,
        volume=500000 + seed * 1000,
        turnover=round(current_price * (500000 + seed * 1000), 2),
        update_time=datetime.now().isoformat(),
        data_source="local-fallback",
    )


def _request_profile(quick_mode: bool) -> Tuple[int, int]:
    if quick_mode:
        return 2, 1
    return 10, 3


def _get_stock_price_eastmoney(stock_code: str, quick_mode: bool = False) -> Optional[dict]:
    url = "https://push2.eastmoney.com/api/qt/stock/get"
    market = "0" if stock_code.startswith(("0", "3")) else "1"
    params = {
        "secid": f"{market}.{stock_code}",
        "fields": "f43,f47,f48,f57,f58,f169,f170",
        "ut": "fa5fd1943c7b386f172d6893dbfba10b",
    }

    try:
        timeout, max_retries = _request_profile(quick_mode)
        data = online_fetcher.fetch_json(url, params, timeout=timeout, max_retries=max_retries)
        if data is None:
            return None
        if data.get("data") is None:
            logger.warning(f"东方财富返回空数据，股票代码可能无效: {stock_code}")
            return {"invalid_code": True}

        stock_data = data["data"]
        price = stock_data.get("f43", 0) / 100
        if price > 0:
            return {
                "price": price,
                "change": stock_data.get("f169", 0) / 100,
                "change_percent": stock_data.get("f170", 0),
                "volume": stock_data.get("f47", 0),
                "turnover": stock_data.get("f48", 0),
                "name": stock_data.get("f58", ""),
                "source": "eastmoney",
            }
    except Exception as e:
        logger.debug(f"东方财富 API 失败: {e}")
    return None


def _get_stock_price_tencent(stock_code: str, quick_mode: bool = False) -> Optional[dict]:
    sz_code = f"sz{stock_code}" if stock_code.startswith(("0", "3")) else f"sh{stock_code}"
    url = f"https://qt.gtimg.cn/q={sz_code}"

    try:
        timeout, max_retries = _request_profile(quick_mode)
        text = online_fetcher.fetch_text(url, encoding="gbk", timeout=timeout, max_retries=max_retries)
        if text is None:
            return None
        if "none_match" in text or len(text) < 30:
            logger.warning(f"腾讯返回 none_match，股票代码可能无效: {stock_code}")
            return {"invalid_code": True}

        if "~" in text:
            parts = text.split("~")
            if len(parts) > 32:
                price = float(parts[3])
                if price > 0:
                    return {
                        "price": price,
                        "change": float(parts[31]),
                        "change_percent": float(parts[32]),
                        "volume": int(parts[6]),
                        "name": parts[1],
                        "source": "tencent",
                    }
    except Exception as e:
        logger.debug(f"腾讯 API 失败: {e}")
    return None


def _get_stock_price_sina(stock_code: str, quick_mode: bool = False) -> Optional[dict]:
    sz_code = f"sz{stock_code}" if stock_code.startswith(("0", "3")) else f"sh{stock_code}"
    url = f"https://hq.sinajs.cn/list={sz_code}"
    headers = {"Referer": "https://finance.sina.com.cn"}

    try:
        timeout, max_retries = _request_profile(quick_mode)
        text = online_fetcher.fetch_text(url, headers=headers, encoding="gbk", timeout=timeout, max_retries=max_retries)
        if text is None:
            return None
        if '=""' in text or '=";' in text:
            logger.warning(f"新浪返回空数据，股票代码可能无效: {stock_code}")
            return {"invalid_code": True}

        if "," in text:
            parts = text.split(",")
            if len(parts) > 8:
                price = float(parts[3])
                if price > 0:
                    prev_close = float(parts[2])
                    return {
                        "price": price,
                        "change": price - prev_close,
                        "change_percent": ((price - prev_close) / prev_close) * 100 if prev_close > 0 else 0,
                        "volume": int(parts[8]),
                        "name": parts[0].split("=")[1] if "=" in parts[0] else "",
                        "source": "sina",
                    }
    except Exception as e:
        logger.debug(f"新浪 API 失败: {e}")
    return None


def _fetch_price_akshare(company_code: str) -> Optional[dict]:
    try:
        with without_proxy_env():
            import akshare as ak
            df = ak.stock_zh_a_spot_em()
        row = df[df["代码"] == company_code]
        if row.empty:
            return {"invalid_code": True}

        r = row.iloc[0]
        price = float(r["最新价"])
        if price > 0:
            return {
                "price": price,
                "change": float(r["涨跌额"]),
                "change_percent": float(r["涨跌幅"]),
                "volume": int(r["成交量"]),
                "turnover": float(r["成交额"]),
                "name": r["名称"],
                "source": "akshare/eastmoney",
            }
    except ImportError:
        logger.debug("akshare 未安装")
    except Exception as e:
        logger.debug(f"akshare 获取失败: {e}")
    return None


def _mock_realtime_price(company_code: str, company_name: str) -> RealtimePrice:
    return RealtimePrice(
        company_code=company_code,
        company_name=company_name,
        current_price=0.0,
        change_amount=0.0,
        change_percent=0.0,
        volume=0,
        turnover=0.0,
        update_time=datetime.now().isoformat(),
        data_source="mock_fallback",
    )


def _to_realtime_price(company_code: str, company_name: str, result: dict) -> RealtimePrice:
    return RealtimePrice(
        company_code=company_code,
        company_name=company_name,
        current_price=round(result["price"], 2),
        change_amount=round(result["change"], 2),
        change_percent=round(result["change_percent"] / 100, 4),
        volume=result["volume"],
        turnover=round(float(result.get("turnover", 0.0)), 2),
        update_time=datetime.now().isoformat(),
        data_source=result["source"],
    )


class StockPriceCache:
    def __init__(self, ttl_seconds: int = 300):
        self.ttl = timedelta(seconds=ttl_seconds)
        self._cache: Dict[str, Tuple[RealtimePrice, datetime]] = {}

    def get(self, company_code: str) -> Optional[RealtimePrice]:
        if company_code in self._cache:
            price, cached_at = self._cache[company_code]
            if datetime.now() - cached_at < self.ttl:
                return price
        return None

    def get_latest(self, company_code: str) -> Optional[RealtimePrice]:
        if company_code in self._cache:
            price, _ = self._cache[company_code]
            return price
        return None

    def set(self, company_code: str, price: RealtimePrice):
        self._cache[company_code] = (price, datetime.now())

    def clear(self, company_code: Optional[str] = None):
        if company_code:
            self._cache.pop(company_code, None)
        else:
            self._cache.clear()

    @property
    def size(self) -> int:
        return len(self._cache)


class PriceService:
    def __init__(self, ttl_seconds: int = 300):
        self.cache = StockPriceCache(ttl_seconds=ttl_seconds)

    async def get_realtime_price(self, company_code: str, preview: bool = False) -> RealtimePrice:
        normalized_code = str(company_code).strip().upper()
        company_name = _lookup_local_company_name(normalized_code)

        if USE_MOCK:
            if company_name is None:
                try:
                    with get_db_session() as session:
                        db_company = session.query(Company).filter(Company.stock_code == normalized_code).first()
                    if db_company is not None:
                        company_name = db_company.stock_name
                except SQLAlchemyError as exc:
                    logger.warning("数据库不可用，行情 mock 模式使用本地公司信息: %s (%s)", normalized_code, exc)
            if company_name is None:
                raise CompanyNotFoundError(normalized_code)
            return _mock_realtime_price(normalized_code, company_name)

        cached_price = self.cache.get(normalized_code)
        if cached_price:
            return cached_price

        try:
            with get_db_session() as session:
                company = session.query(Company).filter(Company.stock_code == normalized_code).first()
                if company and company.stock_name:
                    company_name = company.stock_name
        except SQLAlchemyError as exc:
            logger.warning("数据库不可用，行情接口使用本地公司信息: %s (%s)", normalized_code, exc)

        if company_name is None:
            raise CompanyNotFoundError(normalized_code)

        last_error = None
        fetchers = (
            [
                lambda stock_code: _get_stock_price_eastmoney(stock_code, quick_mode=True),
                lambda stock_code: _get_stock_price_tencent(stock_code, quick_mode=True),
            ]
            if preview
            else [_fetch_price_akshare, _get_stock_price_eastmoney, _get_stock_price_tencent, _get_stock_price_sina]
        )
        for func in fetchers:
            try:
                result = func(normalized_code)
                if result and result.get("invalid_code"):
                    raise CompanyNotFoundError(normalized_code)
                if result and result.get("price") > 0:
                    price_data = _to_realtime_price(normalized_code, company_name, result)
                    self.cache.set(normalized_code, price_data)
                    return price_data
                if result is None:
                    last_error = f"{func.__name__} 返回 None"
            except CompanyNotFoundError:
                raise
            except Exception as e:
                last_error = str(e)
                continue

        latest_cached_price = self.cache.get_latest(normalized_code)
        if latest_cached_price:
            logger.warning(f"所有股价数据源均不可用，返回最近一次缓存数据: {last_error}")
            return latest_cached_price

        logger.warning("所有股价数据源均不可用，返回本地兜底行情: %s (%s)", normalized_code, last_error)
        fallback_price = _local_realtime_price(normalized_code, company_name)
        self.cache.set(normalized_code, fallback_price)
        return fallback_price

    def clear_price_cache(self, company_code: Optional[str] = None):
        self.cache.clear(company_code)

    def get_cache_info(self) -> Dict:
        return {
            "cache_size": self.cache.size,
            "ttl_seconds": self.cache.ttl.total_seconds(),
        }


price_service = PriceService()
