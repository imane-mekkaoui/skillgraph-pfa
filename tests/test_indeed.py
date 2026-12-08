"""Recherche Indeed : lecture du lien, et passage par l'acteur Apify (sans appel réseau)."""

import pytest

import api.indeed_search as indeed
import api.offer_import as module
from api.offer_import import OfferImportError


def test_indeed_hosts_are_recognised():
    assert indeed.is_indeed("https://ma.indeed.com/")
    assert indeed.is_indeed("https://indeed.com/jobs?q=x")
    assert not indeed.is_indeed("https://notindeed.com/jobs")


def test_keyword_location_and_country_come_from_the_link():
    params = indeed.search_params("https://ma.indeed.com/jobs?q=data+scientist&l=Casablanca")
    assert params == {"keyword": "data scientist", "location": "Casablanca", "country": "Morocco"}
    assert indeed.search_params("https://fr.indeed.com/jobs?q=comptable")["country"] == "France"


def test_homepage_without_keyword_asks_for_a_search_link():
    with pytest.raises(OfferImportError, match="mot"):
        indeed.search_params("https://ma.indeed.com/")


def test_unsupported_country_is_refused():
    with pytest.raises(OfferImportError, match="pays"):
        indeed.search_params("https://de.indeed.com/jobs?q=data")


def test_read_site_uses_the_indeed_search_for_indeed_links(monkeypatch):
    monkeypatch.setattr(module, "check_public", lambda url: None)
    monkeypatch.setattr(
        indeed,
        "indeed_pages",
        lambda url, limit: [{"title": "Data Scientist", "company": "Acme", "location": "Casablanca", "url": "https://ma.indeed.com/viewjob?jk=1", "description": "Python machine learning", "posted_date": "", "job_type": "", "remote": None, "salary": ""}],
    )
    result = module.read_site("https://ma.indeed.com/jobs?q=data+scientist&l=Casablanca")
    assert result["method"] == "Apify (recherche Indeed)"
    assert [item["title"] for item in result["pages"]] == ["Data Scientist"]


def test_missing_apify_token_gives_a_clear_message(monkeypatch):
    monkeypatch.setenv("APIFY_API_TOKEN", "")
    monkeypatch.setattr(indeed, "load_dotenv", lambda *args, **kwargs: None)
    with pytest.raises(OfferImportError, match="APIFY_API_TOKEN"):
        indeed.indeed_pages("https://ma.indeed.com/jobs?q=data")
