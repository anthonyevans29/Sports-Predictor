"""THE INFERRED LAYER'S THREE COMMANDS: inferred-read, inferred-bench and inferred-terms (cli.py; lane inferred-layer,
PR 2; addenda 376 item 2(a), 634 items 2(b), 2(g), 2(l) and 5, and 753 item 6; docs/specs/inferred-layer.md sections 5
and 6). What each hands on, what it refuses before anything is read, and its exit codes; then one whole run of the
reader's command and of the bench's, on throwaway private stores and a throwaway sports.db, where a requests session's
own get and post are replaced, so nothing leaves the machine. The goalies are invented."""
from __future__ import annotations

import hashlib
import io
import json
import os
import sqlite3
from datetime import datetime, timedelta, timezone

import pytest
import requests
from click.testing import CliRunner
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

import cli
import src.db.database as db
from src.availability import inferred_nhl as inh
from src.db.schema import Competition, Match, MatchStatus, NHLGoalieAppearance, Sport, Team
from src.private import bench, domains, ledger, reader, register, store, terms, writer
from src.private import request as rq
from src.walters import desk_policy as dp

C = store._hosting("sp_common")
SOURCE, URL = "example_news", "https://www.example.test/hockey/goalies"
MODEL, SECRET = "example-model-1", "made-up-word-for-the-tests"
GOALIE = "Zebediah Quillfeather"
NOW = datetime(2026, 12, 22, 22, 30, tzinfo=timezone.utc)
START = NOW + timedelta(minutes=90)                                    # its LATE read is due
READ = ["inferred-read", "--source", SOURCE]
BENCH = ["inferred-bench", "--provider", "claude", "--source", SOURCE, "--prompt", inh.PROMPT_FILE, "--games", "501",
         "--max-calls", "1", "--max-pages", "1", "--model", MODEL]
TERMS = ["inferred-terms", "--terms-url", "https://www.example.test/terms"]


def invoke(args):
    return CliRunner().invoke(cli.cli, args)


def without(args, option):
    i = args.index(option)
    return args[:i] + args[i + 2:]


@pytest.fixture
def host(tmp_path, monkeypatch):
    """The host's role, a private folder, a receipts file and no setting of the machine's own."""
    monkeypatch.setenv(dp.ROLE_ENV, "host")
    monkeypatch.setattr(C, "HOST_ENV", tmp_path / "no-host.env")
    monkeypatch.setattr(C, "_DOTENV_CACHE", {})
    monkeypatch.setenv("SP_BACKUP_DIR", str(tmp_path / "backups"))
    monkeypatch.setenv("SP_RECEIPTS", str(tmp_path / "receipts.jsonl"))
    for name in (store.HELD_ENV, ledger.CALLS_NAME, ledger.TOKENS_NAME, "CREDENTIALS_DIRECTORY"):
        monkeypatch.delenv(name, raising=False)
    root = tmp_path / "private"
    root.mkdir(mode=0o700)
    os.chmod(root, 0o700)
    monkeypatch.setenv("SP_PRIVATE_DIR", str(root))
    return root


@pytest.fixture
def handed(monkeypatch):
    """The three modules' run() replaced: what each command hands on, and the code it is given back."""
    class Handed:
        calls, code = [], 0

        def __call__(self, *args, **kw):
            self.calls.append((args, kw))
            if isinstance(self.code, Exception):
                raise self.code
            return self.code
    h = Handed()
    h.calls = []
    for module in (reader, bench, terms):
        monkeypatch.setattr(module, "run", h)
    return h


# ---- what each command hands on --------------------------------------------------------------------------------------

def test_inferred_read_hands_on_the_source_the_plug_and_the_receipts_writer(host, handed):
    assert invoke(READ).exit_code == 0
    (((source, plug), kw),) = handed.calls
    assert source == SOURCE and isinstance(plug, inh.Stored)
    assert kw["write_receipt"] is C.append_receipt and set(kw) == {"write_receipt", "say"}


def test_inferred_bench_hands_on_every_argument(host, handed):
    assert invoke(BENCH).exit_code == 0
    (((source, plug), kw),) = handed.calls
    assert source == SOURCE and isinstance(plug, inh.Stored)
    assert callable(kw.pop("say")) and kw == {"provider": "claude", "prompt_file": inh.PROMPT_FILE, "games": ["501"],
                                              "max_calls": 1, "max_pages": 1, "model": MODEL}


