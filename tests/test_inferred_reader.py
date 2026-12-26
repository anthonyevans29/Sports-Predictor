"""THE TIMED READER, ONE RUN FOR ONE DOMAIN (lane inferred-layer, PR 2; addendum 634 items 2(e), 2(h), 2(l), 4(b),
4(h) and 4(i); docs/specs/inferred-layer.md sections 1.1, 4, 5 and 6). src/private/reader.py, with the real modules
under it on real throwaway stores under tmp_path. Only the GET, the provider's send, the games and the clock are
stand-ins: no network, invented names, example.test.

Pins: every refusal comes before any fetch; the declared start; which games are due, and a slot asked once; one fetch
for the run; the order manifest, reservation, request; what each game became; the caps; a provider that does not answer;
a write that fails after a call; a run that is stopped; no name and no page's text in what is printed or receipted."""
import fcntl
import json
import logging
import os
import re
import signal
import sqlite3
from collections import Counter
from dataclasses import replace
from datetime import date, datetime, timedelta, timezone
from types import SimpleNamespace

import pytest

from src.availability.inferred_nhl import Game, LeftOut, Pool
from src.private import call, inferred_text, ledger, provider_claude, reader, writer
from src.private import request as rq
from src.private import schema as ps
from src.private import store as st
from src.private.provider_claude import Reply

SOURCE, HOST = "example_news", "www.example.test"
URLS = tuple(f"https://{HOST}/hockey/{name}" for name in ("goalies", "notes"))
ELEMENT, MODEL = "nhl_starting_goalie", "example-model-1"
PROMPT = rq.load_prompt("prompts/nhl_goalie/v1.md")
LINEAGE = writer.lineage(ELEMENT, SOURCE, MODEL, PROMPT.sha256, rq.builder_version("claude"))
NOW = datetime(2026, 12, 22, 21, 20, tzinfo=timezone.utc)
SHOWN = "2026-12-22T15:30:00Z"
KEY_VALUE = "INVENTED-CREDENTIAL-VALUE"
HOME_GOALIE, AWAY_GOALIE = "Quillon Zebrowski", "Oswin Thackeray"
WORDS = "Thistledown"                                       # stands in every page, in a paragraph that is kept


def html(*paragraphs, shown=SHOWN):
    meta = f'<meta property="article:published_time" content="{shown}">' if shown else ""
    return f"<html><head>{meta}</head><body>{''.join(f'<p>{p}</p>' for p in paragraphs)}</body></html>"


PAGE = html(f"{HOME_GOALIE} starts tonight, {WORDS} says.", "The rink has new boards.",
            f"{AWAY_GOALIE} is the likely goalie for the visitors.", f"{HOME_GOALIE} has -150 odds.")


def game(n, minutes, start=None):
    start = start or NOW + timedelta(minutes=minutes)
    return Game(key=f"api_hockey:{n}", home="Home Harriers", away="Away Albatrosses", home_provider_id="101",
                away_provider_id="202", start=start, start_utc=start.strftime("%Y-%m-%dT%H:%M:%SZ"),
                date_et=date(2026, 12, 22), provider_ids={"api_hockey": str(n)}, external_ids={"api_hockey": n})


def answer(status="stated", confidence=0.8, page=1, shown=SHOWN):
    """The provider's text: the same status for both sides."""
    side = {"status": status, "confidence": confidence, "evidence": [{"page": page, "shown_time": shown}]}
    return json.dumps({"sides": [
        {**side, "side": "home", "name_as_printed": HOME_GOALIE, "name_initial_surname": "Q. Zebrowski"},
        {**side, "side": "away", "name_as_printed": AWAY_GOALIE, "name_initial_surname": "O. Thackeray"}]})


def answered(text=None, tokens=(1_000, 200)):
    return Reply(None, None, answer() if text is None else text, *tokens, model=MODEL, stop_reason="end_turn")


NO_COUNTS = Reply("failed", "no answer (ConnectionError)")
WITH_COUNTS = Reply("failed", "stopped: max_tokens", None, 900, 4_096)


class Answer:
    """What pages.read takes of a requests answer."""

    def __init__(self, body, status=200):
        self.status_code, self.headers, self.body = status, {"Content-Type": "text/html"}, body.encode()

    def iter_content(self, _size):
        yield self.body

    def close(self):
        pass


OFF = (LeftOut("api_hockey:77", "2026-12-23T00:00:00Z", "status postponed"),)


class Inputs:
    """The element's plug, over a list of games."""
    element, prompt_file = ELEMENT, "prompts/nhl_goalie/v1.md"

    def __init__(self, world):
        self.world, self.asked = world, []

    def games_between(self, first, last):
        self.asked.append((first, last))
        return tuple(g for g in self.world.games if first <= g.start <= last), OFF

    def pool(self, g, before):
        self.world.on_pool(g, before)
        return Pool(("Q. Zebrowski", "O. Thackeray"), Counter({"tied to no club": 2}))


class World:
    """The stand-ins, and what a run did to them."""

    def __init__(self, priv, tmp_path):
        self.priv, self.t, self.games, self.replies = priv, NOW, [game(1, 100)], []
        self.pages = {u: Answer(PAGE) for u in URLS}
        self.caps = {ledger.CALLS_NAME: "40", ledger.TOKENS_NAME: "1000000"}
        self.fetched, self.sent, self.lines, self.printed, self.last = [], [], [], [], None
        self.inputs, self.on_send, self.on_pool, self.on_get = Inputs(self), lambda: None, lambda *a: None, lambda: None
        self.key = provider_claude.Key(KEY_VALUE)
        self.domains, self.register = tmp_path / "domains.json", tmp_path / "register.json"
        self.domains.write_text(json.dumps({"version": 1, "domains": [{
            "source": SOURCE, "host": HOST, "pages": list(URLS), "shown_time_rule": "meta:article:published_time",
            "terms_ruling": "addendum 1 item 1", "terms_receipt_sha256": "a" * 64}]}))
        self.declare({LINEAGE: {"declared_start": "2026-12-01T00:00:00Z"}})

    def declare(self, lineages, elements=None):
        elements = {ELEMENT: {"sample": 300, "margin": 0.1}} if elements is None else elements
        self.register.write_text(json.dumps({"version": 1, "elements": elements, "lineages": lineages}))

    def get(self, url, **_):
        self.fetched.append(url)
        self.on_get()
        return self.pages[url]

    def send(self, body, key, model):
        self.sent.append(SimpleNamespace(body=body, key=key, model=model))
        self.on_send()
        return self.replies.pop(0) if self.replies else answered()

    def run(self, **over):
        before = set(self.files())
        code = reader.run(SOURCE, self.inputs, **{**dict(
            now=lambda: self.t, get=self.get, send=self.send, key=self.key, pause=lambda _s: None,
            domains_path=self.domains, register_path=self.register, caps_get=self.caps.get,
            write_receipt=self.lines.append, say=self.printed.append), **over})
        self.last = next(iter(set(self.files()) - before), None)
        return code

    # ---- what a run left ----

    def rows(self, source, table):
        con = sqlite3.connect(self.priv / source / "store.db")
        con.row_factory = sqlite3.Row
        try:
            return [dict(r) for r in con.execute(f"SELECT * FROM {table} ORDER BY id")]
        finally:
            con.close()

    def calls(self, kind):
        return [r for r in self.rows(ps.LEDGER_SOURCE, "inferred_calls") if r["row_kind"] == kind]

    def outcomes(self):
        return [r["outcome"] for r in self.calls("settlement")]

    def claims(self):
        return self.rows(SOURCE, "inferred_assertions")

    def files(self):
        return sorted((self.priv / SOURCE / "receipts").glob("*"))

    def receipt(self):
        """The last run's own file."""
        return json.loads(self.last.read_text())

    def became(self):
        return [(g["game"].split(":")[1], g["bucket"], g["became"]) for g in self.receipt()["games"]]

    def text(self):
        return "\n".join(self.printed)


