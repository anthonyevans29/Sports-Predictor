"""
RETIRE COLLEGE NFL ROWS (ARCHITECT 2026-11-25 16:44 ET, addendum 545 items 1 and 2; addendum 542 item 2; #1127).

The plan (DEV 3, #1127 comment 7175101137) is accepted, "(a) to (g) stand as you wrote them", with THE SIX (545 item 1),
verbatim:
  "Q1. DELETE, after every count is zero. A mark would leave the row where the pages you named still show it. The
   block's own backup is the way back.
   Q2. EVERY SEASON. The shape governs; an NFL club has no college game in any year.
   Q3. ALL OF THEM: no twin or two, the pair reversed, another kickoff within 12 hours, a score the NFL row lacks or
   contradicts, any row that hangs on it, and the row whose id is the table's highest.
   Q4. BOTH. An NFL set of more than 32, or a set team with no NFL row, refuses the whole run: it would mean the set is
   wrong, and a wrong set is the one way this command could reach a real college team. And a membership stays while its
   team still holds a college match the command did not remove.
   Q5. NO OVERRIDE IN THIS BUILD. A refused row stays, named, and exits 2. If the preflight on either machine's copy
   refuses one, I rule that row then, and the remedy is its own change with its own review. An option that takes ids
   is not built for a case nobody has seen.
   Q6. YES: the placeholder is exempt, by its primary id, in PR-A and in the command's set, each pinned with a test in
   which the placeholder holds an NFL membership (527 item 1(7))."

What it does, by the plan's letters:
  (a) It finds by the shape, never an id. THE SET: the teams holding a membership of the NFL competition in any season
      (IngestionService._nfl_members, #1123's set, the one PR-A reads), less the placeholder by its primary id
      (placeholder.is_placeholder_team on external_ids["api_american_football"], never an id a merge recorded).
      Memberships: the college competition's competition_teams rows of a set team, every season (Q2). Matches: the
      college competition's rows either of whose teams is in the set, every season.
  (b) What hangs is counted, never cascaded: every column referencing matches.id, from the ORM (match_dedupe._fk_tables)
      AND from the live file (PRAGMA foreign_key_list); the run is refused whole when the two lists disagree. The
      record's two tables (no foreign key) by match_dedupe.record_rows_on, printed by record_line; an unreadable record
      refuses the run. team_ratings of a set team on the college competition refuses that team's memberships.
  (c) A college row goes only where ONE NFL row holds the same home and away team ids (score_orientation SAME), not
      retired (status other than STALE_ORPHAN or CANCELLED), at the equal kickoff, and every count of (b) on it is zero.
      Refused and named (Q3): no twin or two; the pair reversed in the NFL competition within 12 hours; the pair at
      another kickoff within 12 hours; a score the NFL row lacks or contradicts; any row hanging on it; record rows on
      it; its id the table's highest (matches.id has no AUTOINCREMENT, so the next insert would reuse it).
      A membership stays, named, while its team still holds a college match this run does not remove (Q4).
  Whole-run refusals (Q4): a set of more than 32 teams (nfl_backtest.NFL_EXPECTED_TEAMS); a set team with no
      matches row in the NFL competition (any season, any status). Nothing is written and the run exits 2.
      Nothing is moved to the NFL row. A refused row stays, named, exit 2 (Q5): no option takes ids.

(d)-(e) The command and its fences: find() is read-only and runs unchanged in the three modes: the live file mode=ro, a copy mode=ro + immutable=1, and
inside the apply's own transaction (BEGIN IMMEDIATE), where its fingerprint must equal the one the dry run printed.
apply() deletes by a Core DELETE on the keys (competition_teams by its composite key, never the ORM relationship;
matches by id), then checks the result in the same transaction (total_changes equals the plan; every deleted key gone;
nothing references a deleted id; the NFL competition's rows and the teams table unchanged), and rolls back on any
failure. The command (cli.py retire-college-nfl-rows) holds the DB lock and verifies the backup first.
"""
from __future__ import annotations

import hashlib
from datetime import timedelta

