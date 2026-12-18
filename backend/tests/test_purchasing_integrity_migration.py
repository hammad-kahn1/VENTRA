"""Regression checks for PostgreSQL purchase receipt integrity triggers."""

from importlib.util import module_from_spec, spec_from_file_location
from pathlib import Path


def _load_integrity_migration():
    migration_path = (
        Path(__file__).parents[1]
        / "migrations"
        / "versions"
        / "20261218_10_purchase_receipt_integrity.py"
    )
    spec = spec_from_file_location("purchase_receipt_integrity", migration_path)
    assert spec is not None and spec.loader is not None
    module = module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_integrity_migration_declares_database_guards(monkeypatch) -> None:
    migration = _load_integrity_migration()
    statements: list[str] = []

    for operation in ("create_table", "bulk_insert", "create_index"):
        monkeypatch.setattr(migration.op, operation, lambda *args, **kwargs: None)
    monkeypatch.setattr(migration.op, "execute", lambda sql: statements.append(str(sql)))

    migration.upgrade()
    ddl = "\n".join(statements).lower()

    assert migration.revision == "20261218_10"
    assert migration.down_revision == "20261216_09"
    assert "inventory_transaction_type <> 'stock_in'" in ddl
    assert "inventory_product_id <> order_product_id" in ddl
    assert "inventory_quantity <> new.quantity" in ddl
    assert "stored_received_quantity <> receipt_quantity" in ddl
    assert "receipt_quantity > ordered_quantity" in ddl
    assert "create constraint trigger trg_purchase_order_received_quantity_consistent" in ddl
    assert "create constraint trigger trg_goods_receipt_line_received_quantity_consistent" in ddl
    assert ddl.count("deferrable initially deferred") >= 3
    assert "create trigger trg_goods_receipts_immutable" in ddl
    assert "create trigger trg_receipt_inventory_transactions_immutable" in ddl
