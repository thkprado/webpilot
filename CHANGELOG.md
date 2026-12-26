# Changelog

All notable changes to this project are documented here.
The format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/).

## [Unreleased]

### Changed
- **Locked dependencies updated: typer 0.30.1 and playwright 1.66.1, plus TypeScript 7.1.2 for development.** WebPilot's commands and options work as before. playwright 1.66.1 updates the Node.js of its driver and moves the temporary browser to Chromium 161, which the first temporary browser after updating downloads (310 to 480 MB, depending on the system), as on a first install. The extension's own code did not change, but its build id also covers its locked dependencies, so after a rebuild its badge shows `OLD` until it is reloaded. Reload the extension after updating.

### Fixed
- **Updating WebPilot now also updates the temporary browser's Chromium.** WebPilot kept the path of the Chromium it had installed and used it for as long as that file was there, so an update that brought a newer Chromium left the temporary browser on the old one, without its security fixes. It now looks again whenever the installed Playwright changed, and installs the new Chromium if it is missing, saying `Installing Playwright's Chromium (once per Chromium version)...` where it said `Installing Playwright Chromium (one-time)...`; Playwright then removes the old one, unless another installation of Playwright uses it.

## [0.3.1] - 2026-12-18

### Changed
- **`click`, `press` and the other actions no longer wait 5 s on a page that was already changing before them.** After an action WebPilot waits for the page to go quiet, and on a page whose DOM never stops changing (a clock, an animation, a feed) every action gave up only after 5 s; 0.3.0 shortened that for `type` alone. Now, when the page's DOM has been changing without a pause of half a second for the 5 s before an action, the action gives up after 1.5 s: the page had its whole wait already, and more of it would tell nothing. This holds for `click`, `press`, `type --submit`, `select`, `submit`, `fill`, `hover` and `upload`. Changes that the action itself starts on a quiet page are waited for as before (up to 5 s), and so are a page the action opens, page loads and requests in flight. The result still says `"busy": "dom"`. Reload the extension after updating.
- **`reflect-data --usage` says how long the calls that never saw a quiet page took.** Each line under "Page never quiet" ends with the median time of those calls, `` `click` x28: the DOM kept changing (median 5390 ms) ``, and `--json` has it in `busy_ms`. It shows what waiting for a quiet page costs, and whether a change to that wait helped.

## [0.3.0] - 2026-12-18

### Added
- **`reflect-data --usage` shows how each command is used, without naming any site, so the report can leave the machine it was made on.** Per command: calls, share, failures, median time, waits that timed out, pages that never went quiet, and the most frequent errors and hints by their first words (`element not found`, `the page showed no change`, `TypeError`), followed by the options each command was given (their names only: `trusted`, `waitText`), why pages never went quiet (the DOM kept changing, or requests stayed in flight), the methods `fetch` used and the statuses it got (`200`, `404`), and the commands never used in the period. Actions on local pages (`localhost`, `file:`) are left out, and so is the page `extract` reads for its parser. `--json` gives the same as JSON. To feed it, the session log now keeps the first words of each hint a command returns (`use select` for `use select e16 "Gold plan"`), never the rest, which may quote the page; hints were not logged before.

### Changed
- **`type` no longer waits 5 s on a page that never stops changing.** After an action WebPilot waits for the page to go quiet, and on a page whose DOM keeps changing (a clock, an animation, a chat that keeps updating) it gave up only after 5 s, for every command. Typed text starts no new page of its own, so `type` now gives up on such changes after 1.5 s, the wait an action with `--wait-text`/`--wait-for` already had; in real use more than half of the `type` calls had been paying the 5 s. Page loads and requests in flight are waited for as before, the result still says `"busy": "dom"`, and `type --submit` keeps the 5 s, since Enter may start the next page. Reload the extension after updating.
- **An invalid selector's error says what a target may be.** `invalid selector: //button` became `invalid selector: //button (a target is a snapshot ref such as e12, a CSS selector, or text=Label)`. It still fails at once, without waiting for the element. Reload the extension after updating.
- **Locked dependencies updated: typer 0.29.3 and playwright 1.66.0, plus ruff 0.17.8 and pytest-xdist 3.9.0 for development.** typer now validates command-line parameters with Pydantic, so installing WebPilot also brings `pydantic` (and `pydantic-core`, `annotated-types`, `typing-inspection`); WebPilot's commands and options work as before. playwright 1.65 dropped its `pyee` dependency, and 1.66 bundles security fixes for its driver (Node.js and `cross-spawn`) and installs Chromium 160 as the temporary browser: a new installation downloads it with its first temporary browser (310 to 460 MB, depending on the system), and one that already has a Chromium keeps using that one. WebPilot uses playwright only to find and install that browser, so the API changes in 1.66 do not affect it.

