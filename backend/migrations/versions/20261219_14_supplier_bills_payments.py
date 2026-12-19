"""Add supplier bills, immutable payment history, and payable permissions.

Revision ID: 20261219_14
Revises: 20261219_13
Create Date: 2026-12-19
"""

from typing import Sequence
import uuid

from alembic import op
import sqlalchemy as sa

revision: str = "20261219_14"
down_revision: str | None = "20261219_13"
branch_labels: Sequence[str] | None = None
depends_on: Sequence[str] | None = None

ADMIN_ROLE_ID = uuid.UUID("00000000-0000-4000-8000-000000000001")
PERMISSIONS = (
    (uuid.UUID("00000000-0000-4000-8000-000000000084"), "supplier_bills:read", "Read supplier bills"),
    (uuid.UUID("00000000-0000-4000-8000-000000000085"), "supplier_bills:create", "Create supplier bills"),
    (uuid.UUID("00000000-0000-4000-8000-000000000086"), "supplier_bills:issue", "Issue supplier bills"),
    (uuid.UUID("00000000-0000-4000-8000-000000000087"), "supplier_bills:cancel", "Cancel unpaid supplier bills"),
    (uuid.UUID("00000000-0000-4000-8000-000000000088"), "supplier_payments:read", "Read outgoing supplier payments"),
    (uuid.UUID("00000000-0000-4000-8000-000000000089"), "supplier_payments:create", "Record supplier payments"),
)
AUDIT_EVENT_IDS = tuple(
    uuid.UUID(f"00000000-0000-4000-8000-{value:012d}") for value in range(90, 96)
)


