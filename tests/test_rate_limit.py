"""Un site qui limite les requêtes (429) n'est pas un site qui bloque l'accès."""

import pytest

import api.offer_import as module
from api.offer_import import OfferImportError


def test_too_many_requests_is_not_reported_as_a_block(monkeypatch):
    def rate_limited(url):
        raise OfferImportError("Le site a refusé l'accès (code 429).")

    monkeypatch.setattr(module, "check_public", lambda url: None)
    monkeypatch.setattr(module, "_robots", lambda url: None)
    monkeypatch.setattr(module, "_download", rate_limited)
    monkeypatch.setattr(module, "_open_renderer", lambda headed=False: None)
    monkeypatch.delenv("FIRECRAWL_API_KEY", raising=False)
    with pytest.raises(OfferImportError, match="trop de tentatives"):
        module.read_site("https://acme.test/jobs")
