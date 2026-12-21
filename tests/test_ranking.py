"""No database, network or pretrained encoder is needed for these checks."""

import numpy as np
import pytest
from fastapi.testclient import TestClient
import api.app as api
from tests.test_api import FakeEngine, FakeExtractor
from ml.rerank import candidates, sample, rerank, metrics, FUSIONS
from ml.retrieval import BM25, clean, FEATURES, SkillIndex
from scripts.prepare_ranking import components


def test_blind_review_pool_is_reproducible_and_ungraded():
    from scripts.ranking_annotation import blinded_rows

    codes = [str(i) for i in range(14)]
    order = np.arange(14)[None, :]
    args = (["masked"], codes, codes, [order, order[:, ::-1]])
    rows = blinded_rows(*args)
    assert rows == blinded_rows(*args)
    assert len(rows) == len(codes) and {item["code"] for item in rows} == set(codes)
    for row in rows:
        assert not row["grade"] and not row["evidence"]
        assert set(row) == {
            "profile",
            "code",
            "title",
            "grade",
            "evidence",
            "uncertainty",
            "notes",
        }


def test_frozen_index_contract_and_legacy_switch(monkeypatch):
    """Load the actual trained index, with no external network or candidate records."""
    import json
    from types import SimpleNamespace
    from ml.retrieval import ROOT, MODEL
    from ml.recommend import preload

    if not (MODEL / "reranker.joblib").exists():
        pytest.skip("Artefact d'entraînement non installé")
    folder = ROOT / "matching"
    occupations = json.loads(
        (folder / "occupation_profiles.json").read_text(encoding="utf8")
    )
    vectors = np.load(folder / "occupation_embeddings.npy")
    engine = SimpleNamespace(
        occupations=occupations,
        semantic=SimpleNamespace(
            backend="sentence-transformers",
            doc_matrix=vectors,
            encode_query=lambda _: vectors[:1],
        ),
    )
    monkeypatch.setenv("SKILLGRAPH_RANKING", "v2")
    preload(engine)
    assert engine.recommender is not None
    recommendations = engine.recommender.recommend(
        {"full_text": "Spécialiste SQL et Python"}
    )
    assert len(recommendations) == 10
    assert len({r["onet_url"] for r in recommendations}) == 10
    assert all(0 <= r["score"] <= 1 and r["explanation"] for r in recommendations)
    engine.semantic.doc_matrix = vectors[::-1]
    preload(engine)
    assert engine.recommender is None
    monkeypatch.setenv("SKILLGRAPH_RANKING", "legacy")
    engine.semantic.doc_matrix = vectors
    preload(engine)
    assert engine.recommender is None


def test_multilingual_and_skill_weights():
    docs = [
        dict(
            technical={"Programming": 0.9},
            tech={"Microsoft Power BI": 1.0},
            knowledge={"Mathematics": 0.6},
            transversal={"Active Listening": 0.55},
        ),
        dict(technical={}, tech={}, knowledge={}, transversal={}),
    ]
    idx = SkillIndex(docs)
    text = clean("Programmation et PowerBI, écoute active. a.b@company.fr")
    assert "company" not in text
    full, seen = idx.transform([text, clean("mathematics")])
    assert len(seen[0]) == 3
    assert full["coverage"][0, 0] > full["coverage"][1, 0]
    assert np.allclose(full["coverage"][:, 0] + full["missing"][:, 0], 1)
    assert np.all(full["missing"][:, 1] == 0)
    assert np.isfinite(full["weighted_jaccard"]).all()


def test_bm25_and_groups():
    docs = ["software developers build computer programs", "cooks bake bread"]
    assert BM25(docs).transform(["developer"]).argmax() == 0
    c = components(
        [
            "alpha beta gamma delta epsilon zeta 23",
            "Alpha beta gamma delta epsilon zeta 99",
            "one two three four five six seven",
        ]
    )
    assert c[0] == c[1] != c[2]


def test_sampling_and_ties():
    x = np.zeros((3, 20, len(FEATURES)))
    y = np.array([0, 4, 19])
    retrieval = candidates(x, FUSIONS["balanced"])
    assert np.all(retrieval == np.arange(20))
    ids = sample(y, retrieval, 8, 3, 42)
    assert np.array_equal(ids, sample(y, retrieval, 8, 3, 42))
    for pos, row in zip(y, ids):
        assert len(set(row)) == 9 and pos in row
        assert set([i for i in range(20) if i != pos][:3]) <= set(row)
    with pytest.raises(ValueError):
        sample(y, retrieval, 20, 0, 1)


def test_full_ranking_tail_and_metric_contract():
    class Predictor:
        def predict(self, x, num_threads):
            assert len(x) == 6
            return np.arange(len(x))

    a = np.zeros((2, 15, len(FEATURES)))
    rank, scores = rerank(Predictor(), a, np.tile(np.arange(15), (2, 1)), cap=3)
    assert rank[0, :5].tolist() == [2, 1, 0, 3, 4]
    m = metrics(rank, np.array([2, 14]), [str(i + 10) for i in range(15)], np.arange(3))
    assert m["precision@1"] == m["recall@10"] == 0.5
    assert m["recall@50"] == 1 and m["map"] == m["mrr"]
    assert m["ndcg@10"] == 0.5


def test_graded_gain_matches_historical_function():
    from ml.matching_engine import ndcg_at_k

    codes = ["13-2011.00", "13-2011.01", "13-2041.00"] + [
        f"2{i}-1111.00" for i in range(8)
    ]
    ranked = np.array([[4, 2, 0, 3, 1, 5, 6, 7, 8, 9, 10]])
    expected = ndcg_at_k([codes[j] for j in ranked[0]], dict(zip(codes, [3, 2, 1])), 10)
    assert metrics(ranked, np.array([0]), codes, [0])["ndcg@10"] == pytest.approx(
        expected
    )


def test_api_v2_upload_and_results(monkeypatch):
    class V2:
        name = "test"

        def recommend(self, cv, k):
            return [
                dict(
                    title="Example",
                    score=0.8,
                    common_skills=["Excel"],
                    missing_skills=[],
                    explanation="Excel",
                    onet_url="https://www.onetonline.org/link/summary/13-2011.00",
                )
            ]

    state = api.app.state
    engine = FakeEngine()
    engine.recommender = V2()
    for field, val in dict(
        skip_load=True, engine=engine, extractor=FakeExtractor(), last_cv=None
    ).items():
        monkeypatch.setattr(state, field, val, raising=False)
    monkeypatch.setattr(api, "hold_cv", lambda *args, **kwargs: "test")
    monkeypatch.setattr(api, "_CV_RESULT_CACHE", {})
    with TestClient(api.app) as client:
        r = client.post(
            "/cv", files={"file": ("test.txt", b"Accounting Excel", "text/plain")}
        )
        assert r.status_code == 200
        item = r.json()["occupations"][0]
        assert item["explanation"] == "Excel" and item["onet_url"].endswith(
            "13-2011.00"
        )
        assert client.get("/cv/results").json()["occupations"] == [item]
    assert api._cv_stamp({"full_text": "abc"}) != api._cv_stamp({"full_text": "def"})
