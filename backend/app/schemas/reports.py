"""Response schemas for read-only financial and operations reporting."""

from datetime import date
from decimal import Decimal
from uuid import UUID

from pydantic import BaseModel, model_validator


class ReportDateRange(BaseModel):
    start_date: date | None = None
    end_date: date | None = None

    @model_validator(mode="after")
    def validate_range(self) -> "ReportDateRange":
        if self.start_date and self.end_date and self.start_date > self.end_date:
            raise ValueError("start_date cannot be after end_date.")
        return self


class SalesByDate(BaseModel):
    date: date
    fulfilled_order_count: int
    fulfilled_order_revenue: Decimal
    invoice_count: int
    invoice_total: Decimal


class SalesReport(BaseModel):
    start_date: date | None
    end_date: date | None
    revenue: Decimal
    fulfilled_orders: int
    invoice_total: Decimal
    invoice_count: int
    by_date: list[SalesByDate]


class PurchasesByDate(BaseModel):
    date: date
    purchase_order_count: int
    purchase_order_total: Decimal
    supplier_bill_count: int
    supplier_bill_total: Decimal


class PurchasesReport(BaseModel):
    start_date: date | None
    end_date: date | None
    purchase_order_count: int
    purchase_order_total: Decimal
    supplier_bill_count: int
    supplier_bill_total: Decimal
    by_date: list[PurchasesByDate]


class BalanceReport(BaseModel):
    start_date: date | None
    end_date: date | None
    document_count: int
    invoiced: Decimal
    paid: Decimal
    outstanding: Decimal
    overdue: Decimal


class InventoryStockItem(BaseModel):
    product_id: UUID
    sku: str
    name: str
    unit_code: str
    quantity: Decimal
    reorder_level: Decimal | None
    is_low_stock: bool


class InventoryMovementSummary(BaseModel):
    product_id: UUID
    sku: str
    name: str
    unit_code: str
    stock_in_quantity: Decimal
    stock_out_quantity: Decimal
    stock_in_count: int
    stock_out_count: int


class InventoryReport(BaseModel):
    start_date: date | None
    end_date: date | None
    total_products: int
    low_stock_products: int
    out_of_stock_products: int
    stock_items: list[InventoryStockItem]
    movements: list[InventoryMovementSummary]


class DashboardReport(BaseModel):
    start_date: date | None
    end_date: date | None
    sales_revenue: Decimal
    fulfilled_orders: int
    invoice_total: Decimal
    purchase_order_total: Decimal
    supplier_bill_total: Decimal
    receivables_outstanding: Decimal
    receivables_overdue: Decimal
    payables_outstanding: Decimal
    payables_overdue: Decimal
    tracked_products: int
    low_stock_products: int
    out_of_stock_products: int