@pytest.mark.parametrize("given", [["501 502,503"], ["501, 502", "503"], ["501", "502", "503"]])
def test_the_games_are_one_value_or_the_option_again_in_the_order_given(host, handed, given):
    assert invoke(without(BENCH, "--games") + [x for g in given for x in ("--games", g)]).exit_code == 0
    assert handed.calls[0][1]["games"] == ["501", "502", "503"]


def test_inferred_terms_hands_on_its_addresses_on_any_machine(host, handed, monkeypatch):
    """Not ruled a host command: it runs where the architect's block runs it."""
    monkeypatch.setenv(dp.ROLE_ENV, "laptop")
    assert invoke(TERMS).exit_code == 0
    assert invoke([*TERMS, "--robots-url", "R", "--page-url", "P1", "--page-url", "P2", "--out", "F"]).exit_code == 0
    u = TERMS[-1]
    assert [args for args, _ in handed.calls] == [(u, None, (), None), (u, "R", ("P1", "P2"), "F")]


@pytest.mark.parametrize("args", [READ, BENCH, TERMS])
@pytest.mark.parametrize("code", [0, 1, 2])
def test_the_exit_code_is_the_modules_own(host, handed, args, code):
    handed.code = code
    assert invoke(args).exit_code == code


# ---- what is refused before anything is read -------------------------------------------------------------------------

@pytest.mark.parametrize("args", [READ, BENCH])
@pytest.mark.parametrize("role", ["laptop", None])
def test_the_reader_and_the_bench_run_on_the_host_only(host, handed, monkeypatch, args, role):
    monkeypatch.delenv(dp.ROLE_ENV) if role is None else monkeypatch.setenv(dp.ROLE_ENV, role)
    r = invoke(args)
    assert r.exit_code == 2 and r.output.startswith(f"REFUSED: {args[0]} runs on the host only")
    assert "Nothing was read or fetched" in r.output and handed.calls == []


@pytest.mark.parametrize("args, option", [
    (READ, "--source"), (TERMS, "--terms-url"),
    *((BENCH, o) for o in ("--provider", "--source", "--prompt", "--games", "--max-calls", "--max-pages", "--model"))])
def test_no_option_that_is_needed_has_a_default(host, handed, args, option):
    """376 item 2(b) has both bounds given, and the model's name is always said, never chosen by the code."""
    r = invoke(without(args, option))
    assert r.exit_code == 2 and f"Missing option '{option}'" in r.output and handed.calls == []


@pytest.mark.parametrize("option, value", [("--max-calls", "0"), ("--max-calls", "-1"), ("--max-calls", "two"),
                                           ("--max-pages", "0"), ("--max-pages", "1.5"), ("--provider", "other")])
def test_a_bound_or_a_provider_that_is_none_is_refused(host, handed, option, value):
    r = invoke([*without(BENCH, option), option, value])
    assert r.exit_code == 2 and option in r.output and handed.calls == []


def test_the_benchs_providers_are_the_plugs_there_are():
    (choice,) = [p.type for p in cli.cli.commands["inferred-bench"].params if p.name == "provider"]
    assert tuple(choice.choices) == tuple(rq.PROVIDERS)


def test_a_terms_phase_that_cannot_load_the_probe_is_refused(handed):
    handed.code = store.Refused("the probe's script cannot be loaded")
    r = invoke(TERMS)
    assert r.exit_code == 2 and r.output == "REFUSED: inferred-terms: the probe's script cannot be loaded\n"


@pytest.mark.parametrize("args", [READ, BENCH])
def test_the_list_as_it_ships_has_no_domain_to_run(host, args, monkeypatch):
    """753 item 6: the domain list ships empty."""
    monkeypatch.setattr(requests.Session, "request", lambda *a, **kw: pytest.fail("something was asked for"))
    monkeypatch.setenv(ledger.CALLS_NAME, "5")
    monkeypatch.setenv(ledger.TOKENS_NAME, "100000")
    r = invoke(args)
    assert r.exit_code == 2 and "REFUSED: " in r.output and "is not on the domain list" in r.output, r.output
    assert list(host.iterdir()) == []


# ---- whole runs ------------------------------------------------------------------------------------------------------

