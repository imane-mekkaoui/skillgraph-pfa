"""Evaluation-only encoders. No fitting or use of their holdout scores for tuning."""

import argparse
import json
import time
import os

os.environ["HF_HUB_OFFLINE"] = "1"
os.environ.setdefault("OMP_NUM_THREADS", "3")
import numpy as np
from scripts.prepare_ranking import dataset, ROOT, WORK, digest

if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("model", choices=["e5", "mpnet"])
    name = p.parse_args().model
    from sentence_transformers import SentenceTransformer

    path = ROOT / "dataset_projetPFA" / name
    model = SentenceTransformer(str(path), device="cpu", local_files_only=True)
    model.max_seq_length = 64
    frame, _, _ = dataset()
    parts = np.load(WORK / "split.npz")
    assert digest() == str(parts["digest"]) and np.array_equal(frame.ID, parts["ids"])
    docs = json.loads(
        (ROOT / "matching/occupation_profiles.json").read_text(encoding="utf8")
    )
    assert parts["codes"].tolist() == [d["onet_soc_code"] for d in docs]

    def encode(texts, prefix):
        return model.encode(
            [(prefix if name == "e5" else "") + text for text in texts],
            batch_size=16,
            show_progress_bar=False,
            normalize_embeddings=True,
        )

    start = time.perf_counter()
    matrix = encode([d["text"] for d in docs], "passage: ")
    print(name, "documents", time.perf_counter() - start, flush=True)
    for key in ("test", "historical"):
        indices = parts[key]
        start = time.perf_counter()
        query = encode(frame.Resume_str.iloc[indices].tolist(), "query: ")
        scores = query @ matrix.T
        np.savez(
            WORK / f"{name}_{key}.npz",
            scores=scores,
            ids=indices,
            seconds=time.perf_counter() - start,
        )
        print(name, key, time.perf_counter() - start, flush=True)
