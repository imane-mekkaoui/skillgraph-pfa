from ml.matching_engine import GAP_WEIGHT, GENERIC_SKILLS, gap_factor, title_factor, title_overlap_score


def test_cv_with_every_technical_skill_keeps_full_score():
    assert gap_factor(["C++", "SQL"], ["C++", "SQL", "Communication"]) == 1.0


def test_missing_technical_skills_lower_the_score():
    # Un CV finance face à une annonce C++ : aucune compétence technique en commun.
    factor = gap_factor(["Finance", "Accounting"], ["C++", "SQL", "Linux", "Docker", "Speaking"])
    assert factor == 1.0 - GAP_WEIGHT


def test_generic_skills_alone_do_not_penalize_without_title():
    # Sans titre : compétences uniquement larges → facteur neutre 0.5 (pas d'outil détecté).
    assert gap_factor([], ["Communication", "Speaking", "Writing", "Programming", "Mathematics"]) == 0.5


def test_broad_knowledge_does_not_cover_a_niche_stack():
    # Un CV data avec Programming/Mathematics O*NET ne doit pas « couvrir » une annonce AS400.
    factor = gap_factor(
        ["Python", "SQL", "Programming", "Mathematics", "Science"],
        ["SQL", "Programming", "Mathematics"],
        cv_text="python sql data science machine learning pandas",
        title="Développeur Analyste-Programmeur AS400 Synon",
    )
    assert factor < 0.7


def test_matching_data_title_stays_high():
    factor = gap_factor(
        ["Python", "SQL", "Machine Learning", "Pandas"],
        ["Python", "SQL", "Machine Learning", "Pandas", "Programming"],
        cv_text="data scientist python machine learning pandas sql",
        title="Data Scientist",
    )
    assert factor == 1.0


def test_data_science_cv_matches_data_scientist_title():
    # CV FR « Data Science » vs titre EN « Data Scientist » (cas Allphins).
    cv = (
        "Recherche d'un stage de fin d'études Data Science. "
        "Competences Data Science Python SQL Machine Learning Pandas."
    )
    title = "Data Scientist (H/F) - Core platform - Stage 6 mois (stage de fin d'études)"
    assert title_factor(cv, title) >= 0.99
    assert title_overlap_score(cv, title) > title_overlap_score("python only", title)


def test_generic_skills_are_ignored_in_the_gap():
    factor = gap_factor(["Python"], ["Python", "Speaking", "Writing", "Active Listening", "Mathematics"])
    assert factor == 1.0


def test_soft_skills_alone_do_not_match_unrelated_title():
    # Infirmière vs Full stack : Teamwork/Healthcare ne doivent pas sauver le score.
    factor = gap_factor(
        ["Nursing", "Healthcare", "Teamwork", "Administration", "Communication"],
        ["Teamwork", "Healthcare", "Administration", "JavaScript", "React"],
        cv_text="infirmiere sante mentale soins nursing",
        title="Développeur Full stack",
    )
    assert factor < 0.4


def test_title_factor_penalizes_unknown_stack():
    assert title_factor("python pandas sql", "Développeur AS400 Synon") == 0.5


def test_generic_list_is_lowercase():
    assert all(name == name.lower() for name in GENERIC_SKILLS)
