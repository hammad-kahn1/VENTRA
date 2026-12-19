"""RBAC-protected read-only business reports."""

from datetime import date

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from app.core.auth import require_permission
from app.database.session import get_db_session
from app.models.identity import User
from app.schemas.reports import (
    BalanceReport,
    DashboardReport,
    InventoryReport,
    PurchasesReport,
    ReportDateRange,
    SalesReport,
)
from app.services import reports as report_queries

router = APIRouter()


def get_report_date_range(
    start_date: date | None = Query(default=None),
    end_date: date | None = Query(default=None),
) -> ReportDateRange:
    if start_date is not None and end_date is not None and start_date > end_date:
        raise HTTPException(status_code=422, detail="start_date cannot be after end_date.")
    return ReportDateRange(start_date=start_date, end_date=end_date)


@router.get("/sales", response_model=SalesReport)
def get_sales_report(
    date_range: ReportDateRange = Depends(get_report_date_range),
    _principal: User = Depends(require_permission("reports:sales:read")),
    session: Session = Depends(get_db_session, scope="function"),
) -> SalesReport:
    return SalesReport.model_validate(
        report_queries.sales_report(session, date_range.start_date, date_range.end_date)
    )


@router.get("/purchases", response_model=PurchasesReport)
def get_purchases_report(
    date_range: ReportDateRange = Depends(get_report_date_range),
    _principal: User = Depends(require_permission("reports:purchases:read")),
    session: Session = Depends(get_db_session, scope="function"),
) -> PurchasesReport:
    return PurchasesReport.model_validate(
        report_queries.purchases_report(session, date_range.start_date, date_range.end_date)
    )


@router.get("/accounts-receivable", response_model=BalanceReport)
def get_accounts_receivable_report(
    date_range: ReportDateRange = Depends(get_report_date_range),
    _principal: User = Depends(require_permission("reports:receivables:read")),
    session: Session = Depends(get_db_session, scope="function"),
) -> BalanceReport:
    return BalanceReport.model_validate(
        report_queries.receivables_report(
            session, date_range.start_date, date_range.end_date, date.today()
        )
    )


@router.get("/accounts-payable", response_model=BalanceReport)
def get_accounts_payable_report(
    date_range: ReportDateRange = Depends(get_report_date_range),
    _principal: User = Depends(require_permission("reports:payables:read")),
    session: Session = Depends(get_db_session, scope="function"),
) -> BalanceReport:
    return BalanceReport.model_validate(
        report_queries.payables_report(
            session, date_range.start_date, date_range.end_date, date.today()
        )
    )


@router.get("/inventory", response_model=InventoryReport)
def get_inventory_report(
    date_range: ReportDateRange = Depends(get_report_date_range),
    low_stock_only: bool = False,
    limit: int = Query(default=50, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    _principal: User = Depends(require_permission("reports:inventory:read")),
    session: Session = Depends(get_db_session, scope="function"),
) -> InventoryReport:
    return InventoryReport.model_validate(
        report_queries.inventory_report(
            session,
            date_range.start_date,
            date_range.end_date,
            low_stock_only=low_stock_only,
            limit=limit,
            offset=offset,
        )
    )


@router.get("/dashboard", response_model=DashboardReport)
def get_dashboard_report(
    date_range: ReportDateRange = Depends(get_report_date_range),
    _principal: User = Depends(require_permission("reports:dashboard:read")),
    session: Session = Depends(get_db_session, scope="function"),
) -> DashboardReport:
    return DashboardReport.model_validate(
        report_queries.dashboard_report(
            session, date_range.start_date, date_range.end_date, date.today()
        )
    )
