"""Lecture des annonces d'un site à partir de son lien (pages publiques).

`read_site` : la page est lue, puis chaque annonce trouvée est lue à son tour.
Trois méthodes, essayées dans l'ordre jusqu'à trouver des annonces :
  1. lecture directe (HTTP) ;
  2. navigateur Playwright (Chromium), pour les pages qui s'affichent avec du JavaScript ;
  3. Firecrawl, quand FIRECRAWL_API_KEY est définie.
Pour chaque méthode : annonces structurées (JobPosting, JSON-LD) de la page, sinon liens qui
ressemblent à des annonces du même site lus un par un, sinon la page elle-même.
Le fichier robots.txt du site est respecté, et seules les adresses publiques sont ouvertes
(y compris pour les requêtes du navigateur).
"""

from __future__ import annotations

import html
import ipaddress
import json
import os
import re
import socket
import ssl
import threading
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from concurrent.futures import TimeoutError as FuturesTimeout
from pathlib import Path
from urllib.parse import urldefrag, urljoin, urlparse
from urllib.robotparser import RobotFileParser

import requests
from bs4 import BeautifulSoup
from requests.adapters import HTTPAdapter

USER_AGENT = "Mozilla/5.0 (compatible; JobMatchBot/1.0; projet etudiant)"
SITE_LIMIT = 20
BROWSER_LIMIT = 10
FIRECRAWL_PAGES = 8
BROWSER_TIMEOUT_MS = 25000
LOGIN_WAIT_SECONDS = 300
# Profil du navigateur (cookies de connexion) : local à ta machine, jamais committé.
PROFILE_DIR = Path(__file__).resolve().parent.parent / ".browser_profile"
# Dossier stable des navigateurs Playwright (hors cache temporaire Cursor).
STABLE_BROWSERS = Path(os.environ.get("LOCALAPPDATA") or "") / "ms-playwright"


def _use_stable_browsers_path() -> None:
    """Évite le cache temporaire Cursor : Chromium y disparaît et force une réinstallation."""
    current = (os.environ.get("PLAYWRIGHT_BROWSERS_PATH") or "").replace("\\", "/").lower()
    if not current:
        return
    unstable = "cursor-sandbox-cache" in current or "/temp/" in current or "/tmp/" in current
    if not unstable:
        return
    if STABLE_BROWSERS.exists():
        os.environ["PLAYWRIGHT_BROWSERS_PATH"] = str(STABLE_BROWSERS)
    else:
        os.environ.pop("PLAYWRIGHT_BROWSERS_PATH", None)
LISTING_LINKS = 8
MAX_CANDIDATES = 30
CRAWL_WORKERS = 5
CRAWL_SECONDS = 45
MAX_BYTES = 2_000_000
MAX_REDIRECTS = 5
MIN_TEXT = 80
MIN_UNSTRUCTURED = 400
MAX_TEXT = 8000
ALLOWED_PORTS = {None, 80, 443}
JSON_LD_TYPE = "JobPosting"
BLOCK_TAGS = ["p", "div", "section", "article", "ul", "ol", "tr", "h1", "h2", "h3", "h4", "h5", "h6"]
REMOVED_TAGS = ["script", "style", "noscript", "nav", "header", "footer", "aside", "form", "svg", "iframe"]


class OfferImportError(Exception):
    """Message prêt à être montré à l'utilisateur."""


def normalize_url(value: str) -> str:
    url = (value or "").strip()
    if not url or len(url) > 2000 or re.search(r"\s", url):
        raise OfferImportError("Le lien n'est pas valide.")
    if not re.match(r"^https?://", url, re.IGNORECASE):
        url = "https://" + url
    return url


def check_public(url: str) -> None:
    """Refuse les liens vers le réseau interne : le serveur ne doit ouvrir que des sites publics."""
    parsed = urlparse(url)
    if parsed.scheme not in {"http", "https"} or not parsed.hostname:
        raise OfferImportError("Le lien doit commencer par http:// ou https://.")
    try:
        port = parsed.port
    except ValueError as exc:
        raise OfferImportError("Le lien n'est pas valide.") from exc
    if port not in ALLOWED_PORTS:
        raise OfferImportError("Ce lien n'est pas autorisé.")
    try:
        addresses = {info[4][0] for info in socket.getaddrinfo(parsed.hostname, port or 443)}
    except socket.gaierror as exc:
        raise OfferImportError("Ce site est introuvable. Vérifie le lien.") from exc
    for address in addresses:
        if not ipaddress.ip_address(address.split("%")[0]).is_global:
            raise OfferImportError("Ce lien n'est pas autorisé.")


class _SystemStoreAdapter(HTTPAdapter):
    """Vérifie les certificats avec le magasin du système (antivirus ou proxy qui réécrit le HTTPS)."""

    def init_poolmanager(self, *args, **kwargs):
        import truststore

        kwargs["ssl_context"] = truststore.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
        super().init_poolmanager(*args, **kwargs)


def _request(method: str, url: str, **kwargs) -> requests.Response:
    """Requête normale ; si le certificat n'est pas reconnu, nouvel essai avec le magasin du système."""
    try:
        return requests.request(method, url, **kwargs)
    except requests.exceptions.SSLError:
        session = requests.Session()
        session.mount("https://", _SystemStoreAdapter())
        return session.request(method, url, **kwargs)