@pytest.fixture
def world(tmp_path, monkeypatch):
    """A private folder (0700) under tmp_path with an empty ledger and one empty inferred store; no host.env, no .env
    and no credential is read. Whatever a test does, the run must leave none of its files open."""
    c = st._hosting("sp_common")
    monkeypatch.setattr(c, "HOST_ENV", tmp_path / "no-host.env")
    monkeypatch.setattr(c, "_DOTENV_CACHE", {})
    monkeypatch.setenv("SP_BACKUP_DIR", str(tmp_path / "backups"))
    for name in (st.HELD_ENV, ledger.CALLS_NAME, ledger.TOKENS_NAME, "CREDENTIALS_DIRECTORY"):
        monkeypatch.delenv(name, raising=False)
    root = tmp_path / "private"
    root.mkdir()
    os.chmod(root, 0o700)
    monkeypatch.setenv("SP_PRIVATE_DIR", str(root))
    st.init_store(ps.LEDGER_SOURCE, "ledger", root=root)
    st.init_store(SOURCE, "inferred", root=root)
    yield World(root, tmp_path)
    assert open_files(root) == []


def open_files(root):
    """This process's open files under the private folder: a lock or a store not let go, however the run ended. Read
    where the system lists them (Linux: the host and CI), else none."""
    held = []
    for fd in os.listdir("/proc/self/fd") if os.path.isdir("/proc/self/fd") else ():
        try:
            held.append(os.readlink(f"/proc/self/fd/{fd}"))
        except OSError:                                     # the listing's own descriptor, closed by now
            pass
    return [p for p in held if p.startswith(str(root))]


def lock_is_free(world):
    with st.source_lock(SOURCE, world.priv):
        return True


# ---- one run, whole ------------------------------------------------------------------------------------------------

def test_one_game_read_asked_stored_settled_and_receipted(world):
    world.on_send = lambda: setattr(world, "t", world.t + timedelta(minutes=1))
    assert world.run() == 0
    assert world.fetched == list(URLS) and len(world.sent) == 1
    assert (world.sent[0].key, world.sent[0].model) == (world.key, MODEL)
    (r,), (s,) = world.calls("reservation"), world.calls("settlement")
    assert (r["element"], r["domain"], r["provider"], r["model"]) == (ELEMENT, SOURCE, "claude", MODEL)
    assert json.loads(r["games"]) == [{"bucket": "LATE", "game": "api_hockey:1", "sides": ["home", "away"]}]
    assert r["bound_tokens"] == len(world.sent[0].body) + PROMPT.overhead_tokens + PROMPT.max_tokens
    assert (s["call_id"], s["outcome"], s["input_tokens"], s["output_tokens"]) == (r["call_id"], "answered", 1000, 200)
    claims = world.claims()
    assert [(c["side"], c["status_word"], c["fetched_at"], c["lineage"]) for c in claims] == [
        (side, "stated", "2026-12-22T21:20:00Z", LINEAGE) for side in ("home", "away")]
    assert {c["call_id"] for c in claims} == {r["call_id"]} and re.fullmatch("[0-9a-f]{32}", r["call_id"])
    assert world.lines == [{"kind": "inferred-read", "source": SOURCE, "exit": 0, "due": 1, "calls": 1, "claims": 2,
                            "input_tokens": 1000, "output_tokens": 200, "open": 0}]
    doc = world.receipt()
    assert doc["games"] == [{"game": "api_hockey:1", "start": "2026-12-22T23:00:00Z", "bucket": "LATE",
                             "became": "answered"}]
    assert doc["games_left_out"] == [{"game": "api_hockey:77", "start": "2026-12-23T00:00:00Z",
                                      "cause": "status postponed"}]
    assert (doc["started_at"], doc["ended_at"]) == ("2026-12-22T21:20:00Z", "2026-12-22T21:21:00Z")
    assert (doc["ended"], doc["pages_asked"], doc["pages_read"], doc["lineage"]) == ("done", 2, 2, LINEAGE)
    assert doc["day"] == {"calls": [1, 40], "tokens": [1200, 1_000_000]}
    assert doc["pool_rows_left_out"] == {"tied to no club": 2}
    assert doc["trim"] == {"pages handed": 2, "paragraphs kept": 4, "paragraphs dropped for a market word": 2,
                           "paragraphs about something else": 2}
    assert {k: v for k, v in doc.items() if k in world.lines[0]} == world.lines[0]
    assert lock_is_free(world)


def test_what_is_printed(world):
    world.games = [game(1, 100), game(2, 300), game(3, 200)]
    world.pages[URLS[1]] = Answer("", status=404)
    world.replies = [answered(answer(confidence=2)), answered()]
    assert world.run() == 0
    assert world.printed == [
        "  call 1, LATE: no_evidence, 1000 tokens in, 200 out",
        "  call 2, MORNING: answered, 1000 tokens in, 200 out",
        "inferred-read example_news: done (exit 0)",
        f"  lineage: {LINEAGE}",
        "  games in MORNING: 1 (answered 1)",
        "  games in LATE: 1 (no_evidence 1)",
        "  games in no bucket: 1",
        "  games left out: status postponed 1",
        "  pages: 2 asked, 1 read",
        "  pool rows left out: tied to no club 4",
        "  pages failed: HTTP 404 1",
        "  trim: pages handed 2, paragraphs about something else 2, paragraphs dropped for a market word 2, "
        "paragraphs kept 4",
        "  calls with no answer: none",
        "  claims refused: confidence 2",
        "  calls: 2, 0 of them at their bound; 2000 tokens in, 400 out; claims stored: 2",
        "  the UTC day's use: 2 of 40 calls, 2400 of 1000000 tokens"]


