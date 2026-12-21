"""Après compilation, exécuter python -m scripts.check_candidate_offers avec Chromium de Playwright.

Les routes sont interceptées dans le navigateur. Aucune collecte ni connexion à une base.
"""

from pathlib import Path
from urllib.parse import urlsplit
from playwright.sync_api import sync_playwright, expect
import json
import os
from api.offer_workspace import SOURCES as sites

account = dict(
    name="Demo", email="candidate@example.com", role="candidate", token="demo"
)
job = dict(
    title="Data Analyst",
    location="Rabat",
    company="Atlas",
    description="Nous recherchons une personne pour travailler sur les données de notre service commercial avec Python et SQL.",
    score=0.91,
    url="https://ma.linkedin.com/jobs/12",
    contract="Stage",
    workplace="Hybride",
    common_skills=["SQL", "Python"],
)
jobs = [
    job,
    dict(job, url=job["url"] + "/?utm_source=google"),
    dict(job, url="https://www.hellowork.com/12", score=0.8),
    dict(
        job,
        title="Product Manager",
        location="Rennes",
        contract="CDI",
        url="https://fr.linkedin.com/jobs/25",
        score=0.65,
    ),
]


def route_request(route):
    global prefs, refresh_count
    req = route.request
    path = urlsplit(req.url).path
    if path in ["/offres", "/favoris", "/offres/detail", "/accueil", "/metiers"]:
        return route.fulfill(path="frontend/dist/index.html")
    if path.startswith("/assets/"):
        return route.fulfill(path=Path("frontend/dist/assets") / Path(path).name)
    if path == "/offers/preferences":
        if req.method == "PUT":
            data = req.post_data_json
            assert data.pop("previous_sites") == prefs["sites"]
            prefs = dict(data, sources=sites)
        return route.fulfill(json=prefs)
    if path == "/offers/favorites":
        if req.method == "POST":
            favorites.append(dict(id=1, offer=req.post_data_json))
            return route.fulfill(json=favorites[-1])
        return route.fulfill(json=favorites)
    if path == "/offers/favorites/1" and req.method == "DELETE":
        favorites.clear()
        return route.fulfill(status=204)
    if path == "/offers/refresh":
        refresh_count += 1
        return route.fulfill(json=dict(count=2))
    if path == "/offers/import":
        return route.fulfill(
            body="\n".join(
                [
                    json.dumps(dict(type="job", job=job)),
                    json.dumps(dict(type="done", count=1)),
                ]
            )
            + "\n",
            content_type="application/x-ndjson",
        )
    if path == "/offers/weekly":
        return route.fulfill(
            json=[
                dict(url=u, pending=False, updated=None, failed=False, jobs=[job])
                for u in prefs["sites"]
            ]
        )
    if path == "/offers/results":
        assert "all_jobs=true" in req.url
    return route.fulfill(
        json={
            "/offers/results": dict(ready=True, jobs=jobs),
            "/auth/session": account,
            "/offers/cv-source": dict(active_stamp="test"),
            "/cv/results": dict(ready=True, jobs=jobs, occupations=[]),
        }.get(path, {})
    )


