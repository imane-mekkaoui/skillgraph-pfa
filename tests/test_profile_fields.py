from datetime import date

from cv_processing.profile_fields import build_profile, detect_education, detect_experiences, detect_headline, detect_location, detect_personal, detect_phone


TODAY = date(2026, 11, 28)


def test_nom_et_resume_sans_deviner_lage():
    text = """KARIM EL FASSI
Email: karim.elfassi@email.com

SUMMARY
Accountant specialized in IFRS. 8 years in audit and finance.

EXPERIENCE
Senior Accountant
"""
    profile = build_profile({"full_text": text, "email": "karim.elfassi@email.com", "phone": "", "skills": ["Excel"]})
    assert profile["name"] == "Karim El Fassi"
    assert profile["about"].startswith("Accountant specialized")
    assert profile["age"] == ""
    assert profile["sexe"] == ""
    assert profile["skills"] == ["Excel"]


def test_conditions_explicites_seulement():
    text = """Sara Bennani
Sexe : femme
Célibataire, motorisée, permis B.
Date de naissance : 04/06/2000
"""
    found = detect_personal(text, today=TODAY)
    assert found["age"] == "26"
    assert found["sexe"] == "femme"
    assert found["situation_familiale"] == "célibataire"
    assert found["motorise"] == "oui"
    assert found["permis"] == "oui"


def test_experience_et_metier_ne_donnent_pas_lage_ni_le_sexe():
    text = "AMINA BENALI\nInfirmière diplômée.\n3 ans d'expérience aux urgences."
    found = detect_personal(text, today=TODAY)
    assert found["age"] == ""
    assert found["sexe"] == ""
    assert found["situation_familiale"] == ""


def test_sections_ecrites_dans_le_cv():
    text = """Imane Mekkaoui
Élève ingénieure en Génie Informatique (Data & IA) – EMSI
Casablanca, Maroc · +33 7 00 00 00 00 · imane@email.com
Profil
Élève ingénieure en data.

Expérience professionnelle
Stagiaire développeuse – Digitalisation & Reporting juin 2025 – août 2025
Banque Centrale Populaire Casablanca
• Tableau de bord.
Formation
Cycle Ingénieur en Génie Informatique – Option Data & IA – EMSI, Casablanca 2024 – 2027
"""
    assert detect_headline(text).startswith("Élève ingénieure")
    assert detect_location(text) == "Casablanca, Maroc"
    assert detect_phone(text) == "+33 7 00 00 00 00"
    experiences = detect_experiences(text)
    assert experiences[0]["title"].startswith("Stagiaire")
    assert experiences[0]["organization"].startswith("Banque Centrale Populaire")
    assert "2025" in experiences[0]["period"]
    education = detect_education(text)
    assert education[0]["title"].startswith("Cycle Ingénieur")
    assert "2024" in education[0]["period"]
    assert "2027" in education[0]["period"]
