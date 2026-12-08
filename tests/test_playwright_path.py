import os
from pathlib import Path

from api import offer_import as module


def test_cursor_temp_path_is_replaced_by_stable_folder(monkeypatch, tmp_path):
    stable = tmp_path / "ms-playwright"
    stable.mkdir()
    monkeypatch.setattr(module, "STABLE_BROWSERS", stable)
    monkeypatch.setenv(
        "PLAYWRIGHT_BROWSERS_PATH",
        str(Path("C:/Users/dell/AppData/Local/Temp/cursor-sandbox-cache/abc/playwright")),
    )
    module._use_stable_browsers_path()
    assert os.environ["PLAYWRIGHT_BROWSERS_PATH"] == str(stable)


def test_stable_path_is_left_alone(monkeypatch, tmp_path):
    stable = tmp_path / "ms-playwright"
    stable.mkdir()
    monkeypatch.setattr(module, "STABLE_BROWSERS", stable)
    monkeypatch.setenv("PLAYWRIGHT_BROWSERS_PATH", str(stable))
    module._use_stable_browsers_path()
    assert os.environ["PLAYWRIGHT_BROWSERS_PATH"] == str(stable)
