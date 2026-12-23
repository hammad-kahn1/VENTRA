"""SQLAlchemy models, imported here for Alembic metadata discovery."""

from app.models.identity import (
    PasswordResetToken,
    Permission,
    RevokedToken,
    Role,
    RolePermission,
    User,
    UserRole,
)
from app.models.notification import Notification
from app.models.hr import Department, Employee, LeaveRequest
from app.models.projects import Project, ProjectTask
from app.models.notification_preferences import UserNotificationPreferences
from app.models.company_profile import CompanyProfile
from app.models.audit_log import AuditLog
from app.models.catalog import Product, ProductCategory, UnitOfMeasure
from app.models.inventory import InventoryBalance, InventoryTransaction
from app.models.supplier import Supplier
from app.models.customer import Customer
from app.models.sales import (
    Quotation,
    QuotationLine,
    SalesDocumentCounter,
    SalesOrder,
    SalesOrderLine,
)
from app.models.purchasing import (
    GoodsReceipt,
    GoodsReceiptLine,
    PurchaseDocumentCounter,
    PurchaseOrder,
    PurchaseOrderLine,
)
from app.models.invoicing import (
    CustomerInvoice,
    CustomerInvoiceLine,
    CustomerPayment,
    InvoiceDocumentCounter,
)
from app.models.supplier_billing import (
    SupplierBill,
    SupplierBillCounter,
    SupplierBillLine,
    SupplierPayment,
)

__all__ = [
    "PasswordResetToken",
    "Notification",
    "Department",
    "Employee",
    "LeaveRequest",
    "Project",
    "ProjectTask",
    "CompanyProfile",
    "AuditLog",
    "Product",
    "ProductCategory",
    "UnitOfMeasure",
    "InventoryBalance",
    "InventoryTransaction",
    "Supplier",
    "Customer",
    "Quotation",
    "QuotationLine",
    "SalesDocumentCounter",
    "SalesOrder",
    "SalesOrderLine",
    "PurchaseDocumentCounter",
    "PurchaseOrder",
    "PurchaseOrderLine",
    "GoodsReceipt",
    "GoodsReceiptLine",
    "CustomerInvoice",
    "CustomerInvoiceLine",
    "CustomerPayment",
    "InvoiceDocumentCounter",
    "SupplierBill",
    "SupplierBillCounter",
    "SupplierBillLine",
    "SupplierPayment",
    "Permission",
    "RevokedToken",
    "Role",
    "RolePermission",
    "User",
    "UserRole",
    "UserNotificationPreferences",
]