def _download(url: str) -> tuple[str, str]:
    """Télécharge la page en suivant les redirections, en vérifiant chaque adresse."""
    for _ in range(MAX_REDIRECTS + 1):
        check_public(url)
        try:
            response = _request(
                "GET",
                url,
                headers={"User-Agent": USER_AGENT, "Accept-Language": "fr,en;q=0.8"},
                timeout=(5, 20),
                allow_redirects=False,
                stream=True,
            )
        except (requests.RequestException, ImportError) as exc:
            raise OfferImportError("Le site ne répond pas.") from exc
        with response:
            if response.status_code in {301, 302, 303, 307, 308} and response.headers.get("Location"):
                url = urljoin(url, response.headers["Location"])
                continue
            if response.status_code >= 400:
                raise OfferImportError(f"Le site a refusé l'accès (code {response.status_code}).")
            content = b""
            for chunk in response.iter_content(65536):
                content += chunk
                if len(content) > MAX_BYTES:
                    break
            encoding = response.encoding or response.apparent_encoding or "utf-8"
            return url, content.decode(encoding, errors="replace")
    raise OfferImportError("Trop de redirections.")


def html_to_text(markup: str) -> str:
    """Texte lisible : paragraphes sur des lignes séparées, puces `- ` pour les listes."""
    if "&lt;" in markup and "<" not in markup:
        markup = html.unescape(markup)
    soup = BeautifulSoup(markup, "html.parser")
    for tag in soup.find_all(REMOVED_TAGS):
        tag.decompose()
    for br in soup.find_all("br"):
        br.replace_with("\n")
    for item in soup.find_all("li"):
        item.insert_before("\n- ")
    for tag in soup.find_all(BLOCK_TAGS + ["li"]):
        tag.append("\n")
    return _tidy(soup.get_text())


def _tidy(text: str) -> str:
    text = text.replace("\u00a0", " ")
    lines = [re.sub(r"[ \t\r\f\v]+", " ", line).strip() for line in text.split("\n")]
    lines = [line for line in lines if line != "-"]
    text = "\n".join(lines)
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text.strip()


def _markdown_to_text(markdown: str) -> str:
    text = re.sub(r"!\[[^\]]*\]\([^)]*\)", "", markdown)
    text = re.sub(r"\[([^\]]*)\]\([^)]*\)", r"\1", text)
    return _tidy(text)


def _text(value) -> str:
    return re.sub(r"\s+", " ", html.unescape(str(value or ""))).strip()


def _job_postings(soup: BeautifulSoup) -> list[dict]:
    """Toutes les annonces JobPosting de la page, y compris dans un @graph ou une liste."""
    found: list[dict] = []

    def walk(node) -> None:
        if isinstance(node, list):
            for item in node:
                walk(item)
        elif isinstance(node, dict):
            kind = node.get("@type")
            kinds = kind if isinstance(kind, list) else [kind]
            if JSON_LD_TYPE in kinds:
                found.append(node)
                return
            for value in node.values():
                if isinstance(value, (dict, list)):
                    walk(value)

    for script in soup.find_all("script", type="application/ld+json"):
        try:
            walk(json.loads(script.string or script.get_text() or "", strict=False))
        except ValueError:
            continue
    return found


def _job_posting(soup: BeautifulSoup) -> dict | None:
    postings = _job_postings(soup)
    return postings[0] if postings else None


def _organization(value) -> tuple[str, str]:
    if isinstance(value, list) and value:
        value = value[0]
    if isinstance(value, dict):
        logo = value.get("logo")
        if isinstance(logo, dict):
            logo = logo.get("url")
        logo = str(logo or "")
        return _text(value.get("name")), logo if logo.startswith("http") else ""
    return _text(value), ""


def _place(value) -> str:
    if isinstance(value, list) and value:
        value = value[0]
    if isinstance(value, dict):
        address = value.get("address", value)
        if isinstance(address, dict):
            country = address.get("addressCountry")
            if isinstance(country, dict):
                country = country.get("name")
            parts = [address.get("addressLocality"), address.get("addressRegion"), country]
            return ", ".join(_text(part) for part in parts if part)
        return _text(address)
    return _text(value)


def _salary(value) -> str:
    if not isinstance(value, dict):
        return ""
    amount = value.get("value")
    currency = _text(value.get("currency"))
    unit = ""
    if isinstance(amount, dict):
        unit = _text(amount.get("unitText"))
        low, high, single = amount.get("minValue"), amount.get("maxValue"), amount.get("value")
        figure = f"{low} - {high}" if low and high else str(single or low or high or "")
    else:
        figure = str(amount or "")
    label = " ".join(part for part in [figure, currency] if part)
    return f"{label} / {unit.lower()}" if label and unit else label


def _meta(soup: BeautifulSoup, *names: str) -> str:
    for name in names:
        tag = soup.find("meta", attrs={"property": name}) or soup.find("meta", attrs={"name": name})
        if tag and tag.get("content"):
            return _text(tag["content"])
    return ""


