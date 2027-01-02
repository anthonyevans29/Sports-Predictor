"""Addendum 544 item 2, ruled by 545 item 3 (Refs #1141): the NFL snapshot de-vig receipt, read-only.

A throwaway SQLite copy under tmp_path (never data/), built through the ORM. Every value is synthetic. The pooled NFL
snapshot is written as service.sync_odds_nfl wrote it before v1.6.17 of 2027-01-02 (MarketSnapshot.average_implied over
every offer, over the sum); from that tag on it writes the close's own fair, which is close_1x2's (#1355). A sentinel
book name and price must never reach the console."""
import hashlib
import importlib.util
import json
import sqlite3
import subprocess
import sys
from datetime import datetime, timedelta
from pathlib import Path

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import Session

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts" / "nfl_snapshot_devig_receipt.py"
_spec = importlib.util.spec_from_file_location("nfl_snapshot_devig_receipt", SCRIPT)
rc = importlib.util.module_from_spec(_spec)
sys.modules["nfl_snapshot_devig_receipt"] = rc
_spec.loader.exec_module(rc)

SECRET_BOOK = "SecretBook"
SECRET_PRICE = 7.77777
D = "2026-11-22T"
KO = D + "18:00:00"
BOOKS = {"A": (1.50, 2.60), "B": (1.55, 2.40), "C": (1.45, 2.85)}       # three overrounds: the two de-vigs part
ONE_BOOK = {SECRET_BOOK: (1.70, 2.20)}                                 # one book: pooled = the close's own fair


def _dt(v):
    return datetime.fromisoformat(v)


def pooled(books):
    from src.walters.value import MarketSnapshot
    by = {}
    for bk, prices in books.items():
        for sel, px in zip(("HOME", "AWAY"), prices):
            if px is not None:
                by.setdefault(sel, []).append((bk, px))
    imp = MarketSnapshot(market="1X2", by_selection=by).average_implied()
    over = sum(imp.values())
    return {k: v / over for k, v in imp.items()}


# id: (code, stage, kickoff, [(captured_at, {sel: devig})], odds: (captured_at, books) or None, kalshi rows)
def games():
    p3 = pooled(BOOKS)
    p1 = pooled(ONE_BOOK)
    return {
        # first HOME-only, last pooled from three books (differs from the close at 4 places); book flag, from_at end
        1: ("NFL", "REGULAR", KO, [(D[:8] + "20T12:00:00", {"HOME": 1.0}), (D + "17:00:00", p3)],
            (D + "17:00:00", BOOKS), []),
        # one book: agree; Kalshi moves 10pp: the Kalshi flag and the combined flag, no book flag
        2: ("NFL", "REGULAR", KO, [(D + "12:00:00", {"HOME": 0.55, "AWAY": 0.45}), (D + "17:30:00", p1)],
            (D + "17:30:00", ONE_BOOK),
            [(D + "14:00:00", "HOME", 0.5), (D + "14:00:00", "AWAY", 0.5), (D + "17:00:00", "HOME", 0.6),
             (D + "17:00:00", "AWAY", 0.4)]),
        # first AWAY-only; no odds kept
        3: ("NFL", "REGULAR", KO, [(D[:8] + "21T10:00:00", {"AWAY": 1.0}), (D + "17:00:00", {"HOME": 0.5, "AWAY": 0.5})],
            None, []),
        # last HOME-only, one book quoting HOME alone: no complete book; book flag at the to_at end
        4: ("NFL", "REGULAR", KO, [(D + "11:00:00", {"HOME": 0.5, "AWAY": 0.5}), (D + "17:50:00", {"HOME": 1.0})],
            (D + "17:50:00", {"Z": (1.9, None)}), []),
        # the hidden end: a book flag at 16:00, then an AWAY-only last stamp line_move skips
        5: ("NFL", "REGULAR", KO, [(D + "14:00:00", {"HOME": 0.5, "AWAY": 0.5}),
                                   (D + "16:00:00", {"HOME": 0.58, "AWAY": 0.42}), (D + "17:30:00", {"AWAY": 1.0})],
            (D + "17:30:00", {"Z": (None, 1.9)}), []),
        # odds stamped at another time (no session at 17:20)
        6: ("NFL", "REGULAR", KO, [(D + "17:00:00", {"HOME": 0.5, "AWAY": 0.5})],
            (D + "17:20:00", {"Y": (SECRET_PRICE, 1.2)}), []),
        # sessions at kickoff and after it; the odds stamped at the one after
        7: ("NFL", "REGULAR", KO, [(D + "10:00:00", {"HOME": 0.5, "AWAY": 0.5}), (KO, {"HOME": 0.5, "AWAY": 0.5}),
                                   (D + "18:30:00", {"HOME": 0.5, "AWAY": 0.5})],
            (D + "18:30:00", {"Y": (1.9, 1.9)}), []),
        # kicks off after the copy's newest snapshot: counted apart
        8: ("NFL", "REGULAR", "2026-12-20T18:00:00", [(D + "10:00:00", {"HOME": 0.5, "AWAY": 0.5})], None, []),
        # ever flagged but not at the bell: 16:00 moves 8pp, 17:30 comes back to +2
        9: ("NFL", "REGULAR", KO, [(D + "14:00:00", {"HOME": 0.5, "AWAY": 0.5}),
                                   (D + "16:00:00", {"HOME": 0.58, "AWAY": 0.42}),
                                   (D + "17:30:00", {"HOME": 0.52, "AWAY": 0.48})], None, []),
        # preseason: counted apart
        10: ("NFL", "Preseason - Week 1", KO, [(D + "10:00:00", {"HOME": 0.5, "AWAY": 0.5})], None, []),
        # college: a leg at exactly 0 (the writer cannot write it; the count must still see it)
        20: ("NCAA", "REGULAR", KO, [(D + "10:00:00", {"HOME": 0.0, "AWAY": 1.0})], None, []),
        # college across a month's end in New York: 2026-12-01 01:00Z is 2026-11-30 in ET
        21: ("NCAA", "REGULAR", "2026-12-01T01:00:00", [("2026-12-01T00:30:00", {"HOME": 0.5, "AWAY": 0.5})], None,
             []),
        # another code under Sport.NFL
        30: ("UFL", "REGULAR", KO, [(D + "10:00:00", {"HOME": 0.5, "AWAY": 0.5})], None, []),
    }


