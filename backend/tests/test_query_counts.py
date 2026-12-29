"""Guard against per-row queries: each one is a network round trip in production."""

from contextlib import contextmanager

from sqlalchemy import event

from support import ok


@contextmanager
def count_queries(engine):
    statements: list[str] = []

    def record(_conn, _cursor, statement, *_args) -> None:
        statements.append(statement)

    event.listen(engine, "before_cursor_execute", record)
    try:
        yield statements
    finally:
        event.remove(engine, "before_cursor_execute", record)


def _measure(api, headers, path: str) -> tuple[int, list]:
    engine = api.factory.kw["bind"]
    with count_queries(engine) as statements:
        rows = ok(api.client.get(f"/api/v1/{path}", headers=headers))
    return len(statements), rows


def test_authentication_uses_three_queries_per_request(api) -> None:
    headers = api.admin_headers()
    count, _ = _measure(api, headers, "customers")
    # Revocation check, user, permission check, then the list itself.
    assert count == 4


def test_department_and_role_lists_do_not_query_per_row(api) -> None:
    headers = api.admin_headers()

    def add(index: int) -> str:
        department = ok(
            api.client.post("/api/v1/hr/departments", json={"name": f"Department {index}"}, headers=headers), 201
        )
        role = ok(api.client.post("/api/v1/roles", json={"name": f"role-{index}"}, headers=headers), 201)
        for code in ("users:read:self", "customers:read"):
            ok(
                api.client.post(
                    f"/api/v1/roles/{role['id']}/permissions", json={"permission_code": code}, headers=headers
                ),
                201,
            )
        return department["id"]

    first = add(0)
    before = {path: _measure(api, headers, path)[0] for path in ("hr/departments", "roles")}
    for index in range(1, 6):
        add(index)
    for number, (department_id, status) in enumerate(
        [(first, "active"), (first, "active"), (first, "terminated"), (None, "active")]
    ):
        ok(
            api.client.post(
                "/api/v1/hr/employees",
                json={
                    "employee_number": f"E-{number}",
                    "full_name": f"Employee {number}",
                    "job_title": "Clerk",
                    "department_id": department_id,
                    "employment_type": "full_time",
                    "status": status,
                    "hire_date": "2026-01-01",
                    "termination_date": "2026-06-30" if status == "terminated" else None,
                },
                headers=headers,
            ),
            201,
        )

    count, departments = _measure(api, headers, "hr/departments")
    assert count == before["hr/departments"]
    assert {row["name"]: row["employee_count"] for row in departments} == {
        "Department 0": 2,
        **{f"Department {index}": 0 for index in range(1, 6)},
    }

    count, roles = _measure(api, headers, "roles")
    assert count == before["roles"]
    codes = {row["name"]: row["permission_codes"] for row in roles}
    assert codes["role-3"] == ["customers:read", "users:read:self"]
