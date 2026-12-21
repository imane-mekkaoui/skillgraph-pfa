"""Blind second-pass shortlist from frozen rankings. Never import reference labels."""

import json
import joblib
import numpy as np
import pandas as pd
from scripts.prepare_ranking import MODEL, WORK, REPORT, ROOT
from ml.rerank import candidates, order, predict, rerank
from ml.retrieval import F, fingerprint


def blinded_rows(keys, codes, titles, rankings):
    rng = np.random.default_rng(34)
    rows = []
    for i in rng.permutation(len(keys)):
        indices = np.unique(np.concatenate([r[i, :10] for r in rankings]))
        for j in rng.permutation(indices):
            rows.append(
                dict(
                    profile=keys[i],
                    code=codes[j],
                    title=titles[j],
                    grade="",
                    evidence="",
                    uncertainty="",
                    notes="",
                )
            )
    return rows


def main():
    links = pd.read_csv(WORK / "private_lookup.csv", dtype={"key": str})
    ids = links.local_row.to_numpy()
    with np.load(WORK / "split.npz") as parts:
        assert len(set(ids)) == len(ids) == 48
        assert np.isin(ids, parts["test"]).all()
        assert np.array_equal(
            parts["ids"][ids].astype(str), links.source_id.astype(str)
        )
        codes = parts["codes"].tolist()
    docs = json.loads(
        (ROOT / "matching/occupation_profiles.json").read_text(encoding="utf8")
    )
    assert codes == [d["onet_soc_code"] for d in docs]
    bundle = joblib.load(MODEL / "reranker.joblib")
    assert fingerprint(docs) == bundle["fingerprint"]
    x = np.load(WORK / "features.npy", mmap_mode="r")[ids]
    old = np.load(WORK / "old.npy", mmap_mode="r")[ids]
    baseline = joblib.load(WORK / "legacy_rf.joblib")
    baseline.n_jobs = 1
    rf = order(predict(baseline, old.reshape(-1, 6)).reshape(len(ids), len(codes)))
    selected, _ = rerank(
        bundle["model"], x, candidates(x, bundle["weights"]), bundle["cap"]
    )
    rankings = [rf, selected] + [
        order(x[:, :, F[f]]) for f in ("bm25", "tfidf_plus", "semantic")
    ]
    rows = blinded_rows(
        links.key.to_numpy(), codes, [d["title"] for d in docs], rankings
    )
    frame = pd.DataFrame(rows)
    assert not frame.duplicated(["profile", "code"]).any()
    path = REPORT / "annotation_pool.csv"
    if not path.exists():
        frame.to_csv(path, index=False)
    elif not pd.read_csv(path, keep_default_na=False, dtype=str).equals(frame):
        raise ValueError(
            "Grille déjà utilisée ou modifiée, conserver les jugements existants"
        )
    print(len(rows), "paires proposées sans jugement pour", len(ids), "profils")


if __name__ == "__main__":
    main()
