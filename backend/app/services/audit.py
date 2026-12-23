"""Safe append-only audit event writer."""

from collections.abc import Iterable, Mapping
from typing import Any
from uuid import UUID

from sqlalchemy.orm import Session

from app.models.audit_log import AuditLog

_ACTION_ENTITY = {
    "user.created": "user",
    "user.role_assigned": "user",
    "auth.login": "user",
    "auth.login_failed": "authentication_attempt",
    "auth.logout": "user",
    "role.permission_assigned": "role",
    "role.permission_revoked": "role",
    "role.created": "role",
    "role.updated": "role",
    "user.role_removed": "user",
    "user.deactivated": "user",
    "user.activated": "user",
    "user.password_changed": "user",
    "user.password_reset": "user",
    "user.notification_preferences_updated": "user",
    "auth.login_throttled": "authentication_attempt",
    "company_profile.created": "company_profile",
    "company_profile.updated": "company_profile",
    "company_profile.deleted": "company_profile",
    "product_category.created": "product_category",
    "product_category.updated": "product_category",
    "product_category.deleted": "product_category",
    "unit_of_measure.created": "unit_of_measure",
    "unit_of_measure.updated": "unit_of_measure",
    "unit_of_measure.deleted": "unit_of_measure",
    "product.created": "product",
    "product.updated": "product",
    "product.deleted": "product",
    "inventory.stock_in": "inventory_transaction",
    "inventory.stock_out": "inventory_transaction",
    "supplier.created": "supplier",
    "supplier.updated": "supplier",
    "supplier.deactivated": "supplier",
    "customer.created": "customer",
    "customer.updated": "customer",
    "customer.deactivated": "customer",
    "quotation.created": "quotation",
    "quotation.updated": "quotation",
    "quotation.status_changed": "quotation",
    "quotation.converted": "quotation",
    "sales_order.created": "sales_order",
    "sales_order.status_changed": "sales_order",
    "sales_order.fulfilled": "sales_order",
    "sales_order.cancelled": "sales_order",
    "invoice.created": "invoice",
    "invoice.issued": "invoice",
    "invoice.cancelled": "invoice",
    "payment.recorded": "payment",
    "supplier_bill.created": "supplier_bill",
    "supplier_bill.issued": "supplier_bill",
    "supplier_bill.cancelled": "supplier_bill",
    "supplier_payment.recorded": "supplier_payment",
    "purchase_order.created": "purchase_order",
    "purchase_order.updated": "purchase_order",
    "purchase_order.status_changed": "purchase_order",
    "goods_receipt.created": "goods_receipt",
    "user.updated": "user",
    "user.profile_updated": "user",
    "user.password_reset_link_created": "user",
    "department.created": "department",
    "department.updated": "department",
    "employee.created": "employee",
    "employee.updated": "employee",
    "leave_request.created": "leave_request",
    "leave_request.approved": "leave_request",
    "leave_request.rejected": "leave_request",
    "leave_request.cancelled": "leave_request",
    "project.created": "project",
    "project.updated": "project",
    "project_task.created": "project_task",
    "project_task.updated": "project_task",
    "project_task.deleted": "project_task",
}
_ACTION_METADATA_KEYS = {
    "user.created": {"source"},
    "user.role_assigned": {"role", "source", "changed_fields"},
    "auth.login": {"method"},
    "auth.login_failed": {"reason"},
    "auth.logout": {"mechanism"},
    "role.permission_assigned": {"permission"},
    "role.permission_revoked": {"permission"},
    "role.created": {"changed_fields"},
    "role.updated": {"changed_fields"},
    "user.role_removed": {"changed_fields"},
    "user.deactivated": {"changed_fields"},
    "user.activated": {"changed_fields"},
    "user.password_changed": set(),
    "user.password_reset": {"source"},
    "user.notification_preferences_updated": {"changed_fields"},
    "auth.login_throttled": {"reason"},
    "company_profile.created": {"changed_fields"},
    "company_profile.updated": {"changed_fields"},
    "company_profile.deleted": set(),
    "product_category.created": {"changed_fields"},
    "product_category.updated": {"changed_fields"},
    "product_category.deleted": set(),
    "unit_of_measure.created": {"changed_fields"},
    "unit_of_measure.updated": {"changed_fields"},
    "unit_of_measure.deleted": set(),
    "product.created": {"changed_fields"},
    "product.updated": {"changed_fields"},
    "product.deleted": set(),
    "inventory.stock_in": set(),
    "inventory.stock_out": set(),
    "supplier.created": {"changed_fields"},
    "supplier.updated": {"changed_fields"},
    "supplier.deactivated": {"changed_fields"},
    "customer.created": {"changed_fields"},
    "customer.updated": {"changed_fields"},
    "customer.deactivated": {"changed_fields"},
    "quotation.created": {"changed_fields"},
    "quotation.updated": {"changed_fields"},
    "quotation.status_changed": {"changed_fields"},
    "quotation.converted": {"changed_fields"},
    "sales_order.created": {"changed_fields"},
    "sales_order.status_changed": {"changed_fields"},
    "sales_order.fulfilled": {"changed_fields"},
    "sales_order.cancelled": {"changed_fields"},
    "invoice.created": {"changed_fields"},
    "invoice.issued": {"changed_fields"},
    "invoice.cancelled": {"changed_fields"},
    "payment.recorded": set(),
    "supplier_bill.created": {"changed_fields"},
    "supplier_bill.issued": {"changed_fields"},
    "supplier_bill.cancelled": {"changed_fields"},
    "supplier_payment.recorded": set(),
    "purchase_order.created": {"changed_fields"},
    "purchase_order.updated": {"changed_fields"},
    "purchase_order.status_changed": {"changed_fields"},
    "goods_receipt.created": {"changed_fields"},
    "user.updated": {"changed_fields"},
    "user.profile_updated": {"changed_fields"},
    "user.password_reset_link_created": set(),
    "department.created": {"changed_fields"},
    "department.updated": {"changed_fields"},
    "employee.created": {"changed_fields"},
    "employee.updated": {"changed_fields"},
    "leave_request.created": {"changed_fields"},
    "leave_request.approved": {"changed_fields"},
    "leave_request.rejected": {"changed_fields"},
    "leave_request.cancelled": {"changed_fields"},
    "project.created": {"changed_fields"},
    "project.updated": {"changed_fields"},
    "project_task.created": {"changed_fields"},
    "project_task.updated": {"changed_fields"},
    "project_task.deleted": set(),
}
_SAFE_METADATA_VALUES = {
    "source": {
        "administrator_api",
        "interactive_bootstrap",
        "interactive_admin_recovery",
        "initial_setup",
        "reset_link",
    },
    "role": {"admin", "user"},
    "method": {"local"},
    "reason": {"invalid_credentials", "too_many_attempts"},
    "mechanism": {"bearer"},
    "permission": {
        "users:create",
        "users:read:self",
        "users:read",
        "users:manage",
        "company_profile:manage",
        "audit_logs:read",
        "product_categories:create",
        "product_categories:update",
        "product_categories:delete",
        "units:create",
        "units:update",
        "units:delete",
        "products:create",
        "products:update",
        "products:delete",
        "inventory:stock_in",
        "inventory:stock_out",
        "suppliers:create",
        "suppliers:update",
        "suppliers:deactivate",
        "customers:create",
        "customers:update",
        "customers:deactivate",
        "quotations:create",
        "quotations:update",
        "quotations:change_status",
        "quotations:convert",
        "sales_orders:create",
        "sales_orders:change_status",
        "sales_orders:fulfil",
        "sales_orders:cancel",
        "purchase_orders:create",
        "purchase_orders:update",
        "purchase_orders:submit",
        "purchase_orders:approve",
        "purchase_orders:cancel",
        "goods_receipts:create",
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
        "reports:inventory:read",
        "reports:dashboard:read",
        "rbac:manage",
        "customers:read",
        "suppliers:read",
        "quotations:read",
        "sales_orders:read",
        "purchase_orders:read",
        "goods_receipts:read",
        "inventory:read",
        "hr:read",
        "hr:manage",
        "leave:approve",
        "projects:read",
        "projects:manage",
    },
}
_COMPANY_FIELDS = {
    "company_name",
    "legal_name",
    "registration_number",
    "tax_id",
    "email",
    "phone",
    "website",
    "business_address",
}
_CATALOG_FIELDS = {
    "name",
    "description",
    "is_active",
    "code",
    "symbol",
    "sku",
    "category_id",
    "unit_id",
    "product_type",
    "tracks_inventory",
    "reorder_level",
}
_SUPPLIER_FIELDS = {
    "name",
    "contact_person",
    "email",
    "phone",
    "address",
    "tax_id",
    "registration_number",
    "notes",
    "is_active",
}
_CUSTOMER_FIELDS = {
    "name",
    "contact_person",
    "email",
    "phone",
    "billing_address",
    "shipping_address",
    "tax_id",
    "registration_number",
    "notes",
    "is_active",
}
_SALES_FIELDS = {
    "customer_id",
    "valid_until",
    "notes",
    "lines",
    "status",
    "quotation_id",
    "sales_order_id",
    "line_items",
    "inventory",
}
_PURCHASING_FIELDS = {
    "supplier_id",
    "order_date",
    "expected_date",
    "notes",
    "lines",
    "status",
    "purchase_order_id",
    "received_at",
    "reference",
    "receipt_lines",
}
_RBAC_FIELDS = {"name", "description", "roles", "is_active"}
_USER_PROFILE_FIELDS = {"full_name", "job_title", "phone"}
_HR_FIELDS = {
    "name", "description", "is_active", "employee_number", "full_name", "email", "phone",
    "job_title", "department_id", "user_id", "employment_type", "status", "hire_date",
    "termination_date", "notes", "employee_id", "leave_type", "start_date", "end_date",
    "days", "reason", "decision_note",
}
_PROJECT_FIELDS = {
    "code", "name", "description", "customer_id", "manager_id", "status", "start_date",
    "due_date", "budget", "title", "priority", "assignee_id",
}
_USER_SETTINGS_FIELDS = {"email_enabled", "in_app_enabled"}
_FINANCIAL_FIELDS = {
    "invoice_date",
    "due_date",
    "lines",
    "status",
    "sales_order_id",
    "supplier_id",
    "purchase_order_id",
    "goods_receipt_id",
    "supplier_invoice_reference",
    "bill_date",
}


