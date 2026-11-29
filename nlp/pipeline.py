"""
Pipeline NLP SkillGraph : nettoyage, extraction et normalisation des compétences.

Aligne les textes de CV et d'offres sur le référentiel O*NET (cahier des charges §3.4).
"""

from __future__ import annotations

import json
import logging
import re
import unicodedata
from dataclasses import asdict, dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Dict, List, Optional, Sequence, Tuple

import pandas as pd

from nlp.offer_conditions import extract_offer_conditions

ROOT = Path(__file__).resolve().parent.parent
ALIASES_PATH = Path(__file__).resolve().parent / "skill_aliases.json"
CONTENT_MODEL_PATH = ROOT / "dataset_projetPFA_cleaned" / "content_model_reference.csv"
OCCUPATION_PATH = ROOT / "dataset_projetPFA_cleaned" / "occupation_data.csv"
OUTPUT_DIR = Path("cv_processing/output")
LOG_DIR = Path("cv_processing/logs")

GENERIC_ONET_TOKENS = {
    "science",
    "writing",
    "speaking",
    "monitoring",
    "installation",
    "repairing",
    "design",
    "administrative",
    "mechanical",
    "arts",
    "languages",
    "humanities",
    "communications",
    "education",
    "training",
    "english",
}
GENERIC_OCCUPATION_TOKENS = {
    "manager",
    "managers",
    "assistant",
    "assistants",
    "worker",
    "workers",
    "clerk",
    "clerks",
    "specialist",
    "specialists",
    "director",
    "directors",
    "supervisor",
    "supervisors",
    "technician",
    "technicians",
    "intern",
    "coordinator",
    "representative",
    "analyst",
    "analysts",
    "engineer",
    "engineers",
    "teacher",
    "teachers",
    "models",
    "model",
    "actors",
    "dancers",
    "hosts",
    "cooks",
    "helpers",
    "aides",
    "writers",
    "editors",
}

TOKEN_RE = re.compile(r"[a-z0-9+#]+(?:[.\-/][a-z0-9+#]+)*", re.IGNORECASE)
EMAIL_RE = re.compile(r"[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}")
PHONE_RE = re.compile(r"[\+\(]?[0-9][\d \-\(\)]{8,15}[0-9]")
URL_RE = re.compile(
    r"(?:https?://|www\.)[^\s]+|(?:linkedin|github)\.com/[^\s]+",
    re.IGNORECASE,
)
SECTION_HEADERS = {
    "experience": r"experience|work history|employment|professional experience|experience professionnelle",
    "education": r"education|academic background|qualifications|formation",
    "skills": r"skills|technical skills|competencies|technologies|competences",
    "summary": r"summary|profile|objective|about me|profil",
}

logger = logging.getLogger(__name__)


def _strip_accents(text: str) -> str:
    normalized = unicodedata.normalize("NFKD", text)
    return "".join(ch for ch in normalized if not unicodedata.combining(ch))


def clean_text(text: str, keep_newlines: bool = False) -> str:
    """Nettoie un texte sans détruire les tokens techniques (C++, Node.js)."""
    if not text:
        return ""
    text = text.replace("\x00", " ")
    text = unicodedata.normalize("NFKC", text)
    text = text.replace("\u00a0", " ")
    if keep_newlines:
        text = re.sub(r"[ \t]+", " ", text)
        text = re.sub(r"\n{3,}", "\n\n", text)
    else:
        text = re.sub(r"\s+", " ", text)
    return text.strip()


def tokenize(text: str) -> List[str]:
    cleaned = _strip_accents(clean_text(text)).lower()
    return TOKEN_RE.findall(cleaned)


def normalize_alias(alias: str) -> Tuple[str, ...]:
    return tuple(tokenize(alias))


@dataclass
class ExtractedSkill:
    name: str
    skill_type: str
    matched_alias: str
    confidence: float
    onet_element_ids: List[str] = field(default_factory=list)
    onet_names: List[str] = field(default_factory=list)
    source: str = "lexicon"

    def as_dict(self) -> dict:
        return asdict(self)