COLLEGE = "NCAA"
NFL = "NFL"
AF = "api_american_football"
NFL_MAX = 32                                    # src/walters/nfl_backtest.NFL_EXPECTED_TEAMS (pinned equal by a test)
NOT_A_TWIN = ("STALE_ORPHAN", "CANCELLED")      # retired or cancelled: never the NFL twin
COMMAND = "retire-college-nfl-rows"
NOTHING_LINE = f"{COMMAND}: nothing to retire"
WHOLE_RUN = "REFUSED (the whole run, nothing written)"
ROLLED_BACK = "ROLLED BACK (nothing written)"


def _window():
    from src.ingestion.match_dedupe import WINDOW_H
    return timedelta(hours=WINDOW_H)


def _q(name: str) -> str:
    return '"' + str(name).replace('"', '""') + '"'


def _ids(xs) -> str:
    return ", ".join(str(x) for x in xs)


def _status(m) -> str:
    return getattr(m.status, "name", str(m.status))


def live_refs(s) -> dict:
    """referenced table (lower case) -> sorted [(table, column)] from the live file's declared foreign keys (PRAGMA
    foreign_key_list over every table in sqlite_master; the read remove_allstar_rows.children_of makes, law 1)."""
    con = s.connection()
    out: dict = {}
    tables = [r[0] for r in con.exec_driver_sql("SELECT name FROM sqlite_master WHERE type = 'table' "
                                                "AND name NOT LIKE 'sqlite_%' ORDER BY name")]
    for t in tables:
        for fk in con.exec_driver_sql(f"PRAGMA foreign_key_list({_q(t)})"):
            out.setdefault(str(fk[2]).lower(), set()).add((t, fk[3]))
    return {k: sorted(v) for k, v in out.items()}


def orm_refs(s) -> list:
    """[(table, column)] of the ORM's references to matches.id, the tables absent from the live file skipped
    (match_dedupe._fk_tables; its SKIPPED_ABSENT is cleared first, as dedupe-matches does)."""
    from src.ingestion import match_dedupe as md

    md.SKIPPED_ABSENT.clear()
    return sorted({(t.name, c.name) for t, c, _u in md._fk_tables(s)})


def _comp(s, code):
    from sqlalchemy import select

    from src.db.schema import Competition, Sport
    return s.execute(select(Competition).where(Competition.code == code, Competition.sport == Sport.NFL)
                     ).scalar_one_or_none()