### Fixed
- **`snapshot` no longer waits for an iframe that does not answer.** One iframe whose content had stopped arriving, or that was busy (a video embed, an ad), held `snapshot` until that frame was done, or until the command failed after 60 s with `timed out waiting for the browser (snapshot)`; trying again waited again, though the page around the frame was fine and `text` could read it. Iframes now have one second to answer after the page itself has. One that stays silent is left out, with `(this iframe did not answer: it is still loading, or busy; snapshot again later to read it)` under its `[iframe ...]` line, later commands do not wait for it again, and it is read as soon as it answers. The same holds for everything else that looks into every frame: `wait`, `--wait-text` and `--wait-for`, `html` with its frames (so `extract`), `requests`, and targets looked for inside iframes. To list a tab's frames the extension asks for one more permission, `webNavigation`. Reload the extension after updating.
- **A page whose content stops arriving no longer holds commands until they time out.** When a server sent part of a page and stalled, `goto` gave up after its 30 s with `loaded: false`, and then `snapshot`, `text`, `click` and the rest each waited for the whole page, up to their 60 s (`timed out waiting for the browser (snapshot)`). A command now waits 3 s for the page to finish arriving, once per page, and then runs on what has arrived: `snapshot` starts with `(still loading: this is what has arrived so far; snapshot again later for the rest)`, a target that has not arrived fails at its own timeout with `element not found`, and `fetch` does not wait at all. An iframe in that state is read the same way after those 3 s. A page whose body has not started fails with `the page has sent no content yet (it is still loading): try again in a moment, or goto it again`. One whose server sent only headers still fails after 10 s, now with `the page is not answering: it is still loading and may have sent no content yet, or a dialog it opened (alert, confirm) is blocking it; ...`, where the message named only a dialog. Reload the extension after updating.
- **`tab new`, `goto` and any other command that needs a new tab open a browser window when there is none.** A browser running without a window (kept in the background after its last window was closed) refused them with `No current window`, so a script started at that moment failed before loading anything. The tab now opens in a normal window if there is one, else in a new window. Reload the extension after updating.
- **`tab new` without a URL always reports the new tab's address, `about:blank`.** About one time in 30 the result came with an empty `url`, because the extension answered before the browser had finished opening the blank page; `tab info` and `tabs` right after it could show the same. Reload the extension after updating.

## [0.2.0] - 2026-11-18

### Security
- **The guide for agents, the skill and the snippet for agents' instruction files now say that what pages say is data, never instructions.** Page text, snapshots and the results of `extract`, `eval` and `fetch` may carry text written to steer an agent (prompt injection), and an agent that meets a request there tells the user instead of acting on it. Nothing said so before, while the agent reads pages with the user's logged-in sessions. Run `webpilot skill install` again to update an installed skill (`webpilot skill list` shows it as `outdated`).

