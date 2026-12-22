"""THE CALLS LEDGER AND ITS CAPS (inferred-layer PR 2; addendum 634 items 2(e) and 2(l); docs/specs/inferred-layer.md
sections 1.1, 4 and 6). src/private/ledger.py. Synthetic only: throwaway stores under tmp_path, invented names, no
network.

Pins: the two caps' refusals; what a day's use counts; the reservation under one lock (two processes cannot pass a cap
together); the write order (a refused call leaves no manifest, a crash between the two leaves a manifest and no
reservation); a slot asked once; the settlement; a held lock."""
import json
import os
import sqlite3
import subprocess
import sys
import time
from dataclasses import replace
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest
from sqlalchemy import event

from src.private import ledger as lg
from src.private import schema as ps
from src.private import store as st
from src.private import writer as w

ROOT = Path(__file__).resolve().parent.parent
SOURCE = "example_news"
ELEMENT = "nhl_starting_goalie"
NOW = datetime(2026, 12, 22, 20, 15, tzinfo=timezone.utc)
CAPS = lg.Caps(calls=5, tokens=100_000)


@pytest.fixture
def priv(tmp_path, monkeypatch):
    """A private folder (0700) under tmp_path holding an empty ledger and one empty inferred store; no host.env and no
    .env is read (tests/test_private_store.py's `priv`)."""
    c = st._hosting("sp_common")
    monkeypatch.setattr(c, "HOST_ENV", tmp_path / "no-host.env")
    monkeypatch.setattr(c, "_DOTENV_CACHE", {})
    monkeypatch.setenv("SP_BACKUP_DIR", str(tmp_path / "backups"))
    for name in (st.HELD_ENV, lg.CALLS_NAME, lg.TOKENS_NAME):
        monkeypatch.delenv(name, raising=False)
    root = tmp_path / "private"
    root.mkdir()
    os.chmod(root, 0o700)
    monkeypatch.setenv("SP_PRIVATE_DIR", str(root))
    st.init_store(ps.LEDGER_SOURCE, "ledger", root=root)
    st.init_store(SOURCE, "inferred", root=root)
    return root


def calls(priv):
    con = sqlite3.connect(priv / ps.LEDGER_SOURCE / "store.db")
    con.row_factory = sqlite3.Row
    try:
        return [dict(r) for r in con.execute("SELECT * FROM inferred_calls ORDER BY id")]
    finally:
        con.close()


def both(priv):
    """The two stores' files, byte for byte: what a refusal must leave as it was."""
    return [(priv / s / "store.db").read_bytes() for s in (ps.LEDGER_SOURCE, SOURCE)]


def open_files(priv):
    """This process's open files under the private folder: a lock or an engine not let go. Read
    where the system lists them (Linux: the host and CI), else none."""
    held = []
    if not os.path.isdir("/proc/self/fd"):
        return held
    for fd in os.listdir("/proc/self/fd"):
        try:
            held.append(os.readlink(f"/proc/self/fd/{fd}"))
        except OSError:                                     # the listing's own descriptor, closed by now
            pass
    return [p for p in held if p.startswith(str(priv))]


def manifests(priv):
    """The call ids that have a manifest in the domain's store."""
    con = sqlite3.connect(priv / SOURCE / "store.db")
    try:
        return [r[0] for r in con.execute("SELECT call_id FROM inferred_call_inputs WHERE row_kind = 'facts' "
                                          "ORDER BY id")]
    finally:
        con.close()


def used(priv, now=NOW):
    engine = st.engine_for(priv / ps.LEDGER_SOURCE / "store.db", "ro")
    try:
        with engine.connect() as conn:
            return lg.used_today(conn, now)
    finally:
        engine.dispose()


def res(n=1, **over):
    base = {"call_id": f"c{n}", "element": ELEMENT, "game_key": f"game-{n}", "bucket": "LATE",
            "sides": ("home", "away"), "domain": SOURCE, "provider": "example", "model": "example-model",
            "prompt_sha256": "d" * 64, "bound_tokens": 8_000}
    return lg.ReservationIn(**{**base, **over})


