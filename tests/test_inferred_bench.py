"""THE BENCH OF THE CONTROLLED TESTS (src/private/bench.py; lane inferred-layer, PR 2; addenda 376 item 2 and 634 items
2(h) and 2(l); docs/specs/inferred-layer.md sections 4 and 6). A throwaway private folder, a made-up domain on
example.test, invented clubs and goalies; the page fetch and the provider are fakes, so nothing leaves the machine.

Pins: the two bounds, printed before anything is read and stopped at; every refusal before any fetch; the files a run
leaves, their modes and their rows' own shapes; no store, ledger or register touched; what is printed and what never is;
a run that breaks off leaves what it paid for; each exit code. That nothing that starts by itself names the bench is
tests/test_inferred_units.py's."""
from __future__ import annotations

import dataclasses
import hashlib
import json
import os
import re
import sqlite3
import stat
from collections import Counter
from datetime import date, datetime, timedelta, timezone

import pytest

from src.availability.inferred_nhl import Game, Pool
from src.private import bench, call, destroy, domains, ledger, provider_claude, register, store
from src.private import request as rq
from src.private import schema as ps

SOURCE, HOST = "example_news", "www.example.test"
URLS = [f"https://{HOST}/hockey/goalies", f"https://{HOST}/hockey/news"]
MODEL, PROMPT = "example-model-1", "prompts/nhl_goalie/v1.md"
KEY = provider_claude.Key("no-real-key")
START = datetime(2026, 12, 23, 0, 0, tzinfo=timezone.utc)              # 7 pm in New York on the 22nd
NOW = START - timedelta(minutes=90)                                    # inside LATE
HOME, AWAY = "Harbor City Herons", "Stonebridge Otters"
NAMES = ("Zebediah Quillfeather", "Quillfeather", "Barnaby Thistlewood", "Thistlewood")
WORDS = "was the first goalie off the ice on Tuesday morning"
PAGE = ('<html><head><meta property="article:published_time" content="2026-12-22T10:30:00-05:00"></head><body>'
        f"<p>{NAMES[0]} {WORDS}.</p><p>{NAMES[2]} is the other goalie.</p>"
        "<p>The goalie odds moved.</p><p>Parking is free.</p></body></html>")
UNDATED = f"<html><body><p>{NAMES[2]} starts in net.</p></body></html>"


def game(n="501", start=START) -> Game:
    return Game(key=f"api_hockey:{n}", home=HOME, away=AWAY, home_provider_id="71", away_provider_id="72", start=start,
                start_utc=start.strftime("%Y-%m-%dT%H:%M:%SZ"), date_et=date(2026, 12, 22),
                provider_ids={"api_hockey": n}, external_ids={"api_hockey": n})


class Inputs:
    """The element's plug over these games: inferred_nhl.Stored without a database."""
    element, prompt_file = "nhl_starting_goalie", PROMPT

    def __init__(self, *games):
        self.games = {g.provider_ids["api_hockey"]: g for g in games or (game(),)}
        self.pools, self.asked = {}, []

    def game_by_id(self, i):
        if i not in self.games:
            raise store.Refused(f"no stored NHL game holds the api_hockey id {i!r}")
        return self.games[i]

    def pool(self, g, before):
        self.asked.append((g.key, before))
        names = self.pools.get(g.key, ("Z. Quillfeather", "B. Thistlewood"))
        return Pool(names, Counter({"tied to no club": 2}))


class Answer:
    """What pages.py reads of a requests answer."""
    def __init__(self, html, status=200):
        self.status_code, self.headers, self.body = status, {"Content-Type": "text/html; charset=utf-8"}, html.encode()

    def iter_content(self, size):
        yield self.body

    def close(self):
        pass


def side(which, status="stated", name=NAMES[0], short="Z. Quillfeather", confidence=0.9, page=1,
         shown="2026-12-22T15:30:00Z"):
    if status == "none":
        return {"side": which, "evidence": [], "name_as_printed": None, "name_initial_surname": None, "status": "none",
                "confidence": 0}
    return {"side": which, "evidence": [{"page": page, "shown_time": shown}], "name_as_printed": name,
            "name_initial_surname": short, "status": status, "confidence": confidence}


def reply(home=None, away=None, tokens=(900, 120, 70), **over):
    text = json.dumps({"sides": [home or side("home"), away or side("away", "none")]})
    given = {"outcome": None, "cause": None, "text": text, "input_tokens": tokens[0], "output_tokens": tokens[1],
             "thinking_tokens": tokens[2], "model": MODEL, "stop_reason": "end_turn", "request_id": "req_1"}
    return provider_claude.Reply(**{**given, **over})


SILENT = provider_claude.Reply("failed", "HTTP 529 overloaded_error")