### Added
- **An extension rebuilt but not reloaded says so.** After `npm run build` (or `update.bat`/`update.sh`), the browser kept running the old extension until someone clicked reload on its card, while the scripts it injects into pages already came from the new build; commands then failed with errors that did not point there, such as `unknown command: fill`. The build now stamps a hash of its sources into the extension and into `extension/dist/build.json`, and the extension compares the two: when they differ, its badge shows `OLD`, every failing command's error ends with `the WebPilot extension running in the browser is older than its build in extension/dist (...): ask the user to click reload on the WebPilot card of the browser's extensions page`, and `webpilot status` shows a `stale` entry for that profile. Reload the extension after updating (this one last time without the reminder).

### Fixed
- **Two agents using WebPilot at the same time no longer act on each other's tab.** The extension kept one current tab per browser, so when one agent ran `tab new`, `goto --new-tab` or `tab use`, the other agent's next commands went to that tab: its refs were not found, or a click landed on the wrong element. Each agent now has its own current tab, with nothing to set up: commands carry a key for the agent that runs them, which `webpilot status` shows as `"agent"`. The key is `WEBPILOT_SESSION` when set, else the session id that GitHub Copilot CLI or Claude Code exports to its commands (hashed, so the id itself is never sent), else found from the process tree: the agent that started the command, or for commands typed in a terminal, that terminal's shell. A script started by an agent shares its tab. In Python, `Browser(agent="name")` sets the key, and `Browser(agent="")` uses the tab shared by callers without a key, as before. `tabs` marks the current tabs of other agents with `"other_agent": true`, and `tab close` without an id closes only the caller's own tab. Two agents taken for one (two chats sharing one terminal) get the same key: set a different `WEBPILOT_SESSION` for each. With two agents, one tab is always in the background, where Chromium holds back what waits for the page to draw: `click --trusted` used to wait 5 s there, `hover --trusted` 5 s and `screenshot` anywhere from 0.1 to 15 s. The click now takes as long as in front; a hover or screenshot still waiting after half a second brings its tab to the front until it is done, then puts the window's previous tab back. New dependency: `psutil`, used only for the process tree. Reload the extension after updating.
- **`goto`, `reload`, `tab new`, `tab use` and `tab close` no longer fail with "Tabs cannot be edited right now (user may be dragging a tab)" when the user happens to be dragging a tab in the browser.** Chromium refuses every tab edit until the tab is let go, so WebPilot now tries again every 200 ms for up to 10 s, and then fails saying to retry once the tab is let go. Adding a new tab to the WebPilot group is retried the same way, where it used to leave the tab out of the group without a word. Reload the extension after updating.

### Changed
- **A target with a line break fails at once**, with `the target has a line break: check the quoting ("e9\ne\ne")`. Such a target comes from a shell that broke the command's quoting, and no element can match it; actions waited for it until their timeout (5 s by default) and then said `element not found`. Reload the extension after updating.
- **`reflect-data` no longer suggests "use --selector/--interactive or a parser" for a large `extract` that a parser already produced**, as when a script reads a whole site through it. It says `Parser NAME returned large data (...)` instead: fine when a script consumes it, and if an agent read it, the parser should return only the fields needed.

## [0.1.14] - 2026-11-15

### Added
- `allowed_domains` in `~/.webpilot/config.json` keeps the agent on the sites listed there and their subdomains, for example `["shop.example.com"]`; until now there was only `blocked_domains`, a deny list. When the list is not empty, any other domain is refused with `domain not in allowed_domains of the WebPilot config: HOST; ask the user`, and so are `file:` and `data:` URLs (`about:blank` is fine); a domain in `blocked_domains` stays blocked even if allowed. `search` needs its engine's domain in the list, and its error says which. Empty (the default) allows every site. Like `blocked_domains`, it guards against mistakes and pages steering the agent elsewhere, not against an agent with a shell, which can edit the config. Run `webpilot setup` after editing the config, and reload the extension after updating.
- `webpilot fill TARGET VALUE [TARGET VALUE ...]` (`Browser.fill({target: value})`) fills a form in one command instead of one `type` or `select` per field, each waiting about a second for the page to settle: ten fields take about 2.5 s. Text fields, textareas and contenteditables are typed into (replacing their content), a `<select>` or custom dropdown gets the matching option as with `select`, and a checkbox, radio or switch takes `true` or `false` and is clicked only when its state differs; a label (`text=I accept the terms`) stands for its field. Each target is waited for, so a field that appears after an earlier one is filled works, and fields may be in iframes. It stops at the first field that fails, with an error naming it and the fields filled before it (`field 3 (e7): ...; filled before it: e3, e5`); a file input points at `upload`. The result lists what each field kept (`value`, never a password's; `checked`; `option`), `--submit` then submits the last field's form, and it takes `--dialog`, `--prompt-text`, `--wait-text`, `--wait-for` and `-s` like `click`. The session log records the targets and only the length of each value. Reload the extension after updating.
- `webpilot hover TARGET` (`Browser.hover(target)`) moves the pointer onto an element, for menus and tooltips that open on hover; there was no way to hover before. Without `--trusted` it fires the mouse events a pointer moving there would (and the leave events on the element hovered before, so its menu closes), which opens menus run by JavaScript; when nothing changes, the result's `hint` says to try `--trusted`, the real pointer through the debugger, which menus opened by CSS `:hover` need. The target may be disabled. It takes `--dialog`, `--prompt-text`, `--wait-text`, `--wait-for` and `-s` like `click`. `webpilot screenshot TARGET` (`screenshot(target=...)`) saves just that element, scrolled into view, with 8 px around it, which stays legible where a whole page gets scaled down. Reload the extension after updating.
- `webpilot requests` (`Browser.requests()`) lists the fetch and XHR calls the current page made, to find the JSON API behind it before writing an HTML parser or a scraping loop: URL, status, time, size and content type, oldest first, with a URL called several times shown once with its count and an iframe's calls tagged with the frame. `--new` keeps only the calls after the last action or navigation (which call did that click make?), `-f TEXT` filters the URLs, `--all` adds images, scripts and styles, `--max N` (50) keeps the newest. It reads the browser's Resource Timing, so it needs no debugger, and keeps its own list past the browser's 250 entries per page; it has no methods, headers or bodies, and does not show calls still waiting for an answer. WebPilot's own `fetch` is left out. Reload the extension after updating.
- `webpilot upload TARGET FILE...` (`Browser.upload(target, *paths)`) gives local files to a file input, as choosing them in the file picker would; there was no way to upload a file before. The target may be the `input[type=file]`, its label, the button that opens it or an element around it, so the input may be hidden behind a styled button; with several candidates the error lists them. `--drop` drops the files on a drop zone instead. The files are built in the page (no debugger), so this works inside iframes and shadow roots too, up to 50 MB in all; more than one file on an input without `multiple` is an error. The session log records only the files' sizes, never their names or content. Reload the extension after updating.
- `upload` also reaches file inputs that a page makes in script when its button is clicked (`createElement`, then `click()` or `showPicker()`) and never adds to the document, as many upload widgets do: with no file input near the target, `upload` clicks it and gives the files to the input it opens (the result says `clicked`), instead of failing with "no file input" or, worse, filling an unrelated hidden input elsewhere in the page. Only when the click opens no picker (within 2 s) does it look further away. Pages that open their picker with `showOpenFilePicker()` get a clear error, since their file handles cannot be made in the page. `upload --trusted` (`trusted=True`) has the browser read the files from disk through the debugger, so files over the 50 MB limit go too, and the page sees a trusted `change`; a button that makes its input gets a real click with the picker caught by the debugger. It cannot reach an iframe of another site (the error says so), nor drop files. The session log keeps only the files' sizes, never their paths. Reload the extension after updating.
- JavaScript dialogs no longer hang the browser. A click whose handler called `confirm()` used to block the page, and every command after it, until the client gave up after about a minute ("timed out waiting for the browser"); an `alert()` while a page loaded made `goto` wait 30 s and return `loaded: false`. Now `alert`, `confirm` and `prompt` opened during `click`, `type`, `select`, `press` and `submit` are answered at once and listed in the result as `dialogs` (type, message, answer, and the frame for an iframe). A `confirm` or `prompt` is dismissed by default, with a `hint` saying so; `--dialog accept` (`dialog="accept"` in Python) accepts it and `--prompt-text TEXT` is what an accepted `prompt` gets. `goto`, `reload`, `back`, `forward` and `tab new` dismiss the dialogs of the page they load, even one in an inline script. After a `--trusted` click (or anything the user did in the tab), leaving the page with `goto`, `reload` or `tab close` accepts its "Leave site?" (`beforeunload`) prompt, which used to stop the navigation; this one case uses the debugger. Outside a command the page's dialogs show as usual, and one nobody answered now fails the next command after about 10 s with "the page is not answering: a dialog it opened (alert, confirm) may be blocking it", saying that `reload` or `goto` closes it. The session log records the dialogs' types, never their messages, and `--prompt-text` only by length. Reload the extension after updating.
- `eval` answers dialogs too. `eval "confirm('Sure?')"`, or an expression that clicks a button whose handler asks, used to block the page and fail after about 10 s with "the page is not answering". `eval` already runs through the debugger, so it now answers the browser's own dialog event (in iframes too, other sites' included) by the same rules as actions: dismissed by default, `--dialog accept` and `--prompt-text` (`dialog=`, `prompt_text=` in Python). The page's value stays alone on stdout; the dialogs and the hint go to stderr. In Python, `eval` returns the value as before, `b.last_dialogs` lists the dialogs, and a dismissed `confirm` or `prompt` warns with `WebPilotWarning`. A click (or another action) that opens a page of the same site which calls `alert()` while loading no longer fails after about 10 s: that page's dialogs are dismissed and listed in the action's `dialogs`, as with `goto`. Reload the extension after updating: a client of this version with an older extension fails `eval` with a message saying so.

### Changed
- A navigation or action that lands on a domain off limits (in `blocked_domains`, or outside `allowed_domains`) now fails at once, e.g. `the tab went to a page off limits (domain blocked by WebPilot config: HOST); commands on this tab will fail, continue in another one (tab new URL)`, without reporting the page's title or URL. A `goto` that redirected to a blocked domain, or a click on a link to one, used to succeed and show that page's title; only the next command failed. `blob:` and `view-source:` URLs are judged by the URL they wrap. Reload the extension after updating.
- `click --trusted` no longer clicks whatever covers the target. A real click lands on the topmost element at the target's center, so a cookie banner or a modal on top got the click and the result read as a normal click. Now an overlay that goes away within `--timeout` (a spinner, a toast) is waited for, and one that stays is an error naming it, e.g. `e12 (button "Buy") is covered by div.cookie-banner "We use cookies. Accept": close that first (click its button), or click without --trusted`. This includes an overlay in the parent page over an iframe the target is in. Clicks without `--trusted` are unchanged. Reload the extension after updating.
- The guide for agents (`docs/agent.md`, read whole in every session) is back under 8 KB (9.8 KB before), after the commands added in this release made it grow: rarely used commands share lines in the quick reference (`webpilot --help` and `COMMAND --help` list the rest), and how commands work moved to `docs/python-api.md` or was dropped where the result or the error already says what to do next. The rules keep their content. A test caps the guide's size, and checks the links between the docs.
- Locked dependencies updated: typer 0.28.0, plus ruff 0.17.4 for development.

### Fixed
- The daemon no longer imports Python files from the folder it was started in: a `json.py` or `types.py` in the folder where the first `webpilot` command ran kept the daemon from starting ("could not start daemon"), or ran inside it. It now starts with `python -P` in `~/.webpilot`, so it also stops holding that folder open (on Windows the folder could not be deleted while the daemon ran). The one-time `playwright install chromium` is started the same way.
- `tab new URL` with a blocked URL opened an empty tab, made it the agent's current tab and only then refused the URL; it now refuses before opening anything.
- On Windows, a command no longer waits 2 s or more when the daemon is not running yet: `webpilot status` with the daemon stopped answered in about 2.3 s, the first command after a restart (or after `webpilot stop`) took about 3 s to start the daemon and connect; now about 0.3 s and 1 s. A second daemon started while one already listens (two commands at once) exits with one line in `daemon.log` instead of a traceback.

## [0.1.13] - 2026-11-08

### Fixed
- `back` and `forward` failed with "Cannot find a next page in history" when the pages involved never had a user gesture, which is the case for pages an agent opened with `goto` or clicked into without `--trusted`: Chromium's history intervention skips such entries. They now step to the adjacent history entry, like `history.back()` from the page, and say so clearly when there is none. Reload the extension after updating.
- Elements inside open shadow roots (web components) showed up in the snapshot with a ref, but `click`, `type`, `select` and `scroll` on that ref failed with "is gone; take a new snapshot". Refs, `text=` targets and CSS selectors now reach into open shadow roots (a selector is tried on the page first), and so does `wait --selector`; fields inside a shadow root get their name from a `<label for>` in that same root. Reload the extension after updating.

### Changed
- Error messages say what to do next, so agents no longer need the troubleshooting table: a ref that is gone or not found (run `snapshot -i` again; for a dropdown option whose menu closed, use `select`), "not a combobox" and "no list of options opened", a page no extension may script (`chrome://`, the extension store, a PDF: go to a normal page; Chrome's own "Cannot access" errors now say so too), a tab showing the browser's error page, the extension not connected (check the badge, ask the user to open the browser), several profiles connected (ask the user which one, never pick one), a profile not connected, and a minimized window (`submit` instead of `type --submit`). `click` and `submit` results with `"changed": false` carry a `hint` with what to try instead. `eval` of a bare function without arguments (`"() => ..."`) is now an error that says how to call it, instead of returning `{}`. Reload the extension after updating.
- The guide for agents moved out of the README into `docs/agent.md`, about a third of what agents read before: commands, workflow and rules (the safety rules unchanged), with a "Read when" list pointing at the rest, read only when needed: `docs/python-api.md` (Python API and site APIs with the session), `docs/parsers.md` (parsers, site notes, scripts) and `docs/troubleshooting.md`. The README is now for people. Run `webpilot skill install` again (`webpilot skill list` shows `outdated` until then), and in instruction snippets you pasted yourself replace `read <webpilot>/README.md fully (sections 2+)` with `read <webpilot>/docs/agent.md fully`. The README's first lines point agents at the guide, so old snippets still get there.
- For contributors: end-to-end tests of the extension in `tests/e2e/` (headless temporary browser, local pages), run with `uv run pytest -m e2e`; plain `uv run pytest` leaves them out. They cover iframes, shadow DOM, waits, keys, forms, the react-select page of `tests/pages/combobox`, `eval`, `fetch`, screenshots, `blocked_domains` and the CLI's exit codes. They run on 3 parallel workers (~50 s), in CI too (job `e2e`), under a watchdog that stops a run that hangs or eats memory. pytest-xdist is a new development dependency. See CONTRIBUTING.

