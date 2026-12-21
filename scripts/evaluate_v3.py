"""Évaluer une configuration figée, sans sélection sur les benchmarks."""

import json
import time

import joblib
import numpy as np
import pandas as pd
import psutil
from scipy.stats import binomtest

from ml.rerank import candidates, metric_rows
from ml.v3 import rank_bundle
from scripts.train_v3 import GROUPS, MODEL, OUT, prepare


def summarize(rank, y, codes):
    m, pos = metric_rows(rank, y, codes)
    for k in [3, 20]:
        m[f"recall@{k}"] = (pos <= k).astype(float)
    for k in [5, 10]:
        m[f"binary_ndcg@{k}"] = (pos <= k) / np.log2(1 + pos)
    major = np.array([c[:2] for c in codes])[rank[:, :10]]
    i, j = np.triu_indices(10, 1)
    m["diversity"] = (major[:, i] != major[:, j]).mean(1)
    return pd.DataFrame(m), pos


def main():
    p, matrix, frame = prepare()
    conf = json.loads((OUT / "config.json").read_text())
    bundles = [joblib.load(MODEL / f) for f in ("reranker.joblib", "v3.joblib")]
    assert (
        bundles[1]["name"] == "v3_" + conf["name"]
        and str(p["digest"]) == conf["digest"]
    )
    codes = p["codes"].tolist()
    rows, intervals, groups, ablations = [], [], [], []
    rng = np.random.default_rng(42)
    for split in ["test", "historical"]:
        ids = p[split]
        x, y = matrix[ids], p["y"][ids]
        draws = rng.integers(len(ids), size=(3000, len(ids)))
        results = {}
        for label, bundle in zip(["V2", "V3"], bundles):
            model, cap, w = [bundle[k] for k in ("model", "cap", "weights")]
            r = candidates(x, w)
            rank, s = rank_bundle(bundle, x, r)
            m, pos = summarize(rank, y, codes)
            results[label] = m
            retrieval = (r == y[:, None]).argmax(1) + 1
            timings = []
            for one in x[:65]:
                start = time.perf_counter()
                rank_bundle(bundle, one[None], candidates(one[None], w))
                timings.append(1000 * (time.perf_counter() - start))
            rows.append(
                dict(
                    split=split,
                    model=label,
                    n=len(y),
                    **m.mean().to_dict(),
                    coverage=len(np.unique(rank[:, :10])) / 939,
                    mean_ms=np.mean(timings[1:]),
                    p95_ms=np.percentile(timings[1:], 95),
                    rss_mib=psutil.Process().memory_info().rss / 2**20,
                )
            )
            details = pd.DataFrame(
                dict(
                    category=frame.Category.iloc[ids].values,
                    reference=p["codes"][y],
                    hit=pos <= 10,
                    lost=retrieval > cap,
                    rerank_miss=(retrieval <= cap) & (pos > 10),
                    rr=1 / pos,
                )
            )
            for (cat, ref), g in details.groupby(["category", "reference"]):
                groups.append(
                    dict(
                        split=split,
                        model=label,
                        category=cat,
                        code=ref,
                        n=len(g),
                        recall10=g.hit.mean(),
                        lost=g.lost.sum(),
                        rerank_miss=g.rerank_miss.sum(),
                        mrr=g.rr.mean(),
                    )
                )
            if label == "V3":
                np.savez(
                    OUT / (split + ".npz"),
                    top=rank[:, :10],
                    scores=s[:, 0],
                    position=pos,
                )
                for group, cols in GROUPS.items():
                    z = x.copy()
                    z[:, :, cols] = 0
                    new = rank_bundle(bundle, z, candidates(z, w))[0]
                    newm, _ = summarize(new, y, codes)
                    ablations.append(
                        dict(
                            split=split,
                            group=group,
                            loss=m["recall@10"].mean() - newm["recall@10"].mean(),
                            delta_mrr=m.mrr.mean() - newm.mrr.mean(),
                        )
                    )
        diff = results["V3"] - results["V2"]
        for name, data in {**results, "paired": diff}.items():
            for key, v in data.items():
                low, high = np.quantile(v.values[draws].mean(1), [0.025, 0.975])
                pv = None
                if name == "paired" and key.startswith("recall"):
                    n = int((v != 0).sum())
                    pv = binomtest(int((v > 0).sum()), n).pvalue if n else 1
                intervals.append(
                    dict(
                        split=split,
                        model=name,
                        metric=key,
                        mean=v.mean(),
                        low=low,
                        high=high,
                        p_exact=pv,
                    )
                )
    for key, data in dict(
        metrics=rows, intervals=intervals, categories=groups, ablation=ablations
    ).items():
        df = pd.DataFrame(data)
        df.to_csv(OUT / (key + ".csv"), index=False)
        df.to_json(OUT / (key + ".json"), orient="records", indent=2)
    print(pd.DataFrame(rows).to_string(index=False))


if __name__ == "__main__":
    main()