def find(s) -> dict:
    """The plan, read-only (SELECTs and PRAGMA reads only). Keys: absent (competition codes not stored), set, exempt,
    guards (whole-run refusals), refs_orm, refs_live, skipped, ct_refs, max_id, matches, memberships, record."""
    from sqlalchemy import and_, func, or_, select

    from src.db.schema import CompetitionTeam, Match, Team, TeamRating
    from src.ingestion import match_dedupe as md
    from src.ingestion import score_orientation as so
    from src.ingestion.placeholder import is_placeholder_team
    from src.ingestion.service import IngestionService

    plan = {"absent": [], "set": [], "exempt": [], "guards": [], "refs_orm": [], "refs_live": [], "skipped": [],
            "ct_refs": [], "max_id": None, "matches": [], "memberships": [], "record": 0}
    ncaa, nfl = _comp(s, COLLEGE), _comp(s, NFL)
    plan["absent"] = [code for code, c in ((COLLEGE, ncaa), (NFL, nfl)) if c is None]

    # (a) the set: _nfl_members (any season), less the placeholder by its primary id (545 Q6)
    members = IngestionService._nfl_members(s, ncaa) if ncaa is not None and nfl is not None else frozenset()
    teams = {t.id: t for t in s.execute(select(Team).where(Team.id.in_(sorted(members)))).scalars()} if members \
        else {}
    exempt = sorted(i for i in members if i in teams and is_placeholder_team((teams[i].external_ids or {}).get(AF)))
    tset = sorted(set(members) - set(exempt))
    plan["set"], plan["exempt"] = tset, exempt

    # the whole-run guards (545 Q4; the plan's (b) on the two reference lists and the record)
    if len(tset) > NFL_MAX:
        plan["guards"].append(f"the NFL set holds {len(tset)} teams, more than {NFL_MAX}: {_ids(tset)}")
    if tset:
        played = set()
        for h, a in s.execute(select(Match.home_team_id, Match.away_team_id)
                              .where(Match.competition_id == nfl.id)):
            played.update((h, a))
        none = [t for t in tset if t not in played]
        if none:
            plan["guards"].append(f"set team(s) with no matches row in the NFL competition (any season, any status): "
                                  f"{_ids(none)}")
    orm = orm_refs(s)
    plan["skipped"] = sorted(md.SKIPPED_ABSENT)
    live = live_refs(s)
    plan["refs_orm"], plan["refs_live"] = orm, live.get("matches", [])
    only_orm = sorted(set(orm) - set(plan["refs_live"]))
    only_live = sorted(set(plan["refs_live"]) - set(orm))
    if only_orm or only_live:
        plan["guards"].append("the references to matches.id disagree: "
                              + "; ".join(x for x in (
                                  f"in the ORM only: {_ids(f'{t}.{c}' for t, c in only_orm)}" if only_orm else "",
                                  f"in the live file only: {_ids(f'{t}.{c}' for t, c in only_live)}" if only_live
                                  else "") if x))
    plan["ct_refs"] = live.get("competition_teams", [])
    if plan["ct_refs"]:
        plan["guards"].append(f"a live foreign key names competition_teams: "
                              f"{_ids(f'{t}.{c}' for t, c in plan['ct_refs'])}")
    if md.record_rows_on(s, []) == md.RECORD_UNREADABLE:
        plan["guards"].append(f"{md.RECORD_LINE}: {md.RECORD_UNREADABLE}")
    if plan["guards"] or not tset:
        return plan

    plan["max_id"] = s.execute(select(func.max(Match.id))).scalar()
    win = _window()
    cands = s.execute(select(Match).where(Match.competition_id == ncaa.id,
                                          or_(Match.home_team_id.in_(tset), Match.away_team_id.in_(tset)))
                      .order_by(Match.id)).scalars().all()
    score_fields = [f for pair in so.SCORE_PAIRS for f in pair] + [so.RESULT_FIELD]
    for m in cands:
        h, a = m.home_team_id, m.away_team_id
        rows = s.execute(select(Match).where(Match.competition_id == nfl.id,
                                             or_(and_(Match.home_team_id == h, Match.away_team_id == a),
                                                 and_(Match.home_team_id == a, Match.away_team_id == h)))
                         .order_by(Match.id)).scalars().all()
        same = [x for x in rows if so.orientation((x.home_team_id, x.away_team_id), (h, a)) == so.SAME]
        rev = [x for x in rows if so.orientation((x.home_team_id, x.away_team_id), (h, a)) == so.REVERSED]
        equal = [x for x in same if x.utc_date == m.utc_date]
        twins = [x for x in equal if _status(x) not in NOT_A_TWIN]
        retired = [x for x in equal if _status(x) in NOT_A_TWIN]
        near = [x for x in same if x.utc_date != m.utc_date and abs(x.utc_date - m.utc_date) <= win]
        rev_near = [x for x in rev if abs(x.utc_date - m.utc_date) <= win]
        why = []
        if not twins:
            why.append("no NFL twin (the same home and away, the equal kickoff, not STALE_ORPHAN or CANCELLED)"
                       + (f"; at the equal kickoff only {_ids(f'{x.id} {_status(x)}' for x in retired)}"
                          if retired else ""))
        elif len(twins) > 1:
            why.append(f"two NFL twins: {_ids(x.id for x in twins)}")
        if rev_near:
            why.append(f"the pair reversed in the NFL competition within 12h: {_ids(x.id for x in rev_near)}")
        if near:
            why.append(f"the pair at another kickoff within 12h: {_ids(x.id for x in near)}")
        if len(twins) == 1:
            tw = twins[0]
            lacks = [f for f in score_fields if getattr(m, f) is not None and getattr(tw, f) is None]
            contra = [f for f in score_fields if getattr(m, f) is not None and getattr(tw, f) is not None
                      and getattr(tw, f) != getattr(m, f)]
            if lacks:
                why.append(f"a score the NFL row lacks: {_ids(lacks)}")
            if contra:
                why.append(f"a score the NFL row contradicts: {_ids(contra)}")
        hang = []
        for t, c in orm:
            n = s.connection().exec_driver_sql(f"SELECT COUNT(*) FROM {_q(t)} WHERE {_q(c)} = ?", (m.id,)).scalar()
            if n:
                hang.append(f"{t}.{c} {n}")
        if hang:
            why.append(f"rows hang on it: {_ids(hang)}")
        rec = md.record_rows_on(s, [m.id])
        if isinstance(rec, int) and rec:
            why.append(f"record rows on it: {rec}")
        if m.id == plan["max_id"]:
            why.append(f"its id is the table's highest (MAX(matches.id) {plan['max_id']})")
        plan["matches"].append({
            "id": m.id, "season": m.season, "utc": m.utc_date.isoformat(), "home": h, "away": a,
            "status": _status(m),
            "score": f"{m.home_score}-{m.away_score}" if m.home_score is not None or m.away_score is not None
            else None,
            "orientation": (m.external_ids or {}).get(so.PROVIDER_ORIENTATION_KEY),
            "twin": twins[0].id if len(twins) == 1 else None, "reasons": why})

    retire = {x["id"] for x in plan["matches"] if not x["reasons"]}
    kept = {}
    for x in plan["matches"]:
        if x["reasons"]:
            for t in (x["home"], x["away"]):
                if t in tset:
                    kept.setdefault(t, []).append(x["id"])
    for ct in s.execute(select(CompetitionTeam).where(CompetitionTeam.competition_id == ncaa.id,
                                                      CompetitionTeam.team_id.in_(tset))
                        .order_by(CompetitionTeam.team_id, CompetitionTeam.season)).scalars():
        why = []
        if kept.get(ct.team_id):
            why.append(f"team {ct.team_id} still holds college match(es) this run does not remove: "
                       f"{_ids(sorted(set(kept[ct.team_id])))}")
        n = s.execute(select(func.count()).select_from(TeamRating).where(TeamRating.team_id == ct.team_id,
                                                                         TeamRating.competition_id == ncaa.id)
                      ).scalar()
        if n:
            why.append(f"team_ratings on the college competition: {n}")
        plan["memberships"].append({"competition": ncaa.id, "team": ct.team_id, "season": ct.season, "reasons": why})
    plan["record"] = md.record_rows_on(s, sorted(retire))
    return plan


