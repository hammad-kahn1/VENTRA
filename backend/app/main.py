"""FastAPI application entry point."""

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse

from app.api.v1.router import api_router
from app.core.config import get_settings
from app.database.session import check_database_connection
from app.schemas.health import HealthResponse

settings = get_settings()
app = FastAPI(title=settings.app_name)
app.include_router(api_router, prefix=settings.api_v1_prefix)


@app.exception_handler(RequestValidationError)
async def request_validation_exception_handler(
    request: Request, exc: RequestValidationError
) -> JSONResponse:
    """Avoid reflecting submitted passwords or other request values in 422s."""
    return JSONResponse(
        status_code=422,
        content={"detail": "Request validation failed."},
    )


@app.get("/health", response_model=HealthResponse, tags=["health"])
def health_check() -> HealthResponse:
    """Report that the API process is responsive."""
    return HealthResponse(status="ok")


@app.get("/health/database", tags=["health"])
def database_health_check() -> JSONResponse:
    """Check database reachability without exposing connection details."""
    if check_database_connection():
        return JSONResponse(status_code=200, content={"status": "ok"})
    return JSONResponse(status_code=503, content={"status": "unavailable"})


@app.exception_handler(Exception)
async def unhandled_exception_handler(
    request: Request, exc: Exception
) -> JSONResponse:
    """Return a generic error response without exposing internal details."""
    return JSONResponse(
        status_code=500,
        content={"detail": "An unexpected error occurred."},
    )