@pytest.fixture
def world(tmp_path, monkeypatch):
    """go(replies, ...) runs the bench once. Everything it does goes to `did` in order: the lines it says, the
    addresses asked for, the calls sent."""
    c = store._hosting("sp_common")
    monkeypatch.setattr(c, "HOST_ENV", tmp_path / "no-host.env")
    monkeypatch.setattr(c, "_DOTENV_CACHE", {})
    monkeypatch.setenv("SP_BACKUP_DIR", str(tmp_path / "backups"))
    for name in (store.HELD_ENV, ledger.CALLS_NAME, ledger.TOKENS_NAME, "CREDENTIALS_DIRECTORY"):
        monkeypatch.delenv(name, raising=False)
    root = tmp_path / "private"
    root.mkdir(mode=0o700)
    os.chmod(root, 0o700)
    monkeypatch.setenv("SP_PRIVATE_DIR", str(root))
    monkeypatch.setattr(register, "PATH", tmp_path / "no-register.json")
    store.init_store(ps.LEDGER_SOURCE, "ledger", root=root)
    store.init_store(SOURCE, "inferred", root=root)
    listed = tmp_path / "domains.json"

    class World:
        did, pages, clock = [], dict(zip(URLS, (Answer(PAGE), Answer(UNDATED)))), None
        folder = root / SOURCE / "bench"

        def go(self, *replies, inputs=None, urls=URLS[:1], source=SOURCE, **over):
            listed.write_text(json.dumps({"version": 1, "domains": [
                {"source": SOURCE, "host": HOST, "pages": urls, "shown_time_rule": "meta:article:published_time",
                 "terms_ruling": "addendum 1 item 1", "terms_receipt_sha256": "a" * 64}]}))
            answers = iter(replies)

            def get(url, **_kw):
                self.did.append(("get", url))
                return self.pages[url]

            def send(body, key, model):
                self.did.append(("send", body, key, model, self.files()))
                got = next(answers)
                if isinstance(got, BaseException):
                    raise got
                return got
            args = {"provider": "claude", "prompt_file": PROMPT, "games": ["501"], "max_calls": 9, "max_pages": 9,
                    "model": MODEL, "now": self.clock or (lambda: NOW), "get": get, "send": send, "key": KEY,
                    "pause": lambda s: None, "domains_path": listed, "say": lambda line: self.did.append(("say", line)),
                    **over}
            return bench.run(source, inputs or Inputs(), **args)

        def files(self):
            """{a file's path under the source's bench folder: its bytes}, of the one run there is."""
            runs = sorted(self.folder.iterdir()) if self.folder.is_dir() else []
            return {str(p.relative_to(runs[0])): p.read_bytes() for p in sorted(runs[0].rglob("*")) if p.is_file()} \
                if runs else {}

        def rows(self):
            return json.loads(self.files()["rows.json"])

        def of(self, kind):
            return [d for d in self.did if d[0] == kind]

        @property
        def said(self):
            return "\n".join(line for _, line in self.of("say"))
    w = World()
    w.did, w.root, w.stores = [], root, [root / s / "store.db" for s in (SOURCE, ps.LEDGER_SOURCE)]
    w.before = [p.read_bytes() for p in w.stores]
    return w


def two(**starts) -> Inputs:
    return Inputs(game("501"), game("502", **starts))


# ---- what a run leaves -----------------------------------------------------------------------------------------------

def test_a_whole_run_leaves_its_files_and_nothing_else(world):
    world.folder.mkdir()
    os.chmod(world.folder, 0o755)                                      # an earlier run's folder, opened up by hand
    old = os.umask(0)
    try:
        assert world.go(reply()) == 0
    finally:
        os.umask(old)
    assert [p.name for p in world.folder.iterdir()] == ["20261222T223000Z"]
    page = hashlib.sha256(PAGE.encode()).hexdigest()
    files = world.files()
    assert sorted(files) == ["call-1.answer.txt", "call-1.request.json", f"pages/{page}.html", "rows.json"]
    ((_, body, key, model, at_the_send),) = world.of("send")
    assert files["call-1.request.json"] == body and key is KEY and model == MODEL
    assert files["call-1.answer.txt"].decode() == reply().text and files[f"pages/{page}.html"] == PAGE.encode()
    # the request, the page and the open call were on disk when it was sent
    assert at_the_send["call-1.request.json"] == body and f"pages/{page}.html" in at_the_send
    assert json.loads(at_the_send["rows.json"])["calls"][0]["settlement"] is None
    assert "call-1.answer.txt" not in at_the_send
    for p in [world.folder, *world.folder.rglob("*")]:
        assert stat.S_IMODE(p.stat().st_mode) == (0o700 if p.is_dir() else 0o600), p
    assert [p.read_bytes() for p in world.stores] == world.before
    assert sorted(p.name for p in (world.root / SOURCE).iterdir()) == ["bench", "payloads", "receipts", "store.db"]
    assert [*(world.root / SOURCE / "payloads").iterdir(), *(world.root / SOURCE / "receipts").iterdir()] == []
    assert bench.FOLDER == destroy.BENCH                            # so private-destroy counts it by its name


def test_private_destroy_counts_and_removes_what_a_run_left(world, tmp_path, monkeypatch):
    """Spec 6: "§4 destroys them with the source". A run's folder holds a folder of its own, pages/."""
    assert world.go(reply(), reply(), inputs=two(), games=["501", "502"], urls=URLS) == 0
    files = world.files()
    assert len(files) == 7 and sum(name.startswith("pages/") for name in files) == 2
    (tmp_path / "private-backups").mkdir(mode=0o700)
    monkeypatch.setattr(store, "PRIVATE_BACKUP_DIR", tmp_path / "private-backups")
    receipts, lines = [], []
    assert destroy.run(SOURCE, "addendum 1 item 1", write_receipt=receipts.append, echo=lines.append,
                       runner=lambda argv: (3, "disabled" if "is-enabled" in argv else "inactive")) == 0, lines
    assert receipts[0]["bench"] == {"files": 7, "bytes": sum(map(len, files.values()))}
    assert all(name in "\n".join(lines) for name in files) and not (world.root / SOURCE).exists()