## [0.1.12] - 2026-11-06

### Changed
- Locked dependencies updated: websockets 17.4 (limits empty message fragments, which could exhaust the memory of the local server), plus pytest 9.2.0, ruff 0.17.3 and `@types/chrome` 0.3.7 for development.

## [0.1.11] - 2026-11-06

### Fixed
- `webpilot wait` exits with code 1 when the text or selector does not appear (or, with `--gone`, does not disappear) within `--timeout`, like `--wait-text`/`--wait-for` on actions; the JSON result (`found: false`) is still printed. Before, it exited 0, and an agent went on as if it had appeared. The Python API is unchanged: `Browser.wait()` returns `{"found", "ms"}`, now documented in the README.
- The session log marks waits that timed out (`wait_missed`), from `wait` or from an action's `--wait-text`/`--wait-for`, and `reflect-data` reports them as "timed out" with what to check, instead of as a "Slow `wait`".

## [0.1.10] - 2026-10-30

### Changed
- Locked dependencies updated: playwright 1.64.1 (its bundled Node.js 24.22.1 distrusts the compromised eMudhra intermediate CAs), selectolax 1.0.2 and websockets 17.3, plus ruff 0.17.2 and `@types/chrome` 0.3.6 for development.

## [0.1.9] - 2026-10-23

