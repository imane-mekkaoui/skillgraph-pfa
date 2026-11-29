"""Ajoute les annonces publiques Remotive au fichier déjà collecté.

Apify est limité par le plan gratuit. Remotive publie une API ouverte.
Le fichier complet est ensuite recoupé en entraînement et test.
"""

from __future__ import annotations

import json
import sys
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from api.offer_facts import offer_facts
from scraping.collect_apify import OUTPUT, dedupe, split_train_test

REMOTIVE = "https://remotive.com/api/remote-jobs"


def _get(url: str) -> dict:
    request = urllib.request.Request(url, headers={"User-Agent": "SkillGraph/1.0"})
    with urllib.request.urlopen(request, timeout=40) as response:
        return json.loads(response.read().decode("utf-8"))


def _offer(title: str, company: str, location: str, url: str, description: str, platform: str, posted: str, job_type: str, remote, keyword: str) -> dict:
    offer = {
        "title": title or "",
        "company": company or "",
        "location": location or "",
        "url": url or "",
        "description": description or "",
        "platform": platform,
        "salary": "",
        "posted_date": posted or "",
        "job_type": job_type or "",
        "remote": remote if isinstance(remote, bool) else None,
        "keyword": keyword or title or "",
        "country": "",
        "source": platform.lower(),
    }
    offer.update(offer_facts(offer))
    offer["id"] = (url or f"{title}-{company}-{location}").lower()[:180]
    return offer


def remotive_offers() -> list[dict]:
    payload = _get(REMOTIVE)
    offers = []
    for item in payload.get("jobs") or []:
        offers.append(
            _offer(
                item.get("title"),
                item.get("company_name"),
                item.get("candidate_required_location"),
                item.get("url"),
                item.get("description"),
                "Remotive",
                item.get("publication_date") or "",
                item.get("job_type") or "",
                True,
                item.get("category") or "",
            )
        )
    return offers


def main() -> None:
    current = json.loads((OUTPUT / "jobs_all.json").read_text(encoding="utf-8"))
    current = [item for item in current if "arbeitnow" not in f"{item.get('platform')} {item.get('source')} {item.get('url')}".lower()]
    added = remotive_offers()
    print(f"déjà enregistrées: {len(current)} | nouvelles brutes: {len(added)}", flush=True)
    unique = dedupe(current + [item for item in added if item.get("title") and item.get("url")])
    train, test = split_train_test(unique)
    OUTPUT.mkdir(parents=True, exist_ok=True)
    (OUTPUT / "jobs_all.json").write_text(json.dumps(unique, ensure_ascii=False, indent=2), encoding="utf-8")
    (OUTPUT / "jobs_train.json").write_text(json.dumps(train, ensure_ascii=False, indent=2), encoding="utf-8")
    (OUTPUT / "jobs_test.json").write_text(json.dumps(test, ensure_ascii=False, indent=2), encoding="utf-8")
    summary_path = OUTPUT / "collection_summary.json"
    summary = json.loads(summary_path.read_text(encoding="utf-8")) if summary_path.exists() else {}
    summary.update(
        {
            "updated_at": datetime.now(timezone.utc).isoformat(),
            "apify_note": "Limite du plan gratuit atteinte après la recherche data engineer à Casablanca.",
            "total": len(unique),
            "train": len(train),
            "test": len(test),
            "platforms_added": ["Remotive"],
        }
    )
    summary_path.write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps({"total": len(unique), "train": len(train), "test": len(test)}, ensure_ascii=False), flush=True)


if __name__ == "__main__":
    main()
