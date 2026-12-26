"""The terms phase of a candidate domain (src/private/terms.py; lane inferred-layer, PR 2; addenda 375 item 2(i), 634
item 2(g) and 753 item 6). SYNTHETIC pages only: no request leaves a test (a fake GET answers from a dict and records
every address asked), and every address is a placeholder on example.test or example.invalid.

Pins: no address is held in the code, and none given means nothing fetched; each address asked for once and no redirect
followed; the page addresses never fetched, only read against their own host's robots.txt; every refusal before any
fetch; a read that failed or an answer that is not there is said, never filled in; the receipt's own sha256 printed; no
control character of a page on the console."""
from __future__ import annotations

import ast
import hashlib
import io
import json
import logging
import re
import stat
import sys
from contextlib import redirect_stdout
from pathlib import Path
from types import SimpleNamespace as NS

import pytest

from src.private import domains, store, terms

ROOT = Path(__file__).resolve().parents[1]
MODULE = ROOT / "src" / "private" / "terms.py"
probe = terms._probe()

TERMS = "https://www.example.test/terms"
TERMS_ROBOTS = "https://www.example.test/robots.txt"
PAGE = "https://www.example.test/hockey/goalies"                     # on the terms page's host
FAR = "https://news.example.invalid/hockey/goalies"                  # on another host
FAR_ROBOTS = "https://news.example.invalid/robots.txt"

TERMS_PAGE = """<html><head><title>Terms</title><script>var robots = "never page text";</script></head><body>
<h1>Terms of Use</h1><p>Last Updated: June 1, 2026</p>
<h2>4. Conduct</h2><p>You may not use any robot, spider or other automated means to access the Service.</p>
<p>First filler.</p><p>Second filler.</p><p>Third filler.</p><p>Fourth filler.</p>
<h2>7. Content</h2><p>You may not reproduce the Content without permission.</p>
<p>Fifth filler.</p><p>Sixth filler.</p><p>Seventh filler.</p><p>Eighth filler.</p><p>Ninth filler.</p>
<p>Tenth filler.</p><p>Eleventh filler.</p><p>Twelfth filler.</p><p>Thirteenth filler.</p><p>Fourteenth filler.</p>
<h2>9. Others</h2><p>No Content may be passed to a third party or used to train any system.</p>
</body></html>"""
ROBOTS = "User-agent: *\nDisallow: /private/\n"


measured = terms.parser_follows_rfc9309                              # the real one, for the test that is about it


@pytest.fixture(autouse=True)
def _a_parser_that_follows_the_rfc(monkeypatch):
    """CI's Python 3.12 has the older robots parser, which adds a warning to every answer. The robots files here are
    ones both parsers read alike, so the tests that are not about the warning are held to the plain line."""
    monkeypatch.setattr(terms, "parser_follows_rfc9309", lambda: True)


class Fake:
    """A GET that answers from a dict (an exception is raised) and records every address asked, in order. It follows a
    redirect itself when it is asked to, as requests does, so a run that did not switch that off is caught."""

    def __init__(self, pages):
        self.pages, self.asked, self.agents = pages, [], []

    def __call__(self, url, headers=None, timeout=None, allow_redirects=True):
        self.asked.append(url)
        self.agents.append((headers or {}).get("User-Agent"))
        answer = self.pages.get(url, (404, "", {}))
        if isinstance(answer, Exception):
            raise answer
        status, body, hdr = answer
        if 300 <= status < 400 and allow_redirects:
            return self(hdr["Location"], headers, timeout, allow_redirects)
        return NS(status_code=status, headers=hdr, content=body if isinstance(body, bytes) else body.encode())


def ok(body, ctype="text/html; charset=utf-8"):
    return 200, body, {"Content-Type": ctype}


def site(**over):
    return {TERMS: ok(TERMS_PAGE), TERMS_ROBOTS: ok(ROBOTS, "text/plain"), FAR_ROBOTS: ok(ROBOTS, "text/plain"), **over}


def go(pages, *args, **kw):
    """(exit, the console's lines, the fake GET)."""
    fake, lines = Fake(pages), []
    code = terms.run(*args, get=fake, say=lines.append, **kw)
    return code, lines, fake


def text(lines):
    return "\n".join(lines)


# ---- nothing is fetched on a refusal --------------------------------------------------------------------------------

@pytest.mark.parametrize("address", [None, ""])
def test_no_terms_address_is_refused_and_nothing_is_fetched(address):
    code, lines, fake = go(site(), address, page_urls=(PAGE,))
    assert code == 2 and fake.asked == []
    assert lines == ["REFUSED: no terms address was given (none is held in the code: the architect's block names it); "
                     "nothing fetched"]


