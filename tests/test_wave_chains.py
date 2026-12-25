"""THE SECOND WAVE's CHAINS AND WINDOW (ARCHITECT 2026-12-18, addendum 731 item 4(a), verbatim in part: "Q1: WAVE_CODES.
Q2: a new set, its own reason, no switch. Q3: not paged; logged in the capture-only table. Q4: 185 D2 IS AMENDED FOR
THE WAVE ALONE: six lines on intl-daily, no new timer; no shadow export follows them. Q5: NOT YOUR DEFAULT. NO WAVE LINE
ON MORNING-AFTER: a market-only league's sync does not stand in front of evaluate, the Premier League's results export
and the tally. The daily line stores every day's results, Sunday to Tuesday among them. On intl-daily the six go last
among the syncs, before the coverage step, at the cups' risk, with no go_on. Q6: the window's sync-odds only.").

ARCHITECT 2026-12-08, addendum 678 item 2, verbatim in part: "MARKET-ONLY CAPTURE AND NOTHING ELSE: the six leagues'
fixtures, their bookmaker prices and Kalshi's three-way prices; no model, no gate, no venue call, no Desk call (the
CL's template). The capture sits on a tuple of its own, never EXPANSION_CODES (589 item 4)."

The chains (deploy/hosting/chains.py) pinned as built: the six's own tuple, their six intl-daily lines, the
capture-only table, and no other chain naming them; then sp_run and the pager on synthetic inputs (a tmp DB, a fake
cli.py in a tmp checkout, a card file). No network, no real DB, never data/."""
import sqlite3
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "deploy" / "hosting"))

import chains  # noqa: E402
import sp_run  # noqa: E402
import sp_window_page  # noqa: E402

from tests.test_805_coverage_step import _run  # noqa: E402  (intl-daily under sp_run, a fake cli.py)
from tests.test_hosting_pack import _card, _cli, _page, _window_db, sandbox  # noqa: E402,F401

WAVE = ("EL1", "SCO", "NED", "CZE", "AUT", "SUI")                   # addendum 678 item 1, in the plan's order
FIVE = ("PD", "SA", "BL1", "FL1", "ELC")
SERIES = {"EL1": "KXEFLL1GAME", "SCO": "KXSCOTTISHPREMGAME", "NED": "KXEREDIVISIEGAME", "CZE": "KXCZEFLGAME",
          "AUT": "KXAUTBUNDESGAME", "SUI": "KXSWISSLEAGUEGAME"}     # addendum 678 item 1's series


def _naming(code):
    """Every (chain, step) of the static chains whose argv names `code`."""
    return [(name, st) for name, ch in chains.CHAINS.items() for st in ch.get("steps") or [] if code in st]


# ------------------------------------------------------------------ the tuple (Q1)

def test_wave_codes_is_its_own_tuple_never_the_five():
    assert chains.WAVE_CODES == WAVE
    assert chains.KALSHI_CAPTURE_ONLY == chains.EXPANSION_CODES == FIVE         # unchanged: prematch and the pins
    for other in (chains.EXPANSION_CODES, chains.KALSHI_CAPTURE_ONLY, chains.WINDOW_KALSHI, chains.CUP_SCHEDULE):
        assert not set(chains.WAVE_CODES) & set(other), other
    from src.walters import desk_policy as dp
    from src.walters import soccer_expansion as sx
    assert not set(chains.WAVE_CODES) & set(sx.LEAGUES)
    assert not set(chains.WAVE_CODES) & set(dp.SHADOW_VENUE_COMPS)          # never the five's venue stop (589 item 4)


def test_each_wave_code_is_mapped_in_the_adapter_so_the_table_and_the_mapping_land_together():
    """A table step for a code the adapter does not map is a capture that prints nothing and exits 0: the two move
    together (the step carries no --series flag)."""
    from src.adapters.kalshi import KalshiAdapter
    assert {c: KalshiAdapter.SOCCER_GAME_SERIES[c] for c in chains.WAVE_CODES} == SERIES
    assert not set(chains.WAVE_CODES) & set(KalshiAdapter.SOCCER_SERIES_RESERVED)


# ------------------------------------------------------------------ intl-daily (Q4, Q5)