def test_a_calls_record_is_in_the_stores_own_shapes(world):
    """Spec 6: "each call's record and input manifest in the ledger's and manifest's own shapes". A store of each type
    takes the rows as they are, the lineage's name and a link's position apart."""
    from sqlalchemy import create_engine
    assert world.go(reply(), urls=URLS) == 0
    (r,) = world.rows()["calls"]
    prompt = rq.load_prompt(PROMPT)
    lineage = f"nhl_starting_goalie|{SOURCE}|{MODEL}|{prompt.sha256}|{rq.builder_version('claude')}"
    assert r["bench"] == bench.NOTE and r["lineage_would_be"] == lineage
    (claim,), observations = r["claims"], r["observations"]
    engine = create_engine("sqlite://")
    with engine.begin() as conn:
        ps.create_tables(conn, "ledger")
        ps.create_tables(conn, "inferred")
        for row in (r["reservation"], r["settlement"]):
            conn.execute(ps.inferred_calls.insert().values(**row))
        for n, o in enumerate(observations, 1):
            assert o.pop("position") == n
            conn.execute(ps.inferred_observations.insert().values(**o))
        conn.execute(ps.inferred_call_inputs.insert().values(**r["facts"]))
        assert claim.pop("lineage_would_be") == lineage
        conn.execute(ps.inferred_assertions.insert().values(**claim, lineage=lineage))
    columns = {t: {c.name for c in t.columns} - {"id"} for t in (ps.inferred_observations, ps.inferred_assertions)}
    assert set(observations[0]) == columns[ps.inferred_observations]
    assert set(claim) | {"lineage"} == columns[ps.inferred_assertions]
    assert set(r["reservation"]) == {"call_id", "row_kind", *ps._RESERVATION_ROW}
    assert set(r["settlement"]) == {"call_id", "row_kind", *ps._SETTLEMENT_ONLY}
    assert set(r["facts"]) == {"tier", "call_id", "row_kind", *ps._FACTS_ROW}
    body = world.files()["call-1.request.json"]
    assert r["facts"]["request_body_sha256"] == hashlib.sha256(body).hexdigest()
    assert (r["reservation"]["bound_tokens"], r["settlement"]["outcome"]) == (len(body) + 1024 + 4096, "answered")
    assert json.loads(r["reservation"]["games"]) == [{"game": "api_hockey:501", "sides": ["home", "away"],
                                                      "bucket": "LATE"}]
    assert json.loads(claim["claim"]) == {"name_printed": NAMES[0], "name_short": "Z. Quillfeather"}
    assert json.loads(claim["evidence"]) == [{"position": 1, "url": URLS[0],
                                              "shown_published_at": "2026-12-22T15:30:00Z"}]
    assert claim["call_id"] == r["reservation"]["call_id"] == r["settlement"]["call_id"] == r["facts"]["call_id"]
    # what was handed is what is recorded, and each observation's page is a file of this run
    handed = json.loads(json.loads(body)["messages"][0]["content"])["pages"]
    assert [p["text"] for p in handed] == [o["text"] for o in observations]
    for o in observations:
        kept = world.root / o["payload_path"]
        assert kept.is_relative_to(world.folder) and hashlib.sha256(kept.read_bytes()).hexdigest() == o["page_sha256"]


def test_rows_json_says_what_the_run_was_and_what_it_read(world):
    assert world.go(reply(), urls=URLS, max_calls=3, max_pages=4) == 0
    rows, prompt = world.rows(), rq.load_prompt(PROMPT)
    pages, _ = rows.pop("pages"), rows.pop("calls")
    assert rows == {"bench": bench.NOTE, "source": SOURCE, "provider": "claude", "model": MODEL, "prompt_file": PROMPT,
                    "prompt_version": prompt.version, "prompt_sha256": prompt.sha256,
                    "builder_version": rq.builder_version("claude"), "max_calls": 3, "max_pages": 4,
                    "games_asked": ["501"],
                    "started_at": "2026-12-22T22:30:00Z", "ended_at": "2026-12-22T22:30:00Z"}
    assert "test rows" in bench.NOTE and (pages["asked"], pages["failed"], pages["not_asked"]) == (2, {}, 0)
    assert pages["read"][1] == {
        "list_place": 2, "url": URLS[1], "sha256": hashlib.sha256(UNDATED.encode()).hexdigest(), "bytes": len(UNDATED),
        "fetched_at": "2026-12-22T22:30:00Z", "shown_published_at": None, "shown_cause": "not shown",
        "shown_time_rule": "meta:article:published_time"}


