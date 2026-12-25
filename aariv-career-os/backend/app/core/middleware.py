"""Security HTTP headers, structured JSON logging, CSRF origin checks, request size limits, and rate limiting."""

from __future__ import annotations

import json
import logging
import time
import uuid
from collections import defaultdict, deque
from datetime import UTC, datetime
from urllib.parse import urlparse

from fastapi import Request, Response, status
from fastapi.responses import JSONResponse
from starlette.middleware.base import BaseHTTPMiddleware, RequestResponseEndpoint

from app.core.config import get_settings

http_logger = logging.getLogger("aariv.http")

MUTATING_METHODS = {"POST", "PUT", "PATCH", "DELETE"}


class SecurityHeadersMiddleware(BaseHTTPMiddleware):
    """Attach strict security headers, correlation ID, and secret-free structured JSON access logs."""

    async def dispatch(self, request: Request, call_next: RequestResponseEndpoint) -> Response:
        correlation_id = request.headers.get("X-Correlation-ID") or str(uuid.uuid4())
        request.state.correlation_id = correlation_id
        started = time.perf_counter()

        response = await call_next(request)
        duration_ms = round((time.perf_counter() - started) * 1000.0, 2)

        response.headers["X-Correlation-ID"] = correlation_id
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["X-Frame-Options"] = "DENY"
        response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
        response.headers["Permissions-Policy"] = "camera=(), microphone=(), geolocation=()"
        response.headers["Content-Security-Policy"] = "default-src 'none'; frame-ancestors 'none'"

        if get_settings().app_env == "production":
            response.headers["Strict-Transport-Security"] = "max-age=63072000; includeSubDomains"

        # Structured JSON log: NEVER logs cookies, auth headers, query secrets, or request bodies
        log_record = {
            "timestamp": datetime.now(UTC).isoformat(),
            "correlation_id": correlation_id,
            "method": request.method,
            "path": request.url.path,
            "status_code": response.status_code,
            "duration_ms": duration_ms,
        }
        http_logger.info(json.dumps(log_record, separators=(",", ":")))
        return response


class RequestSizeLimitMiddleware(BaseHTTPMiddleware):
    """Reject oversized request payloads before reading them into memory."""

    async def dispatch(self, request: Request, call_next: RequestResponseEndpoint) -> Response:
        max_bytes = get_settings().max_request_body_mb * 1024 * 1024
        content_length = request.headers.get("content-length")
        if content_length:
            try:
                if int(content_length) > max_bytes:
                    return JSONResponse(
                        status_code=status.HTTP_413_CONTENT_TOO_LARGE,
                        content={
                            "detail": (
                                f"Request body exceeds maximum allowed size "
                                f"({get_settings().max_request_body_mb} MB)."
                            )
                        },
                    )
            except ValueError:
                return JSONResponse(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    content={"detail": "Invalid Content-Length header."},
                )
        return await call_next(request)


class CsrfOriginMiddleware(BaseHTTPMiddleware):
    """Validate Origin/Referer on cookie-authenticated mutating requests against allowed origins."""

    async def dispatch(self, request: Request, call_next: RequestResponseEndpoint) -> Response:
        if request.method not in MUTATING_METHODS:
            return await call_next(request)

        settings = get_settings()
        has_session_cookie = settings.session_cookie_name in request.cookies
        if not has_session_cookie:
            return await call_next(request)

        origin = request.headers.get("origin")
        referer = request.headers.get("referer")
        source_header = origin or referer
        if not source_header:
            return await call_next(request)

        parsed = urlparse(source_header)
        candidate_origin = f"{parsed.scheme}://{parsed.netloc}".lower() if parsed.scheme and parsed.netloc else ""

        allowed = {o.lower().rstrip("/") for o in settings.cors_origins_list}
        fe_parsed = urlparse(settings.frontend_url)
        if fe_parsed.scheme and fe_parsed.netloc:
            allowed.add(f"{fe_parsed.scheme}://{fe_parsed.netloc}".lower())

        # In non-production local dev/testing, treat localhost and 127.0.0.1 on the same port as equivalent
        if settings.app_env != "production":
            loopback_aliases: set[str] = set()
            for origin_val in allowed:
                if "://localhost:" in origin_val or origin_val.endswith("://localhost"):
                    loopback_aliases.add(origin_val.replace("://localhost", "://127.0.0.1", 1))
                elif "://127.0.0.1:" in origin_val or origin_val.endswith("://127.0.0.1"):
                    loopback_aliases.add(origin_val.replace("://127.0.0.1", "://localhost", 1))
            allowed.update(loopback_aliases)

        if candidate_origin not in allowed:
            return JSONResponse(
                status_code=status.HTTP_403_FORBIDDEN,
                content={"detail": "Cross-origin state-changing request blocked (CSRF protection)."},
            )

        return await call_next(request)


class RateLimitMiddleware(BaseHTTPMiddleware):
    """Lightweight in-memory sliding-window rate limiter suitable for free-tier stateless APIs."""

    def __init__(self, app):  # type: ignore[no-untyped-def]
        super().__init__(app)
        self._buckets: dict[str, deque[float]] = defaultdict(deque)

    def reset(self) -> None:
        self._buckets.clear()

    async def dispatch(self, request: Request, call_next: RequestResponseEndpoint) -> Response:
        settings = get_settings()
        if settings.app_env == "testing" and request.headers.get("X-Test-Rate-Limit") != "enforce":
            return await call_next(request)

        path = request.url.path
        if path.endswith(("/health", "/health/live", "/health/ready")):
            return await call_next(request)

        client_ip = request.client.host if request.client else "unknown"
        is_auth_route = "/auth/login" in path or "/auth/register" in path
        limit = (
            settings.rate_limit_auth_per_minute
            if is_auth_route
            else settings.rate_limit_api_per_minute
        )
        bucket_key = f"{'auth' if is_auth_route else 'api'}:{client_ip}"

        now = time.monotonic()
        window_start = now - 60.0
        bucket = self._buckets[bucket_key]
        while bucket and bucket[0] < window_start:
            bucket.popleft()

        if len(bucket) >= limit:
            return JSONResponse(
                status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                content={"detail": "Rate limit exceeded. Please retry after a short pause."},
                headers={"Retry-After": "60"},
            )

        bucket.append(now)
        return await call_next(request)
