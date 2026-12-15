"""Version 1 API router."""

from fastapi import APIRouter

api_router = APIRouter()


@api_router.get("/health", tags=["health"])
def versioned_health() -> dict[str, str]:
    """Provide a versioned health endpoint for API clients."""
    return {"status": "ok"}
