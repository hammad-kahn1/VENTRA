"""FastAPI application entry point."""

import logging

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from starlette.datastructures import Headers, MutableHeaders
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from app.api.v1.router import api_router
from app.core.config import Settings, get_settings
from app.core.logging import (
    configure_logging,
    new_request_id,
    reset_request_id,
    set_request_id,
)
from app.database.session import check_database_connection, check_database_readiness
from app.schemas.health import HealthResponse

logger = logging.getLogger("app.main")

_DOCS_PATHS = {"/docs", "/docs/oauth2-redirect", "/redoc"}
_BASE_SECURITY_HEADERS = (
    ("X-Content-Type-Options", "nosniff"),
    ("X-Frame-Options", "DENY"),
    ("Referrer-Policy", "no-referrer"),
    ("Cross-Origin-Opener-Policy", "same-origin"),
    ("Permissions-Policy", "camera=(), microphone=(), geolocation=()"),
    ("Cache-Control", "no-store"),
)
_API_CSP = "default-src 'none'; frame-ancestors 'none'"
_HSTS = "max-age=31536000; includeSubDomains"


class RequestContextMiddleware:
    """Attach a request ID and security headers; log and mask unhandled errors.

    Unhandled exceptions are logged with their traceback and request ID, then
    answered with a generic 500 that reveals no internal detail.
    """

    def __init__(self, app: ASGIApp, *, send_hsts: bool) -> None:
        self.app = app
        self.send_hsts = send_hsts

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        request_id = new_request_id(Headers(scope=scope).get("x-request-id"))
        token = set_request_id(request_id)
        path: str = scope.get("path", "")
        response_started = False

        async def send_with_headers(message: Message) -> None:
            nonlocal response_started
            if message["type"] == "http.response.start":
                response_started = True
                headers = MutableHeaders(scope=message)
                for name, value in _BASE_SECURITY_HEADERS:
                    headers.setdefault(name, value)
                if path not in _DOCS_PATHS:
                    headers.setdefault("Content-Security-Policy", _API_CSP)
                if self.send_hsts:
                    headers.setdefault("Strict-Transport-Security", _HSTS)
                headers["X-Request-ID"] = request_id
            await send(message)

        try:
            await self.app(scope, receive, send_with_headers)
        except Exception:
            logger.exception("Unhandled error for %s %s", scope.get("method"), path)
            if response_started:
                raise
            response = JSONResponse(
                status_code=500, content={"detail": "An unexpected error occurred."}
            )
            await response(scope, receive, send_with_headers)
        finally:
            reset_request_id(token)


def create_app(settings: Settings | None = None) -> FastAPI:
    settings = settings or get_settings()
    configure_logging(settings.log_level)
    docs_enabled = settings.api_docs_enabled
    application = FastAPI(
        title=settings.app_name,
        docs_url="/docs" if docs_enabled else None,
        redoc_url="/redoc" if docs_enabled else None,
        openapi_url="/openapi.json" if docs_enabled else None,
    )
    application.include_router(api_router, prefix=settings.api_v1_prefix)

    application.add_middleware(RequestContextMiddleware, send_hsts=settings.is_production)
    if settings.cors_origins:
        # Added last so it is outermost and answers preflight requests itself.
        # Bearer tokens are sent in the Authorization header, not cookies.
        application.add_middleware(
            CORSMiddleware,
            allow_origins=settings.cors_origins,
            allow_credentials=False,
            allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
            allow_headers=["Authorization", "Content-Type", "Idempotency-Key", "X-Request-ID"],
            expose_headers=["X-Request-ID", "Retry-After"],
            max_age=600,
        )

    @application.exception_handler(RequestValidationError)
    async def request_validation_exception_handler(
        request: Request, exc: RequestValidationError
    ) -> JSONResponse:
        """Avoid reflecting submitted passwords or other request values in 422s."""
        return JSONResponse(
            status_code=422,
            content={"detail": "Request validation failed."},
        )

    @application.exception_handler(Exception)
    async def unhandled_exception_handler(
        request: Request, exc: Exception
    ) -> JSONResponse:
        """Return a generic error response without exposing internal details."""
        return JSONResponse(
            status_code=500,
            content={"detail": "An unexpected error occurred."},
        )

    @application.get("/health", response_model=HealthResponse, tags=["health"])
    def health_check() -> HealthResponse:
        """Liveness: report that the API process is responsive (no database access)."""
        return HealthResponse(status="ok")

    @application.get("/health/database", tags=["health"])
    def database_health_check() -> JSONResponse:
        """Check database reachability without exposing connection details."""
        if check_database_connection():
            return JSONResponse(status_code=200, content={"status": "ok"})
        return JSONResponse(status_code=503, content={"status": "unavailable"})

    @application.get("/health/ready", tags=["health"])
    def readiness_check() -> JSONResponse:
        """Readiness: database reachable and schema at this release's migration head."""
        state = check_database_readiness()
        return JSONResponse(status_code=200 if state == "ok" else 503, content={"status": state})

    return application


app = create_app()