def test_two_addresses_with_the_same_page_keep_it_once(world):
    world.pages[URLS[1]] = Answer(PAGE)
    assert world.go(reply(), urls=URLS) == 0
    assert [name for name in world.files() if name.startswith("pages/")] == [
        f"pages/{hashlib.sha256(PAGE.encode()).hexdigest()}.html"]
    assert len(world.rows()["pages"]["read"]) == len(world.rows()["calls"][0]["observations"]) == 2


def test_each_game_is_trimmed_by_its_own_pool_as_of_the_run(world):
    """634 item 2(d): the trim keeps "a paragraph that names a goalie of either club's pool"."""
    world.pages[URLS[0]] = Answer(f"<p>{NAMES[1]} skated early.</p><p>{NAMES[3]} skated late.</p>")
    inputs = two()
    inputs.pools = {"api_hockey:501": ("Z. Quillfeather",), "api_hockey:502": ("B. Thistlewood",)}
    assert world.go(reply(), reply(), inputs=inputs, games=["501", "502"]) == 0
    assert inputs.asked == [("api_hockey:501", NOW), ("api_hockey:502", NOW)]
    assert [[o["text"] for o in r["observations"]] for r in world.rows()["calls"]] == [
        [f"{NAMES[1]} skated early."], [f"{NAMES[3]} skated late."]]


def test_no_key_of_a_bench_file_is_lineage(world):
    """376 item 2(d): a test row is of no lineage, so none can be read as one."""
    world.go(reply())

    def keys(v):
        if isinstance(v, dict):
            return set(v).union(*map(keys, v.values()))
        return set().union(*map(keys, v)) if isinstance(v, list) else set()
    found = keys(world.rows())
    assert "lineage" not in found and "lineage_would_be" in found


def test_it_reads_no_ledger_no_cap_and_no_register(world, monkeypatch):
    """376 item 1(b): "no spend cap during the controlled tests"; spec 4: the bench "never takes the ledger's lock"."""
    def never(*_a, **_kw):
        raise AssertionError("the bench read what is the timer's alone")
    for module, name in ((store, "ledger_lock"), (ledger, "read_caps"), (ledger, "used_today"), (register, "_read")):
        monkeypatch.setattr(module, name, never)
    for p in sorted((world.root / ps.LEDGER_SOURCE).rglob("*"), reverse=True):
        p.unlink() if p.is_file() else p.rmdir()
    (world.root / ps.LEDGER_SOURCE).rmdir()
    assert world.go(reply()) == 0


# ---- the two bounds --------------------------------------------------------------------------------------------------

def test_the_bounds_are_printed_before_anything_is_read(world, monkeypatch):
    """376 item 2(b): "both arguments the run prints first and stops at"."""
    real = {"prompt": rq.load_prompt, "list": domains.get}

    def noting(what):
        def read(*a, **kw):
            world.did.append((what,))
            return real[what](*a, **kw)
        return read
    monkeypatch.setattr(rq, "load_prompt", noting("prompt"))
    monkeypatch.setattr(domains, "get", noting("list"))
    games = Inputs(game("501"), game("502"), game("503"))
    assert world.go(reply(), inputs=games, games=["501", "502", "503"], max_calls=1, max_pages=1, urls=URLS) == 0
    kinds = [d[0] for d in world.did]
    assert kinds[:6] == ["say", "say", "say", "prompt", "say", "list"]
    lines = [d[1] for d in world.did if d[0] == "say"]
    assert lines[0].startswith("BENCH, by hand. It stops at 1 provider call(s) and at 1 fetched page(s)")
    prompt = rq.load_prompt(PROMPT)
    assert lines[1:4] == [
        f"  source {SOURCE}, provider claude, model {MODEL}",
        "  games asked for: 3 (501, 502, 503); to be called 1, left out by --max-calls 2",
        f"  prompt {PROMPT}, version 1, sha256 {prompt.sha256}; builder {rq.builder_version('claude')}"]
    # and it stopped at both
    assert world.of("get") == [("get", URLS[0])] and len(world.of("send")) == 1
    assert "PAGES: asked for 1, read 1, failed 0; left out by --max-pages 1" in lines
    assert world.rows()["games_asked"] == ["501", "502", "503"] and len(world.rows()["calls"]) == 1


def test_one_fetch_serves_every_game_in_the_order_given(world):
    assert world.go(reply(), reply(), inputs=two(), games=["502", "501"]) == 0
    assert [d[0] for d in world.did if d[0] != "say"] == ["get", "send", "send"]
    assert [r["game"] for r in world.rows()["calls"]] == ["api_hockey:502", "api_hockey:501"]
    assert {"call-1.request.json", "call-2.request.json"} < set(world.files())


# ---- every refusal comes before any fetch ----------------------------------------------------------------------------

@pytest.mark.parametrize("over, words", [
    ({"source": "other_news"}, "is not on the domain list"),
    ({"games": ["501", "999"]}, "'999'"), ({"games": ["501", " 501"]}, "asked for twice: api_hockey:501"),
    ({"games": []}, "no game was asked for"),
    ({"games": ["501", "999"], "max_calls": 1}, "'999'"),                         # one bad game refuses the run
    ({"now": lambda: START}, "its start has passed: api_hockey:501"), ({"key": None}, "CREDENTIALS_DIRECTORY is unset"),
    ({"model": "a model"}, "the model must be named"), ({"model": ""}, "the model must be named"),
    ({"provider": "other"}, "no provider plug has that name"), ({"prompt_file": "prompts/none.md"}, "cannot be read"),
    ({"max_calls": 0}, "--max-calls is not a whole number"), ({"max_calls": True}, "--max-calls is not"),
    ({"max_pages": 0}, "--max-pages is not a whole number"), ({"max_pages": "3"}, "--max-pages is not")])
