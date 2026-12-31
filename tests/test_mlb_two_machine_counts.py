"""The seven counts on the two machines' MLB rows of 2026 (DEV 4, Lane D; addendum 822 item 2; #97 comment
7953296699). Item 2(d): "Its tests build the two files in the test's own temporary folder by the repository's schema
and plant each difference the comment names. Count 7 gains planted predictions, since the comment says the scratch
files held none." Made-up games, no real row; nothing under data/ is created or opened."""
import ast
import hashlib
import importlib.util
import os
import shutil
import socket
import subprocess
import sys
from datetime import datetime, timedelta
from pathlib import Path

import pytest

from src.db.schema import (Base, Competition, Match, MatchStatus, Odds, Prediction, PredictionOutcome, Result, Sport,
                           Team)

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts" / "mlb_two_machine_counts.py"
spec = importlib.util.spec_from_file_location("mlb_two_machine_counts", SCRIPT)
tmc = importlib.util.module_from_spec(spec)
sys.modules[spec.name] = tmc
spec.loader.exec_module(tmc)

F, S, O, P = (MatchStatus.FINISHED, MatchStatus.SCHEDULED, MatchStatus.STALE_ORPHAN, MatchStatus.POSTPONED)
SECRET = "Zqxsecret Club"           # a club's name: never printed
RUNS = 7777                         # a score no id holds: never printed
PROB = 0.612345                     # a probability: never printed
GAMES = 1010                        # FINISHED games of 2026, three hours apart: ids 1 to 1010
T0 = datetime(2026, 4, 1, 0, 0)
MADE = datetime(2026, 3, 1)


def start(i):
    return T0 + timedelta(hours=3 * i)


