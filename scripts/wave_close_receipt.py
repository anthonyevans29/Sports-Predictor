"""
WAVE CLOSE RECEIPT (ARCHITECT 2026-12-24, addendum 795 item 3(C); #322) — read-only, counts only.

795 item 3(C), verbatim: "Q8's VEHICLE: A LATER SMALL PR, read-only code. A --db copy route on the form of
scripts/leagues_close_receipt.py that takes the codes and an instant, keeps to regular rounds, and counts the closes
after the instant by cause. A head by Fri 2027-01-08 12:00 ET. The first read is by my block, when a league has finished
its two rounds after the deploy." Addendum 731 item 4(a), verbatim in part: "Q8: two full regular rounds a league after
the deploy, by my block on the host's copy, by cause."

WHAT IT COUNTS. Per league of the second wave (desk_policy.WAVE_VENUE_COMPS, which CI pins to chains.WAVE_CODES), the
season's regular-round games that kick off strictly after --after and are FINISHED: how many have addendum 150's
three-way Kalshi close, and how many have none, by the close record's own causes. The close is read through the close
record's own guard and rule (paper._guarded_three_way at the stored kickoff), never a second one. No score is used: a
FINISHED game whose row holds no result counts here, where the close record leaves it out.
  - Every other game after the instant is counted under "not counted", by its reason: a stored status that is not
    FINISHED (a SCHEDULED game whose kickoff is not later than the copy's newest stored capture is named apart: it
    should have kicked off, and the copy does not know it), an abandoned game (stored as cancelled, raw code ABD),
    AWD / WO, or a play-off round.
  - A round is regular where soccer_v23.placement_with_source says so: soccer_expansion.placement first (F3), then the
    ruled table of addendum 456. A game after the instant whose label neither places is left out and named by its
    label, never guessed, and the exit is 2 (a cancelled or stale_orphan row needs no label: it is counted as such).
  - Per round with a counted game: every stored game of it, counted or not counted by its reason, so the line adds up.
    A round is FULL when each stored game of it is counted, AWD / WO, cancelled or stale_orphan. A game finished before
    the instant, or one postponed, abandoned or not finished whatever its date, keeps its round from being FULL. The
    full rounds have a line of their own: Q8's figure when a league has two.
  - The read never stops at two rounds: the league's line holds every counted game after the instant.
  - Each game without a close is named (match id, round, kickoff, cause), and so is each close more than 6 hours old at
    kickoff, which counts all the same (addendum 164 item 2(c): "a close more than 6 hours old is counted but named").
No price, probability, log-loss, score or team is printed. The count judges nothing: no bar, no model.

--db COPY is required: a .backup copy, read mode=ro + immutable=1 (addendum 198 item 6(ii)) by leagues_close_receipt's
own copy fence and read-only engine. It is refused, never created, when it is missing, not a database, under data/, the
app's configured database, or beside a -wal / -shm / -journal file. The live database is never read.

Exit: 0 when every league asked for was read whole; 2 when an option or the copy is refused (nothing read), or when a
league stores no game of the season or holds, on a game after the instant that is not cancelled or stale_orphan, a label
nobody has placed (the other leagues still print).

Run:  python3 scripts/wave_close_receipt.py --db COPY --after 2027-01-05T15:00:00Z [--codes EL1,SCO] [--season 2026/27]
"""
from __future__ import annotations

import argparse
import sys
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from scripts import leagues_close_receipt as lcr  # noqa: E402  the form: its copy fence and its read-only engine
from src.db.schema import Competition, Match, MatchStatus, OddsSnapshot  # noqa: E402
from src.walters import kalshi_legs, paper  # noqa: E402
from src.walters.desk_policy import WAVE_VENUE_COMPS  # noqa: E402
from src.walters.leagues_window import parse_instant  # noqa: E402
from src.walters.mlb_pitchers_gate import GateRefused, open_ro  # noqa: E402
from src.walters.soccer_expansion import AWARDED  # noqa: E402
from src.walters.soccer_v23 import placement_with_source  # noqa: E402

