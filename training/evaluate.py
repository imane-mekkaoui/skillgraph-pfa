"""Métrique du matching : part des CV de validation dont le top 5 contient la bonne famille."""

from __future__ import annotations


def evaluate_pairs(top5_hit_rate: float | None) -> dict:
    rate = float(top5_hit_rate or 0)
    return {
        "metric": "top5_same_occupation_family",
        "value": round(rate, 4),
        "reading": "Proportion de CV dont une offre de la même famille de métiers est dans le top 5.",
    }
