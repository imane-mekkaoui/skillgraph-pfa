"""Collecte d'annonces via l'acteur Apify agentX/all-jobs-scraper.

Aucun proxy résidentiel. Le jeton reste dans .env et n'est pas affiché.
Les annonces sont dédoublonnées par URL, puis séparées en entraînement et test.
"""

from __future__ import annotations

import html
import json
import os
import random
import re
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

from apify_client import ApifyClient
from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from api.offer_facts import offer_facts
OUTPUT = Path(__file__).resolve().parent / "output"
ACTOR = "agentX/all-jobs-scraper"
PLATFORMS = [
    "LinkedIn",
    "Indeed",
    "HelloWork",
    "Bayt.com",
]
SEARCHES = [
    {"keyword": "data scientist", "country": "Morocco", "location": "Casablanca"},
    {"keyword": "data analyst", "country": "Morocco", "location": "Casablanca"},
    {"keyword": "développeur", "country": "Morocco", "location": "Casablanca"},
    {"keyword": "data scientist", "country": "France", "location": "Paris"},
    {"keyword": "data analyst", "country": "France", "location": "Paris"},
    {"keyword": "développeur", "country": "France", "location": "Paris"},
]
EXTRA_KEYWORDS = [
    "data engineer",
    "développeur fullstack",
    "comptable",
    "infirmier",
    "commercial",
    "ressources humaines",
    "marketing",
    "ingénieur",
    "graphiste",
    "consultant",
]
EXTRA_SEARCHES = [
    {"keyword": keyword, "country": country, "location": location}
    for keyword in EXTRA_KEYWORDS
    for country, location in (("Morocco", "Casablanca"), ("France", "Paris"))
]


def _text(value) -> str:
    if value is None:
        return ""
    if isinstance(value, list):
        return " ".join(_text(item) for item in value)
    if isinstance(value, dict):
        return " ".join(_text(item) for item in value.values())
    return str(value).strip()


def _first(item: dict, names: tuple[str, ...]) -> str:
    for name in names:
        if item.get(name) not in (None, "", []):
            return _text(item.get(name))
    return ""


def _salary(item: dict) -> str:
    salary = item.get("salary") or item.get("salary_text") or item.get("salaryText")
    if isinstance(salary, dict):
        return _text(salary.get("text") or salary.get("raw") or salary)
    text = _text(salary)
    if text:
        return text
    minimum = item.get("salary_minimum")
    maximum = item.get("salary_maximum")
    if minimum in (None, "") and maximum in (None, ""):
        return ""
    currency = _text(item.get("salary_currency"))
    period = _text(item.get("salary_period"))
    return " ".join(part for part in (f"{minimum or ''}-{maximum or ''}".strip("-"), currency, period) if part)


def normalize(item: dict, keyword: str, country: str) -> dict:
    if hasattr(item, "model_dump"):
        item = item.model_dump(by_alias=True)
    title = _first(item, ("title", "job_title", "jobTitle", "position"))
    company = _first(item, ("company", "company_name", "companyName", "employer"))
    location = _first(item, ("location", "job_location", "jobLocation", "city"))
    url = _first(item, ("url", "job_url", "jobUrl", "link", "apply_url", "applyUrl", "official_url", "platform_url"))
    description = _first(item, ("description", "job_description", "jobDescription", "snippet", "text"))
    platform = _first(item, ("platform", "source", "site", "job_board"))
    posted = item.get("posted_date") or item.get("postedDate") or item.get("date") or item.get("published_at")
    work_mode = _first(item, ("work_mode", "workMode"))
    job_type = _first(item, ("job_type", "jobType", "employment_type", "contract_type"))
    if work_mode and work_mode.lower() not in job_type.lower():
        job_type = f"{job_type} {work_mode}".strip()
    offer = {
        "title": title,
        "company": company,
        "location": location,
        "url": url,
        "description": description,
        "platform": platform,
        "salary": _salary(item),
        "posted_date": _text(posted),
        "job_type": job_type,
        "remote": item.get("is_remote") if isinstance(item.get("is_remote"), bool) else item.get("remote") if isinstance(item.get("remote"), bool) else None,
        "keyword": keyword,
        "country": country,
        "source": "apify",
    }
    offer.update(offer_facts(offer))
    offer["id"] = re.sub(r"\W+", "-", (url or f"{title}-{company}-{location}").lower()).strip("-")[:180]
    return offer


