"""Shared helpers for isolated, SQLite-backed API tests.

Nothing here reads DATABASE_URL: every engine is an in-memory SQLite database
created per test, so no test touches Neon or any shared database.
"""

import inspect
import secrets
from collections.abc import Iterator
from dataclasses import dataclass, field

from fastapi import FastAPI
from fastapi.routing import APIRoute
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, event
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from app.core.passwords import hash_password
from app.database.base import Base
from app.database.session import get_db_session
from app.models.identity import Permission, Role, RolePermission, User, UserRole
from app.models.invoicing import InvoiceDocumentCounter
from app.models.purchasing import PurchaseDocumentCounter
from app.models.sales import SalesDocumentCounter
from app.models.supplier_billing import SupplierBillCounter


def iter_api_routes(application: FastAPI) -> Iterator[APIRoute]:
    for _, route in iter_api_routes_with_paths(application):
        yield route


def iter_api_routes_with_paths(application: FastAPI) -> Iterator[tuple[str, APIRoute]]:
    """Yield (full path, route) for every API route.

    Newer FastAPI releases keep included routers nested (with the prefix on an
    include context); older releases flatten them into prefixed APIRoutes.
    """

    def walk(routes, prefix: str):
        for route in routes:
            if isinstance(route, APIRoute):
                yield prefix + route.path, route
            elif hasattr(route, "original_router"):
                context = getattr(route, "include_context", None)
                yield from walk(
                    route.original_router.routes, prefix + getattr(context, "prefix", "")
                )
            elif hasattr(route, "routes"):
                yield from walk(route.routes, prefix)

    yield from walk(application.router.routes, "")


def route_permissions(route: APIRoute) -> list[str]:
    """Return every permission code enforced by a route's require_permission dependencies."""
    codes = []
    for dependency in route.dependant.dependencies:
        call = dependency.call
        if getattr(call, "__qualname__", "").startswith("require_permission"):
            codes.append(inspect.getclosurevars(call).nonlocals["permission_code"])
    return codes


def route_requires_authentication(route: APIRoute) -> bool:
    def walk(dependant) -> bool:
        for dependency in dependant.dependencies:
            if getattr(dependency.call, "__name__", "") == "get_current_principal":
                return True
            if walk(dependency):
                return True
        return False

    return walk(route.dependant)


def all_permission_codes(application: FastAPI) -> set[str]:
    codes = {code for route in iter_api_routes(application) for code in route_permissions(route)}
    # Checked inside the sales-order status handler rather than on the route.
    codes |= {"sales_orders:fulfil", "sales_orders:cancel", "users:read:self"}
    return codes


def sqlite_engine() -> Engine:
    engine = create_engine(
        "sqlite+pysqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )

    @event.listens_for(engine, "connect")
    def enable_sqlite_foreign_keys(connection, _record) -> None:
        cursor = connection.cursor()
        cursor.execute("PRAGMA foreign_keys=ON")
        cursor.close()

    Base.metadata.create_all(engine)
    return engine


@dataclass
class ApiHarness:
    client: TestClient
    factory: sessionmaker[Session]
    admin_email: str
    admin_password: str
    member_email: str
    member_password: str
    ids: dict[str, object] = field(default_factory=dict)

    def login(self, email: str, password: str) -> dict[str, str]:
        response = self.client.post(
            "/api/v1/auth/login", json={"email": email, "password": password}
        )
        assert response.status_code == 200, response.text
        return {"Authorization": f"Bearer {response.json()['access_token']}"}

    def admin_headers(self) -> dict[str, str]:
        return self.login(self.admin_email, self.admin_password)

    def member_headers(self) -> dict[str, str]:
        return self.login(self.member_email, self.member_password)


def build_harness(application: FastAPI) -> tuple[ApiHarness, Engine]:
    """Seed an admin (every enforced permission) and an ordinary user."""
    engine = sqlite_engine()
    factory = sessionmaker(bind=engine, expire_on_commit=False, autoflush=False)
    admin_password = secrets.token_urlsafe(24)
    member_password = secrets.token_urlsafe(24)
    with factory() as session, session.begin():
        admin_role = Role(name="admin", description="Administrator")
        member_role = Role(name="user", description="Standard account")
        permissions = [Permission(code=code) for code in sorted(all_permission_codes(application))]
        admin = User(email="workflow-admin@example.com", hashed_password=hash_password(admin_password))
        member = User(email="workflow-member@example.com", hashed_password=hash_password(member_password))
        # Document counters are seeded by migrations in real databases.
        counters = [
            SalesDocumentCounter(document_type="quotation", next_value=1),
            SalesDocumentCounter(document_type="sales_order", next_value=1),
            PurchaseDocumentCounter(document_type="purchase_order", next_value=1),
            PurchaseDocumentCounter(document_type="goods_receipt", next_value=1),
            InvoiceDocumentCounter(document_type="invoice", next_value=1),
            SupplierBillCounter(document_type="supplier_bill", next_value=1),
        ]
        session.add_all([admin_role, member_role, *permissions, admin, member, *counters])
        session.flush()
        session.add_all(
            [RolePermission(role_id=admin_role.id, permission_id=p.id) for p in permissions]
            + [
                RolePermission(
                    role_id=member_role.id,
                    permission_id=next(p.id for p in permissions if p.code == "users:read:self"),
                ),
                UserRole(user_id=admin.id, role_id=admin_role.id),
                UserRole(user_id=member.id, role_id=member_role.id),
            ]
        )
        ids = {
            "admin_id": admin.id,
            "member_id": member.id,
            "admin_role_id": admin_role.id,
            "member_role_id": member_role.id,
        }

    def override_session():
        with factory() as session, session.begin():
            yield session

    application.dependency_overrides[get_db_session] = override_session
    harness = ApiHarness(
        client=TestClient(application),
        factory=factory,
        admin_email="workflow-admin@example.com",
        admin_password=admin_password,
        member_email="workflow-member@example.com",
        member_password=member_password,
        ids=ids,
    )
    return harness, engine


def ok(response, status: int = 200):
    assert response.status_code == status, response.text
    return response.json()


def create_role_user(
    harness: ApiHarness,
    admin: dict[str, str],
    *,
    role_name: str,
    permissions: list[str],
    email: str,
    full_name: str | None = None,
) -> tuple[dict, dict[str, str]]:
    """Create a role with permissions and an account holding it; return (user, headers)."""
    role = ok(harness.client.post("/api/v1/roles", json={"name": role_name}, headers=admin), 201)
    for code in permissions:
        ok(
            harness.client.post(
                f"/api/v1/roles/{role['id']}/permissions",
                json={"permission_code": code},
                headers=admin,
            ),
            201,
        )
    password = secrets.token_urlsafe(18)
    user = ok(
        harness.client.post(
            "/api/v1/users",
            json={"email": email, "password": password, "full_name": full_name, "role_ids": [role["id"]]},
            headers=admin,
        ),
        201,
    )
    return user, harness.login(email, password)