def test_a_refusal_fetches_nothing_sends_nothing_and_leaves_no_folder(world, over, words):
    assert world.go(reply(), **over) == 2
    assert world.of("get") == world.of("send") == [] and not world.folder.exists()
    last = world.of("say")[-1][1]
    assert last.startswith("REFUSED: ") and words in last


def test_a_started_game_past_max_calls_refuses_the_run_too(world):
    assert world.go(inputs=two(start=NOW), games=["501", "502"], max_calls=1) == 2
    assert world.of("get") == [] and "api_hockey:502" in world.said


def test_a_held_lock_no_store_and_no_private_folder_are_refused(world, monkeypatch):
    with store.source_lock(SOURCE, world.root):
        assert world.go(reply()) == 2
    assert "is held by another process" in world.said and not world.folder.exists()
    (world.root / SOURCE / "store.db").write_bytes(b"")               # spec 4: "a migrated `store.db`"
    assert world.go(reply()) == 2 and "is not migrated" in world.said
    (world.root / SOURCE / "store.db").unlink()
    assert world.go(reply()) == 2 and "is not a store file" in world.said
    monkeypatch.delenv("SP_PRIVATE_DIR")
    assert world.go(reply()) == 2 and "SP_PRIVATE_DIR is unset" in world.said
    assert world.of("get") == world.of("send") == [] and not world.folder.exists()


def test_a_store_left_by_a_crash_inside_a_commit_does_not_refuse_the_run(world):
    """The timer's run was killed as it wrote: the store's journal is rolled back, which SQLite cannot do "ro"."""
    db = world.root / SOURCE / "store.db"
    con = sqlite3.connect(db, isolation_level=None)
    con.execute("PRAGMA cache_size = 1")                               # so that rows reach the file before the commit
    con.execute("BEGIN")
    for n in range(50):
        con.execute("INSERT INTO inferred_observations (tier, text, text_sha256, page_url, page_sha256, payload_path, "
                    "trim_version, fetched_at) VALUES ('inferred', ?, ?, 'x', 'x', 'x', 'x', 'x')", ("x" * 5000, n))
    left = {f: f.read_bytes() for f in (db, db.with_name("store.db-journal"))}
    con.execute("ROLLBACK")
    con.close()
    for f, was in left.items():
        f.write_bytes(was)
    assert world.go(reply()) == 0
    assert db.read_bytes() == world.before[0] and not db.with_name("store.db-journal").exists()


def test_a_folder_that_is_there_is_refused_and_not_written_into(world, tmp_path):
    there = world.folder / "20261222T223000Z"
    there.mkdir(parents=True)
    assert world.go(reply()) == 2 and "is there already" in world.said
    assert list(there.iterdir()) == []
    there.rmdir()
    world.folder.rmdir()
    world.folder.symlink_to(tmp_path)
    assert world.go(reply()) == 2 and "is not a real folder" in world.said
    assert world.of("get") == [] and not (tmp_path / there.name).exists()


def test_a_folder_that_cannot_be_made_is_refused(world, monkeypatch):
    make = bench.Path.mkdir

    def no(self, *args, **kw):
        if self == world.folder:
            raise PermissionError(13, "Permission denied")
        make(self, *args, **kw)
    monkeypatch.setattr(bench.Path, "mkdir", no)
    assert world.go(reply()) == 2 and "cannot be made (PermissionError)" in world.said and world.of("get") == []


def test_the_lock_is_held_to_the_end_and_let_go(world):
    held = []

    def say(line):
        try:
            with store.source_lock(SOURCE, world.root):
                held.append(False)
        except store.Refused:
            held.append(True)
    assert world.go(reply(), say=say) == 0
    assert held == [False] * 4 + [True] * (len(held) - 4) and len(held) > 8
    with store.source_lock(SOURCE, world.root):
        pass


# ---- a call that is not sent, and one that is not answered -----------------------------------------------------------

def test_each_games_start_is_read_again_right_before_its_call(world):
    """375 item 2(e): forward only. The second game starts while the first is being answered."""
    late = NOW + timedelta(minutes=2)
    times = iter([NOW, NOW, NOW, late, late, late])
    world.clock = lambda: next(times)
    assert world.go(reply(), inputs=two(start=late), games=["501", "502"]) == 1
    assert len(world.of("send")) == 1 and world.rows()["calls"][1]["not_sent"] == bench.STARTED
    assert "CALL 2, game api_hockey:502: NOT SENT, its start has passed" in world.said
    assert "call-2.request.json" not in world.files()


