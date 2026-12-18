"""Enforce purchase receipt and stock ledger consistency.

Revision ID: 20261218_10
Revises: 20261216_09
Create Date: 2026-12-18
"""

from typing import Sequence

from alembic import op

revision: str = "20261218_10"
down_revision: str | None = "20261216_09"
branch_labels: Sequence[str] | None = None
depends_on: Sequence[str] | None = None


def upgrade() -> None:
    # Fail safely instead of installing guards over purchase history that is
    # already inconsistent from a manual or older write path.
    op.execute(
        """
        DO $$
        BEGIN
            IF EXISTS (
                SELECT 1
                FROM goods_receipt_lines AS grl
                JOIN purchase_order_lines AS pol
                  ON pol.id = grl.purchase_order_line_id
                 AND pol.purchase_order_id = grl.purchase_order_id
                JOIN inventory_transactions AS it
                  ON it.id = grl.inventory_transaction_id
                WHERE it.transaction_type <> 'stock_in'
                   OR it.product_id <> pol.product_id
                   OR it.quantity <> grl.quantity
            ) THEN
                RAISE EXCEPTION 'Existing goods receipt lines do not match their stock ledger entries.';
            END IF;

            IF EXISTS (
                SELECT 1
                FROM purchase_order_lines AS pol
                LEFT JOIN goods_receipt_lines AS grl
                  ON grl.purchase_order_line_id = pol.id
                GROUP BY pol.id, pol.quantity_ordered, pol.quantity_received
                HAVING pol.quantity_received <> COALESCE(SUM(grl.quantity), 0)
                    OR COALESCE(SUM(grl.quantity), 0) > pol.quantity_ordered
            ) THEN
                RAISE EXCEPTION 'Existing purchase-order received quantities do not match receipt history.';
            END IF;

            IF EXISTS (
                SELECT 1
                FROM goods_receipts AS gr
                WHERE NOT EXISTS (
                    SELECT 1 FROM goods_receipt_lines AS grl WHERE grl.receipt_id = gr.id
                )
            ) THEN
                RAISE EXCEPTION 'Existing goods receipts without lines cannot be protected.';
            END IF;
        END
        $$;
        """
    )
    op.execute(
        """
        CREATE OR REPLACE FUNCTION ventra_validate_goods_receipt_line()
        RETURNS trigger
        LANGUAGE plpgsql
        AS $$
        DECLARE
            order_product_id uuid;
            product_type text;
            tracks_inventory boolean;
            inventory_product_id uuid;
            inventory_transaction_type text;
            inventory_quantity numeric;
        BEGIN
            SELECT pol.product_id, p.product_type, p.tracks_inventory
              INTO order_product_id, product_type, tracks_inventory
              FROM purchase_order_lines AS pol
              JOIN products AS p ON p.id = pol.product_id
             WHERE pol.id = NEW.purchase_order_line_id
               AND pol.purchase_order_id = NEW.purchase_order_id
             FOR UPDATE OF pol, p;

            IF NOT FOUND THEN
                RAISE EXCEPTION 'Goods receipt line does not reference a product on its purchase order.'
                    USING ERRCODE = '23514';
            END IF;

            SELECT it.product_id, it.transaction_type, it.quantity
              INTO inventory_product_id, inventory_transaction_type, inventory_quantity
              FROM inventory_transactions AS it
             WHERE it.id = NEW.inventory_transaction_id;

            IF NOT FOUND
               OR product_type <> 'inventory'
               OR tracks_inventory IS NOT TRUE
               OR inventory_transaction_type <> 'stock_in'
               OR inventory_product_id <> order_product_id
               OR inventory_quantity <> NEW.quantity THEN
                RAISE EXCEPTION 'Goods receipt line does not match its inventory stock-in transaction.'
                    USING ERRCODE = '23514';
            END IF;

            RETURN NEW;
        END;
        $$;
        """
    )
    op.execute(
        """
        CREATE TRIGGER trg_validate_goods_receipt_line
        BEFORE INSERT ON goods_receipt_lines
        FOR EACH ROW EXECUTE FUNCTION ventra_validate_goods_receipt_line();
        """
    )
    op.execute(
        """
        CREATE OR REPLACE FUNCTION ventra_assert_purchase_received_quantity()
        RETURNS trigger
        LANGUAGE plpgsql
        AS $$
        DECLARE
            target_line_id uuid;
            ordered_quantity numeric;
            stored_received_quantity numeric;
            receipt_quantity numeric;
        BEGIN
            IF TG_TABLE_NAME = 'goods_receipt_lines' THEN
                target_line_id := NEW.purchase_order_line_id;
            ELSE
                target_line_id := NEW.id;
            END IF;

            SELECT pol.quantity_ordered,
                   pol.quantity_received,
                   COALESCE(SUM(grl.quantity), 0)
              INTO ordered_quantity, stored_received_quantity, receipt_quantity
              FROM purchase_order_lines AS pol
              LEFT JOIN goods_receipt_lines AS grl
                ON grl.purchase_order_line_id = pol.id
             WHERE pol.id = target_line_id
             GROUP BY pol.id, pol.quantity_ordered, pol.quantity_received;

            IF NOT FOUND THEN
                RETURN NULL;
            END IF;

            IF stored_received_quantity <> receipt_quantity
               OR receipt_quantity > ordered_quantity THEN
                RAISE EXCEPTION 'Purchase-order received quantity does not match goods receipt history.'
                    USING ERRCODE = '23514';
            END IF;
            RETURN NULL;
        END;
        $$;
        """
    )
    op.execute(
        """
        CREATE CONSTRAINT TRIGGER trg_purchase_order_received_quantity_consistent
        AFTER INSERT OR UPDATE ON purchase_order_lines
        DEFERRABLE INITIALLY DEFERRED
        FOR EACH ROW EXECUTE FUNCTION ventra_assert_purchase_received_quantity();
        """
    )
    op.execute(
        """
        CREATE CONSTRAINT TRIGGER trg_goods_receipt_line_received_quantity_consistent
        AFTER INSERT ON goods_receipt_lines
        DEFERRABLE INITIALLY DEFERRED
        FOR EACH ROW EXECUTE FUNCTION ventra_assert_purchase_received_quantity();
        """
    )
    op.execute(
        """
        CREATE OR REPLACE FUNCTION ventra_assert_goods_receipt_has_lines()
        RETURNS trigger
        LANGUAGE plpgsql
        AS $$
        BEGIN
            IF NOT EXISTS (
                SELECT 1 FROM goods_receipt_lines WHERE receipt_id = NEW.id
            ) THEN
                RAISE EXCEPTION 'A goods receipt must contain at least one line.'
                    USING ERRCODE = '23514';
            END IF;
            RETURN NULL;
        END;
        $$;
        """
    )
    op.execute(
        """
        CREATE CONSTRAINT TRIGGER trg_goods_receipt_must_have_lines
        AFTER INSERT ON goods_receipts
        DEFERRABLE INITIALLY DEFERRED
        FOR EACH ROW EXECUTE FUNCTION ventra_assert_goods_receipt_has_lines();
        """
    )
    op.execute(
        """
        CREATE OR REPLACE FUNCTION ventra_prevent_goods_receipt_mutation()
        RETURNS trigger
        LANGUAGE plpgsql
        AS $$
        BEGIN
            RAISE EXCEPTION 'Goods receipt history is immutable.'
                USING ERRCODE = '55000';
            RETURN OLD;
        END;
        $$;
        """
    )
    op.execute(
        """
        CREATE TRIGGER trg_goods_receipts_immutable
        BEFORE UPDATE OR DELETE ON goods_receipts
        FOR EACH ROW EXECUTE FUNCTION ventra_prevent_goods_receipt_mutation();
        """
    )
    op.execute(
        """
        CREATE TRIGGER trg_goods_receipt_lines_immutable
        BEFORE UPDATE OR DELETE ON goods_receipt_lines
        FOR EACH ROW EXECUTE FUNCTION ventra_prevent_goods_receipt_mutation();
        """
    )
    op.execute(
        """
        CREATE OR REPLACE FUNCTION ventra_prevent_linked_inventory_transaction_mutation()
        RETURNS trigger
        LANGUAGE plpgsql
        AS $$
        BEGIN
            IF EXISTS (
                SELECT 1 FROM goods_receipt_lines
                WHERE inventory_transaction_id = OLD.id
            ) THEN
                RAISE EXCEPTION 'Inventory transactions linked to a goods receipt are immutable.'
                    USING ERRCODE = '55000';
            END IF;
            RETURN OLD;
        END;
        $$;
        """
    )
    op.execute(
        """
        CREATE TRIGGER trg_receipt_inventory_transactions_immutable
        BEFORE UPDATE OR DELETE ON inventory_transactions
        FOR EACH ROW EXECUTE FUNCTION ventra_prevent_linked_inventory_transaction_mutation();
        """
    )


