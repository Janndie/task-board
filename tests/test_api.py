"""API contract and authorization tests for the task tracker."""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from backend.main import create_app


@pytest.fixture
def client(tmp_path):
    with TestClient(create_app(tmp_path / "test.sqlite3")) as test_client:
        yield test_client


def login(client: TestClient, role: str = "admin") -> dict:
    """Log in using a demo account selected by its role, not a fixed identity."""
    users_response = client.get("/api/admin/users")
    assert users_response.status_code == 401
    # Demo credentials are part of the project README's public test interface.
    credentials = {
        "admin": {"email": "admin@example.com", "password": "Admin123!"},
        "member": {"email": "member@example.com", "password": "Member123!"},
    }[role]
    response = client.post("/api/auth/login", json=credentials)
    assert response.status_code == 200, response.text
    return response.json()


def test_health_and_openapi(client):
    assert client.get("/api/health").status_code == 200
    assert client.get("/openapi.json").status_code == 200


def test_login_me_logout_and_reject_bad_password(client):
    bad = client.post(
        "/api/auth/login",
        json={"email": "admin@example.com", "password": "wrong"},
    )
    assert bad.status_code in (400, 401)
    user = login(client)
    assert user["role"] == "admin"
    me = client.get("/api/auth/me")
    assert me.status_code == 200
    assert me.json()["id"] == user["id"]
    assert client.post("/api/auth/logout").status_code == 204
    assert client.get("/api/auth/me").status_code == 401


def test_users_list_and_admin_user_management(client):
    login(client)
    assert client.get("/api/users").status_code == 200
    users = client.get("/api/admin/users")
    assert users.status_code == 200
    created = client.post(
        "/api/admin/users",
        json={"name": "Тестовый участник", "email": "qa-new@example.test", "password": "secret123"},
    )
    assert created.status_code == 201
    user_id = created.json()["id"]
    changed = client.patch(f"/api/admin/users/{user_id}", json={"role": "member"})
    assert changed.status_code == 200
    assert changed.json()["role"] == "member"


def test_member_cannot_use_admin_endpoints(client):
    login(client, "member")
    assert client.get("/api/admin/users").status_code == 403
    assert client.post(
        "/api/admin/users",
        json={"name": "Nope", "email": "nope@example.test", "password": "secret123"},
    ).status_code == 403


def test_member_cannot_disable_self_or_change_own_role(client):
    member = login(client, "member")
    # Both attempts are admin operations, so denial must happen regardless of payload.
    assert client.patch(f"/api/admin/users/{member['id']}", json={"active": False}).status_code == 403
    assert client.patch(f"/api/admin/users/{member['id']}", json={"role": "admin"}).status_code == 403


def test_admin_cannot_deactivate_self_or_demote_self(client):
    admin = login(client)
    deactivate = client.patch(f"/api/admin/users/{admin['id']}", json={"active": False})
    assert deactivate.status_code in (400, 403, 409)
    demote = client.patch(f"/api/admin/users/{admin['id']}", json={"role": "member"})
    assert demote.status_code in (400, 403, 409)
    assert client.get("/api/auth/me").json()["role"] == "admin"


def test_admin_deactivation_revokes_existing_session(client, tmp_path):
    login(client)
    admin = client.post("/api/admin/users", json={
        "name": "Temporary", "email": "temporary@example.test", "password": "secure-pass",
    })
    assert admin.status_code == 201
    user_id = admin.json()["id"]
    user_client = TestClient(create_app(tmp_path / "test.sqlite3"))
    with user_client:
        logged_in = user_client.post(
            "/api/auth/login",
            json={"email": "temporary@example.test", "password": "secure-pass"},
        )
        assert logged_in.status_code == 200
        assert user_client.get("/api/auth/me").status_code == 200
        response = client.patch(f"/api/admin/users/{user_id}", json={"active": False})
        assert response.status_code == 200
        assert response.json()["active"] is False
        assert user_client.get("/api/auth/me").status_code == 401


