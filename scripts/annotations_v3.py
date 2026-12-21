"""Validation locale du consensus. Les cases vides restent inconnues."""

import json
from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.metrics import cohen_kappa_score

REPORT = Path("matching/output/ranking")
OUT = REPORT.parent / "v3"
WORK = Path("cv_processing/output/ranking")


def judgments(df, profiles, codes):
    valid = {}
    for row in df.fillna("").itertuples():
        if not str(row.grade).strip():
            continue
        key = (row.profile, row.code)
        if (
            row.profile not in profiles
            or row.code not in codes
            or key in valid
            or str(row.grade) not in {"0", "1", "2", "3"}
            or not str(row.evidence).strip()
        ):
            raise ValueError("Jugement invalide, sans preuve ou dupliqué")
        valid[key] = int(row.grade)
    return valid


def main():
    p = np.load(WORK / "split.npz")
    codes = p["codes"]
    profiles = pd.read_csv(WORK / "private_lookup.csv", dtype={"key": str}).set_index(
        "key"
    )
    positions = dict(zip(p["test"], np.load(OUT / "test.npz")["top"]))
    a, b, c = [
        judgments(
            pd.read_csv(REPORT / f"annotation_{key}.csv", dtype=str),
            profiles.index,
            set(codes),
        )
        for key in ("A", "B", "consensus")
    ]
    both = sorted(a.keys() & b.keys())
    info = dict(double=len(both), consensus=len(c), profiles=len(profiles))
    if both:
        left, right = zip(*[(a[k], b[k]) for k in both])
        info["agreement"] = float(np.mean(np.equal(left, right)))
        if len(set(left + right)) > 1:
            info["kappa"] = float(
                cohen_kappa_score(left, right, labels=[0, 1, 2, 3], weights="quadratic")
            )
    rows = []
    for key, row in profiles.iterrows():
        top = codes[positions[row.local_row]]
        labels = {code: g for (profile, code), g in c.items() if profile == key}
        known = [labels.get(v) for v in top]
        item = dict(judged=sum(v is not None for v in known) / 10)
        positives = sum(g >= 2 for g in labels.values())
        if item["judged"] == 1 and positives:
            gains = np.array(known)
            ideal = np.array(sorted(labels.values(), reverse=True)[:10])
            w = 1 / np.log2(np.arange(2, 12))
            item.update(
                recall_pool=(gains >= 2).sum() / positives,
                precision=(gains >= 2).mean(),
                ndcg_pool=((2**gains - 1) @ w) / ((2**ideal - 1) @ w),
            )
        rows.append(item)
    info.update(
        evaluable=sum("precision" in row for row in rows),
        **pd.DataFrame(rows).mean().to_dict(),
    )
    (OUT / "human.json").write_text(json.dumps(info, indent=2))
    print(info)


if __name__ == "__main__":
    main()
