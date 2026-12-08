"""THE TWIN ACROSS SYNCS, SEEN ON THE STORED RECEIPT (ARCHITECT 2026-12-08, addendum 676 item 2 Q3; DEV 4, #1242): "the
stored receipt prints a line for any UTC day and pair stored under both leagues, a count and the match ids, no new
stop". The key is 649 item 2(d)'s, read on the stored rows: the stored kickoff's UTC day and the two stored team ids
either way round; a row carrying external_ids["api_basketball_week"] is the Cup's (league 422), every other row league
12's (649 item 2(h)).

Every row here is SYNTHETIC: tests/test_nba_certification_receipt.py's `_copy` (seven league-12 rows of NBA 2026 in
their own SQLite file under tmp_path, never data/) plus the Cup rows each case adds. Nothing calls the provider."""
from __future__ import annotations

import json
import sqlite3
from datetime import datetime

import pytest

from src.adapters.api_basketball import WEEK_KEY

LINE = "  stored under both leagues (676 item 2 Q3; the same UTC day and the two teams either way round): "
LABEL = "Synthetic Cup Quarter-finals"


def _copy_plus(tmp_path, cups):
    """`_copy`'s seven league-12 rows (teams 0-3; 906 is team 1 v team 3 at 2026-11-20 00:00), plus one Cup row per
    (provider id, home index, away index, kickoff, label) in `cups`. Returns the path and {provider id: match id}."""
    from sqlalchemy import create_engine
    from sqlalchemy.orm import Session

    from src.db.schema import Competition, Match, MatchStatus, Sport, Team
    from tests.test_nba_certification_receipt import _copy
    path = _copy(tmp_path)
    eng = create_engine(f"sqlite:///{path}")
    with Session(eng) as s:
        comp = s.query(Competition).filter(Competition.code == "NBA").one()
        ts = s.query(Team).order_by(Team.id).all()
        for sid, h, a, when, label in cups:
            s.add(Match(sport=Sport.BASKETBALL, competition_id=comp.id, season="2026", utc_date=when,
                        status=MatchStatus.SCHEDULED, status_raw="NS", home_team_id=ts[h].id, away_team_id=ts[a].id,
                        external_ids={"api_basketball": sid, WEEK_KEY: label}))
        s.commit()
    eng.dispose()
    con = sqlite3.connect(str(path))                                         # the tmp_path copy only, never data/
    ids = {sid: mid for mid, sid in con.execute("SELECT id, json_extract(external_ids, '$.api_basketball') "
                                                "FROM matches")}
    con.close()
    return path, ids


def _receipt(capsys, path, comp="NBA"):
    from scripts import nba_certification_receipt as R
    code = R.main(["--competition", comp, "--db", str(path), "--season", "2026"])
    out = capsys.readouterr().out
    return code, out, json.loads(out.strip().splitlines()[-1].split(" ", 1)[1])


def _line(out):
    hits = [ln for ln in out.splitlines() if ln.startswith(LINE)]
    assert len(hits) == 1, out
    return hits[0]


@pytest.mark.parametrize("label", [LABEL, None])                            # the key present with null is the Cup's
def test_a_cup_row_on_a_league_12_rows_day_and_pair_reversed_is_one_count_with_both_ids_and_the_exit_unchanged(
        tmp_path, capsys, label):
    from scripts import nba_certification_receipt as R
    base_dir, twin_dir = tmp_path / "base", tmp_path / "twin"
    base_dir.mkdir()
    twin_dir.mkdir()
    code0, out0, tail0 = _receipt(capsys, _copy_plus(base_dir, [])[0])
    path, ids = _copy_plus(twin_dir, [("5001", 3, 1, datetime(2026, 11, 20, 23, 59), label)])   # 906's day, reversed
    code, out, tail = _receipt(capsys, path)
    assert code == code0 == R.OK, out                                        # no new stop
    assert _line(out0) == LINE + "0"
    assert tail0["seasons"]["2026"]["both_leagues"] == []
    assert _line(out) == LINE + f"1 · 2026-11-20: league 12 match {ids['906']} / league 422 match {ids['5001']}"
    assert tail["seasons"]["2026"]["both_leagues"] == [{"day": "2026-11-20", "12": [ids["906"]],
                                                         "422": [ids["5001"]]}]
    assert tail["seasons"]["2026"]["by_league"] == {"12": 7, "422": 1}      # 649 item 2(h)'s line is unchanged


