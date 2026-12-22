"""The reader's page fetcher (src/private/pages.py; lane inferred-layer, PR 2; addenda 375 item 2(i), 634 item 2(g) and
753 item 6). No request leaves the machine: a fake GET answers from a dict and records every call, some tests of the
real session stop it at requests' own adapter, and the rest read a server of their own on 127.0.0.1. Every page is
synthetic, every address on example.test.

Pins: one GET per page per run, in order, by the honest User-Agent, no redirect followed and no second try; the pause
between two pages; a page is whole or it is a failure with its cause; the shown time by the line's one rule; nothing of
the machine's own (a proxy, a netrc login) in the request; no address in a cause, a log line or a refusal."""
from __future__ import annotations

import ast
import gzip
import hashlib
import io
import logging
import re
import signal
import socket
import threading
import time
import tracemalloc
from collections import Counter
from contextlib import contextmanager
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest
import requests
import urllib3

from src.private import domains, inferred_text, pages, store, terms

MODULE = Path(pages.__file__)
HOST = "www.example.test"
URLS = tuple(f"https://{HOST}/hockey/{name}" for name in ("goalies", "news", "notes"))
SHOWN = "2026-12-22T10:30:00-05:00"
WORDS = "Percival Ongley was the first goalie off the ice"
HTML = (f'<html><head><meta property="article:published_time" content="{SHOWN}"></head>'
        f"<body><p>{WORDS}.</p></body></html>")
T0 = datetime(2026, 12, 22, 16, 20, tzinfo=timezone.utc)


def domain(*urls, **over):
    base = {"source": "example_news", "host": HOST, "pages": urls or URLS, "terms_ruling": "addendum 1 item 1",
            "shown_time_rule": "meta:article:published_time", "terms_receipt_sha256": "a" * 64}
    return domains.Domain(**{**base, **over})


class Answer:
    """What the module reads of a requests answer. `chunks` counts the chunks handed out."""

    def __init__(self, status=200, body=b"", headers=None, breaks=None):
        self.status_code, self.headers, self._breaks = status, headers or {}, breaks
        self._body = body if isinstance(body, bytes) else body.encode()
        self.chunks, self.closed = 0, False

    def iter_content(self, size):
        for i in range(0, len(self._body), size):
            self.chunks += 1
            yield self._body[i:i + size]
        if self._breaks:
            raise self._breaks

    def close(self):
        self.closed = True


def ok(body=HTML, ctype="text/html; charset=utf-8", **kw):
    return Answer(200, body, {"Content-Type": ctype}, **kw)


class Fake:
    """A GET that answers from a dict (an exception is raised) and records each call and pause in one list. It follows
    a redirect itself unless it is told not to, as requests does."""

    def __init__(self, answers):
        self.answers, self.did, self.sent = answers, [], []

    def __call__(self, url, headers=None, timeout=None, allow_redirects=True, stream=False):
        self.did.append(url)
        self.sent.append({"headers": headers, "timeout": timeout, "stream": stream})
        answer = self.answers.get(url) or Answer(404)
        if isinstance(answer, Exception):
            raise answer
        if 300 <= answer.status_code < 400 and allow_redirects:
            return self(answer.headers["Location"], headers, timeout, allow_redirects, stream)
        return answer

    @property
    def asked(self):
        return [x for x in self.did if isinstance(x, str)]


def go(answers, dom=None, **kw):
    """(what was read, the fake). The clock moves a minute at each look."""
    fake, ticks = Fake(answers), iter(range(100))
    kw = {"now": lambda: T0 + timedelta(minutes=next(ticks)), "pause": fake.did.append, "get": fake, **kw}
    return pages.read(dom or domain(), **kw), fake


# ---- what is asked for, and once ------------------------------------------------------------------------------------

def test_each_page_is_asked_for_once_in_order_with_a_pause_between_two():
    got, fake = go({u: ok() for u in URLS})
    assert pages.PAUSE_S == 2
    assert fake.did == [URLS[0], 2, URLS[1], 2, URLS[2]]
    assert (got.asked, got.not_asked, got.failed, [p.url for p in got.pages]) == (3, 0, Counter(), list(URLS))
    for sent in fake.sent:
        assert sent == {"headers": {"User-Agent": terms.READER_USER_AGENT, "Accept-Encoding": "identity"},
                        "timeout": (10, 30), "stream": True}


