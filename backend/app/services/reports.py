"""Read-only aggregate queries over the existing operational records."""

from datetime import date
from decimal import Decimal

from sqlalchemy import case, func, select
from sqlalchemy.orm import Session

from app.models.catalog import Product, UnitOfMeasure
from app.models.inventory import InventoryBalance, InventoryTransaction
from app.models.invoicing import CustomerInvoice
from app.models.purchasing import PurchaseOrder
from app.models.sales import SalesOrder
from app.models.supplier_billing import SupplierBill

_ZERO = Decimal("0.00")
_REVENUE_STATUSES = ("issued", "partially_paid", "paid")
_PURCHASE_ORDER_STATUSES = ("submitted", "approved", "partially_received", "received")


def _date_filter(column, start_date: date | None, end_date: date | None):
    day = func.date(column)
    if start_date is not None:
        yield day >= start_date
    if end_date is not None:
        yield day <= end_date


def _date_group(column):
    return func.date(column)


def _amount(value) -> Decimal:
    return Decimal(value) if value is not None else _ZERO


def _sales_metrics(session: Session, start_date: date | None, end_date: date | None) -> dict:
    order_filters = [SalesOrder.status == "completed", *_date_filter(SalesOrder.updated_at, start_date, end_date)]
    order_count, order_revenue = session.execute(
        select(func.count(SalesOrder.id), func.coalesce(func.sum(SalesOrder.total_amount), 0))
        .where(*order_filters)
    ).one()

    invoice_filters = [
        CustomerInvoice.status.in_(_REVENUE_STATUSES),
        *_date_filter(CustomerInvoice.invoice_date, start_date, end_date),
    ]
    invoice_count, invoice_total = session.execute(
        select(func.count(CustomerInvoice.id), func.coalesce(func.sum(CustomerInvoice.total_amount), 0))
        .where(*invoice_filters)
    ).one()
    return {
        "fulfilled_orders": int(order_count or 0),
        "revenue": _amount(order_revenue),
        "invoice_count": int(invoice_count or 0),
        "invoice_total": _amount(invoice_total),
    }


def sales_report(session: Session, start_date: date | None, end_date: date | None) -> dict:
    metrics = _sales_metrics(session, start_date, end_date)
    grouped_orders = session.execute(
        select(
            _date_group(SalesOrder.updated_at).label("day"),
            func.count(SalesOrder.id),
            func.coalesce(func.sum(SalesOrder.total_amount), 0),
        )
        .where(
            SalesOrder.status == "completed",
            *_date_filter(SalesOrder.updated_at, start_date, end_date),
        )
        .group_by(_date_group(SalesOrder.updated_at))
    ).all()
    grouped_invoices = session.execute(
        select(
            CustomerInvoice.invoice_date.label("day"),
            func.count(CustomerInvoice.id),
            func.coalesce(func.sum(CustomerInvoice.total_amount), 0),
        )
        .where(
            CustomerInvoice.status.in_(_REVENUE_STATUSES),
            *_date_filter(CustomerInvoice.invoice_date, start_date, end_date),
        )
        .group_by(CustomerInvoice.invoice_date)
    ).all()
    by_day: dict[date, dict] = {}
    for day, count, total in grouped_orders:
        key = day if isinstance(day, date) else date.fromisoformat(str(day))
        by_day[key] = {
            "date": key,
            "fulfilled_order_count": int(count or 0),
            "fulfilled_order_revenue": _amount(total),
            "invoice_count": 0,
            "invoice_total": _ZERO,
        }
    for day, count, total in grouped_invoices:
        key = day if isinstance(day, date) else date.fromisoformat(str(day))
        row = by_day.setdefault(
            key,
            {
                "date": key,
                "fulfilled_order_count": 0,
                "fulfilled_order_revenue": _ZERO,
                "invoice_count": 0,
                "invoice_total": _ZERO,
            },
        )
        row["invoice_count"] = int(count or 0)
        row["invoice_total"] = _amount(total)
    return {
        "start_date": start_date,
        "end_date": end_date,
        **metrics,
        "by_date": [by_day[key] for key in sorted(by_day)],
    }


