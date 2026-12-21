"""Frozen assessment. Full ranking on 939 items, including tail for queries missed at retrieval."""

import csv
import json
import os

os.environ.setdefault("OMP_NUM_THREADS", "2")
os.environ.setdefault("OPENBLAS_NUM_THREADS", "1")
import time
import joblib
import numpy as np
import psutil
from scripts.prepare_ranking import WORK, MODEL, REPORT, ROOT, dataset, digest
from scripts.train_ranking import selection_only
from ml.retrieval import F
from ml.rerank import candidates, metrics, order, rerank, predict


def write_csv(path, rows):
    with path.open("w", newline="", encoding="utf-8") as out:
        writer = csv.DictWriter(
            out, fieldnames=list(dict.fromkeys(k for r in rows for k in r))
        )
        writer.writeheader()
        writer.writerows(rows)


def assessment(key, parts, selection, frame):
    ids = parts[key]
    assert set(ids).isdisjoint(parts["dev"])
    targets = np.unique(parts["y"][parts["dev"]])
    codes = parts["codes"].tolist()
    y = parts["y"][ids]
    old = np.load(WORK / "old.npy", mmap_mode="r")[ids]
    x = np.load(WORK / "features.npy", mmap_mode="r")[ids]
    summary = {}
    ranks = {}

    def add(name, ranking, elapsed=None):
        assert np.all(np.sort(ranking, axis=1) == np.arange(939))
        result = metrics(ranking, y, codes, targets)
        if elapsed is not None:
            result["batch_ms_per_cv"] = 1000 * elapsed / len(y)
        summary[name] = result
        ranks[name] = ranking

    j, t, s = old[:, :, :3].transpose(2, 0, 1)
    for name, score in (
        ("legacy_jaccard", j),
        ("legacy_tfidf", t),
        ("minilm", s),
        ("legacy_hybrid", 0.4 * j + 0.35 * t + 0.25 * s),
        ("legacy_kmeans", np.load(WORK / "km.npy", mmap_mode="r")[ids]),
    ):
        add(name, order(score))
    for name in ("legacy_lr", "legacy_rf"):
        model = joblib.load(WORK / f"{name}.joblib")
        model.n_jobs = 1
        start = time.perf_counter()
        ranked = order(predict(model, old.reshape(-1, 6)).reshape(t.shape))
        add(name, ranked, time.perf_counter() - start)
    for name in ("mpnet", "e5"):
        path = WORK / f"{name}_{key}.npz"
        if path.exists():
            with np.load(path) as d:
                assert np.array_equal(d["ids"], ids)
                add(name, order(d["scores"]), float(d["seconds"]))
    for feature, col in F.items():
        if feature in ("semantic", "missing"):
            continue
        add(feature, order(x[:, :, col]))
    weights = selection["weights"]
    retrieval = candidates(x, weights)
    add("rrf", retrieval)
    for name in selection["models"]:
        model = joblib.load(WORK / f"{name}.joblib")
        start = time.perf_counter()
        ranked, _ = rerank(model, x, retrieval)
        add(name, ranked, time.perf_counter() - start)
    model = joblib.load(MODEL / "reranker.joblib")
    assert model["name"] == selection["selected"]
    model = model["model"]
    # Full-scoring diagnostic and smaller shortlist. No changes to the deployed cap.
    for cap in (50, 939):
        ranked, _ = rerank(model, x, retrieval, cap)
        add(f"diagnostic_cap{cap}", ranked)
    # Post-fit occlusion, not a causal estimate or a new parameter search.
    blocks = {
        "title": ["title", "headline", "aliases"],
        "semantic": ["semantic"],
        "skills": [
            "knowledge",
            "coverage",
            "missing",
            "weighted_jaccard",
            "transversal",
            "technology",
        ],
        "lexical": ["bm25", "tfidf_plus", "tasks", "graph"],
        "graph": ["graph"],
    }
    for name, cols in blocks.items():
        masked = x.copy()
        masked[:, :, [F[c] for c in cols]] = 0
        new_order = candidates(masked, weights)
        add("without_" + name, rerank(model, masked, new_order)[0])
        del masked

    selected = selection["selected"]
    final = ranks[selected]
    base = ranks["legacy_rf"]

    def positions(r):
        return (r == y[:, None]).argmax(axis=1) + 1

    new = positions(final)
    prev = positions(base)
    pre = positions(retrieval)
    diffs = (new <= 10).astype(int) - (prev <= 10).astype(int)
    rng = np.random.default_rng(2026)
    draws = rng.choice(diffs, size=(3000, len(ids))).mean(axis=1)
    error = dict(
        gained=int((diffs > 0).sum()),
        lost=int((diffs < 0).sum()),
        delta=float(diffs.mean()),
        ci95=np.quantile(draws, [0.025, 0.975]).tolist(),
        missed_retrieval=int((pre > 100).sum()),
        missed_rerank=int(((pre <= 100) & (new > 10)).sum()),
    )
    cats = frame.Category.to_numpy()[ids]
    groups = []
    for cat in sorted(set(cats)):
        mask = cats == cat
        groups.append(
            dict(
                split=key,
                category=cat,
                reference=codes[y[mask][0]],
                n=int(mask.sum()),
                old=int((prev[mask] <= 10).sum()),
                new=int((new[mask] <= 10).sum()),
                retrieved100=int((pre[mask] <= 100).sum()),
            )
        )
    examples = []
    for reason, mask in [
        ("gain", diffs > 0),
        ("loss", diffs < 0),
        ("retrieval_miss", pre > 100),
        ("reranking_miss", (pre <= 100) & (new > 10)),
    ]:
        for i in np.flatnonzero(mask)[:4]:
            examples.append(
                dict(
                    split=key,
                    case=reason,
                    category=cats[i],
                    target=codes[y[i]],
                    old_rank=int(prev[i]),
                    retrieval_rank=int(pre[i]),
                    final_rank=int(new[i]),
                    first=codes[final[i, 0]],
                    second=codes[final[i, 1]],
                )
            )
    print(key, selected, summary[selected], error, flush=True)
    return dict(models=summary, errors=error, groups=groups, examples=examples)