def test_a_page_as_it_was_read():
    body = HTML.encode()
    page = go({URLS[0]: ok()}, domain(URLS[0]))[0].pages[0]
    assert page == pages.Page(url=URLS[0], body=body, html=HTML, sha256=hashlib.sha256(body).hexdigest(),
                              fetched_at="2026-12-22T16:20:00Z", shown_published_at="2026-12-22T15:30:00Z",
                              shown_time_rule="meta:article:published_time", shown_cause=None)
    assert type(page.body) is bytes and WORDS not in repr(page)


def test_the_fetch_time_is_each_answers_own():
    got, _ = go({u: ok() for u in URLS})
    assert [p.fetched_at for p in got.pages] == [f"2026-12-22T16:2{n}:00Z" for n in range(3)]


def test_the_fetch_time_is_read_after_the_body_and_a_time_with_no_offset_is_refused():
    answer, seen = ok(), []

    def now():
        seen.append((answer.chunks, answer.closed))
        return T0
    go({URLS[0]: answer}, domain(URLS[0]), now=now)
    assert seen == [(1, True)]
    with pytest.raises(store.Refused, match="the time a page was fetched"):
        go({URLS[0]: ok()}, domain(URLS[0]), now=lambda: datetime(2026, 12, 22))


@pytest.mark.parametrize("most, asked", [(None, 3), (0, 0), (1, 1), (3, 3), (9, 3)])
def test_a_page_past_the_callers_limit_is_not_asked_for_and_is_counted(most, asked):
    got, fake = go({u: ok() for u in URLS}, max_pages=most)
    assert fake.asked == list(URLS[:asked])
    assert (got.asked, got.not_asked, len(got.pages)) == (asked, 3 - asked, asked)


# ---- every refusal comes before any request -------------------------------------------------------------------------

@pytest.mark.parametrize("dom, kw", [
    (domain("https://other.example.test/hockey"), {}), (domain(f"http://{HOST}/hockey"), {}),
    (domain(f"https://user:s3cret@{HOST}/hockey"), {}), (domain(URLS[0], URLS[1], URLS[0]), {}),
    (domain(pages=()), {}), (domain(f"https://{HOST}:443/hockey", host=f"{HOST}:443"), {}),
    (domain(shown_time_rule="meta:date"), {}), (domain(), {"max_pages": -1}), (domain(), {"max_pages": True}),
    (domain(), {"max_pages": "1"})])
def test_a_line_the_list_could_not_hold_or_a_bad_limit_is_refused_and_nothing_is_fetched(dom, kw):
    fake = Fake({u: ok() for u in URLS})
    with pytest.raises(store.Refused, match="nothing is fetched") as e:
        pages.read(dom, now=lambda: T0, get=fake, pause=fake.did.append, **kw)
    assert fake.did == [] and "s3cret" not in str(e.value) and "example.test" not in str(e.value)


def test_the_reader_needs_none_of_the_terms_phases_script(monkeypatch):
    """634 item 2(m): what turns a page into what the model reads is a part of the builder's version, so it is the
    reader's own, and no other lane's file is read while pages are."""
    monkeypatch.setattr(terms, "_probe", lambda: pytest.fail("the terms phase's script was loaded"))
    read, _fake = go({u: ok() for u in URLS})
    assert len(read.pages) == len(URLS)


# ---- a page is whole or it is a failure -----------------------------------------------------------------------------

