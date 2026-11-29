"""Les comptes et les CV déposés restent dans PostgreSQL."""

import uuid

from fastapi.testclient import TestClient

import api.accounts as accounts
import api.app as api_app
from tests.test_api import FakeEngine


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
