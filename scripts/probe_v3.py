"""Diagnostic de proximité et reclassement neuronal exploratoire sur validation."""

import os

os.environ.update(HF_HUB_OFFLINE="1", OMP_NUM_THREADS="2")
import json
import time
from pathlib import Path

import numpy as np
import pandas as pd
import torch
from sklearn.model_selection import train_test_split
from sklearn.preprocessing import normalize
from transformers import AutoModelForSequenceClassification, AutoTokenizer

from ml.rerank import candidates, fit, rerank
from scripts.prepare_ranking import normalize as clean
from scripts.train_v3 import BASE, OUT, WEIGHTS, prepare


def main():
    p, x, frame = prepare()
    # Semantic similarity of occupation response profiles, centred per resume.
    v = x[:, :, 11]
    z = normalize(v - v.mean(axis=1, keepdims=True))
    a, b = np.where(np.triu(z @ z.T > 0.995, 1))
    texts = frame.Resume_str.tolist()
    partition = np.full(len(frame), "excluded", dtype="U12")
    for k in ["dev", "historical", "test"]:
        partition[p[k]] = k
    pairs = []
    for i, j in zip(a, b):
        s, t = [set(clean(texts[k]).split()) for k in (i, j)]
        pairs.append(
            dict(left=partition[i], right=partition[j], overlap=len(s & t) / len(s | t))
        )
    pd.DataFrame(pairs, columns=["left", "right", "overlap"]).to_csv(
        OUT / "duplicates.csv", index=False
    )
    print("suspects", len(pairs), flush=True)
    path = "dataset_projetPFA/tiny_v3"
    tok = AutoTokenizer.from_pretrained(path, local_files_only=True)
    net = AutoModelForSequenceClassification.from_pretrained(
        path, local_files_only=True
    ).eval()
    docs = json.loads(
        Path("matching/occupation_profiles.json").read_text(encoding="utf8")
    )
    y = p["y"]
    val = p["val42"]
    _, ids = train_test_split(val, test_size=96, random_state=42, stratify=y[val])
    a = p["train42"]
    m = fit(BASE, x[a], y[a], candidates(x[a], WEIGHTS), 42)
    base = rerank(m, x[ids], candidates(x[ids], WEIGHTS), 100)[0]
    rows = []
    for i, order in zip(ids, base):
        start = time.perf_counter()
        with torch.inference_mode():
            batch = tok(
                [" ".join(texts[i].split()[:45])] * 50,
                [docs[j]["text"] for j in order[:50]],
                max_length=96,
                padding=True,
                truncation=True,
                return_tensors="pt",
            )
            logits = net(**batch).logits.flatten().numpy()
        ms = (time.perf_counter() - start) * 1000
        for k in (20, 30, 50):
            for w in (0, 0.2, 0.5, 1):
                ranks = (-logits[:k]).argsort().argsort()
                head = order[:k][
                    ((1 - w) * np.arange(k) + w * ranks).argsort(kind="stable")
                ]
                pos = np.where(np.r_[head, order[k:]] == y[i])[0][0] + 1
                rows.append(dict(k=k, w=w, r10=int(pos <= 10), mrr=1 / pos, ms50=ms))
    pd.DataFrame(rows).groupby(["k", "w"]).mean().to_csv(OUT / "cross.csv")


if __name__ == "__main__":
    main()