@pytest.mark.parametrize("answer, cause", [
    (Answer(301, "", {"Location": URLS[2]}), "redirected"), (Answer(302, "", {"Location": URLS[0]}), "redirected"),
    (Answer(404, "gone"), "HTTP 404"), (Answer(403, HTML, {"Content-Type": "text/html"}), "HTTP 403"),
    (Answer(503), "HTTP 503"), (Answer(204, "", {"Content-Type": "text/html"}), "HTTP 204"),
    (ok('{"a": 1}', "application/json"), "not HTML"), (ok(HTML, "text/plain"), "not HTML"),
    (Answer(200, HTML), "not HTML"), (ok(b""), "empty"),
    (Answer(200, HTML, {"Content-Type": "text/html", "Content-Length": "9999"}), "broke off"),
    (Answer(200, b"\x01\x02", {"Content-Type": "text/html", "content-encoding": "BR"}), "content encoding"),
    (requests.ConnectTimeout(f"{URLS[1]} timed out"), "ConnectTimeout"),
    (requests.exceptions.SSLError(URLS[1]), "SSLError"), (OSError(URLS[1]), "OSError"),
    (ok(HTML, breaks=requests.exceptions.ChunkedEncodingError(URLS[1])), "ChunkedEncodingError")])
def test_a_page_that_was_not_read_is_counted_by_its_cause_and_never_asked_again(answer, cause):
    got, fake = go({URLS[0]: ok(), URLS[1]: answer, URLS[2]: ok()})
    assert fake.asked == list(URLS), "one GET each: no second try, and no redirect followed"
    assert got.failed == Counter({cause: 1}) and [p.url for p in got.pages] == [URLS[0], URLS[2]]
    assert got.asked == len(got.pages) + sum(got.failed.values()) == 3
    assert URLS[1] not in repr(got), "a cause holds no address"
    if isinstance(answer, Answer):
        assert answer.closed


def test_the_body_of_an_answer_that_is_not_wanted_is_not_read():
    for answer in (Answer(404, HTML), ok(HTML, "application/pdf"), Answer(301, HTML, {"Location": URLS[1]}),
                   Answer(200, HTML, {"Content-Type": "text/html", "Content-Encoding": "gzip"})):
        go({URLS[0]: answer}, domain(URLS[0]))
        assert answer.chunks == 0


@pytest.mark.parametrize("ctype", ["text/html", "TEXT/HTML;charset=UTF-8", " text/html ; x=y", "application/xhtml+xml"])
def test_the_html_content_types(ctype):
    for name in ("Content-Type", "content-type"):
        assert len(go({URLS[0]: Answer(200, HTML, {name: ctype})}, domain(URLS[0]))[0].pages) == 1


def test_a_page_of_the_limits_size_is_kept_and_one_byte_more_is_dropped_whole(monkeypatch):
    assert pages.MAX_PAGE_BYTES == 5_000_000
    monkeypatch.setattr(pages, "MAX_PAGE_BYTES", 50_000)
    whole, over = ok(b"a" * 50_000), ok(b"a" * 50_001)
    got, _ = go({URLS[0]: whole, URLS[1]: over}, domain(*URLS[:2]))
    assert [len(p.body) for p in got.pages] == [50_000] and got.failed == Counter({"too large": 1})
    endless = ok(b"a" * 5_000_000)
    assert go({URLS[0]: endless}, domain(URLS[0]))[0].failed == Counter({"too large": 1})
    assert endless.chunks == 50_000 // pages.CHUNK_BYTES + 1, "the reading stops at the limit"
    assert endless.closed


def test_only_an_error_of_the_read_is_a_failed_page():
    """The operator's Ctrl-C, or the service manager's stop, ends the run."""
    def get(url, **kw):
        raise KeyboardInterrupt
    with pytest.raises(KeyboardInterrupt):
        go({}, get=get)


# ---- what a page becomes --------------------------------------------------------------------------------------------

@pytest.mark.parametrize("body, ctype", [
    ("<p>S\u00f8nderg\u00e5rd\u2019s start</p>".encode("windows-1252"), "text/html; charset=iso-8859-1"),
    ("<meta charset=windows-1252><p>S\u00f8nderg\u00e5rd\u2019s start</p>".encode("windows-1252"), "text/html"),
    ("<p>S\u00f8nderg\u00e5rd\u2019s start</p>".encode("windows-1252"), "text/html"),
    ("<p>S\u00f8nderg\u00e5rd\u2019s start</p>".encode(), "text/html; charset=hex")])