def build_db(path: Path, gs=None) -> None:
    from src.db.schema import Base, Competition, Match, MatchStatus, Odds, OddsSnapshot, Sport, Team
    eng = create_engine("sqlite:///{}".format(path))
    Base.metadata.create_all(eng)
    with Session(eng) as s:
        comps = {c: Competition(sport=Sport.NFL, code=c, name=c, area="USA", type="LEAGUE")
                 for c in ("NFL", "NCAA", "UFL")}
        soccer = Competition(sport=Sport.SOCCER, code="PL", name="PL", area="England", type="LEAGUE")
        s.add_all(list(comps.values()) + [soccer])
        s.flush()
        for mid, (code, stage, ko, sessions, odds, kal) in (gs or games()).items():
            h, a = Team(sport=Sport.NFL, name="H{}".format(mid)), Team(sport=Sport.NFL, name="A{}".format(mid))
            s.add_all([h, a])
            s.flush()
            s.add(Match(id=mid, sport=Sport.NFL, competition_id=comps[code].id, season="2026", stage=stage,
                        utc_date=_dt(ko), status=MatchStatus.FINISHED, home_team_id=h.id, away_team_id=a.id))
            s.flush()
            for at, legs in sessions:
                for sel, v in legs.items():
                    s.add(OddsSnapshot(match_id=mid, market="1X2", selection=sel, devig_prob=v, n_books=9,
                                       captured_at=_dt(at), source="api_american_football"))
            if odds:
                at, books = odds
                for bk, prices in books.items():
                    for sel, px in zip(("HOME", "AWAY"), prices):
                        if px is not None:
                            s.add(Odds(match_id=mid, bookmaker=bk, market="1X2", selection=sel, price_decimal=px,
                                       captured_at=_dt(at), source="api_american_football"))
                s.add(Odds(match_id=mid, bookmaker=SECRET_BOOK, market="SPREADS", selection="HOME",
                           price_decimal=SECRET_PRICE, line=-3.5, captured_at=_dt(at), source="api_american_football"))
            for at, sel, v in kal:
                s.add(OddsSnapshot(match_id=mid, market="ML", selection=sel, devig_prob=v, captured_at=_dt(at),
                                   source="kalshi"))
        # the copy's newest snapshot (a Kalshi row), and a row of the source on a soccer match: counted apart
        th, ta = Team(sport=Sport.SOCCER, name="X"), Team(sport=Sport.SOCCER, name="Y")
        s.add_all([th, ta])
        s.flush()
        s.add(Match(id=99, sport=Sport.SOCCER, competition_id=soccer.id, season="2026/27", utc_date=_dt(KO),
                    status=MatchStatus.FINISHED, home_team_id=th.id, away_team_id=ta.id))
        s.add(OddsSnapshot(match_id=99, market="1X2", selection="HOME", devig_prob=0.5,
                           captured_at=_dt(D + "10:00:00"), source="api_american_football"))
        s.add(OddsSnapshot(match_id=2, market="ML", selection="HOME", devig_prob=0.5,
                           captured_at=_dt("2026-12-02T12:00:00"), source="kalshi"))
        s.commit()
    eng.dispose()


