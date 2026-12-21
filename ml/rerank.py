"""Pure ranking functions. No profile category, IDs or references at serving time."""

import numpy as np
from ml.retrieval import F, FEATURES

CHANNELS = (
    "bm25",
    "tfidf_plus",
    "semantic",
    "weighted_jaccard",
    "title",
    "aliases",
    "tasks",
    "graph",
)
FUSIONS = {
    "balanced": (1, 1, 1, 1, 1, 1, 1, 0.3),
    "text": (2, 2, 1, 0.35, 0.7, 1.5, 1, 0.4),
    "dense": (1, 1, 3, 0.5, 1, 1, 1, 0),
    "title": (1, 1, 1, 0.5, 2, 2, 0.5, 0),
}


def order(scores):
    return np.argsort(-scores, axis=1, kind="stable")


def votes(features):
    """RRF with shared ranks for ties. Zero-match channels never vote."""
    from scipy.stats import rankdata

    for key in CHANNELS:
        x = features[:, :, F[key]]
        yield np.where(
            x > 0, 61 / (60 + rankdata(-x, method="average", axis=1)), 0
        ).astype(np.float32)


def combine(channels, weights):
    return sum(w * x for w, x in zip(weights, channels) if w) / sum(weights)


def candidates(features, weights):
    return order(combine(votes(features), weights))


def sample(labels, retrieval, n, hard, seed):
    """Uniform samples from unjudged codes, with optional top-ranked confounders."""
    if not 0 <= hard <= n < retrieval.shape[1]:
        raise ValueError("Ratio impossible")
    rng = np.random.default_rng(seed)
    ids = np.empty((len(labels), n + 1), np.int32)
    ids[:, 0] = labels
    for i, (y, row) in enumerate(zip(labels, retrieval)):
        pool = row[row != y]
        ids[i, 1 : 1 + hard] = pool[:hard]
        ids[i, 1 + hard :] = rng.choice(pool[hard:], size=n - hard, replace=False)
    # Randomize positive position to avoid biased tie breaking in ranker initialization.
    return rng.permuted(ids, axis=1)


def fit(spec, features, labels, retrieval, seed):
    import lightgbm as lgb
    from sklearn.ensemble import RandomForestClassifier

    ids = sample(labels, retrieval, spec["n"], spec["hard"], seed)
    x = features[np.arange(len(ids))[:, None], ids].reshape(-1, len(FEATURES))
    y = (ids == labels[:, None]).ravel().astype(np.int32)
    kind = spec["kind"]
    if kind == "rf":
        model = RandomForestClassifier(
            n_estimators=90,
            max_depth=spec["depth"],
            min_samples_leaf=3,
            class_weight="balanced",
            random_state=seed,
            n_jobs=2,
        )
        return model.fit(x, y)
    params = dict(
        num_leaves=spec["leaves"],
        learning_rate=0.065,
        n_estimators=spec.get("rounds", 70),
        min_child_samples=25,
        reg_lambda=2,
        random_state=seed,
        verbosity=-1,
        n_jobs=2,
        force_col_wise=True,
        deterministic=True,
    )
    if kind == "rank":
        model = lgb.LGBMRanker(
            objective="lambdarank", lambdarank_truncation_level=12, **params
        )
        model.fit(x, y, group=np.full(len(ids), ids.shape[1]))
    else:
        model = lgb.LGBMClassifier(scale_pos_weight=spec.get("weight", 1), **params)
        model.fit(x, y)
    return model.booster_


def predict(model, features):
    if hasattr(model, "predict_proba"):
        return model.predict_proba(features)[:, 1]
    return model.predict(features, num_threads=2)


def rerank(model, features, retrieval, cap=100):
    """Only score the shortlist. Preserve the unselected tail for full-catalogue metrics."""
    ids = retrieval[:, :cap]
    rows = np.arange(len(ids))[:, None]
    x = features[rows, ids].reshape(-1, features.shape[-1])
    scores = predict(model, x).reshape(ids.shape)
    idx = order(scores)
    return (
        np.concatenate([ids[rows, idx], retrieval[:, cap:]], axis=1),
        scores[rows, idx],
    )


def metric_rows(ranked, y, codes):
    if len(codes) != ranked.shape[1]:
        raise ValueError("Il faut le catalogue complet")
    hits = ranked == y[:, None]
    if not (hits.sum(axis=1) == 1).all():
        raise ValueError("Référence absente ou répétée")
    ranks = hits.argmax(axis=1) + 1
    m = {f"recall@{k}": (ranks <= k).astype(float) for k in [1, 5, 10, 50, 100]}
    m.update({f"precision@{k}": m[f"recall@{k}"] / k for k in [1, 5, 10]})
    m.update({"hit@10": m["recall@10"], "mrr": 1 / ranks, "map": 1 / ranks})
    major = np.array([code[:2] for code in codes])
    family = np.array([code[:7] for code in codes])
    # Relevance is indexed by catalogue ID. 'hits' instead uses the predicted order.
    rel = (
        (major[None, :] == major[y, None]).astype(int)
        + (family[None, :] == family[y, None])
        + (np.arange(len(codes))[None, :] == y[:, None])
    )
    discounts = 1 / np.log2(np.arange(2, 12))
    ideal = -np.sort(-rel, axis=1)[:, :10]
    actual = np.take_along_axis(rel, ranked[:, :10], axis=1)
    for k in (5, 10):
        m[f"ndcg@{k}"] = ((2 ** actual[:, :k] - 1) @ discounts[:k]) / (
            (2 ** ideal[:, :k] - 1) @ discounts[:k]
        )
    return m, ranks


def metrics(ranked, y, codes, targets):
    m, ranks = metric_rows(ranked, y, codes)
    out = {key: float(value.mean()) for key, value in m.items()}
    out.update(
        n=len(y),
        hits=int((ranks <= 10).sum()),
        unique10=int(len(np.unique(ranked[:, :10]))),
        target_share=float(np.isin(ranked[:, :10], targets).mean()),
    )
    return out