def test_a_page_is_decoded_by_what_its_answer_and_its_own_first_bytes_say(body, ctype):
    page = go({URLS[0]: ok(body, ctype)}, domain(URLS[0]))[0].pages[0]
    assert page.html.endswith("<p>S\u00f8nderg\u00e5rd\u2019s start</p>")
    assert page.body == body and page.sha256 == hashlib.sha256(body).hexdigest()


@pytest.mark.parametrize("html, rule, cause", [
    ("<p>a</p>", "meta:article:published_time", "not shown"), (HTML, "none", "not shown"),
    (HTML, "jsonld:datePublished", "not shown"),
    (HTML.replace("-05:00", ""), "meta:article:published_time", "no offset")])
def test_a_page_that_shows_no_time_by_its_rule_is_kept_with_a_null_time_and_the_cause(html, rule, cause):
    page = go({URLS[0]: ok(html)}, domain(URLS[0], shown_time_rule=rule))[0].pages[0]
    assert (page.shown_published_at, page.shown_time_rule, page.shown_cause) == (None, rule, cause)


# ---- the real session, stopped at requests' own adapter -------------------------------------------------------------

@pytest.fixture
def wire(monkeypatch):
    """Every request the real session would send: (the prepared request, the adapter's arguments). `answers` is what
    each address gets: (status, headers, the bytes on the wire)."""
    sent, answers = [], {}

    def send(self, request, **kw):
        sent.append((request, kw))
        status, headers, raw = answers[request.url]
        r = requests.Response()
        r.status_code, r.url, r.request = status, request.url, request
        r.headers = requests.structures.CaseInsensitiveDict(headers)
        r.raw = urllib3.HTTPResponse(io.BytesIO(raw), headers, status, preload_content=False, decode_content=False)
        return r
    monkeypatch.setattr(requests.adapters.HTTPAdapter, "send", send)
    return sent, answers


def test_the_default_session_takes_nothing_from_the_machine(wire, monkeypatch, tmp_path):
    """A proxy variable would reroute the request and a netrc entry would become a login: neither is read."""
    sent, answers = wire
    netrc = tmp_path / "netrc"
    netrc.write_text(f"machine {HOST} login someone password not-a-real-one\n")
    netrc.chmod(0o600)
    monkeypatch.setenv("NETRC", str(netrc))
    for name in ("HTTPS_PROXY", "https_proxy", "ALL_PROXY"):
        monkeypatch.setenv(name, "http://proxy.example.invalid:3128")
    for name in ("NO_PROXY", "no_proxy"):
        monkeypatch.delenv(name, raising=False)
    answers[URLS[0]] = (200, {"Content-Type": "text/html", "Content-Encoding": "identity"}, HTML.encode())
    answers[URLS[1]] = (302, {"Location": URLS[2]}, b"")
    answers[URLS[2]] = (200, {"Content-Type": "text/html", "Content-Length": "900"}, HTML.encode())      # broke off
    paused = []
    got = pages.read(domain(), now=lambda: T0, pause=paused.append)
    assert [r.url for r, _kw in sent] == list(URLS) and paused == [2, 2]
    for request, kw in sent:
        assert request.method == "GET" and request.body is None
        assert request.headers["User-Agent"] == terms.READER_USER_AGENT and "Authorization" not in request.headers
        assert not kw["proxies"] and kw["verify"] is True and kw["timeout"] == (10, 30) and kw["stream"] is True
        assert request.headers["Accept-Encoding"] == "identity"
    assert [p.body for p in got.pages] == [HTML.encode()]
    assert got.failed == Counter({"redirected": 1, "ChunkedEncodingError": 1})


def test_the_default_pause_is_the_clocks_own(wire, monkeypatch):
    _sent, answers = wire
    answers.update({u: (200, {"Content-Type": "text/html"}, HTML.encode()) for u in URLS})
    slept = []
    monkeypatch.setattr(pages.time, "sleep", slept.append)
    assert len(pages.read(domain(), now=lambda: T0).pages) == 3 and slept == [2, 2]


