"""API key authentication and user isolation helpers."""
from dataclasses import dataclass
from hashlib import sha256
from hmac import compare_digest
from typing import Dict, Optional

from fastapi import Depends, Header, Request

from src.backend.core.api_errors import raise_api_error
from src.backend.core.config import settings


@dataclass(frozen=True)
class AuthenticatedUser:
    user_id: str
    api_key_id: str


def _configured_keys() -> Dict[str, str]:
    configured: Dict[str, str] = {}
    for index, entry in enumerate(settings.API_KEYS):
        value = str(entry).strip()
        if not value:
            continue

        if ":" in value:
            user_id, api_key = value.split(":", 1)
            user_id = user_id.strip()
            api_key = api_key.strip()
        else:
            api_key = value
            user_id = f"user_{sha256(api_key.encode('utf-8')).hexdigest()[:12]}"

        if user_id and api_key:
            configured[api_key] = user_id or f"user_{index}"
    return configured


def has_configured_api_keys() -> bool:
    return bool(_configured_keys())


def validate_auth_configuration() -> None:
    if settings.REQUIRE_API_KEY and not has_configured_api_keys():
        raise RuntimeError(
            "REQUIRE_API_KEY=true but API_KEYS is empty. "
            "Set API_KEYS for server-side clients/proxies, or set REQUIRE_API_KEY=false for local development."
        )


def _extract_bearer_token(authorization: Optional[str]) -> Optional[str]:
    if not authorization:
        return None
    scheme, _, token = authorization.partition(" ")
    if scheme.lower() != "bearer" or not token.strip():
        return None
    return token.strip()


def _public_user(_request: Request) -> AuthenticatedUser:
    return AuthenticatedUser(user_id="anonymous", api_key_id="auth-disabled")


async def require_user(
    request: Request,
    authorization: Optional[str] = Header(None),
    x_api_key: Optional[str] = Header(None, alias="X-API-Key"),
) -> AuthenticatedUser:
    if not settings.REQUIRE_API_KEY:
        return _public_user(request)

    configured = _configured_keys()
    if not configured:
        raise_api_error("AUTH_NOT_CONFIGURED")

    candidate = _extract_bearer_token(authorization) or x_api_key
    if not candidate:
        raise_api_error("UNAUTHENTICATED")

    for configured_key, user_id in configured.items():
        if compare_digest(candidate, configured_key):
            api_key_id = sha256(configured_key.encode("utf-8")).hexdigest()[:12]
            return AuthenticatedUser(user_id=user_id, api_key_id=api_key_id)

    raise_api_error("FORBIDDEN")


CurrentUser = Depends(require_user)