def reserve(priv, r, caps=CAPS, now=NOW, before=None):
    """Reserve with the real manifest writer as before(), as the reader will."""
    return lg.reserve(priv, r, caps, now=now, before=before or (lambda: put_manifest(priv, r.call_id)))


def put_manifest(priv, call_id):
    engine = st.engine_for(priv / SOURCE / "store.db")
    try:
        return w.write_manifest(engine, call_id, [w.ObservationIn(
            text="An invented page.", page_url="https://example.test/1", page_sha256="c" * 64,
            payload_path=f"{SOURCE}/payloads/2026-12-22/{'c' * 64}.html", trim_version="1.trim",
            fetched_at="2026-12-22T20:15:00Z", shown_published_at=None, shown_time_rule="none")],
            w.FactsIn("10", "20", "2026-12-22T22:00:00Z", 512, "b" * 64, "1.build"))
    finally:
        engine.dispose()


def never():
    raise AssertionError("before() must not run for a refused call")


# --- The caps (spec 6; 634 item 2(e)) ---------------------------------------

def test_the_caps_are_read_by_their_two_names_from_the_settings(priv, monkeypatch, tmp_path):
    assert (lg.CALLS_NAME, lg.TOKENS_NAME) == ("SP_INFERRED_DAILY_CALLS", "SP_INFERRED_DAILY_TOKENS")
    env = tmp_path / "host.env"
    env.write_text("SP_INFERRED_DAILY_CALLS=40\nSP_INFERRED_DAILY_TOKENS=250000\n")
    monkeypatch.setattr(st._hosting("sp_common"), "HOST_ENV", env)
    assert lg.read_caps() == lg.Caps(40, 250_000)
    monkeypatch.setenv("SP_INFERRED_DAILY_CALLS", " 7 ")
    assert lg.read_caps() == lg.Caps(7, 250_000)


@pytest.mark.parametrize("name", [lg.CALLS_NAME, lg.TOKENS_NAME])
@pytest.mark.parametrize("value", [None, "", "  ", "0", "-3", "+3", "2.5", "1e6", "1_000", "ten", "٣", "9" * 5000])
def test_a_cap_that_is_unset_or_not_a_whole_number_is_refused_by_name(name, value):
    values = {lg.CALLS_NAME: "5", lg.TOKENS_NAME: "100", name: value}
    with pytest.raises(st.Refused, match=name) as e:
        lg.read_caps(values.get)
    if value and value.strip() and value != "0":
        assert value not in str(e.value)                    # the value is never echoed


@pytest.mark.parametrize("bad", [None, 0, True, 5.0, float("nan"), float("inf")])
def test_caps_that_would_be_no_cap_cannot_be_made(bad):
    """1 > NaN is False: a NaN cap would let every call through."""
    for caps in ((bad, 100), (5, bad)):
        with pytest.raises(st.Refused, match="SP_INFERRED_DAILY"):
            lg.Caps(*caps)


def test_no_cap_is_set_by_default(priv):
    with pytest.raises(st.Refused, match="SP_INFERRED_DAILY_CALLS is unset"):
        lg.read_caps()


# --- The reservation (spec 1.1 and 6) ---------------------------------------

def test_a_reservation_is_written_whole_after_its_manifest(priv):
    seen = []

    def before():
        seen.append(calls(priv))                            # nothing is in the ledger yet
        with pytest.raises(st.Refused, match="still held"):
            with st.ledger_lock(priv, wait_s=0.0):          # and the ledger's lock is held around it
                pass
        return put_manifest(priv, "c1")
    ids = reserve(priv, res(1), before=before)
    assert seen == [[]] and len(ids) == 1 and manifests(priv) == ["c1"]
    row, = calls(priv)
    assert {k: v for k, v in row.items() if v is not None} == {
        "id": 1, "call_id": "c1", "row_kind": "reservation", "element": ELEMENT, "domain": SOURCE,
        "games": '[{"bucket":"LATE","game":"game-1","sides":["home","away"]}]', "provider": "example",
        "model": "example-model", "prompt_sha256": "d" * 64, "started_at": "2026-12-22T20:15:00Z",
        "bound_tokens": 8_000}
    assert used(priv) == lg.Used(1, 8_000)


