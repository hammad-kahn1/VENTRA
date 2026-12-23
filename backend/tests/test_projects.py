"""Projects, tasks, assignment notifications and closed-project locking."""

from support import create_role_user, ok


def _project(api, headers, **overrides):
    body = {"code": "prj-1", "name": "Warehouse rollout", "status": "active", "budget": "12500.50"}
    body.update(overrides)
    return api.client.post("/api/v1/projects", json=body, headers=headers)


def test_project_and_task_lifecycle(api) -> None:
    admin = api.admin_headers()
    customer = ok(api.client.post("/api/v1/customers", json={"name": "Acme"}, headers=admin), 201)
    project = ok(_project(api, admin, customer_id=customer["id"]), 201)
    assert project["code"] == "PRJ-1" and project["budget"] == "12500.50"
    assert _project(api, admin, name="Another").status_code == 409
    bad_dates = _project(api, admin, code="P2", start_date="2026-05-01", due_date="2026-04-01")
    assert bad_dates.status_code == 422

    task = ok(api.client.post(f"/api/v1/projects/{project['id']}/tasks", json={
        "title": "Install racking", "priority": "high", "assignee_id": str(api.ids["member_id"]),
    }, headers=admin), 201)
    member = api.member_headers()
    inbox = ok(api.client.get("/api/v1/notifications", headers=member))
    assert inbox[0]["title"] == "Task assigned: Install racking"
    assert [row["id"] for row in ok(api.client.get("/api/v1/projects/my-tasks", headers=member))] == [task["id"]]

    done = ok(api.client.put(f"/api/v1/projects/{project['id']}/tasks/{task['id']}", json={
        "title": "Install racking", "status": "done", "priority": "high", "assignee_id": str(api.ids["member_id"]),
    }, headers=admin))
    assert done["completed_at"] is not None
    listed = ok(api.client.get("/api/v1/projects", headers=admin))
    assert listed[0]["task_count"] == 1 and listed[0]["completed_task_count"] == 1

    closed = ok(api.client.put(f"/api/v1/projects/{project['id']}", json={
        "code": "PRJ-1", "name": "Warehouse rollout", "status": "completed",
        "customer_id": customer["id"], "budget": "12500.50",
    }, headers=admin))
    assert closed["status"] == "completed"
    locked = api.client.post(f"/api/v1/projects/{project['id']}/tasks", json={"title": "Late"}, headers=admin)
    assert locked.status_code == 409


def test_project_permissions_and_assignee_validation(api) -> None:
    admin = api.admin_headers()
    _, viewer = create_role_user(api, admin, role_name="viewer", permissions=["projects:read"], email="v@example.com")
    project = ok(_project(api, admin), 201)
    assert ok(api.client.get(f"/api/v1/projects/{project['id']}", headers=viewer))["id"] == project["id"]
    assert _project(api, viewer, code="NOPE").status_code == 403
    assert api.client.get("/api/v1/projects", headers=api.member_headers()).status_code == 403

    ok(api.client.post(f"/api/v1/users/{str(api.ids["member_id"])}/deactivate", headers=admin))
    inactive = api.client.post(f"/api/v1/projects/{project['id']}/tasks", json={
        "title": "Ghost", "assignee_id": str(api.ids["member_id"]),
    }, headers=admin)
    assert inactive.status_code == 422

    task = ok(api.client.post(f"/api/v1/projects/{project['id']}/tasks", json={"title": "Plan"}, headers=admin), 201)
    assert api.client.delete(f"/api/v1/projects/{project['id']}/tasks/{task['id']}", headers=viewer).status_code == 403
    assert api.client.delete(f"/api/v1/projects/{project['id']}/tasks/{task['id']}", headers=admin).status_code == 204
    assert ok(api.client.get(f"/api/v1/projects/{project['id']}/tasks", headers=viewer)) == []


def test_assignee_updates_own_task_status_only(api) -> None:
    admin = api.admin_headers()
    member = api.member_headers()
    project = ok(_project(api, admin, manager_id=str(api.ids["admin_id"])), 201)
    mine = ok(api.client.post(f"/api/v1/projects/{project['id']}/tasks", json={
        "title": "Count stock", "assignee_id": str(api.ids["member_id"]),
    }, headers=admin), 201)
    other = ok(api.client.post(f"/api/v1/projects/{project['id']}/tasks", json={"title": "Unassigned"}, headers=admin), 201)

    listed = ok(api.client.get("/api/v1/projects/my-tasks", headers=member))
    assert listed[0]["project_code"] == "PRJ-1" and listed[0]["project_name"] == "Warehouse rollout"

    started = ok(api.client.post(f"/api/v1/projects/my-tasks/{mine['id']}/status", json={"status": "in_progress"}, headers=member))
    assert started["status"] == "in_progress" and started["completed_at"] is None
    done = ok(api.client.post(f"/api/v1/projects/my-tasks/{mine['id']}/status", json={"status": "done"}, headers=member))
    assert done["completed_at"] is not None
    assert ok(api.client.get("/api/v1/projects/my-tasks", headers=member)) == []
    assert [row["id"] for row in ok(api.client.get("/api/v1/projects/my-tasks?include_done=true", headers=member))] == [mine["id"]]

    inbox = ok(api.client.get("/api/v1/notifications", headers=admin))
    assert inbox[0]["title"] == "Task completed: Count stock"

    # Only the assignee's own tasks, and only the status field.
    assert api.client.post(f"/api/v1/projects/my-tasks/{other['id']}/status", json={"status": "done"}, headers=member).status_code == 404
    extra = api.client.post(f"/api/v1/projects/my-tasks/{mine['id']}/status", json={"status": "todo", "title": "x"}, headers=member)
    assert extra.status_code == 422

    ok(api.client.put(f"/api/v1/projects/{project['id']}", json={
        "code": "PRJ-1", "name": "Warehouse rollout", "status": "cancelled", "manager_id": str(api.ids["admin_id"]),
    }, headers=admin))
    locked = api.client.post(f"/api/v1/projects/my-tasks/{mine['id']}/status", json={"status": "todo"}, headers=member)
    assert locked.status_code == 409
