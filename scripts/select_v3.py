"""Figer le candidat avant évaluation. Aucune lecture des benchmarks."""

import json

import joblib
import pandas as pd

from scripts.train_v3 import MODEL, OUT


def main():
    rel = json.loads((OUT / "relative.json").read_text())
    base = pd.read_csv(OUT / "comparison.csv").iloc[0]
    cfg = json.loads((OUT / "config.json").read_text())
    if (rel["r10"], rel["mrr"]) > (base.r10, base.mrr):
        bundle = joblib.load(OUT / "relative.joblib")
        cfg.update(
            name="relative",
            cap=bundle["cap"],
            weights=bundle["weights"],
            alpha=bundle["alpha"],
        )
    else:
        bundle = joblib.load(OUT / "baseline_bundle.joblib")
    joblib.dump(bundle, MODEL / "v3.joblib", compress=3)
    assert joblib.load(MODEL / "v3.joblib")["name"] == "v3_" + cfg["name"]
    (OUT / "config.json").write_text(json.dumps(cfg, indent=2))
    print(cfg)


if __name__ == "__main__":
    main()