def test_the_bucket_and_the_claims_go_by_the_pages_fetch_time(world):
    """634 item 4(b): "by the claim's fetch time against the stored start". The page is read as LATE still holds, and
    the call is made a minute after it ended."""
    read = START - timedelta(minutes=45)
    times = iter([NOW, read] + [read + timedelta(minutes=1)] * 3)
    world.clock = lambda: next(times)
    assert world.go(reply()) == 0
    (r,) = world.rows()["calls"]
    assert r["bucket"] == "LATE" and r["claims"][0]["fetched_at"] == "2026-12-22T23:15:00Z"
    assert r["reservation"]["started_at"] == r["settlement"]["ended_at"] == "2026-12-22T23:16:00Z"


def test_no_page_and_no_text_left_are_no_call_and_exit_1(world):
    world.pages[URLS[0]] = Answer("", 404)
    assert world.go() == 1
    assert "PAGES: asked for 1, read 0, failed HTTP 404: 1; left out by --max-pages 0" in world.said
    assert f"NOT SENT, {bench.NO_PAGE}" in world.said and world.of("send") == []
    assert world.rows()["pages"]["failed"] == {"HTTP 404": 1}


def test_a_game_no_page_speaks_of_is_not_sent(world):
    world.pages[URLS[0]] = Answer("<html><body><p>Parking is free.</p></body></html>")
    assert world.go() == 1 and world.of("send") == []
    (r,) = world.rows()["calls"]
    assert r["not_sent"] == bench.NO_TEXT and r["trim"] == {call.PAGES_EMPTY: 1, call.OTHER: 1}
    assert world.of("say")[-2][1] == f"  {call.PAGES_EMPTY}: 1, {call.OTHER}: 1"           # it is in the totals


def test_a_call_that_is_refused_before_it_is_sent_does_not_end_the_run(world):
    """It is said in the refusal's own words, and the next game's call is made."""
    bare = dataclasses.replace(game("501"), provider_ids={"api_hockey": ""})
    inputs = two()
    inputs.games["501"] = bare
    assert world.go(reply(), inputs=inputs, games=["501", "502"]) == 1 and len(world.of("send")) == 1
    first, second = world.rows()["calls"]
    assert "carries no provider ids" in first["not_sent"] and first["not_sent"] in world.said
    assert second["settlement"]["outcome"] == "answered"


def test_two_calls_in_a_row_with_no_counts_end_the_asking(world):
    games = Inputs(*(game(str(n)) for n in range(1, 6)))
    ids = [str(n) for n in range(1, 6)]
    assert world.go(SILENT, reply(), SILENT, SILENT, inputs=games, games=ids) == 1
    assert len(world.of("send")) == 4                                  # an answer between two of them starts it again
    assert world.rows()["calls"][4]["not_sent"] == bench.NO_COUNTS
    assert "TOTAL: 5 call(s) planned, 4 sent (answered: 1, failed: 3), not sent the 2 calls before it came back with " \
           "no counts: 1; not reached, or not known to have ended 0" in world.said


def test_failed_calls_that_carry_their_counts_do_not_end_the_asking(world):
    """Only a provider that does not answer does: these were answered, and paid for."""
    games = Inputs(*(game(str(n)) for n in range(1, 5)))
    assert world.go(*[reply(text="no JSON")] * 3, reply(), inputs=games, games=["1", "2", "3", "4"]) == 1
    assert len(world.of("send")) == 4


@pytest.mark.parametrize("given, outcome, cause, code", [
    (reply(home=side("home", "none")), "no_evidence", None, 0),
    (reply(text="no JSON"), "failed", rq.NOT_JSON, 1),
    (reply(text="\ud800"), "failed", rq.NOT_JSON, 1),                  # no UTF-8 has it; it is kept all the same
    (reply(outcome="refused", cause="the provider's refusal", text=None), "refused", "the provider's refusal", 1),
    (reply(outcome="failed", cause="stopped: max_tokens", text=None), "failed", "stopped: max_tokens", 1),
    (SILENT, "failed", "HTTP 529 overloaded_error", 1)])
def test_what_an_answer_comes_to_and_the_next_call_is_still_made(world, given, outcome, cause, code):
    assert world.go(given, reply(), inputs=two(), games=["501", "502"]) == code
    first, second = world.rows()["calls"]
    assert (first["settlement"]["outcome"], first["answer"]["cause"]) == (outcome, cause)
    assert second["settlement"]["outcome"] == "answered"
    assert ("call-1.answer.txt" in world.files()) == (given.text is not None)
    assert f"CALL 1, game api_hockey:501, LATE read: {outcome}" + (f" ({cause})" if cause else "") in world.said


def test_the_model_is_named_as_the_answer_names_it(world):
    """376 item 2(c): "the model's name"; another model than the one asked for is a failed call, and is named."""
    other = reply(outcome="failed", cause="served by another model than the one asked for", text=None,
                  model="example-model-2")
    assert world.go(other, reply(), inputs=two(), games=["501", "502"]) == 1
    assert "\n  model example-model-2; input tokens 900," in world.said
    assert f"\n  models {MODEL}: 1, example-model-2: 1\n" in world.said
    a = world.rows()["calls"][0]["answer"]
    assert (a["model"], a["stop_reason"], a["request_id"]) == ("example-model-2", "end_turn", "req_1")


