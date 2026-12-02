import hmac
from pathlib import Path

from fastapi import HTTPException

TOKEN_FILE = (
    Path.home()
    / ".config/rumm-os/products/nutrition-service-token"
)

OWNER_ID = "rumm-os-owner"


def authenticate_internal(token):
    try:
        expected = TOKEN_FILE.read_text().strip()
    except OSError:
        raise HTTPException(
            503, "Service credentials unavailable"
        ) from None

    if not expected or not token:
        raise HTTPException(401, "Authentication required")

    if not hmac.compare_digest(
        expected.encode(), token.encode()
    ):
        raise HTTPException(401, "Invalid service credential")

    return OWNER_ID
