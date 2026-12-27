import base64
import hashlib
import hmac
import json
import time
from dataclasses import dataclass
from typing import Any

from fastapi import HTTPException

from app.config import Settings


@dataclass(frozen=True)
class Principal:
    user_id: str
    role: str


def _b64encode(value: bytes) -> str:
    return base64.urlsafe_b64encode(value).rstrip(b"=").decode("ascii")


def _b64decode(value: str) -> bytes:
    return base64.urlsafe_b64decode(value + "=" * (-len(value) % 4))


def mint_token(settings: Settings, user_id: str, role: str, lifetime_seconds: int = 3600) -> str:
    settings.validate()
    if not user_id or len(user_id) > 128:
        raise ValueError("User ID must be between 1 and 128 characters")
    if role not in {"user", "admin"}:
        raise ValueError("Role must be 'user' or 'admin'")
    if lifetime_seconds < 1:
        raise ValueError("Token lifetime must be positive")

    now = int(time.time())
    header = {"alg": "HS256", "typ": "JWT"}
    payload = {
        "sub": user_id,
        "role": role,
        "iat": now,
        "exp": now + lifetime_seconds,
        "iss": settings.jwt_issuer,
        "aud": settings.jwt_audience,
    }
    signing_input = f"{_b64encode(json.dumps(header, separators=(',', ':')).encode())}."
    signing_input += _b64encode(json.dumps(payload, separators=(",", ":")).encode())
    signature = hmac.new(
        settings.jwt_secret.encode("utf-8"), signing_input.encode("ascii"), hashlib.sha256
    ).digest()
    return f"{signing_input}.{_b64encode(signature)}"


def decode_token(token: str, settings: Settings) -> Principal:
    settings.validate()
    try:
        encoded_header, encoded_payload, encoded_signature = token.split(".")
        signing_input = f"{encoded_header}.{encoded_payload}"
        expected = hmac.new(
            settings.jwt_secret.encode("utf-8"), signing_input.encode("ascii"), hashlib.sha256
        ).digest()
        if not hmac.compare_digest(expected, _b64decode(encoded_signature)):
            raise ValueError("Invalid signature")
        header: Any = json.loads(_b64decode(encoded_header))
        payload: Any = json.loads(_b64decode(encoded_payload))
        if not isinstance(header, dict) or header.get("alg") != "HS256" or header.get("typ") != "JWT":
            raise ValueError("Invalid header")
        if not isinstance(payload, dict):
            raise TypeError("Invalid payload")
        if payload.get("iss") != settings.jwt_issuer or payload.get("aud") != settings.jwt_audience:
            raise ValueError("Invalid issuer or audience")
        expiry = payload.get("exp")
        user_id, role = payload.get("sub"), payload.get("role")
        if isinstance(expiry, bool) or not isinstance(expiry, int) or expiry <= int(time.time()):
            raise ValueError("Expired token")
        if not isinstance(user_id, str) or not 1 <= len(user_id) <= 128:
            raise ValueError("Invalid subject")
        if role not in {"user", "admin"}:
            raise ValueError("Invalid role")
        return Principal(user_id=user_id, role=role)
    except (ValueError, TypeError, KeyError, UnicodeDecodeError, json.JSONDecodeError):
        raise HTTPException(status_code=401, detail="Invalid or expired bearer token") from None
