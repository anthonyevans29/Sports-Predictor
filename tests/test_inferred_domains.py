"""THE DOMAIN LIST (inferred-layer PR 2; addenda 634 items 2(b) and 2(g), 753 item 6): src/private/domains.json and its
loader src/private/domains.py. Synthetic only: every line here is on example.test or example.invalid, every list is a
file under tmp_path, and nothing opens a socket.

Pins: the list ships empty; a line is exactly its six keys, each held to its rule; two lines at most; one bad line
refuses the whole list and names the line and the key, never an address; a page is one fixed address on exactly the
line's host, spelled as an HTTP client sends it and the robots parser reads it; the module and its data name no host."""
import ast
import dataclasses
import io
import json
import re
import socket
import tokenize
import urllib.robotparser
from pathlib import Path

import pytest
import requests

from src.private import domains as dm
from src.private import store as st

ROOT = Path(__file__).resolve().parent.parent
MODULE = ROOT / "src" / "private" / "domains.py"
SHA = "0123456789abcdef" * 4


def _line(**changes) -> dict:
    line = {"source": "example_news", "host": "news.example.test",
            "pages": ["https://news.example.test/hockey/goalies", "https://news.example.test/hockey?day=today&n=2"],
            "shown_time_rule": "meta:article:published_time", "terms_ruling": "addendum 900 item 2(g)",
            "terms_receipt_sha256": SHA}
    return {**line, **changes}


def _other(**changes) -> dict:
    return _line(**{"source": "example-two", "host": "example.invalid", "pages": ["https://example.invalid/"],
                    "shown_time_rule": "none", "terms_ruling": "addendum 901 item 3", **changes})


@pytest.fixture(autouse=True)
def no_socket(monkeypatch):
    """Reading the list opens no connection, whatever the list says."""
    def refuse(*a, **k):
        raise AssertionError("the domain list opened a socket")
    monkeypatch.setattr(socket, "socket", refuse)
    monkeypatch.setattr(socket, "getaddrinfo", refuse)


@pytest.fixture
def listed(tmp_path):
    """listed(*lines) -> the path of a list file holding them."""
    def make(*lines, **top):
        p = tmp_path / "domains.json"
        p.write_text(json.dumps({"version": 1, "domains": list(lines), **top}), encoding="utf-8")
        return p
    return make


def _refusal(path) -> str:
    with pytest.raises(st.Refused) as e:
        dm.load(path)
    return str(e.value)


# --- The shipped list --------------------------------------------------------------------------------------------

def test_the_shipped_list_is_empty():
    """753 item 6: "an EMPTY list. It fetches nothing." The PR that carries the architect's first ruled line changes
    this test with that line; no code changes with it."""
    assert json.loads(dm.PATH.read_text(encoding="utf-8")) == {"version": 1, "domains": []}
    assert dm.PATH == MODULE.with_name("domains.json")
    assert dm.load() == ()
    with pytest.raises(st.Refused, match=r"'example_news' is not on the domain list \(0 listed\)"):
        dm.get("example_news")


def test_the_ruled_numbers_and_names():
    assert dm.MAX_DOMAINS == 2                       # 634 item 2(b): "AT MOST TWO DOMAINS until its first verdict"
    assert dm.SHOWN_TIME_RULES == ("meta:article:published_time", "jsonld:datePublished", "time:datetime", "none")
    assert dm.KEYS == ("source", "host", "pages", "shown_time_rule", "terms_ruling", "terms_receipt_sha256")


# --- A good list -------------------------------------------------------------------------------------------------

def test_two_lines_load_in_their_order(listed):
    p = listed(_line(), _other())
    a, b = dm.load(p)
    assert a == dm.Domain(source="example_news", host="news.example.test",
                          pages=("https://news.example.test/hockey/goalies",
                                 "https://news.example.test/hockey?day=today&n=2"),
                          shown_time_rule="meta:article:published_time", terms_ruling="addendum 900 item 2(g)",
                          terms_receipt_sha256=SHA)
    assert (b.source, b.pages) == ("example-two", ("https://example.invalid/",))
    assert dm.get("example-two", p) == b
    assert dm.load(str(p)) == (a, b)                 # a path as text too
    with pytest.raises(dataclasses.FrozenInstanceError):
        a.host = "example.invalid"
    hash(a)                                          # the pages are a tuple, so a line is a value


def test_the_path_is_read_at_call_time(listed, monkeypatch):
    monkeypatch.setattr(dm, "PATH", listed(_line()))
    assert [d.source for d in dm.load()] == ["example_news"]
    assert dm.get("example_news").host == "news.example.test"


