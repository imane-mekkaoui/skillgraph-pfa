"""Prépare Resume.csv avant l'entraînement.

Nettoie le texte, retire le HTML, écarte les CV vides et les doublons,
relie chaque catégorie à un métier O*NET, extrait les compétences,
puis sépare un jeu d'évaluation qui ne sert pas à entraîner.
"""

from __future__ import annotations

import json
import logging
from pathlib import Path

import pandas as pd
from sklearn.model_selection import train_test_split

from nlp.pipeline import SkillExtractor, clean_text, extract_contact

ROOT = Path(__file__).resolve().parent.parent
RESUME_CSV = ROOT / "dataset_projetPFA" / "Resume.csv"
CATEGORIES_PATH = ROOT / "ml" / "resume_categories.json"
OCCUPATIONS_PATH = ROOT / "matching" / "occupation_profiles.json"
OUTPUT_DIR = ROOT / "cv_processing" / "output"
MIN_CHARS = 200

logger = logging.getLogger(__name__)


def load_categories(path: Path = CATEGORIES_PATH) -> dict:
    payload = json.loads(path.read_text(encoding="utf-8"))
    return payload["categories"]


def known_occupation_codes(path: Path = OCCUPATIONS_PATH) -> dict:
    occupations = json.loads(path.read_text(encoding="utf-8"))
    return {item["onet_soc_code"]: item["title"] for item in occupations}


def check_categories(categories: dict, codes: dict) -> None:
    missing = {
        name: item["onet_soc_code"]
        for name, item in categories.items()
        if item["onet_soc_code"] not in codes
    }
    if missing:
        raise ValueError(f"Codes O*NET absents du référentiel : {missing}")


def clean_resume_frame(frame: pd.DataFrame, min_chars: int = MIN_CHARS) -> tuple[pd.DataFrame, dict]:
    """Garde le texte brut, jamais le HTML."""
    work = frame.loc[:, ["ID", "Resume_str", "Category"]].copy()
    work["Resume_str"] = work["Resume_str"].fillna("").map(lambda text: clean_text(str(text), keep_newlines=True))
    short = int(work["Resume_str"].str.len().lt(min_chars).sum())
    work = work.loc[work["Resume_str"].str.len().ge(min_chars)]
    duplicates = int(work["Resume_str"].duplicated().sum())
    work = work.drop_duplicates("Resume_str", keep="first")
    stats = {
        "rows_read": int(len(frame)),
        "dropped_short": short,
        "dropped_duplicate": duplicates,
        "kept": int(len(work)),
    }
    return work.reset_index(drop=True), stats


def label_resumes(frame: pd.DataFrame, categories: dict) -> pd.DataFrame:
    unknown = sorted(set(frame["Category"]) - set(categories))
    if unknown:
        raise ValueError(f"Catégories sans métier O*NET : {unknown}")
    labeled = frame.copy()
    labeled["onet_soc_code"] = labeled["Category"].map(lambda name: categories[name]["onet_soc_code"])
    labeled["occupation_title"] = labeled["Category"].map(lambda name: categories[name]["title"])
    return labeled


def split_resumes(frame: pd.DataFrame, test_size: float = 0.2, seed: int = 42) -> tuple[pd.DataFrame, pd.DataFrame]:
    train, valid = train_test_split(
        frame,
        test_size=test_size,
        random_state=seed,
        stratify=frame["Category"],
    )
    return train.reset_index(drop=True), valid.reset_index(drop=True)


def _onet_skills(skills) -> list:
    found = {}
    for skill in skills:
        for element_id, name in zip(skill.onet_element_ids, skill.onet_names):
            found.setdefault(element_id, {"element_id": element_id, "name": name})
    return list(found.values())


def records_from_frame(frame: pd.DataFrame, extractor: SkillExtractor) -> list:
    records = []
    total = len(frame)
    for index, row in frame.iterrows():
        text = row["Resume_str"]
        skills = extractor.extract(text)
        contact = extract_contact(text)
        records.append(
            {
                "id": int(row["ID"]),
                "filename": f"resume_{int(row['ID'])}.txt",
                "category": row["Category"],
                "onet_soc_code": row["onet_soc_code"],
                "occupation_title": row["occupation_title"],
                "full_text": text,
                "email": contact["email"] or "",
                "phone": contact["phone"] or "",
                "skills": [skill.name for skill in skills],
                "onet_skills": _onet_skills(skills),
            }
        )
        done = len(records)
        if done == 1 or done % 200 == 0 or done == total:
            logger.info("Compétences extraites : %s / %s", done, total)
        del index
    return records


def write_split(records: list, path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(records, ensure_ascii=False), encoding="utf-8")


def prepare(csv_path: Path = RESUME_CSV) -> dict:
    categories = load_categories()
    codes = known_occupation_codes()
    check_categories(categories, codes)
    frame = pd.read_csv(csv_path, usecols=["ID", "Resume_str", "Category"])
    cleaned, stats = clean_resume_frame(frame)
    labeled = label_resumes(cleaned, categories)
    train, valid = split_resumes(labeled)
    extractor = SkillExtractor()
    logger.info("Extraction des compétences sur %s CV", len(labeled))
    train_records = records_from_frame(train, extractor)
    valid_records = records_from_frame(valid, extractor)
    write_split(train_records, OUTPUT_DIR / "resumes_train.json")
    write_split(valid_records, OUTPUT_DIR / "resumes_valid.json")
    summary = {
        **stats,
        "train": len(train_records),
        "valid": len(valid_records),
        "categories": {
            name: int((labeled["Category"] == name).sum()) for name in sorted(categories)
        },
        "train_file": str(OUTPUT_DIR / "resumes_train.json"),
        "valid_file": str(OUTPUT_DIR / "resumes_valid.json"),
    }
    summary_path = OUTPUT_DIR / "resumes_prepare_summary.json"
    summary_path.write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")
    logger.info("Préparation terminée : %s entraînement, %s évaluation", summary["train"], summary["valid"])
    return summary


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s - %(levelname)s - %(message)s")
    prepare()


if __name__ == "__main__":
    main()
