"""Même chemin que FastAPI. Aucune requête vers un service externe."""

from ml.v3 import rank_bundle
from scripts.benchmark_ranking import (
    MODEL,
    WORK,
    MatchingEngine,
    TestClient,
    api,
    candidates,
    dataset,
    json,
    latencies,
    np,
    os,
    preload,
    psutil,
    time,
)


def main():
    out = MODEL.parents[1] / "output/v3"
    engine = MatchingEngine()
    engine.load_occupations()
    engine.load_jobs()
    engine.fit_vectorizers()
    engine.load_supervised()
    engine.load_job_model()
    frame, _, _ = dataset()
    ids = np.load(WORK / "split.npz")["test"][:33]
    matrix = np.load(WORK / "features.npy", mmap_mode="r")
    proc = psutil.Process()
    results = {}
    for version in ("v2", "v3"):
        os.environ["SKILLGRAPH_RANKING"] = version
        preload(engine)
        r = engine.recommender
        assert r and r.name.startswith("v3_") == (version == "v3")
        durations, agreement, errors = [], [], []
        for j, i in enumerate(ids):
            cv = dict(full_text=frame.Resume_str.iloc[i])
            start = time.perf_counter()
            items = r.recommend(cv, 10)
            durations.append(1000 * (time.perf_counter() - start))
            x = matrix[i : i + 1]
            top = rank_bundle(r.bundle, x, candidates(x, r.weights))[0][0, :10]
            if version == "v3":
                np.testing.assert_array_equal(top, np.load(out / "test.npz")["top"][j])
            agreement.append([r.titles[t] for t in top] == [v["title"] for v in items])
            if j < 6:
                errors.append(float(abs(r.transform(cv)[0] - x).max()))
        results[version] = dict(
            name=r.name,
            **latencies(durations[1:]),
            exact_top10=float(np.mean(agreement)),
            max_error=max(errors),
            rss_mib=proc.memory_info().rss / 2**20,
        )
        print(results, flush=True)
    api.app.state.engine = engine
    api.app.state.extractor = api.CVExtractor(nlp=engine.nlp)
    api.app.state.skip_load = True
    api.app.state.ready = True
    with TestClient(api.app) as client:
        for lang, sample in dict(
            fr="Développeuse logiciel, programmation Python et SQL. Expérience avec Linux, Git et Docker.",
            en="Accountant. Financial statements, payroll, budgets, audit, accounting and Microsoft Excel.",
        ).items():
            response = client.post(
                "/cv", files={"file": ("demo.txt", sample.encode(), "text/plain")}
            )
            response.raise_for_status()
            body = response.json()
            items = body["occupations"]
            assert client.get("/cv/results").json()["occupations"] == items
            assert len(items) == 10 and body["jobs"]
            assert all(
                o["onet_url"] and o["explanation"] and 0 <= o["score"] <= 1
                for o in items
            )
            results[lang] = dict(
                top3=[o["title"] for o in items[:3]], jobs=len(body["jobs"])
            )
    results["peak_mib"] = proc.memory_info().peak_wset / 2**20
    (out / "latency.json").write_text(json.dumps(results, indent=2))


if __name__ == "__main__":
    main()