@pytest.fixture
def world(tmp_path):
    db = tmp_path / "copy.db"
    build_db(db)
    return {"db": db, "tmp": tmp_path}


def run(db):
    out = []
    code = rc.main(["--db", str(db)], out=out.append)
    return code, out


def tail(out):
    assert out[-1].startswith(rc.TAIL + " ")
    return json.loads(out[-1][len(rc.TAIL) + 1:])


# ---- the premise and the buckets ----------------------------------------------------------------------------------

def test_the_premise_pooled_and_per_book_part_at_4_places():
    from types import SimpleNamespace as NS

    from src.walters.close import BINARY, close_1x2
    t = _dt(D + "17:00:00")
    rows = [NS(market="1X2", selection=sel, bookmaker=bk, price_decimal=px, captured_at=t, line=None)
            for bk, prices in BOOKS.items() for sel, px in zip(("HOME", "AWAY"), prices)]
    fair = close_1x2(rows, _dt(KO), BINARY)["fair"]
    assert round(fair["HOME"], 4) != round(pooled(BOOKS)["HOME"], 4)


def test_the_diff_buckets_are_half_open():
    assert rc.diff_bucket(0.0) == "under 0.1 pp"
    assert rc.diff_bucket(0.1) == "0.1-0.5 pp"
    assert rc.diff_bucket(0.5) == "0.5-1 pp"
    assert rc.diff_bucket(1.0) == "1-2 pp"
    assert rc.diff_bucket(2.0) == "2-5 pp"
    assert rc.diff_bucket(5.0) == "5 pp or more"


# ---- (a) and (b) --------------------------------------------------------------------------------------------------

def test_a_sessions_by_their_own_legs(world):
    code, out = run(world["db"])
    assert code == 0
    a = tail(out)["families"]["NFL"]["a"]
    assert a["complete"] == 15 and a["HOME-only"] == 2 and a["AWAY-only"] == 2
    assert a["all"] == 19                      # games 1 to 9 (10 is preseason, apart)
    assert a["leg_exactly_1"] == 4            # every one-sided session is written at exactly 1.0
    assert a["leg_exactly_0"] == 0
    assert a["at_kickoff"] == 1 and a["after_kickoff"] == 1
    ncaa = tail(out)["families"]["NCAA"]["a"]
    assert ncaa["leg_exactly_0"] == 1 and ncaa["leg_exactly_1"] == 1


def test_b_the_first_session_by_its_side(world):
    code, out = run(world["db"])
    b = tail(out)["families"]["NFL"]["b"]
    # game 8 kicks off after the copy's newest snapshot, but its first session is fixed once stored: it is read
    assert b["first"] == {"HOME-only": 1, "AWAY-only": 1, "complete": 7}
    assert b["with_a_first_session"] == 9


# ---- (c) ----------------------------------------------------------------------------------------------------------

def test_c_the_last_session_against_the_close(world):
    code, out = run(world["db"])
    c = tail(out)["families"]["NFL"]["c"]
    assert c["compared"] == 2 and c["agree"] == 1
    assert c["differ"] == {"under 0.1 pp": 1}                  # game 1: three books, pooled vs per book
    assert c["cause"] == {rc.C_NO_ODDS: 2, rc.C_UNPRICED: 2, rc.C_OTHER: 1, rc.C_POST: 1}
    assert c["differ_pp_dist"]["n"] == 1 and 0 < c["differ_pp_dist"]["max"] < 0.1


