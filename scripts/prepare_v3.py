"""Préparation et contrôle local des partitions historiques, sans mutation du corpus."""

import json

import numpy as np
import pandas as pd
from scipy.sparse.csgraph import connected_components
from sklearn.preprocessing import normalize as unit

from ml.retrieval import clean
from scripts.prepare_ranking import normalize
from scripts.train_v3 import OUT, prepare


def main():
    p, x, frame = prepare()
    frame["split"] = "excluded"
    for split in ["dev", "test", "historical"]:
        frame.loc[p[split], "split"] = split
    frame["words"] = frame.Resume_str.map(lambda t: len(t.split()))
    frame["no_skill"] = x[:, :, 7].max(axis=1) == 0
    mapping = json.loads(open("ml/resume_categories.json", encoding="utf8").read())[
        "categories"
    ]
    frame["canonical"] = frame.Category.map(lambda c: clean(mapping[c]["title"]))
    assert frame.canonical.ne("").all() and frame.Resume_str.notna().all()
    dist = frame.groupby(["split", "Category", "canonical", "onet_soc_code"]).agg(
        n=("words", "size"),
        median_words=("words", "median"),
        without_match=("no_skill", "sum"),
    )
    dist.to_csv(OUT / "distribution.csv")
    # Détection sémantique conservatrice, puis confirmation par recouvrement lexical.
    v = x[:, :, 11]
    z = unit(v - v.mean(1, keepdims=True))
    a, b = np.where(np.triu(z @ z.T > 0.995, 1))
    graph = p["groups"][:, None] == p["groups"][None, :]
    for i, j in zip(a, b):
        s, t = [set(normalize(frame.Resume_str.iloc[k]).split()) for k in (i, j)]
        if len(s & t) / max(1, len(s | t)) >= 0.9:
            graph[i, j] = True
    _, groups = connected_components(graph, directed=False)
    kept = frame.split.ne("excluded")
    if pd.Series(groups[kept]).duplicated().any():
        raise ValueError("Doublon à arbitrer avant entraînement, tests inchangés")
    print(dist.groupby(level=0).sum())


if __name__ == "__main__":
    main()
