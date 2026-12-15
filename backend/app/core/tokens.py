"""JWT access-token creation and validation."""

import uuid
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone

import jwt
from pydantic import SecretStr

from app.core.config import get_settings

JWT_ALGORITHM = "HS256"


class TokenConfigurationError(RuntimeError):
    """Raised when the deployment has not configured a safe JWT key."""


@dataclass(frozen=True)
class AccessToken:
    token: str
    token_id: str
    expires_at: datetime
    expires_in: int


def _signing_key() -> str:
    value: SecretStr = get_settings().jwt_secret_key
    key = value.get_secret_value()
    if len(key.encode("utf-8")) < 32:
        raise TokenConfigurationError("JWT_SECRET_KEY must contain at least 32 bytes.")
    return key


def create_access_token(user_id: uuid.UUID) -> AccessToken:
    """Sign a short-lived access token with a unique revocation identifier."""
    settings = get_settings()
    expires_in = settings.jwt_access_token_expire_minutes * 60
    issued_at = datetime.now(timezone.utc)
    expires_at = issued_at + timedelta(seconds=expires_in)
    token_id = uuid.uuid4().hex
    claims = {
        "sub": str(user_id),
        "jti": token_id,
        "iat": issued_at,
        "exp": expires_at,
        "type": "access",
    }
    token = jwt.encode(claims, _signing_key(), algorithm=JWT_ALGORITHM)
    return AccessToken(token, token_id, expires_at, expires_in)


def decode_access_token(token: str) -> dict[str, object]:
    """Validate signature, algorithm, expiry, and required access-token claims."""
    claims = jwt.decode(
        token,
        _signing_key(),
        algorithms=[JWT_ALGORITHM],
        options={"require": ["exp", "iat", "sub", "jti", "type"]},
    )
    if claims.get("type") != "access":
        raise jwt.InvalidTokenError("Invalid token type.")
    return claims