@pytest.mark.parametrize("bad", [
    "http://www.example.test/terms", "www.example.test/terms", "https://user:s3cret@www.example.test/terms",
    "https://www.example.test:8443/terms", "https://www.example.test/terms#robots", "https://127.0.0.1/terms",
    "https://www.example.test/te rms", "https://www.example.test/terms\n", "https://WWW.example.test/terms",
    "https://[::1/terms", "ftp://www.example.test/terms", 5])
@pytest.mark.parametrize("where", ["terms_url", "robots_url", "page_urls"])
def test_an_address_a_list_line_could_not_hold_is_refused_and_not_repeated(bad, where):
    kw = {"terms_url": TERMS, where: (bad,) if where == "page_urls" else bad}
    code, lines, fake = go(site(), **kw)
    assert code == 2 and fake.asked == [] and len(lines) == 1
    assert lines[0].startswith("REFUSED: ") and lines[0].endswith("; nothing fetched")
    assert "s3cret" not in lines[0] and "example.test" not in lines[0] and "127.0.0.1" not in lines[0]


def test_an_address_the_list_accepts_is_accepted_here_and_the_other_way_round():
    """One spelling rule for both (domains.py), so the address read against robots.txt is the address listed."""
    for url in (PAGE, FAR, "https://a.example.test/x?team=1", "https://a.example.test/x/../y",
                "https://a.example.test/%7Ex", "https://a.example.test"):
        host = url.split("/")[2]
        listed = domains._pages_refusal([url], host) is None
        assert (go(site(), TERMS, page_urls=(url,))[2].asked != []) == listed, url


def test_page_addresses_on_two_hosts_or_given_twice_are_refused():
    for pages, why in (((PAGE, FAR), "are on 2 hosts"), ((PAGE, PAGE), "address 2 repeats an earlier one")):
        code, lines, fake = go(site(), TERMS, page_urls=pages)
        assert code == 2 and fake.asked == [] and lines[0].startswith("REFUSED: the page addresses") and why in lines[0]


def test_a_page_address_that_would_be_fetched_is_refused():
    """page_urls are never fetched, so none of them may be the terms page or a robots file."""
    for kw in ({"page_urls": (TERMS,)}, {"page_urls": (TERMS_ROBOTS,)},
               {"page_urls": (FAR_ROBOTS,), "robots_url": FAR_ROBOTS}):
        code, lines, fake = go(site(), TERMS, **kw)
        assert code == 2 and fake.asked == [] and "never fetched" in lines[0]
    code, lines, fake = go(site(), TERMS_ROBOTS)
    assert code == 2 and fake.asked == [] and "asked for once" in lines[0]


@pytest.mark.parametrize("folder", ["data", "Data"])
def test_a_receipt_under_a_data_folder_is_refused_before_any_fetch(tmp_path, folder):
    out = tmp_path / folder / "receipt.json"
    code, lines, fake = go(site(), TERMS, out=out)
    assert code == 2 and fake.asked == [] and not out.parent.exists()
    assert "under a data/ directory (law 5)" in lines[0] and lines[0].endswith("; nothing fetched")


def test_a_receipt_that_reaches_a_data_folder_by_a_link_is_refused(tmp_path):
    (tmp_path / "data").mkdir()
    (tmp_path / "folder").symlink_to(tmp_path / "data")
    (tmp_path / "r.json").symlink_to(tmp_path / "data" / "r.json")
    for out in ("folder/r.json", "folder/new/r.json", "r.json"):
        code, lines, fake = go(site(), TERMS, out=tmp_path / out)
        assert code == 2 and fake.asked == [] and "under a data/ directory (law 5)" in lines[0]
    assert list((tmp_path / "data").iterdir()) == []


def test_a_receipt_in_a_private_folder_is_refused_and_no_folder_is_made(tmp_path, monkeypatch):
    """A source's folder is made by private-init alone (spec 4), which refuses one that is there already: the terms
    phase comes before a domain is listed, so before its store."""
    ruled, copies, named = (tmp_path / n for n in ("ruled", "copies", "named"))
    named.mkdir()
    monkeypatch.setattr(store, "RULED_PRIVATE_DIR", str(ruled))
    monkeypatch.setattr(store, "PRIVATE_BACKUP_DIR", str(copies))
    monkeypatch.setattr(store, "setting_value", lambda: str(named))
    (tmp_path / "by-a-link").symlink_to(named)
    for out in (named / "example_news" / "receipts" / "r.json", ruled / "r.json", copies / "example_news" / "r.json",
                tmp_path / "elsewhere" / ".." / "named" / "r.json", tmp_path / "by-a-link" / "new" / "r.json"):
        code, lines, fake = go(site(), TERMS, out=out)
        assert code == 2 and fake.asked == [] and "is in a private folder" in lines[0], out
    assert list(named.iterdir()) == [] and not ruled.exists() and not copies.exists()
    monkeypatch.setattr(store, "setting_value", lambda: None)
    assert go(site(), TERMS, out=tmp_path / "named-not" / "r.json")[0] == 0


