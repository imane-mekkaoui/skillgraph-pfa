"""Fenêtre de connexion : « connecté » seulement quand la page de connexion a disparu, de façon stable."""

import api.offer_import as module

LOGIN = (
    "<html><head><title>Connexion</title></head><body><h1>Se connecter</h1>"
    "<form><input type='email'><input type='password'></form></body></html>"
)
OFFERS = "<html><head><title>Offres</title></head><body><main><h1>Offres</h1><p>Liste</p></main></body></html>"
SIGN_IN_ADDRESS = "https://site.test/authenticate/signin?redirect=%2Fjobs"
JOBS_ADDRESS = "https://site.test/jobs"


class FakeTab:
    """Onglet dont l'adresse et le contenu changent à chaque attente de `time.sleep`."""

    def __init__(self, states):
        self.states = states
        self.step = 0

    @property
    def url(self):
        return self.states[min(self.step, len(self.states) - 1)][0]

    def content(self):
        return self.states[min(self.step, len(self.states) - 1)][1]

    def is_closed(self):
        return False

    def goto(self, url, **kwargs):
        pass

    def close(self):
        pass


class FakeContext:
    def __init__(self, tab):
        self.tab = tab

    def new_page(self):
        return self.tab


def _renderer(monkeypatch, states):
    tab = FakeTab(states)
    monkeypatch.setattr(module.time, "sleep", lambda seconds: setattr(tab, "step", tab.step + 1))
    renderer = module.Renderer(headed=True)
    renderer._context = FakeContext(tab)
    return renderer, tab


def test_sign_in_is_done_once_the_login_page_is_gone(monkeypatch):
    renderer, tab = _renderer(
        monkeypatch,
        [(JOBS_ADDRESS, LOGIN), (JOBS_ADDRESS, LOGIN), (JOBS_ADDRESS, OFFERS), (JOBS_ADDRESS, OFFERS)],
    )
    assert renderer.wait_for_sign_in(JOBS_ADDRESS, timeout=60) is True
    assert tab.step == 3  # deux observations hors connexion : la 2e (étape 3) fait foi


def test_redirect_to_the_sign_in_address_is_not_taken_for_a_signed_in_page(monkeypatch):
    # Pendant la redirection, la page n'a pas encore de champ mot de passe : ce n'est pas « connecté ».
    renderer, tab = _renderer(
        monkeypatch,
        [
            (SIGN_IN_ADDRESS, OFFERS),
            (SIGN_IN_ADDRESS, OFFERS),
            (SIGN_IN_ADDRESS, LOGIN),
            (JOBS_ADDRESS, OFFERS),
            (JOBS_ADDRESS, OFFERS),
        ],
    )
    assert renderer.wait_for_sign_in(JOBS_ADDRESS, timeout=60) is True
    assert tab.step == 4  # la redirection (étapes 1 et 2) ne compte pas


def test_last_state_keeps_the_address_and_title_for_the_message(monkeypatch):
    renderer, _ = _renderer(monkeypatch, [(JOBS_ADDRESS, LOGIN), (JOBS_ADDRESS, OFFERS), (JOBS_ADDRESS, OFFERS)])
    renderer.wait_for_sign_in(JOBS_ADDRESS, timeout=60)
    assert renderer.last_state["url"] == JOBS_ADDRESS
    assert renderer.last_state["title"] == "Offres"
    assert renderer.last_state["login"] is False
