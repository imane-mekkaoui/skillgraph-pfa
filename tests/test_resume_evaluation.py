import numpy as np
import pandas as pd

from scripts import evaluate_resumes as evaluation


def test_one_reference_per_cv():
    scores = evaluation.metrics([1, 5, 10, 11], [1, .5, .25, 0])
    assert scores["hits_at_10"] == 3
    assert scores["precision_at_5"] == .1
    assert scores["precision_at_10"] == .075
    assert scores["recall_at_10"] == .75
    assert scores["ndcg_at_10"] == .4375
    assert np.isclose(scores["mrr"], (1 + 1/5 + 1/10 + 1/11) / 4)


def test_clean_split_is_stratified_and_disjoint(monkeypatch):
    data = pd.DataFrame([
        {"ID": i, "Category": "HR" if i < 10 else "CHEF",
         "Resume_str": f"Profile {i} " + "work experience " * 20}
        for i in range(20)
    ])
    duplicate = data.iloc[[0]].assign(ID=30)
    monkeypatch.setattr(evaluation.pd, "read_csv", lambda *a, **kw: pd.concat([data, duplicate]))
    frame, split, stats = evaluation.dataset()
    assert stats["dropped_duplicate"] == 1
    assert split == 16
    assert frame.iloc[split:].Category.value_counts().to_dict() == {"HR": 2, "CHEF": 2}
    assert frame.Resume_str.is_unique