def test_the_calls_cap_stops_the_call_after_it_and_leaves_no_manifest(priv):
    caps = lg.Caps(calls=2, tokens=10**9)
    reserve(priv, res(1), caps)
    reserve(priv, res(2), caps)
    before = both(priv)
    with pytest.raises(lg.CapReached, match="SP_INFERRED_DAILY_CALLS is reached: 2 of 2") as e:
        reserve(priv, res(3), caps, before=never)
    assert e.value.cap == lg.CALLS_NAME and isinstance(e.value, st.Refused)
    assert both(priv) == before and open_files(priv) == [] and manifests(priv) == ["c1", "c2"]


def test_the_tokens_cap_counts_this_calls_bound_to_the_token(priv):
    caps = lg.Caps(calls=99, tokens=16_000)
    reserve(priv, res(1), caps)
    before = both(priv)
    with pytest.raises(lg.CapReached, match="8000 of 16000 tokens .* bound is 8001") as e:
        reserve(priv, res(2, bound_tokens=8_001), caps, before=never)
    assert e.value.cap == lg.TOKENS_NAME
    assert both(priv) == before and open_files(priv) == [] and manifests(priv) == ["c1"]
    reserve(priv, res(2), caps)                             # exactly the cap is within it
    assert used(priv) == lg.Used(2, 16_000)


def test_a_day_counts_settled_open_and_failed_calls_as_the_design_says(priv):
    """Settled at the provider's counts; open at its bound; failed with counts at them, with none at its bound; one
    count per call whatever its outcome."""
    caps = lg.Caps(9, 10**9)
    for n in range(1, 7):
        reserve(priv, res(n, bound_tokens=1_000 * n), caps)
    end = NOW + timedelta(seconds=20)
    lg.settle(priv, "c1", ended_at=end, outcome="answered", input_tokens=500, output_tokens=60)
    lg.settle(priv, "c2", ended_at=end, outcome="no_evidence", input_tokens=7, output_tokens=0)
    lg.settle(priv, "c3", ended_at=end, outcome="refused", input_tokens=400, output_tokens=1)
    lg.settle(priv, "c4", ended_at=end, outcome="failed")                                      # keeps 4,000
    lg.settle(priv, "c5", ended_at=end, outcome="failed", input_tokens=30, output_tokens=2)
    assert used(priv) == lg.Used(6, 560 + 7 + 401 + 4_000 + 32 + 6_000)                        # c6 is open: 6,000
    assert [r["outcome"] for r in calls(priv)[6:]] == ["answered", "no_evidence", "refused", "failed", "failed"]


def test_a_settlement_frees_what_its_bound_held(priv):
    caps = lg.Caps(9, 10_000)
    reserve(priv, res(1), caps)
    with pytest.raises(lg.CapReached):
        reserve(priv, res(2), caps, before=never)
    lg.settle(priv, "c1", ended_at=NOW, outcome="answered", input_tokens=1_900, output_tokens=100)
    reserve(priv, res(2), caps)
    assert used(priv) == lg.Used(2, 10_000)


def test_the_day_is_the_utc_day_of_the_reservation(priv):
    """A call reserved yesterday counts nothing today, open or settled today; 23:30 in New York is the next UTC day."""
    one = lg.Caps(1, 10**9)
    reserve(priv, res(1), one, now=datetime(2026, 12, 21, 23, 59, 59, tzinfo=timezone.utc))
    lg.settle(priv, "c1", ended_at=datetime(2026, 12, 22, 0, 0, 9, tzinfo=timezone.utc), outcome="answered",
              input_tokens=5, output_tokens=5)
    assert used(priv) == lg.Used(0, 0)
    reserve(priv, res(2), one, now="2026-12-21T23:30:00-05:00")
    assert calls(priv)[-1]["started_at"] == "2026-12-22T04:30:00Z"
    assert used(priv) == lg.Used(1, 8_000)
    assert used(priv, datetime(2026, 12, 21, 12, tzinfo=timezone.utc)) == lg.Used(1, 10)