def test_c_the_stored_value_re_derives_from_the_stored_offers(world):
    code, out = run(world["db"])
    assert tail(out)["families"]["NFL"]["c"]["not_rederived"] == {}


def test_c_a_session_that_does_not_re_derive_is_counted(tmp_path):
    db = tmp_path / "c.db"
    build_db(db)
    con = sqlite3.connect(str(db))
    con.execute("UPDATE odds_snapshots SET devig_prob = devig_prob + 0.001 WHERE match_id = 2 AND captured_at LIKE "
                "'2026-11-22 17:30%' AND source = 'api_american_football'")
    con.commit()
    con.close()
    code, out = run(db)
    c = tail(out)["families"]["NFL"]["c"]
    assert c["not_rederived"] == {"compared": 1}
    assert rc.C_NOT_REDERIVED not in c["cause"]                # apart from the causes, never one of them


# ---- (d) ----------------------------------------------------------------------------------------------------------

def test_d_the_bell_and_ever_flagged(world):
    code, out = run(world["db"])
    d = tail(out)["families"]["NFL"]["d"]
    assert d["evaluated"] == 8
    assert d["bell"] == {"book": 3, "kalshi": 1, "combined": 4}      # 1, 4, 5 by the book; 2 by Kalshi
    assert d["ever"] == {"book": 4, "kalshi": 1, "combined": 5}      # and 9, at 16:00 only
    assert d["book_flag_end"] == {"one-sided at from_at": 1, "one-sided at to_at": 1,
                                  "one-sided at neither end": 1}
    assert d["hidden_end"] == 1 and d["hidden_end_book_flagged"] == 1 and d["hidden_end_ever_book_flagged"] == 1


def test_d_the_bell_is_line_move_for_match_at_kickoff_less_one_microsecond(world):
    from types import SimpleNamespace as NS

    from src.db.schema import Sport
    from src.walters import mlb_pitchers_gate as mp
    from src.walters.line_move import line_move_for_match
    code, out = run(world["db"])
    with mp.readonly_session(world["db"]) as s:
        lm = line_move_for_match(s, NS(id=1, utc_date=_dt(KO), sport=Sport.NFL), _dt(KO) - timedelta(microseconds=1))
    assert lm["venues"]["book"]["alarm"] is True
    assert lm["venues"]["book"]["from_at"] == "2026-11-20T12:00:00"


# ---- (e), scope -----------------------------------------------------------------------------------------------------

def test_e_months_are_new_york_months(world):
    code, out = run(world["db"])
    ncaa = tail(out)["families"]["NCAA"]
    assert set(ncaa["a"]["by_month"]) == {"2026-11"}            # 2026-12-01 00:30Z is the 30th in New York
    assert set(ncaa["b"]["by_month"]) == {"2026-11"}


def test_scope_counted_apart(world):
    code, out = run(world["db"])
    t = tail(out)
    assert t["apart"]["preseason"] == {"NFL": 1}
    assert t["apart"]["other_codes"] == {"UFL": 1}
    assert t["snapshot_rows_outside_sport_nfl"] == 1
    assert t["families"]["NFL"]["not_kicked_off_on_copy"] == 1
    assert any(ln.startswith("THE SECOND WRITER") for ln in out)


# ---- the fence --------------------------------------------------------------------------------------------------------

def test_no_book_name_and_no_price_is_printed(world):
    code, out = run(world["db"])
    text = "\n".join(out).replace(str(world["tmp"]), "<tmp>")
    for word in (SECRET_BOOK, "7.77777", "1.55", "2.85"):
        assert word not in text, word


def test_the_copy_is_unchanged_and_its_sha256_printed(world):
    before = hashlib.sha256(world["db"].read_bytes()).hexdigest()
    code, out = run(world["db"])
    assert code == 0
    assert hashlib.sha256(world["db"].read_bytes()).hexdigest() == before
    assert any(before in ln for ln in out)
    assert sorted(p.name for p in world["tmp"].iterdir()) == ["copy.db"]