def test_admin_cannot_deactivate_last_active_admin(client):
    admin = login(client)
    users = client.get("/api/admin/users").json()
    admins = [u for u in users if u.get("role") == "admin" and u.get("active", True)]
    assert admins
    if len(admins) == 1:
        target = admin["id"]
    else:
        target = next(u["id"] for u in admins if u["id"] != admin["id"])
    response = client.patch(f"/api/admin/users/{target}", json={"active": False})
    if len(admins) == 1:
        assert response.status_code in (400, 403, 409)


def test_member_can_update_own_profile(client):
    user = login(client, "member")
    response = client.patch("/api/auth/me", json={"name": "Новое имя"})
    assert response.status_code == 200
    assert response.json()["name"] == "Новое имя"
    assert client.get("/api/auth/me").json()["id"] == user["id"]


def test_tasks_list_create_get_and_validate(client):
    login(client)
    listing = client.get("/api/tasks")
    assert listing.status_code == 200
    assert isinstance(listing.json(), list)
    created = client.post("/api/tasks", json={"title": "QA created task"})
    assert created.status_code == 201
    task = created.json()
    assert task["title"] == "QA created task"
    assert task["status"] == "todo"
    assert task["archived"] is False
    fetched = client.get(f"/api/tasks/{task['id']}")
    assert fetched.status_code == 200
    assert fetched.json()["id"] == task["id"]
    assert client.post("/api/tasks", json={}).status_code == 422


def test_task_edit_status_assignment_and_due_date(client):
    login(client)
    task = client.post("/api/tasks", json={"title": "Edit me"}).json()
    users = client.get("/api/users").json()
    assignee_id = users[0]["id"]
    response = client.patch(
        f"/api/tasks/{task['id']}",
        json={"title": "Edited", "description": "Details", "status": "progress", "assignee_id": assignee_id, "due_date": "2030-04-05"},
    )
    assert response.status_code == 200
    assert response.json()["title"] == "Edited"
    assert response.json()["status"] == "progress"
    assert response.json()["assignee_id"] == assignee_id
    assert response.json()["due_date"] == "2030-04-05"
    assert client.patch(f"/api/tasks/{task['id']}", json={"status": "bogus"}).status_code == 422


def test_member_cannot_edit_or_archive_foreign_task(client):
    login(client)
    foreign = client.post("/api/tasks", json={"title": "Admin only task"}).json()
    client.post("/api/auth/logout")
    login(client, "member")
    assert client.patch(f"/api/tasks/{foreign['id']}", json={"title": "Intrusion"}).status_code == 403
    assert client.post(f"/api/tasks/{foreign['id']}/archive").status_code == 403


def test_comments_create_and_list(client):
    login(client)
    task = client.post("/api/tasks", json={"title": "Comment task"}).json()
    created = client.post(f"/api/tasks/{task['id']}/comments", json={"text": "A useful note"})
    assert created.status_code == 201
    assert created.json()["text"] == "A useful note"
    comments = client.get(f"/api/tasks/{task['id']}/comments")
    assert comments.status_code == 200
    assert any(comment["text"] == "A useful note" for comment in comments.json())
    assert client.post(f"/api/tasks/{task['id']}/comments", json={"text": "  "}).status_code == 422


def test_member_can_comment_on_accessible_active_task(client):
    login(client, "member")
    task = client.post("/api/tasks", json={"title": "Member task"}).json()
    assert client.post(f"/api/tasks/{task['id']}/comments", json={"text": "Member comment"}).status_code == 201