# ---- the real session against a server on 127.0.0.1 -----------------------------------------------------------------

@contextmanager
def server(*answers):
    """(the page's address, the requests it got). Each connection gets the next of `answers`: bytes to send, or a
    callable that is given the socket. The connection is then closed."""
    listener, got = socket.create_server(("127.0.0.1", 0)), []

    def serve():
        for answer in answers:
            try:
                conn, _ = listener.accept()
            except OSError:                             # the test is over
                return
            with conn:
                try:
                    got.append(conn.recv(65536).decode("latin-1"))
                    answer(conn) if callable(answer) else conn.sendall(answer)
                except OSError:                         # the reader hung up
                    pass
    thread = threading.Thread(target=serve, daemon=True)
    thread.start()
    try:
        yield f"http://127.0.0.1:{listener.getsockname()[1]}/page", got
    finally:
        listener.close()


def over_the_wire(monkeypatch, *answers):
    """(what was read, the requests the server got): one page asked for per answer, by the module's own session. Only
    the rule that a page is on a named https host is set aside, for 127.0.0.1."""
    monkeypatch.setattr(pages, "_check", lambda domain, max_pages: None)
    with server(*answers) as (url, got):
        read = pages.read(domain(*(f"{url}{n}" for n in range(len(answers)))), now=lambda: T0, pause=lambda s: None)
    return read, got


def http(*headers, body=b"", status="200 OK", ctype="Content-Type: text/html"):
    return "\r\n".join([f"HTTP/1.1 {status}", ctype, "Connection: close", *headers, "", ""]).encode() + body


ZIPPED = gzip.compress(HTML.encode())


