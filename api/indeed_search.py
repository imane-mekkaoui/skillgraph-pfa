"""Recherche Indeed à partir d'un lien de recherche (ex. https://ma.indeed.com/jobs?q=data+scientist&l=Casablanca).

Indeed refuse la lecture directe : la recherche passe par l'acteur Apify déjà utilisé par le collecteur
(scraping/collect_apify.py), limité à la plateforme Indeed et à un petit nombre d'annonces.
Attention : les conditions d'utilisation d'Indeed interdisent le scraping, y compris via un service tiers.
Les annonces ne sont pas ajoutées au catalogue : elles restent dans la session de l'utilisateur.
"""

from __future__ import annotations

import os
import sys
from datetime import timedelta
from pathlib import Path
from urllib.parse import parse_qs, urlparse

from dotenv import load_dotenv

from api.offer_import import OfferImportError

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

ACTOR = "agentX/all-jobs-scraper"
MAX_RESULTS = 20
COUNTRIES = {"ma": "Morocco", "fr": "France"}


def is_indeed(url: str) -> bool:
    host = (urlparse(url).hostname or "").lower()
    return host == "indeed.com" or host.endswith(".indeed.com")


def search_params(url: str) -> dict:
    """Mot-clé, lieu et pays, lus dans le lien Indeed."""
    parsed = urlparse(url)
    query = parse_qs(parsed.query)
    keyword = (query.get("q") or [""])[0].strip()
    location = (query.get("l") or [""])[0].strip()
    prefix = (parsed.hostname or "").split(".")[0]
    country = COUNTRIES.get(prefix, "")
    if not keyword:
        raise OfferImportError(
            "Colle un lien de recherche Indeed avec un mot-clé, par exemple "
            "https://ma.indeed.com/jobs?q=data+scientist&l=Casablanca."
        )
    if not country:
        raise OfferImportError("Ce pays Indeed n'est pas encore pris en charge (Maroc et France uniquement).")
    return {"keyword": keyword, "location": location, "country": country}


def indeed_pages(url: str, limit: int = MAX_RESULTS) -> list[dict]:
    """Annonces Indeed pour la recherche du lien, au même format que les pages lues sur un site."""
    from apify_client import ApifyClient

    from scraping.collect_apify import dedupe, normalize, usable

    load_dotenv(ROOT / ".env")
    token = os.environ.get("APIFY_API_TOKEN", "").strip()
    if not token:
        raise OfferImportError("La recherche Indeed n'est pas configurée (APIFY_API_TOKEN absent du fichier .env).")
    params = search_params(url)
    payload = {
        "keyword": params["keyword"],
        "country": params["country"],
        "location": params["location"],
        "max_results": min(limit, MAX_RESULTS),
        "platforms": ["Indeed"],
        "job_type": "all",
    }
    client = ApifyClient(token)
    try:
        run = client.actor(ACTOR).call(
            run_input=payload,
            run_timeout=timedelta(minutes=5),
            wait_duration=timedelta(minutes=5),
        )
    except Exception as exc:
        raise OfferImportError(f"La recherche Indeed a échoué côté Apify : {type(exc).__name__}.") from exc
    status = str(getattr(run.status, "value", run.status) if run else "ABSENT").upper()
    if not run or status not in {"SUCCEEDED", "TIMED-OUT", "TIMED_OUT"}:
        raise OfferImportError("La recherche Indeed n'a pas abouti (statut Apify : " + status + ").")

    rows = list(client.dataset(run.default_dataset_id).iterate_items())
    offers = [normalize(row, params["keyword"], params["country"]) for row in rows]
    offers = dedupe([offer for offer in offers if usable(offer)])
    if not offers:
        raise OfferImportError(
            "Indeed n'a renvoyé aucune annonce pour cette recherche (la limite du plan Apify est peut-être atteinte)."
        )
    return [
        {
            "title": offer["title"],
            "company": offer["company"],
            "location": offer["location"],
            "url": offer["url"],
            "description": offer["description"],
            "posted_date": offer.get("posted_date", ""),
            "job_type": offer.get("job_type", ""),
            "remote": offer.get("remote"),
            "salary": offer.get("salary", ""),
        }
        for offer in offers[:limit]
    ]