def _short_title(title: str) -> str:
    return title.split(" | ")[0].strip()


def _page_from_posting(posting: dict, url: str) -> dict:
    """Une annonce lue dans ses données structurées, sans texte de secours."""
    company, logo = _organization(posting.get("hiringOrganization"))
    employment = posting.get("employmentType")
    if isinstance(employment, list):
        employment = " ".join(str(item) for item in employment)
    remote = True if "TELECOMMUTE" in str(posting.get("jobLocationType") or "").upper() else None
    own_url = str(posting.get("url") or "").strip()
    description = html_to_text(str(posting["description"])) if posting.get("description") else ""
    return {
        "title": _short_title(_text(posting.get("title"))),
        "company": company,
        "location": _place(posting.get("jobLocation")),
        "description": description[:MAX_TEXT],
        "posted_date": str(posting.get("datePosted") or ""),
        "job_type": _text(employment),
        "remote": remote,
        "salary": _salary(posting.get("baseSalary")),
        "logo": logo,
        "url": urljoin(url, own_url) if own_url else url,
        "structured": True,
    }


def page_from_html(markup: str, url: str) -> dict:
    """Une page = une annonce : données structurées d'abord, texte de la page en secours."""
    soup = BeautifulSoup(markup, "html.parser")
    posting = _job_posting(soup)
    page = _page_from_posting(posting, url) if posting else {
        "title": "",
        "company": "",
        "location": "",
        "description": "",
        "posted_date": "",
        "job_type": "",
        "remote": None,
        "salary": "",
        "logo": "",
        "structured": False,
    }
    page["url"] = url

    if not page["title"]:
        heading = soup.find("h1")
        title = _meta(soup, "og:title", "twitter:title") or (_text(heading.get_text()) if heading else "")
        if not title and soup.title:
            title = _text(soup.title.get_text())
        page["title"] = _short_title(title)
    if len(page["description"]) < MIN_TEXT:
        container = soup.find("main") or soup.find("article") or soup.body or soup
        page["description"] = html_to_text(str(container))[:MAX_TEXT]
    if len(page["description"]) < MIN_TEXT:
        page["description"] = _meta(soup, "og:description", "description")[:MAX_TEXT]
    return page


def page_from_firecrawl(url: str) -> dict | None:
    key = os.getenv("FIRECRAWL_API_KEY", "").strip()
    if not key:
        return None
    try:
        response = _request(
            "POST",
            "https://api.firecrawl.dev/v1/scrape",
            headers={"Authorization": f"Bearer {key}"},
            json={"url": url, "formats": ["markdown"], "onlyMainContent": True},
            timeout=60,
        )
        if response.status_code != 200:
            return None
        data = (response.json() or {}).get("data") or {}
    except (requests.RequestException, ImportError, ValueError):
        return None
    metadata = data.get("metadata") or {}
    title = _text(metadata.get("ogTitle") or metadata.get("title"))
    markdown = str(data.get("markdown") or "")
    linked = re.findall(r"\]\((https?://[^)\s]+)\)", markdown)
    return {
        "title": _short_title(title),
        "company": "",
        "location": "",
        "description": _markdown_to_text(markdown)[:MAX_TEXT],
        "listing": len(candidate_links(linked, url, limit=50)) >= LISTING_LINKS,
        "posted_date": "",
        "job_type": "",
        "remote": None,
        "salary": "",
        "logo": "",
        "url": url,
        "structured": False,
    }


BLOCKED_PAGE = re.compile(
    r"access denied|forbidden|just a moment|attention required|captcha|verify you are human|"
    r"are you a robot|unusual traffic|pardon our interruption|enable javascript|request blocked|"
    r"accès refusé|acces refuse|vérification de sécurité",
    re.IGNORECASE,
)


LOGIN_TITLE = re.compile(
    r"^\s*(sign in|sign up|log in|login|connexion|se connecter|inscription|créer un compte)\b", re.IGNORECASE
)


BLOCKED_TITLE = re.compile(
    r"blocked|access denied|forbidden|just a moment|attention required|captcha|accès refusé|acces refuse|"
    r"could not be satisfied|request blocked|\b403\b",
    re.IGNORECASE,
)


def _blocked_title(markup: str) -> bool:
    """Page de refus ou de contrôle anti-robot, d'après son titre seulement (le reste du HTML est trop variable)."""
    title = BeautifulSoup(markup, "html.parser").title
    return bool(title and BLOCKED_TITLE.search(title.get_text()))


def _blocked(page: dict) -> bool:
    """Page d'erreur, de connexion ou de contrôle anti-robot prise pour une annonce."""
    if LOGIN_TITLE.search(page["title"]):
        return True
    return bool(BLOCKED_PAGE.search(f"{page['title']} {page['description'][:300]}"))


def _usable(page: dict | None) -> bool:
    """Titre et texte suffisants. Sans données d'annonce, il faut un vrai texte (pas une page de rubrique)."""
    if not page or not page["title"] or _blocked(page):
        return False
    minimum = MIN_TEXT if page.get("structured") else MIN_UNSTRUCTURED
    return len(page["description"]) >= minimum