def retire_matches(plan) -> list:
    return [x for x in plan["matches"] if not x["reasons"]]


def retire_memberships(plan) -> list:
    return [x for x in plan["memberships"] if not x["reasons"]]


def refused(plan) -> list:
    return [x for x in plan["matches"] + plan["memberships"] if x["reasons"]]


def nothing(plan) -> bool:
    """Plan (f): no college row of a set team at all, planned or refused."""
    return not plan["guards"] and not plan["matches"] and not plan["memberships"]


def fingerprint(plan) -> str:
    """sha256 of the receipt as reviewed: every body line the dry run printed above the fingerprint (the set, the
    exempt, the references, each match with its season, kickoff, teams, status, score and provider_orientation, each
    membership, every reason, the record line). The apply is bound to exactly what the operator read: a row whose
    printed state changed since, though still eligible, changes the fingerprint (Codex P1 on #1217). Paths and modes
    are not in it (the header carries them), so a copy's preflight and the live dry run agree."""
    return hashlib.sha256("\n".join(_body(plan)).encode()).hexdigest()


def _body(plan) -> list:
    """The receipt's body lines, without the fingerprint line."""
    from src.ingestion import match_dedupe as md

    out = [f"  competition {code} not stored" for code in plan["absent"]]
    out.append(f"  NFL set: {len(plan['set'])} team(s) holding a membership of the NFL competition, any season: "
               f"{_ids(plan['set']) or 'none'} · the placeholder exempt by its primary id: "
               + (_ids(f"team {t}" for t in plan["exempt"]) or "none"))
    agree = set(plan["refs_orm"]) == set(plan["refs_live"])
    out.append(f"  references to matches.id: ORM {len(plan['refs_orm'])} · live {len(plan['refs_live'])} · "
               f"{'agree' if agree else 'DISAGREE'} · references to competition_teams: live {len(plan['ct_refs'])}")
    if plan["skipped"]:
        out.append(f"  reference tables absent from the live DB, skipped (they hold no references): {plan['skipped']}")
    if plan["guards"]:
        return out + [f"{WHOLE_RUN}: {g}" for g in plan["guards"]]
    for x in plan["matches"]:
        head = (f"  [match] {x['id']} season {x['season']} {x['utc']} home {x['home']} away {x['away']} status "
                f"{x['status']} score {x['score'] or 'none'} provider_orientation {x['orientation'] or 'none'}")
        out.append(f"{head}: " + (f"REFUSED — {'; '.join(x['reasons'])}" if x["reasons"]
                                  else f"retire (NFL twin {x['twin']})"))
    for x in plan["memberships"]:
        out.append(f"  [membership] team {x['team']} season {x['season']}: "
                   + (f"REFUSED — {'; '.join(x['reasons'])}" if x["reasons"] else "retire"))
    out.append(f"  {md.record_line(plan['record'])}")
    return out