def _validated_metadata(action: str, metadata: Mapping[str, Any] | None) -> dict[str, Any]:
    values = dict(metadata or {})
    allowed_keys = _ACTION_METADATA_KEYS[action]
    if values.keys() - allowed_keys:
        raise ValueError("Audit metadata contains unsupported fields.")
    for key, value in values.items():
        if key == "changed_fields":
            if not isinstance(value, Iterable) or isinstance(value, (str, bytes)):
                raise ValueError("Audit metadata contains an invalid field list.")
            fields = list(value)
            allowed_fields = (
                _COMPANY_FIELDS
                | _CATALOG_FIELDS
                | _SUPPLIER_FIELDS
                | _CUSTOMER_FIELDS
                | _SALES_FIELDS
                | _PURCHASING_FIELDS
                | _RBAC_FIELDS
                | _USER_SETTINGS_FIELDS
                | _FINANCIAL_FIELDS
                | _USER_PROFILE_FIELDS
                | _HR_FIELDS
                | _PROJECT_FIELDS
            )
            if any(not isinstance(field, str) or field not in allowed_fields for field in fields):
                raise ValueError("Audit metadata contains an invalid field list.")
            values[key] = sorted(set(fields))
        elif value not in _SAFE_METADATA_VALUES.get(key, set()):
            raise ValueError("Audit metadata contains an unsupported value.")
    return values


