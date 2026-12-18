"""Iframes (same-origin and cross-origin) and shadow DOM: snapshot, refs, click, type and reads inside them."""

import re
import time

import pytest
from helpers import page_log, ref, took

from webpilot.client import WebPilotError

pytestmark = pytest.mark.e2e


@pytest.fixture
def frames(b, site):
    """frames.html with one same-origin and one cross-origin child, both loaded; returns its snapshot text."""
    b.goto(site.url(f"frames.html?port={site.other.rsplit(':', 1)[1]}"))
    return b.snapshot()["text"]


# ------------------------------------------------------------------ frames


def test_snapshot_inlines_same_and_cross_origin_frames(b, frames):
    assert "[iframe Same frame]" in frames and "[iframe Cross frame]" in frames
    assert frames.count("[/iframe]") == 2
    same, cross = ref(frames, "button", "Same button"), ref(frames, "button", "Cross button")
    assert re.fullmatch(r"f\d+e\d+", same) and re.fullmatch(r"f\d+e\d+", cross)
    assert same.split("e")[0] != cross.split("e")[0]  # each frame has its own id
    assert "Only in the same frame" in frames and "Only in the cross frame" in frames
    assert re.search(r"\[e\d+ button \"Top button\"\]", frames)  # top-frame refs keep no prefix
    # Each frame's content sits between its placeholder and [/iframe].
    assert frames.index("[iframe Same frame]") < frames.index("Same button") < frames.index("[iframe Cross frame]")

    interactive = b.snapshot(interactive=True)["text"]
    assert ref(interactive, "button", "Cross button") == cross  # same refs in the interactive view


@pytest.mark.parametrize("trusted", [False, True])
def test_click_and_type_into_frames_by_ref(b, frames, trusted):
    for name in ("Same", "Cross"):
        res = b.click(ref(frames, "button", f"{name} button"), trusted=trusted)
        assert res["clicked"] == f'button#child-btn "{name} button"'
        assert "frameUrl" in res and "frame-child.html" in res["frameUrl"]
        b.type(ref(frames, "input:text", f"{name} input"), f"hello {name}", trusted=trusted)
    click = "click:trusted" if trusted else "click"
    assert page_log(b, 4) == [f"same:{click}", "same:value=hello Same", f"cross:{click}", "cross:value=hello Cross"]


def test_trusted_click_refuses_a_frame_covered_in_the_parent_page(b, frames):
    cross = ref(frames, "button", "Cross button")
    b.eval("document.body.insertAdjacentHTML('beforeend', "
           "'<div id=\"veil\" style=\"position:fixed;inset:0;z-index:9\" onclick=\"__log.push(`veil`)\">Wait</div>')")
    with pytest.raises(WebPilotError, match=rf'{cross} \(button#child-btn "Cross button"\) is covered by div#veil "Wait"'):
        b.click(cross, trusted=True, timeout=0.5)
    assert b.eval("window.__log") == []


def test_selector_and_text_targets_found_only_in_a_frame(b, frames):
    b.click(".cross-btn")  # no such element in the top frame: looked for in the iframes
    b.click("text=Same button")
    res = b.text(selector=".cross-text")
    assert res["text"] == "Only in the cross frame" and re.fullmatch(r"f\d+", res["frame"])
    html = b.html(selector=".same-text")
    assert html["html"].startswith('<p id="child-text"') and "frame" in html
    assert page_log(b, 2) == ["cross:click", "same:click"]


def test_html_with_frames_returns_each_frame_document(b, frames, site):
    page = b.html(frames=True)
    assert page["url"].startswith(site.url("frames.html"))
    by_url = {f["url"]: f for f in page["frames"]}
    same = by_url[site.url("frame-child.html?name=same")]
    cross = by_url[site.other_url("frame-child.html?name=cross")]
    assert re.fullmatch(r"f\d+", same["frame"]) and same["title"] == "Same child"
    assert "Only in the cross frame" in cross["html"] and cross["html"].startswith("<html")
    assert "child-btn" not in page["html"]  # the top document alone
    assert "frames" not in b.html()


# An iframe that does not answer (still loading, or busy) is left out instead of holding the command.

NO_ANSWER = "(this iframe did not answer: it is still loading, or busy; snapshot again later to read it)"
STILL_LOADING = "(still loading: this is what has arrived so far; snapshot again later for the rest)"

# Appends an iframe and waits until the text is in it (same origin), or, without a text, until it has loaded.
ADD_FRAME = """(src, title, text) => new Promise((done) => {
  const f = Object.assign(document.createElement("iframe"), { title, src });
  if (!text) f.onload = () => done(true);
  document.body.append(f);
  const poll = () => (f.contentDocument?.body?.textContent.includes(text) ? done(true) : setTimeout(poll, 20));
  if (text) poll();
})"""