def downgrade() -> None:
    op.execute(
        "DROP TRIGGER IF EXISTS trg_receipt_inventory_transactions_immutable ON inventory_transactions"
    )
    op.execute("DROP FUNCTION IF EXISTS ventra_prevent_linked_inventory_transaction_mutation()")
    op.execute("DROP TRIGGER IF EXISTS trg_goods_receipt_lines_immutable ON goods_receipt_lines")
    op.execute("DROP TRIGGER IF EXISTS trg_goods_receipts_immutable ON goods_receipts")
    op.execute("DROP FUNCTION IF EXISTS ventra_prevent_goods_receipt_mutation()")
    op.execute("DROP TRIGGER IF EXISTS trg_goods_receipt_must_have_lines ON goods_receipts")
    op.execute("DROP FUNCTION IF EXISTS ventra_assert_goods_receipt_has_lines()")
    op.execute(
        "DROP TRIGGER IF EXISTS trg_goods_receipt_line_received_quantity_consistent ON goods_receipt_lines"
    )
    op.execute(
        "DROP TRIGGER IF EXISTS trg_purchase_order_received_quantity_consistent ON purchase_order_lines"
    )
    op.execute("DROP FUNCTION IF EXISTS ventra_assert_purchase_received_quantity()")
    op.execute("DROP TRIGGER IF EXISTS trg_validate_goods_receipt_line ON goods_receipt_lines")
    op.execute("DROP FUNCTION IF EXISTS ventra_validate_goods_receipt_line()")