REFUSED = lcr.REFUSED
# {cause key: its words}, the close record's own: mismatched legs, then paper.UNPRICED's
CAUSES = {paper.MISMATCHED: "mismatched legs", **{key: text.split(" {k}")[0] for key, text in paper.UNPRICED}}
BEFORE, PAST = "finished before the instant", "scheduled but past its kickoff in the copy"
AWD, ABANDONED, PLAYOFF = "AWD/WO", "abandoned", "in a play-off round"
NO_FIXTURE = ("cancelled", "stale_orphan")            # rows no round waits for; a postponed game is still to be played
DONE = {AWD, *NO_FIXTURE}                             # beside its counted games, all that a FULL round may hold


def not_counted(m, after, clock) -> str | None:
    """Why a stored game is not counted, or None: FINISHED, not AWD / WO, and kicking off strictly after the instant."""
    word, raw = str(getattr(m.status, "value", m.status) or "").lower(), (m.status_raw or "").strip().upper()
    if raw == "ABD":                                  # the adapter stores it as CANCELLED; it can be played again
        return ABANDONED
    if raw in AWARDED:
        return AWD
    if m.status == MatchStatus.FINISHED:
        return BEFORE if m.utc_date <= after else None
    return PAST if m.status == MatchStatus.SCHEDULED and clock is not None and m.utc_date <= clock else word


def read(codes, after, season: str) -> tuple:
    """(the copy's newest stored capture, {code: the league's counts}) over one read-only session, rolled back."""
    from sqlalchemy import func, select

    from src.db.database import session_scope
    out: dict = {}
    with session_scope() as s:
        clock = s.execute(select(func.max(OddsSnapshot.captured_at))).scalar()
        for code in codes:
            stored = list(s.execute(select(Match).join(Competition, Competition.id == Match.competition_id)
                                    .where(Competition.code == code).order_by(Match.utc_date, Match.id)).scalars())
            games = [m for m in stored if m.season == season]
            r = out[code] = {"games": len(games), "seasons": sorted({m.season for m in stored if m.season}),
                             "all": Counter(), "apart": Counter(), "rounds": {}, "unplaced": Counter(),
                             "missing": [], "stale": []}
            played = []
            for m in games:
                why, place = not_counted(m, after, clock), placement_with_source(code, m.stage)[0]
                if place == "regular":
                    rnd = r["rounds"].setdefault(m.stage, {"counts": Counter(), "apart": Counter()})
                    if why is None:
                        played.append(m)
                        continue
                    rnd["apart"][why] += 1
                if m.utc_date <= after:
                    continue
                if place == "regular" or why in NO_FIXTURE:
                    r["apart"][why] += 1
                elif place is None:
                    r["unplaced"][m.stage] += 1
                else:
                    r["apart"][PLAYOFF] += 1
            ids = [m.id for m in played]
            snaps = paper._kalshi_snaps(s, ids)
            mism = kalshi_legs.mismatched(s, ids) if ids else {}
            tickers, current, homes = paper._three_way_guards(s, ids, snaps)
            for m in played:
                cl, why = paper._guarded_three_way(m, snaps.get(m.id, []), m.utc_date, mism, tickers, homes,
                                                   current.get(m.id))
                for c in (r["all"], r["rounds"][m.stage]["counts"]):
                    c.update(("finished", "close" if cl is not None else why))
                if cl is None:
                    r["missing"].append((m.id, m.stage, m.utc_date, why))
                elif (age := (m.utc_date - cl["captured_at"]).total_seconds() / 3600.0) > paper.STALE_CLOSE_H:
                    r["stale"].append((m.id, m.stage, m.utc_date, age))
        s.rollback()
    return clock, out


def tally(c) -> str:
    """The counted games of one line: closes and causes add up to "finished"."""
    return (f"finished {c['finished']} · with a three-way close {c['close']}"
            + (f" ({c['close'] / c['finished']:.1%})" if c["finished"] else "")
            + "".join(f" · {words} {c[key]}" for key, words in CAUSES.items() if c[key]))


def beside(apart) -> str:
    return " · not counted: " + ", ".join(f"{k} {n}" for k, n in sorted(apart.items())) if apart else ""


def round_number(label: str) -> tuple:
    return int(label.rsplit(" - ", 1)[1]), label        # every regular form is "<form> - <n>"


