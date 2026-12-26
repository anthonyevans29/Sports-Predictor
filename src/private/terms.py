"""
THE TERMS PHASE OF A CANDIDATE DOMAIN (lane inferred-layer, PR 2; ARCHITECT addenda 375 item 2(i), 634 item 2(g) and
753 item 6): one terms page and its robots file, read once, quoted, written to a receipt; then it stops.

- 634 item 2(g): "A DOMAIN IS LISTED ONLY BY MY RULING ON ITS TERMS RECEIPT: its terms and its robots file read
  first-hand by the terms phase; none behind a login or a paywall; anything short of plain permission for automated
  reading is a line on the risk log for the operator to accept or refuse, and until he accepts it the domain is not
  fetched." So this module gives no verdict. It prints the page's own words and robots.txt's answers, and the
  receipt's sha256, which is the value a list line carries as terms_receipt_sha256 (domains.py).
- 753 item 6: "the terms phase as its own command", run by the architect's own block. NO ADDRESS IS HELD HERE and none
  has a default: a run without a terms address is refused and fetches nothing.
- THE ADDRESSES. One GET for the terms page and one for each robots file, each address once, no redirect followed, no
  retry (the NBA probe's Fetcher and its plain User-Agent). The page addresses a list line would carry are NEVER
  fetched: they are only read against robots.txt, for our own reader's User-Agent and for "*". Every address is held
  to the list's own spelling rule (domains.py), so the address read against robots.txt is the address that is listed.
- WHICH ROBOTS FILE. A robots.txt speaks for its own host alone. With no page address, or with pages on the terms
  page's host, one file is read. With pages on another host two are read, the terms host's and the pages' host's, and
  each is printed with what it governs. A robots address that is given while page addresses are given must be on the
  pages' host, and any that is given must be its host's "/robots.txt" (RFC 9309's one place for the file): under
  another path it would be a page of the site, fetched and printed whole.
- THE WINDOWS. The words on automated access, and on reuse, licence and use, are the probe's. A third heading is this
  command's own: the clauses on sending text to others and on machine reading, because the provider plug's terms make
  us warrant that we may send what we send.
- A RECEIPT PATH THAT IS TAKEN IS REFUSED, before any fetch: a list line's terms_receipt_sha256 may name the file that
  is already there, and the probe's writer replaces what it finds.
- The probe (scripts/nba_injury_report_probe.py) is loaded from its file, as src/availability/nhl_landing.py loads its
  receipt script, and is unchanged: its fetcher, its decoding, its windows, its console escaping, its receipt writer
  and its rule on where a receipt may go are the tested ones.

What is quoted is the terms page the block names and a robots file, never an article.
"""
from __future__ import annotations

import hashlib
import importlib.util
import json
import logging
import os
import platform
import re
import sys
import urllib.robotparser
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urlsplit

from src.private import domains, store

PROBE_SCRIPT = store.REPO / "scripts" / "nba_injury_report_probe.py"

# The reader's own User-Agent, defined here once: what it is and how it behaves; no contact detail, no browser. It is
# what robots.txt is asked about below, and what the reader sends. The terms phase itself sends the probe's.
READER_USER_AGENT = ("sports-predictor-reader/1 (automated research reader; a language model reads the text; fixed "
                     "pages, one request per page per run; no crawl)")
AGENTS = (("our reader", READER_USER_AGENT), ("every agent", "*"))

# The third heading's words, as printed on the console: stems, found at a word's start and without case, but "AI",
# which counts only in capitals and as a whole word. "training camp" and "transfer window" are found too: the console
# quotes, the architect reads.
SENDING_WORDS = ("third part", "sublicens", "transmi", "transfer", "machine learning", "artificial intelligence", "AI",
                 "language model", "generative", "train", "text and data mining")
_GAP = r"[\s\-\u2010-\u2015]+"
SENDING = re.compile(rf"\bthird{_GAP}part|\bsub-?licen[cs]|\btransmi|\btransfer|\bmachine{_GAP}learning"
                     rf"|\bartificial{_GAP}intelligence|(?-i:\bA\.?I\b)|\blanguage{_GAP}model|\bgenerative|\btrain"
                     rf"|\btext{_GAP}and{_GAP}data{_GAP}mining", re.I)

HEADINGS = {"core": "AUTOMATED ACCESS", "broad": "REUSE, LICENCE AND USE",
            "sending": "SENDING THE TEXT TO OTHERS, AND MACHINE READING"}
