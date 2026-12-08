"""Détection des pages de connexion et des pages de refus, sans appel réseau."""

from api.offer_import import _blocked_title, _login_wall


def test_login_button_above_the_password_field_is_a_login_wall():
    # Structure type d'un site à composants : le texte « Se connecter » est au-dessus du champ.
    markup = (
        "<html><head><title>Choisissez l'entreprise faite pour vous</title></head><body>"
        "<div class='card'><h2>Se connecter</h2>"
        "<div class='field'><label>E-mail</label><input type='email'></div>"
        "<div class='field'><div><input type='password'></div></div>"
        "<button>Se connecter</button></div></body></html>"
    )
    assert _login_wall(markup)


def test_page_with_a_form_but_no_login_words_is_not_a_login_wall():
    markup = (
        "<html><body><header><form><input type='password'></form></header>"
        "<h1>Acme</h1><p>Bienvenue sur notre site</p></body></html>"
    )
    assert not _login_wall(markup)


def test_access_refused_title_is_detected():
    assert _blocked_title("<html><head><title>ERROR: The request could not be satisfied</title></head></html>")
    assert _blocked_title("<html><head><title>Blocked - Indeed.com</title></head></html>")
    assert not _blocked_title("<html><head><title>Data Scientist - Acme</title></head></html>")

def test_second_login_window_is_refused_while_one_is_open():
    # Une fenêtre de connexion est déjà ouverte : une nouvelle demande ne doit pas en ouvrir une autre.
    import pytest
    from api import offer_import

    assert offer_import._LOGIN_WINDOW.acquire(blocking=False)
    try:
        with pytest.raises(offer_import.OfferImportError, match="déjà ouverte"):
            offer_import._read_after_sign_in("https://example.com/jobs", None, 10)
    finally:
        offer_import._LOGIN_WINDOW.release()

class _FakeTab:
    def __init__(self):
        self.visited = []
        self.url = ""
        self.mouse = self
    def is_closed(self):
        return False
    def goto(self, url, **kwargs):
        self.visited.append(url)
        self.url = url
    def wait_for_load_state(self, *args, **kwargs):
        pass
    def wait_for_function(self, *args, **kwargs):
        pass
    def wheel(self, *args):
        pass
    def wait_for_timeout(self, *args):
        pass
    def content(self):
        return "<html></html>"
    def close(self):
        raise AssertionError("l'onglet connecté ne doit pas être fermé pendant la lecture")


def test_reading_after_sign_in_reuses_the_logged_in_tab():
    # Chaque annonce ne doit pas ouvrir une nouvelle fenêtre : on navigue dans l'onglet connecté.
    from api.offer_import import Renderer

    class _NoNewPage:
        def new_page(self):
            raise AssertionError("pas de nouvelle fenêtre pendant la lecture après connexion")

    renderer = Renderer(headed=True)
    renderer._context = _NoNewPage()
    tab = _FakeTab()
    renderer._page = tab
    renderer.get("https://example.com/annonce-1")
    renderer.get("https://example.com/annonce-2")
    assert tab.visited == ["https://example.com/annonce-1", "https://example.com/annonce-2"]

def test_hide_window_minimizes_the_logged_in_window_without_closing_it():
    from api.offer_import import Renderer

    sent = []

    class _Client:
        def send(self, method, params=None):
            sent.append((method, params))
            return {"windowId": 7} if method == "Browser.getWindowForTarget" else {}

    class _Context:
        def new_cdp_session(self, page):
            return _Client()

    renderer = Renderer(headed=True)
    renderer._context = _Context()
    renderer._page = object()
    renderer.hide_window()
    assert sent == [
        ("Browser.getWindowForTarget", None),
        ("Browser.setWindowBounds", {"windowId": 7, "bounds": {"windowState": "minimized"}}),
    ]
