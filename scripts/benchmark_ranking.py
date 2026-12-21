"""Warm CPU measurements and actual FastAPI integration check on an isolated synthetic upload."""

import os

os.environ["HF_HUB_OFFLINE"] = "1"
os.environ["SKIP_CATALOG_REFRESH"] = "1"
os.environ["SKILLGRAPH_RANKING"] = "v2"
os.environ["OMP_NUM_THREADS"] = "3"
os.environ["OPENBLAS_NUM_THREADS"] = "1"
import json
import time
import numpy as np
import psutil
from fastapi.testclient import TestClient
from scripts.prepare_ranking import WORK, REPORT, MODEL, dataset
from ml.matching_engine import MatchingEngine
from ml.recommend import preload
from ml.rerank import candidates, rerank
import api.app as api


def latencies(values):
    return dict(
        n=len(values),
        mean_ms=float(np.mean(values)),
        p50_ms=float(np.median(values)),
        p95_ms=float(np.percentile(values, 95)),
        std_ms=float(np.std(values)),
    )


def main():
    proc = psutil.Process()
    start = time.perf_counter()
    engine = MatchingEngine()
    engine.load_occupations()
    engine.load_jobs()  # bundled synthetic jobs only
    engine.fit_vectorizers()
    engine.load_supervised()
    engine.load_job_model()
    preload(engine)
    r = engine.recommender
    assert r is not None
    assert r.name == json.loads((REPORT / "selection.json").read_text())["selected"]
    results = dict(
        startup_s=time.perf_counter() - start,
        model=r.name,
        rss_loaded_mib=proc.memory_info().rss / 2**20,
        logical_cores=psutil.cpu_count(),
        model_bytes=sum(p.stat().st_size for p in MODEL.glob("*.joblib")),
    )
    frame, _, _ = dataset()
    parts = np.load(WORK / "split.npz")
    matrix = np.load(WORK / "features.npy", mmap_mode="r")
    durations = []
    stages = []
    differences = []
    stable = []
    for i in parts["test"][:33]:
        cv = dict(full_text=frame.Resume_str.iloc[i])
        start = time.perf_counter()
        items = r.recommend(cv, 10)
        durations.append(1000 * (time.perf_counter() - start))
        if len(durations) <= 6:
            x, _ = r.transform(cv)
            differences.append(float(abs(x - matrix[i]).max()))
            cached = matrix[i : i + 1]
            assert differences[-1] < 0.002, differences[-1]
            expected = rerank(r.model, cached, candidates(cached, r.weights), r.cap)[0][
                0, :10
            ]
            stable.append(
                len(set(r.titles[j] for j in expected) & set(o["title"] for o in items))
                / 10
            )
        t = time.perf_counter()
        cached = matrix[i : i + 1]
        rerank(r.model, cached, candidates(cached, r.weights), r.cap)
        stages.append(1000 * (time.perf_counter() - t))
    results.update(
        warm=latencies(durations[1:]),
        fusion_reranking=latencies(stages[1:]),
        feature_max_abs=max(differences),
        top10_agreement=float(np.mean(stable)),
    )
    # Same 32 texts, warm legacy occupational path, without PDF parsing or job scoring.
    legacy = []
    for i in parts["test"][:33]:
        text = frame.Resume_str.iloc[i]
        analysis = engine.nlp.analyze_text(text)
        cv = dict(
            full_text=text,
            skills=analysis["skill_names"],
            onet_skills=analysis["onet_skills"],
        )
        begin = time.perf_counter()
        scored = engine.score_occupations(cv)
        method = engine.apply_loaded_model(scored)
        assert len(engine._rank(scored, method, 10)) == 10
        legacy.append(1000 * (time.perf_counter() - begin))
    results["legacy_serving_warm"] = latencies(legacy[1:])
    api.app.state.engine = engine
    api.app.state.extractor = api.CVExtractor(nlp=engine.nlp)
    api.app.state.skip_load = True
    api.app.state.ready = True
    with TestClient(api.app) as client:
        samples = [
            "Développeuse logiciel, programmation Python et SQL. Expérience avec Linux, Git et Docker.",
            "Accountant. Financial statements, payroll, budgets, audit, accounting and Microsoft Excel.",
        ]
        outputs = []
        for i, sample in enumerate(samples):
            response = client.post(
                "/cv", files={"file": ("demo.txt", sample.encode(), "text/plain")}
            )
            response.raise_for_status()
            body = response.json()
            again = client.get("/cv/results").json()
            assert body["occupations"] == again["occupations"]
            assert len(body["occupations"]) == 10 and body["jobs"]
            assert all(o["onet_url"] and o["explanation"] for o in body["occupations"])
            outputs.append(
                dict(
                    query=sample,
                    results=body["occupations"][:3],
                    jobs=len(body["jobs"]),
                )
            )
        results["api_examples"] = outputs
    results["rss_end_mib"] = proc.memory_info().rss / 2**20
    peak = proc.memory_info()._asdict().get("peak_wset")
    results["process_peak_mib"] = peak / 2**20 if peak else None
    (REPORT / "latency.json").write_text(
        json.dumps(results, indent=2, ensure_ascii=False), encoding="utf8"
    )
    print(results["warm"], results["top10_agreement"], flush=True)


if __name__ == "__main__":
    main()