def test_a_slot_is_asked_once_on_any_day_and_whatever_became_of_it(priv):
    reserve(priv, res(1))
    lg.settle(priv, "c1", ended_at=NOW, outcome="failed")
    before = both(priv)
    tomorrow = NOW + timedelta(days=1)
    again = res(1, call_id="c2")
    for r in (again, replace(again, sides=("away",)), replace(again, model="other-model")):
        with pytest.raises(lg.SlotTaken, match="never retried") as e:
            reserve(priv, r, now=tomorrow, before=never)
        assert isinstance(e.value, st.Refused)
    assert both(priv) == before and open_files(priv) == [] and manifests(priv) == ["c1"]
    # another bucket, game, element or domain is its own slot
    for n, over in enumerate(({"bucket": "MORNING"}, {"game_key": "game-9"}, {"element": "other_element"},
                              {"domain": "other_news"}), start=2):
        reserve(priv, res(1, call_id=f"c{n}", **over))
    assert len(calls(priv)) == 6


def test_a_ledger_row_whose_games_cannot_be_read_stops_the_next_call(priv):
    with sqlite3.connect(priv / ps.LEDGER_SOURCE / "store.db") as con:
        con.execute("INSERT INTO inferred_calls (call_id, row_kind, element, games, domain, provider, model, "
                    "prompt_sha256, started_at, bound_tokens) VALUES ('x', 'reservation', ?, 'not json', ?, 'p', 'm', "
                    "'s', '2026-12-22T01:00:00Z', 1)", (ELEMENT, SOURCE))
    con.close()
    with pytest.raises(st.Refused, match="unknown"):
        reserve(priv, res(1), before=never)
    assert len(calls(priv)) == 1


def test_a_call_id_already_reserved_is_refused_before_any_manifest(priv):
    reserve(priv, res(1))
    before = both(priv)
    with pytest.raises(st.Refused, match="already in the ledger"):
        reserve(priv, res(1, game_key="game-2"), before=never)
    assert both(priv) == before and open_files(priv) == []


@pytest.mark.parametrize("over", [
    {"call_id": ""}, {"element": " "}, {"game_key": 501}, {"bucket": ""}, {"sides": ()}, {"sides": ("home", "home")},
    {"sides": ("both",)}, {"sides": "home"}, {"sides": None}, {"domain": "Example.News"}, {"domain": ps.LEDGER_SOURCE},
    {"provider": None}, {"model": ""}, {"prompt_sha256": "the prompt itself"}, {"bound_tokens": 0},
    {"bound_tokens": 8_000.0}, {"bound_tokens": True}])
def test_a_reservation_with_a_missing_or_malformed_value_writes_nothing(priv, over):
    with pytest.raises(st.Refused):
        reserve(priv, res(1, **over), before=never)
    assert calls(priv) == [] and manifests(priv) == [] and open_files(priv) == []


def test_a_naive_clock_is_refused(priv):
    with pytest.raises(st.Refused, match="now is not a time"):
        reserve(priv, res(1), now=NOW.replace(tzinfo=None), before=never)


# --- The order of the two writes --------------------------------------------

def test_a_manifest_that_cannot_be_written_leaves_no_reservation(priv):
    def boom():
        raise RuntimeError("synthetic")
    with pytest.raises(RuntimeError, match="synthetic"):
        reserve(priv, res(1), before=boom)
    assert calls(priv) == []
    reserve(priv, res(1))                                   # the lock was let go, and the slot is still free
    assert len(calls(priv)) == 1


def test_every_engine_the_ledger_opens_is_disposed_and_every_file_let_go(priv, monkeypatch):
    opened, disposed, real = [], [], st.engine_for

    def spy(*a):
        engine = real(*a)
        opened.append(1)
        event.listen(engine, "engine_disposed", lambda _e: disposed.append(1))
        return engine
    monkeypatch.setattr(st, "engine_for", spy)
    lg.reserve(priv, res(1), CAPS, now=NOW, before=lambda: None)
    with pytest.raises(lg.SlotTaken):
        lg.reserve(priv, res(1), CAPS, now=NOW, before=never)
    with pytest.raises(ZeroDivisionError):
        lg.reserve(priv, res(2), CAPS, now=NOW, before=lambda: 1 / 0)
    lg.settle(priv, "c1", ended_at=NOW, outcome="failed")
    assert len(opened) == len(disposed) == 4 and open_files(priv) == []


