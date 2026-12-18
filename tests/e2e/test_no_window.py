"""A browser left without a window (running in the background, or its last window closed): `tab new` and `goto`
open a window instead of failing with "No current window". In a browser of its own, which a Chromium switch made
for tests keeps running without windows (it would exit with its last window otherwise)."""

import time

import pytest
from helpers import own_browser

pytestmark = pytest.mark.e2e


def test_a_tab_opens_in_a_new_window_when_the_browser_has_none(e2e_env, site, tmp_path):
    with own_browser(tmp_path, {}, extra_args=["--keep-alive-for-test"]) as b:
        for t in b.tabs():
            b.close_tab(t["id"])
        time.sleep(0.5)  # the window goes a moment after its last tab
        assert b.tabs() == []
        assert b.new_tab()["url"] == "about:blank"
        assert b.goto(site.url("basic.html"))["title"] == "Basic"
        second = b.new_tab()["tabId"]  # with a window open again, tabs open in it
        tabs = b.tabs()
        assert len(tabs) == 2 and len({t["windowId"] for t in tabs}) == 1

        for t in tabs:
            b.close_tab(t["id"])
        time.sleep(0.5)
        assert b.tabs() == []
        res = b.goto(site.url("nav-a.html"))  # a command that needs a tab opens one the same way
        assert res["title"] == "Nav A" and res["tabId"] != second
