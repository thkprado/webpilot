"""Actions in depth: stale refs, waits, keys, typing, forms, scrolling, trusted input and reads."""

import re
import time

import pytest
from helpers import page_log, ref

from webpilot.client import WebPilotError

pytestmark = pytest.mark.e2e


# ------------------------------------------------------------------ stability


def test_a_ref_still_works_after_a_re_render(b, site):
    b.goto(site.url("dynamic.html"))
    target = ref(b.snapshot()["text"], "button", "Target")
    b.click("#rerender")
    assert b.eval("document.querySelector('#target-wrap button').hasAttribute('data-wp-ref')") is False
    res = b.click(target)
    assert res["reresolved"] is True and res["clicked"] == 'button "Target"'
    assert ref(b.snapshot()["text"], "button", "Target") == target  # the new element took over the ref
    assert page_log(b) == ["target"]


def test_a_ref_that_is_gone_fails_with_a_clear_error(b, site):
    b.goto(site.url("dynamic.html"))
    target = ref(b.snapshot()["text"], "button", "Target")
    b.click("#remove")
    with pytest.raises(WebPilotError, match=rf'ref {target} \(button "Target"\) is gone: the page changed; run snapshot -i again'):
        b.click(target, timeout=1)
    start = time.monotonic()
    with pytest.raises(WebPilotError, match="ref e9999 not found: refs are reset when the page navigates; run snapshot -i again"):
        b.click("e9999", timeout=30)  # never handed out: fails at once instead of waiting
    assert time.monotonic() - start < 5
    with pytest.raises(WebPilotError, match=r"invalid selector: button\[ \(a target is a snapshot ref such as e12, "
                                            r"a CSS selector, or text=Label\)"):
        b.click("button[", timeout=30)
    start = time.monotonic()
    with pytest.raises(WebPilotError, match=r'the target has a line break: check the quoting \("e9\\ne\\ne"\)'):
        b.click("e9\ne\ne", timeout=30)  # quoting broken by the shell
    assert time.monotonic() - start < 5


# ------------------------------------------------------------------ waits


def test_wait_for_text_and_selector(b, site):
    b.goto(site.url("dynamic.html"))
    b.click("#show-later")
    res = b.wait(text="Arrived late", timeout=5)
    assert res["found"] is True and res["ms"] > 0
    assert b.wait(selector="#late")["found"] is True
    b.click("#hide-later")
    assert b.wait(selector="#spinner", gone=True, timeout=5)["found"] is True
    assert b.wait(text="Loading...", gone=True, timeout=1)["found"] is True  # already gone


def test_wait_that_times_out_returns_found_false(b, site):
    b.goto(site.url("dynamic.html"))
    start = time.monotonic()
    res = b.wait(text="Never shown", timeout=1)
    assert res["found"] is False and res["ms"] >= 1000
    assert time.monotonic() - start < 5
    assert b.wait(selector="#target-wrap", gone=True, timeout=1)["found"] is False


def test_action_wait_text_and_selector(b, site):
    b.goto(site.url("dynamic.html"))
    res = b.click("#show-later", wait_text="Arrived late")
    assert res["waited"]["found"] is True
    assert b.text(selector="#late-zone")["text"] == "Arrived late"
    res = b.click("#hide-later", wait_selector="#late", wait_timeout=2)
    assert res["waited"]["found"] is True
    res = b.click("text=Target", wait_text="Never shown", wait_timeout=1)
    assert res["waited"]["found"] is False  # the API returns; the CLI exits 1 (test_cli.py)


def test_a_page_that_never_goes_quiet_hits_the_cap(b, site):
    b.goto(site.url("busy.html"))
    start = time.monotonic()
    res = b.click("text=Tick button")
    assert res["busy"] == "dom"
    assert time.monotonic() - start < 10  # 5 s cap on DOM churn
    start = time.monotonic()
    res = b.click("text=Tick button", wait_text="Time:")
    assert res["busy"] == "dom" and res["waited"]["found"] is True
    assert time.monotonic() - start < 5  # with a marker the cap is shorter
    assert page_log(b) == ["tick", "tick"]


def test_typing_into_a_page_that_never_goes_quiet_gives_up_sooner(b, site):
    b.goto(site.url("busy.html"))
    for trusted in (False, True):
        start = time.monotonic()
        res = b.type("#note", "hello", trusted=trusted)
        assert res["busy"] == "dom" and res["typed"]
        assert time.monotonic() - start < 4  # 1.5 s cap: typed text starts no next page
    assert b.eval("document.getElementById('note').value") == "hello"
    # Changes that typing starts and that stop after 2.5 s: typed text does not wait them out, Enter does.
    b.goto(site.url("dynamic.html"))
    res = b.type("#burst-input", "hello")
    assert res["busy"] == "dom"
    assert b.wait(text="Burst done", timeout=5)["found"] is True
    res = b.type("#burst-input", "again", submit=True)
    assert "busy" not in res and b.text(selector="#burst-out")["text"] == "Burst done"