@pytest.mark.parametrize("out", ["~nobody-has-this-name/r.json", "a\0b"])
def test_a_receipt_path_that_cannot_be_used_is_refused_not_raised(out):
    code, lines, fake = go(site(), TERMS, out=out)
    assert code == 2 and fake.asked == [] and lines[0].startswith("REFUSED: the receipt's path cannot be used (")


def test_a_receipt_that_is_already_there_is_refused_before_any_fetch_and_left_as_it_is(tmp_path):
    """A list line names a receipt by its sha256: a second run on the same path would leave that value naming nothing.
    A link that leads nowhere holds the name too."""
    out = tmp_path / "r.json"
    assert go(site(), TERMS, out=out)[0] == 0
    kept = out.read_bytes()
    (tmp_path / "link.json").symlink_to(tmp_path / "nowhere.json")
    (tmp_path / "folder").symlink_to(tmp_path)
    for taken in (out, str(out), tmp_path / "link.json", tmp_path / "folder" / "r.json"):
        code, lines, fake = go(site(), TERMS, out=taken)
        assert code == 2 and fake.asked == [] and len(lines) == 1
        assert lines[0].startswith("REFUSED: --out ") and "already exists" in lines[0]
        assert lines[0].endswith("name a new file; nothing fetched")
    assert out.read_bytes() == kept and (tmp_path / "link.json").is_symlink()
    assert not (tmp_path / "nowhere.json").exists()


def test_a_refused_address_makes_no_receipt_folder(tmp_path):
    out = tmp_path / "receipts" / "r.json"
    assert go(site(), None, out=out)[0] == 2 and not out.parent.exists()


# ---- what is fetched, and once --------------------------------------------------------------------------------------

def test_the_terms_page_and_its_hosts_robots_file_are_each_asked_for_once():
    code, lines, fake = go(site(), TERMS)
    assert code == 0 and fake.asked == [TERMS, TERMS_ROBOTS]
    assert fake.agents == [probe.USER_AGENT] * 2                     # the probe's plain one, on every request
    out = text(lines)
    assert f"ROBOTS {TERMS_ROBOTS} (derived; it governs the terms page's host) · HTTP 200" in out
    assert "PAGE ADDRESSES: none was given, so robots.txt was asked about no page" in out
    assert f"ASKED FOR IN THIS RUN (2, each once): {TERMS} · {TERMS_ROBOTS}" in out


def test_pages_on_the_terms_host_share_its_robots_file_and_are_never_fetched():
    other = "https://www.example.test/hockey/news"
    code, lines, fake = go(site(), TERMS, page_urls=[PAGE, other])
    assert code == 0 and fake.asked == [TERMS, TERMS_ROBOTS]
    assert "it governs the terms page's host and the page addresses' (one host)" in text(lines)
    assert f"PAGE ADDRESSES (2), read against {TERMS_ROBOTS} as text; NONE WAS FETCHED:" in lines


def test_pages_on_another_host_are_read_against_that_hosts_robots_file():
    """The terms host allows everything and the pages' host refuses it: the pages' own file is the one that answers."""
    pages = site(**{TERMS_ROBOTS: ok("User-agent: *\nAllow: /\n"), FAR_ROBOTS: ok("User-agent: *\nDisallow: /\n")})
    code, lines, fake = go(pages, TERMS, page_urls=(FAR,))
    assert code == 0 and fake.asked == [TERMS, TERMS_ROBOTS, FAR_ROBOTS]
    out = text(lines)
    assert f"ROBOTS {TERMS_ROBOTS} (derived; it governs the terms page's host)" in out
    assert f"ROBOTS {FAR_ROBOTS} (derived; it governs the page addresses' host)" in out
    assert f"PAGE ADDRESSES (1), read against {FAR_ROBOTS} as text; NONE WAS FETCHED:" in lines
    assert f"    every agent '*': disallowed ({terms.NOT_A_RULING})" in lines
    assert not [ln for ln in lines if ": allowed (" in ln]


def test_a_robots_address_that_is_given_is_read_for_the_pages_and_said_to_be_given():
    code, lines, fake = go(site(), TERMS, FAR_ROBOTS, (FAR,))
    assert code == 0 and fake.asked == [TERMS, TERMS_ROBOTS, FAR_ROBOTS]
    assert f"ROBOTS {FAR_ROBOTS} (given; it governs the page addresses' host)" in text(lines)
    code, lines, fake = go(site(), TERMS, FAR_ROBOTS)                 # no page: it stands for the derived one
    assert code == 0 and fake.asked == [TERMS, FAR_ROBOTS]
    assert "(given; it governs its own host, which is not the terms page's)" in text(lines)


