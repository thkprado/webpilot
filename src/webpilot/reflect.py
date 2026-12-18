"""Summarises session logs into concrete optimisation suggestions for the agent."""

from __future__ import annotations

from collections import Counter, defaultdict
from statistics import median

from .session_log import domain as _domain
from .session_log import kind as _kind

RAW_READS = {"snapshot", "html", "text"}
ACTIONS = {"click", "type", "select", "press", "submit"}
PASSIVE = {"wait", "screenshot", "scroll"}  # skipped when looking for what a read was for
FLOW_READS = 5  # reads before actions on one domain that make it worth recording the flow
LARGE_OUTPUT = 20000
SLOW_MS = 15000
INTERNAL = {"extract", "fixture", "save"}  # html fetched for a parser, a fixture or a file: not read by the agent
BUSY_ACTIONS = 3  # actions on one domain whose page never went quiet before it is worth a suggestion


def _for_action(entries: list[dict], i: int) -> bool:
    """Whether read i was taken to find refs: an --interactive snapshot, or the next step acts on the page."""
    if (entries[i].get("args") or {}).get("interactive"):
        return True
    session = entries[i].get("session")
    for e in entries[i + 1:]:
        if e.get("session") != session:
            return False
        if e["cmd"] in RAW_READS or e["cmd"] in PASSIVE:
            continue
        return e["cmd"] in ACTIONS
    return False


def _credits(e: dict) -> list[tuple[str, int]]:
    """(domain, chars) shares of a read: inlined iframes count for their own domain."""
    frames = [(f.get("domain") or "", f.get("chars") or 0) for f in e.get("frames") or []]
    top = max((e.get("out_chars") or 0) - sum(c for _, c in frames), 0)
    return [(_domain(e.get("url")), top)] + [f for f in frames if f[0]]


def _on(name: str) -> str:
    return f" on {name}" if name else ""


