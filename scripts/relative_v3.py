"""Extension de la recherche sur dev, avant tout calcul sur les deux tests."""

import json

import joblib
import lightgbm as lgb
import numpy as np
import optuna
import pandas as pd
from sklearn.model_selection import StratifiedKFold

from ml.rerank import combine, order, sample, votes
from ml.v3 import NAMES, enrich
from scripts.train_v3 import CAPS, MODEL, OUT, WEIGHTS, prepare


def learn(z, y, r, seed):
    ids = sample(y, r, 160, 80, seed)
    model = lgb.LGBMRanker(
        n_estimators=140,
        num_leaves=31,
        learning_rate=0.065,
        min_child_samples=25,
        reg_lambda=2,
        random_state=seed,
        verbosity=-1,
        n_jobs=2,
        deterministic=True,
        force_col_wise=True,
        lambdarank_truncation_level=12,
    )
    model.fit(
        z[np.arange(len(y))[:, None], ids].reshape(-1, len(NAMES)),
        (ids == y[:, None]).ravel().astype(int),
        group=np.full(len(y), 161),
    )
    return model.booster_


def main():
    p, matrix, _ = prepare()
    d = p["dev"]
    x, y = matrix[d], p["y"][d]
    channels = list(votes(x))

    def objective(t):
        weights = [t.suggest_float(str(i), 0, 4) for i in range(8)]
        s = combine(channels, weights)
        v = s[np.arange(len(y)), y]
        pos = (s > v[:, None]).sum(1) + 1
        pos = pos[np.isin(d, p["val42"])]
        return (pos <= 100).mean() + 0.1 * (pos <= 10).mean()

    study = optuna.create_study(
        direction="maximize", sampler=optuna.samplers.TPESampler(seed=42)
    )
    study.enqueue_trial(dict(zip(map(str, range(8)), WEIGHTS)))
    study.optimize(objective, n_trials=36)
    weights = list(study.best_params.values())
    r = order(combine(channels, weights))
    channels.clear()
    z = enrich(x)
    rows = []
    for f, (a, b) in enumerate(
        StratifiedKFold(3, shuffle=True, random_state=42).split(d, y)
    ):
        model = learn(z[a], y[a], r[a], 42 + f)
        values = model.predict(z[b].reshape(-1, len(NAMES)), num_threads=2).reshape(
            len(b), 939
        )
        for cap in CAPS:
            ids = r[b, :cap]
            s = np.take_along_axis(values, ids, axis=1)
            for alpha in [0, 0.25, 0.5, 1.0]:
                fused = s - alpha * np.log1p(np.arange(cap))
                head = np.take_along_axis(ids, order(fused), 1)
                pos = (np.hstack([head, r[b, cap:]]) == y[b, None]).argmax(1) + 1
                rows.append(
                    dict(
                        fold=f,
                        alpha=alpha,
                        cap=cap,
                        r10=(pos <= 10).mean(),
                        mrr=(1 / pos).mean(),
                        retrieval100=(r[b, :100] == y[b, None]).sum() / len(b),
                    )
                )
        print(rows[-1], flush=True)
    df = pd.DataFrame(rows)
    df.to_csv(OUT / "relative.csv", index=False)
    best = (
        df.groupby(["alpha", "cap"])
        .mean()
        .reset_index()
        .sort_values(["r10", "mrr"], ascending=False)
        .iloc[0]
    )
    model = learn(z, y, r, 42)
    bundle = joblib.load(MODEL / "reranker.joblib")
    bundle.update(
        relative=True,
        name="v3_relative",
        weights=weights,
        model=model,
        cap=int(best.cap),
        alpha=float(best.alpha),
    )
    joblib.dump(bundle, OUT / "relative.joblib", compress=3)
    (OUT / "relative.json").write_text(
        json.dumps(dict(weights=weights, **best.to_dict()), indent=2)
    )


if __name__ == "__main__":
    main()

