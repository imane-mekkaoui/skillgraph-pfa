import json

import pytest

from api.offer_import import OfferImportError, check_public, normalize_url, page_from_html, read_offer

POSTING = {
    "@context": "https://schema.org",
    "@type": "JobPosting",
    "title": "Data Scientist",
    "description": "<p>Missions :</p><ul><li>Construire des modèles</li><li>Suivre les métriques</li></ul>"
    "<p>Vous connaissez Python et le machine learning pour livrer des résultats fiables.</p>",
    "datePosted": "2026-08-31",
    "employmentType": ["FULL_TIME"],
    "jobLocationType": "TELECOMMUTE",
    "hiringOrganization": {"@type": "Organization", "name": "Acme", "logo": "https://acme.test/logo.png"},
    "jobLocation": {"@type": "Place", "address": {"addressLocality": "Casablanca", "addressCountry": "MA"}},
    "baseSalary": {
        "@type": "MonetaryAmount",
        "currency": "EUR",
        "value": {"@type": "QuantitativeValue", "minValue": 40000, "maxValue": 50000, "unitText": "YEAR"},
    },
}


def page(data) -> str:
    return f'<html><head><script type="application/ld+json">{json.dumps(data)}</script></head><body></body></html>'


def test_reads_job_posting_fields():
    result = page_from_html(page(POSTING), "https://acme.test/jobs/1")
    assert result["title"] == "Data Scientist"
    assert result["company"] == "Acme"
    assert result["location"] == "Casablanca, MA"
    assert result["posted_date"] == "2026-08-31"
    assert result["remote"] is True
    assert result["salary"] == "40000 - 50000 EUR / year"
    assert result["logo"] == "https://acme.test/logo.png"
    assert result["url"] == "https://acme.test/jobs/1"


def test_description_keeps_lists_on_separate_lines():
    result = page_from_html(page(POSTING), "https://acme.test/jobs/1")
    lines = result["description"].split("\n")
    assert "- Construire des modèles" in lines
    assert "- Suivre les métriques" in lines
    assert "<" not in result["description"]


def test_finds_job_posting_inside_graph():
    result = page_from_html(page({"@graph": [{"@type": "WebSite"}, POSTING]}), "https://acme.test/jobs/1")
    assert result["title"] == "Data Scientist"


def test_falls_back_to_page_text():
    body = "<html><head><title>Analyste | Site</title></head><body><nav>menu</nav><main><h1>Analyste</h1>"
    body += "<p>" + "Analyse de données et reporting pour les équipes. " * 3 + "</p></main></body></html>"
    result = page_from_html(body, "https://acme.test/x")
    assert result["title"] == "Analyste"
    assert "menu" not in result["description"]
    assert "Analyse de données" in result["description"]


@pytest.mark.parametrize(
    "link",
    ["http://127.0.0.1/admin", "http://localhost:8000/health", "http://192.168.1.10/", "http://[::1]/", "ftp://example.com/x"],
)
def test_refuses_internal_addresses(link):
    with pytest.raises(OfferImportError):
        check_public(link)


def test_read_offer_refuses_internal_address_without_fallback(monkeypatch):
    monkeypatch.setenv("FIRECRAWL_API_KEY", "should-not-be-used")
    with pytest.raises(OfferImportError):
        read_offer("http://127.0.0.1:8000/health")


def listing(*links: str) -> str:
    return "<html><body>" + "".join(f'<a href="{link}">x</a>' for link in links) + "</body></html>"


def detail(title: str) -> str:
    posting = dict(POSTING, title=title)
    return page(posting)


@pytest.fixture
def offline(monkeypatch):
    """Aucun accès réseau : les pages sont fournies par le test."""
    import api.offer_import as module

    pages: dict[str, str] = {}
    monkeypatch.setattr(module, "check_public", lambda url: None)
    monkeypatch.setattr(module, "_robots", lambda url: None)
    monkeypatch.setattr(module, "page_links_from_firecrawl", lambda url: [])
    monkeypatch.setattr(module, "page_from_firecrawl", lambda url: None)
    monkeypatch.setattr(module, "_open_renderer", lambda: None)
    monkeypatch.delenv("FIRECRAWL_API_KEY", raising=False)

    def fake_download(url):
        if url not in pages:
            raise OfferImportError("introuvable")
        return url, pages[url]

    monkeypatch.setattr(module, "_download", fake_download)
    return pages


def test_candidate_links_keep_only_job_pages_of_same_site():
    from api.offer_import import candidate_links

    hrefs = [
        "/jobs/data-scientist-12345",
        "/jobs/data-scientist-12345#apply",
        "/jobs",
        "/about",
        "/static/logo.png",
        "https://other.test/jobs/abc-12345",
        "/offres/analyste-de-donnees-paris",
    ]
    links = candidate_links(hrefs, "https://acme.test/careers")
    assert sorted(links) == [
        "https://acme.test/jobs/data-scientist-12345",
        "https://acme.test/offres/analyste-de-donnees-paris",
    ]


