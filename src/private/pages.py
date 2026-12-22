"""
THE PAGE FETCHER OF THE READER (lane inferred-layer, PR 2; ARCHITECT addenda 375 item 2(i), 634 items 2(b) and 2(g) and
753 item 6; docs/specs/inferred-layer.md sections 1.1, 3.2 and 5): the fixed pages of ONE listed domain, each asked for
once, and what came back.

- 634 item 2(g): "THE FIXED LIST, fetched by the reader." So a page address comes from a line of domains.json and from
  nowhere else: no link of a page is followed, no address is made here, and none has a default. The list ships EMPTY
  (753 item 6), so nothing is fetched until the architect lists a domain.
- ONE GET PER PAGE PER RUN (375 item 2(i): "one fetch per page per run"): no retry, and no redirect followed, because
  the address it leads to is not one the ruling was given on. The User-Agent is the honest one that the terms phase
  asks robots.txt about (terms.READER_USER_AGENT).
- THE SESSION READS NOTHING OF THE MACHINE'S OWN: with trust_env off, no entry of a netrc file becomes a login and no
  proxy variable reroutes the request.
- A PAGE IS WHOLE OR IT IS A FAILURE. What is not a 200 answer of HTML, is empty, is larger than MAX_PAGE_BYTES, is
  shorter than the length it states or breaks off inside its chunks is dropped whole and counted by its cause; nothing
  is cut to fit, and a page past the caller's own limit is counted as not asked for. The one break that cannot be seen
  is that of an answer that states neither a length nor chunks: its end is wherever the server stopped.
- THE PAGE IS ASKED FOR UNCOMPRESSED, and an answer in any content encoding is a failure. requests would hand over an
  encoding it does not know as the page's own text, and the half of a compressed page as a whole one, and an older
  urllib3 unpacks a small body to hundreds of megabytes before a byte of it can be counted.
- A PAGE HAS PAGE_S SECONDS IN ALL, from its request to its shown time, because TIMEOUT bounds each wait on the socket
  and not their sum: a server that sends a byte now and then would hold the domain's lock until the unit is stopped,
  and the other pages would go unread. The bound is SIGALRM, so read() belongs to the main thread.
- NO ADDRESS IN A MESSAGE OR A LOG LINE. A cause is a fixed word, an HTTP status or an exception's class name, never its
  text, which holds the address. urllib3 logs a header it cannot parse with the address too, so its logger is silent
  while the pages are read.

This module keeps nothing: the caller holds the domain's lock, writes each payload (writer.write_payload) and trims.
"""
from __future__ import annotations

import hashlib
import logging
import signal
import time
from collections import Counter
from contextlib import contextmanager
from dataclasses import dataclass, field

import requests

from src.private import domains, inferred_text, register, store, terms

MAX_PAGE_BYTES = 5_000_000                             # of one page
CHUNK_BYTES = 16_384
TIMEOUT = (10, 30)                                     # seconds to connect, and for each wait on the socket after it
PAGE_S = 120                                           # for one page in all: asked for, read, decoded, its time found
PAUSE_S = 2                                            # between two pages, which are always of one host
HTML_TYPES = ("text/html", "application/xhtml+xml")

# The causes of a page that was not read, beside "HTTP <status>" and an exception's class name.
REDIRECTED, NOT_HTML, TOO_LARGE, EMPTY = "redirected", "not HTML", "too large", "empty"
ENCODED, BROKE_OFF, TOO_SLOW = "content encoding", "broke off", "too slow"


@dataclass(frozen=True)
class Page:
    """One page as it was read, whole."""
    url: str                                           # the list's own spelling of it, which is what was sent
    body: bytes = field(repr=False)
    html: str = field(repr=False)                      # the body decoded as the terms phase decodes a page
    sha256: str                                        # of body, as writer.write_payload will name it
    fetched_at: str                                    # UTC ISO, read right after the answer
    shown_published_at: str | None                     # the page's own publication time by the line's one rule
    shown_time_rule: str
    shown_cause: str | None                            # why it is None (law 4)


@dataclass(frozen=True)
class PagesRead:
    """What one read of a domain gave: asked == len(pages) + the sum of failed."""
    pages: tuple[Page, ...]                            # in the list's order
    failed: Counter                                    # by cause
    asked: int                                         # the GETs sent
    not_asked: int = 0                                 # the line's pages past max_pages


def _check(domain: domains.Domain, max_pages) -> None:
    """Every refusal comes before any request: the line's own rules again (domains.py), so that a Domain made by hand
    reads no other host and no page twice."""
    why = domains._host_refusal(domain.host) or domains._pages_refusal(list(domain.pages), domain.host)
    if why:
        raise store.Refused(f"the domain's line is not one the list could hold: {why}; nothing is fetched")
    if domain.shown_time_rule not in domains.SHOWN_TIME_RULES:
        raise store.Refused("the domain's shown-time rule is not one of the list's; nothing is fetched")
    if max_pages is not None and (type(max_pages) is not int or max_pages < 0):
        raise store.Refused("the most pages to ask for is not a whole number of 0 or more; nothing is fetched")


