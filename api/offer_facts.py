"""Lecture de la date, du mode et du contrat déjà présents sur une annonce."""

from __future__ import annotations

import re


def offer_facts(job: dict) -> dict:
    published = str(job.get("published") or "") or _published(job.get("posted_date") or job.get("publication_date") or "")
    if job.get("workplace") or job.get("contract"):
        return {
            "published": published,
            "workplace": str(job.get("workplace") or ""),
            "contract": str(job.get("contract") or ""),
        }
    blob = " ".join(
        [
            str(job.get("title") or ""),
            str(job.get("location") or ""),
            str(job.get("description") or ""),
            str(job.get("text") or ""),
            str(job.get("job_type") or ""),
        ]
    )
    lowered = blob.lower()
    remote_flag = job.get("remote")
    if re.search(r"hybrid|hybride", lowered):
        workplace = "Hybride"
    elif remote_flag is True or re.search(
        r"remote|télétravail|teletravail|home[\s-]?office|à distance|a distance|work from home|\bwfh\b|anywhere|full[\s-]?remote",
        lowered,
    ):
        workplace = "Télétravail"
    elif remote_flag is False or re.search(r"sur site|on-?site|présentiel|presentiel|in[- ]office", lowered):
        workplace = "Sur site"
    else:
        workplace = ""
    contract = ""
    for pattern, label in (
        (r"\bstage\b|\bintern(?:ship)?\b|\bstagiaire\b", "Stage"),
        (r"\balternance\b|\bapprentissage\b|\bapprenti\b", "Alternance"),
        (r"freelance|contractor", "Freelance"),
        (r"\bcdd\b|fixed[- ]term", "CDD"),
        (r"\bcdi\b|\bpermanent\b", "CDI"),
        (r"part[- ]time|temps partiel", "Temps partiel"),
        (r"full[- ]time|temps plein|full_time", "Temps plein"),
    ):
        if re.search(pattern, lowered):
            contract = label
            break
    return {"published": published, "workplace": workplace, "contract": contract}


def published_on(value: str):
    from datetime import date

    match = re.fullmatch(r"(\d{2})/(\d{2})/(\d{4})", str(value or "").strip())
    if not match:
        return None
    try:
        return date(int(match.group(3)), int(match.group(2)), int(match.group(1)))
    except ValueError:
        return None


def _published(value) -> str:
    raw = str(value or "").strip()
    if not raw:
        return ""
    if raw.isdigit():
        from datetime import datetime, timezone

        try:
            return datetime.fromtimestamp(int(raw), timezone.utc).strftime("%d/%m/%Y")
        except (OverflowError, OSError, ValueError):
            return ""
    match = re.match(r"(\d{4})-(\d{2})-(\d{2})", raw)
    if match:
        return f"{match.group(3)}/{match.group(2)}/{match.group(1)}"
    return ""