def game(i, **kw):
    """Row i as both machines hold it: two of 30 clubs, a score, its gamePk and the host source's id."""
    home, away = i % 30 + 1, (i + 1 + i // 30 % 28) % 30 + 1
    row = dict(id=i, sport=Sport.MLB, competition_id=1, season="2026", utc_date=start(i), status=F,
               home_team_id=home, away_team_id=away, home_score=i % 9 + 1, away_score=(i // 9) % 7,
               external_ids={"mlb_stats_api": str(700000 + i), "api_baseball": str(150000 + i)})
    row.update(kw)
    return row


def _engine(path):
    from sqlalchemy import create_engine
    return create_engine(f"sqlite:///{path}", future=True)


@pytest.fixture(scope="module")
def base(tmp_path_factory):
    """One file: MLB (competition 1), MLB_SPRING (2) and NFL (3); clubs 1 to 30 holding the key, 31 (an MLB side with
    no key, in no row); 1,010 FINISHED games of 2026; the two pairs' kept rows 4390 and 4446 and the two orphans 50561
    and 50562, SCHEDULED; no prediction."""
    from sqlalchemy import insert
    from sqlalchemy.orm import Session
    path = tmp_path_factory.mktemp("base") / "base.db"
    eng = _engine(path)
    Base.metadata.create_all(eng)
    with Session(eng) as s:
        s.add_all([Competition(id=i, sport=sp, code=c, name=c, area="USA", type="LEAGUE")
                   for i, sp, c in ((1, Sport.MLB, "MLB"), (2, Sport.MLB, "MLB_SPRING"), (3, Sport.NFL, "NFL"))])
        s.add_all([Team(id=t, sport=Sport.MLB, name=SECRET if t == 1 else f"Club {t}",
                        external_ids={"api_baseball": str(t)} if t < 31 else {}) for t in range(1, 32)])
        s.flush()
        s.execute(insert(Match), [game(i) for i in range(1, GAMES + 1)]
                  + [game(4390, utc_date=start(400) + timedelta(minutes=1)),
                     game(4446, utc_date=start(500) + timedelta(minutes=1)),
                     game(50561, status=S, home_score=None, away_score=None, utc_date=start(1020)),
                     game(50562, status=S, home_score=None, away_score=None, utc_date=start(1021))])
        s.commit()
    eng.dispose()
    return path


@pytest.fixture
def pair(base, tmp_path):
    """pair(laptop=fn, host=fn) -> the two paths: copies of the base, each changed by its function on a session. The
    laptop's own bytes differ by one unrelated team, as two machines' files do."""
    from sqlalchemy.orm import Session

    def make(laptop=None, host=None):
        out = {}
        for name, fn in (("laptop", laptop), ("host", host)):
            path = tmp_path / name / f"sports_{name}.db"
            path.parent.mkdir(exist_ok=True)
            shutil.copyfile(base, path)
            eng = _engine(path)
            with Session(eng) as s:
                if name == "laptop":
                    s.add(Team(id=900, sport=Sport.NFL, name="A football club", external_ids={}))
                if fn:
                    fn(s)
                s.commit()
            eng.dispose()
            out[name] = path
        return out
    return make


def run(paths):
    lines = []
    code = tmc.main(["--laptop", str(paths["laptop"]), "--host", str(paths["host"])], out=lines.append)
    return code, "\n".join(lines)


def part(text, head):
    """The lines of one count: from its heading to the next one."""
    lines = text.split("\n")
    i = next(k for k, ln in enumerate(lines) if ln.startswith(head))
    j = next(k for k in range(i + 1, len(lines)) if not lines[k].startswith(" "))
    return "\n".join(lines[i + 1:j])


def patch(s, i, ext=None, drop=(), **kw):
    m = s.get(Match, i)
    for k, v in kw.items():
        setattr(m, k, v)
    m.external_ids = {k: v for k, v in {**m.external_ids, **(ext or {})}.items() if k not in drop}


def add(s, i, **kw):
    s.add(Match(**game(i, **kw)))


def predict(s, mid, computed=MADE, graded=False, factors=None):
    p = Prediction(match_id=mid, model_version="v2", computed_at=computed, home_win_prob=PROB,
                   away_win_prob=1 - PROB, factor_breakdown=factors or {})
    s.add(p)
    s.flush()
    if graded:
        s.add(PredictionOutcome(prediction_id=p.id, actual_result=Result.HOME))


# ------------------------------------------------------------------------------------------------- the clean pair --


def test_two_files_with_no_difference_print_these_lines_and_no_other(pair):
    """822 item 2(c): "what the comment says each count prints, in the comment's order, and nothing more"."""
    paths = pair()
    code, text = run(paths)
    sha = {f: hashlib.sha256(p.read_bytes()).hexdigest() for f, p in paths.items()}
    held = " · ".join(f"{i} predictions 0, outcomes 0" for i in (5218, 5308, 4390, 4446))
    assert code == 0
    assert text.split("\n") == [
        "THE TWO MACHINES' MLB ROWS OF 2026: SEVEN COUNTS (read-only; counts and ids; nothing written)",
        f"--laptop sports_laptop.db · sha256 {sha['laptop']} (the same after the read)",
        f"--host sports_host.db · sha256 {sha['host']} (the same after the read)",
        "1. IDS",
        "  (a) base-set ids on the laptop's file only: 0",
        "  (a) base-set ids on the host's file only: 0",
        "  (b) ids on both that fail the guard: 0",
        "  (c) host rows, not STALE_ORPHAN, with no api_baseball: 0",
        "2. STATUSES (joined rows; laptop / host)",
        "  FINISHED / FINISHED: 1012",
        "  SCHEDULED / SCHEDULED: 2",
        "3. SCORES",
        "  (a) joined rows FINISHED on both whose scores differ:",
        "      NULL ON ONE SIDE 0",
        "      SWAPPED 0",
        "      OTHER 0",
        "      a null score on both 0",
        "  (b) the laptop's file: gamePks held by two or more FINISHED rows: 0",
        "  (b) the host's file: gamePks held by two or more FINISHED rows: 0",
        "  (c) the host's file: rows of the same two clubs at the row's api_baseball_utc:",
        "      5218 · not in the host's base set",
        "      5308 · not in the host's base set",
        "4. START TIMES",
        "  (a) joined rows, utc_date against utc_date:",
        "      under 1 minute: 1014",
        "      1 to 59 minutes: 0",
        "      60 to 719 minutes: 0",
        "      720 or more minutes: 0",
        "  (b) the host's file, not STALE_ORPHAN, api_baseball_utc against utc_date: 0",
        "      under 1 minute: 0",
        "      1 to 59 minutes: 0",
        "      60 to 719 minutes: 0",
        "      720 or more minutes: 0",
        "5. THE 1,000 ROWS A 2027 PRICE STARTS FROM",
        "  (a) the laptop's file: FINISHED rows at the last row's start that fall outside: 0",
        "  (a) the host's file: FINISHED rows at the last row's start that fall outside: 0",
        "  (b) the laptop's file: 5218 outside · 5308 outside · distinct team ids 30",
        "  (b) the host's file: 5218 outside · 5308 outside · distinct team ids 30",
        "  (c) team ids whose games, runs for or runs against differ: 0",
        "  (d) the same for each club's latest 10 rows: 0",
        "6. THE HOST'S CLUB KEYS",
        "  distinct team ids of the base set: 30 · holding api_baseball 30 · without it 0",
        "  MLB teams that hold the key and stand in no 2026 row: 0",
        "  key values held by two teams: 0",
        "7. PREDICTIONS THE HOST WOULD GRADE ON ITS FIRST RUN",
        "  the laptop's file: predictions on FINISHED MLB matches with no outcome 0 · carrying dedupe_569 0 · "
        "computed at or after the stored start 0",
        "  the host's file: predictions on FINISHED MLB matches with no outcome 0 · carrying dedupe_569 0 · "
        "computed at or after the stored start 0",
        "  the laptop's file: " + held,
        "  the host's file: " + held,
        "END: exit 0"]


# ------------------------------------------------------------------------------------------------------ the counts --


def test_1_ids(pair):
    def laptop(s):
        add(s, 60001, status=P, home_score=None, away_score=None)
        patch(s, 11, ext={"mlb_stats_api_prev": ["700011", "1"]}, drop=("mlb_stats_api",))  # the list, first absent

    def host(s):
        s.delete(s.get(Match, 12))
        add(s, 60002, external_ids={"api_baseball": "9"})                                  # a row the fallback made
        patch(s, 13, home_team_id=2)
        patch(s, 14, away_team_id=3, ext={"mlb_stats_api": "5"})
        patch(s, 15, drop=("mlb_stats_api",))
        patch(s, 16, drop=("api_baseball",), ext={"api_baseball_note": "apisports-unavailable"})
        patch(s, 17, drop=("api_baseball",), ext={"api_baseball_note": "another note"})
        patch(s, 18, drop=("api_baseball",))
        patch(s, 19, drop=("api_baseball",), status=O)                                     # retired: not in (c)
    code, text = run(pair(laptop, host))
    g12, g1, g2 = game(12), game(60001), game(60002)
    assert code == 0
    assert part(text, "1. IDS").split("\n") == [
        "  (a) base-set ids on the laptop's file only: 2",
        f"      12 · FINISHED · 2026-04-02T12:00:00Z · teams {g12['home_team_id']}, {g12['away_team_id']}",
        f"      60001 · POSTPONED · {start(60001).isoformat()}Z · teams {g1['home_team_id']}, {g1['away_team_id']}",
        "  (a) base-set ids on the host's file only: 1",
        f"      60002 · FINISHED · {start(60002).isoformat()}Z · teams {g2['home_team_id']}, {g2['away_team_id']}",
        "  (b) ids on both that fail the guard: 3",
        "      13 · home_team_id differs",
        "      14 · away_team_id differs · gamePk differs",
        "      15 · no gamePk on host",
        "  (c) host rows, not STALE_ORPHAN, with no api_baseball: 3",
        "      16 · FINISHED · api_baseball_note 'apisports-unavailable': yes",
        "      17 · FINISHED · api_baseball_note 'apisports-unavailable': no",
        "      18 · FINISHED · api_baseball_note 'apisports-unavailable': no"]
    # what the join does not take enters no count over joined rows: 1,014 less 12, 13, 14 and 15; 11 joins by its list
    assert "      under 1 minute: 1010" in text.split("  (b) the host's file, not")[0]


def test_a_failed_guard_enters_no_count_over_joined_rows(pair):
    def host(s):
        patch(s, 13, home_team_id=2, status=P, home_score=RUNS, utc_date=start(13) + timedelta(days=3))
    _, text = run(pair(host=host))
    assert "      13 · home_team_id differs" in part(text, "1. IDS")
    for head in ("2. ", "3. ", "4. "):
        assert " 13" not in part(text, head)
    assert "/ POSTPONED" not in part(text, "2. ")


def test_the_counts_of_one_file_alone_read_a_row_the_join_did_not_take(pair):
    """"Each file alone", "Host file alone": 3(b) and 4(b) read the host's rows whole. A row the host alone holds and
    one that fails the guard are in both, and in no count over joined rows."""
    def host(s):
        add(s, 60002, utc_date=start(1), external_ids={"mlb_stats_api": "700001", "api_baseball": "9",
                                                       "api_baseball_utc": start(9).isoformat()})
        patch(s, 7, ext={"mlb_stats_api": "5", "api_baseball_utc": start(4).isoformat()})
    _, text = run(pair(host=host))
    assert "      gamePk 700001 · 1, 60002 · DIFFER" in part(text, "3. ")
    alone = part(text, "4. ").split("  (b) the host's file, ")[1]
    assert "      60 to 719 minutes: 1: 7\n      720 or more minutes: 1: 60002" in alone
    assert "  FINISHED / FINISHED: 1011" in part(text, "2. ")                  # 1,012 less row 7


def test_1a_an_id_the_other_file_gives_to_another_row(pair):
    """The machines give out ids apart: an id is on a file where that file's base set holds it."""
    _, text = run(pair(laptop=lambda s: add(s, 60002, competition_id=2), host=lambda s: add(s, 60002)))
    assert "  (a) base-set ids on the laptop's file only: 0" in text
    assert "  (a) base-set ids on the host's file only: 1\n      60002 · FINISHED" in text


def test_the_base_set_is_mlb_of_2026_alone(pair):
    """Another MLB competition's rows of 2026 and MLB's rows of another season, on one file only: in no count of 1 to
    4. The 2025 row is older than the 1,000 rows of count 5."""
    def host(s):
        add(s, 71001, competition_id=2)
        add(s, 71002, season="2025", utc_date=datetime(2025, 5, 1))
    clean, text = run(pair())[1], run(pair(host=host))[1]
    assert text.split("1. IDS")[1] == clean.split("1. IDS")[1]


def test_2_statuses_with_two_differences_that_offset_each_other(pair):
    """749's four rows, and two differences no total shows: 21 FINISHED / POSTPONED and 22 POSTPONED / FINISHED."""
    def laptop(s):
        add(s, 5218, status=O, home_score=None, away_score=None,
            external_ids={"mlb_stats_api_prev": ["705218"], "mlb_stats_api_merged_into": 4390})
        patch(s, 50561, status=O)
        patch(s, 50562, status=O)
        patch(s, 22, status=P)

    def host(s):
        add(s, 5218)
        patch(s, 21, status=P)
    _, text = run(pair(laptop, host))
    assert part(text, "2. ").split("\n") == [
        "  FINISHED / FINISHED: 1010",
        "  FINISHED / POSTPONED: 1",
        "      21 · gamePk 700021",
        "  POSTPONED / FINISHED: 1",
        "      22 · gamePk 700022",
        "  STALE_ORPHAN / FINISHED: 1",
        "      5218 · gamePk 705218",
        "  STALE_ORPHAN / SCHEDULED: 2",
        "      50561 · gamePk 750561",
        "      50562 · gamePk 750562"]


def test_3a_the_score_labels(pair):
    def laptop(s):
        patch(s, 35, home_score=None, away_score=None)
        patch(s, 36, home_score=None)
        patch(s, 37, home_score=None, away_score=2)

    def host(s):
        patch(s, 31, home_score=game(31)["away_score"], away_score=game(31)["home_score"])   # swapped
        patch(s, 32, home_score=RUNS)                                                       # other
        patch(s, 33, away_score=None)                                                       # null on the host alone
        patch(s, 35, home_score=None, away_score=None)                                      # null on both, equal
        patch(s, 37, home_score=None, away_score=3)                                         # null on both, and differs
        patch(s, 38, status=P, home_score=RUNS)                                             # not FINISHED on both
    _, text = run(pair(laptop, host))
    assert part(text, "3. ").split("\n")[1:5] == [
        "      NULL ON ONE SIDE 2: 33, 36", "      SWAPPED 1: 31", "      OTHER 2: 32, 37",
        "      a null score on both 2: 35, 37"]


def test_3b_and_3c_the_pairs_on_the_host_and_the_game_each_took(pair):
    """The host's two copies hold the gamePk of the kept row and another game's result; 3(c) names that game."""
    pk = {5218: 4390, 5308: 4446}

    def laptop(s):
        for i, k in pk.items():
            add(s, i, status=O, home_score=None, away_score=None,
                external_ids={"mlb_stats_api_prev": [str(700000 + k)], "mlb_stats_api_merged_into": k})

    def host(s):
        for i, k in pk.items():
            g = game(k)
            add(s, i, home_team_id=g["home_team_id"], away_team_id=g["away_team_id"], home_score=5, away_score=RUNS,
                utc_date=start(700), external_ids={"mlb_stats_api": str(700000 + k), "api_baseball": str(i),
                                                   "api_baseball_utc": start(i - 4000).isoformat()})
        a, b = game(4390), game(4446)
        add(s, 1500, utc_date=start(1218), home_team_id=a["away_team_id"], away_team_id=a["home_team_id"],
            home_score=RUNS, away_score=5)                                       # the clubs reversed, the same runs
        add(s, 1501, utc_date=start(1218), home_team_id=a["home_team_id"], away_team_id=a["away_team_id"],
            home_score=1, away_score=2)                                          # the same clubs, another score
        add(s, 1502, utc_date=start(1218), home_team_id=30, away_team_id=29)                # other clubs
        add(s, 1503, utc_date=start(1308), home_team_id=b["home_team_id"], away_team_id=b["away_team_id"], status=S,
            home_score=None, away_score=None)                                    # no score to compare
        g = game(1)                                  # two more pairs: the clubs reversed with the same runs, and not
        for i, runs in ((1504, (g["away_score"], g["home_score"])), (1505, (g["home_score"], g["away_score"]))):
            add(s, i, home_team_id=g["away_team_id"], away_team_id=g["home_team_id"], home_score=runs[0],
                away_score=runs[1], external_ids={"mlb_stats_api": f"70000{i - 1503}", "api_baseball": str(i)})
        patch(s, 2, home_team_id=g["home_team_id"], away_team_id=g["away_team_id"], home_score=g["home_score"],
              away_score=g["away_score"])
    _, text = run(pair(laptop, host))
    got = part(text, "3. ").split("\n")
    assert got[5:] == [
        "  (b) the laptop's file: gamePks held by two or more FINISHED rows: 0",
        "  (b) the host's file: gamePks held by two or more FINISHED rows: 4",
        "      gamePk 700001 · 1, 1504 · SAME",
        "      gamePk 700002 · 2, 1505 · DIFFER",
        "      gamePk 704390 · 4390, 5218 · DIFFER",
        "      gamePk 704446 · 4446, 5308 · DIFFER",
        "  (c) the host's file: rows of the same two clubs at the row's api_baseball_utc:",
        "      5218 · 1500 SAME; 1501 DIFFER",
        "      5308 · 1503 DIFFER (a null score)"]


@pytest.mark.parametrize("ext,said", [
    ({}, "no api_baseball_utc on the row"), ({"api_baseball_utc": "soon"}, "its api_baseball_utc cannot be read"),
    ({"api_baseball_utc": "2026-01-01T00:00:00"}, "none"),
    ({"api_baseball_utc": start(5218).isoformat()}, "none")])                    # its own start: never itself
def test_3c_says_why_it_names_no_game(pair, ext, said):
    _, text = run(pair(host=lambda s: add(s, 5218, external_ids={"mlb_stats_api": "1", **ext})))
    assert f"      5218 · {said}" in part(text, "3. ").split("\n")


def test_4_the_classes_at_their_edges(pair):
    """"differences in whole seconds, never julianday, which puts exactly one hour in the class below"."""
    off = {41: 59, 42: 60, 43: 3599, 44: 3600, 45: -3600, 46: 43199, 47: 43200, 48: -86400}

    def host(s):
        for i, sec in off.items():
            patch(s, i, utc_date=start(i) + timedelta(seconds=sec))
        for i, sec in {51: 30, 52: -60, 53: 3600, 54: 43200, 55: 7200}.items():
            patch(s, i, ext={"api_baseball_utc": (start(i) + timedelta(seconds=sec)).isoformat()})
        patch(s, 55, status=O)                                       # retired: not in (b)
        patch(s, 56, ext={"api_baseball_utc": "TBD"})
        patch(s, 57, ext={"api_baseball_utc": "2026-04-08T03:00:00+00:00"})     # an offset is read as one
    _, text = run(pair(host=host))
    assert part(text, "4. ").split("\n") == [
        "  (a) joined rows, utc_date against utc_date:",
        "      under 1 minute: 1007",
        "      1 to 59 minutes: 2",
        "      60 to 719 minutes: 3: 44, 45, 46",
        "      720 or more minutes: 2: 47, 48",
        "  (b) the host's file, not STALE_ORPHAN, api_baseball_utc against utc_date: 6",
        "      under 1 minute: 2",
        "      1 to 59 minutes: 1",
        "      60 to 719 minutes: 1: 53",
        "      720 or more minutes: 1: 54",
        "      cannot be read: 1: 56"]
    assert start(57) == datetime(2026, 4, 8, 3)


# The base's statement takes the 1,000 latest of 1,012 FINISHED rows: ids 13 to 1010 with 4390 and 4446, so row 13's
# start (2026-04-02T15:00) is the last row's.

def test_5_a_score_inside_the_rows_and_a_recent_one(pair):
    def old(s):
        patch(s, 100, home_score=RUNS)
    _, text = run(pair(host=old))
    assert ("  (c) team ids whose games, runs for or runs against differ: 2\n"
            "  (d) the same for each club's latest 10 rows: 0") in text

    def recent(s):
        patch(s, 1010, home_score=RUNS)
    _, text = run(pair(host=recent))
    assert ("  (c) team ids whose games, runs for or runs against differ: 2\n"
            "  (d) the same for each club's latest 10 rows: 2") in text

    def outside(s):
        patch(s, 12, home_score=RUNS)                                 # the 1,001st: read by no price
    _, text = run(pair(host=outside))
    assert "differ: 0\n  (d) the same for each club's latest 10 rows: 0" in text


def test_5_b_the_two_rows_inside_and_a_club_short(pair):
    def host(s):
        add(s, 5218, utc_date=start(900) + timedelta(minutes=5), home_team_id=1, away_team_id=2)
        add(s, 5308, utc_date=start(1), home_team_id=1, away_team_id=2)
    _, text = run(pair(host=host))
    assert "  (b) the laptop's file: 5218 outside · 5308 outside · distinct team ids 30" in text
    assert "  (b) the host's file: 5218 inside · 5308 outside · distinct team ids 30" in text


def test_5_a_tie_at_the_last_row_gives_both_id_orders(pair):
    """The statement has no tie-break: with a row outside at the last row's start, (c) and (d) stand in both orders."""
    def host(s):
        patch(s, 12, utc_date=start(13))
        patch(s, 12, home_score=RUNS)
    _, text = run(pair(host=host))
    assert "  (a) the laptop's file: FINISHED rows at the last row's start that fall outside: 0" in text
    assert "  (a) the host's file: FINISHED rows at the last row's start that fall outside: 1" in text
    a, b = game(12), game(13)
    clubs = {a["home_team_id"], a["away_team_id"], b["home_team_id"], b["away_team_id"]}
    tail = text.split("5. THE")[1].split("6. THE")[0]
    assert (f"  (c) team ids whose games, runs for or runs against differ (ids ascending): {len(clubs)}\n"
            "  (d) the same for each club's latest 10 rows (ids ascending): 0\n"
            "  (c) team ids whose games, runs for or runs against differ (ids descending): 0\n"
            "  (d) the same for each club's latest 10 rows (ids descending): 0\n") in tail


@pytest.mark.parametrize("row,tied", [(13, 0), (12, 1)])
def test_5a_reads_the_instant_and_not_its_stored_spelling(pair, row, tied):
    """One instant stored without its fraction ("2026-04-02 15:00:00") sorts apart in SQL and is the same start: the
    last row spelt so is no tie, and a row outside spelt so is one."""
    from sqlalchemy import text as sql

    def host(s):
        s.execute(sql("UPDATE matches SET utc_date = '2026-04-02 15:00:00' WHERE id = :i"), {"i": row})
    assert start(13) == datetime(2026, 4, 2, 15)
    _, text = run(pair(host=host))
    assert f"  (a) the host's file: FINISHED rows at the last row's start that fall outside: {tied}" in text


def test_5_a_tie_on_both_files_gives_both_orders_though_they_agree(pair):
    """"Above 0, give (c) and (d) for both id orders": also where the two machines hold the same tie."""
    def tie(s):
        patch(s, 12, utc_date=start(13))
    _, text = run(pair(tie, tie))
    assert text.count("that fall outside: 1") == 2
    for order in ("ascending", "descending"):
        assert (f"  (c) team ids whose games, runs for or runs against differ (ids {order}): 0\n"
                f"  (d) the same for each club's latest 10 rows (ids {order}): 0") in text


def test_5_both_orders_where_a_clubs_tenth_and_eleventh_rows_share_a_start(pair):
    """(a) is 0 and the two orders still disagree on (d): both are printed, never one of them as the answer."""
    from sqlalchemy import or_, select

    def tie(s, extra):
        rows = list(s.execute(select(Match).where(Match.id <= GAMES, or_(Match.home_team_id == 1,
                                                                        Match.away_team_id == 1))
                              .order_by(Match.utc_date.desc()).limit(11)).scalars())
        rows[10].utc_date = rows[9].utc_date
        for m in (rows[9], rows[10])[:extra]:                    # on the host: the later id's score differs
            m.home_score = m.home_score + 1
    _, text = run(pair(lambda s: tie(s, 0), lambda s: tie(s, 1)))
    assert text.count("that fall outside: 0") == 2
    got = {ln.split("(ids ")[1].split(")")[0]: ln.rsplit(" ", 1)[1] for ln in text.split("\n")
           if ln.startswith("  (d)")}
    assert set(got) == {"ascending", "descending"} and got["ascending"] != got["descending"]


def test_5_fewer_than_1000_rows_is_said(pair):
    from sqlalchemy import delete
    _, text = run(pair(host=lambda s: s.execute(delete(Match).where(Match.id > 50, Match.id <= GAMES))))
    assert "  the host's file holds fewer than 1,000: 52" in text and "the laptop's file holds fewer" not in text


def test_5_the_statement_is_the_live_paths_own():
    """training._generate_predictions_mlb's prior_q, read from its source and compared as SQL; the 1,000, the threshold
    under which it is read (30) and estimate_run_profiles' ten rows at 0.30 are the comment's numbers."""
    import inspect

    from sqlalchemy import select
    from sqlalchemy.dialects import sqlite
    from sqlalchemy.orm import selectinload

    from src.models.baseball import estimate_run_profiles
    tree = ast.parse((ROOT / "src" / "walters" / "training.py").read_text(encoding="utf-8"))
    fn = next(n for n in ast.walk(tree) if isinstance(n, ast.FunctionDef) and n.name == "_generate_predictions_mlb")
    named = {n.targets[0].id: n.value for n in ast.walk(fn) if isinstance(n, ast.Assign)
             and isinstance(n.targets[0], ast.Name)}
    comp = type("Comp", (), {"id": 1})
    path = eval(compile(ast.Expression(named["prior_q"]), "training.py", "eval"),
                {"select": select, "selectinload": selectinload, "Match": Match, "MatchStatus": MatchStatus,
                 "comp": comp, "season": "2027"})

    def sql(q):
        return str(q.compile(dialect=sqlite.dialect(), compile_kwargs={"literal_binds": True}))
    assert sql(path) == sql(tmc.path_statement(1))
    assert "LIMIT 1000" in sql(path) and tmc.PATH_ROWS == 1000
    assert ast.literal_eval(named["MIN_GAMES_FOR_PROFILES"]) == 30
    sig = inspect.signature(estimate_run_profiles).parameters
    assert sig["recent_window"].default == tmc.RECENT_ROWS and sig["recent_weight"].default == 0.30


@pytest.mark.parametrize("row,equal", [(None, True), (100, False), (1010, False), (12, True)])
def test_5_zero_and_zero_say_the_two_machines_price_alike(pair, row, equal):
    """What (c) and (d) decide, on the model's own profile builder: with both at 0 the clubs' rates are equal."""
    from src.models.baseball import estimate_run_profiles
    from src.walters import mlb_pitchers_gate as mp
    paths = pair(host=(lambda s: patch(s, row, home_score=RUNS)) if row else None)
    rates = []
    for f in ("laptop", "host"):
        with mp.readonly_session(paths[f]) as s:
            rates.append(estimate_run_profiles([
                {"home_team_id": m.home_team_id, "away_team_id": m.away_team_id, "home_score": m.home_score,
                 "away_score": m.away_score, "utc_date": m.utc_date} for m in tmc.path_rows(s)["rows"]]))
    _, text = run(paths)
    zero = "differ: 0\n  (d) the same for each club's latest 10 rows: 0" in text
    assert (rates[0] == rates[1]) is equal and zero is equal


def test_6_the_hosts_club_keys(pair):
    def host(s):
        s.get(Team, 7).external_ids = {}
        s.get(Team, 8).external_ids = {"api_baseball": ""}
        s.get(Team, 9).external_ids = {"api_baseball": 10}               # stored as a number: the path reads str()
        s.get(Team, 31).external_ids = {"api_baseball": "31"}
        s.add(Team(id=32, sport=Sport.NFL, name="Not baseball", external_ids={"api_baseball": "31"}))
    _, text = run(pair(host=host))
    assert part(text, "6. ").split("\n") == [
        "  distinct team ids of the base set: 30 · holding api_baseball 28 · without it 2: 7, 8",
        "  MLB teams that hold the key and stand in no 2026 row: 1: 31",
        "  key values held by two teams: 1",
        "      key '10' · teams 9, 10"]


def _planted_predictions(s):
    """Ten predictions: six ungraded on FINISHED MLB rows (two on one match, one on a 2025 row, one on spring's, one
    on 5218 marked dedupe_569, one computed at the start itself), two graded, one on a SCHEDULED row, one NFL."""
    add(s, 5218, external_ids={"mlb_stats_api": "704390", "api_baseball": "5218"})
    add(s, 70001, season="2025", utc_date=datetime(2025, 5, 1), external_ids={"mlb_stats_api": "600001"})
    add(s, 70002, competition_id=2, season="2026", utc_date=datetime(2026, 3, 20), external_ids={})
    s.add(Match(id=70003, sport=Sport.NFL, competition_id=3, season="2026", utc_date=datetime(2026, 9, 10), status=F,
                home_team_id=1, away_team_id=2, home_score=1, away_score=0, external_ids={}))
    s.flush()
    predict(s, 61)
    predict(s, 61, computed=start(61) + timedelta(seconds=1))
    predict(s, 70001, computed=datetime(2025, 5, 1))
    predict(s, 70002)
    predict(s, 5218, factors={"dedupe_569": {"from_match": 5218, "into": 4390}})
    predict(s, 4390)
    predict(s, 4390, graded=True)
    predict(s, 62, graded=True)
    predict(s, 50561)
    predict(s, 70003)


def test_7_planted_predictions(pair):
    _, text = run(pair(laptop=lambda s: predict(s, 4446, graded=True), host=_planted_predictions))
    assert part(text, "7. ").split("\n") == [
        "  the laptop's file: predictions on FINISHED MLB matches with no outcome 0 · carrying dedupe_569 0 · "
        "computed at or after the stored start 0",
        "  the host's file: predictions on FINISHED MLB matches with no outcome 6 · carrying dedupe_569 1 · "
        "computed at or after the stored start 2",
        "      season '2025', matches 1: 70001",
        "      season '2026', matches 4: 61, 4390, 5218, 70002",
        "  the laptop's file: 5218 predictions 0, outcomes 0 · 5308 predictions 0, outcomes 0 · "
        "4390 predictions 0, outcomes 0 · 4446 predictions 1, outcomes 1",
        "  the host's file: 5218 predictions 1, outcomes 0 · 5308 predictions 0, outcomes 0 · "
        "4390 predictions 2, outcomes 1 · 4446 predictions 0, outcomes 0"]


def test_7_reads_what_evaluate_finished_reads(pair):
    """evaluate_finished's own statement, read from its source and run on the host's file: its predictions with no
    outcome are the ones count 7 counts."""
    from sqlalchemy import select

    from src.walters import mlb_pitchers_gate as mp
    tree = ast.parse((ROOT / "src" / "walters" / "training.py").read_text(encoding="utf-8"))
    fn = next(n for n in ast.walk(tree) if isinstance(n, ast.FunctionDef) and n.name == "evaluate_finished")
    stmt = next(n.value for n in ast.walk(fn) if isinstance(n, ast.Assign) and isinstance(n.targets[0], ast.Name)
                and n.targets[0].id == "stmt")
    q = eval(compile(ast.Expression(stmt), "training.py", "eval"),
             {"select": select, "Prediction": Prediction, "Match": Match, "MatchStatus": MatchStatus,
              "sport": Sport.MLB})
    with mp.readonly_session(pair(host=_planted_predictions)["host"]) as s:
        theirs = [p for p in s.execute(q).scalars() if p.outcome is None]
        ours = tmc.ungraded(s)
        assert ours["n"] == len(theirs) == 6
        assert sorted({p.match_id for p in theirs}) == sorted(i for ids in ours["seasons"].values() for i in ids)


# -------------------------------------------------------------------------------------------- nothing else is said --


def test_no_name_no_score_no_price_and_no_probability_is_printed(pair):
    def host(s):
        _planted_predictions(s)
        patch(s, 1, home_score=RUNS)
        s.add(Odds(match_id=1, bookmaker="SecretBook", market="ML", selection="HOME", price_decimal=1.98765))
    paths = pair(host=host)
    _, text = run(paths)
    for p in paths.values():        # 64 digits that differ at each run: they can hold "7777" by chance, and once did
        sha = hashlib.sha256(p.read_bytes()).hexdigest()
        assert text.count(sha) == 1
        text = text.replace(sha, "")
    for word in (SECRET, "Club ", str(RUNS), str(PROB), "0.38", "SecretBook", "1.98765", "$"):
        assert word not in text


def test_the_two_files_are_unchanged_and_no_file_appears(pair, tmp_path, monkeypatch):
    """822 item 2(b): "It reaches no network and writes nothing." """
    paths = pair(host=_planted_predictions)

    def state():
        return {str(p.relative_to(tmp_path)): hashlib.sha256(p.read_bytes()).hexdigest()
                for p in sorted(tmp_path.rglob("*")) if p.is_file()}
    before = state()

    def no_network(*a, **k):
        raise AssertionError("the network was reached")
    for name in ("socket", "create_connection", "getaddrinfo"):
        monkeypatch.setattr(socket, name, no_network)
    monkeypatch.chdir(tmp_path)
    assert run(paths)[0] == 0
    assert state() == before and len(before) == 2


def test_as_a_command_it_writes_nothing_and_opens_no_default_database(pair, tmp_path):
    """The whole command in its own process, from an empty folder, with the app's database pointed at a file there that
    does not exist: exit 0, and the folder stays empty (no database, no data/). The interpreter caches its own startup
    imports before the script's first line; nothing of the repo's code may be cached."""
    paths, work, cache = pair(), tmp_path / "work", tmp_path / "cache"
    work.mkdir()
    env = {**os.environ, "DATABASE_URL": f"sqlite:///{work / 'app' / 'sports.db'}",
           "PYTHONPYCACHEPREFIX": str(cache)}
    env.pop("PYTHONDONTWRITEBYTECODE", None)
    p = subprocess.run([sys.executable, str(SCRIPT), "--laptop", str(paths["laptop"]), "--host", str(paths["host"])],
                       cwd=work, env=env, capture_output=True, text=True, timeout=120)
    assert p.returncode == 0, p.stdout + p.stderr
    assert p.stdout.rstrip().endswith("END: exit 0") and p.stderr == ""
    assert list(work.iterdir()) == []
    own = cache.joinpath(*ROOT.parts[1:])
    assert [f for d in ("src", "scripts") for f in (own / d).rglob("*.pyc")] + list(own.glob("config*.pyc")) == []


# ------------------------------------------------------------------------------------------------------- the fence --


def refused(paths, *words):
    code, text = run(paths)
    assert code == 2, text
    lines = text.split("\n")
    assert len(lines) == 2 and lines[1].startswith("REFUSED: "), text
    for w in words:
        assert w in lines[1], text


@pytest.mark.parametrize("which", ["laptop", "host"])
@pytest.mark.parametrize("folder", ["data", "DATA"])
def test_a_file_under_a_directory_named_data_is_refused(pair, tmp_path, which, folder):
    """822 item 2(b): "refused under data/"; before anything is read, and as a link too."""
    paths = pair()
    to = tmp_path / folder / "backups" / "sports.db"
    to.parent.mkdir(parents=True)
    shutil.move(paths[which], to)
    refused({**paths, which: to}, f"--{which} ", "under a directory named data (law 5)", "nothing read")
    link = tmp_path / "link.db"
    link.symlink_to(to)
    refused({**paths, which: link}, f"--{which} ", "under a directory named data (law 5)")


@pytest.mark.parametrize("which", ["laptop", "host"])
@pytest.mark.parametrize("sfx", ["-wal", "-shm", "-journal"])
def test_a_sidecar_refuses(pair, which, sfx):
    paths = pair()
    side = paths[which].with_name(paths[which].name + sfx)
    side.write_bytes(b"x")
    refused(paths, f"--{which} ", side.name, "not a fresh .backup copy")


def test_a_wal_mode_copy_with_no_sidecar_is_read(pair):
    """198 item 6(ii): a fresh .backup copy is a WAL-mode file with no sidecars; immutable=1 reads it and makes none."""
    import sqlite3
    paths = pair()
    for p in paths.values():
        con = sqlite3.connect(p)
        assert con.execute("PRAGMA journal_mode=WAL").fetchone() == ("wal",)
        con.close()                                     # the last close checkpoints and removes both sidecars
        assert p.read_bytes()[18:20] == b"\x02\x02" and [f.name for f in p.parent.iterdir()] == [p.name]
    code, text = run(paths)
    assert code == 0 and "  FINISHED / FINISHED: 1012" in text
    assert all([f.name for f in p.parent.iterdir()] == [p.name] for p in paths.values())


def test_a_missing_file_refuses_and_is_never_created(pair, tmp_path):
    paths = {**pair(), "host": tmp_path / "gone.db"}
    refused(paths, "--host ", "no file at")
    assert not paths["host"].exists()


def test_a_file_that_is_no_database_refuses(pair):
    paths = pair()
    paths["laptop"].write_text("not a database, and long enough to be read as a header " * 40)
    refused(paths, "--laptop ", "cannot be read")


def test_the_configured_database_refuses(pair, monkeypatch):
    from src.walters import mlb_pitchers_gate as mp
    paths = pair()
    monkeypatch.setattr(mp, "_app_db", lambda: paths["host"].resolve())
    refused(paths, "--host ", "the app's configured database")


def test_one_file_passed_twice_refuses(pair, tmp_path):
    """One file, or one file's bytes under two names, would print no difference at all."""
    paths = pair()
    refused({"laptop": paths["host"], "host": paths["host"]}, "are one file")
    twin = tmp_path / "twin.db"
    shutil.copyfile(paths["host"], twin)
    refused({"laptop": twin, "host": paths["host"]}, "hold the same bytes")


@pytest.mark.parametrize("which", ["laptop", "host"])
@pytest.mark.parametrize("how", ["bytes", "sidecar"])
def test_a_file_that_changes_during_the_read_refuses(pair, monkeypatch, which, how):
    paths, real = pair(), tmc.read_counts

    def read(s):
        out = real(s)
        if how == "bytes":
            with open(paths[which], "ab") as f:
                f.write(b"\0")
        else:
            paths[which].with_name(paths[which].name + "-wal").write_bytes(b"x")
        return out
    monkeypatch.setattr(tmc, "read_counts", read)
    refused(paths, f"--{which} ", "changed during the read", "nothing reported")


@pytest.mark.parametrize("sql", ["DROP TABLE prediction_outcomes", "UPDATE matches SET status = 'ZQX' WHERE id = 3",
                                 "UPDATE matches SET utc_date = 'zqx' WHERE id = 3"])
def test_a_store_that_cannot_be_read_refuses_by_class_alone(pair, sql):
    from sqlalchemy import text
    paths = pair(host=lambda s: s.execute(text(sql)))
    code, said = run(paths)
    assert code == 2 and "the read failed (" in said and "zqx" not in said.casefold() and "nothing reported" in said


def test_both_files_are_wanted():
    for argv in ([], ["--laptop", "a.db"], ["--host", "b.db"]):
        with pytest.raises(SystemExit) as e:
            tmc.main(argv, out=lambda _: None)
        assert e.value.code == 2


def test_the_names_are_the_codes_own():
    """The keys the script spells itself are the writers' own."""
    from src.ingestion import mlb_twins as tw
    assert (tmc.STATSAPI, tmc.PREV, tmc.MARK) == (tw.SOURCE, tw.PREV, tw.MARK)