def test_the_day_is_the_utc_day_so_a_cup_row_past_midnight_is_no_pair(tmp_path, capsys):
    path, _ = _copy_plus(tmp_path, [("5001", 1, 3, datetime(2026, 11, 21, 0, 0), LABEL),        # 906 is 11-20 00:00
                                    ("5002", 3, 1, datetime(2026, 11, 19, 23, 59), LABEL)])
    _, out, tail = _receipt(capsys, path)
    assert _line(out) == LINE + "0"
    assert tail["seasons"]["2026"]["both_leagues"] == []


def test_another_pair_on_the_same_day_is_no_pair(tmp_path, capsys):
    path, _ = _copy_plus(tmp_path, [("5001", 1, 2, datetime(2026, 11, 20, 1, 0), LABEL)])     # 906 is team 1 v 3
    _, out, _ = _receipt(capsys, path)
    assert _line(out) == LINE + "0"


def test_two_league_12_rows_of_one_day_and_pair_are_not_this_line(tmp_path, capsys):
    """`_copy`'s 901 (FT) and 902 (its CANC twin, reversed) share a UTC day and pair under league 12 alone: the FT-twin
    line's business, never this one's."""
    _, out, _ = _receipt(capsys, _copy_plus(tmp_path, [])[0])
    assert "FT-twin CANCELLED excluded from the counts (kept as stored): 1: provider 902" in out
    assert _line(out) == LINE + "0"


def test_every_id_of_a_day_and_pair_is_named_and_the_days_come_in_order(tmp_path, capsys):
    path, ids = _copy_plus(tmp_path, [("5002", 3, 1, datetime(2026, 11, 20, 3, 0), LABEL),
                                      ("5003", 1, 3, datetime(2026, 11, 20, 4, 0), None),
                                      ("5001", 1, 0, datetime(2026, 11, 5, 2, 0), LABEL)])   # 901/902's day and pair
    code, out, tail = _receipt(capsys, path)
    assert code == 0, out
    first = f"2026-11-05: league 12 match {', '.join(map(str, sorted((ids['901'], ids['902']))))} / league 422 match "
    first += str(ids["5001"])
    second = (f"2026-11-20: league 12 match {ids['906']} / league 422 match "
              f"{', '.join(map(str, sorted((ids['5002'], ids['5003']))))}")
    assert _line(out) == LINE + f"2 · {first} · {second}"
    assert [b["day"] for b in tail["seasons"]["2026"]["both_leagues"]] == ["2026-11-05", "2026-11-20"]


def test_a_row_whose_external_ids_is_unreadable_is_in_no_pair_and_the_exit_is_unchanged(tmp_path, capsys):
    from scripts import nba_certification_receipt as R
    path, ids = _copy_plus(tmp_path, [("5001", 3, 1, datetime(2026, 11, 20, 12, 0), LABEL)])
    con = sqlite3.connect(str(path))                                         # the tmp_path copy only, never data/
    con.execute("UPDATE matches SET external_ids = '{not json' WHERE id = ?", (ids["906"],))
    con.commit()
    con.close()
    code, out, tail = _receipt(capsys, path)
    assert code == R.OK, out
    assert _line(out) == LINE + "0"                                          # never placed in league 12 by guess
    assert tail["seasons"]["2026"]["by_league_unreadable"] == [ids["906"]]


def test_ncaamb_prints_no_such_line(tmp_path, capsys):
    path, _ = _copy_plus(tmp_path, [("5001", 3, 1, datetime(2026, 11, 20, 12, 0), LABEL)])
    _, out, _ = _receipt(capsys, path, comp="NCAAMB")
    assert "stored under both leagues" not in out and "both_leagues" not in out