def test_intl_daily_carries_the_six_last_among_the_syncs_before_coverage_with_no_go_on():
    ch = chains.CHAINS["intl-daily"]
    steps = ch["steps"]
    assert len(steps) == 18
    assert steps[11:-1] == [["sync-matches", "--competition", c, "--season", "2026/27"] for c in chains.WAVE_CODES]
    assert steps[-1] == chains.COVERAGE_STEP                                  # coverage last, after the six
    assert all(s[0] in ("sync-teams", "sync-matches") for s in steps[3:-1])   # the cups' pairs, then the six
    assert "go_on" not in ch and not ch.get("continue_on_sync_failure")       # "at the cups' risk, with no go_on"
    assert ch["backup"] == "daily"
    for code in chains.WAVE_CODES:                                           # one line a league, no sync-teams
        assert [st[0] for st in steps if code in st] == ["sync-matches"], code
    assert chains.SHADOW_EXPORT_STEP not in steps                            # Q4: "no shadow export follows them"
    assert "sync-matches" not in chains.UNMETERED                            # metered: designated days skip them
    # Q4: "no new timer": the chain's one timer, daily at 07:20 UTC, as before
    timers = [p.name for p in (ROOT / "deploy" / "hosting" / "systemd").glob("*.timer")
              if "Unit=sp-chain@intl-daily.service" in p.read_text()]
    assert timers == ["sp-intl-daily.timer"]


def test_no_wave_line_on_morning_after_prematch_or_the_midweek_grade():
    """Q5: "NO WAVE LINE ON MORNING-AFTER"; Q6: "the window's sync-odds only" (no prematch line); and no capture on the
    shadow chain (the five's KALSHI_CAPTURE_ONLY lines stay the five's)."""
    for name in ("soccer-morning-after", "soccer-prematch", "pl-midweek-grade"):
        flat = {tok for st in chains.CHAINS[name]["steps"] for tok in st}
        assert not set(chains.WAVE_CODES) & flat, name


def test_every_step_naming_a_wave_code_is_a_sync_and_none_exports_predicts_or_improves():
    """678 item 2: "no model, no gate, no venue call, no Desk call". The static chains name a wave code only in a
    sync-matches (intl-daily's six; soccer-refresh's operator-only EL1 line, which feeds the refresh pot) or a
    sync-kalshi-soccer; the window plan is checked below."""
    for code in chains.WAVE_CODES:
        for name, st in _naming(code):
            assert st[0] in ("sync-matches", "sync-kalshi-soccer"), (name, st)
    named = {(name, st[0]) for code in chains.WAVE_CODES for name, st in _naming(code)}
    assert named == {("intl-daily", "sync-matches"), ("soccer-refresh", "sync-matches")}
    assert chains.CHAINS["soccer-refresh"]["operator_only"] is True           # no timer runs it
    assert not any(code in st and st[0].startswith(("export", "predict", "improve"))
                   for code in chains.WAVE_CODES for ch in chains.CHAINS.values() for st in ch.get("steps") or [])


def test_the_capture_only_table_is_the_five_plus_the_six_one_series_per_step():
    """Q3: "not paged; logged in the capture-only table." The window's capture-only table, never WINDOW_KALSHI."""
    tbl = chains.WINDOW_KALSHI_CAPTURE_ONLY
    assert list(tbl) == [*FIVE, *WAVE]
    assert all(tbl[c] == [["sync-kalshi-soccer", "--competition", c]] for c in WAVE)
    assert not set(tbl) & set(chains.WINDOW_KALSHI)
    assert sp_window_page.CAPTURE_ONLY >= set(WAVE)                          # the pager logs their moves, never pages


