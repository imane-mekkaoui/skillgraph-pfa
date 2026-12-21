"""Vérifie les routes de Vite en session anonyme, sur deux largeurs."""
import json
from urllib.parse import urlsplit

from playwright.sync_api import sync_playwright

public = ["/", "/login", "/register"]
private = ["/accueil", "/offres", "/offres/detail", "/favoris", "/profil", "/assistant", "/admin"]
checks = []
with sync_playwright() as playwright:
    browser = playwright.chromium.launch()
    for width in (390, 1440):
        page = browser.new_page(viewport={"width": width, "height": 844})
        for route in public + private:
            page.goto("http://localhost:5173" + route)
            expected = "/login" if route in private else route
            heading = page.locator("h1").first.inner_text(timeout=15000)
            label = {"/login": "Connexion", "/register": "S'inscrire"}.get(expected)
            checks.append(dict(width=width, route=route,
                               valid=urlsplit(page.url).path == expected and bool(heading)
                               and (not label or label == heading.strip()),
                               overflow=page.evaluate("document.documentElement.scrollWidth > innerWidth")))
        page.close()
    browser.close()
print(json.dumps(checks, indent=2))
