"""A page whose document stops arriving (its server stalls halfway): commands run on what has arrived instead of
waiting for the rest until they time out. An iframe in that state: test_frames.py."""

import time

import pytest
from helpers import took

from webpilot.client import WebPilotError

pytestmark = pytest.mark.e2e

STILL_LOADING = "(still loading: this is what has arrived so far; snapshot again later for the rest)"


def stalled(b, site, query: str) -> None:
    """Sends the tab to /stall?QUERY from the page itself: a `goto` would wait 30 s for the load first."""
    url = site.url(f"stall?{query}")
    b.goto(site.url("basic.html"))
    b.eval("(url) => { setTimeout(() => { location.href = url; }, 50); return true; }", args=[url])
    deadline = time.monotonic() + 5
    while b.info()["url"] != url:
        assert time.monotonic() < deadline, f"the tab did not go to {url}"
        time.sleep(0.05)


def test_a_page_that_stops_arriving_is_read_as_far_as_it_came(b, site):
    stalled(b, site, "ms=7000")
    seconds, snap = took(b.snapshot)
    assert seconds < 5  # 3 s for the rest to arrive; it used to wait for all of it, up to the 60 s of the command
    assert snap["text"] == f"{STILL_LOADING}\nFirst half"
    seconds, snap = took(b.snapshot)
    assert seconds < 1 and snap["text"] == f"{STILL_LOADING}\nFirst half"  # waited for once per document
    assert b.text()["text"] == "First half"
    assert b.fetch("/api/echo")["status"] == 200
    seconds, _ = took(lambda: pytest.raises(WebPilotError, b.click, "text=Second half", timeout=1)
                      .match(r"element not found: text=Second half \(waited 1s\)"))
    assert seconds < 2.5  # a target that has not arrived fails at its own timeout

    assert b.wait(text="Second half", timeout=10)["found"] is True
    assert b.snapshot()["text"] == "First half\nSecond half"


def test_a_page_whose_body_has_not_started_says_so(b, site):
    stalled(b, site, "ms=5000&part=head")
    start = time.monotonic()
    with pytest.raises(WebPilotError, match=r"the page has sent no content yet \(it is still loading\): try again "
                                            "in a moment, or goto it again"):
        b.snapshot()
    assert time.monotonic() - start < 5
    assert b.wait(text="Second half", timeout=10)["found"] is True
    assert b.snapshot()["text"] == "Second half"


def test_a_page_that_sent_only_headers_fails_with_that_reason(b, site):
    stalled(b, site, "ms=20000&part=none")
    start = time.monotonic()
    with pytest.raises(WebPilotError, match="the page is not answering: it is still loading and may have sent no "
                                            "content yet, or a dialog it opened"):
        b.snapshot()
    assert time.monotonic() - start < 15  # checked after 5 s, given 5 s more to answer
    assert b.goto(site.url("basic.html"))["title"] == "Basic"
