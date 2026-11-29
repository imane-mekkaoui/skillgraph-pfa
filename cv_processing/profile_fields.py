"""Champs de profil lisibles dans un CV.

L'âge, le sexe, la situation familiale, le véhicule et le permis ne sont
retenus que s'ils sont écrits explicitement. Un prénom ou un métier ne suffit pas.
"""

from __future__ import annotations

import re
from datetime import date


def detect_name(text: str) -> str:
    for raw in (text or "").splitlines():
        line = raw.strip()
        if not line or "@" in line or re.search(r"\d", line):
            continue
        if re.match(r"(?i)^(e-?mail|phone|tél|tel|linkedin|github|summary|profil|expérience|experience|formation|education|compétences|skills)\b", line):
            continue
        words = re.split(r"\s+", line)
        if not 2 <= len(words) <= 4:
            continue
        if all(re.fullmatch(r"[A-Za-zÀ-ÖØ-öø-ÿ'’\-]+", word) for word in words):
            if line.isupper():
                return " ".join(word.capitalize() for word in words)
            return line
    return ""


def detect_about(text: str) -> str:
    match = re.search(
        r"(?is)(?:summary|profil|profile|à propos|a propos|objective)\s*[:\n]+\s*(.+?)(?:\n\s*\n|\n(?:experience|expérience|education|formation|skills|compétences)\b)",
        text or "",
    )
    if not match:
        return ""
    about = re.sub(r"\s+", " ", match.group(1)).strip()
    return about[:400]


def _age_from_birth(day: int, month: int, year: int, today: date | None = None) -> str:
    today = today or date.today()
    try:
        born = date(year, month, day)
    except ValueError:
        return ""
    age = today.year - born.year - ((today.month, today.day) < (born.month, born.day))
    if 16 <= age <= 70:
        return str(age)
    return ""


def detect_personal(text: str, today: date | None = None) -> dict:
    """Retourne des chaînes vides quand le CV ne le dit pas."""
    source = text or ""
    age = ""
    birth = re.search(
        r"(?i)(?:date de naissance|né le|nee le|née le)\s*[:\-]?\s*(\d{1,2})[\/\-.](\d{1,2})[\/\-.](\d{4})",
        source,
    )
    if birth:
        age = _age_from_birth(int(birth.group(1)), int(birth.group(2)), int(birth.group(3)), today)
    if not age:
        years = re.search(r"(?i)(?:âge|age)\s*[:\-]?\s*(\d{2})\b", source)
        if years and 16 <= int(years.group(1)) <= 70:
            age = years.group(1)
    if not age:
        stated = re.search(r"(?i)(?<!\d)(\d{2})\s*ans\b(?!\s+d['’])", source)
        if stated and 16 <= int(stated.group(1)) <= 70:
            age = stated.group(1)

    sexe = ""
    sex_match = re.search(r"(?i)(?:sexe|genre)\s*[:\-]\s*(femme|féminin|feminin|homme|masculin)\b", source)
    if sex_match:
        word = sex_match.group(1).lower()
        sexe = "femme" if word.startswith("f") else "homme"

    situation = ""
    if re.search(r"(?i)\bcélibataire\b|\bcelibataire\b", source):
        situation = "célibataire"
    elif re.search(r"(?i)\bnon[- ]mariée?\b|\bnon[- ]mariee?\b", source):
        situation = "non marié(e)"
    elif re.search(r"(?i)\bmariée\b|\bmariee\b|\bmarié\b", source):
        situation = "marié(e)"

    motorise = "oui" if re.search(r"(?i)\bmotoris[ée]e?s?\b|\bvéhicul[ée]e?\b|\bvehiculee?\b", source) else ""
    permis = "oui" if re.search(r"(?i)\bpermis\s+(?:de\s+conduire|b)\b", source) else ""
    return {
        "age": age,
        "sexe": sexe,
        "situation_familiale": situation,
        "motorise": motorise,
        "permis": permis,
    }


def build_profile(cv: dict, photo: str = "") -> dict:
    text = cv.get("full_text") or ""
    personal = detect_personal(text)
    return {
        "name": detect_name(text),
        "email": cv.get("email") or "",
        "phone": cv.get("phone") or "",
        "about": detect_about(text),
        "skills": [skill for skill in (cv.get("skills") or []) if skill],
        "photo": photo or "",
        **personal,
    }


_MONTH = (
    r"janvier|février|fevrier|mars|avril|mai|juin|juillet|août|aout|"
    r"septembre|octobre|novembre|décembre|decembre"
)
_PERIOD = re.compile(
    rf"(?i)((?:{_MONTH})\s+\d{{4}}\s*[–\-]\s*(?:{_MONTH})\s+\d{{4}}|\d{{4}}\s*[–\-]\s*(?:\d{{4}}|{_MONTH})|\d{{4}})"
)


def _section(text: str, start: str, ends: tuple[str, ...]) -> str:
    lines = (text or "").splitlines()
    start_at = None
    for index, raw in enumerate(lines):
        if re.fullmatch(start, raw.strip(), re.IGNORECASE):
            start_at = index + 1
            break
    if start_at is None:
        return ""
    kept = []
    for raw in lines[start_at:]:
        if any(re.fullmatch(end, raw.strip(), re.IGNORECASE) for end in ends):
            break
        kept.append(raw)
    return "\n".join(kept)


def detect_headline(text: str) -> str:
    lines = [line.strip() for line in (text or "").splitlines() if line.strip()]
    for line in lines[1:6]:
        if "@" in line or re.search(r"(?i)linkedin|github|\+\d", line):
            break
        if re.fullmatch(r"(?i)profil|compétences|competences|expérience professionnelle|experience|formation", line):
            break
        return line
    return ""


def detect_phone(text: str) -> str:
    head = "\n".join((text or "").splitlines()[:12])
    match = re.search(r"\+\d{1,3}(?:[\s.\-]\d{1,4}){2,6}", head)
    if not match:
        return ""
    return re.sub(r"\s+", " ", match.group(0)).strip()


def detect_location(text: str) -> str:
    for line in (text or "").splitlines()[:8]:
        match = re.search(
            r"([A-ZÀ-Ý][\wÀ-ÿ'’\-]+(?:[ \t]+[A-ZÀ-Ý][\wÀ-ÿ'’\-]+)*),[ \t]*([A-ZÀ-Ý][\wÀ-ÿ'’\-]+)",
            line,
        )
        if match:
            return f"{match.group(1)}, {match.group(2)}"
    return ""


def _entries(section: str) -> list[dict]:
    found = []
    current = None
    for raw in section.splitlines():
        line = raw.strip()
        if not line or line.startswith(("•", "-", "·")):
            continue
        period = _PERIOD.search(line)
        if period:
            if current:
                found.append(current)
            current = {
                "title": line[: period.start()].strip(" –-"),
                "organization": "",
                "period": re.sub(r"\s*[–\-]\s*", " – ", period.group(1)),
            }
            continue
        if current and not current["organization"]:
            current["organization"] = line
    if current:
        found.append(current)
    return found


def detect_experiences(text: str) -> list[dict]:
    section = _section(
        text,
        r"expériences?\s+professionnelles?|experience(?:\s+professionnelle)?",
        (r"formation", r"education", r"projets?", r"compétences", r"competences"),
    )
    return _entries(section)


def detect_education(text: str) -> list[dict]:
    section = _section(text, r"formation|education", (r"projets?", r"compétences", r"competences", r"langues"))
    return [
        {"title": item["title"], "organization": item["organization"], "period": item["period"]}
        for item in _entries(section)
    ]
