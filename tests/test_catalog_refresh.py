import api.app as api_app


def test_startup_skips_catalog_when_env_says_so(monkeypatch):
    called = []

    monkeypatch.setenv("SKIP_CATALOG_REFRESH", "1")
    monkeypatch.setattr(
        "scraping.collect_apify.refresh_on_startup",
        lambda *args, **kwargs: called.append(True),
    )
    api_app._refresh_catalog_if_needed()
    assert called == []


def test_startup_calls_catalog_refresh(monkeypatch):
    called = []

    monkeypatch.delenv("SKIP_CATALOG_REFRESH", raising=False)
    monkeypatch.setattr(
        "scraping.collect_apify.refresh_on_startup",
        lambda *args, **kwargs: called.append(True) or [],
    )
    api_app._refresh_catalog_if_needed()
    assert called == [True]


def test_startup_keeps_going_if_apify_fails(monkeypatch):
    monkeypatch.delenv("SKIP_CATALOG_REFRESH", raising=False)

    def boom():
        raise RuntimeError("quota")

    monkeypatch.setattr("scraping.collect_apify.refresh_on_startup", boom)
    api_app._refresh_catalog_if_needed()  # ne doit pas lever


def test_schedule_catalog_refresh_after_cv_change(monkeypatch):
    monkeypatch.delenv("SKIP_CATALOG_REFRESH", raising=False)
    called: list[str] = []
    monkeypatch.setattr("scraping.collect_apify.refresh_on_startup", lambda: called.append("apify"))
    monkeypatch.setattr(api_app, "_reload_engine_jobs", lambda: called.append("reload"))

    class ImmediateThread:
        def __init__(self, target=None, daemon=None, name=None):
            self._target = target

        def start(self):
            if self._target:
                self._target()

    monkeypatch.setattr(api_app.threading, "Thread", ImmediateThread)
    if api_app._CATALOG_LOCK.locked():
        api_app._CATALOG_LOCK.release()
    api_app.schedule_catalog_refresh("dépôt CV à part")
    assert called == ["apify", "reload"]


def test_schedule_catalog_refresh_respects_skip(monkeypatch):
    monkeypatch.setenv("SKIP_CATALOG_REFRESH", "1")
    called = []
    monkeypatch.setattr("scraping.collect_apify.refresh_on_startup", lambda: called.append(True))
    api_app.schedule_catalog_refresh("test")
    assert called == []