def test_a_claim_is_judged_by_the_writers_own_rule(world):
    assert world.go(reply(side("home", page=2), side("away", confidence=7))) == 0
    (r,) = world.rows()["calls"]
    assert r["claims"] == [] and r["claims_refused"] == {"evidence outside the call": 1, "confidence": 1}
    assert r["settlement"]["outcome"] == "no_evidence"
    assert "claims that would be kept 0, refused confidence: 1, evidence outside the call: 1" in world.said


def test_a_blank_short_name_is_null_as_the_writer_stores_it(world):
    assert world.go(reply(side("home", short=" "))) == 0
    assert json.loads(world.rows()["calls"][0]["claims"][0]["claim"]) == {"name_printed": NAMES[0], "name_short": None}


# ---- a run that breaks off -------------------------------------------------------------------------------------------

def test_a_run_stopped_in_a_call_leaves_the_request_and_an_open_call(world):
    with pytest.raises(KeyboardInterrupt):
        world.go(KeyboardInterrupt())
    files, (r,) = world.files(), world.rows()["calls"]
    assert files["call-1.request.json"] == world.of("send")[0][1]
    assert r["reservation"]["call_id"] and r["settlement"] is None and world.rows()["ended_at"] is None
    with store.source_lock(SOURCE, world.root):                        # and lets the lock go
        pass


def test_an_answer_that_cannot_be_kept_is_still_counted_and_ends_the_asking(world, monkeypatch):
    new = bench._Folder.new

    def full(self, name, data):
        if name.endswith("answer.txt"):
            raise OSError(28, "No space left on device")
        new(self, name, data)
    monkeypatch.setattr(bench._Folder, "new", full)
    assert world.go(reply(), reply(), inputs=two(), games=["501", "502"]) == 1
    assert len(world.of("send")) == 1
    assert (f"CALL 1, game api_hockey:501, LATE read: answered, in 0 s\n  model {MODEL}; input tokens 900, output "
            "tokens 120") in world.said
    assert re.search(r"BROKE OFF, nothing more is sent: OSError at \S+:\d+ \(No space left on device\)", world.said)
    assert "TOTAL: 2 call(s) planned, 1 sent (answered: 1), not sent 0; not reached, or not known to have ended 1" \
        in world.said


def test_a_run_whose_last_rows_cannot_be_written_is_not_whole(world, monkeypatch):
    write = bench._Folder.rows

    def full(self, run):
        if run["ended_at"]:
            raise OSError(28, "No space left on device")
        write(self, run)
    monkeypatch.setattr(bench._Folder, "rows", full)
    assert world.go(reply()) == 1
    assert "BROKE OFF" in world.said and "TOTAL: 1 call(s) planned, 1 sent (answered: 1)" in world.said


def test_an_answer_and_its_counts_are_on_disk_before_a_line_of_it_is_printed(world):
    """The console may be gone by then (a dropped connection, a closed pipe): what was paid for is not lost with it."""
    def say(line):
        if line.startswith("CALL 1"):
            raise BrokenPipeError(32, "Broken pipe")
        world.did.append(("say", line))
    assert world.go(reply(), reply(), inputs=two(), games=["501", "502"], say=say) == 1
    (r,) = world.rows()["calls"]
    assert (r["settlement"]["input_tokens"], r["settlement"]["output_tokens"]) == (900, 120) and len(r["claims"]) == 1
    assert "call-1.answer.txt" in world.files() and len(world.of("send")) == 1


def test_an_error_while_the_pages_are_read_says_its_place_and_not_its_text(world, monkeypatch):
    def odd(_html, _rule):
        raise ValueError(NAMES[0])
    monkeypatch.setattr(bench.pages.inferred_text, "shown_time", odd)
    assert world.go() == 1 and world.of("send") == []
    assert world.of("say")[-1][1].startswith("BROKE OFF, nothing more is sent: ValueError at test_inferred_bench.py:")
    assert NAMES[0] not in world.said


def test_an_error_nobody_foresaw_says_its_place_and_not_its_text(world, monkeypatch):
    """Its text may hold what a page or an answer says. The call was paid for: it is failed with its counts, as the
    reader settles one whose claims cannot be stored."""
    check = bench.writer.check_claims

    def odd(claims, manifest):
        if world.of("send")[1:]:
            raise KeyError(NAMES[0])
        return check(claims, manifest)
    monkeypatch.setattr(bench.writer, "check_claims", odd)
    assert world.go(reply(), reply(), inputs=two(), games=["501", "502"]) == 1
    assert "BROKE OFF, nothing more is sent: KeyError at test_inferred_bench.py:" in world.said
    assert NAMES[0] not in world.said and f"CALL 2, game api_hockey:502, LATE read: failed ({bench.NOT_JUDGED})" \
        in world.said
    assert "2 sent (answered: 1, failed: 1), not sent 0" in world.said and "input tokens 1800, output tokens 240" \
        in world.said
    r = world.rows()["calls"][1]
    assert (r["settlement"]["outcome"], r["settlement"]["input_tokens"], r["claims"]) == ("failed", 900, [])
    assert "call-2.answer.txt" in world.files()


# ---- what is printed -------------------------------------------------------------------------------------------------