def analyze(entries: list[dict]) -> dict:
    commands = Counter(e["cmd"] for e in entries)
    domains: dict[str, dict] = defaultdict(lambda: {
        "visits": 0, "raw_reads": 0, "raw_chars": 0, "action_reads": 0, "action_chars": 0,
        "parser_hits": 0, "parsers": set(), "errors": 0,
    })
    errors: Counter = Counter()
    parser_errors: dict[str, list[str]] = defaultdict(list)
    empty_parses: Counter = Counter()
    large: dict[tuple, list[int]] = defaultdict(list)  # (cmd, domain) -> sizes
    large_parsed: dict[tuple, list[int]] = defaultdict(list)  # (parser, domain) -> sizes of its extract results
    slow: dict[tuple, list[int]] = defaultdict(list)  # (cmd, domain) -> durations
    missed: dict[tuple, list[int]] = defaultdict(list)  # (cmd, domain) -> durations of waits that timed out
    busy: dict[tuple, list[dict]] = defaultdict(list)  # (domain, reason) -> actions that never settled
    data_urls: dict[str, list[dict]] = defaultdict(list)  # domain -> large eval results that were data URLs
    last_url: dict = {}  # session -> last URL seen, for entries that carry none (eval)

    for i, e in enumerate(entries):
        d = domains[_domain(e.get("url"))] if e.get("url") else None
        cmd = e["cmd"]
        internal = e.get("purpose") in INTERNAL
        if e.get("url"):
            last_url[e.get("session")] = e["url"]
        where = _domain(e.get("url") or last_url.get(e.get("session")))
        if d is not None:
            if cmd in ("goto", "tab.new"):
                d["visits"] += 1
            if cmd in RAW_READS and not internal:
                # Reads taken to act (snapshot -> click) are a flow to record, not content a parser could serve.
                kind = "action" if _for_action(entries, i) else "raw"
                credits = _credits(e)
                domains[max(credits, key=lambda c: c[1])[0]][f"{kind}_reads"] += 1
                for name, chars in credits:
                    domains[name][f"{kind}_chars"] += chars
            if cmd == "extract" and e.get("parser"):
                d["parser_hits"] += 1
                d["parsers"].add(e["parser"])
            if not e.get("ok", True):
                d["errors"] += 1
        if not e.get("ok", True):
            if cmd == "extract" and e.get("parser"):
                parser_errors[e["parser"]].append(e.get("error", ""))
            else:
                errors[(cmd, (e.get("error") or "")[:120])] += 1
        if cmd == "extract" and e.get("parser") and e.get("empty"):
            empty_parses[e["parser"]] += 1
        if not internal and (e.get("out_chars") or 0) > LARGE_OUTPUT:
            if e.get("data_url"):
                data_urls[where].append(e)
            elif cmd == "extract" and e.get("parser"):
                large_parsed[(e["parser"], where)].append(e["out_chars"])
            else:
                large[(cmd, where)].append(e["out_chars"])
        if e.get("wait_missed"):
            missed[(cmd, where)].append(e.get("ms") or 0)
        elif (e.get("ms") or 0) > SLOW_MS:
            slow[(cmd, where)].append(e["ms"])
        if e.get("busy"):
            busy[(e.get("frame_domain") or _domain(e.get("url")), e["busy"])].append(e)

    def is_flow(d: dict) -> bool:
        return d["action_reads"] >= FLOW_READS and d["action_reads"] > d["raw_reads"]

    suggestions = []
    for name, d in sorted(domains.items(), key=lambda kv: -kv[1]["raw_chars"]):
        if name and d["raw_reads"] >= 2 and not d["parsers"] and not is_flow(d):
            suggestions.append(
                f"Write a parser for {name}: {d['raw_reads']} raw page reads ({d['raw_chars']} chars) and no parser. "
                "If the page loads its data after it opens, `webpilot requests` there shows the JSON call a script "
                "could fetch instead."
            )
    for name, d in sorted(domains.items(), key=lambda kv: -kv[1]["action_reads"]):
        if name and is_flow(d):
            content = (f" A parser is worth it only if its data is needed again ({d['raw_reads']} other reads)."
                       if d["raw_reads"] >= 2 and not d["parsers"] else "")
            suggestions.append(
                f"Record the flow on {name}: {d['action_reads']} reads ({d['action_chars']} chars) taken to find refs "
                "before click/type. Note its steps in parsers_user/NOTES.md (or a script in parsers_user/scripts/ "
                f"if it repeats) and use `snapshot -i`/`--selector` to keep reads small.{content}"
            )
    for name, errs in parser_errors.items():
        suggestions.append(f"Fix parser {name}: {len(errs)} failure(s), last: {errs[-1]}")
    for name, count in empty_parses.items():
        suggestions.append(f"Parser {name} returned empty data {count} time(s): the site layout may have changed.")
    for (cmd, err), count in errors.items():
        if count >= 2:
            suggestions.append(f"Repeated error in `{cmd}` ({count}x): {err}")
    for (cmd, name), sizes in sorted(large.items(), key=lambda kv: -sum(kv[1]))[:5]:
        times = f"{len(sizes)}x, up to " if len(sizes) > 1 else ""
        suggestions.append(
            f"Large output ({times}{max(sizes)} chars) from `{cmd}`{_on(name)}: use --selector/--interactive or a parser."
        )
    for (parser, name), sizes in sorted(large_parsed.items(), key=lambda kv: -sum(kv[1]))[:5]:
        times = f"{len(sizes)}x, up to " if len(sizes) > 1 else ""
        suggestions.append(
            f"Parser {parser} returned large data ({times}{max(sizes)} chars){_on(name)}: fine when a script consumes "
            "it; if an agent read it, have the parser return only the fields needed."
        )
    for name, evals in sorted(data_urls.items(), key=lambda kv: -sum(e["out_chars"] for e in kv[1])):
        types = ", ".join(sorted({e["data_url"] for e in evals}))
        count, them = (f"{len(evals)} data URLs", "them") if len(evals) > 1 else ("a data URL", "it")
        suggestions.append(
            f"`eval` returned {count} ({types}, up to {max(e['out_chars'] for e in evals)} chars){_on(name)}: "
            f"if a script keeps {them}, write {them} with `eval --out FILE`, which decodes {them}."
        )
    for (name, reason), acts in sorted(busy.items(), key=lambda kv: -len(kv[1])):
        if len(acts) < BUSY_ACTIONS:
            continue
        unmarked = sum(1 for a in acts if not {"waitText", "waitSelector"} & set(a.get("args") or {}))
        what = "the DOM kept changing, e.g. a running clock" if reason == "dom" else "requests stayed in flight (polling)"
        tip = (f" {unmarked} of them had no --wait-text/--wait-for: with a marker of the next state the wait is shorter."
               if unmarked else "")
        suggestions.append(
            f"Page never went quiet after {len(acts)} actions on {name}: {what} (avg "
            f"{round(sum(a.get('ms') or 0 for a in acts) / len(acts))} ms).{tip} Note it in parsers_user/NOTES.md."
        )
    for (cmd, name), times in sorted(missed.items(), key=lambda kv: -sum(kv[1])):
        what = "`wait`" if cmd == "wait" else f"--wait-text/--wait-for of `{cmd}`"
        count = f"{len(times)}x" if len(times) > 1 else "once"
        suggestions.append(
            f"{what} timed out {count}{_on(name)} (up to {max(times)} ms): the marker never came, and each miss "
            "costs the whole timeout. Read the page right after (`eval`/`text`) to see why, pick a marker that "
            "this state shows, and note it in parsers_user/NOTES.md."
        )
    for (cmd, name), times in sorted(slow.items(), key=lambda kv: -max(kv[1]))[:5]:
        count = f"{len(times)}x, up to " if len(times) > 1 else ""
        suggestions.append(f"Slow `{cmd}` ({count}{max(times)} ms){_on(name)}.")

    return {
        "entries": len(entries),
        "commands": dict(commands.most_common()),
        "domains": [
            {"domain": k, **{kk: (sorted(vv) if isinstance(vv, set) else vv) for kk, vv in v.items()}}
            for k, v in sorted(domains.items(),
                               key=lambda kv: -(kv[1]["visits"] + kv[1]["raw_reads"] + kv[1]["action_reads"]))
            if k
        ],
        "errors": [{"cmd": c, "error": m, "count": n} for (c, m), n in errors.most_common()],
        "suggestions": suggestions,
    }