def usable(offer: dict) -> bool:
    return bool(offer.get("title") and (offer.get("url") or offer.get("company")))


def dedupe(offers: list[dict]) -> list[dict]:
    seen = set()
    kept = []
    for offer in offers:
        url = (offer.get("url") or "").strip().lower().split("?")[0]
        key = url or "|".join(
            [
                (offer.get("title") or "").lower(),
                (offer.get("company") or "").lower(),
                (offer.get("location") or "").lower(),
            ]
        )
        if key in seen:
            continue
        seen.add(key)
        kept.append(offer)
    return kept


def split_train_test(offers: list[dict], train_ratio: float = 0.8, seed: int = 42) -> tuple[list[dict], list[dict]]:
    ordered = list(offers)
    random.Random(seed).shuffle(ordered)
    cut = int(len(ordered) * train_ratio)
    if len(ordered) > 1:
        cut = min(max(cut, 1), len(ordered) - 1)
    return ordered[:cut], ordered[cut:]


FILL_SEARCHES = [
    {"keyword": "développeur", "country": "France", "location": "Paris"},
    {"keyword": "commercial", "country": "France", "location": "Paris"},
    {"keyword": "comptable", "country": "France", "location": "Paris"},
    {"keyword": "infirmier", "country": "France", "location": "Paris"},
    {"keyword": "marketing", "country": "France", "location": "Paris"},
    {"keyword": "ingénieur", "country": "France", "location": "Paris"},
    {"keyword": "data", "country": "France", "location": "Paris"},
    {"keyword": "développeur", "country": "Morocco", "location": "Casablanca"},
    {"keyword": "commercial", "country": "Morocco", "location": "Casablanca"},
    {"keyword": "comptable", "country": "Morocco", "location": "Casablanca"},
]


TAG_RE = re.compile(r"<[^>]+>")
BOILERPLATE_RE = re.compile(r"^\s*(show more|show less|job industries:.*|applicant display:.*)\s*$", re.IGNORECASE | re.MULTILINE)
MIN_DESCRIPTION = 40


def clean_description(value: str) -> str:
    text = html.unescape(TAG_RE.sub(" ", value or ""))
    text = BOILERPLATE_RE.sub("", text)
    text = re.sub(r"[ \t\r\f\v]+", " ", text)
    text = re.sub(r"\n\s*\n+", "\n\n", text)
    return text.strip()


def preprocess(offers: list[dict]) -> tuple[list[dict], dict]:
    """Nettoie les annonces avant le découpage : texte, champs vides, descriptions trop courtes."""
    kept: list[dict] = []
    dropped = {"sans_titre": 0, "sans_url": 0, "description_trop_courte": 0}
    cleaned_descriptions = 0
    for offer in offers:
        item = dict(offer)
        for key in ("title", "company", "location", "url", "platform"):
            item[key] = re.sub(r"\s+", " ", html.unescape(str(item.get(key) or ""))).strip()
        original = item.get("description") or ""
        item["description"] = clean_description(original)
        if item["description"] != original:
            cleaned_descriptions += 1
        if not item["title"]:
            dropped["sans_titre"] += 1
            continue
        if not item["url"]:
            dropped["sans_url"] += 1
            continue
        if len(item["description"]) < MIN_DESCRIPTION:
            dropped["description_trop_courte"] += 1
            continue
        kept.append(item)
    report = {
        "avant": len(offers),
        "apres": len(kept),
        "retires": dropped,
        "descriptions_nettoyees": cleaned_descriptions,
        "sans_entreprise": sum(1 for item in kept if not item["company"]),
        "sans_date": sum(1 for item in kept if not item.get("published")),
    }
    return kept, report


def _without_arbeitnow(offers: list[dict]) -> list[dict]:
    return [
        offer
        for offer in offers
        if "arbeitnow" not in f"{offer.get('platform')} {offer.get('source')} {offer.get('url')}".lower()
    ]


def platform_counts(offers: list[dict]) -> dict[str, int]:
    counts = {name: 0 for name in PLATFORMS}
    for offer in offers:
        name = offer.get("platform") or ""
        if name in counts:
            counts[name] += 1
    return counts


