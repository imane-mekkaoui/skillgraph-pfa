"""Sites lus par un acteur Apify, au lieu de la lecture directe.

Liste fixe, ajoutée à la main : si le domaine d'un lien figure ici, l'acteur associé est utilisé.
Sinon l'application fait la lecture directe, puis le navigateur, puis Firecrawl.
Ajouter un site = une entrée dans SITES, avec sa fonction de lecture qui renvoie des annonces au format
des autres pages (titre, entreprise, lieu, url, description...).
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Callable
from urllib.parse import urlparse


@dataclass(frozen=True)
class ApifySite:
    domain: str
    label: str  # méthode affichée à l'utilisateur, ex. « Apify (recherche Indeed) »
    read: Callable[[str, int], list[dict]]


def _read_indeed(url: str, limit: int) -> list[dict]:
    # Appel par le module (et non par une référence figée) : les tests et le rechargement restent simples.
    from api import indeed_search

    return indeed_search.indeed_pages(url, limit)


SITES: tuple[ApifySite, ...] = (ApifySite("indeed.com", "Apify (recherche Indeed)", _read_indeed),)


def apify_site_for(url: str) -> ApifySite | None:
    """Le site Apify associé au lien, ou None si le domaine n'est pas dans la liste."""
    host = (urlparse(url).hostname or "").lower()
    for site in SITES:
        if host == site.domain or host.endswith("." + site.domain):
            return site
    return None