def lines(plan) -> list:
    """The receipt's body (after the header, before the last line): the body, then its fingerprint."""
    out = _body(plan)
    if plan["guards"]:
        return out
    return out + [f"  fingerprint {fingerprint(plan)}"]


def last_line(plan, mode: str, memberships=None, matches=None) -> str:
    """The run's last line: NOTHING_LINE (plan (f)), or the plan's receipt line (plan (e))."""
    if plan["guards"]:
        return f"{COMMAND} · {mode} · memberships 0 · matches 0 · REFUSED (the whole run)"
    if nothing(plan):
        return NOTHING_LINE
    mem = len(retire_memberships(plan)) if memberships is None else memberships
    mat = len(retire_matches(plan)) if matches is None else matches
    return f"{COMMAND} · {mode} · memberships {mem} · matches {mat} · refused {len(refused(plan))}"


def exit_code(plan) -> int:
    """0: nothing to retire, or no refusal; 2: a whole-run guard or any refused row (545 Q5)."""
    return 2 if plan["guards"] or refused(plan) else 0


# ------------------------------------------------------------------------------------------------ the apply ----

def write_engine(path):
    """An engine on the live file for the apply alone: one connection (NullPool), opened mode=rw (never created),
    autocommit at the driver, and a transaction begun as BEGIN IMMEDIATE (SQLAlchemy's pysqlite recipe), so the find,
    the deletes and the post-check share one write-locked transaction."""
    import sqlite3

    from sqlalchemy import create_engine, event
    from sqlalchemy.pool import NullPool

    uri = path.as_uri() + "?mode=rw"
    eng = create_engine("sqlite://", poolclass=NullPool,
                        creator=lambda: sqlite3.connect(uri, uri=True, isolation_level=None,
                                                        check_same_thread=False))

    @event.listens_for(eng, "begin")
    def _begin(conn):                                   # noqa: ANN001
        conn.exec_driver_sql("BEGIN IMMEDIATE")

    return eng


def _counts(conn, nfl_id, ncaa_id) -> dict:
    one = lambda sql, *p: conn.exec_driver_sql(sql, p).scalar()  # noqa: E731
    return {"teams": one("SELECT COUNT(*) FROM teams"),
            "nfl matches": one("SELECT COUNT(*) FROM matches WHERE competition_id = ?", nfl_id),
            "nfl memberships": one("SELECT COUNT(*) FROM competition_teams WHERE competition_id = ?", nfl_id),
            "college matches": one("SELECT COUNT(*) FROM matches WHERE competition_id = ?", ncaa_id),
            "college memberships": one("SELECT COUNT(*) FROM competition_teams WHERE competition_id = ?", ncaa_id)}


def delete_planned(conn, plan) -> None:
    """Core DELETEs by key: each planned membership by (competition_id, team_id, season), then each planned match by
    id. Nothing else."""
    for x in retire_memberships(plan):
        conn.exec_driver_sql("DELETE FROM competition_teams WHERE competition_id = ? AND team_id = ? AND season = ?",
                             (x["competition"], x["team"], x["season"]))
    for x in retire_matches(plan):
        conn.exec_driver_sql("DELETE FROM matches WHERE id = ?", (x["id"],))