class SkillReferential:
    """Lexique + compétences, connaissances et métiers O*NET (tous domaines)."""

    def __init__(
        self,
        aliases_path: Path = ALIASES_PATH,
        content_model_path: Path = CONTENT_MODEL_PATH,
        occupation_path: Path = OCCUPATION_PATH,
    ):
        self.onet_skills: Dict[str, dict] = {}
        self.occupations: Dict[str, dict] = {}
        self.pattern_index: Dict[Tuple[str, ...], dict] = {}
        self.occupation_index: Dict[Tuple[str, ...], dict] = {}
        self.max_ngram = 1
        self.max_occupation_ngram = 1
        self._load_onet(content_model_path)
        self._load_occupations(occupation_path)
        self._load_lexicon(aliases_path)

    def _add_pattern(self, tokens: Tuple[str, ...], meta: dict, index: Dict[Tuple[str, ...], dict], ngram_attr: str) -> None:
        if not tokens:
            return
        current = getattr(self, ngram_attr)
        setattr(self, ngram_attr, max(current, len(tokens)))
        existing = index.get(tokens)
        if existing is None or meta.get("confidence", 0) >= existing.get("confidence", 0):
            index[tokens] = meta

    def _skill_type_for(self, element_id: str) -> str:
        if element_id.startswith("2.A"):
            return "essential"
        if element_id.startswith("2.B"):
            return "transferable"
        if element_id.startswith("2.C"):
            return "knowledge"
        if element_id.startswith("2.E"):
            return "software"
        return "onet"

    def _load_onet(self, path: Path) -> None:
        if not path.exists():
            logger.warning("Referentiel O*NET introuvable: %s", path)
            return

        df = pd.read_csv(path)
        mask = df["Element ID"].astype(str).str.match(r"^2\.[ABCE](\.|$)")
        for _, row in df[mask].iterrows():
            element_id = str(row["Element ID"])
            name = str(row["Element Name"]).strip()
            depth = element_id.count(".")
            skill_type = self._skill_type_for(element_id)
            self.onet_skills[element_id] = {
                "element_id": element_id,
                "name": name,
                "description": str(row.get("Description", "") or ""),
                "skill_type": skill_type,
                "depth": depth,
            }
            min_depth = 2 if element_id.startswith("2.C") else 3
            if element_id.startswith("2.E"):
                min_depth = 3
            if depth < min_depth:
                continue
            tokens = normalize_alias(name)
            if not tokens or (len(tokens) == 1 and tokens[0] in GENERIC_ONET_TOKENS):
                continue
            if len(tokens) == 1 and len(tokens[0]) < 4:
                continue
            self._add_pattern(
                tokens,
                {
                    "canonical": name,
                    "skill_type": skill_type,
                    "onet_ids": [element_id],
                    "source": "onet",
                    "confidence": 0.88,
                },
                self.pattern_index,
                "max_ngram",
            )

    def _load_occupations(self, path: Path) -> None:
        if not path.exists():
            logger.warning("Fichier des metiers O*NET introuvable: %s", path)
            return

        df = pd.read_csv(path)
        for _, row in df.iterrows():
            code = str(row["O*NET-SOC Code"])
            title = str(row["Title"]).strip()
            if "all other" in title.lower():
                continue
            self.occupations[code] = {"onet_soc_code": code, "title": title}
            tokens = normalize_alias(title)
            if not tokens or len(tokens) > 6:
                continue
            if len(tokens) == 1 and (tokens[0] in GENERIC_OCCUPATION_TOKENS or len(tokens[0]) < 6):
                continue
            if len(tokens) >= 2 and all(tok in GENERIC_OCCUPATION_TOKENS for tok in tokens):
                continue
            occupation_meta = {
                "canonical": title,
                "onet_soc_code": code,
                "confidence": 0.86,
                "source": "occupation",
            }
            self._add_pattern(tokens, occupation_meta, self.occupation_index, "max_occupation_ngram")
            if tokens and tokens[-1].endswith("s") and len(tokens[-1]) > 4:
                singular = tokens[:-1] + (tokens[-1][:-1],)
                self._add_pattern(singular, occupation_meta, self.occupation_index, "max_occupation_ngram")

    def _load_lexicon(self, path: Path) -> None:
        if not path.exists():
            logger.warning("Lexique d'alias introuvable: %s", path)
            return

        payload = json.loads(path.read_text(encoding="utf-8"))
        entries = payload.get("skills", []) + payload.get("domain_skills", [])
        for skill in entries:
            onet_ids = skill.get("onet", [])
            meta = {
                "canonical": skill["canonical"],
                "skill_type": skill.get("skill_type", "hard_skill"),
                "onet_ids": onet_ids,
                "source": "lexicon",
                "confidence": 0.95,
            }
            seen = set()
            for alias in [skill["canonical"], *skill.get("aliases", [])]:
                tokens = normalize_alias(alias)
                if not tokens or tokens in seen:
                    continue
                if len(tokens) == 1 and len(tokens[0]) < 2:
                    continue
                seen.add(tokens)
                self._add_pattern(tokens, meta, self.pattern_index, "max_ngram")

    def resolve_onet_names(self, element_ids: Sequence[str]) -> List[str]:
        names = []
        for element_id in element_ids:
            skill = self.onet_skills.get(element_id)
            if skill:
                names.append(skill["name"])
        return names


