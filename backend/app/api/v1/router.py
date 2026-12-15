"""Version 1 API router."""

from fastapi import APIRouter

from app.api.v1 import audit_logs, auth, catalog, company_profile, inventory, users

api_router = APIRouter()
api_router.include_router(audit_logs.router, prefix="/audit-logs", tags=["audit-logs"])
api_router.include_router(auth.router, prefix="/auth", tags=["auth"])
api_router.include_router(
    catalog.categories_router, prefix="/product-categories", tags=["product-categories"]
)
api_router.include_router(catalog.units_router, prefix="/units", tags=["units"])
api_router.include_router(catalog.products_router, prefix="/products", tags=["products"])
api_router.include_router(inventory.router, prefix="/inventory", tags=["inventory"])
api_router.include_router(company_profile.router, prefix="/company-profile", tags=["company-profile"])
api_router.include_router(users.router, prefix="/users", tags=["users"])


@api_router.get("/health", tags=["health"])
def versioned_health() -> dict[str, str]:
    """Provide a versioned health endpoint for API clients."""
    return {"status": "ok"}
