"""Prepare splits before any supervised pairing. All row numbers are local to the historical cache."""

import json
import re
import hashlib

import numpy as np
import pandas as pd
from sklearn.feature_extraction.text import HashingVectorizer
from sklearn.model_selection import train_test_split
from scipy.sparse.csgraph import connected_components

from scripts.evaluate_resumes import CACHE, dataset, digest
from cv_processing.prepare_resumes import OUTPUT_DIR, ROOT

WORK = OUTPUT_DIR / "ranking"
REPORT = ROOT / "matching/output/ranking"
MODEL = ROOT / "matching/models/ranking"
SEEDS = (42, 73, 109)


def normalize(text):
    return " ".join(re.findall(r"[^\W\d_]+", text.casefold()))


def components(texts, threshold=0.80):
    """Screen hashed 5-word shingles then verify Jaccard without hashes."""
    v = HashingVectorizer(
        ngram_range=(5, 5),
        n_features=2**22,
        binary=True,
        alternate_sign=False,
        norm=None,
        token_pattern=r"(?u)\b\w+\b",
        dtype=np.float32,
    )
    cleaned = [normalize(t) for t in texts]
    matrix = v.transform(cleaned)
    lengths = matrix.getnnz(axis=1)
    shared = (matrix @ matrix.T).toarray()
    candidates = np.triu(
        shared
        >= (threshold - 0.03)
        / (1 + threshold - 0.03)
        * (lengths[:, None] + lengths[None, :]),
        1,
    )
    del shared
    graph = np.zeros(candidates.shape, dtype=np.uint8)
    analyze = v.build_analyzer()
    for i, j in zip(*np.where(candidates)):
        left, right = set(analyze(cleaned[i])), set(analyze(cleaned[j]))
        if cleaned[i] == cleaned[j] or (
            left and len(left & right) >= threshold * len(left | right)
        ):
            graph[i, j] = 1
    return connected_components(graph, directed=False)[1]


def split(frame, boundary):
    groups = components(frame.Resume_str)
    historical = np.arange(boundary, len(frame))
    # Keep all historical queries for comparison, remove their relatives from the development pool.
    blocked = set(groups[historical])
    keep = np.flatnonzero(
        ~pd.Series(groups).duplicated().to_numpy() & ~np.isin(groups, list(blocked))
    )

    def divide(ids, seed, size):
        a, b = train_test_split(
            ids, random_state=seed, test_size=size, stratify=frame.Category.iloc[ids]
        )
        assert set(groups[a]).isdisjoint(groups[b])
        return a, b

    dev, test = divide(keep, 2026, 0.2)
    parts = dict(dev=dev, test=test, historical=historical, groups=groups, clean=keep)
    for seed in SEEDS:
        parts[f"train{seed}"], parts[f"val{seed}"] = divide(dev, seed, 0.2)
    for k in ("dev", "test", "clean"):
        assert set(groups[parts[k]]).isdisjoint(blocked)
    info = dict(
        n_groups=int(len(set(groups))),
        removed_training=int(boundary - len(keep)),
        cross_history=int(np.isin(groups[:boundary], list(blocked)).sum()),
        repeated_historical=int(len(historical) - len(blocked)),
        conflicting_groups=int((frame.groupby(groups).Category.nunique() > 1).sum()),
        sizes={k: len(v) for k, v in parts.items() if k != "groups"},
    )
    return parts, info


def read_cache(frame):
    with np.load(CACHE, allow_pickle=False) as data:
        if str(data["digest"]) != digest() or not np.array_equal(frame.ID, data["ids"]):
            raise ValueError("Cache et CV incompatibles")
        codes = data["codes"].tolist()
        if len(set(codes)) != 939:
            raise ValueError("Catalogue inattendu")
        return data["rows"], data["kmeans"], codes


def main():
    for folder in (WORK, REPORT, MODEL):
        folder.mkdir(parents=True, exist_ok=True)
    frame, boundary, stats = dataset()
    parts, info = split(frame, boundary)
    old, km, codes = read_cache(frame)
    y = np.array([codes.index(code) for code in frame.onet_soc_code])
    np.savez(
        WORK / "split.npz",
        **parts,
        y=y,
        codes=codes,
        ids=frame.ID.to_numpy(),
        digest=digest(),
    )
    np.save(WORK / "old.npy", old)
    np.save(WORK / "km.npy", km)
    info.update(cleaning=stats, source=digest(), positive_codes=len(set(y.tolist())))
    (REPORT / "partition.json").write_text(json.dumps(info, indent=2))
    print(info, flush=True)
    # Material for reviewers: pseudonyms only, source records remain local.
    review = frame.iloc[parts["test"]].groupby("Category").sample(n=2, random_state=34)
    refs = {
        i: hashlib.sha256(f"skillgraph-v2/{i}".encode()).hexdigest()[:12]
        for i in review.index
    }
    lookup = WORK / "private_lookup.csv"
    links = pd.DataFrame(
        [dict(key=k, local_row=i, source_id=frame.ID.iloc[i]) for i, k in refs.items()]
    )
    if lookup.exists():
        actual = pd.read_csv(lookup, dtype=str)
        if not actual.equals(links.astype(str)):
            raise ValueError(
                "Pilote différent, conserver la table et les annotations existantes"
            )
    else:
        links.to_csv(lookup, index=False)
    for name in ("A", "B", "consensus"):
        path = REPORT / f"annotation_{name}.csv"
        if path.exists():
            continue  # Never replace existing human judgments during a rebuild.
        pd.DataFrame(
            [
                dict(
                    profile=k, code="", grade="", evidence="", uncertainty="", notes=""
                )
                for k in sorted(refs.values())
            ]
        ).to_csv(path, index=False)


if __name__ == "__main__":
    main()