@pytest.mark.parametrize("rule", ["meta:article:published_time", "jsonld:datePublished", "time:datetime", "none"])
def test_every_shown_time_rule_is_accepted(listed, rule):
    assert dm.load(listed(_line(shown_time_rule=rule)))[0].shown_time_rule == rule


@pytest.mark.parametrize("ruling", ["addendum 634 item 2", "addendum 634 item 2(g)", "addendum 1100 item 1(iii)",
                                    "addendum 7 item 0"])
def test_a_ruling_is_an_addendum_and_an_item(listed, ruling):
    assert dm.load(listed(_line(terms_ruling=ruling)))[0].terms_ruling == ruling


# --- get ---------------------------------------------------------------------------------------------------------

def test_a_source_that_is_not_listed_is_refused(listed):
    p = listed(_line())
    with pytest.raises(st.Refused, match=r"'example-two' is not on the domain list \(1 listed\)"):
        dm.get("example-two", p)


@pytest.mark.parametrize("source", ["news.example.test", "inferred_calls", "sports", "", None, 3])
def test_a_name_no_inferred_source_can_have_is_refused(listed, source):
    """By the name rule itself, before the list is read, and not only because no line carries it."""
    with pytest.raises(st.Refused) as e:
        dm.get(source, listed(_line()))
    assert "is not on the domain list" not in str(e.value)


def test_a_refused_list_answers_for_no_source(listed):
    """One bad line refuses the list: the good line beside it is not served either."""
    p = listed(_line(), _other(terms_ruling=""))
    with pytest.raises(st.Refused, match="line 2, key 'terms_ruling'"):
        dm.get("example_news", p)


# --- The file refused --------------------------------------------------------------------------------------------

def test_a_file_that_cannot_be_read_is_refused(tmp_path):
    assert "cannot be read (FileNotFoundError)" in _refusal(tmp_path / "absent.json")
    assert "cannot be read (IsADirectoryError)" in _refusal(tmp_path)


@pytest.mark.parametrize("raw", [b"", b"{", b"version: 1\n", b'{"version": 1, "domains": []} x', b'"\xff"',
                                 b'\xef\xbb\xbf{"version": 1, "domains": []}', b"[" * 200000],
                         ids=["empty", "cut", "not-json", "trailing", "not-utf8", "bom", "deep"])
def test_a_file_that_is_not_json_is_refused(tmp_path, raw):
    p = tmp_path / "domains.json"
    p.write_bytes(raw)
    assert "is not JSON" in _refusal(p)


@pytest.mark.parametrize("version", [2, 0, "1", 1.0, True, None])
def test_another_version_is_refused(listed, version):
    assert "key 'version': not 1" in _refusal(listed(version=version))


@pytest.mark.parametrize("raw, says", [
    ("[]", "is not an object"),
    ('{"domains": []}', "key 'version': missing"),
    ('{"version": 1}', "key 'domains': missing"),
    ('{"version": 1, "domains": [], "note": ""}', "key 'note': not a key of the list"),
    ('{"version": 1, "domains": [], "domains": []}', "key 'domains': written twice"),
    ('{"version": 1, "domains": {}}', "key 'domains': not a list"),
    ('{"version": 1, "domains": null}', "key 'domains': not a list")])
def test_another_shape_is_refused(tmp_path, raw, says):
    p = tmp_path / "domains.json"
    p.write_text(raw, encoding="utf-8")
    assert says in _refusal(p)


# --- The number of lines ----------------------------------------------------------------------------------------

def test_a_third_line_refuses_the_whole_list(listed):
    third = _line(source="example_three", host="three.example.test", pages=["https://three.example.test/"])
    p = listed(_line(), _other(), third)
    said = _refusal(p)
    assert "3 lines" in said and "line 3 is one too many" in said and "634 item 2(b)" in said
    with pytest.raises(st.Refused):
        dm.get("example_news", p)                    # never the first two alone


@pytest.mark.parametrize("key", ["source", "host"])
def test_a_repeated_source_or_host_is_refused(listed, key):
    changes = {"source": {"source": "example_news"},
               "host": {"host": "news.example.test", "pages": ["https://news.example.test/other"]}}[key]
    assert f"line 2, key {key!r}: the same as line 1's" in _refusal(listed(_line(), _other(**changes)))


# --- A line's keys ----------------------------------------------------------------------------------------------