@pytest.mark.parametrize("code, step", [("EL1", 12), ("SUI", 17)])
def test_a_failed_wave_line_stops_intl_daily_before_coverage(sandbox, capsys, monkeypatch, code, step):
    """Q5: "at the cups' risk, with no go_on": sp_run's rule, unchanged. A failed wave sync-matches stops the chain, so
    the wave lines after it and the coverage step do not run that day (no host coverage file); the chain's exit is the
    sync's. A failed EL1 line also skips the other five."""
    rc, out, steps, chain, _ = _run(sandbox, capsys, monkeypatch,
                                    {f"sync-matches --competition {code} --season 2026/27": 3})
    assert rc == 3
    assert [s["step"] for s in steps] == list(range(1, step + 1))
    assert [s["exit"] for s in steps] == [0] * (step - 1) + [3]
    assert not any("coverage" in s["command"] for s in steps)
    ran = [c for c in WAVE if any(f"--competition {c} " in s["command"] for s in steps)]
    assert ran == list(WAVE[:WAVE.index(code) + 1])                           # none after the failed line
    assert chain["stopped_at"] == step and chain["steps_ok"] == step - 1 and chain["exit"] == 3
    assert f"  ✗ stopped at step {step}/18" in out


def test_a_clean_run_reaches_coverage_after_the_six(sandbox, capsys, monkeypatch):
    rc, out, steps, chain, _ = _run(sandbox, capsys, monkeypatch, {})
    assert rc == 0 and [s["step"] for s in steps] == list(range(1, 19)) and chain["steps_ok"] == 18
    assert [s["command"] for s in steps[11:17]] == [f"python cli.py sync-matches --competition {c} --season 2026/27"
                                                    for c in WAVE]
    assert steps[-1]["command"] == "python cli.py coverage --json"


# ------------------------------------------------------------------ the window (Q3, Q6)

def test_window_plan_captures_a_wave_league_near_and_imminent_only(sandbox, monkeypatch):
    """The capture-only table's tiering (addendum 164 item 2(a)) holds for the six: NED (+3h, near) and SCO (+1h,
    imminent) get their capture step; EL1 (+10h, far) only its schedule check; CZE (+30h) nothing; AUT (finished)
    nothing. The steps sit after every live Kalshi step (addendum 165 item 4) and before the card. Every step naming a
    wave code is a sync (Q6: the window's sync-odds only); the plan without the table is the same plan less the two."""
    now = datetime(2026, 10, 3, 20, 0)
    _window_db(sandbox / "w.db", now)
    con = sqlite3.connect(sandbox / "w.db")
    ids = {"SCO": 11, "NED": 12, "EL1": 13, "CZE": 14, "AUT": 15}
    con.executemany("INSERT INTO competitions VALUES (?,?,?)", [(i, "SOCCER", c) for c, i in ids.items()])
    fmt = "%Y-%m-%d %H:%M:%S"
    con.executemany("INSERT INTO matches(competition_id, season, status, utc_date) VALUES (?,?,?,?)",
                    [(ids[c], "2026/27", st, (now + timedelta(hours=h)).strftime(fmt))
                     for c, st, h in (("SCO", "SCHEDULED", 1), ("NED", "SCHEDULED", 3), ("EL1", "SCHEDULED", 10),
                                      ("CZE", "SCHEDULED", 30), ("AUT", "FINISHED", 1))])
    con.commit()
    con.close()
    monkeypatch.setenv("DATABASE_URL", f"sqlite:///{sandbox / 'w.db'}")
    plan = sp_run.window_plan(now)
    steps = [" ".join(s) for s in plan["steps"]]
    assert "sync-kalshi-soccer --competition NED" in steps                     # near
    assert "sync-kalshi-soccer --competition SCO" in steps                     # imminent
    assert not any(s.startswith(("sync-kalshi-soccer --competition EL1",       # far: schedule only
                                 "sync-kalshi-soccer --competition CZE",       # outside the window
                                 "sync-kalshi-soccer --competition AUT")) for s in steps)   # finished only
    assert plan["tiers"]["imminent"] == ["SCO"] and "NED" in plan["tiers"]["near"] and "EL1" in plan["tiers"]["far"]
    assert any(s.startswith("sync-matches --competition EL1 --season 2026/27") for s in steps)
    assert "sync-odds --competition NED --season 2026/27 --limit 1" in steps   # the window's sync-odds (Q6)
    # after every live Kalshi step, before the card
    live = {" ".join(st) for sts in chains.WINDOW_KALSHI.values() for st in sts}
    cap = [steps.index(f"sync-kalshi-soccer --competition {c}") for c in ("SCO", "NED")]
    assert max(i for i, s in enumerate(steps) if s in live) < min(cap)
    assert steps[-1] == "window-card --hours 24" and max(cap) < len(steps) - 1
    # no export / predict / call step names a wave code in the plan
    for st in plan["steps"]:
        if any(c in st for c in WAVE):
            assert st[0] in ("sync-matches", "sync-odds", "sync-kalshi-soccer"), st
    cli = _cli()
    for st in plan["steps"]:
        opts = {o for p in cli.commands[st[0]].params for o in (*p.opts, *p.secondary_opts)}
        assert all(tok in opts for tok in st[1:] if tok.startswith("--")), st
    # only the table differs: without it the plan is the same plan less the two capture steps
    monkeypatch.setattr(sp_run, "WINDOW_KALSHI_CAPTURE_ONLY", {})
    without = sp_run.window_plan(now)
    two = {("sync-kalshi-soccer", "--competition", "SCO"), ("sync-kalshi-soccer", "--competition", "NED")}
    assert [s for s in plan["steps"] if tuple(s) not in two] == without["steps"]
    assert plan["skipped_by_proximity"] == without["skipped_by_proximity"] + 1   # EL1's, far