def record_audit_event(
    session: Session,
    *,
    action: str,
    entity_type: str,
    entity_id: UUID | str | None,
    actor_id: UUID | None,
    metadata: Mapping[str, Any] | None = None,
) -> AuditLog:
    """Append a validated event; sensitive or unapproved metadata is rejected."""
    expected_entity = _ACTION_ENTITY.get(action)
    if expected_entity is None or entity_type != expected_entity:
        raise ValueError("Audit action or entity type is not supported.")
    if entity_type == "authentication_attempt":
        if entity_id is not None:
            raise ValueError("Authentication attempt audit identifiers must be anonymous.")
    elif entity_type == "company_profile":
        if entity_id is None or str(entity_id) != "1":
            raise ValueError("Company profile audit identifiers must use the singleton id.")
    elif entity_id is None:
        raise ValueError("Audit entity identifier is required.")
    else:
        try:
            UUID(str(entity_id))
        except ValueError as exc:
            raise ValueError("Audit entity identifier is invalid.") from exc
    safe_metadata = _validated_metadata(action, metadata)
    log = AuditLog(
        actor_id=actor_id,
        action=action,
        entity_type=entity_type,
        entity_id=str(entity_id) if entity_id is not None else None,
        event_metadata=safe_metadata,
    )
    session.add(log)
    return log


def record_role_permission_change(
    session: Session,
    *,
    actor_id: UUID | None,
    role_id: UUID,
    permission_code: str,
    granted: bool,
) -> AuditLog:
    """Record a permission grant or removal without storing grant payloads."""
    action = "role.permission_assigned" if granted else "role.permission_revoked"
    return record_audit_event(
        session,
        actor_id=actor_id,
        action=action,
        entity_type="role",
        entity_id=role_id,
        metadata={"permission": permission_code},
    )