def post_check(s, conn, plan, before: dict, changed: int, nfl_id: int, ncaa_id: int) -> list:
    """What must hold before the commit; [] when it all does, else each failure in words."""
    from src.ingestion import match_dedupe as md

    mem, mat = retire_memberships(plan), retire_matches(plan)
    ids = [x["id"] for x in mat]
    bad = []
    if changed != len(mem) + len(mat):
        bad.append(f"total_changes moved by {changed}, not the {len(mem) + len(mat)} planned")
    for x in mem:
        if conn.exec_driver_sql("SELECT COUNT(*) FROM competition_teams WHERE competition_id = ? AND team_id = ? "
                                "AND season = ?", (x["competition"], x["team"], x["season"])).scalar():
            bad.append(f"membership team {x['team']} season {x['season']} still stored")
    for i in ids:
        if conn.exec_driver_sql("SELECT COUNT(*) FROM matches WHERE id = ?", (i,)).scalar():
            bad.append(f"match {i} still stored")
    for t, c in plan["refs_orm"]:
        for i in ids:
            n = conn.exec_driver_sql(f"SELECT COUNT(*) FROM {_q(t)} WHERE {_q(c)} = ?", (i,)).scalar()
            if n:
                bad.append(f"{t}.{c} holds {n} row(s) on deleted match {i}")
    rec = md.record_rows_on(s, ids)
    if rec not in (0, md.RECORD_ABSENT):
        bad.append(f"{md.RECORD_LINE}: {rec}")
    after = _counts(conn, nfl_id, ncaa_id)
    want = dict(before, **{"college matches": before["college matches"] - len(mat),
                           "college memberships": before["college memberships"] - len(mem)})
    for k, v in want.items():
        if after[k] != v:
            bad.append(f"{k}: {after[k]}, expected {v}")
    return bad


def apply(path, expect: str, out) -> int:
    """The apply, in one transaction on the live file (the caller holds the DB lock and has verified the backup).
    Re-runs find() inside BEGIN IMMEDIATE; refuses (exit 2, nothing written) on a whole-run guard or a fingerprint
    other than `expect`; deletes the planned rows; post-checks; COMMIT, else ROLLBACK (exit 1). Exit 2 after a commit
    when any row was refused (545 Q5: the refused rows stay, named)."""
    from sqlalchemy.orm import Session

    mode = "APPLY (nothing written)"
    eng = write_engine(path)
    try:
        with eng.connect() as conn:
            trans = conn.begin()
            try:
                s = Session(bind=conn, autoflush=False, expire_on_commit=False)
                plan = find(s)
                for ln in lines(plan):
                    out(ln)
                if plan["guards"]:
                    trans.rollback()
                    out(last_line(plan, mode))
                    return 2
                got = fingerprint(plan)
                if got != expect:
                    trans.rollback()
                    out(f"REFUSED (nothing written): --fingerprint {expect} is not this read's {got}: the database "
                        "changed since the dry run, or the fingerprint is another run's; run the dry run again")
                    out(f"{COMMAND} · {mode} · memberships 0 · matches 0 · REFUSED (fingerprint)")
                    return 2
                if nothing(plan):
                    trans.rollback()
                    out(NOTHING_LINE)
                    return 0
                nfl_id, ncaa_id = _comp(s, NFL).id, _comp(s, COLLEGE).id
                before = _counts(conn, nfl_id, ncaa_id)
                raw = conn.connection.driver_connection
                tc = raw.total_changes
                delete_planned(conn, plan)
                changed = raw.total_changes - tc
                bad = post_check(s, conn, plan, before, changed, nfl_id, ncaa_id)
                s.close()
                if bad:
                    trans.rollback()
                    out(f"{ROLLED_BACK}: {'; '.join(bad)}")
                    out(f"{COMMAND} · {mode} · memberships 0 · matches 0 · ROLLED BACK")
                    return 1
                trans.commit()
            except Exception as e:  # noqa: BLE001 - rolled back and receipted, never a half-written run
                if trans.is_active:
                    trans.rollback()
                out(f"{ROLLED_BACK}: {type(e).__name__}: {e}"[:400])
                out(f"{COMMAND} · {mode} · memberships 0 · matches 0 · ROLLED BACK")
                return 1
            except BaseException:
                if trans.is_active:
                    trans.rollback()
                out(f"{ROLLED_BACK}: interrupted")
                raise
    finally:
        eng.dispose()
    out(f"  rows deleted {changed} (total_changes) · post-check ok")
    out(last_line(plan, "APPLIED"))
    return exit_code(plan)