def read_offer(link: str) -> dict:
    """Retourne titre, entreprise, lieu, description, etc. d'une annonce publique."""
    url = normalize_url(link)
    check_public(url)
    page = None
    try:
        final_url, markup = _download(url)
        page = page_from_html(markup, final_url)
    except OfferImportError:
        page = None
    if not _usable(page):
        fallback = page_from_firecrawl(url)
        if _usable(fallback):
            page = fallback
    if not _usable(page):
        raise OfferImportError(
            "Impossible de lire cette annonce : le site bloque l'accès automatique. "
            "Ouvre-la sur le site et colle son texte à la place."
        )
    return page


# --- Lecture d'un site entier -------------------------------------------------------------

JOB_PATH = re.compile(
    r"(job|jobs|offre|offres|emploi|emplois|annonce|besoin|career|careers|carriere|carrieres|vacanc|recrut|poste|"
    r"position|opening|stelle|vacature)",
    re.IGNORECASE,
)
SKIP_PATH = re.compile(
    r"\.(pdf|jpe?g|png|gif|svg|webp|zip|docx?|css|js|xml)$|"
    r"/(login|signin|signup|register|account|cart|privacy|terms|cookies?|contact|about|blog|press|faq|help)(/|$)",
    re.IGNORECASE,
)
LISTING_WORDS = {"job", "jobs", "offre", "offres", "emploi", "emplois", "career", "careers", "search", "annonces"}
JOB_ID_QUERY = re.compile(r"[?&](jk|jobid|job_id|jid|id)=\w{6,}", re.IGNORECASE)
REFERENCE_PATH = re.compile(r"/[A-Za-z]{2,6}-\d{4}-\d{3,}(/|$)")
JOB_WORDS = re.compile(
    r"postuler|candidat|poste|profil|mission|responsabilit|requirements|apply|qualifications|salaire|salary|"
    r"\bcdi\b|\bcdd\b|stage|exp[ée]rience",
    re.IGNORECASE,
)


def _site(url: str) -> str:
    host = (urlparse(url).hostname or "").lower()
    return host[4:] if host.startswith("www.") else host


def _job_wording(text: str) -> bool:
    """Une page sans données d'annonce doit au moins parler comme une annonce."""
    return len({match.lower() for match in JOB_WORDS.findall(text)}) >= 2


def candidate_links(hrefs, base_url: str, limit: int = MAX_CANDIDATES, relaxed: bool = False) -> list[str]:
    """Liens du même site qui ressemblent à une annonce (identifiant ou long titre dans l'adresse).

    `relaxed` accepte aussi les adresses sans mot comme « job » ou « emploi », mais demande alors un
    identifiant d'au moins 5 chiffres ou un long titre ; les pages sont ensuite vérifiées une à une.
    """
    host = _site(base_url)
    base = urldefrag(base_url)[0].rstrip("/")
    scores: dict[str, int] = {}
    for href in hrefs:
        link = urldefrag(urljoin(base_url, str(href).strip()))[0]
        parsed = urlparse(link)
        if parsed.scheme not in {"http", "https"} or _site(link) != host or link.rstrip("/") == base:
            continue
        if SKIP_PATH.search(parsed.path):
            continue
        target = f"{parsed.path}?{parsed.query}"
        if not relaxed and not JOB_PATH.search(target):
            continue
        last = parsed.path.rstrip("/").split("/")[-1]
        long_slug = len(last) >= 12 and ("-" in last or "_" in last)
        score = 0
        if re.search(r"\d{4,}", target):
            score += 2
        if long_slug:
            score += 2
        if re.search(r"/(jobs?|offres?|emplois?|viewjob|job-detail|offre-emploi)/[^/]{6,}", parsed.path, re.IGNORECASE):
            score += 3  # /jobs/<annonce> : plus probable qu'une page de ville ou de rubrique
        if re.search(r"/companies/[^/]+/jobs/[^/?#]{6,}", parsed.path, re.IGNORECASE):
            score += 4  # Welcome to the Jungle : /companies/<entreprise>/jobs/<slug>
        if JOB_ID_QUERY.search(target):
            score += 2
        if REFERENCE_PATH.search(parsed.path):
            score += 3  # référence d'annonce du type BES-2026-1234567
        # WTTJ utilise souvent des tirets bas (slug_ville) : on les accepte en mode assoupli.
        if relaxed and not (
            re.search(r"\d{5,}", target)
            or (len(last) >= 15 and (last.count("-") >= 2 or "_" in last))
        ):
            score = 0
        if last.lower() in LISTING_WORDS:
            score = 0
        if score > 0:
            scores[link] = max(scores.get(link, 0), score)
    return sorted(scores, key=lambda link: -scores[link])[:limit]


def page_links_from_firecrawl(url: str) -> list[str]:
    key = os.getenv("FIRECRAWL_API_KEY", "").strip()
    if not key:
        return []
    try:
        response = _request(
            "POST",
            "https://api.firecrawl.dev/v1/scrape",
            headers={"Authorization": f"Bearer {key}"},
            json={"url": url, "formats": ["links"]},
            timeout=60,
        )
        if response.status_code != 200:
            return []
        links = ((response.json() or {}).get("data") or {}).get("links") or []
    except (requests.RequestException, ImportError, ValueError):
        return []
    return [link for link in links if isinstance(link, str)]