@pytest.mark.parametrize("key", ["source", "host", "pages", "shown_time_rule", "terms_ruling",
                                 "terms_receipt_sha256"])
def test_a_missing_key_is_refused_and_named(listed, key):
    line = _other()
    del line[key]
    assert f"line 2, key {key!r}: missing" in _refusal(listed(_line(), line))


def test_an_unknown_key_is_refused_and_named(listed):
    assert "line 1, key 'note': not a key of the list" in _refusal(listed(_line(note="x")))


@pytest.mark.parametrize("key", ["https://someone:secret@news.example.test/", "news.example.test", "\x1b[2J", "",
                                 "note\n", "k" * 41], ids=ascii)
def test_an_unknown_key_that_is_no_name_is_counted_and_not_repeated(listed, key):
    """It may be an address in the wrong place, password and all: the refusal gives its length."""
    for p in (listed(_line(**{key: 1})), listed(**{key: 1})):
        said = _refusal(p)
        assert f"a key of {len(key)} characters that is no name: not a key of the list" in said
        assert not key or key not in said
        assert not any(w in said for w in ("secret", "someone", "example"))


def test_a_key_written_twice_is_refused_and_named(tmp_path):
    """json alone keeps the last one without a word: a line that reads one host to the eye and another to the code."""
    p = tmp_path / "domains.json"
    line = json.dumps(_line())[:-1] + ', "host": "news.example.test"}'
    p.write_text('{"version": 1, "domains": [' + line + "]}", encoding="utf-8")
    assert "line 1, key 'host': written twice" in _refusal(p)


@pytest.mark.parametrize("line", [None, [], "news.example.test", 1])
def test_a_line_that_is_not_an_object_is_refused(listed, line):
    assert "line 1: not an object" in _refusal(listed(line))


# --- A line's values --------------------------------------------------------------------------------------------

@pytest.mark.parametrize("source", ["", "Example", "example.news", "example/news", "-news", "a" * 65, "sports",
                                    "inferred_calls", "news\n", None, 5, ["example_news"]])
def test_a_bad_source_is_refused(listed, source):
    assert "line 1, key 'source': not a name an inferred source can have" in _refusal(listed(_line(source=source)))


@pytest.mark.parametrize("source", ["https://someone:secret@news.example.test/", "news.example.test"])
def test_an_address_written_as_the_source_is_not_repeated(listed, source):
    said = _refusal(listed(_line(source=source)))
    assert "line 1, key 'source'" in said
    assert not any(w in said for w in ("secret", "someone", "example"))


BAD_HOSTS = ["", "News.example.test", "https://news.example.test", "news.example.test:443", "news.example.test/",
             "news.example.test/hockey", "*.example.test", "news.example.test.", ".example.test", "news..example.test",
             "-news.example.test", "news-.example.test", "news_1.example.test", "localhost", "192.0.2.7", "0x7f.0.0.1",
             "[2001:db8::7]", "2001:db8::7", "user@news.example.test", " news.example.test", "news.example.test\n",
             "n\u00e9ws.example.test", "a" * 64 + ".example.test", ".".join(["a" * 60] * 5) + ".test", None, 7,
             ["news.example.test"]]


@pytest.mark.parametrize("host", BAD_HOSTS, ids=ascii)
def test_a_bad_host_is_refused(listed, host):
    """The pages are written for the bad host too, so the host is what is refused."""
    said = _refusal(listed(_line(host=host, pages=[f"https://{host}/"])))
    assert "line 1, key 'host': not a lowercase DNS name" in said


def test_a_host_of_253_characters_passes_and_one_more_is_refused(listed):
    host = ".".join(["a" * 63] * 3 + ["a" * 56]) + ".test"
    assert len(host) == 253
    assert dm.load(listed(_line(host=host, pages=[f"https://{host}/"])))[0].host == host
    longer = host.replace(".test", "a.test")
    assert "key 'host': not a lowercase DNS name" in _refusal(listed(_line(host=longer, pages=[f"https://{longer}/"])))


def test_a_last_label_of_63_characters_passes_and_one_more_is_refused():
    for n, passes in ((63, True), (64, False)):
        host = "example." + "t" * n
        assert (dm._host_refusal(host) is None) is passes