def test_an_iframe_still_loading_does_not_hold_the_snapshot(b, frames, site):
    b.eval(ADD_FRAME, args=[site.url("stall?ms=7000"), "Stalled frame", "First half"])
    seconds, snap = took(b.snapshot)
    assert seconds < 3  # it waited for as long as the frame kept loading, up to the 60 s of the command
    assert f"[iframe Stalled frame]\n{NO_ANSWER}\n" in snap["text"] and "First half" not in snap["text"]
    assert "Same button" in snap["text"] and "Cross button" in snap["text"]  # the other frames are read as before
    assert snap["text"].count(NO_ANSWER) == 1
    seconds, snap = took(b.snapshot)
    assert seconds < 0.8 and NO_ANSWER in snap["text"]  # known not to answer: not waited for again
    assert b.wait(text="Only in the cross frame", timeout=2)["found"] is True
    assert {f["title"] for f in b.html(frames=True)["frames"]} == {"Same child", "Cross child"}

    # A call waits 3 s for a document to finish loading, then runs on what has arrived (see test_loading.py).
    assert b.wait(text="First half", timeout=5)["found"] is True
    assert f"[iframe Stalled frame]\n{STILL_LOADING}\nFirst half\n[/iframe]" in b.snapshot()["text"]

    assert b.wait(text="Second half", timeout=10)["found"] is True  # all of it
    text = b.snapshot()["text"]
    assert "[iframe Stalled frame]\nFirst half\nSecond half\n[/iframe]" in text and NO_ANSWER not in text


def test_a_busy_iframe_does_not_hold_the_snapshot(b, site):
    b.goto(site.url("basic.html"))
    # From another site (localhost, not 127.0.0.1), so another process: busy alone, the page around it is not.
    b.eval(ADD_FRAME, args=[site.url("frame-child.html?name=busy").replace("127.0.0.1", "localhost"), "Busy frame", None])
    assert "Busy button" in b.snapshot()["text"]
    b.eval("(ms) => { document.querySelector('iframe').contentWindow.postMessage({ spin: ms }, '*'); return true; }",
           args=[4000])
    time.sleep(0.2)
    seconds, snap = took(b.snapshot)
    assert seconds < 3
    assert f"[iframe Busy frame]\n{NO_ANSWER}\n" in snap["text"] and "Busy button" not in snap["text"]
    assert "Item one" in snap["text"]
    with pytest.raises(WebPilotError, match="element not found: text=Busy button"):
        b.click("text=Busy button", timeout=0.5)

    assert b.wait(text="Only in the busy frame", timeout=10)["found"] is True  # free again
    text = b.snapshot()["text"]
    assert NO_ANSWER not in text
    b.click(ref(text, "button", "Busy button"))


def test_removing_an_iframe_that_does_not_answer_clears_its_note(b, frames, site):
    b.eval(ADD_FRAME, args=[site.url("stall?ms=4000"), "Stalled frame", "First half"])
    assert NO_ANSWER in b.snapshot()["text"]
    b.eval("document.querySelector('iframe[title=\"Stalled frame\"]').remove()")
    text = b.snapshot()["text"]
    assert NO_ANSWER not in text and "Stalled frame" not in text and "Cross button" in text


# ------------------------------------------------------------------ shadow DOM


def test_snapshot_shows_open_shadow_roots(b, site):
    b.goto(site.url("shadow.html"))
    text = b.snapshot()["text"]
    assert "Inside the shadow root" in text
    for name in ("Shadow button", "Deep button", "Slotted button"):
        ref(text, "button", name)
    ref(text, "input:text", "Shadow input")


@pytest.mark.parametrize("trusted", [False, True])
def test_click_and_type_inside_shadow_roots(b, site, trusted):
    b.goto(site.url("shadow.html"))
    text = b.snapshot()["text"]
    b.click(ref(text, "button", "Shadow button"), trusted=trusted)
    b.click(ref(text, "button", "Deep button"), trusted=trusted)
    b.click(ref(text, "button", "Slotted button"), trusted=trusted)
    b.type(ref(text, "input:text", "Shadow input"), "in the shadow", trusted=trusted)
    assert page_log(b) == ["shadow:trusted" if trusted else "shadow", "deep", "slotted", "value=in the shadow"]


def test_text_and_css_targets_reach_into_shadow_roots(b, site):
    b.goto(site.url("shadow.html"))
    b.click("text=Shadow button")
    b.click("#deep-btn")
    b.type("#shadow-input", "by selector")
    assert page_log(b) == ["shadow", "deep", "value=by selector"]
