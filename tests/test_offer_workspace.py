"""Intégration PostgreSQL dans des tables temporaires, sans collecte réelle."""

from contextlib import nullcontext
from fastapi.testclient import TestClient

import api.accounts as accounts
import api.app as api
from api.offer_workspace import SOURCES


def test_full_catalog_with_and_without_cv(monkeypatch):
    class Catalog:
        jobs = [
            {"title": "Simulation", "source": "jeu_de_test"},
            {"title": "Exemple", "source": "exemple"},
            *[{"title": f"Offre {i}"} for i in range(35)],
        ]

        def match_jobs(self, cv, top_jobs, candidate_cap):
            assert top_jobs == len(self.jobs) and candidate_cap is None
            return [dict(job, score=0.8) for job in reversed(self.jobs)]

    monkeypatch.setattr(api.app.state, "engine", Catalog(), raising=False)
    monkeypatch.setattr(api.app.state, "skip_load", True, raising=False)
    monkeypatch.setattr(api, "_member_id", lambda header: 1 if header else None)
    monkeypatch.setattr(api, "latest_cv", lambda _: None)
    with TestClient(api.app) as client:
        path = "/offers/results?all_jobs=true"
        assert client.get(path).status_code == 401
        client.headers["Authorization"] = "alice"
        assert not client.get("/offers/results").json()["jobs"]
        raw = client.get(path).json()
        assert not raw["ready"] and len(raw["jobs"]) == 35
        assert all(item["score"] is None for item in raw["jobs"])
        monkeypatch.setattr(api, "latest_cv", lambda _: {"skills": ["SQL"]})
        ranked = client.get(path).json()
        assert ranked["ready"] and len(ranked["jobs"]) == 35
        assert ranked["jobs"][0]["title"] == "Offre 34"


def test_candidate_workspace(monkeypatch):
    accounts.init_db()
    monkeypatch.setattr(api.app.state, "skip_load", True, raising=False)
    monkeypatch.setattr(api.app.state, "engine", object(), raising=False)
    monkeypatch.setattr(
        api,
        "user_from_header",
        lambda token: {
            "alice": {"role": "candidate", "id": -1},
            "bob": {"role": "candidate", "id": -2},
            "admin": {"role": "admin", "id": -3},
        }.get(token),
    )
    monkeypatch.setattr(api, "latest_cv", lambda _: {"skills": ["SQL"]})
    monkeypatch.setattr(
        api, "read_site", lambda url: {"pages": [{"title": "Data", "score": 0.8}]}
    )
    monkeypatch.setattr(api, "score_scraped_page", lambda engine, cv, page: page)
    with (
        accounts.connect() as conn,
        conn.cursor() as cur,
        TestClient(api.app) as client,
    ):
        for table in ("weekly_sites", "offer_preferences", "favorite_offers"):
            cur.execute(
                f"CREATE TEMP TABLE {table} (LIKE public.{table} INCLUDING ALL)"
            )
        monkeypatch.setattr(api, "connect", lambda: nullcontext(conn))
        prefs = "/offers/preferences"
        fav = "/offers/favorites"
        for method, url in [
            ("GET", prefs),
            ("POST", "/offers/refresh"),
            ("GET", fav),
            ("DELETE", fav + "/1"),
        ]:
            assert client.request(method, url).status_code == 401
            assert (
                client.request(
                    method, url, headers={"Authorization": "admin"}
                ).status_code
                == 403
            )
        client.headers["Authorization"] = "alice"
        sources = list(SOURCES)[:2]
        data = dict(
            sites=sources,
            previous_sites=[],
            locations=["Rabat", "Paris"],
            contracts=["Stage", "CDI"],
            workplaces=["Hybride"],
            days=0,
        )
        assert (
            client.put(
                prefs, json=dict(data, sites=["https://invalid.example"])
            ).status_code
            == 422
        )
        assert (
            client.put(prefs, json=dict(data, sites=list(SOURCES)[:9])).status_code
            == 422
        )
        assert client.put(prefs, json=data).is_success
        assert client.put(prefs, json=data).status_code == 409
        assert not api._refresh_due_site()
        assert client.post("/offers/refresh").json()["count"] == 2
        assert api._refresh_due_site() and api._refresh_due_site()
        assert not api._refresh_due_site()
        assert all(
            len(s["jobs"]) == 1 and not s["pending"]
            for s in client.get("/offers/weekly").json()
        )
        assert client.get(prefs).json()["locations"] == data["locations"]
        offer = dict(
            title="Data", place="Paris", company="Example", url="https://jobs.example/1"
        )
        assert (
            client.post(fav, json=dict(offer, url="javascript:void(0)")).status_code
            == 422
        )
        item = client.post(fav, json=offer).json()
        assert client.post(fav, json=offer).json() == item
        client.headers["Authorization"] = "bob"
        assert not client.get(fav).json()
        assert not client.get(prefs).json()["sites"]
        assert client.post("/offers/refresh").json()["count"] == 0
        assert client.delete(fav + "/" + str(item["id"])).status_code == 204
        client.headers["Authorization"] = "alice"
        assert client.get(fav).json() == [item]
        assert client.delete(fav + "/" + str(item["id"])).status_code == 204
        assert client.get(fav).json() == []
        assert client.put(
            prefs, json=dict(data, previous_sites=sources, sites=sources[:1], days=1)
        ).is_success
        (row,) = client.get("/offers/weekly").json()
        assert row["days"] == 1 and row["jobs"][0]["title"] == "Data"