def _match_index(
    tokens: List[str],
    index: Dict[Tuple[str, ...], dict],
    max_ngram: int,
) -> List[Tuple[str, dict, str]]:
    if not tokens or not index:
        return []
    used = [False] * len(tokens)
    matches = []
    for start in range(len(tokens)):
        if used[start]:
            continue
        matched = None
        for size in range(min(max_ngram, len(tokens) - start), 0, -1):
            window = tuple(tokens[start : start + size])
            meta = index.get(window)
            if meta:
                matched = (size, meta, " ".join(window))
                break
        if not matched:
            continue
        size, meta, alias = matched
        for i in range(start, start + size):
            used[i] = True
        matches.append((meta["canonical"], meta, alias))
    return matches


class SkillExtractor:
    def __init__(self, referential: Optional[SkillReferential] = None):
        self.referential = referential or SkillReferential()

    def _skill_tokens(self, text: str) -> List[str]:
        skill_text = URL_RE.sub(" ", text or "")
        skill_text = EMAIL_RE.sub(" ", skill_text)
        return tokenize(skill_text)

    def extract(self, text: str) -> List[ExtractedSkill]:
        tokens = self._skill_tokens(text)
        found: Dict[str, ExtractedSkill] = {}
        for name, meta, alias in _match_index(tokens, self.referential.pattern_index, self.referential.max_ngram):
            if name in found:
                continue
            onet_ids = list(dict.fromkeys(meta.get("onet_ids") or []))
            found[name] = ExtractedSkill(
                name=name,
                skill_type=meta["skill_type"],
                matched_alias=alias,
                confidence=meta["confidence"],
                onet_element_ids=onet_ids,
                onet_names=self.referential.resolve_onet_names(onet_ids),
                source=meta["source"],
            )
        return list(found.values())

    def extract_occupations(self, text: str) -> List[dict]:
        tokens = self._skill_tokens(text)
        found: Dict[str, dict] = {}
        for name, meta, alias in _match_index(
            tokens, self.referential.occupation_index, self.referential.max_occupation_ngram
        ):
            code = meta["onet_soc_code"]
            if code in found:
                continue
            found[code] = {
                "title": name,
                "onet_soc_code": code,
                "matched_alias": alias,
                "confidence": meta["confidence"],
            }
        return list(found.values())