@pytest.mark.parametrize("robots, page", [(TERMS_ROBOTS, FAR), (FAR_ROBOTS, PAGE)])
def test_a_robots_address_off_the_pages_host_is_refused(robots, page):
    code, lines, fake = go(site(), TERMS, robots, (page,))
    assert code == 2 and fake.asked == [] and "a robots.txt speaks for its own host alone" in lines[0]


@pytest.mark.parametrize("page", ["hockey/goalies", "static/robots.txt", "robots.txt?x=1", "robots.txt/", "Robots.txt"])
def test_a_robots_address_that_is_another_page_of_the_site_is_refused(page):
    """Given as the robots address, an article would be fetched and printed whole, and the last line would still say
    that no page of the site was read."""
    for given, pages in ((f"https://www.example.test/{page}", ()), (f"https://news.example.invalid/{page}", (FAR,))):
        code, lines, fake = go(site(), TERMS, given, pages)
        assert code == 2 and fake.asked == [] and 'is not its host\'s "/robots.txt"' in lines[0]


# ---- a read that did not happen -------------------------------------------------------------------------------------

def test_a_redirect_is_reported_with_its_location_and_not_followed(tmp_path):
    out = tmp_path / "r.json"
    moved = "https://www.example.test/legal"
    code, lines, fake = go(site(**{TERMS: (301, "", {"Location": moved}), moved: ok(TERMS_PAGE)}), TERMS, out=out)
    assert code == 2 and fake.asked == [TERMS, TERMS_ROBOTS]
    shown = text(lines)
    assert f"TERMS {TERMS} · HTTP 301 · REDIRECTED, not followed: Location {moved}" in shown
    assert "TERMS NOT READ" in shown and "NOT A WHOLE READ (exit 2)" in shown
    receipt = json.loads(out.read_text())
    assert receipt["exit"] == 2 and receipt["redirects"] == [{"url": TERMS, "http": 301, "location": moved}]
    assert receipt["terms"]["sha256"] is None and "page_lines" not in receipt["terms"]


@pytest.mark.parametrize("answer, said", [((403, "no", {}), "HTTP 403 · FAILED: HTTP 403"),
                                          (OSError("no route"), "HTTP None · FAILED: OSError: no route"),
                                          ((200, "", {}), "HTTP 200 · FAILED: the answer is empty")])
def test_a_terms_page_that_was_not_read_exits_1_and_is_not_asked_again(answer, said):
    code, lines, fake = go(site(**{TERMS: answer}), TERMS)
    assert code == 1 and fake.asked == [TERMS, TERMS_ROBOTS]
    assert f"TERMS {TERMS} · {said}" in lines and "NOT A WHOLE READ (exit 1)" in text(lines)
    assert terms.CLOSING in lines[-1]


def test_a_robots_file_that_was_not_read_answers_nothing(tmp_path):
    """Law 4: no file read is no answer, not an "allowed"."""
    out = tmp_path / "r.json"
    code, lines, _ = go(site(**{TERMS_ROBOTS: (404, "gone", {})}), TERMS, page_urls=(PAGE,), out=out)
    assert code == 1 and "ROBOTS NOT READ: it answers nothing about any page" in text(lines)
    assert not [ln for ln in lines if ": allowed (" in ln or ": disallowed (" in ln]
    assert "    every agent '*': no answer: its robots.txt could not be read" in lines
    assert json.loads(out.read_text())["pages"] == [
        {"page": PAGE, "robots": TERMS_ROBOTS, "answers": {terms.READER_USER_AGENT: None, "*": None}}]


def test_a_robots_file_the_parser_cannot_take_answers_nothing_and_its_lines_are_kept(monkeypatch, tmp_path):
    """An older Python's parser raises ValueError on a rule such as "Disallow: //[x": the run goes on to its receipt."""
    def broken(lines):
        raise ValueError("Invalid IPv6 URL")
    monkeypatch.setattr(terms, "_parsed", broken)
    out = tmp_path / "r.json"
    pages = site(**{TERMS_ROBOTS: ok("User-agent: *\nDisallow: //[x\n")})
    code, lines, _ = go(pages, TERMS, page_urls=(PAGE,), out=out)
    assert code == 1 and "ROBOTS SERVED BUT NOT PARSED (ValueError)" in text(lines) and "  | Disallow: //[x" in lines
    r = json.loads(out.read_text())
    assert r["pages"][0]["answers"] == {terms.READER_USER_AGENT: None, "*": None}
    assert [ln["text"] for ln in r["robots"][0]["text_lines"]] == ["User-agent: *", "Disallow: //[x"]


