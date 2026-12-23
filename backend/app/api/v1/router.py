"""Version 1 API router."""

from fastapi import APIRouter

from app.api.v1 import (
    audit_logs,
    auth,
    catalog,
    company_profile,
    customers,
    hr,
    inventory,
    invoices,
    notifications,
    projects,
    purchasing,
    roles,
    reports,
    sales,
    suppliers,
    supplier_billing,
    users,
)

api_router = APIRouter()
api_router.include_router(audit_logs.router, prefix="/audit-logs", tags=["audit-logs"])
api_router.include_router(auth.router, prefix="/auth", tags=["auth"])
api_router.include_router(notifications.router, prefix="/notifications", tags=["notifications"])
api_router.include_router(
    catalog.categories_router, prefix="/product-categories", tags=["product-categories"]
)
api_router.include_router(catalog.units_router, prefix="/units", tags=["units"])
api_router.include_router(catalog.products_router, prefix="/products", tags=["products"])
api_router.include_router(inventory.router, prefix="/inventory", tags=["inventory"])
api_router.include_router(invoices.invoices_router, prefix="/invoices", tags=["invoices"])
api_router.include_router(invoices.payments_router, prefix="/payments", tags=["payments"])
api_router.include_router(suppliers.router, prefix="/suppliers", tags=["suppliers"])
api_router.include_router(
    supplier_billing.supplier_bills_router, prefix="/supplier-bills", tags=["supplier-bills"]
)
api_router.include_router(
    supplier_billing.supplier_payments_router,
    prefix="/supplier-payments",
    tags=["supplier-payments"],
)
api_router.include_router(customers.router, prefix="/customers", tags=["customers"])
api_router.include_router(sales.quotations_router, prefix="/quotations", tags=["quotations"])
api_router.include_router(sales.sales_orders_router, prefix="/sales-orders", tags=["sales-orders"])
api_router.include_router(
    purchasing.purchase_orders_router, prefix="/purchase-orders", tags=["purchase-orders"]
)
api_router.include_router(
    purchasing.goods_receipts_router, prefix="/goods-receipts", tags=["goods-receipts"]
)
api_router.include_router(company_profile.router, prefix="/company-profile", tags=["company-profile"])
api_router.include_router(users.router, prefix="/users", tags=["users"])
api_router.include_router(roles.router, tags=["roles", "permissions"])
api_router.include_router(reports.router, prefix="/reports", tags=["reports"])
api_router.include_router(hr.router, prefix="/hr", tags=["hr"])
api_router.include_router(projects.router, prefix="/projects", tags=["projects"])


@api_router.get("/health", tags=["health"])
def versioned_health() -> dict[str, str]:
    """Provide a versioned health endpoint for API clients."""
    return {"status": "ok"}