if __name__ == "__main__":
    Path("logs").mkdir(exist_ok=True)
    with sync_playwright() as p:
        b = p.chromium.launch(executable_path=os.getenv("CHROMIUM_EXECUTABLE"))
        for width in [1440, 390, 320]:
            prefs = dict(
                sources=sites,
                days=0,
                sites=[],
                locations=[],
                contracts=[],
                workplaces=[],
            )
            favorites = []
            refresh_count = 0
            page = b.new_page(viewport=dict(width=width, height=845))
            page.set_default_timeout(6000)
            page.route("**/*", route_request)
            errors = []
            page.on("pageerror", lambda e: errors.append(str(e)))
            page.add_init_script(
                "localStorage.setItem('jobmatch-session',JSON.stringify("
                + json.dumps(account)
                + "))"
            )
            page.goto("http://localhost:5173/offres")

            def button(label):
                return page.get_by_role("button", name=label, exact=True)

            def fit():
                assert page.evaluate(
                    "document.documentElement.scrollWidth <= window.innerWidth"
                )

            cards = page.locator("article")
            expect(cards).to_have_count(2)
            expect(cards.first.locator('a[target="_blank"]')).to_have_count(2)
            fit()
            page.screenshot(path="logs/ui-offres-" + str(width) + ".png")
            button("Mes préférences").click()
            dialog = page.get_by_role("dialog")
            expect(dialog.get_by_role("checkbox")).to_have_count(21)
            dialog.get_by_placeholder("Rabat, Casablanca, Paris").fill("Rabat, Paris")
            dialog.get_by_label("Stage", exact=True).check()
            dialog.get_by_label("Hybride", exact=True).check()
            dialog.get_by_label("HelloWork").check()
            dialog.get_by_label("LinkedIn Maroc").check()
            dialog.locator("select").select_option("7")
            assert dialog.evaluate("e=> e.scrollWidth<=e.clientWidth")
            page.screenshot(path="logs/ui-prefs-" + str(width) + ".png")
            button("Enregistrer").click()
            expect(cards).to_have_count(1)
            assert prefs["days"] == 7 and len(prefs["sites"]) == 2
            button("Actualiser mes offres").click()
            expect(page.get_by_text("Mise à jour des sites demandée.")).to_be_visible()
            assert refresh_count == 1
            button("Toutes les offres").click()
            expect(cards).to_have_count(2)
            page.get_by_placeholder("Poste, entreprise, compétence...").fill("Manager")
            expect(cards).to_have_count(1)
            expect(cards).to_contain_text("Product Manager")
            page.reload()
            expect(cards).to_have_count(1)
            expect(cards).to_contain_text("Data Analyst")
            if width < 1024:
                button("Filtres (4)").click()
            button("Sites · Sites (2)").click()
            page.get_by_role("checkbox", name="hellowork.com").uncheck()
            page.get_by_role("checkbox", name="ma.linkedin.com").uncheck()
            page.keyboard.press("Escape")
            button("Réinitialiser les filtres").click()
            expect(cards).to_have_count(2)
            button("Pour vous").click()
            expect(cards).to_have_count(1)
            fit()
            button("Ajouter aux favoris · Data Analyst").click()
            expect(button("Retirer des favoris · Data Analyst")).to_be_visible()
            page.get_by_role("link", name="Favoris").click()
            page.reload()
            expect(cards).to_have_count(1)
            page.get_by_role(
                "link", name="Voir le détail de l’offre Data Analyst"
            ).click()
            expect(page.locator('article a[target="_blank"]')).to_have_count(2)
            fit()
            button("Retirer des favoris · Data Analyst").click()
            expect(button("Ajouter aux favoris · Data Analyst")).to_be_visible()
            page.get_by_role("link", name="Mes offres").click()
            expect(cards).to_have_count(1)
            button("Analyser une offre").click()
            page.locator("#offer-link").fill(job["url"])
            button("Analyser").click()
            button("Retirer de mes imports").click()
            expect(cards).to_have_count(2)
            page.get_by_role("link", name="Accueil").click()
            expect(cards).to_have_count(2)
            page.get_by_role("link", name="Tous les métiers").click()
            expect(
                page.get_by_role("heading", name="Métiers recommandés")
            ).to_be_visible()
            page.get_by_role("link", name="Mes offres").click()
            button("Mes préférences").click()
            for checkbox in (
                dialog.locator("fieldset").last.get_by_role("checkbox").all()
            ):
                if checkbox.is_enabled() and not checkbox.is_checked():
                    checkbox.check()
            expect(
                dialog.locator("fieldset").last.locator("input:disabled")
            ).to_have_count(3)
            button("Annuler").click()
            assert len(prefs["sites"]) == 2
            assert not errors, errors
            page.close()
            print("OK", width)
        b.close()