def test_a_page_already_changing_before_the_action_gives_up_sooner(b, site):
    b.goto(site.url("busy.html"))  # goto itself watched the clock for 3 s
    time.sleep(3)  # now it has ticked without a pause for longer than the 5 s an action would wait
    for act in (lambda: b.click("text=Tick button"), lambda: b.press("Tab")):
        start = time.monotonic()
        res = act()
        assert res["busy"] == "dom"
        assert time.monotonic() - start < 4  # 1.5 s cap: waiting longer would tell nothing
    # A page the action opens is another document: what it does on its own gets the whole wait.
    start = time.monotonic()
    res = b.click("text=Burst page")
    assert "busy" not in res and res["url"].endswith("dynamic.html?burst=1")
    assert time.monotonic() - start > 2.5
    assert b.text(selector="#burst-out")["text"] == "Burst done"


def test_changes_an_action_starts_are_waited_for(b, site):
    b.goto(site.url("dynamic.html"))
    for _ in range(2):  # the second time too: a burst that ended does not make the page one that never goes quiet
        start = time.monotonic()
        res = b.click("#burst")
        assert "busy" not in res
        assert time.monotonic() - start > 2.5
        assert b.text(selector="#burst-out")["text"] == "Burst done"


# ------------------------------------------------------------------ keys


def keys(b) -> list:
    return [(e["key"], e["ctrl"], e["trusted"], e["target"]) for e in page_log(b) if "key" in e]


def test_press_keys_reach_the_focused_element(b, site):
    b.goto(site.url("input.html"))
    b.click("#b")
    for key in ("Escape", "ArrowDown", "ArrowUp", "x"):
        assert b.press(key)["pressed"] == key
    assert keys(b) == [("Escape", False, True, "b"), ("ArrowDown", False, True, "b"),
                       ("ArrowUp", False, True, "b"), ("x", False, True, "b")]
    assert b.eval("document.getElementById('b').value") == "x"  # a printable key types


def test_press_tab_moves_focus_and_control_a_selects_all(b, site):
    b.goto(site.url("input.html"))
    b.click("#a")
    b.press("Control+a")
    assert b.eval("(() => { const a = document.getElementById('a'); return [a.selectionStart, a.selectionEnd]; })()") == [
        0, len("first value")]
    b.press("Tab")
    assert b.eval("document.activeElement.id") == "b"
    assert keys(b) == [("a", True, True, "a"), ("Tab", False, True, "a")]
    with pytest.raises(WebPilotError, match="unknown key: Nope"):
        b.press("Nope")
    with pytest.raises(WebPilotError, match="unknown modifier: Hyper"):
        b.press("Hyper+a")


def test_press_enter_submits_the_focused_form(b, site):
    b.goto(site.url("input.html"))
    b.type("#q2", "via enter")
    b.press("Enter")
    assert {"submitted": "f2", "submitter": "s2", "q": "via enter"} in page_log(b)


# ------------------------------------------------------------------ typing


def test_type_into_textarea_and_contenteditable(b, site):
    b.goto(site.url("input.html"))
    b.type("#notes", "new notes")
    b.type("#notes", " and more", clear=False)
    assert b.eval("document.getElementById('notes').value") == "new notes and more"
    b.type("#editor", "fresh")
    assert b.eval("document.getElementById('editor').textContent") == "fresh"
    b.type("#editor", " text", clear=False)
    assert b.eval("document.getElementById('editor').textContent") == "fresh text"
    text = b.snapshot()["text"]
    assert re.search(r'\[e\d+ textarea "Notes" value="new notes and more"\]', text)
    ref(text, "div", "Editor")


def test_type_trusted_reaches_the_page_as_user_input(b, site):
    b.goto(site.url("input.html"))
    b.type("#b", "typed")
    b.type("#b", "real", trusted=True)
    b.type("#b", "!", trusted=True, clear=False)
    assert b.eval("document.getElementById('b').value") == "real!"
    inputs = [e["trusted"] for e in page_log(b) if e.get("input") == "b"]
    assert inputs[0] is False and inputs[-1] is True and all(inputs[1:])
    b.type("#editor", "rich", trusted=True)
    assert b.eval("document.getElementById('editor').textContent") == "rich"


def test_type_into_something_not_editable_is_an_error(b, site):
    b.goto(site.url("input.html"))
    with pytest.raises(WebPilotError, match="not editable"):
        b.type("h1", "x")
    with pytest.raises(WebPilotError, match="not editable"):
        b.type("h1", "x", trusted=True)