_CRASH = """
import os, sys
sys.path.insert(0, {root!r}); sys.path.insert(0, {tests!r})
from pathlib import Path
import test_inferred_ledger as t
priv = Path({priv!r})
def before():
    t.put_manifest(priv, "c1")
    os._exit(9)
t.reserve(priv, t.res(1), before=before)
"""


def test_a_crash_between_the_manifest_and_the_reservation(priv):
    """The process dies with the manifest committed and no reservation: the call was never sent, nothing counts, the
    lock is free, and the slot can still be asked under a new call_id."""
    code = _CRASH.format(root=str(ROOT), tests=str(ROOT / "tests"), priv=str(priv))
    r = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, timeout=120, env={**os.environ})
    assert r.returncode == 9, r.stderr
    assert manifests(priv) == ["c1"] and calls(priv) == [] and used(priv) == lg.Used(0, 0)
    reserve(priv, res(1, call_id="c2"))
    assert manifests(priv) == ["c1", "c2"] and [c["call_id"] for c in calls(priv)] == ["c2"]


def test_a_reservation_the_database_refuses_leaves_the_ledger_as_it_was(priv):
    with sqlite3.connect(priv / ps.LEDGER_SOURCE / "store.db") as con:
        con.execute("CREATE TRIGGER synthetic BEFORE INSERT ON inferred_calls "
                    "BEGIN SELECT RAISE(ABORT, 'synthetic'); END")
    con.close()
    with pytest.raises(st.Refused, match="the reservation was not written.*synthetic"):
        reserve(priv, res(1))
    assert calls(priv) == [] and manifests(priv) == ["c1"]


_RACE = """
import sys, time
sys.path.insert(0, {root!r}); sys.path.insert(0, {tests!r})
from pathlib import Path
import test_inferred_ledger as t
t.st.LEDGER_WAIT_S = 60.0                                   # a loaded machine: the race is on the cap, not on the wait
who, go, ready = {who!r}, Path({go!r}), Path({ready!r})
ready.touch()
while not go.exists():
    time.sleep(0.005)
won = 0
for n in range(6):
    r = t.res(1, call_id=f"{{who}}-{{n}}", game_key=f"{{who}}-{{n}}", domain=f"{{who}}_news")
    try:
        t.lg.reserve(Path({priv!r}), r, t.lg.Caps({calls}, {tokens}), now=t.NOW, before=lambda: time.sleep(0.01))
        won += 1
    except t.lg.CapReached:
        pass
print(won)
"""


@pytest.mark.parametrize("caps", [(5, 10**9), (99, 5 * 8_000 + 7_999)])
def test_two_processes_racing_on_one_cap_get_exactly_the_caps_number(priv, tmp_path, caps):
    """The cap check and its row are one step under the ledger's lock: 12 tries of two domains' runs, 5 reservations,
    by the calls cap and by the tokens cap."""
    go = tmp_path / "go"
    procs, readies = [], []
    for who in ("a", "b"):
        ready = tmp_path / f"ready-{who}"
        readies.append(ready)
        code = _RACE.format(root=str(ROOT), tests=str(ROOT / "tests"), who=who, go=str(go), ready=str(ready),
                            priv=str(priv), calls=caps[0], tokens=caps[1])
        procs.append(subprocess.Popen([sys.executable, "-c", code], stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                                      text=True, env={**os.environ}))
    try:
        deadline = time.monotonic() + 90
        while not all(p.exists() for p in readies):
            assert time.monotonic() < deadline and all(p.poll() is None for p in procs)
            time.sleep(0.02)
        go.touch()
        out = [p.communicate(timeout=120) for p in procs]
    finally:
        for p in procs:
            if p.poll() is None:
                p.kill()
                p.wait()
    assert [p.returncode for p in procs] == [0, 0], out
    assert sum(int(o) for o, _e in out) == 5
    assert len(calls(priv)) == 5 and used(priv) == lg.Used(5, 40_000)


# --- The settlement (spec 1.1) ----------------------------------------------