LOCAL_HOSTS = {"localhost", "127.0.0.1", "::1"}


def _local(url: str | None) -> bool:
    """A page served from this machine: WebPilot's own test pages, not real use."""
    return bool(url) and (url.startswith("file:") or _domain(url).strip("[]") in LOCAL_HOSTS)


VALUE_OPTIONS = {"waitText", "waitSelector", "selector", "filter", "dialog"}  # options that carry a value
METHODS = {"GET", "HEAD", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"}
BUSY = {"dom": "the DOM kept changing", "network": "requests stayed in flight"}


def _options(args: dict) -> list[str]:
    """The names of the options a command was given: flags (sent as True) and those that carry a value.
    Never the values. `clear` is on by default, so it says nothing."""
    return sorted(k for k, v in args.items() if (v is True and k != "clear") or (k in VALUE_OPTIONS and v))


def usage(entries: list[dict], commands: list[str]) -> dict:
    """How each command is used: calls, failures, time, the options given (names only), why the page
    never went quiet, the first words of its hints and errors, and for `fetch` the methods and the
    statuses of the answers (a 405 tells a request replayed with the wrong method from a 404). No domain, URL or page text, so the report can leave the machine.
    `commands` lists every command the log may name, to show those never used. Actions on local pages
    (test pages) are left out."""
    stats: dict[str, dict] = defaultdict(lambda: {"calls": 0, "failed": 0, "ms": [], "wait_missed": 0,
                                                  "busy": Counter(), "busy_ms": defaultdict(list),
                                                  "options": Counter(),
                                                  "hints": Counter(), "errors": Counter()})
    methods: Counter = Counter()
    statuses: Counter = Counter()
    last_url: dict = {}  # session -> last URL seen, for entries that carry none (eval)
    local = 0
    days = set()
    for e in entries:
        if e.get("url"):
            last_url[e.get("session")] = e["url"]
        if _local(e.get("url") or last_url.get(e.get("session"))):
            local += 1
            continue
        if e.get("purpose") == "extract":  # the page `extract` read for its parser: part of that extract
            continue
        if e.get("ts"):
            days.add(e["ts"][:10])
        s = stats[e["cmd"]]
        s["calls"] += 1
        if e.get("ms") is not None:
            s["ms"].append(e["ms"])
        if not e.get("ok", True):
            s["failed"] += 1
            s["errors"][_kind(e.get("error"))] += 1
        s["wait_missed"] += bool(e.get("wait_missed"))
        if e.get("busy"):
            reason = e["busy"] if e["busy"] in BUSY else "other"
            s["busy"][reason] += 1
            if e.get("ms") is not None:  # how long such a call took: what the wait for a quiet page cost
                s["busy_ms"][reason].append(e["ms"])
        if e.get("hint"):
            s["hints"][e["hint"]] += 1
        args = e.get("args") if isinstance(e.get("args"), dict) else {}
        s["options"].update(_options(args))
        if e["cmd"] == "fetch":
            method = str(args.get("method") or "GET").upper()
            methods[method if method in METHODS else "other"] += 1
            status = e.get("status")
            if isinstance(status, int):  # absent when the fetch itself failed (counted in `failed`)
                statuses[str(status) if 100 <= status < 600 else "no status"] += 1
    total = sum(s["calls"] for s in stats.values())
    return {
        "entries": total,
        "local_left_out": local,
        "days": len(days),
        "first": min(days, default=None),
        "last": max(days, default=None),
        "commands": [
            {"cmd": cmd, "calls": s["calls"], "share_pct": round(100 * s["calls"] / total, 1),
             "failed": s["failed"], "failed_pct": round(100 * s["failed"] / s["calls"], 1),
             "median_ms": round(median(s["ms"])) if s["ms"] else None,
             "wait_missed": s["wait_missed"], "busy": sum(s["busy"].values()),
             "busy_by": dict(s["busy"].most_common()),
             "busy_ms": {k: round(median(v)) for k, v in s["busy_ms"].items()},
             "options": dict(s["options"].most_common()),
             "hints": dict(s["hints"].most_common()), "errors": dict(s["errors"].most_common())}
            for cmd, s in sorted(stats.items(), key=lambda kv: -kv[1]["calls"])
        ],
        "fetch": {"methods": dict(methods.most_common()), "statuses": dict(sorted(statuses.items()))},
        "never_used": sorted(set(commands) - set(stats)),
    }


def usage_markdown(report: dict, sessions: list[str]) -> str:
    period = (f"{report['first']} to {report['last']}, {report['days']} day(s) with use" if report["days"]
              else ", ".join(sessions) or "no sessions")
    lines = [f"# WebPilot usage ({period})", "",
             f"{report['entries']} logged commands; {report['local_left_out']} on local pages (localhost, file:) "
             "left out. No domains, URLs or page text: only command names and the first words of WebPilot's "
             "messages.", "",
             "| command | calls | share | failed | median ms | waits missed | page never quiet |",
             "|---|---|---|---|---|---|---|"]
    for c in report["commands"]:
        lines.append(f"| {c['cmd']} | {c['calls']} | {c['share_pct']} % | {c['failed']} ({c['failed_pct']} %) | "
                     f"{'' if c['median_ms'] is None else c['median_ms']} | {c['wait_missed']} | {c['busy']} |")
    for title, key in (("Errors", "errors"), ("Hints", "hints"), ("Options used", "options")):
        rows = [f"- `{c['cmd']}` x{n}: {k}" for c in report["commands"] for k, n in c[key].items()]
        if rows:
            lines += ["", f"## {title}"] + rows
    rows = [f"- `{c['cmd']}` x{n}: {BUSY.get(k, k)}" + (f" (median {c['busy_ms'][k]} ms)" if k in c["busy_ms"] else "")
            for c in report["commands"] for k, n in c["busy_by"].items()]
    if rows:
        lines += ["", "## Page never quiet"] + rows
    fetch = report["fetch"]
    if fetch["methods"]:
        lines += ["", "## fetch"] + [f"- {name}: " + ", ".join(f"{k} x{n}" for k, n in fetch[key].items())
                                     for name, key in (("methods", "methods"), ("statuses", "statuses")) if fetch[key]]
    lines += ["", "## Never used", ", ".join(report["never_used"]) or "(none)"]
    return "\n".join(lines)


def to_markdown(report: dict, sessions: list[str]) -> str:
    lines = [f"# WebPilot session report ({', '.join(sessions) or 'no sessions'})", "",
             f"{report['entries']} logged actions.", ""]
    lines.append("## Suggestions")
    lines += [f"- {s}" for s in report["suggestions"]] or ["- Nothing obvious to optimise."]
    lines += ["", "## Domains",
              "| domain | visits | raw reads | raw chars | reads to act | parser hits | parsers | errors |",
              "|---|---|---|---|---|---|---|---|"]
    for d in report["domains"]:
        lines.append(f"| {d['domain']} | {d['visits']} | {d['raw_reads']} | {d['raw_chars']} | "
                     f"{d['action_reads']} | {d['parser_hits']} | {', '.join(d['parsers'])} | {d['errors']} |")
    lines += ["", "## Commands", ", ".join(f"{k}: {v}" for k, v in report["commands"].items())]
    if report["errors"]:
        lines += ["", "## Errors"] + [f"- `{e['cmd']}` x{e['count']}: {e['error']}" for e in report["errors"]]
    return "\n".join(lines)
