"""Le modèle supervisé s'entraîne sur tous les CV annotés."""

from ml.matching_engine import GOLD_OCCUPATIONS, MatchingEngine


def _scored(gold: str) -> list:
    rows = []
    for index in range(6):
        code = gold if index == 0 else f"autre-{index}"
        rows.append(
            {
                "onet_soc_code": code,
                "title": code,
                "features": [0.9, 0.8, 0.7, 4, 1, 0.6] if index == 0 else [0.0, 0.05, 0.1, 0, 8, 0.0],
            }
        )
    return rows


def test_entrainement_sur_tous_les_cv_annotes():
    engine = MatchingEngine.__new__(MatchingEngine)
    cv_scores = {f"cv_test_{key}.txt": _scored(code) for key, code in GOLD_OCCUPATIONS.items()}
    stats = engine.fit_supervised_all(cv_scores)
    assert stats["n_profiles"] == len(GOLD_OCCUPATIONS)
    assert stats["n_positive"] == len(GOLD_OCCUPATIONS)
    assert stats["n_rows"] == len(GOLD_OCCUPATIONS) * 6
    scored = _scored(GOLD_OCCUPATIONS["accountant"])
    assert engine.apply_loaded_model(scored) == "random_forest"
    assert scored[0]["random_forest"] > scored[1]["random_forest"]
