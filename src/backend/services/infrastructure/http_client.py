"""HTTP client utilities for online data requests."""

import logging
import os
import time
from contextlib import contextmanager
from typing import Dict, Iterator, Optional

import requests

logger = logging.getLogger(__name__)
PROXY_ENV_KEYS = [
    "HTTP_PROXY",
    "HTTPS_PROXY",
    "ALL_PROXY",
    "http_proxy",
    "https_proxy",
    "all_proxy",
    "GIT_HTTP_PROXY",
    "GIT_HTTPS_PROXY",
]


@contextmanager
def without_proxy_env() -> Iterator[None]:
    saved = {}
    for key in PROXY_ENV_KEYS:
        if key in os.environ:
            saved[key] = os.environ.pop(key)
    try:
        yield
    finally:
        for key, value in saved.items():
            os.environ[key] = value


class OnlineDataFetcher:
    """Shared HTTP fetcher with retry support."""

    def __init__(self, timeout: int = 10, max_retries: int = 3):
        self.timeout = timeout
        self.max_retries = max_retries
        self.session = requests.Session()
        self.session.trust_env = False
        self.session.proxies.clear()
        self.session.headers.update(
            {
                "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36"
            }
        )

    def fetch_with_retry(
        self,
        url: str,
        params: Optional[Dict] = None,
        headers: Optional[Dict] = None,
        method: str = "GET",
        timeout: Optional[int] = None,
        max_retries: Optional[int] = None,
    ) -> Optional[requests.Response]:
        timeout = timeout or self.timeout
        retries = max_retries or self.max_retries

        for attempt in range(retries):
            try:
                with without_proxy_env():
                    if method.upper() == "GET":
                        response = self.session.get(
                            url,
                            params=params,
                            headers=headers,
                            timeout=timeout,
                        )
                    else:
                        response = self.session.post(
                            url,
                            json=params,
                            headers=headers,
                            timeout=timeout,
                        )

                response.raise_for_status()
                return response

            except requests.exceptions.Timeout:
                logger.warning("请求超时 (尝试 %s/%s): %s", attempt + 1, retries, url)
                if attempt == retries - 1:
                    return None
                time.sleep(2 ** attempt)

            except requests.exceptions.ConnectionError:
                logger.warning("连接失败 (尝试 %s/%s): %s", attempt + 1, retries, url)
                if attempt == retries - 1:
                    return None
                time.sleep(2 ** attempt)

            except requests.exceptions.HTTPError as exc:
                logger.warning("HTTP 错误 (尝试 %s/%s): %s", attempt + 1, retries, exc)
                if attempt == retries - 1:
                    return None
                time.sleep(2 ** attempt)

            except Exception as exc:  # pragma: no cover - defensive logging
                logger.warning("请求失败 (尝试 %s/%s): %s", attempt + 1, retries, exc)
                if attempt == retries - 1:
                    return None
                time.sleep(2 ** attempt)

        return None

    def fetch_json(
        self,
        url: str,
        params: Optional[Dict] = None,
        headers: Optional[Dict] = None,
        timeout: Optional[int] = None,
        max_retries: Optional[int] = None,
    ) -> Optional[Dict]:
        response = self.fetch_with_retry(
            url,
            params=params,
            headers=headers,
            timeout=timeout,
            max_retries=max_retries,
        )
        if response:
            try:
                return response.json()
            except Exception as exc:  # pragma: no cover - defensive logging
                logger.warning("JSON 解析失败: %s", exc)
        return None

    def fetch_text(
        self,
        url: str,
        params: Optional[Dict] = None,
        headers: Optional[Dict] = None,
        encoding: Optional[str] = None,
        timeout: Optional[int] = None,
        max_retries: Optional[int] = None,
    ) -> Optional[str]:
        response = self.fetch_with_retry(
            url,
            params=params,
            headers=headers,
            timeout=timeout,
            max_retries=max_retries,
        )
        if response:
            if encoding:
                response.encoding = encoding
            return response.text
        return None


online_fetcher = OnlineDataFetcher(timeout=10, max_retries=3)

__all__ = ["OnlineDataFetcher", "online_fetcher", "without_proxy_env"]