def main():
    selection = selection_only(json.loads((REPORT / "selection.json").read_text()))
    (REPORT / "selection.json").write_text(json.dumps(selection, indent=2))
    parts = dict(np.load(WORK / "split.npz"))
    frame, _, _ = dataset()
    assert selection["digest"] == digest() and np.array_equal(parts["ids"], frame.ID)
    results = {
        key: assessment(key, parts, selection, frame) for key in ("test", "historical")
    }
    history = json.loads(
        (ROOT / "matching/output/resume_evaluation.json").read_text(encoding="utf8")
    )
    details = dict(
        selected=selection["selected"],
        splits=results,
        original_497=history["methods"],
        selection=selection,
        partition=json.loads((REPORT / "partition.json").read_text()),
        index=json.loads((REPORT / "index.json").read_text()),
    )
    details["evaluation_peak_mib"] = (
        psutil.Process().memory_info()._asdict().get("peak_wset", 0) / 2**20
    )
    (REPORT / "metrics.json").write_text(
        json.dumps(details, indent=2, ensure_ascii=False), encoding="utf8"
    )
    comparison = [
        dict(split=k, model=name, **m)
        for k, data in results.items()
        for name, m in data["models"].items()
    ]
    for name, r in history["methods"].items():
        comparison.append(
            {
                "split": "published_497",
                "model": name,
                "n": r["n"],
                "hits": r["hits_at_10"],
                "recall@10": r["recall_at_10"],
                "mrr": r["mrr"],
                "ndcg@10": r["ndcg_at_10"],
                "precision@5": r["precision_at_5"],
                "precision@10": r["precision_at_10"],
            }
        )
    write_csv(REPORT / "comparison.csv", comparison)
    for field in ("groups", "examples"):
        write_csv(
            REPORT / f"{field}.csv", [r for d in results.values() for r in d[field]]
        )


if __name__ == "__main__":
    main()
