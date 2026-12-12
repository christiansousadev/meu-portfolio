"""Sliding-window quotas shared across all API workers."""
from starlette.concurrency import run_in_threadpool
from starlette.middleware.base import BaseHTTPMiddleware
from starlette.responses import JSONResponse

from core.proxy import get_client_ip
from services.telemetry import rate_limit

RATE_LIMITS = {
    "/api/admin/login": (5, 60),
    "/api/chat": (30, 60),
    "/api/analytics/track": (20, 60),
}


class RateLimitMiddleware(BaseHTTPMiddleware):
    async def dispatch(self, request, call_next):
        path = request.url.path.rstrip("/")
        rule = RATE_LIMITS.get(path)
        if rule and request.method == "POST":
            allowed = await run_in_threadpool(rate_limit, path, get_client_ip(request), *rule)
            if not allowed:
                return JSONResponse({"detail": "Muitas requisições. Tente novamente em instantes."},
                                    status_code=429, headers={"Retry-After": str(rule[1])})
        return await call_next(request)
