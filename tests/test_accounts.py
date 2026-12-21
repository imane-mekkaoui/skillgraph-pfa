"""Les comptes et les CV déposés restent dans PostgreSQL."""

import uuid

from fastapi.testclient import TestClient

import api.accounts as accounts
import api.app as api_app
from tests.test_api import FakeEngine


def test_admin_candidate_crud(monkeypatch):
    accounts.init_db()
    monkeypatch.setattr(api_app.app.state, "skip_load", True, raising=False)
    monkeypatch.setattr(api_app, "user_from_header", lambda _: {"id": -1, "role": "admin"})
    url = "/api/admin/candidates"
    email = f"crud-{uuid.uuid4().hex}@example.com"
    data = dict(name="Test", email=email, role="candidate", password="secret123")
    with TestClient(api_app.app, headers={"Authorization": "Bearer test"}) as client:
        assert client.post(url, json={**data, "role": "admin"}).status_code == 422
        assert client.post(url, json={**data, "password": "123"}).status_code == 400
        result = client.post(url, json=data)
        assert result.status_code == 201
        uid = result.json()["id"]
        path = f"{url}/{uid}"
        try:
            assert set(result.json()) == {"id", "name", "email", "role"}
            assert client.post(url, json=data).status_code == 400
            edit = dict(name="Sara", email="new-" + email, role="candidate")
            assert client.put(path, json=edit).json() == {"id": uid, **edit}
            assert {"id": uid, **edit} in client.get(url).json()
            session = accounts.login(edit["email"], data["password"])
            assert client.delete(path).status_code == 204
            assert accounts.user_from_header("Bearer " + session["token"]) is None
            assert client.delete(path).status_code == 404
        finally:
            accounts.delete_candidate(uid)


def test_inscription_enregistre_le_cv():
    accounts.init_db()
    email = f"membre-{uuid.uuid4().hex[:8]}@example.com"
    created = accounts.register(
        "Imane",
        email,
        "secret123",
        {"name": "Imane", "email": email},
        {"filename": "cv.txt", "full_text": "Data scientist Python SQL", "skills": ["Python"], "onet_skills": []},
    )
    try:
        assert created["token"]
        assert "password" not in created
        stored = accounts.latest_cv(accounts.user_id_from_header(f"Bearer {created['token']}"))
        assert stored["full_text"] == "Data scientist Python SQL"
        assert stored["skills"] == ["Python"]
        again = accounts.login(email, "secret123")
        assert again["email"] == email
        attached = accounts.register(
            "Imane",
            email,
            "secret123",
            {"name": "Imane"},
            {"filename": "cv2.txt", "full_text": "Comptable Excel", "skills": ["Excel"], "onet_skills": []},
        )
        assert attached["token"]
        stored_again = accounts.latest_cv(accounts.user_id_from_header(f"Bearer {attached['token']}"))
        assert stored_again["full_text"] == "Comptable Excel"
    finally:
        with accounts.connect() as conn:
            with conn.cursor() as cur:
                cur.execute("DELETE FROM users WHERE email = %s", (email,))
            conn.commit()


def test_connexion_rattache_le_fichier_depose():
    accounts.init_db()
    email = f"membre-{uuid.uuid4().hex[:8]}@example.com"
    accounts.register("Imane", email, "secret123", {"about": "formulaire seul"}, None)
    deposit_id = accounts.hold_cv(
        {"filename": "cv.pdf", "full_text": "Data scientist Python SQL", "skills": ["Python"], "onet_skills": []}
    )
    try:
        logged = accounts.login(email, "secret123", deposit_id)
        stored = accounts.latest_cv(accounts.user_id_from_header(f"Bearer {logged['token']}"))
        assert stored["filename"] == "cv.pdf"
        assert stored["full_text"] == "Data scientist Python SQL"
    finally:
        with accounts.connect() as conn:
            with conn.cursor() as cur:
                cur.execute("DELETE FROM users WHERE email = %s", (email,))
            conn.commit()


def test_resultats_du_membre_connecte():
    accounts.init_db()
    email = f"membre-{uuid.uuid4().hex[:8]}@example.com"
    created = accounts.register(
        "Karim",
        email,
        "secret123",
        {},
        {"filename": "cv.txt", "full_text": "Comptable Excel", "skills": ["Excel"], "onet_skills": []},
    )
    api_app.app.state.skip_load = True
    api_app.app.state.engine = FakeEngine()
    api_app.app.state.ready = True
    api_app.app.state.last_cv = {"full_text": "autre personne", "skills": []}
    try:
        with TestClient(api_app.app) as client:
            response = client.get("/cv/results", headers={"Authorization": f"Bearer {created['token']}"})
        assert response.status_code == 200
        body = response.json()
        assert body["ready"] is True
        assert body["profile"]["skills"] == ["Excel"]
    finally:
        with accounts.connect() as conn:
            with conn.cursor() as cur:
                cur.execute("DELETE FROM users WHERE email = %s", (email,))
            conn.commit()

def test_weekly_sites_are_private_and_renew_after_seven_days(monkeypatch):
    from contextlib import nullcontext
    from datetime import timedelta

    accounts.init_db()
    with accounts.connect() as conn, conn.cursor() as cur:
        cur.execute("CREATE TEMP TABLE weekly_sites (LIKE public.weekly_sites INCLUDING ALL)")
        monkeypatch.setattr(api_app, "connect", lambda: nullcontext(conn))
        user = {"id": -1, "role": "candidate"}
        monkeypatch.setattr(api_app, "user_from_header", lambda _: user)
        monkeypatch.setattr(api_app, "latest_cv", lambda _: {"skills": ["Python"]})
        monkeypatch.setattr(api_app, "check_public", lambda _: None)
        monkeypatch.setattr(api_app, "read_site", lambda _: {"pages": [{"score": 0.8}]})
        monkeypatch.setattr(api_app, "score_scraped_page", lambda engine, cv, page: page)
        monkeypatch.setattr(api_app.app.state, "engine", object(), raising=False)
        api_app.follow_site(api_app.FollowSite(url="https://example.org/jobs"))
        assert api_app._refresh_due_site()
        assert not api_app._refresh_due_site()
        site, = api_app.weekly_sites()
        assert site["due"] - site["updated"] == timedelta(days=7)
        assert site["jobs"] == [{"score": 0.8}]
        user["id"] = -2
        assert not api_app.weekly_sites()
        api_app.unfollow_site(site["id"])
        user["id"] = -1
        assert api_app.weekly_sites() == [site]
        api_app.change_frequency(site["id"], api_app.SiteFrequency(days=1))
        daily, = api_app.weekly_sites()
        assert daily["due"] - daily["updated"] == timedelta(days=1)
        api_app.refresh_site(site["id"])
        assert api_app.weekly_sites()[0]["pending"]
        assert api_app._refresh_due_site()
        refreshed, = api_app.weekly_sites()
        assert not refreshed["pending"]
        assert refreshed["due"] - refreshed["updated"] == timedelta(days=1)
        api_app.unfollow_site(site["id"])
        assert not api_app.weekly_sites()