@pytest.mark.parametrize("charset", ["hex", "idna", "undefined"])
@pytest.mark.parametrize("where", [TERMS, TERMS_ROBOTS])
def test_a_declared_charset_that_is_no_page_encoding_does_not_end_the_run(charset, where, tmp_path):
    """Python knows "hex" and "idna" as codecs and raises when a page is read by one: one header of the site's would
    lose the read after it was made."""
    out = tmp_path / "r.json"
    body = TERMS_PAGE if where == TERMS else ROBOTS
    code, lines, _ = go(site(**{where: ok(body, f"text/html; charset={charset}")}), TERMS, out=out)
    assert code == 0 and "  ENCODING utf-8 (the declared charset cannot be read; undeclared: UTF-8)" in text(lines)
    assert json.loads(out.read_text())["exit"] == 0


@pytest.mark.parametrize("encoding, body, ctype, shown", [
    ("utf-8", b"<p>No robots \\ud800 here</p>", "text/html; charset=unicode_escape", "> No robots \\ud800 here"),
    ("ascii", "<p>No robots \u2019 here</p>".encode(), "text/html", "> No robots \\u2019 here")])
def test_a_character_the_console_cannot_show_does_not_end_the_run(encoding, body, ctype, shown, tmp_path):
    """A lone surrogate on any console, or a curly quote on an ASCII one, would raise in print() with the receipt
    still unwritten."""
    out, console = tmp_path / "r.json", io.TextIOWrapper(io.BytesIO(), encoding=encoding)
    with redirect_stdout(console):
        assert terms.run(TERMS, out=out, get=Fake(site(**{TERMS: ok(body, ctype)}))) == 0
    console.flush()
    assert shown in console.buffer.getvalue().decode(encoding)
    assert hashlib.sha256(out.read_bytes()).hexdigest() in console.buffer.getvalue().decode(encoding)


def test_a_page_with_no_visible_text_is_a_failed_read_and_one_with_no_access_word_is_nothing_to_quote():
    code, lines, _ = go(site(**{TERMS: ok("<html><script>app()</script></html>")}), TERMS)
    assert code == 1 and "THE PAGE GAVE NO LINE OF TEXT" in text(lines)
    code, lines, _ = go(site(**{TERMS: ok("<h1>Hello</h1><p>Share it with a third party.</p>")}), TERMS)
    assert code == 2 and "NOTHING TO QUOTE on access or reuse" in text(lines)


# ---- robots.txt's answers -------------------------------------------------------------------------------------------

def answers(robots, *pages):
    code, lines, fake = go(site(**{TERMS_ROBOTS: ok(robots)}), TERMS, page_urls=pages)
    assert code == 0 and fake.asked == [TERMS, TERMS_ROBOTS]          # no page address among them
    return [ln.strip().rsplit(": ", 1)[1] for ln in lines if ln.startswith(("    our reader ", "    every agent "))]


def test_an_allowed_and_a_disallowed_page_for_our_reader_and_for_every_agent():
    allowed, refused = (f"{word} (robots.txt's answer, not a ruling)" for word in ("allowed", "disallowed"))
    assert answers(ROBOTS, PAGE, "https://www.example.test/private/x") == [allowed, allowed, refused, refused]
    ours = "User-agent: sports-predictor-reader\nDisallow: /\n\nUser-agent: *\nDisallow:\n"
    assert answers(ours, PAGE) == [refused, allowed]                  # our name is refused, the others are not


def test_the_answers_name_the_agent_the_reader_will_send():
    lines = go(site(), TERMS, page_urls=(PAGE,))[1]
    assert f"    our reader {terms.READER_USER_AGENT!r}: allowed ({terms.NOT_A_RULING})" in lines


def test_a_file_with_no_rule_is_silence_and_is_said_to_be():
    code, lines, _ = go(site(**{TERMS_ROBOTS: ok("<html><body>Page not found</body></html>")}), TERMS,
                        page_urls=(PAGE,))
    assert code == 0 and "THE FILE HOLDS NO User-agent LINE" in text(lines)
    assert "THE FILE HOLDS NO User-agent LINE" not in text(go(site(), TERMS)[1])
    lines = go(site(**{TERMS_ROBOTS: ok("Disallow: /\n")}), TERMS)[1]           # a rule, but in no agent's group
    assert "because no line in it is a rule for any agent" in text(lines) and "holds no rule" not in text(lines)