@pytest.mark.parametrize("answer, cause", [
    (http(f"Content-Length: {len(HTML)}", body=HTML.encode()), None),
    (http("Transfer-Encoding: chunked", body=b"%x\r\n%s\r\n0\r\n\r\n" % (len(HTML), HTML.encode())), None),
    (http("Transfer-Encoding: chunked", body=b"%x\r\n%s\r\n" % (len(HTML), HTML.encode())), "ChunkedEncodingError"),
    (http("Content-Length: 9999", body=HTML.encode()), "ChunkedEncodingError"),
    (http("Content-Length: 0"), "empty"), (b"", "ConnectionError"),
    (http(f"Content-Length: {len(HTML)}", body=HTML.encode(), ctype="X: y"), "not HTML"),
    # half a compressed page, honestly measured: requests hands it over as a whole one
    (http("Content-Encoding: gzip", f"Content-Length: {len(ZIPPED) // 2}", body=ZIPPED[:len(ZIPPED) // 2]),
     "content encoding"),
    (http("Content-Encoding: br", "Content-Length: 7", body=b"\x01\x02\x03text"), "content encoding"),
    (http("Location: /elsewhere", "Content-Length: 0", status="302 Found"), "redirected"),
    (http("Location: http://[broken", "Content-Length: 0", status="302 Found"), "redirected")])
def test_what_a_real_server_can_answer(monkeypatch, answer, cause):
    read, got = over_the_wire(monkeypatch, answer, http(f"Content-Length: {len(HTML)}", body=HTML.encode()))
    assert [r.split(" HTTP")[0] for r in got] == ["GET /page0", "GET /page1"], "one GET each, whatever came back"
    assert [p.html for p in read.pages] == [HTML] * (1 if cause else 2)
    assert read.failed == (Counter({cause: 1}) if cause else Counter())


@pytest.mark.parametrize("status, cause", [("302 Found", "redirected"), ("200 OK", "too large"),
                                           ("404 No", "HTTP 404")])
def test_a_body_without_end_is_not_held_in_memory(monkeypatch, status, cause):
    """requests reads the whole body of a redirect that it was told not to follow (400 MB for a body of 200)."""
    sent = []

    def endless(conn):
        conn.sendall(http("Location: /elsewhere", "Content-Length: 60000000", status=status))
        for _ in range(60):
            conn.sendall(b"a" * 1_000_000)
            sent.append(1)
    tracemalloc.start()
    try:
        read, _got = over_the_wire(monkeypatch, endless)
        peak = tracemalloc.get_traced_memory()[1]
    finally:
        tracemalloc.stop()
    assert read.failed == Counter({cause: 1}) and len(sent) < 60 and peak < 4 * pages.MAX_PAGE_BYTES


@pytest.mark.parametrize("start", [b"HTTP/1.1 200 OK\r\nX: ", http("Content-Length: 5000")])
def test_a_server_that_goes_on_sending_slowly_is_left_and_the_next_page_is_read(monkeypatch, start):
    """TIMEOUT bounds each wait alone: a byte now and then, in the headers or the body, keeps every wait short."""
    assert pages.PAGE_S == 120
    monkeypatch.setattr(pages, "PAGE_S", 0.5)
    before = signal.getsignal(signal.SIGALRM)

    def drip(conn):
        conn.sendall(start)
        for _ in range(100):                            # ten seconds of it
            time.sleep(0.1)
            conn.sendall(b"a")
    began = time.monotonic()
    read, got = over_the_wire(monkeypatch, drip, http(f"Content-Length: {len(HTML)}", body=HTML.encode()))
    assert time.monotonic() - began < 5 and len(got) == 2
    assert read.failed == Counter({"too slow": 1}) and [p.html for p in read.pages] == [HTML]
    assert signal.getsignal(signal.SIGALRM) is before and signal.getitimer(signal.ITIMER_REAL) == (0.0, 0.0)


def test_a_page_that_takes_too_long_to_decode_is_left_too(monkeypatch):
    """The bound is on the whole of a page, its text included, and the wait is cut short wherever it is."""
    monkeypatch.setattr(pages, "PAGE_S", 0.5)
    decode = inferred_text.decode

    def slow(body, content_type):
        return time.sleep(60) if body == b"slow" else decode(body, content_type)
    monkeypatch.setattr(inferred_text, "decode", slow)
    got, _fake = go({URLS[0]: ok(b"slow"), URLS[1]: ok()}, domain(*URLS[:2]))
    assert got.failed == Counter({"too slow": 1}) and [p.url for p in got.pages] == [URLS[1]]


# ---- no address in a line -------------------------------------------------------------------------------------------

def test_a_librarys_warning_with_the_address_is_not_written_and_the_logger_is_left_as_it_was(caplog, capsys,
                                                                                          monkeypatch):
    lg = logging.getLogger("urllib3")
    handler = logging.StreamHandler(io.StringIO())
    monkeypatch.setattr(lg, "handlers", [handler])
    monkeypatch.setattr(lg, "propagate", True)
    fake = Fake({URLS[0]: ok(), URLS[1]: requests.ConnectionError(URLS[1])})

    def get(url, **kw):
        logging.getLogger("urllib3.connectionpool").warning("Failed to parse headers (url=%s)", url)
        return fake(url, **kw)
    with caplog.at_level(logging.INFO):
        got = pages.read(domain(), now=lambda: T0, get=get, pause=lambda s: None)
        with pytest.raises(ZeroDivisionError):
            pages.read(domain(), now=lambda: 1 / 0, get=get, pause=lambda s: None)
    out = capsys.readouterr()
    assert got.failed == Counter({"ConnectionError": 1, "HTTP 404": 1})
    assert HOST not in caplog.text + out.out + out.err + handler.stream.getvalue()
    assert lg.handlers == [handler] and lg.propagate is True


def test_the_module_holds_no_address_and_prints_nothing():
    """753 item 6: no candidate domain is named by a session."""
    src = MODULE.read_text(encoding="utf-8")
    assert not re.findall(r"(?i)\b(?:https?|ftp)://[a-z0-9]", src)
    assert not re.findall(r"(?i)\b[a-z0-9-]+\.(?:com|net|org|ca|co|io|news|tv|info|biz|us|uk|test|invalid)\b", src)
    called = {n.func.id for n in ast.walk(ast.parse(src)) if isinstance(n, ast.Call) and isinstance(n.func, ast.Name)}
    assert "print" not in called
