"""Add customer invoices, payment history, and financial permissions.

Revision ID: 20261219_13
Revises: 20261218_12
Create Date: 2026-12-19
"""

from typing import Sequence
import uuid

from alembic import op
import sqlalchemy as sa

revision: str = "20261219_13"
down_revision: str | None = "20261218_12"
branch_labels: Sequence[str] | None = None
depends_on: Sequence[str] | None = None

ADMIN_ROLE_ID = uuid.UUID("00000000-0000-4000-8000-000000000001")
PERMISSIONS = (
    (uuid.UUID("00000000-0000-4000-8000-000000000072"), "invoices:read", "Read customer invoices"),
    (uuid.UUID("00000000-0000-4000-8000-000000000073"), "invoices:create", "Generate customer invoices"),
    (uuid.UUID("00000000-0000-4000-8000-000000000074"), "invoices:issue", "Issue customer invoices"),
    (uuid.UUID("00000000-0000-4000-8000-000000000075"), "invoices:cancel", "Cancel unpaid invoices"),
    (uuid.UUID("00000000-0000-4000-8000-000000000076"), "payments:read", "Read customer payment history"),
    (uuid.UUID("00000000-0000-4000-8000-000000000077"), "payments:create", "Record customer payments"),
)
AUDIT_EVENT_IDS = tuple(
    uuid.UUID(f"00000000-0000-4000-8000-{value:012d}") for value in range(78, 84)
)


