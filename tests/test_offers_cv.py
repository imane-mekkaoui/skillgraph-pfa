"""CV déposé à part : il sert aux métiers seulement. Les offres suivent le CV du profil."""

from fastapi.testclient import TestClient

import api.app as api_app
from api import accounts
from tests.test_api import FakeExtractor


def test_cv_of_the_offers_page_takes_priority_over_the_profile_cv(monkeypatch):
    own = {"filename": "mon_cv.pdf"}
    outside = {"filename": "cv_ami.pdf"}
    monkeypatch.setattr(accounts, "latest_cv", lambda user_id: own)
    monkeypatch.setattr(accounts, "external_cv", lambda user_id: outside)
    assert accounts.active_cv(1) == outside


def test_profile_cv_is_used_again_when_the_other_cv_is_emptied(monkeypatch):
    own = {"filename": "mon_cv.pdf"}
    monkeypatch.setattr(accounts, "latest_cv", lambda user_id: own)
    monkeypatch.setattr(accounts, "external_cv", lambda user_id: None)
    assert accounts.active_cv(1) == own


def test_uploading_in_the_offers_page_does_not_touch_the_profile(monkeypatch):
    saved = {}

    def forbidden(*args, **kwargs):
        raise AssertionError("le CV du profil ne doit pas être modifié")

    monkeypatch.setattr(api_app, "_member_id", lambda authorization: 7)
    monkeypatch.setattr(api_app, "init_db", lambda: None)
    monkeypatch.setattr(api_app, "save_cv", forbidden)  # écrit dans le profil
    monkeypatch.setattr(api_app, "save_external_cv", lambda user_id, cv: saved.update(user=user_id, cv=cv))
    monkeypatch.setattr(api_app, "latest_cv", lambda user_id: {"filename": "profil.pdf"})
    monkeypatch.setattr(api_app, "external_cv", lambda user_id: saved.get("cv"))

    api_app.app.state.skip_load = True
    with TestClient(api_app.app) as client:
        api_app.app.state.extractor = FakeExtractor()
        response = client.post(
            "/offers/external-cv",
            files={"file": ("cv_ami.txt", b"Accountant Excel IFRS", "text/plain")},
        )

    assert response.status_code == 200
    assert saved["user"] == 7
    assert saved["cv"]["filename"] == "cv_ami.txt"
    payload = response.json()
    assert payload["profile"]["filename"] == "profil.pdf"
    assert payload["external"]["filename"] == "cv_ami.txt"
    # Les offres / le scraping restent accrochés au CV du profil.
    assert payload["active_stamp"].startswith("profil.pdf:")


def test_emptying_the_cv_keeps_the_profile_cv(monkeypatch):
    state = {"cv": {"filename": "cv_ami.pdf"}}
    monkeypatch.setattr(api_app, "_member_id", lambda authorization: 7)
    monkeypatch.setattr(api_app, "clear_external_cv", lambda user_id: state.update(cv=None))
    monkeypatch.setattr(api_app, "latest_cv", lambda user_id: {"filename": "profil.pdf"})
    monkeypatch.setattr(api_app, "external_cv", lambda user_id: state["cv"])

    api_app.app.state.skip_load = True
    with TestClient(api_app.app) as client:
        response = client.delete("/offers/external-cv")

    assert response.status_code == 200
    payload = response.json()
    assert payload["profile"]["filename"] == "profil.pdf"
    assert payload["external"] is None
    assert payload["active_stamp"].startswith("profil.pdf:")


def test_cv_routes_need_a_signed_in_member(monkeypatch):
    monkeypatch.setattr(api_app, "_member_id", lambda authorization: None)
    api_app.app.state.skip_load = True
    with TestClient(api_app.app) as client:
        assert client.get("/offers/cv-source").status_code == 401
        assert client.delete("/offers/external-cv").status_code == 401


def test_rescore_uses_the_profile_cv_and_keeps_the_offer_facts(monkeypatch):
    from tests.test_api import FakeEngine

    class RecordingEngine(FakeEngine):
        def __init__(self):
            super().__init__()
            self.cvs = []

        def score_offer(self, cv, job):
            self.cvs.append(cv["filename"])
            return super().score_offer(cv, job)

        def match_jobs(self, cv, top_jobs=5, candidate_cap=None):
            self.cvs.append(cv["filename"])
            return super().match_jobs(cv, top_jobs)

    engine = RecordingEngine()
    monkeypatch.setattr(api_app, "user_from_header", lambda authorization: {"id": 7, "role": "candidate"})
    monkeypatch.setattr(api_app, "latest_cv", lambda user_id: {"filename": "profil.pdf"})
    monkeypatch.setattr(api_app, "active_cv", lambda user_id: {"filename": "cv_ami.pdf"})

    api_app.app.state.skip_load = True
    with TestClient(api_app.app) as client:
        api_app.app.state.engine = engine
        response = client.post(
            "/offers/rescore",
            json={
                "jobs": [
                    {
                        "title": "Data Scientist",
                        "description": "Python et machine learning",
                        "workplace": "Hybride",
                        "contract": "CDI",
                        "published": "il y a 2 jours",
                    }
                ]
            },
        )

    assert response.status_code == 200
    job = response.json()["jobs"][0]
    assert (job["workplace"], job["contract"], job["published"]) == ("Hybride", "CDI", "il y a 2 jours")
    assert job["percentile"] is not None
    assert set(engine.cvs) == {"profil.pdf"}


def test_rescore_needs_a_signed_in_member(monkeypatch):
    monkeypatch.setattr(api_app, "user_from_header", lambda authorization: None)
    api_app.app.state.skip_load = True
    with TestClient(api_app.app) as client:
        assert client.post("/offers/rescore", json={"jobs": []}).status_code == 401


def test_occupations_follow_external_cv_but_offers_follow_profile(monkeypatch):
    from tests.test_api import FakeEngine

    seen_occ = []
    seen_jobs = []

    class RecordingEngine(FakeEngine):
        def score_occupations(self, cv):
            seen_occ.append(cv["filename"])
            return super().score_occupations(cv)

        def match_jobs(self, cv, top_jobs=5, candidate_cap=None):
            seen_jobs.append(cv["filename"])
            return super().match_jobs(cv, top_jobs)

    def cv(name):
        return {"filename": name, "full_text": "texte", "email": "", "phone": "", "skills": ["Excel"], "onet_skills": []}

    monkeypatch.setattr(api_app, "_member_id", lambda authorization: 7)
    monkeypatch.setattr(api_app, "latest_cv", lambda user_id: cv("profil.pdf"))
    state = {"outside": cv("cv_ami.pdf")}
    monkeypatch.setattr(api_app, "external_cv", lambda user_id: state["outside"])

    api_app.app.state.skip_load = True
    with TestClient(api_app.app) as client:
        api_app.app.state.engine = RecordingEngine()
        first = client.get("/cv/results").json()
        state["outside"] = None
        second = client.get("/cv/results").json()

    assert seen_occ == ["cv_ami.pdf", "profil.pdf"]
    assert seen_jobs == ["profil.pdf", "profil.pdf"]
    assert first["cv"] == {"filename": "cv_ami.pdf", "external": True, "offers_from": "profile"}
    assert second["cv"] == {"filename": "profil.pdf", "external": False, "offers_from": "profile"}
