"""Entraîne le matching CV ↔ offre hors du serveur.

Les CV annotés portent un métier (`occupation_title`). Une offre est une correspondance
forte seulement si son titre reprend ce métier. Le serveur charge ensuite le fichier,
il ne réentraîne pas pendant une requête.

    python -m training.train_matching
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from training.evaluate import evaluate_pairs
from training.preprocess import correspondence_label

MODEL_DIR = ROOT / "models" / "cv_job_matching_model"
JOBS_PATH = ROOT / "scraping" / "output" / "jobs_ready.json"
TRAIN_PATH = ROOT / "cv_processing" / "output" / "resumes_train.json"
VALID_PATH = ROOT / "cv_processing" / "output" / "resumes_valid.json"


def main() -> None:
    from ml.matching_engine import train_scraped_jobs

    summary = train_scraped_jobs(JOBS_PATH, TRAIN_PATH, VALID_PATH)
    MODEL_DIR.mkdir(parents=True, exist_ok=True)
    metadata = {
        "task": "cv_job_match",
        "features": ["jaccard", "tfidf", "semantic", "shared_skills", "missing_skills", "title_overlap"],
        "label": "la famille de métiers de l'offre est celle annotée sur le CV",
        "positive_rule": "train_scraped_jobs",
        "example": correspondence_label("Data Scientists", "Senior Data Scientist"),
        "training_summary": summary,
        "validation": evaluate_pairs(summary.get("validation_top5_same_category")),
    }
    (MODEL_DIR / "metadata.json").write_text(json.dumps(metadata, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(metadata["validation"], ensure_ascii=False))


if __name__ == "__main__":
    main()
