"""ARCHITECT 2026-12-08, addendum 677 item 5 (#838, option (ii)): the tennis receipt's stored phase counts the
SCHEDULED rows whose ticker day is before the daily re-read's reach and the SCHEDULED rows that carry a settlement.
Counts only, the exit unchanged. SYNTHETIC rows only, in a SQLite file under tmp_path (never data/)."""
from __future__ import annotations

import json
from datetime import date, datetime
from pathlib import Path

from scripts import tennis_certification_receipt as R

SETT = {"kalshi_settlement": {"T-A": {"result": "yes"}}}
TODAY = date(2026, 12, 20)        # the window opens 12-19; the re-read reaches 12-12..12-18; before the reach: < 12-12


def _copy(tmp_path, rows) -> Path:
    """`rows` = (event ticker, status name, extra external_ids or None); one synthetic ATP season, 2026."""
    from sqlalchemy import create_engine
    from sqlalchemy.orm import Session
    from src.db.schema import Base, Competition, Match, MatchStatus, Result, Sport, Team
    path = tmp_path / "copy.db"
    eng = create_engine(f"sqlite:///{path}")
    Base.metadata.create_all(eng)
    with Session(eng) as s:
        comp = Competition(sport=Sport.TENNIS, code="ATP", name="ATP Tennis Match", area="World", type="LEAGUE",
                           external_ids={"kalshi_tennis": "KXATPMATCH"})
        ts = [Team(sport=Sport.TENNIS, name=f"Synthetic {i}", external_ids={"kalshi_tennis": f"ATP|synthetic {i}"})
              for i in range(2)]
        s.add_all([comp, *ts])
        s.flush()
        for ev, st, ext in rows:
            status = MatchStatus[st]
            s.add(Match(sport=Sport.TENNIS, competition_id=comp.id, season="2026", utc_date=datetime(2026, 12, 1, 12),
                        status=status, status_raw="finalized" if ext else "active", home_team_id=ts[0].id,
                        away_team_id=ts[1].id,
                        full_time_result=Result.HOME if status is MatchStatus.FINISHED else None,
                        external_ids={"kalshi_tennis": ev, **(ext or {})}))
        s.commit()
    eng.dispose()
    return path


def _run(tmp_path, capsys, monkeypatch, rows):
    monkeypatch.setattr(R, "utc_today", lambda: TODAY)
    code = R.main(["--db", str(_copy(tmp_path, rows)), "--tour", "ATP"])
    out = capsys.readouterr().out
    tail = json.loads(out.strip().splitlines()[-1].split(" ", 1)[1])
    return code, out, tail


REACH = ("    SCHEDULED whose ticker day is before the daily re-read's reach (before 2026-12-12: the chain's window opens "
         "2026-12-19, its re-read reaches 7 ticker days before that; by this run's UTC date 2026-12-20; 677 item 5): ")
CARRY = "    SCHEDULED carrying a settlement (external_ids['kalshi_settlement'] kept; 677 item 5): "


def test_the_two_counts_read_the_ticker_day_and_the_settlement_of_scheduled_rows_only(tmp_path, capsys, monkeypatch):
    code, out, tail = _run(tmp_path, capsys, monkeypatch, [
        ("KXATPMATCH-26DEC11AAABBB", "SCHEDULED", None),        # before the reach
        ("KXATPMATCH-26DEC12AAABBB", "SCHEDULED", None),        # the reach's first day: inside, not counted
        ("KXATPMATCH-26DEC10CCCDDD", "SCHEDULED", SETT),        # before the reach AND carrying a settlement
        ("KXATPMATCH-26DEC19EEEFFF", "SCHEDULED", SETT),        # carrying a settlement, inside the window
        ("NODAY", "SCHEDULED", None),                           # no ticker day: counted apart, never as past
        ("KXATPMATCH-26NOV01GGGHHH", "FINISHED", SETT),         # not SCHEDULED: in neither count
    ])
    assert code == R.OK, out                                    # counts only: the exit unchanged
    assert REACH + "2 · ticker day not read: 1\n" in out, out
    assert CARRY + "2\n" in out, out
    season = tail["tours"]["ATP"]["seasons"]["2026"]
    assert (season["scheduled_before_reach"], season["scheduled_ticker_day_unread"],
            season["scheduled_carrying_settlement"]) == (2, 1, 2), season
    assert tail["reread_reach"] == {"utc_today": "2026-12-20", "window_opens": "2026-12-19",
                                    "reach_from": "2026-12-12"}, tail


def test_clean_rows_print_zeros_and_no_unread_tail(tmp_path, capsys, monkeypatch):
    code, out, tail = _run(tmp_path, capsys, monkeypatch, [("KXATPMATCH-26DEC18AAABBB", "SCHEDULED", None),
                                                           ("KXATPMATCH-26DEC01CCCDDD", "FINISHED", SETT)])
    assert code == R.OK, out
    assert REACH + "0\n" in out and CARRY + "0\n" in out, out
    assert "ticker day not read" not in out, out


def test_an_empty_settlement_value_is_not_a_settlement(tmp_path, capsys, monkeypatch):
    # the FINISHED and SETTLED_SCALAR checks read the key the same way: an empty value is no settlement kept
    code, out, _ = _run(tmp_path, capsys, monkeypatch, [("KXATPMATCH-26DEC01AAABBB", "SCHEDULED",
                                                         {"kalshi_settlement": {}})])
    assert code == R.OK and REACH + "1\n" in out and CARRY + "0\n" in out, out


def test_the_receipts_constants_are_the_cli_and_the_service_own():
    import cli
    from src.ingestion.service import SETTLEMENT_KEY
    assert R.REREAD_DAYS == cli.TENNIS_MAX_WINDOW_DAYS
    assert R.SETTLEMENT_KEY == SETTLEMENT_KEY
    # the reach is the daily window's opening day less the re-read's lookback (cli._tennis_reread's lo)
    assert R.daily_window(TODAY)[0] == date(2026, 12, 19)
