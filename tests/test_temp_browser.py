"""Temporary browser: which Chromium it uses, without starting Playwright or a browser."""

from contextlib import contextmanager
from pathlib import Path
from types import SimpleNamespace

import playwright.sync_api
import pytest

from webpilot import temp_browser


@pytest.fixture
def pw(tmp_path, monkeypatch):
    """A fake Playwright: `version` and `path` (its Chromium) can be changed; counts lookups and installs."""
    fake = SimpleNamespace(version="1.0.0", path=tmp_path / "chromium-1" / "chrome", lookups=0, installs=0)

    @contextmanager
    def sync_playwright():
        fake.lookups += 1
        yield SimpleNamespace(chromium=SimpleNamespace(executable_path=str(fake.path)))

    def run(cmd, check):
        assert cmd[-3:] == ["playwright", "install", "chromium"] and check
        fake.installs += 1
        fake.path.parent.mkdir()
        fake.path.touch()

    monkeypatch.setenv("WEBPILOT_DIR", str(tmp_path / "home"))
    monkeypatch.setattr(playwright.sync_api, "sync_playwright", sync_playwright)
    monkeypatch.setattr(temp_browser, "version", lambda name: fake.version)
    monkeypatch.setattr(temp_browser.subprocess, "run", run)
    return fake


def test_chromium_is_installed_once_and_its_path_kept(pw):
    assert temp_browser.chromium_path() == str(pw.path)
    assert temp_browser.chromium_path() == str(pw.path)
    assert (pw.lookups, pw.installs) == (1, 1)


def test_a_playwright_update_moves_to_its_chromium(pw, tmp_path):
    old = temp_browser.chromium_path()
    pw.version, pw.path = "1.1.0", tmp_path / "chromium-2" / "chrome"
    assert temp_browser.chromium_path() == str(pw.path) != old
    assert Path(old).exists()  # still there, and still not used
    assert pw.installs == 2


def test_a_playwright_update_with_the_same_chromium_installs_nothing(pw):
    temp_browser.chromium_path()
    pw.version = "1.0.1"
    assert temp_browser.chromium_path() == temp_browser.chromium_path() == str(pw.path)
    assert (pw.lookups, pw.installs) == (2, 1)


def test_a_path_kept_by_an_older_webpilot_is_looked_up_again(pw, tmp_path):
    old = tmp_path / "chromium-0"
    old.touch()
    (tmp_path / "home").mkdir()
    (tmp_path / "home" / "chromium_path").write_text(str(old), "utf-8")  # the path alone, without a version
    assert temp_browser.chromium_path() == str(pw.path)


def test_a_chromium_deleted_by_hand_is_installed_again(pw):
    temp_browser.chromium_path()
    pw.path.unlink()
    pw.path.parent.rmdir()
    assert temp_browser.chromium_path() == str(pw.path)
    assert pw.installs == 2