def test_the_order_is_the_manifest_then_the_reservation_then_the_request(world, monkeypatch):
    """Spec 1.1: "a call's observations and its manifest are committed to the domain's store BEFORE its reservation row
    (§6) and before the request is sent." """
    seen = []

    def look(when):
        seen.append((when, len(world.rows(SOURCE, "inferred_call_inputs")), len(world.calls("reservation")),
                     len(world.calls("settlement")), len(world.claims())))
    write, claim = writer.write_manifest, writer.write_claims

    def manifest(*a, **k):
        look("before the manifest")
        ids = write(*a, **k)
        look("after the manifest")
        return ids

    def claims(*a, **k):
        look("the claims")
        return claim(*a, **k)
    monkeypatch.setattr(writer, "write_manifest", manifest)
    monkeypatch.setattr(writer, "write_claims", claims)
    world.on_send = lambda: look("the request")
    assert world.run() == 0
    look("the end")
    assert seen == [("before the manifest", 0, 0, 0, 0), ("after the manifest", 3, 0, 0, 0),
                    ("the request", 3, 1, 0, 0), ("the claims", 3, 1, 0, 0), ("the end", 3, 1, 1, 2)]


def test_the_stored_rows_reproduce_the_request_that_was_sent(world):
    world.pages[URLS[1]] = Answer(html(f"The goalie notes by {WORDS} \u00e9t\u00e9.", shown=None))
    assert world.run() == 0
    facts = next(r for r in world.rows(SOURCE, "inferred_call_inputs") if r["row_kind"] == "facts")
    observations = {o["id"]: o for o in world.rows(SOURCE, "inferred_observations")}
    handed = [observations[r["observation_id"]] for r in sorted(
        (r for r in world.rows(SOURCE, "inferred_call_inputs") if r["row_kind"] == "observation"),
        key=lambda r: r["position"])]
    assert [(o["page_url"], o["shown_published_at"], o["shown_time_rule"], o["trim_version"]) for o in handed] == [
        (url, shown, "meta:article:published_time", inferred_text.text_version())
        for url, shown in zip(URLS, (SHOWN, None))]
    again = rq.build(PROMPT, rq.GameFacts("Home Harriers", "Away Albatrosses", facts["start_time"], "2026-12-22"),
                     [rq.PageText(o["text"], o["shown_published_at"]) for o in handed], MODEL, "claude")
    assert again.sha256 == facts["request_body_sha256"] and again.body == world.sent[0].body
    assert (facts["max_tokens"], facts["builder_version"]) == (PROMPT.max_tokens, rq.builder_version("claude"))


def test_the_element_is_the_plugs_own(world):
    """375 item 2(j): "EVERY PART IS A PLUG"."""
    world.inputs.element = other = "another_element"
    lineage = writer.lineage(other, SOURCE, MODEL, PROMPT.sha256, rq.builder_version("claude"))
    world.declare({lineage: {"declared_start": "2026-12-01T00:00:00Z"}}, {other: {"sample": 1, "margin": 1}})
    assert world.run() == 0
    assert [r["element"] for r in world.calls("reservation")] == [other]
    assert {(c["element"], c["lineage"]) for c in world.claims()} == {(other, lineage)}
    assert world.run() == 0 and world.became() == [("1", "LATE", "already asked")]


def test_the_pages_are_fetched_once_and_kept_once_for_all_the_runs_games(world):
    world.games = [game(1, 100), game(2, 110)]
    world.pages[URLS[1]] = Answer(PAGE + "<p>More goalie news.</p>")
    assert world.run() == 0
    assert world.fetched == list(URLS) and len(world.sent) == 2
    kept = sorted(p.relative_to(world.priv).as_posix() for p in (world.priv / SOURCE / "payloads").rglob("*.html"))
    assert len(kept) == 2 and all(p.startswith(f"{SOURCE}/payloads/2026-12-22/") for p in kept)
    observations = world.rows(SOURCE, "inferred_observations")
    assert len(observations) == 4 and sorted({o["payload_path"] for o in observations}) == kept


def test_a_payload_is_kept_under_its_own_fetch_date_and_the_pool_is_read_as_of_now(world):
    world.t = datetime(2026, 12, 22, 23, 59, tzinfo=timezone.utc)
    world.games, asked = [game(1, 0, world.t + timedelta(minutes=100))], []
    world.on_get = lambda: setattr(world, "t", world.t + timedelta(minutes=1))
    world.on_pool = lambda g, before: asked.append((g.key, before))
    assert world.run() == 0
    assert asked == [("api_hockey:1", datetime(2026, 12, 23, 0, 1, tzinfo=timezone.utc))]
    assert [p.name for p in (world.priv / SOURCE / "payloads").iterdir()] == ["2026-12-23"]


# ---- what is refused, before any fetch -----------------------------------------------------------------------------

def _two_models(world):
    other = writer.lineage(ELEMENT, SOURCE, "example-model-2", PROMPT.sha256, rq.builder_version("claude"))
    world.declare({k: {"declared_start": "2026-12-01T00:00:00Z"} for k in (LINEAGE, other)})


def _model_the_plug_refuses(world):
    lineage = writer.lineage(ELEMENT, SOURCE, "example model/1", PROMPT.sha256, rq.builder_version("claude"))
    world.declare({lineage: {"declared_start": "2026-12-01T00:00:00Z"}})


def _not_migrated(world, source):
    con = sqlite3.connect(world.priv / source / "store.db")
    con.execute("DROP TRIGGER trg_private_private_migrations_no_delete")
    con.execute("DELETE FROM private_migrations")
    con.commit()
    con.close()


REFUSALS = {
    "not on the list": (lambda w: w.domains.write_text('{"version": 1, "domains": []}'), "is not on the domain list"),
    "no calls cap": (lambda w: w.caps.pop(ledger.CALLS_NAME), "SP_INFERRED_DAILY_CALLS is unset"),
    "no tokens cap": (lambda w: w.caps.pop(ledger.TOKENS_NAME), "SP_INFERRED_DAILY_TOKENS is unset"),
    "no domain store": (lambda w: (w.priv / SOURCE).rename(w.priv / "elsewhere"), "no store 'example_news'"),
    "no ledger": (lambda w: (w.priv / ps.LEDGER_SOURCE).rename(w.priv / "elsewhere"), "no store 'inferred_calls'"),
    "ledger not migrated": (lambda w: _not_migrated(w, ps.LEDGER_SOURCE), "the store 'inferred_calls' is not migrated"),
    "no register": (lambda w: w.register.unlink(), "there is no register yet"),
    "no written gate": (lambda w: w.declare({LINEAGE: {"declared_start": "2026-12-01T00:00:00Z"}}, {}),
                        "carries no element"),
    "no prompt": (lambda w: setattr(w.inputs, "prompt_file", "prompts/none.md"), "the prompt prompts/none.md cannot"),
    "no declared start": (lambda w: w.declare({LINEAGE: {}}), "no declared start is written for this lineage"),
    "two models declared": (_two_models, "the register declares 2 models for this lineage"),
    "a model the plug refuses": (_model_the_plug_refuses, "the model must be named"),
    "no key": (lambda w: setattr(w, "key", None), "CREDENTIALS_DIRECTORY is unset"),
    "the games cannot be read": (lambda w: setattr(w.inputs, "games_between", _refuse), "the database is not read")}


