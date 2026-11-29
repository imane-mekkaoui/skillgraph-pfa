"""Tests des métriques de classement (cahier / prompt §8)."""

from ml.matching_engine import mean_reciprocal_rank, ndcg_at_k, precision_at_k, recall_at_k


def test_precision_at_k():
    ranked = ["a", "b", "c", "d", "e"]
    assert precision_at_k(ranked, ["a"], k=5) == 0.2
    assert precision_at_k(ranked, ["z"], k=5) == 0.0
    assert precision_at_k(ranked, [], k=5) == 0.0


def test_recall_at_k():
    ranked = ["a", "b", "c"]
    assert recall_at_k(ranked, ["a"], k=10) == 1.0
    assert recall_at_k(["x", "y"], ["a"], k=10) == 0.0
    assert recall_at_k(ranked, ["a", "z"], k=3) == 0.5


def test_mrr():
    ranked = ["x", "gold", "y"]
    assert mean_reciprocal_rank(ranked, ["gold"]) == 0.5
    assert mean_reciprocal_rank(ranked, ["absent"]) == 0.0


def test_ndcg_perfect_first():
    ranked = ["gold", "other"]
    relevance = {"gold": 3.0, "other": 0.0}
    assert ndcg_at_k(ranked, relevance, k=10) == 1.0


def test_ndcg_empty_relevance():
    assert ndcg_at_k(["a"], {}, k=10) == 0.0
