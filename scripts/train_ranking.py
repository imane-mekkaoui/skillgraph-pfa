"""Tune only on the three development splits; never read assessment labels for selection."""

import os

os.environ.setdefault("OMP_NUM_THREADS", "2")
os.environ.setdefault("OPENBLAS_NUM_THREADS", "1")
import json
import hashlib
from time import perf_counter
import joblib
import numpy as np
from scripts.prepare_ranking import WORK, REPORT, MODEL, SEEDS
from ml.rerank import FUSIONS, fit, votes, combine, order, rerank, metrics
from ml.retrieval import FEATURES

GRID = {
    "rf8_random": dict(kind="rf", depth=8, n=24, hard=0),
    "rf14_mix": dict(kind="rf", depth=14, n=48, hard=24),
    "rf18_mix": dict(kind="rf", depth=18, n=96, hard=48),
    "boost_random": dict(kind="clf", leaves=15, n=24, hard=0),
    "boost_mix": dict(kind="clf", leaves=15, n=24, hard=12),
    "boost_weighted": dict(kind="clf", leaves=15, n=24, hard=12, weight=24),
    "boost_hard": dict(kind="clf", leaves=15, n=24, hard=24),
    "boost_48": dict(kind="clf", leaves=31, n=48, hard=24),
    "rank_random": dict(kind="rank", leaves=15, n=24, hard=0),
    "rank_hard": dict(kind="rank", leaves=15, n=24, hard=24),
    "rank_12": dict(kind="rank", leaves=15, n=12, hard=6),
    "rank_24": dict(kind="rank", leaves=15, n=24, hard=12),
    "rank_48": dict(kind="rank", leaves=15, n=48, hard=24),
    "rank_96": dict(kind="rank", leaves=31, n=96, hard=48, rounds=110),
}


def aggregate(rows):
    return {
        key: {"mean": float(np.mean(vals)), "std": float(np.std(vals, ddof=1))}
        for key in rows[0]
        if key != "seed"
        for vals in [[r[key] for r in rows]]
    }


def selection_only(record):
    """Report retrieval and single-reference selection metrics; reserve graded gains for assessment."""
    if isinstance(record, dict):
        return {
            k: selection_only(v) for k, v in record.items() if not k.startswith("ndcg@")
        }
    if isinstance(record, list):
        return [selection_only(row) for row in record]
    return record


EXTENDED = {
    "rank_96_uniform": dict(kind="rank", leaves=31, n=96, hard=0, rounds=110),
    "rank_160": dict(kind="rank", leaves=31, n=160, hard=80, rounds=140),
    "rank_160_uniform": dict(kind="rank", leaves=31, n=160, hard=0, rounds=140),
    "boost_160": dict(kind="clf", leaves=31, n=160, hard=80, rounds=140),
}


def train(extend=False):
    parts = dict(np.load(WORK / "split.npz"))
    codes = parts["codes"].tolist()
    dev = parts["dev"]
    full = np.load(WORK / "features.npy", mmap_mode="r")
    x = full[dev]
    y = parts["y"][dev]
    targets = np.unique(y)
    assert len(targets) == 24
    lookup = {idx: i for i, idx in enumerate(dev)}

    def indices(key):
        return np.array([lookup[i] for i in parts[key]])

    splits = [(indices(f"train{s}"), indices(f"val{s}"), s) for s in SEEDS]
    channels = list(votes(x))
    retrieval = {}
    for name, w in FUSIONS.items():
        ranking = order(combine(channels, w))
        retrieval[name] = aggregate(
            [metrics(ranking[v], y[v], codes, targets) for _, v, _ in splits]
        )
    fusion = max(
        retrieval,
        key=lambda n: tuple(
            retrieval[n][k]["mean"] for k in ("recall@100", "recall@50", "mrr")
        ),
    )
    print("Retrieval", fusion, retrieval[fusion]["recall@100"], flush=True)
    ranking = order(combine(channels, FUSIONS[fusion]))
    del channels
    results = {}
    search = GRID
    if extend:
        previous = json.loads((REPORT / "selection.json").read_text())
        if previous["digest"] != str(parts["digest"]) or previous["fusion"] != fusion:
            raise ValueError("Sélection initiale incompatible")
        search = EXTENDED
        results = previous["models"]
    for name, spec in search.items():
        rows = []
        for train_ids, val, seed in splits:
            start = perf_counter()
            model = fit(spec, x[train_ids], y[train_ids], ranking[train_ids], seed)
            seconds = perf_counter() - start
            ranked, _ = rerank(model, x[val], ranking[val])
            result = metrics(ranked, y[val], codes, targets)
            rows.append(dict(seed=seed, fit_seconds=seconds, **result))
        summary = aggregate(rows)
        results[name] = dict(spec=spec, folds=rows, summary=summary)
        print(
            name,
            *[
                round(summary[k]["mean"], 4)
                for k in ("recall@10", "mrr", "target_share")
            ],
            flush=True,
        )
    # Do not use the identities of the 24 targets for score construction.
    winner = max(
        results,
        key=lambda n: tuple(
            results[n]["summary"][k]["mean"] for k in ("recall@10", "mrr")
        ),
    )
    record = dict(
        retrieval=retrieval,
        models=results,
        selected=winner,
        fusion=fusion,
        weights=FUSIONS[fusion],
        seed=42,
        cap=100,
        features=FEATURES,
        training_size=len(dev),
        digest=str(parts["digest"]),
    )
    (REPORT / "selection.json").write_text(json.dumps(selection_only(record), indent=2))
    print("Frozen", winner, flush=True)
    for name, spec in search.items():
        model = fit(spec, x, y, ranking, 42)
        if spec["kind"] == "rf":
            model.n_jobs = 1
        joblib.dump(model, WORK / f"{name}.joblib", compress=3)
    index = joblib.load(MODEL / "index.joblib")
    assert index.codes == codes
    embeddings = np.load(MODEL.parents[1] / "occupation_embeddings.npy")
    joblib.dump(
        dict(
            weights=FUSIONS[fusion],
            model=joblib.load(WORK / f"{winner}.joblib"),
            vectors=hashlib.sha256(embeddings.tobytes()).hexdigest(),
            name=winner,
            cap=100,
            fingerprint=index.digest,
            features=FEATURES,
        ),
        MODEL / "reranker.joblib",
        compress=3,
    )
    print("Saved", flush=True)


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--extend",
        action="store_true",
        help="Second tour de validation, avant toute évaluation",
    )
    train(parser.parse_args().extend)