def _refuse(*_a, **_k):
    raise st.Refused("the database is not read")


@pytest.mark.parametrize("case", REFUSALS)
def test_a_refused_run_fetches_nothing_sends_nothing_and_says_why(world, case):
    spoil, why = REFUSALS[case]
    before = (world.priv / ps.LEDGER_SOURCE / "store.db").read_bytes()
    spoil(world)
    assert world.run() == 2
    assert world.fetched == world.sent == []
    (line,) = world.lines
    assert why in line.pop("refused")
    assert line == {"kind": "inferred-read", "source": SOURCE, "exit": 2, "due": 0, "calls": 0, "claims": 0,
                    "input_tokens": 0, "output_tokens": 0, "open": 0}
    (said,) = world.printed
    assert said.startswith("REFUSED: inferred-read 'example_news': ") and why in said
    if "ledger" not in case:
        assert (world.priv / ps.LEDGER_SOURCE / "store.db").read_bytes() == before
    if "no domain" not in case:
        assert world.files() == [] and lock_is_free(world)


def test_a_store_that_does_not_record_every_private_migrate_file_is_refused(world, monkeypatch):
    """Spec 4: "every writer but `private-init` refuses if `<source>/` or a migrated `store.db` is absent"."""
    monkeypatch.setattr(st, "migrate_files", lambda: ["migrate_private_0001.py", "migrate_private_0002.py"])
    assert world.run() == 2 and world.fetched == []
    assert "the store 'example_news' is not migrated" in world.lines[0]["refused"]


@pytest.mark.parametrize("source", [ps.LEDGER_SOURCE, SOURCE])
def test_a_store_left_by_a_crash_inside_a_commit_does_not_refuse_every_later_run(world, crash_inside_a_commit, source):
    crash_inside_a_commit(world.priv / source / "store.db")
    assert world.run() == 0
    assert len(world.calls("reservation")) == 1 and world.outcomes() == ["answered"]


def test_a_held_lock_refuses_the_run_and_no_store_is_looked_for_first(world):
    """Spec 4: "writers take the lock non-blocking and refuse if it is held"; the stores are looked for after it."""
    (world.priv / SOURCE).rename(world.priv / "elsewhere")
    with st.source_lock(SOURCE, world.priv):
        assert world.run() == 2
    assert "is held by another process" in world.lines[0]["refused"] and world.fetched == []


def test_the_lock_is_held_to_the_end_of_the_run(world):
    held = []

    def look():
        with pytest.raises(st.Refused, match="is held"), st.source_lock(SOURCE, world.priv):
            pass
        held.append(True)
    world.on_get = world.on_send = look
    assert world.run() == 0 and len(held) == 3


def test_the_private_folder_unset_is_a_refusal(world, monkeypatch):
    monkeypatch.delenv("SP_PRIVATE_DIR")
    assert world.run() == 2 and "SP_PRIVATE_DIR is unset" in world.lines[0]["refused"]


def test_the_key_comes_from_the_credential_and_is_what_the_call_is_sent_with(world, monkeypatch, tmp_path):
    (tmp_path / "anthropic-api-key").write_text(KEY_VALUE + "\n")
    monkeypatch.setenv("CREDENTIALS_DIRECTORY", str(tmp_path))
    world.key = None
    assert world.run() == 0
    assert world.sent[0].key.header() == f"Bearer {KEY_VALUE}"


def test_the_call_is_the_plugs_own_where_no_stand_in_is_given(world, monkeypatch):
    monkeypatch.setattr(provider_claude, "send", world.send)
    assert world.run(send=None) == 0 and len(world.sent) == 1


# ---- the declared start --------------------------------------------------------------------------------------------

def test_a_run_before_the_declared_start_does_nothing(world):
    """634 item 4(i): "The timer refuses a game before it." 376 item 2(d): "the pilot's scored series starts only at its
    declared start"."""
    world.declare({LINEAGE: {"declared_start": "2026-12-22T21:20:01Z"}})
    assert world.run() == 0
    assert world.inputs.asked == world.fetched == world.sent == []
    assert (world.receipt()["ended"], world.receipt()["games"]) == ("before the declared start", [])
    assert "inferred-read example_news: before the declared start (exit 0)" in world.printed


def test_the_series_starts_at_the_declared_start_itself(world):
    world.declare({LINEAGE: {"declared_start": "2026-12-22T16:20:00-05:00"}})
    assert world.run() == 0 and len(world.sent) == 1


# ---- which games are due -------------------------------------------------------------------------------------------

def test_the_two_reads_by_the_clock_both_ends_included(world):
    """634 item 4(b): "MORNING, from 12 hours to 4 hours before; LATE, from 120 minutes to 45 minutes before." The first
    is asked for from eight and a half hours before (spec 7.3: "a morning read at T-8h")."""
    leads = (44, 45, 120, 121, 239, 240, 510, 511)
    world.games = [game(m, m) for m in leads]
    assert world.run() == 0
    assert world.inputs.asked == [(NOW + timedelta(minutes=45), NOW + timedelta(minutes=510))]
    assert [(n, b) for n, b, _ in world.became()] == [("45", "LATE"), ("120", "LATE"), ("240", "MORNING"),
                                                      ("510", "MORNING")]
    assert world.receipt()["games_in_no_bucket"] == 2


def test_the_hourly_runs_ask_about_an_evening_game_near_eight_hours_and_again_near_ninety_minutes(world):
    """Spec 7.3: "a morning read at T-8h and a late read at T-90". The timer's own hours, walked for one game: asked at
    the bucket's first hour, the morning read would be more than 11 hours ahead of it, and is asked for once."""
    for minute in (0, 7, 20, 21, 30, 59):
        start = datetime(2026, 12, 23, 0, minute, tzinfo=timezone.utc)
        world.games, asked = [game(minute + 1, 0, start)], []
        for hour in range(11, 24):                          # 11:20 to 23:20 UTC
            world.t = datetime(2026, 12, 22, hour, 20, tzinfo=timezone.utc)
            assert world.run() == 0
            asked += [(bucket, (start - world.t).total_seconds() / 60) for _, bucket, became in world.became()
                      if became == "answered"]
        assert [bucket for bucket, _ in asked] == ["MORNING", "LATE"], start
        assert 450 < asked[0][1] <= 510 and 60 < asked[1][1] <= 120, asked