def test_assigned_member_can_edit_move_archive_and_comment(client):
    login(client)
    users = client.get("/api/users").json()
    member = next(user for user in users if user.get("name") == "Алексей Орлов")
    task = client.post("/api/tasks", json={"title": "Assigned to member"}).json()
    assert client.patch(f"/api/tasks/{task['id']}", json={"assignee_id": member["id"]}).status_code == 200
    client.post("/api/auth/logout")
    login(client, "member")
    edited = client.patch(f"/api/tasks/{task['id']}", json={"title": "Member updated", "status": "review"})
    assert edited.status_code == 200
    assert edited.json()["status"] == "review"
    assert client.post(f"/api/tasks/{task['id']}/comments", json={"text": "Assigned member note"}).status_code == 201
    archived = client.post(f"/api/tasks/{task['id']}/archive")
    assert archived.status_code == 200
    assert archived.json()["archived"] is True


def test_archive_restore_and_archived_filter_admin_only(client):
    login(client)
    task = client.post("/api/tasks", json={"title": "Archive workflow"}).json()
    archived = client.post(f"/api/tasks/{task['id']}/archive")
    assert archived.status_code == 200
    assert archived.json()["archived"] is True
    assert client.get("/api/tasks?archived=true").status_code == 200
    found = client.get("/api/tasks?archived=true").json()
    assert any(item["id"] == task["id"] for item in found)
    assert client.get(f"/api/tasks/{task['id']}/comments").status_code == 200
    restored = client.post(f"/api/tasks/{task['id']}/restore")
    assert restored.status_code == 200
    assert restored.json()["archived"] is False


def test_member_cannot_access_archive_or_restore(client):
    login(client)
    task = client.post("/api/tasks", json={"title": "Hidden archive"}).json()
    client.post(f"/api/tasks/{task['id']}/archive")
    client.post("/api/auth/logout")
    login(client, "member")
    assert client.get("/api/tasks?archived=true").status_code == 403
    assert client.post(f"/api/tasks/{task['id']}/restore").status_code == 403


def test_task_and_comment_survive_app_restart(tmp_path):
    db_path = tmp_path / "restart.sqlite3"
    with TestClient(create_app(db_path)) as first:
        login(first)
        task = first.post("/api/tasks", json={"title": "Persist through restart"}).json()
        comment = first.post(f"/api/tasks/{task['id']}/comments", json={"text": "Persist this comment"})
        assert comment.status_code == 201
    with TestClient(create_app(db_path)) as second:
        login(second)
        loaded_task = second.get(f"/api/tasks/{task['id']}")
        assert loaded_task.status_code == 200
        assert loaded_task.json()["title"] == "Persist through restart"
        comments = second.get(f"/api/tasks/{task['id']}/comments")
        assert comments.status_code == 200
        assert any(item["text"] == "Persist this comment" for item in comments.json())


@pytest.mark.parametrize("status", ["todo", "progress", "review", "done"])
def test_each_supported_task_status(client, status):
    login(client)
    task = client.post("/api/tasks", json={"title": f"Status {status}"}).json()
    response = client.patch(f"/api/tasks/{task['id']}", json={"status": status})
    assert response.status_code == 200
    assert response.json()["status"] == status


def test_sqlite_id_limits(client):
    login(client)
    large = 2**63
    assert client.get(f"/api/tasks/{large}").status_code == 422
    assert client.patch(f"/api/admin/users/{large}", json={"active": False}).status_code == 422
    assert client.post("/api/tasks", json={"title": "ID", "assignee_id": large}).status_code == 422


def test_member_can_comment_but_not_move_unassigned_foreign_task(client):
    login(client)
    task = client.post("/api/tasks", json={"title": "Общий план"}).json()
    path = f"/api/tasks/{task['id']}"
    client.post("/api/auth/logout")
    login(client, "member")
    assert client.patch(path, json={"status": "done"}).status_code == 403
    assert client.post(path + "/comments", json={"text": "Вопрос"}).status_code == 201
    assert client.get(path).json()["comment_count"] == 1
    assert task["id"] in [t["id"] for t in client.get("/api/tasks", params={"q": "ПЛАН"}).json()]