def test_an_allowed_that_comes_from_no_group_is_said_to_be_silence():
    """A file that names other agents alone holds nothing for ours or for "*": the parser says allowed all the same."""
    silent = ("allowed (robots.txt's answer, not a ruling) \u00b7 SILENCE, NOT PERMISSION: no group of the file is for "
              "this agent")
    plain, refused = "allowed (robots.txt's answer, not a ruling)", "disallowed (robots.txt's answer, not a ruling)"
    others = "User-agent: other-bot\nDisallow: /\n"

    def told(robots):
        lines = go(site(**{TERMS_ROBOTS: ok(robots)}), TERMS, page_urls=(PAGE,))[1]
        return [ln.split(": ", 1)[1] for ln in lines if ln.startswith(("    our reader ", "    every agent "))]
    assert told(others) == [silent] * 2
    assert told(others + "\nUser-agent: Sports-Predictor-Reader\nDisallow: /\n") == [refused, silent]
    assert told(others + "\nUser-agent: *\nAllow: /\n") == [plain] * 2


def test_the_parser_is_measured_and_its_limits_are_said(monkeypatch, tmp_path):
    """Older Pythons stop at the first rule that matches and read '*' and '$' as plain characters: the console says so
    and counts the rules it bears on. The measurement and the parser agree, whichever Python runs this."""
    robots = "User-agent: *\nDisallow: /*.pdf$  # a comment with a * in it\nAllow: /x$\nDisallow: /y # *\n"
    reads = not terms._parsed(robots.splitlines()).can_fetch("*", "/a/b.pdf")
    assert measured() == reads
    for follows in (True, False):
        out = tmp_path / f"{follows}.json"
        monkeypatch.setattr(terms, "parser_follows_rfc9309", lambda f=follows: f)
        lines = go(site(**{TERMS_ROBOTS: ok(robots)}), TERMS, page_urls=(PAGE,), out=out)[1]
        said = [ln for ln in lines if "THE PARSER of this Python" in ln]
        assert bool(said) != follows and all("(2 such rule(s) here)" in ln for ln in said)
        told = [ln for ln in lines if ln.startswith(("    our reader ", "    every agent "))]
        assert len(told) == 2                                         # and each answer says it, beside its own word
        assert all(ln.endswith("MAY BE WRONG: this Python's parser does not follow RFC 9309") != follows for ln in told)
        rec = json.loads(out.read_text())["robots"][0]
        assert rec["parser"]["follows_rfc9309"] is follows and rec["wildcard_rules"] == 2


# ---- the windows and the console ------------------------------------------------------------------------------------

def test_the_pages_own_words_are_quoted_under_their_three_headings():
    lines = go(site(), TERMS)[1]
    at = {kind: next(i for i, ln in enumerate(lines) if ln.startswith(f"  {head}: 1 window(s)"))
          for kind, head in terms.HEADINGS.items()}
    end = next(i for i, ln in enumerate(lines) if ln.startswith("ROBOTS "))
    core, broad, sending = (lines[at["core"]:at["broad"]], lines[at["broad"]:at["sending"]], lines[at["sending"]:end])
    assert "    > You may not use any robot, spider or other automated means to access the Service." in core
    assert "    > You may not reproduce the Content without permission." in broad
    assert "    > No Content may be passed to a third party or used to train any system." in sending
    assert "    # 9. Others" in sending and "    # 9. Others" not in core + broad
    assert '    "Last Updated: June 1, 2026" · then: "4. Conduct"' in lines
    assert "never page text" not in text(lines)


@pytest.mark.parametrize("line", [
    "to any third party", "Third-party services", "third\u2013parties", "you may not sublicense it",
    "nor sub-licence it", "transmit the text", "any transmission", "transfer it", "for machine learning",
    "machine-learning use", "Artificial Intelligence", "used by AI systems", "any A.I. tool", "a large language model",
    "generative tools", "to train a system", "training data", "text and data mining", "text-and-data-mining"])
def test_a_line_on_sending_the_text_or_on_machine_reading_is_found(line):
    assert terms.SENDING.search(line)


@pytest.mark.parametrize("line", ["a constraint", "we aim to please", "Ai Weiwei", "SAID", "the third time",
                                  "data and text", "degenerative"])
def test_an_ordinary_line_is_not(line):
    assert not terms.SENDING.search(line)


def test_the_sending_windows_are_all_kept_and_merge_where_they_overlap():
    page = "".join(f"<p>filler {i}</p>" if i % 40 else f"<p>a third party, {i}</p>" for i in range(1, 161))
    lines = probe.page_lines(page + "<p>to train it</p>")
    windows = terms.sending_windows(lines)
    assert [w["matches"] for w in windows] == [[40], [80], [120], [160, 161]]
    assert [(w["from"], w["to"]) for w in windows] == [(32, 42), (72, 82), (112, 122), (152, 161)]
    assert [ln["line"] for ln in windows[0]["lines"] if ln["match"]] == [40]