def test_a_copy_under_a_data_directory_is_refused(tmp_path):
    for name in ("data", "DATA"):
        d = tmp_path / name
        d.mkdir()
        db = d / "copy.db"
        build_db(db)
        code, out = run(db)
        assert code == 2 and "under a directory named data" in out[-1]


def test_a_sidecar_is_refused(world):
    Path(str(world["db"]) + "-wal").write_bytes(b"")
    code, out = run(world["db"])
    assert code == 2 and "sidecar" in out[-1]


def test_a_missing_column_is_refused(tmp_path):
    db = tmp_path / "c.db"
    build_db(db)
    con = sqlite3.connect(str(db))
    con.execute("ALTER TABLE odds DROP COLUMN line")
    con.commit()
    con.close()
    code, out = run(db)
    assert code == 2 and "columns line not in odds (law 1)" in out[-1]


def test_no_bytecode_of_the_repo_is_written(world):
    cache = world["tmp"] / "pycache"
    cache.mkdir()
    res = subprocess.run([sys.executable, "-X", "pycache_prefix={}".format(cache), str(SCRIPT), "--db",
                          str(world["db"])], capture_output=True, text=True, cwd=str(world["tmp"]), timeout=180)
    assert res.returncode == 0, res.stdout + res.stderr
    own = cache.joinpath(*ROOT.parts[1:])
    assert [p for d in ("src", "scripts") for p in (own / d).rglob("*.pyc")] + list(own.glob("config*.pyc")) == []


def test_it_makes_no_network_call(world, monkeypatch):
    import socket

    def refuse(*a, **k):
        raise AssertionError("a network call")
    monkeypatch.setattr(socket.socket, "connect", refuse)
    monkeypatch.setattr(socket, "create_connection", refuse)
    code, _out = run(world["db"])
    assert code == 0


def test_ever_flagged_trims_rows_after_each_stamp_with_the_same_result(world):
    """The rows after a stamp are dropped before line_move is called: the result equals the untrimmed call."""
    from sqlalchemy import select

    from src.db.database import attach_source_times
    from src.db.schema import OddsSnapshot
    from src.walters import mlb_pitchers_gate as mp
    from src.walters.kalshi_legs import guard_snaps
    from src.walters.line_move import line_move
    for mid in (1, 2, 4, 5, 9):
        with mp.readonly_session(world["db"]) as s:
            snaps = attach_source_times(s, s.execute(select(OddsSnapshot).where(
                OddsSnapshot.match_id == mid)).scalars())
            snaps, _ = guard_snaps(snaps, s)
            ko = _dt(KO)
            pairs = list(rc.ever_inputs(snaps, ko - timedelta(hours=3), ko))
            assert pairs
            for t, upto in pairs:
                assert line_move(upto, ko, t) == line_move(snaps, ko, t), (mid, t)


# ---- the pre-PR review's findings, pinned ----------------------------------------------------------------------

def test_an_unreadable_stamp_never_sets_the_copys_newest(tmp_path):
    """MAX over the text would pick 'unknown' (it sorts above every date) and empty (c) and (d) silently."""
    db = tmp_path / "c.db"
    build_db(db)
    con = sqlite3.connect(str(db))
    # on a match outside the families, so no read of this receipt loads the row itself (a malformed row inside a
    # family's line move refuses the whole receipt, by its class alone, exit 2: never a silent count)
    con.execute("UPDATE odds_snapshots SET captured_at = 'unknown' WHERE match_id = 99")
    con.commit()
    con.close()
    code, out = run(db)
    t = tail(out)
    assert t["copy_newest_snapshot"] == "2026-12-02T12:00:00Z"
    assert t["snapshot_stamps_unreadable_any_source"] == 1
    assert t["families"]["NFL"]["c"]["compared"] == 2
    assert t["families"]["NFL"]["d"]["evaluated"] == 8


def _small(tmp_path, gs):
    db = tmp_path / "s.db"
    g = dict(gs)
    g[2] = games()[2]                                   # carries the copy's newest stamp (a Kalshi row)
    build_db(db, g)
    code, out = run(db)
    assert code == 0
    return tail(out)["families"]["NFL"]