def test_a_game_moved_after_it_was_asked_about_is_not_asked_again_for_that_read(world):
    """634 item 2(l): no retry. The receipt keeps the start as it stood when the game was asked about."""
    world.games = [game(1, 300)]
    assert world.run() == 0 and world.receipt()["games"][0]["start"] == "2026-12-23T02:20:00Z"
    world.games = [game(1, 420)]
    assert world.run() == 0
    assert world.became() == [("1", "MORNING", "already asked")] and len(world.sent) == 1
    assert world.receipt()["games"][0]["start"] == "2026-12-23T04:20:00Z"


def test_the_soonest_start_is_asked_first_whatever_order_the_games_come_in(world):
    world.games = [game(3, 500), game(2, 110), game(1, 60)]
    assert world.run() == 0
    assert [json.loads(r["games"])[0]["game"] for r in world.calls("reservation")] == [
        "api_hockey:1", "api_hockey:2", "api_hockey:3"]


def test_nothing_due_is_no_fetch(world):
    world.games = [game(1, 200)]
    assert world.run() == 0
    assert world.fetched == world.sent == [] and world.receipt()["ended"] == "nothing due"
    assert world.lines[0]["due"] == 0 and world.receipt()["day"] == {"calls": [0, 40], "tokens": [0, 1_000_000]}


def test_a_slot_is_asked_once_whatever_became_of_it_and_the_other_read_is_another_slot(world):
    """634 item 2(l): "the token reservation with no retry"."""
    world.games, world.replies = [game(1, 300)], [WITH_COUNTS]
    assert world.run() == 1
    world.t += timedelta(minutes=60)                        # still 4 hours ahead: the same read
    assert world.run() == 0
    assert len(world.fetched) == 2 and len(world.sent) == 1
    assert world.became() == [("1", "MORNING", "already asked")] and world.lines[-1]["due"] == 0
    world.t += timedelta(minutes=130)
    assert world.run() == 0
    assert len(world.sent) == 2 and world.became() == [("1", "LATE", "answered")]


def test_a_bucket_left_by_the_pages_own_fetch_time_is_not_asked(world):
    """The bucket is by "the claim's fetch time against the stored start" (634 item 4(b)), which is the last page's."""
    world.games = [game(1, 46), game(2, 60)]
    world.on_get = lambda: setattr(world, "t", world.t + timedelta(minutes=1))
    world.on_send = lambda: setattr(world, "t", world.t + timedelta(minutes=30))
    assert world.run() == 0
    assert world.became() == [("1", "LATE", "out of its bucket when read"), ("2", "LATE", "answered")]
    assert len(world.calls("reservation")) == 1
    assert {c["fetched_at"] for c in world.claims()} == {"2026-12-22T21:22:00Z"}
    assert world.calls("settlement")[0]["ended_at"] == "2026-12-22T21:52:00Z"


def test_a_game_that_has_started_is_not_asked(world):
    """375 item 2(e): forward only."""
    world.games = [game(1, 50), game(2, 55), game(3, 115)]
    world.on_send = lambda: setattr(world, "t", NOW + timedelta(minutes=55))
    assert world.run() == 0
    assert [w for _, _, w in world.became()] == ["answered", "started before it was asked", "answered"]
    assert len(world.sent) == 2


# ---- the pages and their text --------------------------------------------------------------------------------------

def test_a_run_that_reads_no_page_could_not_do_its_work(world):
    world.pages = {URLS[0]: Answer("", 503), URLS[1]: Answer("", 503)}
    assert world.run() == 1
    assert world.sent == [] and world.became() == [("1", "LATE", "no page read")]
    doc = world.receipt()
    assert (doc["pages_asked"], doc["pages_read"], doc["pages_failed"]) == (2, 0, {"HTTP 503": 2})
    world.pages = {u: Answer(PAGE) for u in URLS}
    assert world.run() == 0 and len(world.sent) == 1        # no slot was taken


def test_no_text_left_is_no_call_and_takes_no_slot(world):
    """634 item 2(d): "a page with none left gives no observation"."""
    world.pages = {u: Answer(html("The rink has new boards.", "The goalie has -150 odds.")) for u in URLS}
    assert world.run() == 0
    assert world.sent == [] and world.became() == [("1", "LATE", "no text left")] and world.lines[0]["due"] == 1
    assert world.receipt()["trim"] == {"pages with no paragraph left": 2, "paragraphs about something else": 2,
                                       "paragraphs dropped for a market word": 2}
    assert world.calls("reservation") == world.rows(SOURCE, "inferred_call_inputs") == []
    world.pages = {u: Answer(PAGE) for u in URLS}
    assert world.run() == 0 and world.became() == [("1", "LATE", "answered")]


# ---- the caps ------------------------------------------------------------------------------------------------------

LEAST = PROMPT.overhead_tokens + PROMPT.max_tokens


@pytest.mark.parametrize("cap, value, fetches", [
    (ledger.CALLS_NAME, 1, 0), (ledger.CALLS_NAME, 2, 2),
    (ledger.TOKENS_NAME, 1_200 + LEAST, 0), (ledger.TOKENS_NAME, 1_200 + LEAST + 1, 2)])
def test_a_cap_already_reached_is_no_fetch(world, cap, value, fetches):
    """The day's use is one call and 1,200 tokens. The tokens cap is reached where no call's bound can fit any more;
    where the bound of this one does not, the pages were read first."""
    assert world.run() == 0
    world.fetched.clear()
    world.games, world.caps[cap] = [game(2, 100), game(3, 110)], str(value)
    assert world.run() == 0
    assert len(world.fetched) == fetches
    end = f"cap reached: {cap}"
    first = "answered" if value == 2 else end
    assert [w for _, _, w in world.became()] == [first, end] and world.receipt()["ended"] == end


def test_a_cap_reached_in_the_run_ends_the_asking_and_counts_every_game_left(world):
    world.games = [game(n, 60 + n) for n in range(4)]
    world.caps[ledger.CALLS_NAME] = "2"
    assert world.run() == 0
    assert [w for _, _, w in world.became()] == ["answered"] * 2 + ["cap reached: SP_INFERRED_DAILY_CALLS"] * 2
    assert len(world.sent) == 2 and world.lines[0]["exit"] == 0
    assert len([r for r in world.rows(SOURCE, "inferred_call_inputs") if r["row_kind"] == "facts"]) == 2