NOT_A_RULING = "robots.txt's answer, not a ruling"
CLOSING = ("TERMS PHASE ONLY, no page of the site was read; a domain is listed only by the architect's ruling on this "
           "receipt (634 item 2(g))")


def _probe():
    """scripts/nba_injury_report_probe.py, loaded from its file (nhl_landing._receipt's precedent); unchanged."""
    name = "nba_injury_report_probe"
    if name in sys.modules:
        return sys.modules[name]
    spec = importlib.util.spec_from_file_location(name, PROBE_SCRIPT)
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod
    try:
        spec.loader.exec_module(mod)
    except BaseException as e:
        sys.modules.pop(name, None)
        if not isinstance(e, (OSError, ImportError, SyntaxError)):
            raise
        raise store.Refused(f"{PROBE_SCRIPT} is not loadable ({type(e).__name__}): the terms phase reads with the "
                            "probe's own pieces; nothing fetched") from None
    return mod


# ---- what is asked for: every refusal here comes before any fetch ---------------------------------------------------

@dataclass(frozen=True)
class RobotsFile:
    """One robots file to read: its address, whether it was derived here, what it governs, and whether the page
    addresses are read against it."""
    url: str
    derived: bool
    governs: str
    pages: bool


def _host_of(what: str, url) -> str:
    """The host of an address this run was given, once the address is one a list line could hold (domains.py's own
    rule: https, a lowercase host, no port, user name or fragment, one spelling). A refusal does not repeat the
    address: it may hold a password."""
    try:
        host = urlsplit(url).hostname if isinstance(url, str) else None
    except ValueError:
        host = None
    why = domains._host_refusal(host)
    if why:
        raise store.Refused(f"{what} is not an https address on a named host: its host is {why}")
    why = domains._pages_refusal([url], host)
    if why:
        raise store.Refused(f"{what} is not spelled as the domain list holds an address (https, a lowercase host, no "
                            f"port, no user name, no fragment): {why.replace('address 1', 'it')}")
    return host


def _plan(probe, terms_url, robots_url, page_urls) -> tuple[RobotsFile, ...]:
    """The robots files to read, in order; store.Refused when the addresses are not ones this command may take."""
    if not terms_url:
        raise store.Refused("no terms address was given (none is held in the code: the architect's block names it)")
    terms_host = _host_of("the terms address", terms_url)
    page_hosts = {_host_of(f"page address {i}", u) for i, u in enumerate(page_urls, 1)}
    if len(page_hosts) > 1:
        raise store.Refused(f"the page addresses are on {len(page_hosts)} hosts: a list line holds one host's pages, "
                            "so each host is a run of its own")
    robots_host = _host_of("the robots address", robots_url) if robots_url else None
    if robots_host and robots_url != probe.robots_for(robots_url):
        raise store.Refused("the robots address is not its host's \"/robots.txt\", the one place a robots file has: "
                            "under another path it would be a page of the site")
    pages_host = next(iter(page_hosts), None)
    if pages_host:
        why = domains._pages_refusal(list(page_urls), pages_host)            # what is left to find: a repeat
        if why:
            raise store.Refused(f"the page addresses: {why}")
        if robots_host and robots_host != pages_host:
            raise store.Refused("the robots address is not on the page addresses' host: a robots.txt speaks for its "
                                "own host alone (leave it out, and the pages' own is derived)")
    own = robots_url or None
    if pages_host and pages_host != terms_host:
        files = (RobotsFile(probe.robots_for(terms_url), True, "the terms page's host", False),
                 RobotsFile(own or probe.robots_for(page_urls[0]), own is None, "the page addresses' host", True))
    else:
        governs = ("the terms page's host and the page addresses' (one host)" if pages_host
                   else "the terms page's host" if robots_host in (None, terms_host)
                   else "its own host, which is not the terms page's")
        files = (RobotsFile(own or probe.robots_for(terms_url), own is None, governs, True),)
    asked = [terms_url] + [f.url for f in files]
    if len(set(asked)) != len(asked):
        raise store.Refused("the terms address and a robots address are the same: each address is asked for once")
    if set(asked) & set(page_urls):
        raise store.Refused("a page address is also the terms address or a robots address: a page address is never "
                            "fetched by this command, so it cannot be one that is")
    return files