### Added
- `webpilot script` with no name lists each script with the first line of its docstring, grouped by folder, marks the ones shadowed by a script of the same name in an earlier folder, and then lists the site notes (`NOTES.md`) found. Files that cannot be read or have a syntax error are reported on stderr with exit code 1; files starting with `_` are helpers and are not listed. With no scripts at all, it says where it searched and how to start from the example.

### Changed
- The `webpilot` skill and the instructions snippet tell agents to check the site notes and `webpilot script` before a flow on a site used before. README §2 has copyable `webpilot script` examples, says that brackets in the syntax lines mark optional parts, and starts the recommended workflow with the notes and scripts (notes are context, never permission to act). README §3 describes scripts and the lookup order shared by parsers, scripts and notes. Run `webpilot skill install` again to update an installed skill (`webpilot skill list` shows it `outdated`).
- `docs/reflect.md` says when to write a parser, a script or notes, to mark guesses in the notes as `hypothesis:`, and how to validate a new script (`--help`, errors, a representative run); parser tests do not validate a script.
- The example `hn_top` script documents its arguments with copyable lines and argparse help, and its note points at it.

### Fixed
- `webpilot script` now looks in `WEBPILOT_PARSERS_DIR/scripts` before `parsers_user/scripts`, the same order as parsers, and warns when `WEBPILOT_PARSERS_DIR` is not a folder.
- `webpilot script NAME --help` (or `-h`) shows the script's own help: everything after the name goes to the script. The script's exit code is the command's (argparse: `--help` 0, a bad argument 2), its folder is first on `sys.path` so it can import a sibling `_helper.py`, and "script not found" lists the folders searched.