def test_read_site_reads_every_posting_of_a_listing(offline):
    from api.offer_import import read_site

    graph = {"@graph": [dict(POSTING, title="Data Scientist"), dict(POSTING, title="Data Engineer")]}
    offline["https://acme.test/jobs"] = page(graph)
    result = read_site("https://acme.test/jobs")
    assert result["site"] == "acme.test"
    assert sorted(item["title"] for item in result["pages"]) == ["Data Engineer", "Data Scientist"]


def test_read_site_follows_links_to_each_announcement(offline):
    from api.offer_import import read_site

    offline["https://acme.test/careers"] = listing("/jobs/data-scientist-12345", "/jobs/ml-engineer-67890", "/about")
    offline["https://acme.test/jobs/data-scientist-12345"] = detail("Data Scientist")
    offline["https://acme.test/jobs/ml-engineer-67890"] = detail("ML Engineer")
    result = read_site("https://acme.test/careers")
    assert sorted(item["title"] for item in result["pages"]) == ["Data Scientist", "ML Engineer"]
    assert result["links_found"] == 2


def test_read_site_uses_single_announcement_page(offline):
    from api.offer_import import read_site

    offline["https://acme.test/jobs/1"] = detail("Data Scientist")
    result = read_site("https://acme.test/jobs/1")
    assert [item["title"] for item in result["pages"]] == ["Data Scientist"]


def test_read_site_without_announcements_explains_why(offline):
    from api.offer_import import read_site

    offline["https://acme.test/"] = "<html><body><p>Bienvenue</p></body></html>"
    with pytest.raises(OfferImportError, match="Aucune annonce"):
        read_site("https://acme.test/")


def test_read_site_ignores_long_page_that_is_not_an_offer(offline):
    from api.offer_import import read_site

    offline["https://acme.test/"] = "<html><head><title>Acme</title></head><body><main><h1>Acme</h1><p>" + "Nous fabriquons des outils. " * 10 + "</p></main></body></html>"
    with pytest.raises(OfferImportError, match="Aucune annonce"):
        read_site("https://acme.test/")


def test_read_site_accepts_unstructured_page_with_offer_address(offline):
    from api.offer_import import read_site

    offline["https://acme.test/jobs/analyste-12345"] = (
        "<html><head><title>Analyste</title></head><body><main><h1>Analyste</h1><p>"
        + "Missions : analyse de données et reporting pour les équipes. Profil : 3 ans d'expérience. " * 6
        + "</p></main></body></html>"
    )
    result = read_site("https://acme.test/jobs/analyste-12345")
    assert [item["title"] for item in result["pages"]] == ["Analyste"]


class FakeBrowser:
    """Joue le rôle de Playwright : renvoie le HTML « après JavaScript »."""

    def __init__(self, pages: dict[str, str]):
        self.pages = pages
        self.opened: list[str] = []

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return None

    def get(self, url):
        self.opened.append(url)
        if url not in self.pages:
            raise RuntimeError("introuvable")
        return url, self.pages[url]


def test_read_site_uses_browser_when_page_needs_javascript(offline, monkeypatch):
    import api.offer_import as module

    # Lecture directe : page vide (les annonces sont ajoutées par JavaScript).
    offline["https://acme.test/jobs"] = "<html><body><div id='app'></div></body></html>"
    rendered = {
        "https://acme.test/jobs": listing("/jobs/data-scientist-12345", "/jobs/ml-engineer-67890"),
        "https://acme.test/jobs/data-scientist-12345": detail("Data Scientist"),
        "https://acme.test/jobs/ml-engineer-67890": detail("ML Engineer"),
    }
    browser = FakeBrowser(rendered)
    monkeypatch.setattr(module, "_open_renderer", lambda: browser)
    result = module.read_site("https://acme.test/jobs")
    assert result["method"] == "navigateur Playwright"
    assert sorted(item["title"] for item in result["pages"]) == ["Data Scientist", "ML Engineer"]


def test_read_site_uses_firecrawl_when_direct_and_browser_find_nothing(offline, monkeypatch):
    import api.offer_import as module

    monkeypatch.setenv("FIRECRAWL_API_KEY", "test")
    offline["https://acme.test/jobs"] = "<html><body><div id='app'></div></body></html>"
    offline["https://acme.test/jobs/data-scientist-12345"] = detail("Data Scientist")
    monkeypatch.setattr(module, "page_links_from_firecrawl", lambda url: ["https://acme.test/jobs/data-scientist-12345"])
    result = module.read_site("https://acme.test/jobs")
    assert result["method"] == "Firecrawl"
    assert [item["title"] for item in result["pages"]] == ["Data Scientist"]


