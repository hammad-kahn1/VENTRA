"""In-app notifications created by business events, and the inbox API."""

from support import create_role_user, ok


def _tracked_product(api, admin, reorder_level="5.000"):
    unit = ok(api.client.post("/api/v1/units", json={"code": "EA", "name": "Each"}, headers=admin), 201)
    return ok(api.client.post("/api/v1/products", json={
        "sku": "NT-1", "name": "Notified item", "unit_id": unit["id"], "product_type": "inventory",
        "tracks_inventory": True, "reorder_level": reorder_level,
    }, headers=admin), 201)


def test_low_stock_alert_reaches_inventory_readers_once(api) -> None:
    admin = api.admin_headers()
    _, keeper = create_role_user(
        api, admin, role_name="stock_reader", permissions=["inventory:read"], email="keeper@example.com"
    )
    product = _tracked_product(api, admin)
    move = {"product_id": product["id"]}
    ok(api.client.post("/api/v1/inventory/stock-in", json={**move, "quantity": "10.000"}, headers=admin), 201)
    ok(api.client.post("/api/v1/inventory/stock-out", json={**move, "quantity": "6.000"}, headers=admin), 201)
    # Already below the reorder level: no second alert for another small movement.
    ok(api.client.post("/api/v1/inventory/stock-out", json={**move, "quantity": "1.000"}, headers=admin), 201)

    inbox = ok(api.client.get("/api/v1/notifications", headers=keeper))
    assert [item["title"] for item in inbox] == ["Low stock: NT-1 Notified item"]
    assert inbox[0]["body"] == "On hand 4; reorder level 5." and inbox[0]["link"].startswith("/inventory")
    # The actor is not notified about a low-stock level they caused themselves.
    assert ok(api.client.get("/api/v1/notifications/unread-count", headers=admin))["unread"] == 0
    # Members without inventory:read get nothing.
    assert ok(api.client.get("/api/v1/notifications", headers=api.member_headers())) == []

    read = ok(api.client.post(f"/api/v1/notifications/{inbox[0]['id']}/read", headers=keeper))
    assert read["is_read"] is True and read["read_at"]
    assert ok(api.client.get("/api/v1/notifications/unread-count", headers=keeper))["unread"] == 0
    # Someone else's notification is not visible or changeable.
    assert api.client.post(f"/api/v1/notifications/{inbox[0]['id']}/read", headers=admin).status_code == 404


def test_disabled_in_app_preference_suppresses_notifications(api) -> None:
    admin = api.admin_headers()
    _, keeper = create_role_user(
        api, admin, role_name="stock_reader", permissions=["inventory:read"], email="quiet@example.com"
    )
    ok(api.client.put("/api/v1/notifications/preferences",
                      json={"email_enabled": False, "in_app_enabled": False}, headers=keeper))
    product = _tracked_product(api, admin)
    move = {"product_id": product["id"]}
    ok(api.client.post("/api/v1/inventory/stock-in", json={**move, "quantity": "6.000"}, headers=admin), 201)
    ok(api.client.post("/api/v1/inventory/stock-out", json={**move, "quantity": "6.000"}, headers=admin), 201)
    assert ok(api.client.get("/api/v1/notifications", headers=keeper)) == []


def test_purchase_submission_notifies_approvers_and_read_all(api) -> None:
    admin = api.admin_headers()
    _, buyer = create_role_user(api, admin, role_name="buyer", email="buyer@example.com", permissions=[
        "purchase_orders:create", "purchase_orders:submit", "purchase_orders:read",
    ])
    supplier = ok(api.client.post("/api/v1/suppliers", json={"name": "Parts Co"}, headers=admin), 201)
    product = _tracked_product(api, admin)
    order = ok(api.client.post("/api/v1/purchase-orders", json={
        "supplier_id": supplier["id"],
        "lines": [{"product_id": product["id"], "quantity_ordered": "2.000", "unit_cost": "4.00"}],
    }, headers=buyer), 201)
    ok(api.client.post(f"/api/v1/purchase-orders/{order['id']}/submit", headers=buyer))
    inbox = ok(api.client.get("/api/v1/notifications", params={"unread_only": True}, headers=admin))
    assert inbox[0]["title"] == f"{order['order_number']} is awaiting approval"
    assert inbox[0]["category"] == "purchasing"
    assert ok(api.client.post("/api/v1/notifications/read-all", headers=admin))["updated"] >= 1
    assert ok(api.client.get("/api/v1/notifications/unread-count", headers=admin))["unread"] == 0


def test_inbox_requires_authentication(api) -> None:
    assert api.client.get("/api/v1/notifications").status_code == 401
    assert api.client.post("/api/v1/notifications/read-all").status_code == 401


def test_notification_amounts_are_shown_in_rupees() -> None:
    from decimal import Decimal

    from app.services.notifications import format_pkr

    assert format_pkr(Decimal("1250000.5")) == "Rs 1,250,000.50"
    assert format_pkr(Decimal("20")) == "Rs 20.00"