def test_the_ruled_third_cause_comes_before_no_session_before_kickoff(tmp_path):
    f = _small(tmp_path, {11: ("NFL", "REGULAR", KO, [(D + "18:30:00", {"HOME": 0.5, "AWAY": 0.5})],
                               (D + "18:30:00", {"Y": (1.9, 1.9)}), [])})
    assert f["c"]["cause"] == {rc.C_POST: 1}


def test_a_later_fetch_with_no_1x2_rows_leaves_no_1x2_odds(tmp_path):
    """The writer wipes every market of the match (service.py:3090-3091): a SPREADS-only later fetch leaves no 1X2."""
    db = tmp_path / "w.db"
    g = {12: ("NFL", "REGULAR", KO, [(D + "17:00:00", {"HOME": 0.5, "AWAY": 0.5})], None, []), 2: games()[2]}
    build_db(db, g)
    con = sqlite3.connect(str(db))
    con.execute("INSERT INTO odds (match_id, bookmaker, market, selection, price_decimal, line, captured_at, source, "
                "is_opening, is_closing) VALUES (12, 'Z', 'SPREADS', 'HOME', 1.9, -3.5, '2026-11-22 17:40:00.000000', "
                "'api_american_football', 0, 0)")
    con.commit()
    con.close()
    code, out = run(db)
    assert tail(out)["families"]["NFL"]["c"]["cause"] == {rc.C_NO_ODDS: 1}


def test_an_unpriced_last_session_is_re_derived_too(tmp_path):
    db = tmp_path / "u.db"
    build_db(db)
    con = sqlite3.connect(str(db))
    con.execute("UPDATE odds_snapshots SET devig_prob = 0.999 WHERE match_id = 4 AND captured_at LIKE "
                "'2026-11-22 17:50%'")
    con.commit()
    con.close()
    code, out = run(db)
    c = tail(out)["families"]["NFL"]["c"]
    assert c["not_rederived"] == {"unpriced": 1}
    assert c["cause"][rc.C_UNPRICED] == 2


def test_an_unreadable_odds_stamp_is_its_own_cause(tmp_path):
    db = tmp_path / "o.db"
    build_db(db)
    con = sqlite3.connect(str(db))
    con.execute("UPDATE odds SET captured_at = 'unknown' WHERE match_id = 6 AND market = '1X2'")
    con.commit()
    con.close()
    code, out = run(db)
    t = tail(out)
    assert t["families"]["NFL"]["c"]["cause"][rc.C_ODDS_UNREADABLE] == 1
    assert t["odds_rows_unreadable_stamp"] == 2


def test_e_every_count_has_its_month(world):
    code, out = run(world["db"])
    f = tail(out)["families"]["NFL"]
    nov = "2026-11"
    assert f["a"]["by_month"][nov]["at_kickoff"] == 1 and f["a"]["by_month"][nov]["after_kickoff"] == 1
    assert f["c"]["by_month"][nov]["differ under 0.1 pp"] == 1
    assert f["d"]["by_month"][nov]["book-flagged, one-sided at from_at"] == 1
    assert f["d"]["by_month"][nov]["hidden end, book-flagged"] == 1
    assert f["by_month"]["2026-12"]["not kicked off on this copy"] == 1
    assert tail(out)["apart"]["by_month"][nov] == {"other code UFL": 1, "preseason NFL": 1}


def test_a_column_the_orm_read_loads_is_checked(tmp_path):
    db = tmp_path / "y.db"
    build_db(db)
    con = sqlite3.connect(str(db))
    con.execute("ALTER TABLE odds_snapshots DROP COLUMN yes_bid")
    con.commit()
    con.close()
    code, out = run(db)
    assert code == 2 and "yes_bid not in odds_snapshots (law 1)" in out[-1]


# ---- Codex round 1 on #1148, pinned ------------------------------------------------------------------------------

def test_d_the_ever_book_flagged_are_classified_by_their_ends(world):
    code, out = run(world["db"])
    d = tail(out)["families"]["NFL"]["d"]
    # 1 (from_at at 17:00), 4 (to_at at 17:50), 5 and 9 (both legs at every flagged stamp)
    assert d["ever_book_flag_end"] == {"one-sided at from_at": 1, "one-sided at to_at": 1,
                                       "one-sided at neither end": 2}