def test_the_tokens_cap_reached_in_the_run_is_not_tried_again_with_a_smaller_call(world):
    assert world.run() == 0
    bound = world.calls("reservation")[0]["bound_tokens"]
    longer = replace(game(2, 50), home="Home Harriers of a longer name")
    world.games, world.caps[ledger.TOKENS_NAME] = [longer, game(3, 100)], str(1_200 + bound)
    assert world.run() == 0
    assert [w for _, _, w in world.became()] == ["cap reached: SP_INFERRED_DAILY_TOKENS"] * 2 and len(world.sent) == 1


# ---- calls that fail -----------------------------------------------------------------------------------------------

def test_an_answer_that_cannot_be_read_is_settled_failed_with_its_counts(world):
    world.games, world.replies = [game(1, 60), game(2, 70)], [answered("{}"), answered(answer("none"))]
    assert world.run() == 0
    assert [(r["outcome"], r["input_tokens"], r["output_tokens"]) for r in world.calls("settlement")] == [
        ("failed", 1000, 200), ("no_evidence", 1000, 200)]
    assert world.receipt()["calls_with_no_answer"] == {"not the schema's shape": 1}
    assert world.receipt()["claims_refused"] == {"no evidence": 2} and world.lines[0]["open"] == 0
    assert [g.get("claims_refused") for g in world.receipt()["games"]] == [None, {"no evidence": 2}]    # which game's
    assert "  call 1, LATE: failed (not the schema's shape), 1000 tokens in, 200 out" in world.printed


def test_a_run_whose_every_call_failed_exits_1_and_one_answer_or_refusal_is_enough_for_0(world):
    world.games, world.replies = [game(1, 60), game(2, 70)], [WITH_COUNTS, WITH_COUNTS]
    assert world.run() == 1
    assert world.outcomes() == ["failed", "failed"] and world.receipt()["ended"] == "no call was answered"
    world.games = [game(3, 60), game(4, 70)]
    world.replies = [WITH_COUNTS, Reply("refused", "the provider's refusal", None, 900, 10)]
    assert world.run() == 0 and world.outcomes()[2:] == ["failed", "refused"]


def test_two_calls_in_a_row_with_no_counts_end_the_asking_and_the_games_left_keep_their_slots(world):
    """No key accepted, overloaded, no network: there is no retry, so each call more would only burn a slot."""
    assert call.NO_COUNTS_STOP == 2
    world.games = [game(n, 60 + n) for n in range(4)]
    world.replies = [NO_COUNTS, NO_COUNTS]
    assert world.run() == 1
    unasked = "not asked: the provider was not answering"
    assert [w for _, _, w in world.became()] == ["failed", "failed", unasked, unasked]
    assert (world.lines[0]["calls"], world.lines[0]["open"], world.lines[0]["input_tokens"]) == (2, 2, 0)
    assert [r["input_tokens"] for r in world.calls("settlement")] == [None, None]
    assert "  call 1, LATE: failed (no answer (ConnectionError)), no token counts" in world.printed
    assert f"  games in LATE: 4 (failed 2, {unasked} 2)" in world.printed
    assert world.receipt()["day"]["tokens"][0] == sum(r["bound_tokens"] for r in world.calls("reservation"))
    assert world.run() == 0
    assert [w for _, _, w in world.became()] == ["already asked"] * 2 + ["answered"] * 2


def test_a_provider_that_stops_answering_part_way_is_a_run_broken_off(world):
    world.games, world.replies = [game(n, 60 + n) for n in range(4)], [answered(), NO_COUNTS, NO_COUNTS]
    assert world.run() == 1
    assert world.receipt()["ended"] == "not asked: the provider was not answering" and len(world.sent) == 3


def test_a_call_that_came_back_with_counts_starts_the_two_again(world):
    world.games = [game(n, 60 + n) for n in range(5)]
    world.replies = [NO_COUNTS, WITH_COUNTS, NO_COUNTS, answered(), NO_COUNTS]
    assert world.run() == 0
    assert world.outcomes() == ["failed", "failed", "failed", "answered", "failed"] and world.lines[0]["open"] == 3


def test_a_reservation_the_ledger_refuses_is_counted_for_its_game_and_the_run_goes_on(world, monkeypatch):
    """Spec 4: the reader waits a bounded few seconds for the ledger's lock, "then refuses that call (counted, not
    dropped silently)"."""
    monkeypatch.setattr(st, "LEDGER_WAIT_S", 0.0)
    fd = os.open(st.lock_file(ps.LEDGER_SOURCE, world.priv), os.O_RDWR | os.O_CREAT)
    try:
        world.on_pool = lambda g, _: fcntl.flock(fd, fcntl.LOCK_EX if g.key.endswith(":1") else fcntl.LOCK_UN)
        world.games = [game(1, 60), game(2, 70)]
        assert world.run() == 0
        assert [w for _, _, w in world.became()] == ["not reserved", "answered"]
        assert "a call was not reserved, and not sent: the ledger's lock" in world.text()
        assert world.run() == 1                             # it took no slot, and this run could make no call at all
        assert [w for _, _, w in world.became()] == ["not reserved", "already asked"]
        assert world.receipt()["ended"] == "no call was answered"
        fcntl.flock(fd, fcntl.LOCK_UN)
        world.on_pool = lambda *_: None
        assert world.run() == 0
        assert [w for _, _, w in world.became()] == ["answered", "already asked"]
    finally:
        os.close(fd)


def test_a_pool_that_cannot_be_read_is_counted_for_its_game_and_the_run_goes_on(world):
    world.games = [game(1, 60), game(2, 70)]
    world.on_pool = lambda g, _: _refuse() if g.key.endswith(":1") else None
    assert world.run() == 0
    assert [w for _, _, w in world.became()] == ["not reserved", "answered"]
    assert "  a call was not reserved, and not sent: the database is not read" in world.printed


def test_a_game_no_claim_could_be_linked_to_takes_no_slot(world):
    """Spec 1.3: "A row links to a game by provider ids"."""
    world.games = [replace(game(1, 60), provider_ids={"api_hockey": " "}), replace(game(2, 70), provider_ids={}),
                   game(3, 80)]
    assert world.run() == 0
    assert [w for _, _, w in world.became()] == ["not reserved", "not reserved", "answered"]
    assert len(world.calls("reservation")) == 1


@pytest.mark.parametrize("over", [{"external_ids": [501]}, {"provider_ids": {"api_hockey": "1", "nhl": None}}])
def test_a_game_whose_ids_the_claims_write_would_refuse_is_not_paid_for(world, over):
    """call.hand asks writer.links_to_a_game, the claims write's own question, before a slot is taken."""
    world.games = [replace(game(1, 60), **over), game(2, 70)]
    assert world.run() == 0
    assert [w for _, _, w in world.became()] == ["not reserved", "answered"] and len(world.sent) == 1


