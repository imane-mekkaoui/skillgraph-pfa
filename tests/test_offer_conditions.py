"""Extraction des conditions d'annonce affichées avec l'offre."""

from nlp.offer_conditions import extract_offer_conditions


def test_age_sexe_famille_motorise():
    text = "Assistante comptable, femme, 25–30 ans, célibataire, motorisée. Excel, IFRS."
    conditions = extract_offer_conditions(text)
    assert conditions["methode"] == "spacy"
    assert conditions["age"]["minimum"] == 25
    assert conditions["age"]["maximum"] == 30
    assert conditions["sexe"] == "femme"
    assert conditions["situation_familiale"] == "célibataire"
    assert conditions["motorise"] is True
    assert "Âge : 25–30 ans" in conditions["texte"]
    assert "Sexe : femme" in conditions["texte"]
    assert "Situation familiale : célibataire" in conditions["texte"]
    assert "Motorisé" in conditions["texte"]


def test_formulations_age():
    assert extract_offer_conditions("avoir moins de 30 ans")["age"]["maximum"] == 30
    assert extract_offer_conditions("moins de 35 ans")["age"]["texte"] == "moins de 35 ans"
    assert extract_offer_conditions("âge maximum 40 ans")["age"]["maximum"] == 40
    assert extract_offer_conditions("entre 22 et 28 ans")["age"] == {
        "minimum": 22,
        "maximum": 28,
        "texte": "22–28 ans",
    }
    assert extract_offer_conditions("jeune diplômé de moins de 26 ans")["age"]["maximum"] == 26


def test_experience_n_est_pas_un_age():
    conditions = extract_offer_conditions("Développeur Java, 3 ans d'expérience, 5 ans d'ancienneté.")
    assert conditions["age"] is None
    assert conditions["texte"] == []


def test_hf_n_impose_pas_un_sexe():
    conditions = extract_offer_conditions("Comptable H/F, homme ou femme, IFRS.")
    assert conditions["sexe"] is None


def test_homme_non_marie_permis():
    text = "Commercial terrain, homme uniquement, non marié, permis B exigé."
    conditions = extract_offer_conditions(text)
    assert conditions["sexe"] == "homme"
    assert conditions["situation_familiale"] == "non marié(e)"
    assert conditions["permis"] is True
    assert "Permis de conduire" in conditions["texte"]


def test_femme_de_menage_n_est_pas_un_critere():
    conditions = extract_offer_conditions("Femme de ménage, 5 ans d'expérience en entretien.")
    assert conditions["sexe"] is None
    assert conditions["age"] is None
