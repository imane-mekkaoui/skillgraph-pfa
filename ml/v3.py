"""Variables relatives au catalogue, calculées sans identifiant de fiche."""

import numpy as np

from ml.retrieval import FEATURES, F

RELATIVE = (
    "tfidf_plus",
    "semantic",
    "title",
    "aliases",
    "tasks",
    "weighted_jaccard",
    "graph",
)
NAMES = (
    *FEATURES,
    *("relative_" + k for k in RELATIVE),
    "title_tasks",
    "skill_semantic",
)


def enrich(x):
    if x.shape[1] != 939:
        raise ValueError("Le calcul relatif exige le catalogue entier")
    subset = x[:, :, [F[k] for k in RELATIVE]]
    relative = subset / np.maximum(subset.max(axis=1, keepdims=True), 1e-6)
    return np.concatenate(
        [
            x,
            relative,
            (relative[:, :, 2] * relative[:, :, 4])[:, :, None],
            (relative[:, :, 1] * x[:, :, F["coverage"]])[:, :, None],
        ],
        axis=2,
    )


def inputs(bundle, x):
    return enrich(x) if bundle.get("relative") else x


def rank_bundle(bundle, x, retrieval):
    from ml.rerank import order, rerank

    rank, s = rerank(bundle["model"], inputs(bundle, x), retrieval, bundle["cap"])
    alpha = bundle.get("alpha", 0)
    if alpha:
        head = rank[:, : s.shape[1]]
        positions = np.take_along_axis(retrieval.argsort(axis=1), head, axis=1)
        s = s - alpha * np.log1p(positions)
        idx = order(s)
        head[:] = np.take_along_axis(head, idx, axis=1)
        s = np.take_along_axis(s, idx, axis=1)
    return rank, s