def _purchase_metrics(session: Session, start_date: date | None, end_date: date | None) -> dict:
    po_count, po_total = session.execute(
        select(func.count(PurchaseOrder.id), func.coalesce(func.sum(PurchaseOrder.total_amount), 0))
        .where(
            PurchaseOrder.status.in_(_PURCHASE_ORDER_STATUSES),
            *_date_filter(PurchaseOrder.order_date, start_date, end_date),
        )
    ).one()
    bill_count, bill_total = session.execute(
        select(func.count(SupplierBill.id), func.coalesce(func.sum(SupplierBill.total_amount), 0))
        .where(
            SupplierBill.status.in_(_REVENUE_STATUSES),
            *_date_filter(SupplierBill.bill_date, start_date, end_date),
        )
    ).one()
    return {
        "purchase_order_count": int(po_count or 0),
        "purchase_order_total": _amount(po_total),
        "supplier_bill_count": int(bill_count or 0),
        "supplier_bill_total": _amount(bill_total),
    }


def purchases_report(session: Session, start_date: date | None, end_date: date | None) -> dict:
    metrics = _purchase_metrics(session, start_date, end_date)
    grouped_pos = session.execute(
        select(
            PurchaseOrder.order_date,
            func.count(PurchaseOrder.id),
            func.coalesce(func.sum(PurchaseOrder.total_amount), 0),
        )
        .where(
            PurchaseOrder.status.in_(_PURCHASE_ORDER_STATUSES),
            *_date_filter(PurchaseOrder.order_date, start_date, end_date),
        )
        .group_by(PurchaseOrder.order_date)
    ).all()
    grouped_bills = session.execute(
        select(
            SupplierBill.bill_date,
            func.count(SupplierBill.id),
            func.coalesce(func.sum(SupplierBill.total_amount), 0),
        )
        .where(
            SupplierBill.status.in_(_REVENUE_STATUSES),
            *_date_filter(SupplierBill.bill_date, start_date, end_date),
        )
        .group_by(SupplierBill.bill_date)
    ).all()
    by_day: dict[date, dict] = {}
    for day, count, total in grouped_pos:
        by_day[day] = {
            "date": day,
            "purchase_order_count": int(count or 0),
            "purchase_order_total": _amount(total),
            "supplier_bill_count": 0,
            "supplier_bill_total": _ZERO,
        }
    for day, count, total in grouped_bills:
        row = by_day.setdefault(
            day,
            {
                "date": day,
                "purchase_order_count": 0,
                "purchase_order_total": _ZERO,
                "supplier_bill_count": 0,
                "supplier_bill_total": _ZERO,
            },
        )
        row["supplier_bill_count"] = int(count or 0)
        row["supplier_bill_total"] = _amount(total)
    return {
        "start_date": start_date,
        "end_date": end_date,
        **metrics,
        "by_date": [by_day[key] for key in sorted(by_day)],
    }


def _balance_metrics(
    session: Session,
    *,
    model,
    date_column,
    eligible_statuses: tuple[str, ...],
    start_date: date | None,
    end_date: date | None,
    today: date,
) -> dict:
    outstanding = model.total_amount - model.amount_paid
    count, invoiced, paid, balance, overdue = session.execute(
        select(
            func.count(model.id),
            func.coalesce(func.sum(model.total_amount), 0),
            func.coalesce(func.sum(model.amount_paid), 0),
            func.coalesce(func.sum(outstanding), 0),
            func.coalesce(func.sum(case((model.due_date < today, outstanding), else_=0)), 0),
        ).where(
            model.status.in_(eligible_statuses),
            *_date_filter(date_column, start_date, end_date),
        )
    ).one()
    return {
        "start_date": start_date,
        "end_date": end_date,
        "document_count": int(count or 0),
        "invoiced": _amount(invoiced),
        "paid": _amount(paid),
        "outstanding": _amount(balance),
        "overdue": _amount(overdue),
    }


def receivables_report(
    session: Session, start_date: date | None, end_date: date | None, today: date
) -> dict:
    return _balance_metrics(
        session,
        model=CustomerInvoice,
        date_column=CustomerInvoice.invoice_date,
        eligible_statuses=_REVENUE_STATUSES,
        start_date=start_date,
        end_date=end_date,
        today=today,
    )


def payables_report(
    session: Session, start_date: date | None, end_date: date | None, today: date
) -> dict:
    return _balance_metrics(
        session,
        model=SupplierBill,
        date_column=SupplierBill.bill_date,
        eligible_statuses=_REVENUE_STATUSES,
        start_date=start_date,
        end_date=end_date,
        today=today,
    )


def inventory_counts(session: Session) -> dict[str, int]:
    quantity = func.coalesce(InventoryBalance.quantity, 0)
    total, low, out = session.execute(
        select(
            func.count(Product.id),
            func.coalesce(func.sum(case((Product.reorder_level.is_not(None) & (quantity <= Product.reorder_level), 1), else_=0)), 0),
            func.coalesce(func.sum(case((quantity == 0, 1), else_=0)), 0),
        )
        .select_from(Product)
        .outerjoin(InventoryBalance, InventoryBalance.product_id == Product.id)
        .where(Product.is_active.is_(True), Product.tracks_inventory.is_(True))
    ).one()
    return {"total_products": int(total or 0), "low_stock_products": int(low or 0), "out_of_stock_products": int(out or 0)}


