from fastapi import HTTPException
from starlette.middleware.base import BaseHTTPMiddleware
from starlette.responses import JSONResponse

from core.internal_identity import authenticate_internal


class InternalAuthenticationMiddleware(BaseHTTPMiddleware):

    PUBLIC_PATHS = {"/health", "/ready"}

    async def dispatch(self, request, call_next):

        if (
            request.method in ("GET", "HEAD")
            and request.url.path in self.PUBLIC_PATHS
        ):
            return await call_next(request)

        authorization = request.headers.get(
            "authorization", ""
        )

        scheme, _, token = authorization.partition(" ")

        if scheme.lower() != "bearer":
            return JSONResponse(
                {"detail": "Authentication required"},
                status_code=401,
            )

        try:
            request.state.user_id = authenticate_internal(
                token
            )
        except HTTPException as exc:
            return JSONResponse(
                {"detail": exc.detail},
                status_code=exc.status_code,
            )

        return await call_next(request)