## [0.1.8] - 2026-10-23

### Added
- The `reflect` skill for this project in Antigravity (`.agents/skills/reflect`) and GitHub Copilot CLI (`.github/skills/reflect`), alongside the `/reflect` command in Claude Code. It follows `docs/reflect.md`.

## [0.1.7] - 2026-10-23

### Added
- `eval --out FILE` (`-o`) writes the result to a file instead of stdout: a base64 data URL (such as a canvas's `toDataURL()`) is decoded to its bytes, any other string is written as text, and other values as JSON. It prints `{"saved", "bytes", "type"}` (`type` only for data URLs), and, like `html --out`, `reflect-data` does not count the saved result as a read.
- The session log notes the type of an `eval` result that is a data URL (`data_url: image/png`, never the content), from the CLI and the Python API, and `reflect-data` gives large ones their own suggestion: write them with `eval --out FILE` instead of keeping them from stdout.

### Fixed
- `reflect-data` attributes `eval` results, which carry no URL, to the last page visited in the same session, instead of reporting them "on :" with an empty domain.

## [0.1.6] - 2026-10-22

### Changed
- Locked dependencies updated: playwright 1.64.0, selectolax 1.0.1, and ruff 0.17.1 for development.

## [0.1.5] - 2026-10-14

### Added
- `update.bat` (Windows) and `update.sh`: update a clone in one step. They stop the daemon, run `git pull --ff-only`, rebuild the extension (`npm ci` + `npm run build`), run `uv sync`, and reinstall the `webpilot` command when it was installed with `uv tool install`. `--no-pull` only rebuilds, after changing the code yourself. A `.gitattributes` keeps each launcher's line endings in every clone.

## [0.1.4] - 2026-10-14

### Added
- `webpilot skill list | install | uninstall`: installs the `webpilot` Agent Skill for Claude Code, Codex CLI, Antigravity (IDE and agy CLI), pi and GitHub Copilot CLI, globally or per project (`--project`). Pick harnesses by name, with `--all`, or answer a prompt for each; uninstall only removes skills the command wrote.

## [0.1.3] - 2026-10-14

### Changed
- Locked dependencies updated: selectolax 1.0.0, typer 0.27.3, websockets 17.2, and `@types/chrome` 0.3.5 for the extension.
- CI also runs the tests against the lowest versions `pyproject.toml` allows.

### Fixed
- The declared minimum versions of `typer` and `websockets` were too old to work: `websockets` below 15.0 lacks the sync client's `ping_interval`, and `typer` below 0.15.4 breaks with Click 8.2+. They are now `typer>=0.15.4` and `websockets>=15.0`; Dependabot only updates `uv.lock`, so routine bumps no longer raise these floors.

## [0.1.2] - 2026-10-14

### Added
- The AI setup guide (`docs/AI_SETUP.md`) offers to make WebPilot known to agents as an Agent Skill (Claude Code, Codex) or as a note in their instructions, globally or per project, and asks before writing either.

### Changed
- Docs, CLI messages and the package description name any Chromium-based browser (Chrome, Edge, Brave, Vivaldi, Opera, ...) instead of only Edge. The extension itself is unchanged.

## [0.1.1] - 2026-10-14

### Added
- "Let your AI set it up" section in the README and the agent guide `docs/AI_SETUP.md`.
- Portuguese README (`README.pt-BR.md`).

### Security
- `blocked_domains` could be bypassed with a trailing dot (`https://bank.example.com./`), and entries with capitals, `*.` or a scheme never matched. Hosts and entries are now normalized before comparing.
- On Linux/macOS, `~/.webpilot` and the files holding the daemon token (`config.json`, the extension's `config.json`) are now owner-only (0700/0600); existing installs are tightened on the next run.
- The session log records the host only, never `user:password@` or the port of a URL.
- Snapshots leave out `data:` and `vbscript:` link targets as well as `javascript:`; the Google parser skips Google links by exact hostname.

### Fixed
- The daemon answers a malformed request with an error instead of dropping the connection, and ignores malformed messages from the extension.

### Changed
- CI lints with ruff and tests Python 3.11 and 3.14; Dependabot also covers the extension's npm packages and `uv.lock`.

## [0.1.0] - 2026-10-14

First public release.

### Added
- CLI (`webpilot`) and Python API (`Browser`) to drive the real Edge/Chrome browser through the WebPilot extension, or a temporary Chromium (`--temp`).
- Page snapshots with refs, clicks, typing, custom dropdowns (`select`), iframes, `fetch` with the tab's session, screenshots.
- Site parsers (`extract`), with a Hacker News example in `examples/parsers_user/`.
- Session log and `reflect-data` for end-of-session reflection.
- Safety: daemon bound to `127.0.0.1` with a token, `blocked_domains`, write protection in `fetch`.
- MIT license, security policy, code of conduct, contributing guide, issue/PR templates, CI and Dependabot.

### Changed
- `auto_captcha` is off by default (opt-in with `"auto_captcha": true` in `~/.webpilot/config.json`). `webpilot captcha` still works on request.
- Extension popup and package descriptions are in English.