def _decoded(probe, body: bytes, hdr, html_meta: bool = True) -> tuple[str, str, str]:
    """The probe's decode; when the charset that the answer names is one of Python's codecs but no page encoding ("hex",
    "idna"), the body is read as undeclared and that is said: a header never ends a run that has fetched."""
    try:
        return probe.decode(body, hdr, html_meta=html_meta)
    except (LookupError, UnicodeError):
        text, enc, src = probe.decode(body, None, html_meta=False)
        return text, enc, f"the declared charset cannot be read; {src}"


# ---- the terms page -------------------------------------------------------------------------------------------------

def sending_windows(lines: list) -> list:
    """The page's lines on sending text to others and on machine reading, each in the probe's own window of lines
    around it, in the shape terms_windows gives its own (kind "sending"); overlapping windows merged, all kept."""
    probe = _probe()
    found: list = []
    for i, ln in enumerate(lines):
        if not SENDING.search(ln["text"]):
            continue
        lo, hi = probe._window(lines, i)
        if found and lo <= found[-1]["to"] + 1:
            found[-1]["to"] = max(found[-1]["to"], hi)
            found[-1]["matches"].append(i)
        else:
            found.append({"kind": "sending", "from": lo, "to": hi, "matches": [i]})
    for w in found:
        heads = [ln["text"] for ln in lines[:w["matches"][0] + 1] if ln["heading"]]
        hit = set(w["matches"])
        w["heading_above_first_match"] = heads[-1] if heads else None
        w["lines"] = [{"line": n + 1, "text": lines[n]["text"], "heading": lines[n]["heading"], "match": n in hit}
                      for n in range(w["from"], w["to"] + 1)]
        w["from"], w["to"], w["matches"] = w["from"] + 1, w["to"] + 1, [m + 1 for m in w["matches"]]
    return found


def _tell_windows(tell, kind: str, windows: list, words, cap: int | None = None) -> None:
    """One heading and its windows; past `cap` they are counted, never dropped in silence."""
    shown = windows if cap is None else windows[:cap]
    tell(f"  {HEADINGS[kind]}: {len(windows)} window(s) of the page's own lines, verbatim, found by {list(words)}")
    for w in shown:
        tell(f"    --- page lines {w['from']}-{w['to']} · the nearest heading at or above line {w['matches'][0]}: "
             f"{w['heading_above_first_match']!r}")
        for ln in _probe().console_window_lines(w):
            tell(f"    {ln}")
    if len(shown) < len(windows):
        tell(f"    ... and {len(windows) - len(shown)} more window(s), not printed (cap {cap}); every one is in the "
             "receipt")


def _http_line(status, err, body, redirected: str) -> str:
    if err:
        return f"HTTP {status} · " + (err if err.startswith(redirected) else f"FAILED: {err}")
    return f"HTTP {status} · {len(body)} bytes · sha256 {hashlib.sha256(body).hexdigest()}"