def _robots(url: str) -> RobotFileParser | None:
    """robots.txt du site ; en cas d'échec de lecture, tout est permis."""
    parsed = urlparse(url)
    robots_url = f"{parsed.scheme}://{parsed.netloc}/robots.txt"
    try:
        check_public(robots_url)
        response = _request("GET", robots_url, headers={"User-Agent": USER_AGENT}, timeout=(5, 10))
    except (OfferImportError, requests.RequestException, ImportError):
        return None
    if response.status_code != 200:
        return None
    parser = RobotFileParser()
    parser.parse(response.text.splitlines())
    return parser


def _allowed(robots: RobotFileParser | None, url: str) -> bool:
    return robots is None or robots.can_fetch(USER_AGENT, url)


def _looks_like_offer(page: dict, url: str) -> bool:
    """Une page seule n'est une annonce que si elle a des données d'annonce ou une adresse d'annonce."""
    parsed = urlparse(url)
    return bool(page.get("structured") or JOB_PATH.search(f"{parsed.path}?{parsed.query}"))


def _is_listing(markup: str, url: str) -> bool:
    """Une page qui renvoie vers beaucoup d'annonces est une liste (page de ville, de métier...)."""
    hrefs = re.findall(r"""href=["']([^"']+)""", markup)
    return len(candidate_links(hrefs, url, limit=50)) >= LISTING_LINKS


def _single_offer(page: dict, url: str, markup: str | None = None) -> bool:
    """Page prise comme annonce unique : données d'annonce, ou texte qui parle comme une annonce."""
    if not (_usable(page) and _looks_like_offer(page, url)) or page.get("listing"):
        return False
    if page.get("structured"):
        return True
    if markup is not None and _is_listing(markup, url):
        return False
    return _job_wording(page["description"])


# --- Navigateur (Playwright) pour les pages qui s'affichent avec du JavaScript -------------


class Renderer:
    """Chromium sans interface. Les requêtes vers des adresses non publiques sont bloquées."""

    def __init__(self, headed: bool = False) -> None:
        self._headed = headed  # True : fenêtre visible, pour que l'utilisateur se connecte
        self._pw = None
        self._browser = None
        self._context = None
        self._page = None  # onglet connecté (fenêtre visible), réutilisé pour la lecture
        self.last_state: dict = {}  # dernière page vue pendant la connexion (adresse, titre)
        self._hosts: dict[str, bool] = {}

    def __enter__(self) -> "Renderer":
        from playwright.sync_api import sync_playwright

        _use_stable_browsers_path()
        self._pw = sync_playwright().start()
        try:
            # Profil persistant : une connexion faite une fois reste valable pour les lectures suivantes.
            PROFILE_DIR.mkdir(exist_ok=True)
            self._context = self._pw.chromium.launch_persistent_context(
                user_data_dir=str(PROFILE_DIR),
                headless=not self._headed,
                locale="fr-FR",
            )
            self._context.route("**/*", self._guard)
        except Exception:
            self.__exit__(None, None, None)
            raise
        return self

    def __exit__(self, *exc) -> None:
        for closer in (
            getattr(self._context, "close", None),
            getattr(self._browser, "close", None),
            getattr(self._pw, "stop", None),
        ):
            try:
                if closer:
                    closer()
            except Exception:
                pass
        self._pw = self._browser = self._context = self._page = None

    def _guard(self, route) -> None:
        url = route.request.url
        if urlparse(url).scheme not in {"http", "https"}:
            route.continue_()
            return
        if route.request.resource_type in {"image", "media", "font"}:
            route.abort()
            return
        host = urlparse(url).hostname or ""
        if host not in self._hosts:
            try:
                check_public(url)
                self._hosts[host] = True
            except OfferImportError:
                self._hosts[host] = False
        if self._hosts[host]:
            route.continue_()
        else:
            route.abort()

    def hide_window(self) -> None:
        """Réduit la fenêtre visible en icône, sans la fermer : la session de connexion reste active."""
        if self._page is None:
            return
        try:
            client = self._context.new_cdp_session(self._page)
            window = client.send("Browser.getWindowForTarget")
            client.send(
                "Browser.setWindowBounds",
                {"windowId": window["windowId"], "bounds": {"windowState": "minimized"}},
            )
        except Exception:  # la lecture continue même si la fenêtre reste visible
            pass

    def get(self, url: str) -> tuple[str, str]:
        # Après une connexion, on réutilise l'onglet connecté : sinon chaque annonce ouvrait une nouvelle fenêtre.
        reuse = self._page is not None and not self._page.is_closed()
        page = self._page if reuse else self._context.new_page()
        try:
            page.goto(url, wait_until="domcontentloaded", timeout=BROWSER_TIMEOUT_MS)
            _settle(page)
            page.mouse.wheel(0, 4000)  # déclenche les listes qui se chargent au défilement
            page.wait_for_timeout(700)
            return page.url, page.content()
        finally:
            if not reuse:
                page.close()

    def read_listing(self, url: str) -> tuple[str, str]:
        """Relit la liste déjà ouverte après connexion : scroll + attente des cartes, sans perdre la session."""
        page = self._page
        if page is None or page.is_closed():
            return self.get(url)
        current_path = urlparse(page.url).path.rstrip("/")
        target_path = urlparse(url).path.rstrip("/")
        if current_path != target_path:
            page.goto(url, wait_until="domcontentloaded", timeout=BROWSER_TIMEOUT_MS)
        _settle(page)
        for _ in range(8):
            page.mouse.wheel(0, 2800)
            page.wait_for_timeout(500)
        try:
            page.wait_for_function(
                "() => document.querySelectorAll("
                "'a[href*=\"/jobs/\"], a[href*=\"/offres/\"], a[href*=\"/emploi\"]').length > 0",
                timeout=15000,
            )
        except Exception:
            pass
        page.wait_for_timeout(500)
        return page.url, page.content()

    def job_hrefs(self) -> list[str]:
        """Tous les liens visibles (Playwright résout les href relatifs, utile pour les apps React)."""
        if self._page is None or self._page.is_closed():
            return []
        try:
            return self._page.eval_on_selector_all(
                "a[href]",
                "els => els.map(e => e.href).filter(Boolean)",
            )
        except Exception:
            return []

    def wait_for_sign_in(self, url: str, timeout: int = LOGIN_WAIT_SECONDS) -> bool:
        """Ouvre `url` dans la fenêtre visible et attend que l'utilisateur se connecte lui-même.

        L'application ne saisit ni identifiant ni mot de passe. Elle regarde seulement si la
        page de connexion a disparu. Retourne False si la fenêtre est fermée ou si le délai est dépassé.
        """
        page = self._context.new_page()
        self._page = page  # gardée ouverte : la lecture qui suit se fait dans cet onglet
        page.goto(url, wait_until="domcontentloaded", timeout=BROWSER_TIMEOUT_MS)
        deadline = time.monotonic() + timeout
        stable = 0  # observations consécutives « hors connexion » : une redirection ne doit pas compter
        while time.monotonic() < deadline:
            time.sleep(2)
            if page.is_closed():
                return False
            try:
                _settle(page)
                markup = page.content()
                address = page.url
            except Exception:  # page en cours de redirection
                stable = 0
                continue
            self.last_state = {"url": address, "title": _page_title(markup), "login": _login_wall(markup)}
            if _blocked_title(markup):
                raise OfferImportError(
                    "Le site refuse le navigateur utilisé par l'application (page d'accès refusé). "
                    "L'application ne contourne pas cette protection. Colle le texte d'une annonce à la place."
                )
            if _login_wall(markup) or LOGIN_ADDRESS.search(address):
                stable = 0
                continue
            stable += 1
            if stable >= 2:
                return True
        return False


