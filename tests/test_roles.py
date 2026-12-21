import pytest
from fastapi.testclient import TestClient

import api.app as api_app


@pytest.fixture
def client(monkeypatch):
    monkeypatch.setattr(api_app.app.state, "skip_load", True, raising=False)
    sessions = {
        f"Bearer {role}": {"id": index, "name": role, "email": f"{role}@example.com", "role": role}
        for index, role in enumerate(("admin", "candidate"), 1)
    }
    monkeypatch.setattr(api_app, "user_from_header", sessions.get)
    with TestClient(api_app.app) as client:
        yield client


@pytest.mark.parametrize("method,path,body", [
    ("GET", "/api/admin/candidates", None),
    ("POST", "/api/admin/candidates", {"name": "Test", "email": "test@example.org", "role": "candidate", "password": "secret123"}),
    ("PUT", "/api/admin/candidates/2", {"name": "Test", "email": "test@example.org", "role": "candidate"}),
    ("DELETE", "/api/admin/candidates/2", None),
])
def test_admin_routes_reject_other_roles(client, method, path, body):
    assert client.request(method, path, json=body).status_code == 401
    for role in ("candidate",):
        assert client.request(method, path, json=body, headers={"Authorization": f"Bearer {role}"}).status_code == 403


@pytest.mark.parametrize("path,body", [
    ("/rag/chat", {"question": "Bonjour"}),
    ("/offers/import", {"url": "https://example.com"}),
    ("/offers/rescore", {"jobs": []}),
])
def test_routes_require_the_role(client, path, body):
    assert client.post(path, json=body).status_code == 401
    for role in ("admin",):
        assert client.post(path, json=body, headers={"Authorization": f"Bearer {role}"}).status_code == 403


def test_candidate_can_open_assistant(client, monkeypatch):
    monkeypatch.setattr(api_app, "conversational_reply", lambda question: "Bonjour !")
    response = client.post(
        "/rag/chat", json={"question": "Bonjour"}, headers={"Authorization": "Bearer candidate"}
    )
    assert response.status_code == 200
    assert response.json()["answer"] == "Bonjour !"


def test_admin_can_list_candidates(client, monkeypatch):
    candidate = {"id": 2, "name": "Imane", "email": "imane@example.com", "role": "candidate"}
    monkeypatch.setattr(api_app, "list_candidates", lambda: [candidate])
    headers = {"Authorization": "Bearer admin"}

    listed = client.get("/api/admin/candidates", headers=headers)
    assert listed.status_code == 200
    assert listed.json() == [candidate]
    assert client.patch("/api/admin/candidates/2", json={"role": "admin"}, headers=headers).status_code == 405

@pytest.mark.parametrize("method,path", [
    ("PATCH", "/offers/weekly/1"), ("POST", "/offers/weekly/1/refresh"),
    ("GET", "/offers/weekly"), ("POST", "/offers/weekly"), ("DELETE", "/offers/weekly/1")
])
def test_weekly_requires_candidate(client, method, path):
    body = {"url": "https://example.org", "days": 1}
    assert client.request(method, path, json=body).status_code == 401
    assert client.request(method, path, json=body, headers={"Authorization": "Bearer admin"}).status_code == 403