def test_one_game_given_twice_is_asked_once(world):
    world.games = [game(1, 60), game(1, 60)]
    assert world.run() == 0
    assert [w for _, _, w in world.became()] == ["answered", "not reserved"] and len(world.sent) == 1


# ---- after a call was sent, nothing is lost silently ---------------------------------------------------------------

def _breaks(*_a, **_k):
    raise ValueError(f"{WORDS} {HOME_GOALIE}")


def test_an_error_of_our_own_in_the_claims_write_settles_the_call_too_and_ends_the_run(world, monkeypatch):
    world.games = [game(1, 60), game(2, 70)]
    monkeypatch.setattr(writer, "write_claims", _breaks)
    assert world.run() == 1 and world.outcomes() == ["failed"] and WORDS not in world.text()
    assert [w for _, _, w in world.became()] == ["failed", "not reached"]


def test_claims_that_cannot_be_stored_settle_the_call_failed_with_its_counts_and_end_the_run(world, monkeypatch):
    world.games = [game(1, 60), game(2, 70)]
    monkeypatch.setattr(writer, "write_claims", _refuse)
    assert world.run() == 1
    assert [(r["outcome"], r["input_tokens"], r["output_tokens"]) for r in world.calls("settlement")] == [
        ("failed", 1000, 200)]
    assert [w for _, _, w in world.became()] == ["failed", "not reached"]
    assert (world.lines[0]["exit"], world.lines[0]["refused"]) == (1, "the database is not read")
    assert world.receipt()["calls_with_no_answer"] == {"its claims could not be stored": 1}
    assert "REFUSED: inferred-read 'example_news': the database is not read" in world.printed


def test_a_refusal_after_the_fetch_is_exit_1_never_2(world, monkeypatch):
    monkeypatch.setattr(writer, "write_payload", _refuse)
    assert world.run() == 1 and world.sent == []
    assert world.became() == [("1", "LATE", "not reached")] and world.receipt()["refused"] == "the database is not read"


def test_a_settlement_that_is_refused_leaves_the_call_open_and_ends_the_run(world, monkeypatch):
    world.games = [game(1, 60), game(2, 70)]
    monkeypatch.setattr(ledger, "settle", _refuse)
    assert world.run() == 1
    assert world.calls("settlement") == [] and [w for _, _, w in world.became()] == ["open", "not reached"]
    (line,) = world.lines
    assert (line["calls"], line["open"], line["claims"], line["input_tokens"]) == (1, 1, 2, 1000)
    assert world.receipt()["day"]["tokens"][0] == world.calls("reservation")[0]["bound_tokens"]


def test_a_line_that_cannot_be_printed_costs_no_settlement(world):
    def closed(text):
        if text.startswith("  call "):
            raise BrokenPipeError(32, "Broken pipe")
    assert world.run(say=closed) == 1
    assert world.outcomes() == ["answered"] and len(world.claims()) == 2 and world.lines[0]["open"] == 0


def test_a_ledger_that_is_gone_after_the_call_is_said_and_the_days_use_is_unknown(world):
    world.on_send = lambda: (world.priv / ps.LEDGER_SOURCE).rename(world.priv / "elsewhere")
    assert world.run() == 1
    assert "no store 'inferred_calls'" in world.lines[0]["refused"] and world.became() == [("1", "LATE", "open")]
    assert world.receipt()["day"] is None and "  the UTC day's use: not read" in world.printed


def test_an_error_of_our_own_ends_the_run_with_its_class_and_place_and_never_its_text(world, monkeypatch):
    monkeypatch.setattr(call, "hand", _breaks)
    assert world.run() == 1
    assert re.fullmatch(r"broke off: ValueError at test_inferred_reader\.py:\d+", world.receipt()["ended"])
    assert WORDS not in world.text() and "refused" not in world.lines[0] and lock_is_free(world)


# ---- a run that is stopped -----------------------------------------------------------------------------------------

def stop_here():
    os.kill(os.getpid(), signal.SIGTERM)


def interrupt():
    raise KeyboardInterrupt


@pytest.fixture
def signals():
    """The two signals' handlers and the timer must be as they were."""
    def state():
        return signal.getsignal(signal.SIGTERM), signal.getsignal(signal.SIGALRM), signal.getitimer(signal.ITIMER_REAL)
    before = state()
    yield
    assert state() == before


@pytest.mark.parametrize("stop", [stop_here, interrupt])
def test_a_call_under_way_when_the_run_is_stopped_stays_open(world, signals, stop):
    """systemd stops a run at TimeoutStartSec with SIGTERM. Spec 1.1: "A call with no settlement row (a crash) is open.
    It counts at its bound for its UTC day"."""
    world.games, world.on_send = [game(1, 60), game(2, 70)], stop
    assert world.run() == 1
    assert len(world.calls("reservation")) == 1 and world.calls("settlement") == [] and world.claims() == []
    assert [w for _, _, w in world.became()] == ["open", "not reached"]
    assert (world.receipt()["ended"], world.lines[0]["exit"], world.lines[0]["open"]) == ("stopped", 1, 1)
    assert "inferred-read example_news: stopped (exit 1)" in world.printed and lock_is_free(world)


def test_a_stop_during_a_later_call_leaves_that_one_open(world, signals):
    world.games, world.on_send = [game(1, 60), game(2, 70)], lambda: stop_here() if len(world.sent) == 2 else None
    assert world.run() == 1
    assert [w for _, _, w in world.became()] == ["answered", "open"] and world.receipt()["ended"] == "stopped"


def test_a_second_stop_does_not_cut_short_what_the_first_one_undoes(world, signals):
    undone = []

    def twice():
        try:
            stop_here()
        finally:
            stop_here()
            undone.append(True)
    world.on_send = twice
    assert world.run() == 1 and undone == [True] and world.receipt()["ended"] == "stopped"


def test_a_stop_while_a_page_is_read_passes_the_page_timer(world, signals):
    """pages.read has a timer of its own, on SIGALRM, and counts a page that fails: a stop is not one of them."""
    world.on_get = stop_here
    assert world.run() == 1
    doc = world.receipt()
    assert len(world.fetched) == 1 and doc["ended"] == "stopped" and world.became() == [("1", "LATE", "not reached")]
    assert (doc["pages_asked"], doc["pages_read"]) == (None, None) and doc["pages_failed"] == {}
    assert "  pages: not known, the run ended while they were read" in world.printed


def test_a_stop_inside_a_stores_transaction_rolls_it_back(world, signals, monkeypatch):
    row = writer._observation_row

    def second_stops(o, n, source):
        if n == 2:
            assert signal.getsignal(signal.SIGTERM) is not signal.SIG_DFL
            stop_here()
        return row(o, n, source)
    monkeypatch.setattr(writer, "_observation_row", second_stops)
    assert world.run() == 1
    assert world.rows(SOURCE, "inferred_observations") == world.calls("reservation") == []
    assert world.sent == [] and world.became() == [("1", "LATE", "not reached")]


