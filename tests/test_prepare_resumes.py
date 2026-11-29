"""Le CSV de CV est nettoyé et étiqueté avant l'entraînement."""

import pandas as pd

from cv_processing.prepare_resumes import (
    check_categories,
    clean_resume_frame,
    known_occupation_codes,
    label_resumes,
    load_categories,
    split_resumes,
)


def test_toutes_les_categories_ont_un_metier_present():
    categories = load_categories()
    assert len(categories) == 24
    check_categories(categories, known_occupation_codes())


def test_texte_court_et_doublon_sont_ecartes():
    frame = pd.DataFrame(
        [
            {"ID": 1, "Resume_str": "a" * 250, "Category": "HR", "Resume_html": "<div>"},
            {"ID": 2, "Resume_str": "a" * 250, "Category": "HR", "Resume_html": "<div>"},
            {"ID": 3, "Resume_str": "court", "Category": "HR", "Resume_html": "<div>"},
            {"ID": 4, "Resume_str": "b" * 250, "Category": "TEACHER", "Resume_html": "<div>"},
        ]
    )
    cleaned, stats = clean_resume_frame(frame)
    assert stats["dropped_short"] == 1
    assert stats["dropped_duplicate"] == 1
    assert stats["kept"] == 2
    assert "Resume_html" not in cleaned.columns


def test_separation_garde_toutes_les_categories():
    categories = load_categories()
    rows = []
    for index, name in enumerate(categories):
        for copy in range(5):
            rows.append({"ID": index * 10 + copy, "Resume_str": f"{name}-{copy}-" + ("x" * 220), "Category": name})
    labeled = label_resumes(pd.DataFrame(rows), categories)
    train, valid = split_resumes(labeled)
    assert set(train["Category"]) == set(categories)
    assert set(valid["Category"]) == set(categories)
    assert len(train) + len(valid) == len(labeled)