def upgrade() -> None:
    op.create_table(
        "invoice_document_counters",
        sa.Column("document_type", sa.String(length=24), nullable=False),
        sa.Column("next_value", sa.BigInteger(), nullable=False),
        sa.CheckConstraint("document_type = 'invoice'", name="ck_invoice_document_counter_type"),
        sa.CheckConstraint("next_value > 0", name="ck_invoice_document_counter_next_value"),
        sa.PrimaryKeyConstraint("document_type"),
    )
    counter = sa.table(
        "invoice_document_counters",
        sa.column("document_type", sa.String(length=24)),
        sa.column("next_value", sa.BigInteger()),
    )
    op.bulk_insert(counter, [{"document_type": "invoice", "next_value": 1}])

    op.create_table(
        "customer_invoices",
        sa.Column("id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("invoice_number", sa.String(length=32), nullable=False),
        sa.Column("sales_order_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("customer_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("status", sa.String(length=20), server_default=sa.text("'draft'"), nullable=False),
        sa.Column("invoice_date", sa.Date(), nullable=False),
        sa.Column("due_date", sa.Date(), nullable=False),
        sa.Column("total_amount", sa.Numeric(precision=25, scale=2), nullable=False),
        sa.Column("amount_paid", sa.Numeric(precision=25, scale=2), server_default=sa.text("0"), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.CheckConstraint(
            "status IN ('draft', 'issued', 'partially_paid', 'paid', 'cancelled')",
            name="ck_customer_invoices_status",
        ),
        sa.CheckConstraint("total_amount >= 0", name="ck_customer_invoices_total_nonnegative"),
        sa.CheckConstraint(
            "amount_paid >= 0 AND amount_paid <= total_amount",
            name="ck_customer_invoices_amount_paid_range",
        ),
        sa.CheckConstraint("due_date >= invoice_date", name="ck_customer_invoices_due_date"),
        sa.CheckConstraint(
            "status NOT IN ('draft', 'issued', 'cancelled') OR amount_paid = 0",
            name="ck_customer_invoices_unpaid_states",
        ),
        sa.CheckConstraint(
            "status <> 'partially_paid' OR (amount_paid > 0 AND amount_paid < total_amount)",
            name="ck_customer_invoices_partial_balance",
        ),
        sa.CheckConstraint(
            "status <> 'paid' OR amount_paid = total_amount",
            name="ck_customer_invoices_paid_balance",
        ),
        sa.ForeignKeyConstraint(["sales_order_id"], ["sales_orders.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["customer_id"], ["customers.id"], ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("invoice_number", name="uq_customer_invoices_invoice_number"),
        sa.UniqueConstraint("sales_order_id", name="uq_customer_invoices_sales_order_id"),
    )
    op.create_index(
        "ix_customer_invoices_customer_date", "customer_invoices", ["customer_id", "invoice_date"]
    )
    op.create_index(
        "ix_customer_invoices_status_due_date", "customer_invoices", ["status", "due_date"]
    )

    op.create_table(
        "customer_invoice_lines",
        sa.Column("id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("invoice_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("line_number", sa.BigInteger(), nullable=False),
        sa.Column("product_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("sku", sa.String(length=64), nullable=False),
        sa.Column("product_name", sa.String(length=200), nullable=False),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("quantity", sa.Numeric(precision=12, scale=3), nullable=False),
        sa.Column("unit_price", sa.Numeric(precision=14, scale=2), nullable=False),
        sa.Column("line_total", sa.Numeric(precision=24, scale=2), nullable=False),
        sa.CheckConstraint("line_number > 0", name="ck_customer_invoice_lines_number_positive"),
        sa.CheckConstraint("quantity > 0", name="ck_customer_invoice_lines_quantity_positive"),
        sa.CheckConstraint("unit_price >= 0", name="ck_customer_invoice_lines_price_nonnegative"),
        sa.CheckConstraint("line_total >= 0", name="ck_customer_invoice_lines_total_nonnegative"),
        sa.CheckConstraint(
            "line_total = round(quantity * unit_price, 2)",
            name="ck_customer_invoice_lines_total_matches_price",
        ),
        sa.ForeignKeyConstraint(["invoice_id"], ["customer_invoices.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["product_id"], ["products.id"], ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("invoice_id", "line_number", name="uq_customer_invoice_lines_number"),
    )
    op.create_index("ix_customer_invoice_lines_product_id", "customer_invoice_lines", ["product_id"])

    op.create_table(
        "customer_payments",
        sa.Column("id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("invoice_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("amount", sa.Numeric(precision=14, scale=2), nullable=False),
        sa.Column("payment_date", sa.Date(), nullable=False),
        sa.Column("reference", sa.String(length=120), nullable=True),
        sa.Column("idempotency_key", sa.String(length=128), nullable=False),
        sa.Column("request_fingerprint", sa.String(length=64), nullable=False),
        sa.Column("created_by", sa.Uuid(as_uuid=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.CheckConstraint("amount > 0", name="ck_customer_payments_amount_positive"),
        sa.CheckConstraint(
            "length(trim(idempotency_key)) > 0",
            name="ck_customer_payments_idempotency_key_nonempty",
        ),
        sa.ForeignKeyConstraint(["invoice_id"], ["customer_invoices.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["created_by"], ["users.id"], ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("idempotency_key", name="uq_customer_payments_idempotency_key"),
        sa.UniqueConstraint(
            "invoice_id", "reference", name="uq_customer_payments_invoice_reference"
        ),
    )
    op.create_index(
        "ix_customer_payments_invoice_date", "customer_payments", ["invoice_id", "payment_date"]
    )
    op.execute(
        """
        CREATE FUNCTION ventra_prevent_customer_payment_mutation()
        RETURNS trigger
        LANGUAGE plpgsql
        AS $$
        BEGIN
            RAISE EXCEPTION 'Customer payment records are immutable.'
                USING ERRCODE = '23514';
        END;
        $$;
        """
    )
    op.execute(
        """
        CREATE TRIGGER trg_customer_payments_immutable
        BEFORE UPDATE OR DELETE ON customer_payments
        FOR EACH ROW EXECUTE FUNCTION ventra_prevent_customer_payment_mutation();
        """
    )
    op.execute(
        """
        CREATE TRIGGER trg_customer_payments_no_truncate
        BEFORE TRUNCATE ON customer_payments
        FOR EACH STATEMENT EXECUTE FUNCTION ventra_prevent_customer_payment_mutation();
        """
    )
    op.execute(
        """
        CREATE FUNCTION ventra_validate_invoice_financial_integrity()
        RETURNS trigger
        LANGUAGE plpgsql
        AS $$
        DECLARE
            target_invoice_id uuid;
            invoice_total numeric;
            invoice_paid numeric;
            line_total numeric;
            payment_total numeric;
        BEGIN
            IF TG_TABLE_NAME = 'customer_invoices' THEN
                target_invoice_id := NEW.id;
            ELSIF TG_OP = 'DELETE' THEN
                target_invoice_id := OLD.invoice_id;
            ELSE
                target_invoice_id := NEW.invoice_id;
            END IF;

            SELECT total_amount, amount_paid
              INTO invoice_total, invoice_paid
              FROM customer_invoices
             WHERE id = target_invoice_id;
            IF NOT FOUND THEN
                RETURN NULL;
            END IF;

            SELECT COALESCE(SUM(line_total), 0)
              INTO line_total
              FROM customer_invoice_lines
             WHERE invoice_id = target_invoice_id;
            SELECT COALESCE(SUM(amount), 0)
              INTO payment_total
              FROM customer_payments
             WHERE invoice_id = target_invoice_id;

            IF line_total <> invoice_total THEN
                RAISE EXCEPTION 'Invoice total must equal the sum of invoice lines.'
                    USING ERRCODE = '23514';
            END IF;
            IF payment_total <> invoice_paid THEN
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
        CREATE CONSTRAINT TRIGGER trg_customer_invoices_financial_integrity
        AFTER INSERT OR UPDATE ON customer_invoices
        DEFERRABLE INITIALLY DEFERRED
        FOR EACH ROW EXECUTE FUNCTION ventra_validate_invoice_financial_integrity();
        """
    )
    op.execute(
        """
        CREATE CONSTRAINT TRIGGER trg_customer_invoice_lines_financial_integrity
        AFTER INSERT OR UPDATE OR DELETE ON customer_invoice_lines
        DEFERRABLE INITIALLY DEFERRED
        FOR EACH ROW EXECUTE FUNCTION ventra_validate_invoice_financial_integrity();
        """
    )
    op.execute(
        """
        CREATE CONSTRAINT TRIGGER trg_customer_payments_financial_integrity
        AFTER INSERT ON customer_payments
        DEFERRABLE INITIALLY DEFERRED
        FOR EACH ROW EXECUTE FUNCTION ventra_validate_invoice_financial_integrity();
        """
    )

    permission_table = sa.table(
        "permissions",
        sa.column("id", sa.Uuid(as_uuid=True)),
        sa.column("code", sa.String(length=128)),
        sa.column("description", sa.String(length=255)),
    )
    op.bulk_insert(
        permission_table,
        [
            {"id": permission_id, "code": code, "description": description}
            for permission_id, code, description in PERMISSIONS
        ],
    )
    role_permission_table = sa.table(
        "role_permissions",
        sa.column("role_id", sa.Uuid(as_uuid=True)),
        sa.column("permission_id", sa.Uuid(as_uuid=True)),
    )
    op.bulk_insert(
        role_permission_table,
        [
            {"role_id": ADMIN_ROLE_ID, "permission_id": permission_id}
            for permission_id, _, _ in PERMISSIONS
        ],
    )
    for event_id, (permission_id, code, _) in zip(AUDIT_EVENT_IDS, PERMISSIONS):
        op.execute(
            sa.text(
                "INSERT INTO audit_logs "
                "(id, actor_id, action, entity_type, entity_id, event_metadata) "
                "VALUES (:id, NULL, 'role.permission_assigned', 'role', :entity_id, "
                "CAST(:event_metadata AS json))"
            ).bindparams(
                id=event_id,
                entity_id=str(ADMIN_ROLE_ID),
                event_metadata=f'{{"permission":"{code}"}}',
            )
        )


def downgrade() -> None:
    op.execute(
        """
        DO $$
        BEGIN
            IF EXISTS (SELECT 1 FROM customer_payments)
               OR EXISTS (SELECT 1 FROM customer_invoices) THEN
                RAISE EXCEPTION 'Invoice and payment history must be archived before downgrade.';
            END IF;
        END
        $$;
        """
    )
    for event_id in AUDIT_EVENT_IDS:
        op.execute(sa.text("DELETE FROM audit_logs WHERE id = :id").bindparams(id=event_id))
    for permission_id, _, _ in PERMISSIONS:
        op.execute(
            sa.text("DELETE FROM role_permissions WHERE permission_id = :permission_id")
            .bindparams(permission_id=permission_id)
        )
        op.execute(sa.text("DELETE FROM permissions WHERE id = :id").bindparams(id=permission_id))

    op.execute("DROP TRIGGER trg_customer_payments_immutable ON customer_payments")
    op.execute("DROP TRIGGER trg_customer_payments_no_truncate ON customer_payments")
    op.execute("DROP FUNCTION ventra_prevent_customer_payment_mutation()")
    op.execute("DROP TRIGGER trg_customer_payments_financial_integrity ON customer_payments")
    op.execute(
        "DROP TRIGGER trg_customer_invoice_lines_financial_integrity ON customer_invoice_lines"
    )
    op.execute("DROP TRIGGER trg_customer_invoices_financial_integrity ON customer_invoices")
    op.execute("DROP FUNCTION ventra_validate_invoice_financial_integrity()")
    op.drop_index("ix_customer_payments_invoice_date", table_name="customer_payments")
    op.drop_table("customer_payments")
    op.drop_index("ix_customer_invoice_lines_product_id", table_name="customer_invoice_lines")
    op.drop_table("customer_invoice_lines")
    op.drop_index("ix_customer_invoices_status_due_date", table_name="customer_invoices")
    op.drop_index("ix_customer_invoices_customer_date", table_name="customer_invoices")
    op.drop_table("customer_invoices")
    op.drop_table("invoice_document_counters")