def extract_contact(text: str) -> dict:
    emails = EMAIL_RE.findall(text or "")
    phones = [re.sub(r"\s+", " ", p).strip() for p in PHONE_RE.findall(text or "")]
    urls = URL_RE.findall(text or "")
    return {
        "email": emails[0] if emails else None,
        "phone": phones[0] if phones else None,
        "urls": list(dict.fromkeys(urls)),
    }


def extract_sections(text: str) -> Dict[str, str]:
    """Découpe un CV à partir des titres de section en début de ligne."""
    cleaned = clean_text(text, keep_newlines=True)
    header_re = re.compile(
        rf"^\s*(?:{'|'.join(SECTION_HEADERS.values())})\s*:?\s*$",
        re.IGNORECASE | re.MULTILINE,
    )
    matches = list(header_re.finditer(cleaned))
    if not matches:
        return {}

    sections: Dict[str, str] = {}
    for index, match in enumerate(matches):
        header = match.group(0).strip(" :").lower()
        section_name = next(
            (name for name, pattern in SECTION_HEADERS.items() if re.search(pattern, header, re.I)),
            "other",
        )
        start = match.end()
        end = matches[index + 1].start() if index + 1 < len(matches) else len(cleaned)
        body = cleaned[start:end].strip()
        if body:
            sections[section_name] = body
    return sections


_SPACY_MODELS: Dict[str, object] = {}
_SPACY_LOAD_ATTEMPTED = False


def _load_spacy_models() -> Dict[str, object]:
    """Charge en_core_web_sm et fr_core_news_sm une seule fois (NER uniquement)."""
    global _SPACY_LOAD_ATTEMPTED, _SPACY_MODELS
    if _SPACY_LOAD_ATTEMPTED:
        return _SPACY_MODELS
    _SPACY_LOAD_ATTEMPTED = True
    try:
        import spacy
    except ImportError:
        logger.warning("spaCy n'est pas installe : NER heuristique uniquement")
        return _SPACY_MODELS

    disable = ["parser", "lemmatizer", "attribute_ruler"]
    for name in ("en_core_web_sm", "fr_core_news_sm"):
        try:
            _SPACY_MODELS[name] = spacy.load(name, disable=disable)
            logger.info("Modele spaCy charge : %s", name)
        except Exception as exc:
            logger.warning("Impossible de charger %s (%s)", name, exc)
    return _SPACY_MODELS


def _heuristic_entities(text: str) -> dict:
    cleaned = clean_text(text, keep_newlines=True)
    lines = [line.strip() for line in cleaned.splitlines() if line.strip()]
    person = None
    if lines:
        first = lines[0]
        if "@" not in first and not first.lower().startswith(("email", "phone", "tel")):
            if 1 <= len(first.split()) <= 5:
                person = first.title()

    orgs = []
    for line in lines:
        if "|" in line:
            parts = [p.strip() for p in line.split("|") if p.strip()]
            if len(parts) >= 2 and not re.search(r"email|phone|linkedin", parts[0], re.I):
                orgs.append(
                    parts[1]
                    if re.search(r"developer|scientist|manager|analyst|engineer|nurse|teacher|avocat|comptable", parts[0], re.I)
                    else parts[0]
                )
    return {"person": person, "organizations": list(dict.fromkeys(orgs))[:8]}