def _read_terms(probe, fetch, tell, url: str) -> tuple[int, dict]:
    status, hdr, body, err = fetch(url)
    tell(f"TERMS {url} · {_http_line(status, err, body, probe.REDIRECTED)}")
    rec: dict = {"url": url, "http": status, "error": err, "sha256": None}
    if err:
        tell("  TERMS NOT READ: there is nothing here to rule on"
             + ("; the architect reads the Location and re-issues the block with the address it names"
                if err.startswith(probe.REDIRECTED) else ""))
        return probe.read_failed(err), rec
    page, enc, enc_src = _decoded(probe, body, hdr)
    lost = page.count("\ufffd")
    tell(f"  ENCODING {enc} ({enc_src})"
         + (f" · {lost} character(s) did not decode: shown as U+FFFD" if lost else ""))
    windows, _, _, lines = probe.terms_windows(page, cap=0)                  # uncapped: the console's cap is below
    core = [w for w in windows if w["kind"] == "core"]
    broad = [w for w in windows if w["kind"] == "broad"]
    sending = sending_windows(lines)
    dated = probe.date_lines(lines)
    rec.update(bytes=len(body), sha256=hashlib.sha256(body).hexdigest(), encoding=enc, encoding_source=enc_src,
               date_lines=dated, windows={"core": core, "broad": broad, "sending": sending},
               page_lines=[{"line": n, "heading": ln["heading"], "text": ln["text"]}
                           for n, ln in enumerate(lines, 1)])
    if not lines:
        tell(f"  THE PAGE GAVE NO LINE OF TEXT ({len(body)} bytes answered): NOT READ; the architect reads the page "
             "itself")
        return probe.FAILED, rec
    if dated:
        tell(f"  THE PAGE'S OWN DATE LINE(S), verbatim, each with the line after it ({len(dated)}):")
        for d in dated[:probe.UPDATED_LINES]:
            tell(f'    "{d["line"]}"' + (f' · then: "{d["next"]}"' if d["next"] else ""))
        if len(dated) > probe.UPDATED_LINES:
            tell(f"    ... and {len(dated) - probe.UPDATED_LINES} more, not printed (cap {probe.UPDATED_LINES}); every "
                 "one is in the receipt")
    else:
        tell("  THE PAGE'S OWN DATE LINE: no line matched the date patterns (the receipt holds the whole page)")
    tell(f"  THE PAGE'S OWN TEXT ({len(lines)} lines), under three headings. '>' marks a matched line, '#' a heading, "
         f"'#>' a heading that matched; a window runs back to a line ending in ':' (at most {probe.WINDOW_BACK} lines) "
         f"and {probe.WINDOW_AHEAD} lines on. Nothing is paraphrased; the receipt holds every line of the page.")
    _tell_windows(tell, "core", core, [*probe.CORE_WORDS, "bot(s)"])
    _tell_windows(tell, "broad", broad, probe.BROAD_WORDS, cap=probe.TERMS_QUOTES)
    _tell_windows(tell, "sending", sending, SENDING_WORDS)
    if not core and not broad:
        tell("  NOTHING TO QUOTE on access or reuse: the page holds none of those words, so its silence is no "
             "permission and it may not be the terms page; the architect reads the page itself")
        return probe.REFUSED, rec
    return probe.OK, rec


# ---- robots.txt -----------------------------------------------------------------------------------------------------

def _parsed(lines: list) -> urllib.robotparser.RobotFileParser:
    parser = urllib.robotparser.RobotFileParser()
    parser.parse(lines)
    return parser


def parser_follows_rfc9309() -> bool:
    """Whether THIS Python's robots parser lets the longest matching rule decide and reads '*' and '$' inside a path as
    RFC 9309 says. Older ones (Python 3.12.3's is one) stop at the first rule that matches, take both signs for plain
    characters, end a group at a blank line and read only the first group for "*", which can turn either answer into
    the other. Measured on two made-up files, because it changed between Python releases."""
    longest = _parsed(["User-agent: *", "Allow: /", "Disallow: /a"])
    signs = _parsed(["User-agent: *", "Disallow: /*.x$"])
    return not longest.can_fetch("*", "/a/b") and not signs.can_fetch("*", "/a/b.x") and signs.can_fetch("*", "/b.xy")


def _robots_facts(lines: list) -> tuple[list, int]:
    """(the names on the User-agent lines, the count of Allow and Disallow lines whose path holds '*' or '$'),
    comments left out."""
    agents, signs = [], 0
    for ln in lines:
        key, _, value = ln.split("#", 1)[0].partition(":")
        key = key.strip().lower()
        if key == "user-agent":
            agents.append(value.strip().lower())
        signs += key in ("allow", "disallow") and ("*" in value or "$" in value)
    return agents, signs


def _named(agent: str, names: list) -> bool:
    """Whether a group of the file is for this agent, by the parser's own matching: "*", or a name found in ours."""
    return any(n == "*" or n in agent.split("/")[0].lower() for n in names)


