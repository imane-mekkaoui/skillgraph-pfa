"""Conditions personnelles d'une annonce, détectées avec un EntityRuler spaCy.

Les règles sont compilées une fois. Le score de compétences n'est pas modifié
et l'offre n'est pas retirée de la liste.
"""

from __future__ import annotations

import re
from typing import Optional

_NLP = None

_AGE_TOKEN = {"TEXT": {"REGEX": r"^\d{2}[\u2013\u2014/-]\d{2}$"}}
_DIGIT = {"IS_DIGIT": True}
_ANS = {"LOWER": "ans"}


def _token(*words: str) -> dict:
    return {"LOWER": {"IN": list(words)}}


def _patterns() -> list[dict]:
    age_word = _token("âge", "age", "âgé", "agé", "agée", "agee", "âgée", "âgés", "ages")
    link = _token("et", "à", "a")
    return [
        {"label": "AGE", "pattern": [_token("entre"), _DIGIT, link, _DIGIT, _ANS]},
        {"label": "AGE", "pattern": [_DIGIT, {"TEXT": {"IN": ["-", "/", "–", "—"]}}, _DIGIT, _ANS]},
        {"label": "AGE", "pattern": [_AGE_TOKEN, _ANS]},
        {"label": "AGE", "pattern": [age_word, _token("de"), _DIGIT, link, _DIGIT, _ANS]},
        {"label": "AGE", "pattern": [age_word, _token("maximum", "max"), _DIGIT, _ANS]},
        {"label": "AGE", "pattern": [_token("maximum"), _DIGIT, _ANS]},
        {"label": "AGE", "pattern": [_token("avoir"), _token("moins"), _token("de"), _DIGIT, _ANS]},
        {
            "label": "AGE",
            "pattern": [
                _token("jeune"),
                _token("diplômé", "diplome", "diplômée"),
                _token("de"),
                _token("moins"),
                _token("de"),
                _DIGIT,
                _ANS,
            ],
        },
        {"label": "AGE", "pattern": [_token("moins"), _token("de"), _DIGIT, _ANS]},
        {"label": "SEXE_LIBRE", "pattern": [_token("h"), {"TEXT": "/"}, _token("f")]},
        {"label": "SEXE_LIBRE", "pattern": [_token("f"), {"TEXT": "/"}, _token("h")]},
        {"label": "SEXE_LIBRE", "pattern": [_token("homme"), _token("ou"), _token("femme")]},
        {"label": "SEXE_LIBRE", "pattern": [_token("femme"), _token("ou"), _token("homme")]},
        {"label": "SEXE_F", "pattern": [_token("femme", "femmes"), _token("uniquement", "seulement")]},
        {"label": "SEXE_F", "pattern": [_token("profil"), _token("féminin", "feminin")]},
        {"label": "SEXE_F", "pattern": [_token("sexe"), {"TEXT": ":"}, _token("femme", "féminin", "feminin", "f")]},
        {"label": "SEXE_F", "pattern": [_token("pas"), _token("d'", "d’", "de"), _token("homme", "hommes")]},
        {"label": "SEXE_F", "pattern": [_token("femme"), _token("pas"), _token("homme")]},
        {"label": "SEXE_F", "pattern": [_token("une"), _token("femme")]},
        {"label": "SEXE_F", "pattern": [_token("femme", "femmes")]},
        {"label": "SEXE_H", "pattern": [_token("homme", "hommes"), _token("uniquement", "seulement")]},
        {"label": "SEXE_H", "pattern": [_token("profil"), _token("masculin")]},
        {"label": "SEXE_H", "pattern": [_token("sexe"), {"TEXT": ":"}, _token("homme", "masculin", "h")]},
        {"label": "SEXE_H", "pattern": [_token("pas"), _token("d'", "d’", "de"), _token("femme", "femmes")]},
        {"label": "SEXE_H", "pattern": [_token("homme"), _token("pas"), _token("femme")]},
        {"label": "SEXE_H", "pattern": [_token("un"), _token("homme")]},
        {"label": "SEXE_H", "pattern": [_token("homme", "hommes")]},
        {"label": "FAMILLE_CELIB", "pattern": [_token("célibataire", "celibataire")]},
        {"label": "FAMILLE_NON_MARIE", "pattern": [_token("non"), _token("marié", "mariée", "marie", "mariee")]},
        {"label": "FAMILLE_NON_MARIE", "pattern": [{"TEXT": {"REGEX": r"(?i)^non[-–]mariée?$"}}]},
        {"label": "FAMILLE_MARIE", "pattern": [_token("mariée", "mariee")]},
        {"label": "FAMILLE_MARIE", "pattern": [_token("situation"), _token("familiale"), {"TEXT": ":"}, _token("marié", "mariée", "marie")]},
        {"label": "MOTORISE", "pattern": [_token("motorisé", "motorisée", "motorise", "motorisee", "motorisés", "motorisées")]},
        {"label": "MOTORISE", "pattern": [_token("véhicule", "vehicule"), _token("personnel", "exigé", "exige")]},
        {"label": "MOTORISE", "pattern": [_token("être", "etre"), _token("véhiculé", "vehicule", "véhiculée", "vehiculee")]},
        {"label": "PERMIS", "pattern": [_token("permis"), _token("de"), _token("conduire")]},
        {"label": "PERMIS", "pattern": [_token("permis"), _token("b")]},
    ]