def _write_split(offers: list[dict], searches: list[dict], max_results: int) -> list[dict]:
    cleaned, report = preprocess(_without_arbeitnow(offers))
    unique = dedupe(cleaned)
    report["apres_dedoublonnage"] = len(unique)
    train, test = split_train_test(unique)
    (OUTPUT / "jobs_all.json").write_text(json.dumps(unique, ensure_ascii=False, indent=2), encoding="utf-8")
    (OUTPUT / "jobs_train.json").write_text(json.dumps(train, ensure_ascii=False, indent=2), encoding="utf-8")
    (OUTPUT / "jobs_test.json").write_text(json.dumps(test, ensure_ascii=False, indent=2), encoding="utf-8")
    summary = {
        "collected_at": datetime.now(timezone.utc).isoformat(),
        "actor": ACTOR,
        "platforms": PLATFORMS,
        "target_per_platform": max_results,
        "per_platform": platform_counts(unique),
        "searches": searches,
        "total": len(unique),
        "train": len(train),
        "test": len(test),
        "preprocessing": report,
        "split": "prétraitement puis 80/20 aléatoire, graine 42",
        "excluded": "Arbeitnow",
    }
    (OUTPUT / "collection_summary.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")
    print(
        f"annonces gardées: {len(unique)} | entraînement {len(train)} | test {len(test)} | {json.dumps(summary['per_platform'], ensure_ascii=False)}",
        flush=True,
    )
    return unique


def collect(
    searches: list[dict] | None = None,
    max_results: int = 300,
    force: bool = False,
) -> list[dict]:
    load_dotenv(ROOT / ".env")
    token = os.environ.get("APIFY_API_TOKEN")
    if not token:
        raise SystemExit("APIFY_API_TOKEN absente")
    client = ApifyClient(token)
    OUTPUT.mkdir(parents=True, exist_ok=True)
    existing_path = OUTPUT / "jobs_all.json"
    offers: list[dict] = json.loads(existing_path.read_text(encoding="utf-8")) if existing_path.exists() else []
    print(f"annonces déjà enregistrées: {len(offers)}", flush=True)
    for search in searches or SEARCHES:
        counts = platform_counts(dedupe(_without_arbeitnow(offers)))
        # force=True : on relance même si le catalogue est déjà plein (démarrage de l'app).
        missing = list(PLATFORMS) if force else [name for name in PLATFORMS if counts.get(name, 0) < max_results]
        if not missing:
            print("chaque site a atteint 300 annonces", flush=True)
            break
        payload = {
            "keyword": search["keyword"],
            "country": search["country"],
            "location": search.get("location") or "",
            "max_results": max_results,
            "platforms": missing,
            "job_type": "all",
        }
        print(f"recherche: {payload['keyword']} | {payload['country']} | {payload['location']}", flush=True)
        run = client.actor(ACTOR).call(
            run_input=payload,
            run_timeout=timedelta(minutes=45),
            wait_duration=timedelta(minutes=50),
        )
        status = getattr(run.status, "value", run.status) if run else "ABSENT"
        dataset_id = run.default_dataset_id if run else ""
        message = getattr(run, "status_message", "") or getattr(run, "statusMessage", "")
        print(f"statut: {status} | dataset: {dataset_id} | {message}", flush=True)
        if not run or str(status).upper() not in {"SUCCEEDED", "TIMED-OUT", "TIMED_OUT"}:
            continue
        rows = list(client.dataset(dataset_id).iterate_items())
        print(f"lignes brutes: {len(rows)}", flush=True)
        if not rows:
            print("arrêt: le site n'a rien renvoyé, souvent parce que la limite du plan Apify est atteinte", flush=True)
            break
        if rows:
            sample = rows[0].model_dump(by_alias=True) if hasattr(rows[0], "model_dump") else rows[0]
            (OUTPUT / "sample_item_keys.json").write_text(
                json.dumps(sorted(sample.keys()), ensure_ascii=False, indent=2),
                encoding="utf-8",
            )
        for row in rows:
            offer = normalize(row, search["keyword"], search["country"])
            if usable(offer):
                offers.append(offer)
        offers = _write_split(offers, searches or SEARCHES, max_results)
    return _write_split(offers, searches or SEARCHES, max_results)


def refresh_on_startup(max_results: int = 50) -> list[dict]:
    """Relance les recherches principales Apify et fusionne avec le catalogue existant.

    Prévu pour le démarrage de l'API : volume limité pour limiter le temps et les crédits.
    """
    print(
        f"Catalogue Apify : mise à jour au démarrage ({len(SEARCHES)} recherches, max {max_results}/site)…",
        flush=True,
    )
    return collect(SEARCHES, max_results=max_results, force=True)


if __name__ == "__main__":
    collect(FILL_SEARCHES, max_results=300)