LOGIN_ADDRESS = re.compile(r"sign[-_]?in|log[-_]?in|authenticat|connexion|connect", re.IGNORECASE)


def _page_title(markup: str) -> str:
    soup = BeautifulSoup(markup, "html.parser")
    return soup.title.get_text(strip=True) if soup.title else ""


def _settle(page) -> None:
    """Attend la fin du chargement et des écrans « Chargement en cours… »."""
    try:
        page.wait_for_load_state("networkidle", timeout=6000)
    except Exception:
        pass
    try:
        page.wait_for_function(
            "() => !/chargement en cours|loading/i.test(document.body ? document.body.innerText : '')",
            timeout=8000,
        )
    except Exception:
        pass



def _open_renderer(headed: bool = False) -> Renderer | None:
    try:
        import playwright.sync_api  # noqa: F401
    except ImportError:
        return None
    return Renderer(headed=headed)


# --- Parcours d'un site ---------------------------------------------------------------------


def _read_detail(url: str, robots: RobotFileParser | None, fetch=None, relaxed: bool = False) -> dict | None:
    fetch = fetch or _download
    if not _allowed(robots, url):
        return None
    try:
        final_url, markup = fetch(url)
    except Exception:  # site qui refuse, navigateur indisponible, délai dépassé...
        return None
    page = page_from_html(markup, final_url)
    if not _usable(page):
        return None
    if not page["structured"] and _is_listing(markup, final_url):
        return None
    if relaxed and not (page["structured"] or _job_wording(page["description"])):
        return None
    return page


def _crawl(links: list[str], reader, limit: int, parallel: bool = True) -> list[dict]:
    """Lit les pages d'annonces avec `reader`, dans un temps maximum pour tout le site."""
    pages: list[dict] = []
    seen: set[str] = set()

    def keep(page: dict | None) -> None:
        if page and page["url"] not in seen:
            seen.add(page["url"])
            pages.append(page)

    if not parallel:
        deadline = time.monotonic() + CRAWL_SECONDS
        for link in links:
            if len(pages) >= limit or time.monotonic() > deadline:
                break
            keep(reader(link))
        return pages

    pool = ThreadPoolExecutor(max_workers=CRAWL_WORKERS)
    try:
        futures = [pool.submit(reader, link) for link in links]
        try:
            for future in as_completed(futures, timeout=CRAWL_SECONDS):
                keep(future.result())
                if len(pages) >= limit:
                    break
        except FuturesTimeout:
            pass
    finally:
        pool.shutdown(wait=False, cancel_futures=True)
    return pages