def test_what_is_printed_for_each_call_and_in_total(world):
    """376 item 2(c), and spec 6: "The bench measures how far the provider's reported input stays under it"."""
    second = reply(side("home", "likely"), side("away", name=NAMES[2], short="B. Thistlewood", page=2, shown=None),
                   tokens=(1100, 80, None))
    assert world.go(reply(), second, inputs=two(start=START + timedelta(hours=5)), games=["501", "502"],
                    urls=URLS) == 0
    bounds = [len(world.files()[f"call-{n}.request.json"]) + 1024 for n in (1, 2)]
    folder = world.folder / "20261222T223000Z"
    trim = ("pages handed: 2, pages handed with no shown time: 1, paragraphs about something else: 1, paragraphs "
            "dropped for a market word: 1, paragraphs kept: 3")
    twice = re.sub(r"\d+", lambda m: str(2 * int(m.group())), trim)
    lines = [line for _, line in world.of("say")][4:]
    assert lines == [
        "PAGES: asked for 2, read 2, failed 0; left out by --max-pages 0",
        f"  page 1 of the list: {len(PAGE)} bytes, its shown time read",
        f"  page 2 of the list: {len(UNDATED)} bytes, its shown time null (not shown)",
        "CALL 1, game api_hockey:501, LATE read: answered, in 0 s",
        f"  model {MODEL}; input tokens 900, output tokens 120, thinking among them 70; the input's bound {bounds[0]}, "
        f"margin {bounds[0] - 900}",
        "  sides likely: 0, none: 1, stated: 1; claims that would be kept 1, refused no evidence: 1",
        f"  {trim}; pool names 2, its rows left out tied to no club: 2",
        "CALL 2, game api_hockey:502, MORNING read: answered, in 0 s",
        f"  model {MODEL}; input tokens 1100, output tokens 80, thinking among them not said; the input's bound "
        f"{bounds[1]}, margin {bounds[1] - 1100}",
        "  sides likely: 1, none: 0, stated: 1; claims that would be kept 2, refused 0",
        f"  {trim}; pool names 2, its rows left out tied to no club: 2",
        "TOTAL: 2 call(s) planned, 2 sent (answered: 2), not sent 0; not reached, or not known to have ended 0",
        f"  models {MODEL}: 2",
        "  input tokens 2000, output tokens 200, thinking among them 70 (not said by 1 call(s)); call(s) with no "
        "counts 0",
        f"  the input's smallest margin {min(bounds[0] - 900, bounds[1] - 1100)}: overhead_tokens (1024) was not "
        "needed",
        "  sides likely: 1, none: 1, stated: 2; claims that would be kept 3, refused no evidence: 1",
        f"  {twice}",
        f"TEST ROWS ONLY, in {folder}"]


@pytest.mark.parametrize("over_the_body, words", [(0, "was not needed"), (1, "was needed"), (1024, "was needed"),
                                                  (1025, "WAS NOT ENOUGH")])
def test_the_margin_says_whether_the_overhead_was_needed(world, over_the_body, words):
    """The input's bound is the body's bytes and the overhead the prompt names; the overhead is needed once the
    provider reports more tokens than the body has bytes."""
    prompt, body = rq.load_prompt(PROMPT), None

    def send(sent, key, model):
        nonlocal body
        body = sent
        return reply(tokens=(len(sent) + over_the_body, 1, 0))
    assert world.go(send=send) == 0
    assert f"the input's smallest margin {prompt.overhead_tokens - over_the_body}: overhead_tokens (1024) {words}" \
        in world.said



def test_each_call_says_how_long_it_took(world):
    """The timed run is stopped at 30 minutes, so how many games fit in it is part of what the tests are to tell."""
    clock = iter(START - timedelta(minutes=100) + timedelta(seconds=7 * n) for n in range(50))
    assert world.go(reply(), now=lambda: next(clock)) == 0
    assert "LATE read: answered, in 7 s" in world.said


def test_a_read_outside_both_buckets_is_reported_and_made(world):
    """634 item 4(b)'s reads are the timer's: the bench may be run at any hour before the start."""
    assert world.go(reply(), now=lambda: START - timedelta(minutes=30)) == 0
    assert "CALL 1, game api_hockey:501, in neither read: answered" in world.said
    (r,) = world.rows()["calls"]
    assert r["bucket"] is None and json.loads(r["reservation"]["games"])[0]["bucket"] is None


def test_no_name_no_page_word_no_address_no_key_and_no_price_is_printed(world, capfd):
    """375 item 1(ii) and 376 item 2(c): the console is a log, and names, text and prices are not for it."""
    nasty = reply(side("home", name=f"{NAMES[0]} {WORDS}"), side("away", name=NAMES[2], short="B. Thistlewood"))
    failing = reply(text=json.dumps({"sides": [NAMES[0]]}))
    assert world.go(nasty, failing, inputs=two(), games=["501", "502"], urls=URLS) == 1
    printed = world.said + "".join(capfd.readouterr())
    for word in (*NAMES, *WORDS.split(" on ")[:1], "Parking", "example.test", "http", "hockey/", HOME, AWAY,
                 "no-real-key", "$"):
        assert word not in printed, word
    assert NAMES[0] in world.files()["call-1.answer.txt"].decode()      # it is in the host's files, where it may be
    assert not any(b"no-real-key" in data for data in world.files().values())