def test_a_stop_right_after_a_reservation_is_committed_is_an_open_call(world, signals, monkeypatch):
    """Its slot is taken, so the receipt may not say that the game was not reached."""
    reserve = ledger.reserve

    def then_stopped(*a, **k):
        reserve(*a, **k)
        stop_here()
    monkeypatch.setattr(ledger, "reserve", then_stopped)
    world.games = [game(1, 60), game(2, 70)]
    assert world.run() == 1 and world.sent == []
    assert [w for _, _, w in world.became()] == ["open", "not reached"]
    assert (world.receipt()["ended"], world.lines[0]["calls"], world.lines[0]["open"]) == ("stopped", 1, 1)


@pytest.mark.parametrize("games", [1, 2])
@pytest.mark.parametrize("module, name", [(writer, "check_claims"), (ledger, "settle")])
def test_a_stop_once_the_answer_has_come_waits_for_what_was_paid_for(world, signals, monkeypatch, module, name, games):
    real = getattr(module, name)

    def stopped(*a, **k):
        stop_here()
        return real(*a, **k)
    monkeypatch.setattr(module, name, stopped)
    world.games = [game(1, 60), game(2, 70)][:games]
    assert world.run() == 1 and len(world.sent) == 1
    assert world.outcomes() == ["answered"] and len(world.claims()) == 2
    assert [w for _, _, w in world.became()] == ["answered", "not reached"][:games]
    assert (world.receipt()["ended"], world.lines[0]["claims"], world.lines[0]["open"]) == ("stopped", 2, 0)


@pytest.mark.filterwarnings("ignore::pytest.PytestUnraisableExceptionWarning")
def test_a_stop_that_python_drops_ends_the_run_at_the_next_game(world, signals):
    """An exception raised while an object is freed is printed and dropped, and systemd sends SIGTERM once."""
    class Freed:
        def __del__(self):
            stop_here()
    world.games, world.on_pool = [game(1, 60), game(2, 70)], lambda *_: Freed() and None
    assert world.run() == 1
    assert [w for _, _, w in world.became()] == ["answered", "not reached"] and world.receipt()["ended"] == "stopped"


def test_a_stop_while_the_receipt_is_written_does_not_cut_it_short(world, signals, monkeypatch):
    place = writer._place

    def stopped(target, body, rel):
        if "receipts" in rel:
            stop_here()
        place(target, body, rel)
    monkeypatch.setattr(writer, "_place", stopped)
    assert world.run() == 0
    assert world.receipt()["ended"] == "done" and world.lines[0]["exit"] == 0


def test_a_stop_while_a_refused_runs_line_is_written_does_not_cut_it_short(world, signals):
    world.caps.clear()
    assert world.run(write_receipt=lambda rec: (stop_here(), world.lines.append(rec))) == 2
    assert world.lines[0]["exit"] == 2 and world.printed[0].startswith("REFUSED: ")


def test_a_stop_before_the_lock_leaves_a_line_and_no_file(world, signals):
    world.caps = SimpleNamespace(get=lambda _name: interrupt())
    assert world.run() == 1
    assert world.files() == [] and world.lines[0]["exit"] == 1 and "refused" not in world.lines[0]


# ---- the receipt ---------------------------------------------------------------------------------------------------

def test_each_run_that_held_the_lock_leaves_its_own_file(world):
    assert world.run() == 0 and world.run() == 0            # the second one within the same second, with nothing due
    names = [p.name for p in world.files()]
    assert len(names) == 2
    assert all(re.fullmatch(r"inferred-read_20261222T212000Z_[0-9a-f]{8}\.json", n) for n in names)
    assert {oct(p.stat().st_mode & 0o777) for p in world.files()} == {"0o600"}


def test_a_receipt_that_cannot_be_written_is_said_and_is_exit_1(world, tmp_path):
    folder = world.priv / SOURCE / "receipts"
    folder.rmdir()
    assert world.run() == 1
    assert "  ! the receipt's file was not written (FileNotFoundError: " in world.text()
    assert world.lines[0]["exit"] == 1 and world.outcomes() == ["answered"]
    (tmp_path / "elsewhere").mkdir()
    folder.symlink_to(tmp_path / "elsewhere")
    assert world.run() == 1 and list((tmp_path / "elsewhere").iterdir()) == []
    folder.unlink()
    folder.mkdir()

    def full(_rec):
        raise OSError(28, "No space left on device")
    assert world.run(write_receipt=full) == 1
    assert "  ! the receipt's line was not written (OSError: [Errno 28] No space left on device)" in world.printed


def test_a_refused_run_whose_line_cannot_be_written_still_says_only_the_refusal(world):
    world.caps.clear()
    assert world.run(write_receipt=_refuse) == 1
    assert len(world.printed) == 2 and world.printed[1].startswith("REFUSED: ")


# ---- nothing of a page, a name or the key leaves the store ---------------------------------------------------------

def test_no_name_no_page_text_no_address_and_no_key_is_printed_or_receipted(world, caplog, capfd):
    """375 item 1(ii). The names and the text are in the domain's own store, and nowhere else."""
    caplog.set_level(logging.DEBUG)
    world.games = [game(n, 60 + n) for n in range(6)]
    world.replies = [answered(), answered(f'{{"{HOME_GOALIE}": 1}}'), answered(answer(page=7)),
                     Reply("refused", "the provider's refusal", None, 900, 10), WITH_COUNTS, answered(answer("none"))]
    assert world.run() == 0 and len(world.sent) == 6
    world.t += timedelta(seconds=1)
    world.games, world.on_send = [game(9, 100)], stop_here
    assert world.run() == 1
    out = capfd.readouterr()
    said = "\n".join([world.text(), json.dumps(world.lines), caplog.text, out.out, out.err,
                      *(p.read_text() for p in world.files()),
                      (world.priv / ps.LEDGER_SOURCE / "store.db").read_bytes().decode("latin-1")])
    for word in (*HOME_GOALIE.split(), *AWAY_GOALIE.split(), WORDS, "Harriers", "Albatrosses", HOST, "https://",
                 "tonight", KEY_VALUE):
        assert word not in said, word
    kept = (world.priv / SOURCE / "store.db").read_bytes().decode("latin-1")
    assert HOME_GOALIE in kept and WORDS in kept and KEY_VALUE not in kept


def test_the_shipped_list_is_empty_so_every_real_run_ends_there(world):
    """753 item 6: "an EMPTY list. It fetches nothing.\" """
    seen = []
    assert reader.run(SOURCE, world.inputs, write_receipt=seen.append, say=world.printed.append) == 2
    assert "is not on the domain list (0 listed)" in seen[0]["refused"]