def test_d_a_reverted_move_with_a_one_sided_end_is_classified(tmp_path):
    """A HOME-only 16:00 stamp flags the book; a two-legged 17:30 brings it back before the bell."""
    f = _small(tmp_path, {13: ("NFL", "REGULAR", KO, [(D + "14:00:00", {"HOME": 0.5, "AWAY": 0.5}),
                                                      (D + "16:00:00", {"HOME": 1.0}),
                                                      (D + "17:30:00", {"HOME": 0.52, "AWAY": 0.48})], None, [])})
    d = f["d"]
    assert "book" not in d["bell"] or d["bell"]["book"] == 0
    assert d["ever_book_flag_end"] == {"one-sided at to_at": 1}


def test_an_unreadable_stamp_is_counted_in_its_family_and_month(tmp_path):
    db = tmp_path / "x.db"
    build_db(db)
    con = sqlite3.connect(str(db))
    con.execute("UPDATE odds_snapshots SET captured_at = 'unknown' WHERE match_id = 8")    # not kicked off: not loaded
    con.commit()
    con.close()
    code, out = run(db)
    t = tail(out)
    assert t["families"]["NFL"]["a"]["unreadable_stamp"] == 2
    assert t["families"]["NFL"]["a"]["by_month"]["(no date)"] == {"unreadable stamp": 2}
    assert t["families"]["NCAA"]["a"]["unreadable_stamp"] == 0


# ---- #1149 (Codex round 2 on #1148): the hidden end's subset for the ever cohort ---------------------------------

def test_1149_a_reverted_move_ending_on_an_away_only_stamp_is_in_the_ever_cohorts_hidden_end(tmp_path):
    """A HOME-only 16:00 stamp flags the book; a two-legged 17:00 brings it back before the bell; the last stamp before
    kickoff, 17:45, is AWAY-only (the hidden end). In the hidden end and in the ever cohort, so in their intersection;
    not in the bell's."""
    f = _small(tmp_path, {13: ("NFL", "REGULAR", KO, [(D + "14:00:00", {"HOME": 0.5, "AWAY": 0.5}),
                                                      (D + "16:00:00", {"HOME": 1.0}),
                                                      (D + "17:00:00", {"HOME": 0.52, "AWAY": 0.48}),
                                                      (D + "17:45:00", {"AWAY": 0.48})], None, [])})
    d = f["d"]
    assert d["bell"].get("book", 0) == 0 and d["ever"]["book"] == 1
    assert d["hidden_end"] == 1 and d["hidden_end_book_flagged"] == 0 and d["hidden_end_ever_book_flagged"] == 1
    assert sum(v.get("hidden end, ever book-flagged", 0) for v in d["by_month"].values()) == 1


def test_1149_the_console_prints_both_cohorts_hidden_ends(world):
    code, out = run(world["db"])
    assert any("(of them book-flagged at the bell 1 · ever book-flagged 1)" in ln for ln in out)


# ---- --since (ARCHITECT 2026-12-23, addendum 763 item 2 point 6) ----------------------------------------------------

def closes(books, at=D + "17:00:00"):
    """The session the close's own rule writes: close_1x2's fair over the fetch's rows."""
    from types import SimpleNamespace as NS

    from src.walters.close import BINARY, close_1x2
    rows = [NS(market="1X2", selection=sel, bookmaker=bk, price_decimal=px, captured_at=_dt(at), line=None)
            for bk, prices in books.items() for sel, px in zip(("HOME", "AWAY"), prices) if px is not None]
    return close_1x2(rows, _dt(KO), BINARY)["fair"]


CUT = D + "15:00:00"


def since_games():
    lone = {**BOOKS, "Z": (1.30, None)}            # a one-sided book: the close's rule leaves it out, the pool does not
    g = {}
    for mid, code, at, legs, books in (
            (1, "NFL", "17:00:00", closes(BOOKS), BOOKS),                          # the close's rule alone
            (2, "NFL", "15:00:00", closes(lone), lone),                            # the same, captured AT the instant
            (3, "NFL", "17:00:00", pooled(BOOKS), BOOKS),                          # the pooled rule alone
            (4, "NFL", "17:00:00", {"HOME": 1.0}, {"Z": (1.9, None)}),             # pooled, where no book was complete
            (5, "NFL", "17:00:00", pooled(ONE_BOOK), ONE_BOOK),                    # one book: both rules, one value
            (6, "NFL", "17:00:00", {"HOME": 0.61, "AWAY": 0.39}, BOOKS),           # neither
            (7, "NFL", "14:59:59", pooled(BOOKS), BOOKS),                          # captured before the instant
            (20, "NCAA", "17:00:00", closes(BOOKS), BOOKS)):
        g[mid] = (code, "REGULAR", KO, [(D + "10:00:00", {"HOME": 0.5, "AWAY": 0.5}), (D + at, legs)],
                  (D + at, books), [])
    g[8] = ("NFL", "REGULAR", KO, [], None, [])
    return g