def upgrade() -> None:
    op.create_unique_constraint(
        "uq_purchase_orders_id_supplier", "purchase_orders", ["id", "supplier_id"]
    )
    op.create_table(
        "supplier_bill_counters",
        sa.Column("document_type", sa.String(length=24), nullable=False),
        sa.Column("next_value", sa.BigInteger(), nullable=False),
        sa.CheckConstraint(
            "document_type = 'supplier_bill'", name="ck_supplier_bill_counter_type"
        ),
        sa.CheckConstraint("next_value > 0", name="ck_supplier_bill_counter_next_value"),
        sa.PrimaryKeyConstraint("document_type"),
    )
    counters = sa.table(
        "supplier_bill_counters",
        sa.column("document_type", sa.String(length=24)),
        sa.column("next_value", sa.BigInteger()),
    )
    op.bulk_insert(counters, [{"document_type": "supplier_bill", "next_value": 1}])

    op.create_table(
        "supplier_bills",
        sa.Column("id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("bill_number", sa.String(length=32), nullable=False),
        sa.Column("supplier_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("purchase_order_id", sa.Uuid(as_uuid=True), nullable=True),
        sa.Column("goods_receipt_id", sa.Uuid(as_uuid=True), nullable=True),
        sa.Column("supplier_invoice_reference", sa.String(length=120), nullable=True),
        sa.Column("status", sa.String(length=20), server_default=sa.text("'draft'"), nullable=False),
        sa.Column("bill_date", sa.Date(), nullable=False),
        sa.Column("due_date", sa.Date(), nullable=False),
        sa.Column("total_amount", sa.Numeric(precision=31, scale=2), nullable=False),
        sa.Column("amount_paid", sa.Numeric(precision=31, scale=2), server_default=sa.text("0"), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.CheckConstraint(
            "status IN ('draft', 'issued', 'partially_paid', 'paid', 'cancelled')",
            name="ck_supplier_bills_status",
        ),
        sa.CheckConstraint("total_amount >= 0", name="ck_supplier_bills_total_nonnegative"),
        sa.CheckConstraint(
            "amount_paid >= 0 AND amount_paid <= total_amount",
            name="ck_supplier_bills_amount_paid_range",
        ),
        sa.CheckConstraint("due_date >= bill_date", name="ck_supplier_bills_due_date"),
        sa.CheckConstraint(
            "goods_receipt_id IS NULL OR purchase_order_id IS NOT NULL",
            name="ck_supplier_bills_receipt_requires_order",
        ),
        sa.CheckConstraint(
            "status NOT IN ('draft', 'issued', 'cancelled') OR amount_paid = 0",
            name="ck_supplier_bills_unpaid_states",
        ),
        sa.CheckConstraint(
            "status <> 'partially_paid' OR (amount_paid > 0 AND amount_paid < total_amount)",
            name="ck_supplier_bills_partial_balance",
        ),
        sa.CheckConstraint(
            "status <> 'paid' OR amount_paid = total_amount",
            name="ck_supplier_bills_paid_balance",
        ),
        sa.ForeignKeyConstraint(["supplier_id"], ["suppliers.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(
            ["purchase_order_id", "supplier_id"],
            ["purchase_orders.id", "purchase_orders.supplier_id"],
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["goods_receipt_id", "purchase_order_id"],
            ["goods_receipts.id", "goods_receipts.purchase_order_id"],
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("bill_number", name="uq_supplier_bills_bill_number"),
    )
    op.create_index(
        "ix_supplier_bills_supplier_date", "supplier_bills", ["supplier_id", "bill_date"]
    )
    op.create_index(
        "ix_supplier_bills_status_due_date", "supplier_bills", ["status", "due_date"]
    )
    op.execute(
        "CREATE UNIQUE INDEX uq_supplier_bills_supplier_reference_ci "
        "ON supplier_bills (supplier_id, lower(supplier_invoice_reference)) "
        "WHERE supplier_invoice_reference IS NOT NULL"
    )

    op.create_table(
        "supplier_bill_lines",
        sa.Column("id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("bill_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("line_number", sa.BigInteger(), nullable=False),
        sa.Column("description", sa.Text(), nullable=False),
        sa.Column("quantity", sa.Numeric(precision=18, scale=3), nullable=False),
        sa.Column("unit_price", sa.Numeric(precision=14, scale=2), nullable=False),
        sa.Column("line_total", sa.Numeric(precision=29, scale=2), nullable=False),
        sa.CheckConstraint("line_number > 0", name="ck_supplier_bill_lines_number_positive"),
        sa.CheckConstraint(
            "length(trim(description)) > 0", name="ck_supplier_bill_lines_description"
        ),
        sa.CheckConstraint("quantity > 0", name="ck_supplier_bill_lines_quantity_positive"),
        sa.CheckConstraint("unit_price >= 0", name="ck_supplier_bill_lines_price_nonnegative"),
        sa.CheckConstraint("line_total >= 0", name="ck_supplier_bill_lines_total_nonnegative"),
        sa.CheckConstraint(
            "line_total = round(quantity * unit_price, 2)",
            name="ck_supplier_bill_lines_total_matches_price",
        ),
        sa.ForeignKeyConstraint(["bill_id"], ["supplier_bills.id"], ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("bill_id", "line_number", name="uq_supplier_bill_lines_number"),
    )
    op.create_index("ix_supplier_bill_lines_bill_id", "supplier_bill_lines", ["bill_id"])

    op.create_table(
        "supplier_payments",
        sa.Column("id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("bill_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("amount", sa.Numeric(precision=14, scale=2), nullable=False),
        sa.Column("payment_date", sa.Date(), nullable=False),
        sa.Column("reference", sa.String(length=120), nullable=True),
        sa.Column("idempotency_key", sa.String(length=128), nullable=False),
        sa.Column("request_fingerprint", sa.String(length=64), nullable=False),
        sa.Column("created_by", sa.Uuid(as_uuid=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.CheckConstraint("amount > 0", name="ck_supplier_payments_amount_positive"),
        sa.CheckConstraint(
            "length(trim(idempotency_key)) > 0",
            name="ck_supplier_payments_idempotency_key_nonempty",
        ),
        sa.ForeignKeyConstraint(["bill_id"], ["supplier_bills.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["created_by"], ["users.id"], ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("idempotency_key", name="uq_supplier_payments_idempotency_key"),
        sa.UniqueConstraint("bill_id", "reference", name="uq_supplier_payments_bill_reference"),
    )
    op.create_index("ix_supplier_payments_bill_date", "supplier_payments", ["bill_id", "payment_date"])

    op.execute(
        """
        CREATE FUNCTION ventra_prevent_supplier_payment_mutation()
        RETURNS trigger
        LANGUAGE plpgsql
        AS $$
        BEGIN
            RAISE EXCEPTION 'Supplier payment records are immutable.'
                USING ERRCODE = '23514';
        END;
        $$;
        """
    )
    op.execute(
        """
        CREATE TRIGGER trg_supplier_payments_immutable
        BEFORE UPDATE OR DELETE ON supplier_payments
        FOR EACH ROW EXECUTE FUNCTION ventra_prevent_supplier_payment_mutation();
        """
    )
    op.execute(
        """
        CREATE TRIGGER trg_supplier_payments_no_truncate
        BEFORE TRUNCATE ON supplier_payments
        FOR EACH STATEMENT EXECUTE FUNCTION ventra_prevent_supplier_payment_mutation();
        """
    )
    op.execute(
        """
        CREATE FUNCTION ventra_prevent_supplier_bill_deletion()
        RETURNS trigger
        LANGUAGE plpgsql
        AS $$
        BEGIN
            RAISE EXCEPTION 'Supplier bills cannot be deleted.'
                USING ERRCODE = '23514';
        END;
        $$;
        """
    )
    op.execute(
        """
        CREATE TRIGGER trg_supplier_bills_no_delete
        BEFORE DELETE ON supplier_bills
        FOR EACH ROW EXECUTE FUNCTION ventra_prevent_supplier_bill_deletion();
        """
    )
    op.execute(
        """
        CREATE TRIGGER trg_supplier_bills_no_truncate
        BEFORE TRUNCATE ON supplier_bills
        FOR EACH STATEMENT EXECUTE FUNCTION ventra_prevent_supplier_bill_deletion();
        """
    )
    op.execute(
        """
        CREATE FUNCTION ventra_validate_supplier_bill_financial_integrity()
        RETURNS trigger
        LANGUAGE plpgsql
        AS $$
        DECLARE
            target_bill_id uuid;
            bill_total numeric;
            bill_paid numeric;
            line_total numeric;
            payment_total numeric;
        BEGIN
            IF TG_TABLE_NAME = 'supplier_bills' THEN
                target_bill_id := NEW.id;
            ELSIF TG_OP = 'DELETE' THEN
                target_bill_id := OLD.bill_id;
            ELSE
                target_bill_id := NEW.bill_id;
            END IF;

            SELECT total_amount, amount_paid
              INTO bill_total, bill_paid
              FROM supplier_bills
             WHERE id = target_bill_id;
            IF NOT FOUND THEN
                RETURN NULL;
            END IF;

            SELECT COALESCE(SUM(line_total), 0)
              INTO line_total
              FROM supplier_bill_lines
             WHERE bill_id = target_bill_id;
            SELECT COALESCE(SUM(amount), 0)
              INTO payment_total
              FROM supplier_payments
             WHERE bill_id = target_bill_id;

            IF line_total <> bill_total THEN
                RAISE EXCEPTION 'Supplier bill total must equal its line totals.'
                    USING ERRCODE = '23514';
            END IF;
            IF payment_total <> bill_paid THEN
                RAISE EXCEPTION 'Supplier bill paid balance must equal its payment history.'
                    USING ERRCODE = '23514';
            END IF;
            RETURN NULL;
        END;
        $$;
        """
    )
    op.execute(
        """
        CREATE CONSTRAINT TRIGGER trg_supplier_bills_financial_integrity
        AFTER INSERT OR UPDATE ON supplier_bills
        DEFERRABLE INITIALLY DEFERRED
        FOR EACH ROW EXECUTE FUNCTION ventra_validate_supplier_bill_financial_integrity();
        """
    )
    op.execute(
        """
        CREATE CONSTRAINT TRIGGER trg_supplier_bill_lines_financial_integrity
        AFTER INSERT OR UPDATE OR DELETE ON supplier_bill_lines
        DEFERRABLE INITIALLY DEFERRED
        FOR EACH ROW EXECUTE FUNCTION ventra_validate_supplier_bill_financial_integrity();
        """
    )
    op.execute(
        """
        CREATE CONSTRAINT TRIGGER trg_supplier_payments_financial_integrity
        AFTER INSERT ON supplier_payments
        DEFERRABLE INITIALLY DEFERRED
        FOR EACH ROW EXECUTE FUNCTION ventra_validate_supplier_bill_financial_integrity();
        """
    )

    permissions = sa.table(
        "permissions",
        sa.column("id", sa.Uuid(as_uuid=True)),
        sa.column("code", sa.String(length=128)),
        sa.column("description", sa.String(length=255)),
    )
    op.bulk_insert(
        permissions,
        [
            {"id": permission_id, "code": code, "description": description}
            for permission_id, code, description in PERMISSIONS
        ],
    )
    role_permissions = sa.table(
        "role_permissions",
        sa.column("role_id", sa.Uuid(as_uuid=True)),
        sa.column("permission_id", sa.Uuid(as_uuid=True)),
    )
    op.bulk_insert(
        role_permissions,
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
            IF EXISTS (SELECT 1 FROM supplier_payments)
               OR EXISTS (SELECT 1 FROM supplier_bills) THEN
                RAISE EXCEPTION 'Supplier bill and payment history must be archived before downgrade.';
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

    for trigger_name, table_name in (
        ("trg_supplier_payments_immutable", "supplier_payments"),
        ("trg_supplier_payments_no_truncate", "supplier_payments"),
        ("trg_supplier_bills_no_delete", "supplier_bills"),
        ("trg_supplier_bills_no_truncate", "supplier_bills"),
        ("trg_supplier_payments_financial_integrity", "supplier_payments"),
        ("trg_supplier_bill_lines_financial_integrity", "supplier_bill_lines"),
        ("trg_supplier_bills_financial_integrity", "supplier_bills"),
    ):
        op.execute(f"DROP TRIGGER {trigger_name} ON {table_name}")
    op.execute("DROP FUNCTION ventra_prevent_supplier_payment_mutation()")
    op.execute("DROP FUNCTION ventra_prevent_supplier_bill_deletion()")
    op.execute("DROP FUNCTION ventra_validate_supplier_bill_financial_integrity()")
    op.drop_index("ix_supplier_payments_bill_date", table_name="supplier_payments")
    op.drop_table("supplier_payments")
    op.drop_index("ix_supplier_bill_lines_bill_id", table_name="supplier_bill_lines")
    op.drop_table("supplier_bill_lines")
    op.execute("DROP INDEX uq_supplier_bills_supplier_reference_ci")
    op.drop_index("ix_supplier_bills_status_due_date", table_name="supplier_bills")
    op.drop_index("ix_supplier_bills_supplier_date", table_name="supplier_bills")
    op.drop_table("supplier_bills")
    op.drop_table("supplier_bill_counters")
    op.drop_constraint("uq_purchase_orders_id_supplier", "purchase_orders", type_="unique")