LOGIN_HINT = re.compile(
    r"connex|connect|reconnect|sign[\s-]?in|log[\s-]?in|login|authentif|mot de passe|password|identifiant",
    re.IGNORECASE,
)


def _login_wall(markup: str) -> bool:
    """Page de connexion : un champ mot de passe, et des mots de connexion dans le titre, le H1 ou le formulaire.

    Valable pour n'importe quel site : le texte du formulaire compte autant que le titre.
    """
    soup = BeautifulSoup(markup, "html.parser")
    password = soup.find("input", attrs={"type": "password"})
    if password is None:
        return False
    heading = soup.find("h1")
    title = soup.title.get_text() if soup.title else ""
    # Le texte du formulaire peut être plusieurs niveaux au-dessus du champ (sites à composants).
    form_text = ""
    node = password.parent
    for _ in range(5):
        if node is None or node.name == "body":
            break
        if LOGIN_HINT.search(node.get_text(" ", strip=True)):
            form_text = node.get_text(" ", strip=True)
            break
        node = node.parent
    return bool(LOGIN_HINT.search(f"{title} {heading.get_text() if heading else ''} {form_text}"))


def _scan(
    url: str,
    fetch,
    robots: RobotFileParser | None,
    limit: int,
    parallel: bool,
    seen: list | None = None,
    errors: list | None = None,
) -> tuple[list[dict], int, str]:
    """Une passe avec une méthode de lecture : annonces structurées, liens d'annonces, puis page seule."""
    try:
        final_url, markup = fetch(url)
    except Exception as exc:
        if errors is not None:
            errors.append(str(exc))
        return [], 0, url
    if seen is not None:
        seen.append(markup)
    soup = BeautifulSoup(markup, "html.parser")
    postings = [_page_from_posting(posting, final_url) for posting in _job_postings(soup)]
    pages = [item for item in postings if item["title"] and len(item["description"]) >= 40]
    if pages:
        return pages[:limit], len(pages), final_url

    hrefs = [a["href"] for a in soup.find_all("a", href=True)]
    links = candidate_links(hrefs, final_url)
    pages = _crawl(links, lambda link: _read_detail(link, robots, fetch), limit, parallel)
    if not pages:
        links = [link for link in candidate_links(hrefs, final_url, relaxed=True) if link not in links]
        pages = _crawl(links, lambda link: _read_detail(link, robots, fetch, relaxed=True), limit, parallel)
    # Des pages avec données d'annonce valent mieux que de simples pages de texte (villes, rubriques).
    pages = [page for page in pages if page["structured"]] or pages
    if not pages:
        page = page_from_html(markup, final_url)
        if _single_offer(page, final_url, markup):
            pages = [page]
    return pages, len(links) or len(pages), final_url


def _firecrawl_pass(url: str, robots: RobotFileParser | None, limit: int) -> tuple[list[dict], int]:
    """Firecrawl donne les liens de la page ; chaque annonce est lue en direct, ou par Firecrawl si elle bloque."""
    hrefs = page_links_from_firecrawl(url)
    relaxed = False
    links = candidate_links(hrefs, url)
    if not links:
        relaxed = True
        links = candidate_links(hrefs, url, relaxed=True)
    budget = {"left": FIRECRAWL_PAGES}
    lock = threading.Lock()

    def reader(link: str) -> dict | None:
        page = _read_detail(link, robots, relaxed=relaxed)
        if page or not _allowed(robots, link):
            return page
        with lock:
            if budget["left"] <= 0:
                return None
            budget["left"] -= 1
        fallback = page_from_firecrawl(link)
        if _usable(fallback) and not fallback.get("listing") and _job_wording(fallback["description"]):
            return fallback
        return None

    pages = _crawl(links, reader, limit, True)
    if not pages:
        single = page_from_firecrawl(url)
        if _single_offer(single or {}, url):
            pages = [single]
    return pages, len(links) or len(pages)


# Une seule fenêtre de connexion à la fois : sinon chaque nouvelle demande en ouvre une autre.
_LOGIN_WINDOW = threading.Lock()


