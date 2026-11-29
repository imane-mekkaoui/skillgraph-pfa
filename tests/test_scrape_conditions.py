from datetime import date

from api.offer_facts import offer_facts, published_on


def test_date_mode_et_contrat_lus_dans_l_annonce():
    job = {
        "title": "Data scientist",
        "location": "Europe",
        "description": "full-time hybrid",
        "posted_date": "2026-11-25T11:26:35",
    }
    facts = offer_facts(job)
    assert facts["published"] == "25/11/2026"
    assert published_on(facts["published"]) == date(2026, 11, 25)
    assert published_on("") is None
    assert facts["workplace"] == "Hybride"
    assert facts["contract"] == "Temps plein"
    home = {"title": "Data analyst", "location": "Homeoffice", "description": "Python"}
    assert offer_facts(home)["workplace"] == "Télétravail"
    kept = offer_facts({"workplace": "Télétravail", "contract": "Stage", "published": "01/01/2026", "location": "Paris"})
    assert kept["workplace"] == "Télétravail"
    assert kept["contract"] == "Stage"