# ------------------------------------------------------------------ trusted clicks on covered targets


def test_trusted_click_refuses_a_target_under_a_banner(b, site):
    b.goto(site.url("covered.html"))
    t0 = time.monotonic()
    with pytest.raises(WebPilotError, match=r'#buy \(button#buy "Buy"\) is covered by div\.cookie-banner '
                                            r'"We use cookies\. Accept": close that first .*without --trusted'):
        b.click("#buy", trusted=True, timeout=1)
    assert time.monotonic() - t0 < 4  # gave up after its timeout
    assert b.eval("window.__log") == []  # the banner got no click either
    b.click("#buy")  # a synthetic click reaches the element through the banner, as before
    b.click("#accept", trusted=True)  # the banner's own button is on top
    assert b.click("#buy", trusted=True)["clicked"] == 'button#buy "Buy"'
    assert page_log(b, 3) == ["buy", "accept:trusted", "buy:trusted"]


def test_trusted_click_waits_for_an_overlay_that_goes_away(b, site):
    b.goto(site.url("covered.html"))
    b.click("#accept")
    b.eval("spin(700)")
    t0 = time.monotonic()
    b.click("#buy", trusted=True)
    assert time.monotonic() - t0 > 0.5
    assert page_log(b, 2) == ["accept", "buy:trusted"]


def test_trusted_click_on_a_custom_checkbox_is_not_covered_by_its_own_box(b, site):
    b.goto(site.url("covered.html"))
    b.click("#accept")
    agree = ref(b.snapshot(interactive=True)["text"], "input:checkbox", "I agree")
    on_top = """(() => { const a = document.getElementById('agree'); a.scrollIntoView({ block: 'center' });
      const r = a.getBoundingClientRect();
      return document.elementFromPoint(r.left + r.width / 2, r.top + r.height / 2).className; })()"""
    assert b.eval(on_top) == "box"  # a real click lands on the drawn box, which belongs to the input's label
    b.click(agree, trusted=True)
    assert b.eval("document.getElementById('agree').checked") is True
    assert page_log(b, 2) == ["accept", "agree:trusted"]


# ------------------------------------------------------------------ forms


def submissions(b) -> list:
    return [e for e in page_log(b) if "submitted" in e]


def test_submit_around_a_ref_the_focused_form_and_the_first_form(b, site):
    b.goto(site.url("input.html"))
    b.type("#q1", "one")
    b.type("#q2", "two")
    q2 = ref(b.snapshot()["text"], "input:text", "Query two")
    assert b.submit(q2)["submitted"] == 'form#f2 "Send two"'
    b.submit("#s1")  # a submit button is the submitter
    b.eval("document.getElementById('q2').focus()")
    b.submit()  # the focused form
    b.eval("document.activeElement.blur()")
    b.submit()  # the first visible form
    assert submissions(b) == [
        {"submitted": "f2", "submitter": None, "q": "two"},
        {"submitted": "f1", "submitter": "s1", "q": "one"},
        {"submitted": "f2", "submitter": None, "q": "two"},
        {"submitted": "f1", "submitter": None, "q": "one"},
    ]
    with pytest.raises(WebPilotError, match="no form around"):
        b.submit("h1")


def test_submit_with_no_form_on_the_page_is_an_error(b, site):
    b.goto(site.url("basic.html"))
    with pytest.raises(WebPilotError, match="no form on the page"):
        b.submit()


# ------------------------------------------------------------------ hover


def test_hover_opens_a_menu_run_by_script_and_moving_away_closes_it(b, site):
    b.goto(site.url("hover.html"))
    res = b.hover("#js-menu")
    assert res["hovered"] == 'div#js-menu "Products"' and res["changed"] is True and "hint" not in res
    laptops = ref(b.snapshot()["text"], "link", "Laptops")
    b.click(laptops)
    assert page_log(b, 2) == ["enter", "laptops"]
    b.hover("#title")  # the pointer leaves the menu, which closes
    assert page_log(b, 3)[-1] == "leave"
    assert "Laptops" not in b.snapshot()["text"]


def test_a_menu_opened_by_css_hover_needs_the_real_pointer(b, site):
    b.goto(site.url("hover.html"))
    res = b.hover("#css-menu")
    assert res["changed"] is False and "try hover --trusted" in res["hint"]
    assert "Repairs" not in b.snapshot()["text"]
    res = b.hover("#css-menu", trusted=True)
    assert res["hovered"].startswith("div#css-menu") and "hint" not in res  # CSS changes no DOM: no hint
    b.click(ref(b.snapshot()["text"], "link", "Repairs"), trusted=True)
    assert page_log(b, 1) == ["repairs:trusted"]


