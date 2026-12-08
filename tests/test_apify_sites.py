"""Table des sites lus par un acteur Apify (sans appel réseau)."""

import api.apify_sites as apify_sites
import api.offer_import as module


def test_indeed_links_use_the_indeed_actor():
    site = apify_sites.apify_site_for("https://ma.indeed.com/jobs?q=data")
    assert site is not None
    assert site.label == "Apify (recherche Indeed)"


def test_other_sites_are_not_sent_to_an_actor():
    assert apify_sites.apify_site_for("https://www.welcometothejungle.com/fr/jobs-matches") is None
    # Un domaine qui se termine par le même texte n'est pas Indeed.
    assert apify_sites.apify_site_for("https://notindeed.com/jobs") is None


def test_a_site_in_the_table_is_read_by_its_actor(monkeypatch):
    calls = []
    fake = apify_sites.ApifySite(
        "exemple.test",
        "Apify (exemple)",
        lambda url, limit: calls.append((url, limit)) or [
            {"title": "Analyste", "company": "Acme", "location": "Paris", "url": "https://exemple.test/a1",
             "description": "Excel et SQL", "posted_date": "", "job_type": "", "remote": None, "salary": ""}
        ],
    )
    monkeypatch.setattr(apify_sites, "SITES", (fake,))
    monkeypatch.setattr(module, "check_public", lambda url: None)

    result = module.read_site("https://exemple.test/recherche?q=analyste", 5)

    assert calls == [("https://exemple.test/recherche?q=analyste", 5)]
    assert result["method"] == "Apify (exemple)"
    assert [item["title"] for item in result["pages"]] == ["Analyste"]