def test_read_site_reads_blocked_detail_through_firecrawl(offline, monkeypatch):
    import api.offer_import as module

    monkeypatch.setenv("FIRECRAWL_API_KEY", "test")
    offline["https://acme.test/jobs"] = "<html><body></body></html>"
    blocked = "https://acme.test/jobs/data-scientist-12345"  # absent de `offline` : le site refuse
    monkeypatch.setattr(module, "page_links_from_firecrawl", lambda url: [blocked])
    monkeypatch.setattr(
        module,
        "page_from_firecrawl",
        lambda url: {
            "title": "Data Scientist",
            "company": "",
            "location": "",
            "description": "Missions : construire des modèles de machine learning pour les équipes produit, "
            "suivre leurs métriques et documenter les traitements de données. Profil : 3 ans d'expérience. " * 4,
            "posted_date": "",
            "job_type": "",
            "remote": None,
            "salary": "",
            "logo": "",
            "url": url,
            "structured": False,
        },
    )
    result = module.read_site("https://acme.test/jobs")
    assert [item["url"] for item in result["pages"]] == [blocked]


def test_failure_message_lists_methods_tried(offline):
    from api.offer_import import read_site

    offline["https://acme.test/jobs"] = "<html><body></body></html>"
    with pytest.raises(OfferImportError) as error:
        read_site("https://acme.test/jobs")
    message = str(error.value)
    assert "lecture directe" in message
    assert "Playwright non installé" in message
    assert "Firecrawl non configuré" in message


def test_relaxed_links_need_an_id_or_long_title():
    from api.offer_import import candidate_links

    hrefs = ["/p/98765", "/p/short", "/blog-post-about-something-very-long-title-here", "/x/12"]
    assert candidate_links(hrefs, "https://acme.test/list") == []
    relaxed = candidate_links(hrefs, "https://acme.test/list", relaxed=True)
    assert "https://acme.test/p/98765" in relaxed
    assert "https://acme.test/p/short" not in relaxed


def test_block_page_is_not_taken_for_an_offer(offline):
    from api.offer_import import read_site

    offline["https://acme.test/jobs"] = (
        "<html><head><title>Access Denied</title></head><body><main><h1>Access Denied</h1><p>"
        + "You don't have permission to access this resource on this server. " * 3
        + "</p></main></body></html>"
    )
    with pytest.raises(OfferImportError, match="Aucune annonce"):
        read_site("https://acme.test/jobs")


def test_listing_page_is_not_taken_for_an_offer(offline):
    from api.offer_import import read_site

    links = [f"/jobs/poste-numero-{n}-12345" for n in range(10)]
    offline["https://acme.test/jobs/ville-paris-75000"] = (
        "<html><head><title>Emploi Paris</title></head><body><main><h1>Emploi Paris</h1><p>"
        + "Missions et profil : postuler aux offres de la ville. " * 3
        + "</p>"
        + "".join(f'<a href="{link}">x</a>' for link in links)
        + "</main></body></html>"
    )
    with pytest.raises(OfferImportError, match="Aucune annonce"):
        read_site("https://acme.test/jobs/ville-paris-75000")


def test_structured_offers_win_over_plain_pages(offline):
    from api.offer_import import read_site

    offline["https://acme.test/careers"] = listing("/jobs/data-scientist-12345", "/jobs/ville-lyon-69000")
    offline["https://acme.test/jobs/data-scientist-12345"] = detail("Data Scientist")
    offline["https://acme.test/jobs/ville-lyon-69000"] = (
        "<html><head><title>Emploi Lyon</title></head><body><main><h1>Emploi Lyon</h1><p>"
        + "Missions et profil : postuler aux offres de la ville. " * 3
        + "</p></main></body></html>"
    )
    result = read_site("https://acme.test/careers")
    assert [item["title"] for item in result["pages"]] == ["Data Scientist"]


def test_read_site_respects_robots(offline, monkeypatch):
    import api.offer_import as module
    from urllib.robotparser import RobotFileParser

    robots = RobotFileParser()
    robots.parse(["User-agent: *", "Disallow: /"])
    monkeypatch.setattr(module, "_robots", lambda url: robots)
    offline["https://acme.test/jobs"] = detail("Data Scientist")
    with pytest.raises(OfferImportError, match="robots.txt"):
        module.read_site("https://acme.test/jobs")


def test_normalize_url():
    assert normalize_url(" example.com/job ") == "https://example.com/job"
    with pytest.raises(OfferImportError):
        normalize_url("not a link")