def _header(headers: dict, name: str) -> str:
    return next((str(v) for k, v in headers.items() if str(k).lower() == name), "").strip().lower()


class _Late(BaseException):
    """PAGE_S is over. Not an Exception, so that no handler of requests' or of _get's takes it for a failed read."""


@contextmanager
def _within(seconds: float):
    """_Late is raised in what is run here once `seconds` are over; a wait on a socket is interrupted too."""
    def late(*_):
        raise _Late
    before = signal.signal(signal.SIGALRM, late)
    try:
        signal.setitimer(signal.ITIMER_REAL, seconds)
        yield
    finally:
        signal.setitimer(signal.ITIMER_REAL, 0)
        signal.signal(signal.SIGALRM, before)


def _get(get, url: str) -> tuple[bytes | None, dict, str | None]:
    """One GET: (the whole body, the headers, None), or (None, {}, the cause). The body of an answer that is not wanted
    is not read."""
    try:
        answer = get(url, headers={"User-Agent": terms.READER_USER_AGENT, "Accept-Encoding": "identity"},
                     timeout=TIMEOUT, allow_redirects=False, stream=True)
        try:
            if 300 <= answer.status_code < 400:
                return None, {}, REDIRECTED
            if answer.status_code != 200:
                return None, {}, f"HTTP {answer.status_code}"
            headers = dict(answer.headers)
            if _header(headers, "content-type").split(";")[0].strip() not in HTML_TYPES:
                return None, {}, NOT_HTML
            if _header(headers, "content-encoding") not in ("", "identity"):
                return None, {}, ENCODED
            body = bytearray()
            for chunk in answer.iter_content(CHUNK_BYTES):
                body += chunk
                if len(body) > MAX_PAGE_BYTES:
                    return None, {}, TOO_LARGE
            length = _header(headers, "content-length")
            if length.isdigit() and len(body) < int(length):       # urllib3 before 2 does not look
                return None, {}, BROKE_OFF
            return (bytes(body), headers, None) if body else (None, {}, EMPTY)
        finally:
            answer.close()
    except Exception as e:                             # noqa: BLE001 - a page not read is counted, and ends no run
        return None, {}, type(e).__name__


@contextmanager
def _urllib3_silent():
    """Its warnings name the address, so none is written while the pages are read; the logger is then as it was."""
    lg = logging.getLogger("urllib3")
    handlers, propagate = lg.handlers[:], lg.propagate
    lg.handlers[:], lg.propagate = [logging.NullHandler()], False
    try:
        yield
    finally:
        lg.handlers[:], lg.propagate = handlers, propagate


def _page(get, url: str, rule: str, now, probe) -> tuple[Page | None, str | None]:
    """One page asked for, decoded and its shown time read: (the page, None), or (None, the cause)."""
    body, headers, cause = _get(get, url)
    if cause:
        return None, cause
    fetched_at = register.utc_stamp(now(), "the time a page was fetched")
    html = terms._decoded(probe, body, headers)[0]
    shown, why = inferred_text.shown_time(html, rule)
    return Page(url, body, html, hashlib.sha256(body).hexdigest(), fetched_at, shown, rule, why), None


def read(domain: domains.Domain, *, now, get=None, pause=None, max_pages=None) -> PagesRead:
    """Ask for each of the domain's pages once, in the list's order, PAUSE_S apart, and give what was read.

    `now` is a callable that gives an aware time; it is read once for each page read, right after its answer. `get` is
    a requests session's get by default; a test's own takes (url, headers=, timeout=, allow_redirects=, stream=) and
    answers with .status_code, .headers, .iter_content(size) and .close(). `pause` is time.sleep by default. Past
    `max_pages` nothing is asked for, and what is left is counted. store.Refused comes before any request, except for a
    `now` that gives no offset."""
    _check(domain, max_pages)
    probe = terms._probe()                             # its decode(), and its refusal, before anything is fetched
    if get is None:
        with requests.Session() as session:
            session.trust_env = False
            # Told not to follow a redirect, requests still reads its whole body to work out where it leads.
            session.get_redirect_target = lambda answer: None
            return read(domain, now=now, get=session.get, pause=pause, max_pages=max_pages)
    pause = time.sleep if pause is None else pause
    urls = domain.pages[:max_pages]
    pages, failed = [], Counter()
    with _urllib3_silent():
        for n, url in enumerate(urls):
            if n:
                pause(PAUSE_S)
            try:
                with _within(PAGE_S):
                    page, cause = _page(get, url, domain.shown_time_rule, now, probe)
            except _Late:
                page, cause = None, TOO_SLOW
            if cause:
                failed[cause] += 1
            else:
                pages.append(page)
    return PagesRead(tuple(pages), failed, len(urls), len(domain.pages) - len(urls))
