"""Departments, employee records, leave approval and self-service leave."""

from datetime import date, timedelta

from sqlalchemy import select

from app.models.audit_log import AuditLog
from support import create_role_user, ok


def _employee(api, headers, **overrides):
    body = {
        "employee_number": "emp-001", "full_name": "Sam Rivera", "email": "Sam@Example.com",
        "employment_type": "full_time", "hire_date": "2025-01-06",
    }
    body.update(overrides)
    return api.client.post("/api/v1/hr/employees", json=body, headers=headers)


def test_departments_and_employee_records(api) -> None:
    admin = api.admin_headers()
    department = ok(api.client.post("/api/v1/hr/departments", json={"name": "Operations"}, headers=admin), 201)
    duplicate = api.client.post("/api/v1/hr/departments", json={"name": "operations"}, headers=admin)
    assert duplicate.status_code == 409

    employee = ok(_employee(api, admin, department_id=department["id"]), 201)
    assert employee["employee_number"] == "EMP-001" and employee["email"] == "sam@example.com"
    assert _employee(api, admin, full_name="Other").status_code == 409
    listed = ok(api.client.get("/api/v1/hr/departments", headers=admin))
    assert listed[0]["employee_count"] == 1

    terminated = api.client.put(f"/api/v1/hr/employees/{employee['id']}", json={
        **{k: employee[k] for k in ("employee_number", "full_name", "employment_type", "hire_date")},
        "status": "terminated",
    }, headers=admin)
    assert terminated.status_code == 422  # termination date required

    updated = ok(api.client.put(f"/api/v1/hr/employees/{employee['id']}", json={
        **{k: employee[k] for k in ("employee_number", "full_name", "employment_type", "hire_date")},
        "job_title": "Supervisor", "department_id": department["id"],
    }, headers=admin))
    assert updated["job_title"] == "Supervisor"
    found = ok(api.client.get("/api/v1/hr/employees", params={"q": "super"}, headers=admin))
    assert [row["id"] for row in found] == [employee["id"]]

    member = api.member_headers()
    assert api.client.get("/api/v1/hr/employees", headers=member).status_code == 403
    assert _employee(api, member, employee_number="X-2").status_code == 403


def test_leave_lifecycle_with_approval_rules_and_notifications(api) -> None:
    admin = api.admin_headers()
    hr_user, hr = create_role_user(api, admin, role_name="hr_lead", email="hr@example.com",
                                   permissions=["hr:read", "hr:manage", "leave:approve"])
    start = date.today() + timedelta(days=10)
    employee = ok(_employee(api, admin, user_id=str(api.ids["member_id"])), 201)
    member = api.member_headers()

    mine = ok(api.client.get("/api/v1/hr/me", headers=member))
    assert mine["id"] == employee["id"]
    request = ok(api.client.post("/api/v1/hr/me/leave-requests", json={
        "leave_type": "annual", "start_date": start.isoformat(),
        "end_date": (start + timedelta(days=4)).isoformat(), "reason": "Family visit",
    }, headers=member), 201)
    assert request["days"] == "5.0" and request["status"] == "pending"

    overlap = api.client.post("/api/v1/hr/me/leave-requests", json={
        "leave_type": "sick", "start_date": (start + timedelta(days=2)).isoformat(),
        "end_date": (start + timedelta(days=6)).isoformat(),
    }, headers=member)
    assert overlap.status_code == 409

    hr_inbox = ok(api.client.get("/api/v1/notifications", headers=hr))
    assert hr_inbox[0]["title"] == "Leave request from Sam Rivera"

    # The member holds no approval permission at all.
    assert api.client.post(f"/api/v1/hr/leave-requests/{request['id']}/approve", json={}, headers=member).status_code == 403
    approved = ok(api.client.post(
        f"/api/v1/hr/leave-requests/{request['id']}/approve", json={"decision_note": "Enjoy"}, headers=hr
    ))
    assert approved["status"] == "approved" and approved["decided_by"] == hr_user["id"]
    again = api.client.post(f"/api/v1/hr/leave-requests/{request['id']}/reject", json={}, headers=hr)
    assert again.status_code == 409
    member_inbox = ok(api.client.get("/api/v1/notifications", headers=member))
    assert member_inbox[0]["title"] == "Leave request approved"
    assert "Note: Enjoy" in member_inbox[0]["body"]

    cancelled = ok(api.client.post(f"/api/v1/hr/me/leave-requests/{request['id']}/cancel", headers=member))
    assert cancelled["status"] == "cancelled"
    with api.factory() as session:
        actions = set(session.scalars(select(AuditLog.action)).all())
    assert {"employee.created", "leave_request.created", "leave_request.approved", "leave_request.cancelled"} <= actions


def test_approvers_cannot_decide_their_own_leave(api) -> None:
    admin = api.admin_headers()
    hr_user, hr = create_role_user(api, admin, role_name="hr_lead", email="hr2@example.com",
                                   permissions=["hr:read", "hr:manage", "leave:approve"])
    ok(_employee(api, admin, user_id=hr_user["id"], employee_number="HR-1"), 201)
    start = date.today() + timedelta(days=3)
    request = ok(api.client.post("/api/v1/hr/me/leave-requests", json={
        "leave_type": "annual", "start_date": start.isoformat(), "end_date": start.isoformat(),
    }, headers=hr), 201)
    own = api.client.post(f"/api/v1/hr/leave-requests/{request['id']}/approve", json={}, headers=hr)
    assert own.status_code == 409
    ok(api.client.post(f"/api/v1/hr/leave-requests/{request['id']}/approve", json={}, headers=admin))


def test_self_service_needs_a_linked_employee_record(api) -> None:
    member = api.member_headers()
    assert api.client.get("/api/v1/hr/me", headers=member).status_code == 404
    other_admin = api.admin_headers()
    employee = ok(_employee(api, other_admin, employee_number="E-9"), 201)
    start = date.today() + timedelta(days=5)
    hr_request = ok(api.client.post("/api/v1/hr/leave-requests", json={
        "employee_id": employee["id"], "leave_type": "sick",
        "start_date": start.isoformat(), "end_date": start.isoformat(),
    }, headers=other_admin), 201)
    # A different employee's request cannot be cancelled through self-service.
    ok(_employee(api, other_admin, employee_number="E-10", user_id=str(api.ids["member_id"])), 201)
    assert api.client.post(f"/api/v1/hr/me/leave-requests/{hr_request['id']}/cancel", headers=member).status_code == 404