def extract_named_entities(text: str) -> dict:
    """NER spaCy (EN + FR) + heuristiques de repli pour le profil."""
    base = _heuristic_entities(text)
    models = _load_spacy_models()
    if not models or not text:
        base.update({"locations": [], "dates": [], "languages": [], "raw": [], "backend": "heuristic"})
        return base

    label_map = {
        "PERSON": "person",
        "PER": "person",
        "ORG": "org",
        "GPE": "location",
        "LOC": "location",
        "FAC": "location",
        "DATE": "date",
        "LANGUAGE": "language",
    }
    skip = {"email", "phone", "linkedin", "github", "summary", "experience", "education", "skills"}
    location_noise = {
        "nursing",
        "healthcare",
        "infirmiere",
        "etat with 6 years of",
        "python",
        "docker",
        "agile",
        "numpy",
        "pandas",
        "tensorflow",
        "pytorch",
        "counseling education",
    }
    org_noise = re.compile(
        r"present|skill|education|patient|experienced|master |bachelor|diplome|lawyer|legal|sql|tensorflow|pytorch|numpy",
        re.I,
    )
    buckets = {"person": [], "org": [], "location": [], "date": [], "language": []}
    raw = []

    snippet = text[:8000]
    for model_name, nlp in models.items():
        doc = nlp(snippet)
        lang = "en" if model_name.startswith("en_") else "fr"
        for ent in doc.ents:
            value = re.sub(r"\s+", " ", ent.text).strip(" |,;:-")
            if not value or "@" in value or value.lower() in skip or len(value) < 2:
                continue
            mapped = label_map.get(ent.label_)
            if not mapped:
                continue
            if mapped == "date" and not re.search(r"\b(19|20)\d{2}\b", value):
                continue
            if mapped == "location" and (_strip_accents(value).lower() in location_noise or len(value.split()) > 4):
                continue
            if mapped == "org" and (
                org_noise.search(_strip_accents(value))
                or value.upper() in {"SQL", "ML", "AWS", "NLP", "PMP", "SAP", "NADIA"}
            ):
                continue
            if mapped == "person" and (len(value.split()) > 4 or re.search(r"\d", value)):
                continue
            buckets[mapped].append(value)
            raw.append({"text": value, "label": ent.label_, "lang": lang})

    def unique(values: List[str], limit: int) -> List[str]:
        seen = []
        for value in values:
            key = value.lower()
            if key not in {item.lower() for item in seen}:
                seen.append(value)
            if len(seen) >= limit:
                break
        return seen

    heuristic_person = base.get("person")
    spacy_person = next((name for name in buckets["person"] if name.replace(" ", "").isalpha() and len(name.split()) >= 2), None)
    person = heuristic_person or spacy_person

    def is_institution(value: str) -> bool:
        lowered = _strip_accents(value).lower()
        markers = (
            "university",
            "universite",
            "chu ",
            "chu",
            "corp",
            "inc",
            "cabinet",
            "lycee",
            "hospital",
            "school",
            "consult",
            "solutions",
        )
        if "|" in value:
            return False
        return any(marker in lowered for marker in markers) and "law" not in lowered.split()

    heuristic_orgs = [
        org
        for org in (base.get("organizations") or [])
        if org and not org_noise.search(_strip_accents(org))
    ]
    spacy_orgs = [
        org
        for org in buckets["org"]
        if org and (not person or org.lower() != person.lower()) and is_institution(org)
    ]
    organizations = unique(spacy_orgs + heuristic_orgs, 8)
    return {
        "person": person,
        "organizations": organizations,
        "locations": unique(buckets["location"], 8),
        "dates": unique(buckets["date"], 8),
        "languages": unique(buckets["language"], 6),
        "raw": raw[:40],
        "backend": "spacy",
    }


