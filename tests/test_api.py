"""L'API renvoie le profil, les métiers et les offres sans recharger les modèles."""

from fastapi.testclient import TestClient

import api.app as api_app


class FakeExtractor:
    def extract_cv_info(self, path):
        text = path.read_text(encoding="utf-8")
        return {
            "filename": path.name,
            "full_text": text,
            "email": "karim@email.com",
            "phone": "+212600000000",
            "skills": ["Accounting", "Excel"],
            "onet_skills": [{"element_id": "2.C.1.c", "name": "Economics and Accounting"}],
        }


class FakeEngine:
    def __init__(self):
        self.occupations = [{"title": "Accountants"}]
        self.jobs = [
            {
                "id": "job-acc",
                "title": "Assistante comptable",
                "company": "Cabinet Nord",
                "location": "Casablanca",
                "url": "https://example.com/offre",
                "source": "exemple",
                "scraped_at": "2026-11-23T00:00:00+00:00",
                "conditions": {"texte": ["Âge : 25–30 ans", "Sexe : femme"], "methode": "spacy"},
            }
        ]

    def score_occupations(self, cv):
        return [
            {
                "onet_soc_code": "13-2011.00",
                "title": "Accountants and Auditors",
                "jaccard": 0.4,
                "tfidf_cosine": 0.5,
                "semantic": 0.8,
                "kmeans": 0.2,
                "same_cluster": True,
                "common_skills": ["Accounting"],
                "missing_skills": ["SAP"],
            }
        ]

    def match_jobs(self, cv, top_jobs=5, candidate_cap=220):
        if candidate_cap is None:
            return [{"score": 0.4}, {"score": 0.8}]
        return self.match_cv(cv, top_jobs=top_jobs)["jobs"]

    def match_cv(self, cv, scored=None, top_occupations=10, top_jobs=5):
        return {"jobs": [{"id": "job-acc", "title": "Assistante comptable", "score": 0.7, "conditions": self.jobs[0]["conditions"]}]}

    nlp = type(
        "Nlp",
        (),
        {
            "analyze_job_text": staticmethod(
                lambda title, description: {
                    "skill_names": ["Excel"],
                    "onet_skills": [],
                    "conditions": {"texte": ["Âge : 25–30 ans"], "methode": "spacy"},
                }
            )
        },
    )()

    def score_offer(self, cv, job):
        return {
            "id": "offre-collee",
            "title": job["title"],
            "score": 0.5,
            "conditions": job["conditions"],
            "common_skills": ["Excel"],
            "missing_skills": [],
        }

    def _rank(self, scored, method, top_n):
        return [
            {
                "onet_soc_code": scored[0]["onet_soc_code"],
                "title": scored[0]["title"],
                "score": scored[0]["semantic"],
                "common_skills": scored[0]["common_skills"],
                "missing_skills": scored[0]["missing_skills"],
            }
        ]


def test_cv_retourne_profil_metiers_et_conditions():
    api_app.app.state.skip_load = True
    with TestClient(api_app.app) as client:
        api_app.app.state.extractor = FakeExtractor()
        api_app.app.state.engine = FakeEngine()
        api_app.app.state.ready = True
        response = client.post(
            "/cv",
            files={"file": ("cv_comptable.txt", b"Accountant Excel IFRS", "text/plain")},
        )
    assert response.status_code == 200
    body = response.json()
    assert "occupation_method" not in body
    assert "onet_soc_code" not in body["occupations"][0]
    assert "source" not in body["jobs"][0]
    assert body["profile"]["skills"] == ["Accounting", "Excel"]
    assert "filename" not in body["profile"]
    assert body["occupations"][0]["title"] == "Accountants and Auditors"
    assert body["jobs"][0]["conditions"] == ["Âge : 25–30 ans", "Sexe : femme"]


def test_annonce_collee_apres_le_cv():
    api_app.app.state.skip_load = True
    with TestClient(api_app.app) as client:
        api_app.app.state.extractor = FakeExtractor()
        api_app.app.state.engine = FakeEngine()
        api_app.app.state.ready = True
        uploaded = client.post(
            "/cv",
            files={"file": ("cv_comptable.txt", b"Accountant Excel IFRS", "text/plain")},
        )
        assert uploaded.status_code == 200
        pasted = client.post(
            "/offers/paste",
            json={
                "title": "Assistante comptable",
                "description": "femme, 25-30 ans, Excel",
                "company": "Cabinet Nord",
                "location": "Casablanca",
            },
        )
    assert pasted.status_code == 200
    assert pasted.json()["score"] == 0.5
    assert pasted.json()["conditions"] == ["Âge : 25–30 ans"]
    assert "source" not in pasted.json()


def test_resultats_du_dernier_cv():
    api_app.app.state.skip_load = True
    with TestClient(api_app.app) as client:
        api_app.app.state.extractor = FakeExtractor()
        api_app.app.state.engine = FakeEngine()
        api_app.app.state.ready = True
        api_app.app.state.last_cv = None
        empty = client.get("/cv/results")
        assert empty.status_code == 200
        assert empty.json()["ready"] is False
        uploaded = client.post(
            "/cv",
            files={"file": ("cv_comptable.txt", b"Accountant Excel IFRS", "text/plain")},
        )
        assert uploaded.status_code == 200
        ranked = client.get("/cv/results")
    assert ranked.status_code == 200
    body = ranked.json()
    assert body["ready"] is True
    assert body["occupations"][0]["title"] == "Accountants and Auditors"
    assert "source" not in body["jobs"][0]


def test_profil_depuis_cv_sans_details_internes():
    api_app.app.state.skip_load = True

    class Extractor:
        def extract_cv_info(self, path):
            return {
                "full_text": path.read_text(encoding="utf-8"),
                "email": "sara@email.com",
                "phone": "",
                "skills": ["Excel"],
            }

    with TestClient(api_app.app) as client:
        api_app.app.state.extractor = Extractor()
        api_app.app.state.ready = True
        response = client.post(
            "/profile/cv",
            files={"file": ("cv.txt", "SARA BENNANI\nSexe : femme\nCélibataire".encode("utf-8"), "text/plain")},
        )
    assert response.status_code == 200
    body = response.json()
    assert body["name"] == "Sara Bennani"
    assert body["sexe"] == "femme"
    assert body["situation_familiale"] == "célibataire"
    assert body["age"] == ""
    assert body["photo"] == ""
    assert "full_text" not in body
    assert "onet_skills" not in body


def test_format_refuse():
    api_app.app.state.skip_load = True
    with TestClient(api_app.app) as client:
        api_app.app.state.extractor = FakeExtractor()
        api_app.app.state.engine = FakeEngine()
        response = client.post("/cv", files={"file": ("cv.png", b"image", "image/png")})
    assert response.status_code == 400


def test_percentile_rank_counts_catalog_offers_below_the_score():
    from api.app import percentile_rank

    catalog = [0.1, 0.2, 0.3, 0.4]
    assert percentile_rank(catalog, 0.05) == 0
    assert percentile_rank(catalog, 0.25) == 50
    assert percentile_rank(catalog, 0.9) == 100
    assert percentile_rank([], 0.5) == 0
