"""Standard VENTRA roles and the permissions each one is seeded with.

Migrations seed these roles once; administrators can change them afterwards in
Settings. Migrations keep their own copies of these values so that they stay
reproducible, and a test checks the copies against this catalogue.
Role names are single words because role names may not contain whitespace.
"""

ADMIN_ROLE = "admin"
BASE_ROLE = "user"

SALES_READ = ("customers:read", "quotations:read", "sales_orders:read")

STANDARD_ROLE_PERMISSIONS: dict[str, tuple[str, ...]] = {
    "salesperson": (
        "users:read:self",
        *SALES_READ,
        "customers:create",
        "customers:update",
        "quotations:create",
        "quotations:update",
        "quotations:change_status",
        "quotations:convert",
        "sales_orders:create",
        "sales_orders:change_status",
        "inventory:read",
        "projects:read",
        "reports:sales:read",
        "reports:dashboard:read",
    ),
    "accountant": (
        "users:read:self",
        *SALES_READ,
        "suppliers:read",
        "purchase_orders:read",
        "goods_receipts:read",
        "invoices:read",
        "invoices:create",
        "invoices:issue",
        "invoices:cancel",
        "payments:read",
        "payments:create",
        "supplier_bills:read",
        "supplier_bills:create",
        "supplier_bills:issue",
        "supplier_bills:cancel",
        "supplier_payments:read",
        "supplier_payments:create",
        "reports:sales:read",
        "reports:purchases:read",
        "reports:receivables:read",
        "reports:payables:read",
        "reports:dashboard:read",
    ),
    "inventory_manager": (
        "users:read:self",
        "product_categories:create",
        "product_categories:update",
        "product_categories:delete",
        "units:create",
        "units:update",
        "units:delete",
        "products:create",
        "products:update",
        "products:delete",
        "inventory:read",
        "inventory:stock_in",
        "inventory:stock_out",
        "customers:read",
        "sales_orders:read",
        "sales_orders:fulfil",
        "suppliers:read",
        "purchase_orders:read",
        "goods_receipts:read",
        "goods_receipts:create",
        "reports:inventory:read",
        "reports:dashboard:read",
    ),
    "purchasing_officer": (
        "users:read:self",
        "suppliers:read",
        "suppliers:create",
        "suppliers:update",
        "suppliers:deactivate",
        "purchase_orders:read",
        "purchase_orders:create",
        "purchase_orders:update",
        "purchase_orders:submit",
        "purchase_orders:cancel",
        "goods_receipts:read",
        "goods_receipts:create",
        "inventory:read",
        "reports:purchases:read",
        "reports:dashboard:read",
    ),
    "hr_manager": (
        "users:read:self",
        "users:read",
        "hr:read",
        "hr:manage",
        "leave:approve",
        "projects:read",
    ),
}

STANDARD_ROLE_DESCRIPTIONS: dict[str, str] = {
    "salesperson": "Customers, quotations and sales orders",
    "accountant": "Invoices, supplier bills, payments and financial reports",
    "inventory_manager": "Catalog, stock movements, fulfilment and goods receipts",
    "purchasing_officer": "Suppliers, purchase orders and goods receipts",
    "hr_manager": "Employee records, departments and leave approvals",
}