def _nlp():
    global _NLP
    if _NLP is None:
        import spacy

        model = spacy.blank("fr")
        ruler = model.add_pipe("entity_ruler")
        ruler.add_patterns(_patterns())
        _NLP = model
    return _NLP


def _followed_by(span, words: tuple[str, ...]) -> bool:
    doc = span.doc
    if span.end + len(words) > len(doc):
        return False
    return tuple(token.lower_ for token in doc[span.end : span.end + len(words)]) == words


def _negated(span) -> bool:
    doc = span.doc
    if span.start >= 1 and doc[span.start - 1].lower_ == "pas":
        return True
    if span.start >= 2 and doc[span.start - 2].lower_ == "pas" and doc[span.start - 1].lower_ in {"d'", "d’", "de"}:
        return True
    return False


def _numbers(span) -> list[int]:
    found = []
    for token in span:
        if token.is_digit:
            found.append(int(token.text))
            continue
        match = re.match(r"^(\d{2})[\u2013\u2014/-](\d{2})$", token.text)
        if match:
            found.extend((int(match.group(1)), int(match.group(2))))
    return found


def _age_from_span(span) -> Optional[dict]:
    numbers = _numbers(span)
    if len(numbers) >= 2:
        low, high = numbers[0], numbers[1]
        if 16 <= low <= high <= 70:
            return {"minimum": low, "maximum": high, "texte": f"{low}–{high} ans"}
        return None
    if len(numbers) == 1 and 16 <= numbers[0] <= 70:
        return {"minimum": None, "maximum": numbers[0], "texte": f"moins de {numbers[0]} ans"}
    return None


def _extract_age(doc) -> Optional[dict]:
    for span in doc.ents:
        if span.label_ != "AGE":
            continue
        age = _age_from_span(span)
        if age:
            return age
    return None


def _extract_sexe(doc) -> Optional[str]:
    if any(span.label_ == "SEXE_LIBRE" for span in doc.ents):
        return None
    femme = False
    homme = False
    for span in doc.ents:
        if span.label_ == "SEXE_F" and not _negated(span) and not _followed_by(span, ("de", "ménage")) and not _followed_by(span, ("de", "menage")):
            femme = True
        elif span.label_ == "SEXE_H" and not _negated(span) and not _followed_by(span, ("de", "terrain")):
            homme = True
    if femme and homme:
        return None
    if femme:
        return "femme"
    if homme:
        return "homme"
    return None


def _extract_situation(doc) -> Optional[str]:
    labels = {span.label_ for span in doc.ents}
    if "FAMILLE_CELIB" in labels:
        return "célibataire"
    if "FAMILLE_NON_MARIE" in labels:
        return "non marié(e)"
    if "FAMILLE_MARIE" in labels:
        return "marié(e)"
    return None


def extract_offer_conditions(text: str) -> dict:
    """Retourne les conditions à afficher avec l'offre. Liste vide si aucune."""
    doc = _nlp()(text or "")
    age = _extract_age(doc)
    sexe = _extract_sexe(doc)
    situation = _extract_situation(doc)
    motorise = any(span.label_ == "MOTORISE" for span in doc.ents)
    permis = any(span.label_ == "PERMIS" for span in doc.ents)

    texte = []
    if age:
        texte.append(f"Âge : {age['texte']}")
    if sexe:
        texte.append(f"Sexe : {sexe}")
    if situation:
        texte.append(f"Situation familiale : {situation}")
    if motorise:
        texte.append("Motorisé")
    if permis:
        texte.append("Permis de conduire")

    return {
        "methode": "spacy", 
        "age": age,
        "sexe": sexe,
        "situation_familiale": situation,
        "motorise": motorise,
        "permis": permis,
        "texte": texte,
    }