class NLPPipeline:
    def __init__(self):
        self.referential = SkillReferential()
        self.extractor = SkillExtractor(self.referential)

    def analyze_text(self, text: str, source_type: str = "cv") -> dict:
        raw = text or ""
        cleaned = clean_text(raw, keep_newlines=True)
        skills = self.extractor.extract(cleaned)
        occupations = self.extractor.extract_occupations(cleaned)
        onet = {}
        for skill in skills:
            for element_id, name in zip(skill.onet_element_ids, skill.onet_names):
                bucket = onet.setdefault(
                    element_id,
                    {
                        "element_id": element_id,
                        "name": name,
                        "skill_type": self.referential.onet_skills.get(element_id, {}).get("skill_type"),
                        "evidence": [],
                    },
                )
                if skill.name not in bucket["evidence"]:
                    bucket["evidence"].append(skill.name)

        return {
            "source_type": source_type,
            "cleaned_text": clean_text(raw, keep_newlines=False),
            "tokens": tokenize(raw),
            "contact": extract_contact(raw),
            "entities": extract_named_entities(raw),
            "sections": extract_sections(raw) if source_type == "cv" else {},
            "skills": [skill.as_dict() for skill in skills],
            "skill_names": [skill.name for skill in skills],
            "onet_skills": list(onet.values()),
            "occupations": occupations,
        }

    def analyze_cv_record(self, cv_info: dict) -> dict:
        text = cv_info.get("full_text") or ""
        nlp = self.analyze_text(text, source_type="cv")
        merged = dict(cv_info)
        contact = nlp["contact"]
        merged["email"] = merged.get("email") or contact["email"]
        merged["phone"] = merged.get("phone") or contact["phone"]
        merged["urls"] = merged.get("urls") or contact["urls"]
        merged["sections"] = nlp["sections"] or merged.get("sections") or {}
        merged["skills"] = nlp["skill_names"]
        merged["skills_detailed"] = nlp["skills"]
        merged["onet_skills"] = nlp["onet_skills"]
        merged["occupations"] = nlp["occupations"]
        merged["entities"] = nlp["entities"]
        if not merged.get("languages") and nlp["entities"].get("languages"):
            merged["languages"] = ", ".join(nlp["entities"]["languages"])
        merged["nlp_processed_at"] = datetime.now().isoformat()
        return merged

    def analyze_job_text(self, title: str = "", description: str = "") -> dict:
        text = f"{title}\n{description}".strip()
        result = self.analyze_text(text, source_type="job")
        result["conditions"] = extract_offer_conditions(text)
        return result


def process_extracted_json(json_path: Path, pipeline: Optional[NLPPipeline] = None) -> Path:
    pipeline = pipeline or NLPPipeline()
    records = json.loads(json_path.read_text(encoding="utf-8"))
    enriched = [pipeline.analyze_cv_record(record) for record in records]
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    output_path = OUTPUT_DIR / f"cv_nlp_{datetime.now().strftime('%Y%m%d_%H%M%S')}.json"
    output_path.write_text(json.dumps(enriched, ensure_ascii=False, indent=2), encoding="utf-8")
    return output_path


def _configure_logging() -> None:
    LOG_DIR.mkdir(parents=True, exist_ok=True)
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s - %(levelname)s - %(message)s",
        handlers=[
            logging.FileHandler(LOG_DIR / f"nlp_{datetime.now().strftime('%Y%m%d_%H%M%S')}.log"),
            logging.StreamHandler(),
        ],
    )


def main() -> None:
    _configure_logging()
    logger.info("Pipeline NLP SkillGraph")
    pipeline = NLPPipeline()
    logger.info(
        "Referentiel: %s elements O*NET, %s motifs, %s metiers",
        len(pipeline.referential.onet_skills),
        len(pipeline.referential.pattern_index),
        len(pipeline.referential.occupation_index),
    )

    json_files = sorted(Path("cv_processing/output").glob("cv_extracted_*.json"))
    if json_files:
        latest = json_files[-1]
        logger.info("Enrichissement de %s", latest)
        output = process_extracted_json(latest, pipeline)
        data = json.loads(output.read_text(encoding="utf-8"))
        logger.info("Resultat: %s", output)
        for cv in data:
            logger.info(
                "%s -> %s skills, %s O*NET",
                cv.get("filename"),
                len(cv.get("skills") or []),
                len(cv.get("onet_skills") or []),
            )
        return

    sample = "Alice uses Python, SQL, machine learning, Docker and teamwork."
    result = pipeline.analyze_text(sample)
    logger.info("Exemple: %s", result["skill_names"])
    logger.info("O*NET: %s", [item["name"] for item in result["onet_skills"]])


if __name__ == "__main__":
    main()