def league_lines(code: str, r: dict, season: str) -> list[str]:
    if not r["games"]:
        return [f"- {code} · NO STORED GAME of {season}; seasons stored: {', '.join(r['seasons']) or 'none'}"]
    rounds = {label: r["rounds"][label] for label in sorted(r["rounds"], key=round_number)
              if r["rounds"][label]["counts"]}
    full = {label for label, x in rounds.items() if set(x["apart"]) <= DONE}
    L = [f"- {code} · {tally(r['all'])}{beside(r['apart'])}",
         f"  - full rounds {len(full)}"
         + (" · " + tally(sum((rounds[label]["counts"] for label in full), Counter())) if full else "")]
    for label, x in rounds.items():
        L.append(f"  - {label} ·{' FULL ·' if label in full else ''} stored games "
                 f"{x['counts']['finished'] + sum(x['apart'].values())} · {tally(x['counts'])}{beside(x['apart'])}")
    if r["unplaced"]:
        L.append("  - A LABEL NOBODY HAS PLACED, its games left out, never guessed: " + ", ".join(
            f"{k!r} {n}" for k, n in sorted(r["unplaced"].items(), key=str)))
    L += [f"  - no close: match {mid} · {label} · kickoff {ko:%a %Y-%m-%d %H:%M}Z · {CAUSES[why]}"
          for mid, label, ko, why in r["missing"]]
    L += [f"  - a close more than {paper.STALE_CLOSE_H:g} h old at kickoff, counted: match {mid} · {label} · kickoff "
          f"{ko:%a %Y-%m-%d %H:%M}Z · {age:.2f} h" for mid, label, ko, age in r["stale"]]
    return L


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.strip().split("\n\n")[0])
    ap.add_argument("--db", required=True, help="a .backup copy outside data/, read mode=ro + immutable=1")
    ap.add_argument("--after", required=True,
                    help="a UTC instant (YYYY-MM-DDTHH:MM:SSZ), the deploy's: games kicking off strictly after it")
    ap.add_argument("--codes", default=",".join(WAVE_VENUE_COMPS),
                    help="the leagues, comma-separated, of the wave's six (default: all six)")
    ap.add_argument("--season", default=lcr.SEASON, help="the season as the DB stores it (default 2026/27)")
    a = ap.parse_args(argv)
    after = parse_instant(a.after)
    codes = tuple(dict.fromkeys(c.strip().upper() for c in a.codes.split(",") if c.strip()))
    if after is None:
        print(f"REFUSED: --after {a.after!r} is not a UTC instant (YYYY-MM-DDTHH:MM:SSZ); nothing read")
        return REFUSED
    if not codes or set(codes) - set(WAVE_VENUE_COMPS):
        print(f"REFUSED: --codes {a.codes!r}: this receipt reads the wave's leagues alone "
              f"({', '.join(WAVE_VENUE_COMPS)}); nothing read")
        return REFUSED
    try:
        f = lcr.copy_file(a.db)
        open_ro(f).close()                              # an empty file, or one that is no database, is refused
    except GateRefused as e:
        print(f"REFUSED: {e}" + ("" if str(e).endswith("nothing read") else "; nothing read"))
        return REFUSED
    with lcr.read_only(f, immutable=True):
        clock, res = read(codes, after, a.season)
    print(f"WAVE CLOSE RECEIPT (ARCHITECT 2026-12-24, addendum 795 item 3(C); #322) · read-only, counts only · season "
          f"{a.season} · regular rounds · games that kick off strictly after {a.after} · the close: "
          f"{paper.KIND_THREE_NAME} (addendum 150)")
    print(f"database: {f} (--db copy, mode=ro + immutable=1) · its newest stored capture: "
          f"{f'{clock:%Y-%m-%d %H:%M:%S}Z' if clock else 'none'} · say which machine and which backup it is")
    for code, r in res.items():
        print("\n".join(league_lines(code, r, a.season)))
    print(f"TOTAL ({', '.join(res)}) · {tally(sum((r['all'] for r in res.values()), Counter()))}")
    short = [c for c, r in res.items() if not r["games"] or r["unplaced"]]
    if short:
        print(f"NOT READ WHOLE: {', '.join(short)} (no stored game, or a label nobody has placed)")
    return REFUSED if short else 0


if __name__ == "__main__":
    sys.exit(main())