def _read_robots(probe, fetch, tell, file: RobotsFile) -> tuple[int, dict, object]:
    """(exit, the receipt's part, the parser or None). A file that was not read answers nothing about any page."""
    status, hdr, body, err = fetch(file.url)
    tell(f"ROBOTS {file.url} ({'derived' if file.derived else 'given'}; it governs {file.governs}) · "
         + _http_line(status, err, body, probe.REDIRECTED))
    rec: dict = {"url": file.url, "derived": file.derived, "governs": file.governs, "http": status, "error": err,
                 "sha256": None}
    if err:
        tell("  ROBOTS NOT READ: it answers nothing about any page"
             + (" (many hosts answer 404 where they have no robots.txt; that is for the architect to read)"
                if status == 404 else ""))
        return probe.read_failed(err), rec, None
    text, enc, enc_src = _decoded(probe, body, hdr, html_meta=False)
    lines = probe.text_lines(text)
    tell(f"  ENCODING {enc} ({enc_src}) · {len(lines)} line(s), as served:")
    for ln in lines[:probe.ROBOTS_LINES]:
        tell(f"  | {ln}")
    if len(lines) > probe.ROBOTS_LINES:
        tell(f"  ... and {len(lines) - probe.ROBOTS_LINES} more line(s), not printed (cap {probe.ROBOTS_LINES}); every "
             "line is in the receipt")
    agents, signs = _robots_facts(lines)
    rec.update(bytes=len(body), sha256=hashlib.sha256(body).hexdigest(), encoding=enc, encoding_source=enc_src,
               text_lines=[{"line": n, "text": ln} for n, ln in enumerate(lines, 1)], user_agents=agents,
               wildcard_rules=signs)
    if not agents:
        tell("  THE FILE HOLDS NO User-agent LINE: its answer is \"allowed\" for every page because no line in it is a "
             "rule for any agent, not because it says so")
    try:
        return probe.OK, rec, _parsed(lines)
    except ValueError as e:                      # an older Python's parser raises on a rule that is a broken address
        rec["error"] = f"not parsed: {type(e).__name__}"
        tell(f"  ROBOTS SERVED BUT NOT PARSED ({type(e).__name__}): it answers nothing about any page; the lines above "
             "are the record")
        return probe.FAILED, rec, None


def _answer_pages(tell, page_urls: tuple, file: RobotsFile, rec: dict, parser) -> list:
    """robots.txt's answer for each page address and each agent. The addresses are read as text; none is fetched."""
    if not page_urls:
        tell("PAGE ADDRESSES: none was given, so robots.txt was asked about no page")
        return []
    tell(f"PAGE ADDRESSES ({len(page_urls)}), read against {file.url} as text; NONE WAS FETCHED:")
    follows = True
    if parser is not None:
        follows = parser_follows_rfc9309()
        rec["parser"] = {"name": "urllib.robotparser", "python": platform.python_version(), "follows_rfc9309": follows}
        if not follows:
            tell(f"  THE PARSER of this Python ({platform.python_version()}) does not read the file as RFC 9309 says: "
                 "it stops at the first rule that matches, ends a group at a blank line, reads only the first group "
                 "for '*', and takes '*' and '$' inside a path for plain characters "
                 f"({rec['wildcard_rules']} such rule(s) here). An answer below may be wrong either way; the lines "
                 "above are the record")
    out = []
    for url in page_urls:
        tell(f"  {url}")
        answers = {}
        for who, agent in AGENTS:
            answer = None if parser is None else ("allowed" if parser.can_fetch(agent, url) else "disallowed")
            answers[agent] = answer
            tell(f"    {who} {agent!r}: "
                 + (f"{answer} ({NOT_A_RULING})" if answer else "no answer: its robots.txt could not be read")
                 + (" · SILENCE, NOT PERMISSION: no group of the file is for this agent"
                    if answer and not _named(agent, rec["user_agents"]) else "")
                 + ("" if follows else " · MAY BE WRONG: this Python's parser does not follow RFC 9309"))
        out.append({"page": url, "robots": file.url, "answers": answers})
    return out


# ---- the run --------------------------------------------------------------------------------------------------------

@contextmanager
def _library_logs_escaped(probe):
    """While this run fetches, a library's log line goes through the probe's escaping (urllib3 logs a header it cannot
    parse with the header's own text); after it the two loggers are as they were, so no other command is changed."""
    before = [(lg, lg.handlers[:], lg.propagate) for lg in map(logging.getLogger, ("pypdf", "urllib3"))]
    probe.escape_library_logs()
    try:
        yield
    finally:
        for lg, handlers, propagate in before:
            lg.handlers[:] = handlers
            lg.propagate = propagate


def _target(out: Path) -> Path:
    """The directory entry the receipt is written at (the probe's writer replaces the entry, never a link's target)."""
    out = out.expanduser()
    return out.parent.resolve() / out.name


def _in_a_private_folder(out: Path | None) -> str | None:
    """Why the receipt may not go there, or None. The terms phase comes before a domain is listed, so before its store
    is made: a <source>/ made here would keep private-init from making it (spec 4: no other writer makes the folder)."""
    folders = (store.RULED_PRIVATE_DIR, store.PRIVATE_BACKUP_DIR, store.setting_value())
    if out is not None and any(f and store.inside(_target(out), f) for f in folders):
        return (f"--out {out} is in a private folder, where only private-init makes a source's folder (spec 4); name a "
                "path outside it")
    return None