@pytest.fixture
def since_db(tmp_path):
    db = tmp_path / "since.db"
    build_db(db, since_games())
    return db


def run_since(db, v):
    out = []
    return rc.main(["--db", str(db), "--since", v], out=out.append), out


def test_since_counts_the_new_sessions_by_the_rule_that_re_derives_them(since_db):
    code, out = run_since(since_db, CUT + "Z")
    assert code == 0
    c = tail(out)["families"]["NFL"]["c"]
    assert c["rules"] == {"close": 2, "pooled": 2, "both": 1, "neither": 1}
    assert c["cause"] == {rc.C_BEFORE_SINCE: 1, rc.C_UNPRICED: 1} and c["compared"] == 5
    assert sum(c["rules"].values()) == c["compared"] + c["cause"][rc.C_UNPRICED]
    line = [x for x in out if x.startswith("    SINCE ")]
    assert line[0] == ("    SINCE 2026-11-22T15:00:00.000000Z (763 item 2 point 6): of the last sessions captured at "
                       "or after it, re-derived from their offers 6 · by the close's rule 3 · by the pooled one 3 · "
                       "by neither 1 · (by both 1, one value under the two rules, inside each of the two)")
    assert len(line) == 2 and tail(out)["families"]["NCAA"]["c"]["rules"] == {"close": 1, "pooled": 0, "both": 0,
                                                                            "neither": 0}
    mo = c["by_month"]["2026-11"]                          # each count by its month, as 544 item 2(e) asks
    assert {k: mo.get("re-derives by " + k, 0) for k in rc.RULES} == c["rules"] and mo[rc.C_BEFORE_SINCE] == 1


def test_since_limits_the_comparison_alone(since_db):
    """(a), (b), (d) and the match counts are the whole record's, with the argument and without."""
    _, whole = run(since_db)
    _, new = run_since(since_db, CUT + "Z")
    for fam in ("NFL", "NCAA"):
        w, n = tail(whole)["families"][fam], tail(new)["families"][fam]
        assert {k: v for k, v in w.items() if k != "c"} == {k: v for k, v in n.items() if k != "c"}
        assert "rules" not in w["c"] and "since" not in w["c"]


def test_without_since_no_line_and_no_key_changes(world):
    code, out = run(world["db"])
    assert code == 0 and not [x for x in out if "SINCE" in x or "re-derives by" in x or rc.C_BEFORE_SINCE in x]
    assert set(tail(out)["families"]["NFL"]["c"]) == {"cause", "compared", "agree", "differ", "not_rederived",
                                                     "by_month", "differ_pp_dist"}


def test_since_reads_an_offset_as_the_same_instant(since_db):
    want = tail(run_since(since_db, CUT + "Z")[1])
    assert tail(run_since(since_db, D + "10:00:00-05:00")[1]) == want
    assert tail(run_since(since_db, CUT + "+00:00")[1]) == want


@pytest.mark.parametrize("v, why", [(CUT, "names no offset"), (D[:10], "names no offset"), ("the tag", "is not an ISO"),
                                    ("", "is not an ISO"), ("Z", "is not an ISO")])
def test_since_without_an_offset_or_unreadable_is_refused_and_nothing_is_read(since_db, monkeypatch, v, why):
    monkeypatch.setattr(rc, "check_copy", lambda db: pytest.fail("the copy was opened"))
    code, out = run_since(since_db, v)
    assert code == 2 and out[-1].startswith("REFUSED: --since ") and why in out[-1]


def test_since_prints_no_book_name_and_no_price(since_db):
    _, out = run_since(since_db, CUT + "Z")
    assert SECRET_BOOK not in "\n".join(out) and str(SECRET_PRICE) not in "\n".join(out)