@pytest.fixture
def world(host, tmp_path, monkeypatch):
    """One listed domain with its stores, one stored game due its LATE read, the key as systemd hands it, both caps, a
    declared start, and a requests session that answers from here."""
    engine = create_engine(f"sqlite:///{tmp_path / 'sports-test.db'}", future=True)
    monkeypatch.setattr(db, "_engine", engine)
    monkeypatch.setattr(db, "SessionLocal", sessionmaker(bind=engine, future=True, expire_on_commit=False))
    db.init_db()
    with db.session_scope() as s:
        nhl = Competition(sport=Sport.NHL, code="NHL", name="National Hockey League", area="USA", type="LEAGUE")
        clubs = [Team(sport=Sport.NHL, name=n, external_ids={"api_hockey": i})
                 for n, i in (("Toronto Maple Leafs", "71"), ("Boston Bruins", "72"))]
        s.add_all([nhl, *clubs])
        s.flush()
        rows = [Match(sport=Sport.NHL, competition_id=nhl.id, season="2026", utc_date=at.replace(tzinfo=None),
                      status=status, home_team_id=clubs[0].id, away_team_id=clubs[1].id, external_ids={"api_hockey": i})
                for i, at, status in (("400", NOW - timedelta(days=5), MatchStatus.FINISHED),
                                      ("501", START, MatchStatus.SCHEDULED))]
        s.add_all(rows)
        s.flush()
        s.add(NHLGoalieAppearance(nhl_game_id=2026020001, match_id=rows[0].id, game_start=rows[0].utc_date,
                                  side="home", goalie_id=1, goalie_name="Z. Quillfeather"))
    store.init_store(ledger.ps.LEDGER_SOURCE, "ledger", root=host)
    store.init_store(SOURCE, "inferred", root=host)

    listed = tmp_path / "domains.json"
    listed.write_text(json.dumps({"version": 1, "domains": [
        {"source": SOURCE, "host": "www.example.test", "pages": [URL], "shown_time_rule": "none",
         "terms_ruling": "addendum 1 item 1", "terms_receipt_sha256": "a" * 64}]}))
    monkeypatch.setattr(domains, "PATH", listed)
    prompt = rq.load_prompt(inh.PROMPT_FILE)
    lineage = writer.lineage(inh.ELEMENT, SOURCE, MODEL, prompt.sha256, rq.builder_version("claude"))
    declared = tmp_path / "register.json"
    declared.write_text(json.dumps({"version": 1, "elements": {inh.ELEMENT: {"sample": 60, "margin": 0.05}},
                                    "lineages": {lineage: {"declared_start": "2026-12-01T00:00:00Z"}}}))
    monkeypatch.setattr(register, "PATH", declared)
    (tmp_path / "credentials").mkdir()
    (tmp_path / "credentials" / "anthropic-api-key").write_text(SECRET + "\n")
    monkeypatch.setenv("CREDENTIALS_DIRECTORY", str(tmp_path / "credentials"))
    monkeypatch.setenv(ledger.CALLS_NAME, "5")
    monkeypatch.setenv(ledger.TOKENS_NAME, "100000")

    class Clock(datetime):
        @classmethod
        def now(cls, tz=None):
            return NOW
    for module in (reader, bench):
        monkeypatch.setattr(module, "datetime", Clock)

    asked = []

    def answer(content, kind):
        r = requests.Response()
        r.status_code, r.raw = 200, io.BytesIO(content.encode())
        r.headers.update({"Content-Type": kind, "request-id": "req_abc123"})
        return r

    def get(_session, url, **_kw):
        asked.append(("get", url))
        return answer(f"<html><body><p>{GOALIE} was the first goalie off the ice.</p><p>Quillfeather led the club "
                      "out.</p></body></html>", "text/html")               # the second is kept by the pool alone

    def post(_session, url, data, headers, **_kw):
        asked.append(("post", data))
        assert SECRET in headers["Authorization"]
        sides = [{"side": "home", "evidence": [{"page": 1, "shown_time": None}], "name_as_printed": GOALIE,
                  "name_initial_surname": "Z. Quillfeather", "status": "likely", "confidence": 0.8},
                 {"side": "away", "evidence": [], "name_as_printed": None, "name_initial_surname": None,
                  "status": "none", "confidence": 0}]
        return answer(json.dumps({
            "type": "message", "model": MODEL, "stop_reason": "end_turn",
            "content": [{"type": "text", "text": json.dumps({"sides": sides})}],
            "usage": {"input_tokens": 900, "output_tokens": 120, "output_tokens_details": {"thinking_tokens": 70}}}),
            "application/json")
    monkeypatch.setattr(requests.Session, "get", get)
    monkeypatch.setattr(requests.Session, "post", post)
    before = hashlib.sha256((tmp_path / "sports-test.db").read_bytes()).hexdigest()
    yield host, asked
    assert hashlib.sha256((tmp_path / "sports-test.db").read_bytes()).hexdigest() == before
    engine.dispose()