def _read_after_sign_in(url: str, robots: RobotFileParser | None, limit: int) -> tuple[list[dict], int, str]:
    """Fenêtre visible : l'utilisateur se connecte, puis les annonces sont lues dans la même session."""
    if not _LOGIN_WINDOW.acquire(blocking=False):
        raise OfferImportError(
            "Une fenêtre de connexion est déjà ouverte. Termine la connexion dans cette fenêtre "
            "(ou ferme-la) avant de relancer le scraping."
        )
    try:
        renderer = _open_renderer(headed=True)
        if renderer is None:
            raise OfferImportError(
                "Ce site demande une connexion, mais le navigateur Playwright n'est pas installé "
                "(voir requirements.txt). Colle le lien d'une annonce publique en attendant."
            )
        try:
            with renderer as browser:
                if not browser.wait_for_sign_in(url):
                    raise OfferImportError(
                        "Connexion non terminée : la fenêtre a été fermée, ou la connexion n'a pas été "
                        f"faite dans les {LOGIN_WAIT_SECONDS // 60} minutes. Relance le scraping pour réessayer."
                    )
                browser.hide_window()  # connecté : la lecture se fait sans fenêtre visible
                seen_after: list[str] = []
                budget = min(limit, BROWSER_LIMIT)
                # La liste est déjà chargée dans l'onglet : on scroll et on attend les cartes (WTTJ/React).
                final_url, markup = browser.read_listing(url)
                seen_after.append(markup)
                hrefs = list(browser.job_hrefs()) or re.findall(r"""href=["']([^"']+)""", markup)
                links = candidate_links(hrefs, final_url)
                if not links:
                    links = candidate_links(hrefs, final_url, relaxed=True)
                pages = _crawl(
                    links,
                    lambda link: _read_detail(link, robots, browser.get),
                    budget,
                    False,
                )
                if not pages:
                    pages, found, final_url = _scan(
                        url, browser.get, robots, budget, False, seen_after
                    )
                else:
                    found = len(links)
                if not pages:
                    last = seen_after[-1] if seen_after else ""
                    raise OfferImportError(
                        "Connexion faite, mais aucune annonce n'a été trouvée sur la page après connexion "
                        f"(adresse lue : {final_url} ; titre : « {_page_title(last)} »). "
                        "Vérifie que la liste des offres s'affiche bien, puis relance le scraping."
                    )
                return pages, found, final_url
        except OfferImportError:
            raise
        except Exception as exc:
            raise OfferImportError(
                "Impossible d'ouvrir la fenêtre de connexion (navigateur Playwright). "
                "Vérifie que Chromium est installé : python -m playwright install chromium."
            ) from exc
    finally:
        _LOGIN_WINDOW.release()


def read_site(link: str, limit: int = SITE_LIMIT) -> dict:
    """Annonces trouvées à partir du lien d'un site ou d'une page de résultats.

    Trois méthodes, essayées dans l'ordre jusqu'à trouver des annonces : lecture directe,
    navigateur Playwright (pages rendues par JavaScript), puis Firecrawl.
    """
    url = normalize_url(link)
    check_public(url)
    from api.apify_sites import apify_site_for  # import tardif : évite un cycle

    apify_site = apify_site_for(url)
    if apify_site is not None:
        # Site connu d'un acteur Apify (ex. Indeed bloque la lecture directe) : on passe par l'acteur.
        pages = apify_site.read(url, limit)
        return {"site": _site(url), "links_found": len(pages), "pages": pages, "method": apify_site.label}
    robots = _robots(url)
    if not _allowed(robots, url):
        raise OfferImportError("Ce site interdit la lecture automatique de cette page (robots.txt).")

    tried: list[str] = []
    seen: list[str] = []
    method = "lecture directe"
    errors: list[str] = []
    pages, found, final_url = _scan(url, _download, robots, limit, True, seen, errors)
    tried.append("lecture directe")

    if not pages:
        renderer = _open_renderer()
        if renderer is None:
            tried.append("Playwright non installé")
        else:
            try:
                with renderer as browser:
                    pages, found, final_url = _scan(
                        url, browser.get, robots, min(limit, BROWSER_LIMIT), False, seen
                    )
                method = "navigateur Playwright"
                tried.append("navigateur Playwright")
            except Exception:
                tried.append("navigateur Playwright indisponible (Chromium non installé ?)")

    if not pages:
        if os.getenv("FIRECRAWL_API_KEY", "").strip():
            pages, found = _firecrawl_pass(url, robots, limit)
            method = "Firecrawl"
            tried.append("Firecrawl")
        else:
            tried.append("Firecrawl non configuré")

    login_seen = any(_login_wall(markup) for markup in seen)
    blocked_seen = any(_blocked_title(markup) for markup in seen)
    if not pages and (login_seen or (blocked_seen and _open_renderer(headed=True) is not None)):
        # Lien privé, ou page de blocage du navigateur sans fenêtre : une fenêtre visible peut afficher
        # la page de connexion (WTTJ). L'utilisateur se connecte, puis la lecture continue.
        tried.append("connexion dans le navigateur")
        pages, found, final_url = _read_after_sign_in(url, robots, limit)
        method = "navigateur Playwright (après connexion)"

    if not pages and any("429" in error for error in errors):
        raise OfferImportError(
            "Le site limite le nombre de requêtes (trop de tentatives récentes). "
            "Attends quelques minutes avant de réessayer."
        )

    if not pages and any(_blocked_title(markup) for markup in seen):
        raise OfferImportError(
            "Ce site bloque la lecture automatique (accès refusé ou page de contrôle anti-robot). "
            "L'application ne contourne pas ces protections. Colle le texte d'une annonce à la place, "
            "ou utilise un site qui autorise la lecture."
        )

    if not pages:
        raise OfferImportError(
            f"Aucune annonce trouvée sur cette page (essayé : {', '.join(tried)}). "
            "Colle le lien d'une page de résultats ou « offres d'emploi » du site. "
            "Certains sites exigent une connexion ou bloquent les robots."
        )
    return {"site": _site(final_url), "links_found": found, "pages": pages[:limit], "method": method}