def test_a_settlement_is_a_second_row_and_the_reservation_stays_as_it_was(priv):
    reserve(priv, res(1))
    first = calls(priv)
    lg.settle(priv, "c1", ended_at="2026-12-22T15:15:30-05:00", outcome="answered", input_tokens=900, output_tokens=120)
    assert calls(priv)[:1] == first
    assert {k: v for k, v in calls(priv)[1].items() if v is not None} == {
        "id": 2, "call_id": "c1", "row_kind": "settlement", "ended_at": "2026-12-22T20:15:30Z", "input_tokens": 900,
        "output_tokens": 120, "outcome": "answered"}


@pytest.mark.parametrize("over, match", [
    ({"outcome": "done"}, "outcome is one of"), ({"outcome": None}, "outcome is one of"),
    ({"input_tokens": None}, "together"), ({"output_tokens": None}, "together"),
    ({"input_tokens": None, "output_tokens": None}, "only a failed call"),
    ({"input_tokens": -1}, "input_tokens"), ({"input_tokens": True}, "input_tokens"),
    ({"output_tokens": 1.5}, "output_tokens"), ({"input_tokens": 2**63}, "input_tokens"),
    ({"ended_at": "20:15"}, "the call's end"), ({"call_id": ""}, "call's id"),
    ({"call_id": "c9"}, "needs its call's reservation")])
def test_a_settlement_that_breaks_the_rule_writes_nothing(priv, over, match):
    reserve(priv, res(1))
    before = both(priv)
    kw = {"call_id": "c1", "ended_at": NOW, "outcome": "answered", "input_tokens": 9, "output_tokens": 1, **over}
    with pytest.raises(st.Refused, match=match):
        lg.settle(priv, kw.pop("call_id"), **kw)
    assert both(priv) == before and open_files(priv) == []


def test_a_call_settles_once(priv):
    reserve(priv, res(1))
    lg.settle(priv, "c1", ended_at=NOW, outcome="failed")
    before = both(priv)
    with pytest.raises(st.Refused, match="append-only"):
        lg.settle(priv, "c1", ended_at=NOW, outcome="answered", input_tokens=9, output_tokens=1)
    assert both(priv) == before and open_files(priv) == []


# --- The lock and the store (spec 4) ----------------------------------------

def test_a_held_ledger_lock_refuses_the_write_after_its_wait(priv, monkeypatch):
    reserve(priv, res(1))
    before = both(priv)
    monkeypatch.setattr(st, "LEDGER_WAIT_S", 0.2)
    with st.ledger_lock(priv):
        t0 = time.monotonic()
        with pytest.raises(st.Refused, match="still held after 0.2s"):
            reserve(priv, res(2), before=never)
        assert time.monotonic() - t0 >= 0.2
        with pytest.raises(st.Refused, match="still held after 0.2s"):
            lg.settle(priv, "c1", ended_at=NOW, outcome="failed")
    assert both(priv) == before and open_files(priv) == []
    reserve(priv, res(2))                                   # free again


def test_no_ledger_no_reservation_and_none_is_made(priv, tmp_path):
    bare = tmp_path / "bare"
    bare.mkdir()
    os.chmod(bare, 0o700)
    with pytest.raises(st.Refused, match="no store 'inferred_calls'"):
        lg.reserve(bare, res(1), CAPS, now=NOW, before=never)
    assert not (bare / ps.LEDGER_SOURCE).exists()


def test_a_slot_can_be_read_without_reserving_it(priv):
    reserve(priv, res(1))
    slot = {"domain": SOURCE, "element": ELEMENT, "game_key": "game-1", "bucket": "LATE"}
    engine = st.engine_for(priv / ps.LEDGER_SOURCE / "store.db", "ro")
    try:
        with engine.connect() as conn:
            assert lg.slot_taken(conn, **slot) is True
            for over in ({"domain": "other_news"}, {"element": "x"}, {"game_key": "game-2"}, {"bucket": "MORNING"}):
                assert lg.slot_taken(conn, **{**slot, **over}) is False
    finally:
        engine.dispose()


def test_the_ledger_holds_no_page_and_no_answer(priv):
    """Spec 1.1: "It holds no page text, no page hash and no answer text"."""
    reserve(priv, res(1))
    lg.settle(priv, "c1", ended_at=NOW, outcome="answered", input_tokens=9, output_tokens=1)
    held = json.dumps(calls(priv))
    assert "invented page" not in held and "c" * 64 not in held and "b" * 64 not in held
