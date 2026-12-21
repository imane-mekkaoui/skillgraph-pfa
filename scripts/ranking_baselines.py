"""Refit historical supervised baselines on the same reference development partition."""

import os

os.environ.setdefault("OMP_NUM_THREADS", "2")
os.environ.setdefault("OPENBLAS_NUM_THREADS", "1")
import time
import numpy as np
import joblib
from sklearn.ensemble import RandomForestClassifier
from sklearn.linear_model import LogisticRegression
from scripts.prepare_ranking import WORK

if __name__ == "__main__":
    parts = np.load(WORK / "split.npz")
    dev = parts["dev"]
    X = np.load(WORK / "old.npy", mmap_mode="r")[dev].reshape(-1, 6)
    y = (parts["y"][dev, None] == np.arange(939)).ravel()
    for key, model in [
        ("legacy_lr", LogisticRegression(max_iter=500, class_weight="balanced")),
        (
            "legacy_rf",
            RandomForestClassifier(
                n_estimators=120,
                max_depth=8,
                class_weight="balanced",
                n_jobs=3,
                random_state=42,
            ),
        ),
    ]:
        start = time.perf_counter()
        model.fit(X, y)
        print(key, time.perf_counter() - start, flush=True)
        joblib.dump(model, WORK / f"{key}.joblib")