def _write_receipt(probe, out: Path, receipt: dict) -> str:
    """The receipt written whole, mode 0600; its sha256, read back from the file."""
    target = _target(out)
    probe.write_private(target, json.dumps(receipt, indent=1))
    return hashlib.sha256(target.read_bytes()).hexdigest()


def run(terms_url, robots_url=None, page_urls=(), out=None, get=None, say=None) -> int:
    """The terms phase: 0 everything was read; 1 a read failed (or the receipt was not written); 2 refused: before any
    fetch, or a redirect that was not followed, or a page with nothing on access to quote. The highest applies.

    `get` is requests.get by default (tests pass a fake); `say` takes one console line (the probe's Out by default).
    Every line is escaped before it reaches `say`, so no control character of a fetched page reaches a terminal; the
    receipt keeps the text exact. A character the console's encoding does not hold is shown by its code, so a page's
    text cannot end the run before its receipt is written. store.Refused leaves here only when the probe's script
    cannot be loaded."""
    probe = _probe()
    emit = probe.Out() if say is None else say
    encoding = getattr(sys.stdout, "encoding", None) or "utf-8"

    def tell(line: str = "") -> None:
        emit(probe.console_safe(line).encode(encoding, "backslashreplace").decode(encoding))

    page_urls = tuple(page_urls or ())
    out = None if out is None else Path(out)
    try:
        files = _plan(probe, terms_url, robots_url, page_urls)
        try:
            why = _in_a_private_folder(out) or probe.refuse_out(out)       # the second makes the receipt's folder
            if not why and out is not None and os.path.lexists(_target(out)):
                why = (f"--out {out} already exists: a list line may name that receipt by its sha256, so it is not "
                       "written over; name a new file")
        except (OSError, RuntimeError, ValueError) as e:          # a "~name" nobody has, a folder that cannot be read
            why = f"the receipt's path cannot be used ({type(e).__name__})"
        if why:
            raise store.Refused(why.removeprefix("REFUSED: "))
    except store.Refused as e:
        tell(f"REFUSED: {e}; nothing fetched")
        return probe.REFUSED

    started = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    tell(f"INFERRED LAYER, THE TERMS PHASE (634 item 2(g); 753 item 6) · read-only · {started} · User-Agent "
         f"{probe.USER_AGENT!r}")
    if out is None:
        tell("NO RECEIPT WILL BE WRITTEN: no receipt file was named, and a list line needs a receipt's sha256")
    fetch = probe.Fetcher(get)
    robots, pages = [], []
    with _library_logs_escaped(probe):
        code, terms = _read_terms(probe, fetch, tell, terms_url)
        for file in files:
            tell()
            worst, rec, parser = _read_robots(probe, fetch, tell, file)
            code = max(code, worst)
            robots.append(rec)
            if file.pages:
                pages = _answer_pages(tell, page_urls, file, rec, parser)

    tell()
    tell(f"ASKED FOR IN THIS RUN ({len(fetch.fetched)}, each once): " + " · ".join(fetch.fetched))
    for r in fetch.redirects:
        tell(f"  {probe.REDIRECTED}: {r['url']} answered HTTP {r['http']}, Location "
             f"{r['location'] if r['location'] is not None else '(none sent)'}")
    receipt = {"phase": "terms", "started_at": started, "exit": code, "user_agent": probe.USER_AGENT,
               "reader_user_agent": READER_USER_AGENT, "fetched": fetch.fetched, "redirects": fetch.redirects,
               "words": {"core": [*probe.CORE_WORDS, "bot(s)"], "broad": list(probe.BROAD_WORDS),
                         "sending": list(SENDING_WORDS)},
               "terms": terms, "robots": robots, "pages": pages}
    sha = None
    if out is not None:
        try:
            sha = _write_receipt(probe, out, receipt)
        except OSError as e:
            code = max(code, probe.FAILED)
            tell(f"FAILED: the receipt was not written: {type(e).__name__}: {e}")
        else:
            tell(f"RECEIPT {out} (mode 0600; it holds every line of the page and of each robots file)")
    if code != probe.OK:
        tell(f"NOT A WHOLE READ (exit {code}): the lines above say what was not read")
    tell(f"{CLOSING}; " + (f"the receipt's own sha256 is {sha}, the value a list line carries as terms_receipt_sha256"
                           if sha else "NO RECEIPT WAS WRITTEN, so there is no sha256 for a list line to carry"))
    return code
