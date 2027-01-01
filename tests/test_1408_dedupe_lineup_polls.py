"""DEDUPE-MATCHES AND THE LIVE LINE-UP STORE (ARCHITECT 2026-12-31, addendum 842 item 4(d); #1408), verbatim: "a pair
whose two rows both hold a poll of the same kickoff is REFUSED in one line, by cause, as the command's other refusals
are; nothing of the store is re-pointed or deleted, since the store only appends; with its test."

The store's key is (match, kickoff, poll). The re-point used to meet it, and the run ended in an IntegrityError in place
of a line. A throwaway database per test; the teams and ids are invented; no provider."""
from __future__ import annotations

import sqlite3
from datetime import datetime, timedelta

import pytest
from click.testing import CliRunner

from src.db.schema import MatchStatus, Sport
from src.ingestion import match_dedupe as md

SRC = "api_football"
KO = datetime(2091, 3, 1, 20, 0)


@pytest.fixture
def db_file(tmp_path, monkeypatch):
    from sqlalchemy import create_engine
    from sqlalchemy.orm import sessionmaker

    import src.db.database as db
    path = tmp_path / "fresh.db"
    eng = create_engine(f"sqlite:///{path}", future=True)
    monkeypatch.setattr(db, "_engine", eng)
    monkeypatch.setattr(db, "SessionLocal", sessionmaker(bind=eng, autoflush=False, future=True,
                                                         expire_on_commit=False))
    monkeypatch.chdir(tmp_path)
    db.init_db()
    yield path
    eng.dispose()


def _world(code, *pairs):
    """One twin pair per entry of `pairs`: (the older row's polls, the newer row's), a poll as (kickoff, label). Returns
    the pairs' (older id, newer id)."""
    from src.db.database import session_scope
    from src.db.schema import Competition, CupLineupObservation, Match, Team
    out = []
    with session_scope() as s:
        c = Competition(sport=Sport.SOCCER, code=code, name=code, area="X", type="CUP")
        s.add(c)
        s.flush()
        for i, polls in enumerate(pairs):
            teams = [Team(sport=Sport.SOCCER, name=f"Team {i}{x}", external_ids={SRC: f"{i}{x}"}) for x in "HA"]
            s.add_all(teams)
            s.flush()
            ids = []
            for j, held in enumerate(polls):
                m = Match(sport=Sport.SOCCER, competition_id=c.id, season="2090/91", utc_date=KO + timedelta(hours=j),
                          status=MatchStatus.SCHEDULED, home_team_id=teams[0].id, away_team_id=teams[1].id,
                          external_ids={SRC: f"{i}{j}00"})
                s.add(m)
                s.flush()
                ids.append(m.id)
                s.add_all([CupLineupObservation(match_id=m.id, competition=code, kickoff_at=ko, poll_label=label,
                                                scheduled_at=ko, status="empty") for ko, label in held])
            out.append(tuple(ids))
    return out


def _rows(path, table):
    con = sqlite3.connect(f"file:{path}?mode=ro", uri=True)
    try:
        return con.execute(f"SELECT * FROM {table} ORDER BY id").fetchall()
    finally:
        con.close()


def _apply(monkeypatch, code, *args):
    import cli as climod
    monkeypatch.setattr(climod, "_verify_backup", lambda *a, **k: "verified (test)")   # law 5's check: not under test
    return CliRunner().invoke(climod.cli, ["dedupe-matches", "--competition", code, "--source", SRC,
                                           "--apply", "--backup", "x.backup", *args])