def inventory_report(
    session: Session,
    start_date: date | None,
    end_date: date | None,
    *,
    low_stock_only: bool,
    limit: int,
    offset: int,
) -> dict:
    quantity = func.coalesce(InventoryBalance.quantity, 0)
    item_query = (
        select(Product.id, Product.sku, Product.name, UnitOfMeasure.code, quantity, Product.reorder_level)
        .join(UnitOfMeasure, UnitOfMeasure.id == Product.unit_id)
        .outerjoin(InventoryBalance, InventoryBalance.product_id == Product.id)
        .where(Product.is_active.is_(True), Product.tracks_inventory.is_(True))
    )
    if low_stock_only:
        item_query = item_query.where(Product.reorder_level.is_not(None), quantity <= Product.reorder_level)
    item_rows = session.execute(
        item_query.order_by(Product.sku, Product.id).limit(limit).offset(offset)
    ).all()
    stock_items = [
        {
            "product_id": product_id,
            "sku": sku,
            "name": name,
            "unit_code": unit_code,
            "quantity": _amount(stock_quantity),
            "reorder_level": reorder_level,
            "is_low_stock": reorder_level is not None and stock_quantity <= reorder_level,
        }
        for product_id, sku, name, unit_code, stock_quantity, reorder_level in item_rows
    ]
    movement_query = (
        select(
            Product.id,
            Product.sku,
            Product.name,
            UnitOfMeasure.code,
            func.coalesce(func.sum(case((InventoryTransaction.transaction_type == "stock_in", InventoryTransaction.quantity), else_=0)), 0),
            func.coalesce(func.sum(case((InventoryTransaction.transaction_type == "stock_out", InventoryTransaction.quantity), else_=0)), 0),
            func.coalesce(func.sum(case((InventoryTransaction.transaction_type == "stock_in", 1), else_=0)), 0),
            func.coalesce(func.sum(case((InventoryTransaction.transaction_type == "stock_out", 1), else_=0)), 0),
        )
        .join(Product, Product.id == InventoryTransaction.product_id)
        .join(UnitOfMeasure, UnitOfMeasure.id == Product.unit_id)
        .where(Product.is_active.is_(True), *_date_filter(InventoryTransaction.transaction_date, start_date, end_date))
        .group_by(Product.id, Product.sku, Product.name, UnitOfMeasure.code)
        .order_by(Product.sku, Product.id)
        .limit(limit)
        .offset(offset)
    )
    movement_rows = session.execute(movement_query).all()
    movements = [
        {
            "product_id": product_id,
            "sku": sku,
            "name": name,
            "unit_code": unit_code,
            "stock_in_quantity": _amount(stock_in),
            "stock_out_quantity": _amount(stock_out),
            "stock_in_count": int(stock_in_count or 0),
            "stock_out_count": int(stock_out_count or 0),
        }
        for product_id, sku, name, unit_code, stock_in, stock_out, stock_in_count, stock_out_count in movement_rows
    ]
    counts = inventory_counts(session)
    return {
        "start_date": start_date,
        "end_date": end_date,
        **counts,
        "stock_items": stock_items,
        "movements": movements,
    }


def dashboard_report(session: Session, start_date: date | None, end_date: date | None, today: date) -> dict:
    sales = _sales_metrics(session, start_date, end_date)
    purchases = _purchase_metrics(session, start_date, end_date)
    receivables = receivables_report(session, start_date, end_date, today)
    payables = payables_report(session, start_date, end_date, today)
    inventory = inventory_counts(session)
    return {
        "start_date": start_date,
        "end_date": end_date,
        "sales_revenue": sales["revenue"],
        "fulfilled_orders": sales["fulfilled_orders"],
        "invoice_total": sales["invoice_total"],
        "purchase_order_total": purchases["purchase_order_total"],
        "supplier_bill_total": purchases["supplier_bill_total"],
        "receivables_outstanding": receivables["outstanding"],
        "receivables_overdue": receivables["overdue"],
        "payables_outstanding": payables["outstanding"],
        "payables_overdue": payables["overdue"],
        "tracked_products": inventory["total_products"],
        "low_stock_products": inventory["low_stock_products"],
        "out_of_stock_products": inventory["out_of_stock_products"],
    }
