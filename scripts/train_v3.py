"""Validation uniquement sur dev. Exécution depuis la racine."""

import os

os.environ["OPENBLAS_NUM_THREADS"] = "1"
import json
from pathlib import Path

import joblib
import numpy as np
import optuna
import pandas as pd
from sklearn.model_selection import StratifiedKFold

from ml.rerank import FUSIONS, candidates, fit, sample
from scripts.prepare_ranking import MODEL, REPORT, WORK, dataset, digest

OUT = Path("matching/output/v3")
CAPS = [50, 100, 150, 200, 300, 939]
SPEC = json.loads((REPORT / "selection.json").read_text())
BASE = SPEC["models"]["rank_160"]["spec"]
WEIGHTS = SPEC["weights"]
GROUPS = dict(
    lexical=[0, 1],
    titles=[2, 3, 4],
    tasks=[5],
    skills=[6, 7, 8, 9, 10, 13],
    dense=[11],
    graph=[12],
)


def prepare():
    p = np.load(WORK / "split.npz")
    frame, _, _ = dataset()
    assert str(p["digest"]) == digest() and np.array_equal(frame.ID, p["ids"])
    assert np.array_equal(p["codes"][p["y"]], frame.onet_soc_code)
    x = np.load(WORK / "features.npy", mmap_mode="r")
    assert x.shape == (len(frame), 939, 14) and np.isfinite(x).all()
    for key in ["groups", "ids"]:
        a = p[key]
        assert sum(len(set(a[p[k]])) for k in ("dev", "test", "historical")) == len(
            set(a[np.r_[p["dev"], p["test"], p["historical"]]])
        )
        assert len(set(a[p["dev"]])) == len(p["dev"])
    OUT.mkdir(parents=True, exist_ok=True)
    return p, x, frame


def train(kind, x, y, r, seed):
    if kind in ("rank", "binary", "rf"):
        return fit(dict(BASE, kind=kind, depth=14), x, y, r, seed)
    ids = sample(y, r, 160, 80, seed)
    X = x[np.arange(len(y))[:, None], ids].reshape(-1, 14)
    Y = (ids == y[:, None]).ravel().astype(int)
    groups = np.full(len(y), 161)
    if kind == "xgb":
        from xgboost import XGBRanker

        model = XGBRanker(n_estimators=100, max_depth=6, n_jobs=2, random_state=seed)
        model.fit(X, Y, group=groups)
    else:
        from catboost import CatBoostRanker

        model = CatBoostRanker(
            iterations=100,
            depth=6,
            loss_function="QuerySoftMax",
            thread_count=2,
            random_seed=seed,
            verbose=False,
            allow_writing_files=False,
        )
        model.fit(X, Y, group_id=np.repeat(np.arange(len(y)), 161))
    return model


def scores(m, x):
    from ml.rerank import predict

    data = x.reshape(-1, 14)
    return (
        m.predict(data)
        if type(m).__module__.startswith(("xgboost", "catboost"))
        else predict(m, data)
    ).reshape(x.shape[:2])


def main():
    p, features, frame = prepare()
    d = p["dev"]
    x, y = features[d], p["y"][d]
    rows = []

    def add(kind, cap, rank):
        pos = (rank == y[b, None]).argmax(1) + 1
        rows.append(
            dict(
                model=kind,
                cap=cap,
                fold=f,
                r10=(pos <= 10).mean(),
                mrr=(1 / pos).mean(),
                **{f"r{k}": (pos <= k).mean() for k in CAPS},
            )
        )

    folds = list(StratifiedKFold(3, shuffle=True, random_state=42).split(d, y))
    for name, w in FUSIONS.items():
        r = candidates(x, w)
        for f, (a, b) in enumerate(folds):
            add("rrf_" + name, 939, r[b])
    r = candidates(x, WEIGHTS)

    def evaluate(kind, model):
        s = scores(model, x[b])
        for cap in CAPS:
            ids = r[b, :cap]
            values = np.take_along_axis(s, ids, axis=1)
            head = np.take_along_axis(
                ids, (-values).argsort(axis=1, kind="stable"), axis=1
            )
            add(kind, cap, np.hstack((head, r[b, cap:])))
        print(kind, f, rows[-1]["r10"], flush=True)
        pd.DataFrame(rows).to_csv(OUT / "validation.csv", index=False)

    kinds = ["rank", "binary", "xgb", "cat", "rf"]
    for kind in kinds:
        for f, (a, b) in enumerate(folds):
            evaluate(kind, train(kind, x[a], y[a], r[a], 42 + f))
    configs = {}

    def objective(t):
        nonlocal f, a, b
        spec = dict(
            BASE,
            leaves=t.suggest_categorical("leaves", [15, 31, 63]),
            rounds=t.suggest_int("rounds", 100, 220, step=40),
            hard=t.suggest_categorical("hard", [40, 100, 140]),
        )
        key = "trial" + str(t.number)
        configs[key] = spec
        for f, (a, b) in enumerate(folds):
            evaluate(key, fit(spec, x[a], y[a], r[a], 42 + f))
        return pd.DataFrame(rows[-18:]).groupby("cap").r10.mean().max()

    study = optuna.create_study(
        direction="maximize", sampler=optuna.samplers.RandomSampler(seed=42)
    )
    study.optimize(objective, n_trials=4)
    table = pd.DataFrame(rows).groupby(["model", "cap"]).mean().reset_index()
    table = table[~table.model.str.startswith("rrf")].sort_values(
        ["r10", "mrr", "cap"], ascending=[False, False, True]
    )
    table.to_csv(OUT / "comparison.csv", index=False)
    best = table.iloc[0]
    key = best.model
    conf = dict(
        name=key,
        cap=int(best.cap),
        weights=WEIGHTS,
        trials=configs,
        base=BASE,
        digest=str(p["digest"]),
        seed=42,
    )
    (OUT / "config.json").write_text(json.dumps(conf, indent=2))
    print(conf, flush=True)
    for name in dict.fromkeys([key, *kinds]):
        model = (
            fit(configs[name], x, y, r, 42)
            if name in configs
            else train(name, x, y, r, 42)
        )
        joblib.dump(model, OUT / (name + ".joblib"), compress=3)
        if name == key:
            bundle = joblib.load(MODEL / "reranker.joblib")
            bundle.update(name="v3_" + key, cap=int(best.cap), model=model)
            joblib.dump(bundle, OUT / "baseline_bundle.joblib", compress=3)


if __name__ == "__main__":
    main()