@pytest.mark.parametrize("code", ["CL", "PL"])
def test_1408_a_pair_that_both_hold_one_poll_is_refused_in_one_line_and_the_run_goes_on(db_file, monkeypatch, code):
    """The refused pair keeps both games and both polls as they were; the other pair of the run merges."""
    (keep, new), (other_keep, other_new) = _world(code, ([(KO, "T-15")], [(KO, "T-15")]), ([], []))
    polls, games = _rows(db_file, md.LINEUP_STORE), _rows(db_file, "matches")
    r = _apply(monkeypatch, code)
    assert r.exit_code == 0 and r.exception is None, r.output
    assert "merged 1 · refused 1" in r.output
    assert [ln for ln in r.output.splitlines() if "REFUSED" in ln] == [
        f"  REFUSED keeper {keep} / newer {new}: cup_lineup_observations: both rows hold a line-up poll of the kickoff "
        "2091-03-01 20:00Z — nothing re-pointed or deleted"]
    assert _rows(db_file, md.LINEUP_STORE) == polls and len(polls) == 2
    left = _rows(db_file, "matches")
    assert left[:2] == games[:2] and [m[0] for m in left] == [keep, new, other_keep]


def test_1408_any_poll_of_one_kickoff_refuses_the_pair_and_not_the_same_poll_alone(db_file):
    """T-15 on one row and T-5 on the other meet no key, so the merge would pass and leave one game with the polls of
    two rows, each marked against its own first complete one. The ruling's words are "a poll of the same kickoff"."""
    _world("CL", ([(KO, "T-15")], [(KO, "T-5"), (KO + timedelta(days=1), "T-15")]))
    polls = _rows(db_file, md.LINEUP_STORE)
    r = md.run("CL", source=SRC, apply=True)
    assert (r["pairs"], r["merged"], r["repointed"], r["retired_ids"]) == (1, 0, {}, [])
    assert r["refused"][0]["why"].startswith("cup_lineup_observations: both rows hold a line-up poll of the kickoff "
                                             "2091-03-01 20:00Z — ")
    assert _rows(db_file, md.LINEUP_STORE) == polls


def test_1408_polls_of_different_kickoffs_or_on_one_row_alone_still_merge(db_file):
    """A fixture re-dated between its two rows' polls, and a pair only one row of which was polled: as before, the
    retired row's polls move to the kept row and none is lost."""
    (a, _), (b, _), (c, _) = _world("CL", ([(KO, "T-15")], [(KO + timedelta(hours=1), "T-15")]),
                                    ([], [(KO, "T-15"), (KO, "T-5")]), ([(KO, "T-15")], []))
    r = md.run("CL", source=SRC, apply=True)
    assert (r["merged"], r["refused"], r["repointed"]) == (3, [], {"cup_lineup_observations": 3})
    con = sqlite3.connect(f"file:{db_file}?mode=ro", uri=True)
    try:
        held = con.execute(f"SELECT match_id, COUNT(*) FROM {md.LINEUP_STORE} GROUP BY match_id ORDER BY 1").fetchall()
    finally:
        con.close()
    assert held == [(a, 2), (b, 2), (c, 1)]


def test_1408_a_database_without_the_store_merges_as_before(db_file):
    ((keep, _new),) = _world("CL", ([], []))
    con = sqlite3.connect(db_file)
    con.execute(f"DROP TABLE {md.LINEUP_STORE}")
    con.commit()
    con.close()
    r = md.run("CL", source=SRC, apply=True)
    assert (r["merged"], r["refused"]) == (1, []) and [m[0] for m in _rows(db_file, "matches")] == [keep]


def test_1408_the_store_is_the_one_table_whose_key_holds_a_game_and_two_columns_more():
    """The gap #1408 came from: _fk_tables reads a key of up to two columns as one entry a match. A new table with a
    longer key would meet the same traceback, so it needs its own refusal; this fails until someone looks."""
    from src.db.schema import Base
    longer = {t.name for t in Base.metadata.sorted_tables for con in t.constraints
              if con.__class__.__name__ in ("UniqueConstraint", "PrimaryKeyConstraint") and len(con.columns) > 2
              and any(fk.target_fullname == "matches.id" for c in con.columns for fk in c.foreign_keys)}
    assert longer == {md.LINEUP_STORE}