def rows(root, source, sql):
    conn = sqlite3.connect(root / source / "store.db")
    try:
        return conn.execute(sql).fetchall()
    finally:
        conn.close()


def nothing_it_may_not_say(printed):
    for word in (GOALIE, "Quillfeather", "off the ice", "example.test", SECRET, "$"):
        assert word not in printed, word


def test_one_whole_run_of_inferred_read(world, tmp_path):
    root, asked = world
    r = invoke(READ)
    assert r.exit_code == 0, (r.output, r.exception)
    assert [kind for kind, _ in asked] == ["get", "post"] and asked[0][1] == URL
    assert rows(root, SOURCE, "select side, status_word, tier, provider_ids from inferred_assertions") == [
        ("home", "likely", "inferred", '{"api_hockey":"501"}')]
    assert rows(root, ledger.ps.LEDGER_SOURCE, "select row_kind, outcome, input_tokens, output_tokens from "
                                               "inferred_calls order by id") == [
        ("reservation", None, None, None), ("settlement", "answered", 900, 120)]
    (line,) = [json.loads(x) for x in (tmp_path / "receipts.jsonl").read_text().splitlines()]
    assert (line["kind"], line["source"], line["exit"], line["calls"], line["claims"]) == (
        reader.KIND, SOURCE, 0, 1, 1)
    nothing_it_may_not_say(r.output + json.dumps(line))
    assert not (root / SOURCE / "bench").exists()
    # the next run finds the slot taken: it asks for no page and makes no call
    again = invoke(READ)
    assert again.exit_code == 0 and len(asked) == 2


def test_one_whole_run_of_inferred_bench(world, tmp_path):
    """The same game, domain and answer as the reader's run, and nothing but files under bench/ comes of it."""
    root, asked = world
    stores = [root / s / "store.db" for s in (SOURCE, ledger.ps.LEDGER_SOURCE)]
    before = [p.read_bytes() for p in stores]
    r = invoke(BENCH)
    assert r.exit_code == 0, (r.output, r.exception)
    assert [kind for kind, _ in asked] == ["get", "post"]
    assert r.output.startswith("BENCH, by hand. It stops at 1 provider call(s) and at 1 fetched page(s)")
    assert "input tokens 900, output tokens 120, thinking among them 70" in r.output and MODEL in r.output
    (folder,) = (root / SOURCE / "bench").iterdir()
    assert r.output.splitlines()[-1] == f"TEST ROWS ONLY, in {folder}"
    assert (folder / "call-1.request.json").read_bytes() == asked[1][1]
    (call,) = json.loads((folder / "rows.json").read_text())["calls"]
    assert call["settlement"]["outcome"] == "answered" and len(call["claims"]) == 1
    nothing_it_may_not_say(r.output)
    assert [p.read_bytes() for p in stores] == before
    assert not (tmp_path / "receipts.jsonl").exists()


def test_the_bench_hands_and_would_store_what_the_reader_does(world):
    """376 item 2: the controlled tests say what the timer's calls cost and answer. One body, one claim."""
    root, asked = world
    assert invoke(BENCH).exit_code == invoke(READ).exit_code == 0
    (first, second) = [body for kind, body in asked if kind == "post"]
    assert first == second and b"led the club out" in first
    (folder,) = (root / SOURCE / "bench").iterdir()
    (call,) = json.loads((folder / "rows.json").read_text())["calls"]

    def stored(source, table, row, skip):
        """The one row the reader stored, in the columns the bench wrote, but for the call's own id and `skip`."""
        columns = sorted(set(row) - {"call_id", *skip})
        of_its_kind = f" where row_kind = '{row['row_kind']}'" if "row_kind" in row else ""
        (got,) = rows(root, source, f"select {', '.join(columns)} from {table}{of_its_kind}")
        assert dict(zip(columns, got)) == {k: row[k] for k in columns}
    stored(ledger.ps.LEDGER_SOURCE, "inferred_calls", call["reservation"], ())
    stored(ledger.ps.LEDGER_SOURCE, "inferred_calls", call["settlement"], ())
    stored(SOURCE, "inferred_call_inputs", call["facts"], ())
    (seen,), (claim,) = call["observations"], call["claims"]
    stored(SOURCE, "inferred_observations", seen, ("position", "payload_path"))        # each keeps the page in its own
    stored(SOURCE, "inferred_assertions", {**claim, "lineage": claim["lineage_would_be"]},
           ("lineage_would_be", "evidence"))                                           # and its links by its own ids