BAD_PAGES = {
    "not on the host": ["http://news.example.test/a", "HTTPS://news.example.test/a", "//news.example.test/a", "/a",
                        "https://example.test/a", "https://www.news.example.test/a", "https://NEWS.example.test/a",
                        "https://news.example.test.example.invalid/a", "https://news.example.test:443/a",
                        "https://news.example.test:/a", "https://news.example.test./a",
                        "https://someone@news.example.test/a", "https://someone:secret@news.example.test/a",
                        "https://news.example.test@example.invalid/a", "https://news.example.test",
                        "https://news.example.test?a=1", "https://news.example.test\\@example.invalid/",
                        " https://news.example.test/a", "", None, 5, ["https://news.example.test/a"]],
    "fragment": ["https://news.example.test/a#b", "https://news.example.test/#", "https://news.example.test/a?b#c"],
    "not in plain URL characters": [
        "https://news.example.test/a b", "https://news.example.test/a\n", "https://news.example.test/\ta",
        "https://news.example.test/{team}", "https://news.example.test/<team>", "https://news.example.test/a\\b",
        "https://news.example.test/caf\u00e9", "https://news.example.test/a|b", "https://news.example.test/%",
        "https://news.example.test/%2", "https://news.example.test/%zz", "https://news.example.test/%c3%a9",
        "https://news.example.test/%7Ea", "https://news.example.test/%2e%2e/a", "https://news.example.test/%2E/a",
        "https://news.example.test/a?", "https://news.example.test/?"],
    "second \"/\"": ["https://news.example.test//", "https://news.example.test//b", "https://news.example.test///b",
                    "https://news.example.test//example.invalid/b"],
    "\"..\" part": ["https://news.example.test/a/../b", "https://news.example.test/..",
                    "https://news.example.test/./a", "https://news.example.test/a/.?b=1"],
}


@pytest.mark.parametrize("why, page", [(w, p) for w, pages in BAD_PAGES.items() for p in pages], ids=ascii)
def test_a_bad_page_is_refused_by_its_number_and_not_repeated(listed, why, page):
    good = "https://news.example.test/good"
    said = _refusal(listed(_line(pages=[good, page])))
    assert "line 1, key 'pages': address 2" in said
    assert {"not on the host": "exactly the line's host"}.get(why, why) in said
    assert not any(w in said for w in ("secret", "someone", "example"))          # an address may hold a password


@pytest.mark.parametrize("pages", [[], None, "https://news.example.test/a", {"https://news.example.test/a": 1}])
def test_pages_are_a_list_of_one_or_more(listed, pages):
    assert "line 1, key 'pages': not a list of one or more" in _refusal(listed(_line(pages=pages)))


def test_a_repeated_page_is_refused(listed):
    a, b = "https://news.example.test/a", "https://news.example.test/b"
    assert "key 'pages': address 3 repeats an earlier one" in _refusal(listed(_line(pages=[a, b, a])))


GOOD_PAGES = ["https://news.example.test/", "https://news.example.test/a/b.html",
              "https://news.example.test/a?b=1&c=%20", "https://news.example.test/a//b;c=1,2",
              "https://news.example.test/@someone/x:y~z", "https://news.example.test/caf%C3%A9",
              "https://news.example.test/a..b/...", "https://news.example.test/a??"]


@pytest.mark.parametrize("page", GOOD_PAGES)
def test_a_listed_page_is_sent_as_it_is_written(listed, page):
    """The robots file is read against the listed address and the store keeps it as the page's: an HTTP client must ask
    for that one, and Python's robots parser must know it when the file disallows exactly it (it does not know "//b").
    requests writes a prepared request's address its own way; nothing is sent."""
    assert dm.load(listed(_line(pages=[page])))[0].pages == (page,)
    assert requests.Request("GET", page).prepare().url == page
    path = page.removeprefix("https://news.example.test")
    assert requests.adapters.HTTPAdapter().request_url(requests.Request("GET", page).prepare(), {}) == path
    parser = urllib.robotparser.RobotFileParser()
    parser.parse(["User-agent: *", f"Disallow: {path}"])
    assert not parser.can_fetch("*", page)


def test_an_escape_is_refused_for_exactly_the_characters_a_client_writes_plain():
    """All 256 of them: requests turns "%41" into "A", and leaves "%2F" as it is."""
    for n in range(256):
        page = f"https://news.example.test/%{n:02X}"
        accepted = dm._pages_refusal([page], "news.example.test") is None
        assert accepted is (requests.Request("GET", page).prepare().url == page), page


@pytest.mark.parametrize("page", ["https://news.example.test/%7Ea", "https://news.example.test/a?",
                                  "https://news.example.test/a/../b", "https://news.example.test/%2E%2E/a"])