def test_hover_a_disabled_button_for_its_tooltip(b, site):
    b.goto(site.url("hover.html"))
    assert b.hover("#off")["hovered"] == 'button#off "Send"'  # disabled: click would wait for it, hover does not
    b.hover("#title")
    b.hover("#off", trusted=True)
    assert page_log(b, 2) == ["off", "off:trusted"]


# ------------------------------------------------------------------ what to do next


def test_an_action_the_page_ignores_gets_a_hint(b, site):
    b.goto(site.url("basic.html"))
    res = b.click("#go")  # only logs to a variable: nothing on the page changes
    assert res["changed"] is False and "try click --trusted, submit" in res["hint"]
    res = b.click("#go", trusted=True)
    assert res["changed"] is False and "--trusted" not in res["hint"]
    assert "hint" not in b.click("#go", wait_selector="#go")  # the awaited marker showed: no hint
    res = b.click("text=To page A")
    assert res["changed"] is True and "hint" not in res
    b.goto(site.url("input.html"))
    res = b.submit("#q1")  # the page's handler only logs
    assert res["changed"] is False and "click on the form's submit button" in res["hint"]


def test_select_errors_say_what_to_do(b, site):
    b.goto(site.url("basic.html"))
    b.eval("document.body.insertAdjacentHTML('beforeend', '<input id=\"lonely\" role=\"combobox\" aria-label=\"Lonely\">')")
    with pytest.raises(WebPilotError, match="no list of options opened for .*: not a listbox-style dropdown; click it"):
        b.select("#lonely", "x")
    with pytest.raises(WebPilotError, match=r"not a combobox: .*; target the dropdown's input \(role=combobox"):
        b.select("#list", "x")
    # An option ref from a menu that closed before the click (it closes when the window loses focus).
    b.eval("document.body.insertAdjacentHTML('beforeend', '<ul id=\"menu\" role=\"listbox\"><li role=\"option\">Teams</li></ul>')")
    option = ref(b.snapshot(interactive=True)["text"], "option", "Teams")
    b.eval("document.getElementById('menu').remove()")
    with pytest.raises(WebPilotError, match=rf'ref {option} \(option "Teams"\) is gone: its menu closed; .* select'):
        b.click(option, timeout=1)


def test_a_page_no_extension_may_script_says_to_go_elsewhere(b):
    b.goto("chrome://version")
    with pytest.raises(WebPilotError, match="no extension may script .*goto a normal web page first"):
        b.snapshot()


# ------------------------------------------------------------------ scroll


def test_scroll_directions_amounts_and_targets(b, site):
    b.goto(site.url("long.html"))
    viewport = b.eval("innerHeight")
    res = b.scroll("down")
    assert res["y"] == round(viewport * 0.8) == b.eval("Math.round(scrollY)")
    assert b.scroll("down", amount=100)["y"] == round(viewport * 0.8) + 100
    assert b.scroll("up", amount=100)["y"] == round(viewport * 0.8)
    res = b.scroll("bottom")
    assert res["y"] == res["height"] - res["viewport"] and res["height"] > 4000
    assert b.scroll("top")["y"] == 0
    res = b.scroll("#middle")
    box = b.eval("(() => { const r = document.getElementById('middle').getBoundingClientRect(); "
                 "return [r.top, r.bottom]; })()")
    assert 0 < box[0] < box[1] < viewport  # in view
    middle = ref(b.snapshot(selector="body")["text"], "button", "Middle button")
    b.scroll("top")
    assert b.scroll(middle)["y"] == res["y"]
    with pytest.raises(WebPilotError, match="element not found"):
        b.call("scroll", to="#missing", timeout=1)


# ------------------------------------------------------------------ reads


def test_text_with_selector_and_max_chars(b, site):
    b.goto(site.url("basic.html"))
    full = b.text()
    assert full["title"] == "Basic" and "Some intro text." in full["text"] and full["truncated"] is False
    assert "Hidden paragraph" not in full["text"]
    assert b.text(selector="#list")["text"] == "Item one\nItem two\nItem three"
    short = b.text(max_chars=10)
    assert short["text"] == full["text"][:10] and short["truncated"] is True
    with pytest.raises(WebPilotError, match="selector not found: #missing"):
        b.text(selector="#missing")


def test_html_with_selector(b, site):
    b.goto(site.url("basic.html"))
    page = b.html()
    assert page["html"].startswith("<html") and "<title>Basic</title>" in page["html"]
    assert b.html(selector="#go")["html"].startswith('<button id="go"')
    with pytest.raises(WebPilotError, match="selector not found: #missing"):
        b.html(selector="#missing")
