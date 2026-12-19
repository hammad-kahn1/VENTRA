"""Fix ambiguous column references in the financial integrity trigger functions.

The functions created by 20261219_13 (customer invoices) and 20261219_14
(supplier bills) declared a PL/pgSQL variable named ``line_total`` and then
ran ``SELECT SUM(line_total) INTO line_total``. PostgreSQL rejects that as an
ambiguous column reference, so every deferred integrity check failed at
COMMIT and no invoice or supplier bill could be created on PostgreSQL.

This revision replaces both functions in place (same names and signatures,
so existing triggers keep pointing at them) with unambiguous variable names
and table-qualified columns. The checks themselves are unchanged.

Revision ID: 20261219_17
Revises: 20261219_16
Create Date: 2026-12-19
"""

from typing import Sequence

from alembic import op

revision: str = "20261219_17"
down_revision: str | None = "20261219_16"
branch_labels: Sequence[str] | None = None
depends_on: Sequence[str] | None = None


def upgrade() -> None:
    op.execute(
        """
        CREATE OR REPLACE FUNCTION ventra_validate_invoice_financial_integrity()
        RETURNS trigger
        LANGUAGE plpgsql
        AS $$
        DECLARE
            v_invoice_id uuid;
            v_invoice_total numeric;
            v_invoice_paid numeric;
            v_lines_total numeric;
            v_payments_total numeric;
        BEGIN
            IF TG_TABLE_NAME = 'customer_invoices' THEN
                v_invoice_id := NEW.id;
            ELSIF TG_OP = 'DELETE' THEN
                v_invoice_id := OLD.invoice_id;
            ELSE
                v_invoice_id := NEW.invoice_id;
            END IF;

            SELECT ci.total_amount, ci.amount_paid
              INTO v_invoice_total, v_invoice_paid
              FROM customer_invoices AS ci
             WHERE ci.id = v_invoice_id;
            IF NOT FOUND THEN
                RETURN NULL;
            END IF;

            SELECT COALESCE(SUM(cil.line_total), 0)
              INTO v_lines_total
              FROM customer_invoice_lines AS cil
             WHERE cil.invoice_id = v_invoice_id;
            SELECT COALESCE(SUM(cp.amount), 0)
              INTO v_payments_total
              FROM customer_payments AS cp
             WHERE cp.invoice_id = v_invoice_id;

            IF v_lines_total <> v_invoice_total THEN
                RAISE EXCEPTION 'Invoice total must equal the sum of invoice lines.'
                    USING ERRCODE = '23514';
            END IF;
            IF v_payments_total <> v_invoice_paid THEN
                RAISE EXCEPTION 'Invoice paid balance must equal the payment history.'
                    USING ERRCODE = '23514';
            END IF;
            RETURN NULL;
        END;
        $$;
        """
    )
    op.execute(
        """
        CREATE OR REPLACE FUNCTION ventra_validate_supplier_bill_financial_integrity()
        RETURNS trigger
        LANGUAGE plpgsql
        AS $$
        DECLARE
            v_bill_id uuid;
            v_bill_total numeric;
            v_bill_paid numeric;
            v_lines_total numeric;
            v_payments_total numeric;
        BEGIN
            IF TG_TABLE_NAME = 'supplier_bills' THEN
                v_bill_id := NEW.id;
            ELSIF TG_OP = 'DELETE' THEN
                v_bill_id := OLD.bill_id;
            ELSE
                v_bill_id := NEW.bill_id;
            END IF;

            SELECT sb.total_amount, sb.amount_paid
              INTO v_bill_total, v_bill_paid
              FROM supplier_bills AS sb
             WHERE sb.id = v_bill_id;
            IF NOT FOUND THEN
                RETURN NULL;
            END IF;

            SELECT COALESCE(SUM(sbl.line_total), 0)
              INTO v_lines_total
              FROM supplier_bill_lines AS sbl
             WHERE sbl.bill_id = v_bill_id;
            SELECT COALESCE(SUM(sp.amount), 0)
              INTO v_payments_total
              FROM supplier_payments AS sp
             WHERE sp.bill_id = v_bill_id;

            IF v_lines_total <> v_bill_total THEN
                RAISE EXCEPTION 'Supplier bill total must equal its line totals.'
                    USING ERRCODE = '23514';
            END IF;
            IF v_payments_total <> v_bill_paid THEN
                RAISE EXCEPTION 'Supplier bill paid balance must equal its payment history.'
                    USING ERRCODE = '23514';
            END IF;
            RETURN NULL;
        END;
        $$;
        """
    )


def downgrade() -> None:
    # Intentionally keeps the corrected functions: restoring the previous
    # bodies would only reintroduce a defect that blocks every invoice and
    # supplier bill. Signatures and trigger bindings are identical, and
    # downgrading past 20261219_14 / 20261219_13 still drops the functions.
    pass
