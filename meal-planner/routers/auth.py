"""Shared token auth — used by both native and Artemis endpoints."""
import os
import time
from typing import Optional

import httpx
from fastapi import Depends, Header, HTTPException, status
from jose import JWTError, jwt
from pydantic import BaseModel

ARTEMIS_AUTH_URL = os.getenv("ARTEMIS_AUTH_URL", "http://localhost:8090")
_artemis_public_key: Optional[str] = None
_artemis_public_key_fetched_at: float = 0.0
_KEY_CACHE_TTL = 86400  # 24 hours


class TokenData(BaseModel):
    user_id: str
    email: str = ""


def _fetch_public_key() -> Optional[str]:
    global _artemis_public_key, _artemis_public_key_fetched_at
    now = time.time()
    if _artemis_public_key and (now - _artemis_public_key_fetched_at) < _KEY_CACHE_TTL:
        return _artemis_public_key
    try:
        r = httpx.get(f"{ARTEMIS_AUTH_URL}/auth/public-key", timeout=3.0)
        if r.status_code == 200:
            _artemis_public_key = r.json()["public_key"]
            _artemis_public_key_fetched_at = now
            return _artemis_public_key
    except Exception:
        pass
    return None


def require_token(
    authorization: Optional[str] = Header(None),
) -> TokenData:
    from core.internal_identity import authenticate_internal

    scheme, _, token = (authorization or "").partition(" ")

    if scheme.lower() != "bearer":
        raise HTTPException(401, "Authentication required")

    return TokenData(
        user_id=authenticate_internal(token),
        email="owner@rumm-os.local",
    )