def test_what_the_console_leaves_out_is_counted_and_is_in_the_receipt(monkeypatch, tmp_path):
    monkeypatch.setattr(probe, "TERMS_QUOTES", 1)
    monkeypatch.setattr(probe, "ROBOTS_LINES", 2)
    monkeypatch.setattr(probe, "UPDATED_LINES", 1)
    far_apart = "".join(f"<p>filler {i}</p>" for i in range(20)).join(
        ["<p>Last updated: June 1</p>", "<p>no commercial use</p>", "<p>a license</p>", "<p>Revised: May 2</p>"])
    out = tmp_path / "r.json"
    code, lines, _ = go(site(**{TERMS: ok(far_apart), TERMS_ROBOTS: ok(ROBOTS + "# a\n# b\n")}), TERMS, out=out)
    shown = text(lines)
    assert code == 0 and "    ... and 1 more window(s), not printed (cap 1); every one is in the receipt" in shown
    assert "... and 1 more, not printed (cap 1)" in shown and "... and 2 more line(s), not printed (cap 2)" in shown
    receipt = json.loads(out.read_text())
    assert len(receipt["terms"]["windows"]["broad"]) == 2 and len(receipt["terms"]["date_lines"]) == 2
    assert [ln["text"] for ln in receipt["robots"][0]["text_lines"]][-2:] == ["# a", "# b"]


def test_control_characters_never_reach_the_console_and_stay_exact_in_the_receipt(tmp_path, capsys):
    page = "<h1>Terms</h1><p>No robots\x1b[31m and no\x07 scraping.</p>"
    pages = {TERMS: ok(page), TERMS_ROBOTS: (302, "", {"Location": "/r\x1b]0;x\u2028y"})}
    out = tmp_path / "r.json"
    lines = go(pages, TERMS, out=out)[1]
    assert terms.run(TERMS, get=Fake(pages)) == 2                    # and through the default console
    for shown in (text(lines), capsys.readouterr().out):
        assert "No robots\\x1b[31m and no\\x07 scraping." in shown and "/r\\x1b]0;x\\u2028y" in shown
        assert not re.search("[\x00-\x08\x0b-\x1f\x7f-\x9f\u2028\u2029]", shown)
    kept = json.loads(out.read_text())["terms"]["page_lines"][1]["text"]
    assert "\x1b[31m and no\x07 scraping" in kept


def test_a_librarys_log_line_is_escaped_in_the_run_and_the_loggers_are_left_as_they_were(capsys, monkeypatch):
    """urllib3 logs a header it cannot parse with the header's own text. The probe's handler takes that line during the
    run; after it both loggers are as they were, so no later command (or test) in the process is changed."""
    loggers = [logging.getLogger(name) for name in ("urllib3", "pypdf")]
    for lg in loggers:                                                # another test file may have left a handler here
        monkeypatch.setattr(lg, "handlers", [])
        monkeypatch.setattr(lg, "propagate", True)
    fake = Fake(site())

    def get(url, **kw):
        logging.getLogger("urllib3.connectionpool").warning("Failed to parse headers: \x1b[31mX")
        return fake(url, **kw)
    assert terms.run(TERMS, get=get, say=lambda line: None) == 0
    err = capsys.readouterr().err
    assert err.count("Failed to parse headers: \\x1b[31mX") == 2 and "\x1b" not in err
    assert [(lg.handlers, lg.propagate) for lg in loggers] == [([], True)] * 2


# ---- the receipt ----------------------------------------------------------------------------------------------------

def test_the_receipt_holds_the_whole_read_and_the_last_line_names_its_sha256(tmp_path):
    out = tmp_path / "receipts" / "example.json"
    code, lines, _ = go(site(), TERMS, page_urls=(FAR,), out=str(out))
    assert code == 0 and stat.S_IMODE(out.stat().st_mode) == 0o600
    sha = hashlib.sha256(out.read_bytes()).hexdigest()
    assert lines[-1] == ("TERMS PHASE ONLY, no page of the site was read; a domain is listed only by the architect's "
                         "ruling on this receipt (634 item 2(g)); the receipt's own sha256 is "
                         f"{sha}, the value a list line carries as terms_receipt_sha256")
    assert domains._SHA256_RE.fullmatch(sha)
    r = json.loads(out.read_text())
    assert r["phase"] == "terms" and r["exit"] == 0 and r["fetched"] == [TERMS, TERMS_ROBOTS, FAR_ROBOTS]
    assert re.fullmatch(r"\d{4}-\d\d-\d\dT\d\d:\d\d:\d\dZ", r["started_at"])
    assert r["user_agent"] == probe.USER_AGENT and r["reader_user_agent"] == terms.READER_USER_AGENT
    assert r["terms"]["http"] == 200 and r["terms"]["sha256"] == hashlib.sha256(TERMS_PAGE.encode()).hexdigest()
    assert [ln["text"] for ln in r["terms"]["page_lines"]] == [ln["text"] for ln in probe.page_lines(TERMS_PAGE)]
    assert {k: len(v) for k, v in r["terms"]["windows"].items()} == {"core": 1, "broad": 1, "sending": 1}
    assert [(x["url"], x["derived"], x["http"], x["sha256"]) for x in r["robots"]] == [
        (u, True, 200, hashlib.sha256(ROBOTS.encode()).hexdigest()) for u in (TERMS_ROBOTS, FAR_ROBOTS)]
    assert [ln["text"] for ln in r["robots"][1]["text_lines"]] == ROBOTS.splitlines()
    assert r["pages"] == [{"page": FAR, "robots": FAR_ROBOTS,
                           "answers": {terms.READER_USER_AGENT: "allowed", "*": "allowed"}}]