def test_the_refused_spellings_are_ones_a_client_rewrites(page):
    assert requests.Request("GET", page).prepare().url != page


@pytest.mark.parametrize("rule", ["", "None", "meta", "meta:og:published_time", "jsonld:dateModified", None, 1, [],
                                  ["none"]])
def test_an_unknown_shown_time_rule_is_refused(listed, rule):
    assert "line 1, key 'shown_time_rule': not one of" in _refusal(listed(_line(shown_time_rule=rule)))


@pytest.mark.parametrize("ruling", [
    "", "yes", "634 item 2(g)", "addendum 634", "Addendum 634 item 2", "addendum item 2", "addendum N item M",
    "addendum 0 item 2", "addendum 0634 item 2", "addendum 634 item 02",
    "addendum 634 item 2(g) and more", "addendum 634 item 2(G)", "addendum 634  item 2", "addendum 634 item 2\n",
    "addendum \u0661 item 2", None, 634])
def test_a_line_with_no_written_ruling_is_refused(listed, ruling):
    assert "line 1, key 'terms_ruling': not \"addendum N item M\"" in _refusal(listed(_line(terms_ruling=ruling)))


@pytest.mark.parametrize("sha", ["", "abc", SHA[:-1], SHA + "0", SHA.upper(), "g" * 64, SHA + "\n", None, 0])
def test_a_line_with_no_terms_receipt_is_refused(listed, sha):
    said = _refusal(listed(_line(terms_receipt_sha256=sha)))
    assert "line 1, key 'terms_receipt_sha256': not 64 lowercase hex" in said


# --- What the module is -----------------------------------------------------------------------------------------

def test_the_module_imports_nothing_that_fetches():
    imported = set()
    for node in ast.walk(ast.parse(MODULE.read_text(encoding="utf-8"))):
        if isinstance(node, ast.Import):
            imported |= {a.name for a in node.names}
        if isinstance(node, ast.ImportFrom):
            imported |= {f"{node.module}.{a.name}" for a in node.names}
    assert imported == {"json", "re", "__future__.annotations", "collections.Counter", "dataclasses.dataclass",
                        "dataclasses.fields", "pathlib.Path", "src.private.store"}


# A dotted name whose last label starts with a letter (a host's does; "3.2" and "1.0" do not), or an IPv4 address.
DOTTED = re.compile(r"(?:[A-Za-z0-9_-]+\.)+[A-Za-z][A-Za-z0-9_-]*|[0-9]+(?:\.[0-9]+){3}")


def _written(source: str) -> list:
    """Every text a module holds that is not code: its strings (docstrings and f-strings' parts among them) and its
    comments."""
    strings = [n.value for n in ast.walk(ast.parse(source)) if isinstance(n, ast.Constant) and isinstance(n.value, str)]
    comments = [t.string for t in tokenize.generate_tokens(io.StringIO(source).readline) if t.type == tokenize.COMMENT]
    return strings + comments


def _host_like(text: str) -> list:
    """The dotted names in `text` that are neither a file of this repository nor an attribute of the store module."""
    files = {p.name for folder in ("src/private", "docs/specs") for p in (ROOT / folder).iterdir()}
    files.add("inferred_text.py")                    # the neighbour this list is shared with, in the same PR
    return [t for t in DOTTED.findall(text)
            if t not in files and not (t.startswith("store.") and hasattr(st, t.partition(".")[2]))]


def test_the_module_and_its_data_name_no_host():
    """753 item 6: "No candidate domain is named by a session"."""
    source = MODULE.read_text(encoding="utf-8")
    texts = _written(source)
    assert any("EMPTY list" in t for t in texts)                                # the docstring is among them
    assert [h for t in texts for h in _host_like(t)] == []
    assert _host_like(dm.PATH.read_text(encoding="utf-8")) == []
    for text in (source, dm.PATH.read_text(encoding="utf-8")):
        assert re.findall(r"https?://[A-Za-z0-9]", text) == []


def test_the_host_search_finds_one():
    """The search above is not blind: a host in a docstring, a comment, a plain string and an f-string is found."""
    planted = ('"""See news.example.test."""\n# or www.example.invalid, at 192.0.2.7\nx = "example.test"\n'
               'y = f"a {x} example.invalid/b"\n')
    assert sorted(h for t in _written(planted) for h in _host_like(t)) == [
        "192.0.2.7", "example.invalid", "example.test", "news.example.test", "www.example.invalid"]
    assert _host_like("domains.json store.check_source store.example") == ["store.example"]