def _wave_move_card(code, ticker):
    """A 6pp+ Kalshi move inside T-3h on one row of wave league `code` (game 1), plus a quiet row (game 2)."""
    lm = {"flag": "late-news?", "threshold_pp": 6.0, "window_h": 3,
          "venues": {"kalshi": {"from": 0.40, "to": 0.33, "move_pp": -7.0, "alarm": True,
                                "from_at": "2026-10-04T14:30:00", "to_at": "2026-10-04T16:05:00",
                                "to_ticker": ticker}}}
    return _card({1: {"competition": code, "sport": "soccer", "engine": "market_only", "tier": None,
                      "late_news_flag": "late-news?", "line_move": lm},
                  2: {"competition": code, "sport": "soccer", "engine": "market_only", "tier": None}})


@pytest.mark.parametrize("code", WAVE)
def test_a_wave_line_move_is_logged_never_paged(sandbox, monkeypatch, capsys, code):
    """Q3: "not paged; logged in the capture-only table." The move is one line in the window's log and the receipt's
    capture_only_moves (addendum 165 item 1's form), no page and no freshen; every other class still pages but the
    stale flag (addendum 795 item 3(A): tests/test_hosting_pack.py, beside the line move's)."""
    ticker = f"{SERIES[code]}-26OCT04HOMAWA-HOM"
    monkeypatch.setenv("SP_WINDOW_STATE", str(sandbox / f"ws-{code}.json"))
    day = datetime(2026, 10, 4, 15, 0, tzinfo=timezone.utc)
    quiet = _card({1: {"competition": code, "sport": "soccer", "engine": "market_only", "tier": None},
                   2: {"competition": code, "sport": "soccer", "engine": "market_only", "tier": None}})
    _page(sandbox, monkeypatch, quiet, day)                                    # baseline (and the day's digest)
    capsys.readouterr()
    rec, sent = _page(sandbox, monkeypatch, _wave_move_card(code, ticker), day + timedelta(hours=1, minutes=5))
    want = (f"· capture-only line move (addendum 165 item 1): {code} {SERIES[code]} {ticker} 0.400->0.330 (-7.0pp) "
            "· 55 min to kickoff · venue kalshi")
    assert capsys.readouterr().out.splitlines() == [want]
    assert rec["capture_only_moves"] == {"count": 1, "lines": [want]}
    assert sent == [] and not rec["paged"]
    assert rec["deltas"]["line_move"] == 0 and rec["freshen_needed"] == []
    # only the line move and the stale flag are held back: a quarantine on a wave row still pages
    monkeypatch.setenv("SP_WINDOW_STATE", str(sandbox / f"ws-q-{code}.json"))
    _page(sandbox, monkeypatch, quiet, day)
    rec, sent = _page(sandbox, monkeypatch, _card({1: {"competition": code, "sport": "soccer", "quarantine": True,
                                                       "engine": "market_only", "tier": None},
                                                   2: {"competition": code, "sport": "soccer",
                                                       "engine": "market_only", "tier": None}}), day)
    assert rec["deltas"]["quarantine"] == 1 and len(sent) == 1 and "QUARANTINE ON" in sent[0][2]