def test_a_run_with_no_receipt_says_so_first_and_last():
    lines = go(site(), TERMS)[1]
    assert lines[1].startswith("NO RECEIPT WILL BE WRITTEN")
    assert lines[-1] == f"{terms.CLOSING}; NO RECEIPT WAS WRITTEN, so there is no sha256 for a list line to carry"


def test_a_receipt_that_cannot_be_written_exits_1_and_names_no_sha256(tmp_path, monkeypatch):
    def full(path, body):
        raise OSError(28, "No space left on device")
    monkeypatch.setattr(probe, "write_private", full)
    code, lines, _ = go(site(), TERMS, out=tmp_path / "r.json")
    assert code == 1 and "FAILED: the receipt was not written: OSError" in text(lines)
    assert lines[-1].endswith("NO RECEIPT WAS WRITTEN, so there is no sha256 for a list line to carry")


# ---- the file -------------------------------------------------------------------------------------------------------

def test_the_module_holds_no_address_and_its_run_gives_none_a_default():
    """753 item 6: no candidate domain is named. Nothing in the file, docstrings and comments included, is an address
    or ends like a site's name; terms_url has no default."""
    src = MODULE.read_text(encoding="utf-8")
    assert not re.findall(r"(?i)\b(?:https?|ftp)://[a-z0-9]", src)
    assert not re.findall(r"(?i)\b[a-z0-9-]+\.(?:com|net|org|ca|co|io|news|tv|info|biz|us|uk|test|invalid)\b", src)
    fn = next(n for n in ast.parse(src).body if isinstance(n, ast.FunctionDef) and n.name == "run")
    names = [a.arg for a in fn.args.args]
    assert names == ["terms_url", "robots_url", "page_urls", "out", "get", "say"]
    assert len(fn.args.defaults) == len(names) - 1                    # every argument but terms_url has one
    assert [ast.unparse(d) for d in fn.args.defaults] == ["None", "()", "None", "None", "None"]


def test_the_readers_user_agent_says_what_it_is_and_nothing_about_who():
    """No contact detail, no browser, and a value an HTTP header takes as it is."""
    ua = terms.READER_USER_AGENT
    assert ua.isascii() and ua.isprintable() and ua.startswith("sports-predictor-reader/")
    assert not re.search(r"(?i)mozilla|gecko|webkit|chrome|safari|@|http|www", ua)
    assert "automated" in ua and "language model" in ua


def test_a_probe_that_cannot_be_loaded_is_the_stores_refusal_and_loading_it_does_nothing_else(tmp_path, monkeypatch):
    name = "nba_injury_report_probe"

    def state():
        return list(sys.path), Path.cwd(), [logging.getLogger(lg).handlers[:] for lg in ("urllib3", "pypdf")]
    monkeypatch.setitem(sys.modules, name, probe)                    # put back when the test ends
    del sys.modules[name]
    before = state()
    assert terms._probe() is not probe and state() == before
    del sys.modules[name]
    broken = tmp_path / "broken.py"
    broken.write_text("import a_module_nobody_has\n")
    for script, why in ((tmp_path / "absent.py", "FileNotFoundError"), (broken, "ModuleNotFoundError")):
        monkeypatch.setattr(terms, "PROBE_SCRIPT", script)
        with pytest.raises(store.Refused, match=why):
            terms.run(TERMS, get=Fake(site()), say=lambda line: None)
        assert name not in sys.modules


def test_the_probe_is_used_as_it_is():
    """The tested pieces are the probe's own objects: nothing here replaces one (the script is not edited)."""
    assert Path(probe.__file__) == terms.PROBE_SCRIPT == ROOT / "scripts" / "nba_injury_report_probe.py"
    assigned = [n for n in ast.walk(ast.parse(MODULE.read_text(encoding="utf-8")))
                if isinstance(n, ast.Attribute) and isinstance(n.ctx, ast.Store)]
    assert [ast.unparse(n) for n in assigned] == ["lg.propagate"]     # a logger put back, never a piece of the probe
