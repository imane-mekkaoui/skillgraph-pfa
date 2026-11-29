"""Préparation commune à l'entraînement et au score CV ↔ offre.

Les fichiers d'origine ne sont pas modifiés. Le score ne dépend pas du mode ni du contrat.
"""

from __future__ import annotations

import re


def clean_text(value: str) -> str:
    return re.sub(r"\s+", " ", (value or "").strip())


def title_tokens(value: str) -> set[str]:
    return {token for token in re.findall(r"[a-z0-9]{4,}", clean_text(value).lower())}


def correspondence_label(occupation_title: str, job_title: str) -> int:
    """1 si le titre de l'offre reprend le métier du CV, sinon 0."""
    occupation = title_tokens(occupation_title)
    offer = title_tokens(job_title)
    if not occupation or not offer:
        return 0
    return int(len(occupation & offer) >= 1 and len(occupation & offer) / len(occupation) >= 0.5)
