"""
NFL prediction path (phase 2b, 2026-09-09 — built the day the gate passed).

predict_nfl(): walks the full finished stream (preseason excluded) with the
gate-passed v1 Elo to current ratings, then writes win probabilities for
upcoming games. Match-only upsert (the S13 lesson: one row per match, ever).

export_nfl_predictions(): the NFL file (nfl_elo_v1 live since Week 3,
2026-09-22; UNCERTIFIED since 2026-11-02, addendum 214: market-only, its rows a labelled shadow; rehearsal=false) — fixtures, model probabilities, tier, the
market block with the quarantine contract, the STALE-BOOK? venue check, the
Elo/rest "why" fields, and an input_quality block with QB status front and
center.
"""
from __future__ import annotations

import json
import logging
import os
from datetime import datetime, timedelta

from sqlalchemy import select

from src.db.database import session_scope
from src.db.schema import Injury, Match, MatchStatus, Odds, OddsSnapshot, Prediction, Sport
from src.walters.nfl_backtest import (NFLEloConfig, _State, _expected_home, _update,
                                      nfl_scoped, scope_line)
from src.walters.provenance import git_sha as _git_sha
from src.walters.qb_audit import is_qb
from src.timeutil import utc_now_naive

log = logging.getLogger(__name__)

# ARCHITECT 2026-11-01 14:25 ET, addendum 205 item 1 (a docs line; nothing moves): the quarantine threshold reads the
# exported, ROUNDED divergence (divergence_pp below: round(..., 1)), the conservative side of the boundary, and the
# Desk reads the same exported field. The contract sentence, verbatim:
# ARCHITECT 2026-11-01 17:10 ET, addendum 207 item 1 (verbatim; it replaces addendum 205 item 1's sentence)
QUARANTINE_ROUNDING_NOTE = ("The threshold is applied to the absolute value of market_divergence_pp as exported, rounded "
                            "to one decimal: an unrounded divergence whose absolute value rounds to 15.0 (14.96 to 14.99 "
                            "on either side of zero; exactly 14.95 goes by the float's binary representation) is "
                            "quarantined, the conservative side of the boundary.")

MODEL_VERSION = "nfl_elo_v1"
# ARCHITECT 2026-11-02 10:15 ET, addendum 214 item 4(a), verbatim in part: "the model's probabilities, divergence and
# quarantine fields stay on the page labelled uncertified (the confirmation's record)". Item 2: "the model is
# UNCERTIFIED as of this addendum. NFL goes MARKET-ONLY". The file's label is this one ADDITIVE top-level field (no field
# renamed or removed; every row still reaches the Desk, which calls each one PASS: desk_policy.NFL_MARKET_ONLY_RULE),
# and the note's lead sentence says the same. Item 3: its predictions keep being exported as a SHADOW, labelled
# uncertified, until the forward confirmation is read.
# TYPED, NOT READ (ARCHITECT 2026-11-23 18:36 ET, addendum 483 item 5(c), verbatim): "THE TWO THAT TYPE THEIR LABEL
# (#780's rows 3 and 4) STAY TYPED. The Desk's market-only rule and the export's own field change only with the ruling
# that lifts them; neither follows a registry read by itself. Say so in a comment at each, in that PR." This is row 3:
# CERTIFICATION below and the note's lead sentence in export_nfl_predictions ("UNCERTIFIED (addendum 214): ...") STAY
# TYPED here, never read from registry.certification_of. A registry entry that reads nfl_elo_v1 certified changes
# neither; only the architect's ruling that lifts addendum 214 (on the confirmation read, item 3) does. The graded
# results file's "model_certification" (export_nfl_results, addendum 483 item 5(a)) is the one that IS read from the
# registry; this slate field is not. (The Cockpit reads any value of this field as uncertified: cardUncertified.)
CERTIFICATION = ("uncertified (addendum 214): nfl_elo_v1 failed its frozen gate on the complete warm-up; a shadow, "
                 "market-only until the confirmation read")


def _current_ratings(progress=None, cfg: NFLEloConfig | None = None, floor: str | None = None,
                     receipt: dict | None = None) -> _State:
    """v1's live walk: every FINISHED non-preseason NFL game with both scores, by kickoff then id. `cfg` (ARCHITECT
    2026-11-04, addendum 247 item 2(6), the rehearsal arm): nfl_elo_v2's config over the SAME games for the whole walk;
    None is v1's NFLEloConfig(), unchanged. `floor` (ARCHITECT 2026-11-04 11:50 ET, addendum 251 item 3(3), the
    rehearsal arm only: nfl_rehearsal.WALK_FLOOR, the gate's warm-up season): the games before it are excluded from
    this walk and counted into receipt["before_floor"]; None (v1's walk, every caller but the arm) is unchanged."""
    cfg = cfg if cfg is not None else NFLEloConfig()
    st = _State()
    with session_scope() as s:
        games = list(s.execute(
            nfl_scoped(select(Match)).where(
                Match.status == MatchStatus.FINISHED,
                Match.home_score.is_not(None),
                Match.away_score.is_not(None),
            ).order_by(Match.utc_date, Match.id)
        ).scalars())
        games = [m for m in games if "pre" not in (m.stage or "").lower()]
        if floor is not None:                           # 251 item 3(3): the arm's walk only
            from src.walters.nfl_rehearsal import floor_split
            games, before = floor_split(games, floor)
            if receipt is not None:
                receipt["before_floor"] = before
        if progress:
            progress(scope_line("ratings", games))
        for m in games:
            _update(cfg, st, m.home_team_id, m.away_team_id, m.season,
                    m.home_score, m.away_score)
    return st


def _fb_live() -> bool:
    """Spread fallback dark switch (acceptance FAILED; ships only on a vetted PASS)."""
    from src.walters import spread_fallback as _fb
    return _fb.FALLBACK_LIVE


def _tier(p: float) -> str:
    # NFL-SPECIFIC thresholds, FROZEN 2026-09-10 pre-Week-1-results (backlog:
    # tier pre-commitment). Elo's NFL distribution is wider than MLB's and
    # the backtest's 70-80% band leaned over-confident; MLB's 0.60 bar made
    # 11/16 of the shakedown slate "strong", which tells a consumer nothing.
    top = max(p, 1 - p)
    if top >= 0.68:
        return "strong"
    if top >= 0.57:
        return "lean"
    return "toss-up"


def predict_nfl(days_ahead: int = 8, progress=None) -> int:
    cfg = NFLEloConfig()
    st = _current_ratings(progress)
    # THE REHEARSAL ARM (addendum 230 item 1(a) as ruled by 247; src/walters/nfl_rehearsal.py): nfl_elo_v2 priced beside
    # v1 for a game whose KICKOFF the registry's window covers, stored on v1's own row; dormant (nothing walked, nothing
    # stored) unless the host's registry reads PASS, status rehearsal and a window. v1's row is written exactly as before.
    from src.walters import nfl_rehearsal as reh
    gate = reh.read_gate()
    st2 = err2 = None
    walk_rc: dict = {}
    if gate.on:                                         # 247 item 2(6): v1's live walk under the declared term,
        try:                                            # from the walk floor (251 item 3(3))
            st2 = _current_ratings(cfg=gate.cfg, floor=reh.WALK_FLOOR, receipt=walk_rc)
        except Exception as e:                          # noqa: BLE001  (stored per row; never stops v1's rows)
            err2 = e
    written = armed = covered = 0
    with session_scope() as s:
        now = utc_now_naive()
        upcoming = list(s.execute(
            nfl_scoped(select(Match)).where(
                Match.status == MatchStatus.SCHEDULED,
                Match.utc_date >= now,
                Match.utc_date <= now + timedelta(days=days_ahead),
            ).order_by(Match.utc_date)
        ).scalars())
        if progress:
            progress(scope_line("prediction set", upcoming, per_week=True))
        for m in upcoming:
            p_home = _expected_home(cfg, st, m.home_team_id, m.away_team_id)
            arm = {}
            if gate.covers(m.utc_date):                 # 247 item 2(3): the game's kickoff, never the write clock
                covered += 1
                try:
                    if err2 is not None:
                        raise err2
                    arm = {"factor_breakdown": {reh.FB_KEY: reh.arm_block(gate, reh.price(
                        gate, _expected_home(gate.cfg, st2, m.home_team_id, m.away_team_id)))}}
                    armed += 1
                except Exception as e:                  # noqa: BLE001
                    arm = {"factor_breakdown": {reh.FB_KEY: reh.failed_block(gate, e)}}
            # Match-only upsert (S13): one prediction row per match, ever.
            s.query(Prediction).filter(Prediction.match_id == m.id).delete()
            s.add(Prediction(
                match_id=m.id,
                model_version=MODEL_VERSION,
                home_win_prob=round(p_home, 4),
                away_win_prob=round(1 - p_home, 4),
                draw_prob=None,
                computed_at=utc_now_naive(),
                **arm,
            ))
            written += 1
        if gate.on and progress:
            progress(f"rehearsal arm {reh.EID} ({gate.stamp}, {gate.form} {gate.value}): {armed} of {covered} "
                     f"covered rows priced (kickoff window {gate.opens_at:%Y-%m-%dT%H:%M:%SZ} to "
                     f"{gate.closes_at:%Y-%m-%dT%H:%M:%SZ}, closes_at excluded); "
                     f"{reh.floor_line(walk_rc.get('before_floor'))}; {reh.LABEL}")
    log.info("Wrote %d NFL predictions using %s", written, MODEL_VERSION)
    log.info("rehearsal arm %s: %s", reh.EID, f"{armed} of {covered} covered rows priced; "
             f"{reh.floor_line(walk_rc.get('before_floor'))}" if gate.on else f"dormant ({gate.why})")
    return written


def _rest_days(s, m) -> dict[str, float | None]:
    """Days since each side's previous NFL game (any non-cancelled/postponed
    status, preseason included — rest is physical), from the schedule.
    None = no earlier game on record."""
    out = {}
    for side, tid in (("home", m.home_team_id), ("away", m.away_team_id)):
        prev = s.execute(
            nfl_scoped(select(Match.utc_date)).where(
                Match.utc_date < m.utc_date,
                Match.status.notin_([MatchStatus.CANCELLED, MatchStatus.POSTPONED, MatchStatus.STALE_ORPHAN]),
                (Match.home_team_id == tid) | (Match.away_team_id == tid),
            ).order_by(Match.utc_date.desc()).limit(1)
        ).scalar()
        out[side] = round((m.utc_date - prev).total_seconds() / 86400.0, 1) if prev else None
    return out


# A game in progress when predict-nfl ran can finish (and enter the rating
# walk) afterwards, so the drift window opens a game-length before the
# earliest prediction write.
_DRIFT_LOOKBACK = timedelta(hours=4)


def elo_drift_games(s, since) -> list:
    """NFL games FINISHED (by the ratings walk's rules) with kickoff in
    [since - lookback, now]: results that may have entered the Elo walk after
    the predictions were written, so export-time elo_* fields can lead the
    stored home_win_prob. Empty in the normal back-to-back chain."""
    if since is None:
        return []
    return [m for m in s.execute(
        nfl_scoped(select(Match)).where(
            Match.status == MatchStatus.FINISHED,
            Match.home_score.is_not(None),
            Match.utc_date >= since - _DRIFT_LOOKBACK,
            Match.utc_date <= utc_now_naive(),
        )).scalars() if "pre" not in (m.stage or "").lower()]


def refuse_out_path(out_path: str) -> None:
    """Law 5 for --out (Codex on #433): the resolved target is never under data/ and never the configured
    database itself (a symlink or alias included). Raises ValueError before anything is opened for writing."""
    from pathlib import Path
    from src.walters.unl_ladders import data_dir
    tgt = Path(out_path).resolve()
    data = data_dir()
    # Codex round 4 on #433: every database this process can mean, not only an explicitly set DATABASE_URL: the
    # engine's own file (config.settings, the ./data/sports.db default included) and the environment's
    from config import settings
    from src.db.database import _engine
    urls = {os.getenv("DATABASE_URL") or "", settings.database_url or ""}
    files = {u.replace("sqlite:///", "", 1) for u in urls if u.startswith("sqlite:///")}
    if _engine.url.get_backend_name() == "sqlite" and _engine.url.database:
        files.add(_engine.url.database)
    # Codex round 2 on #433: the database's -wal / -shm / -journal sidecars too, and by file identity (a hard link
    # resolves to its own path), as _vqa_out_ok does
    dbs = [Path(str(Path(f).resolve()) + x) for f in sorted(files) for x in ("", "-wal", "-shm", "-journal")]

    def same(a, b) -> bool:
        try:
            return os.path.samefile(a, b)
        except OSError:
            return False
    if (tgt == data or data in tgt.parents or tgt in dbs
            or (tgt.exists() and any(x.exists() and same(tgt, x) for x in dbs))):
        raise ValueError(f"REFUSED: --out {out_path} is under data/ or is the database (or its sidecar) (law 5)")


def export_nfl_predictions(days_ahead: int = 8, out_dir: str = "exports",
                           receipts: dict | None = None,
                           hours_ahead: float | None = None, desk: bool | None = None,
                           out_path: str | None = None, run_started_at: str | None = None) -> str:
    # Export windowing (architect 2026-09-28): the FILE's rows are scoped to
    # kickoffs in [now, now + window]; predictions are generated and stored
    # exactly as before (early-week claims stay for CLV). hours_ahead wins
    # over days_ahead; the CLI defaults to the 36h current slate.
    # U2 "why" fields (2026-09-27): the ratings the model prices from — the
    # same _current_ratings() walk predict-nfl uses (finished NFL games,
    # preseason excluded), taken at export time.
    elo_cfg = NFLEloConfig()
    elo = _current_ratings()
    from src.walters import nfl_rehearsal as reh       # addendum 230 item 1(a) as ruled by 247: the second arm
    gate = reh.read_gate()
    with session_scope() as s:
        now = utc_now_naive()
        hi = now + (timedelta(hours=hours_ahead) if hours_ahead is not None
                    else timedelta(days=days_ahead))
        if receipts is not None:
            receipts["window"] = {"from": now, "to": hi,
                                  "hours": round((hi - now).total_seconds() / 3600, 1)}
        q = (nfl_scoped(select(Prediction, Match)
                        .join(Match, Match.id == Prediction.match_id))
             .where(Match.status == MatchStatus.SCHEDULED,
                    Match.utc_date >= now,
                    Match.utc_date <= hi)
             .order_by(Match.utc_date))
        rows = []
        for pred, m in s.execute(q).all():
            # market block from stored book odds (1X2)
            odds_rows = list(s.execute(select(Odds).where(
                Odds.match_id == m.id, Odds.market == "1X2")).scalars())
            market = None
            from src.walters.close import book_capture_fields, close_1x2, outcomes_for, priced
            _cl = close_1x2(odds_rows, m.utc_date, outcomes_for(m.sport)) if odds_rows else None   # #167 + #207
            if priced(_cl):
                market = {
                    "bookmaker_count": _cl["books"],
                    "fair_prob": {k: round(v, 4) for k, v in _cl["fair"].items()},
                    "fair_source": "1X2",
                    **book_capture_fields(_cl, s),      # F2, F4 (#1102 PR1): the priced block only, never the fallback
                }
            elif _fb_live():
                # Spread->win-prob fallback (2026-09-26): no 1X2 consensus but
                # SPREADS present -> labelled spread-derived fair (reference
                # only). NOT fed to market_divergence_pp / quarantine below:
                # that contract rule was earned on the 1X2 consensus.
                from src.walters import spread_fallback as _fb
                sp_rows = list(s.execute(select(Odds).where(
                    Odds.match_id == m.id,
                    Odds.market == _fb.SPREAD_MARKET)).scalars())
                if sp_rows:
                    sp = _fb.latest_pre_kickoff(sp_rows, m.utc_date,
                                                _fb.SPREAD_MARKET, with_line=True)
                    market = _fb.derive_spread_market(
                        sp.values(), m.competition.code if m.competition else "NFL")
            # QB status front and center: injuries for both teams
            inj = {}
            for side, tid in (("home", m.home_team_id), ("away", m.away_team_id)):
                team_inj = list(s.execute(select(Injury).where(
                    Injury.team_id == tid)).scalars())
                qb = [i.player_name for i in team_inj if is_qb(i.player_position)]
                stamp = max((i.refreshed_at for i in team_inj), default=None)
                # positions_unresolved (additive, QB audit 2026-09-29): injured
                # players whose position never resolved — qb_listed cannot see
                # them, so an empty qb_listed beside these is NOT "no QB out".
                inj[side] = {"count": len(team_inj), "qb_listed": qb,
                             "positions_unresolved": [i.player_name for i in team_inj
                                                      if not i.player_position],
                             "synced_at": stamp.isoformat() if stamp else None}
            p_home = pred.home_win_prob
            _fair = ((market or {}).get("fair_prob") or {}
                     if (market or {}).get("fair_source") == "1X2" else {})
            divergence_pp = (round((p_home - _fair["HOME"]) * 100, 1)
                             if _fair.get("HOME") is not None else None)
            # Venue lie detector (2026-09-26): book fair vs Kalshi two-sided.
            # DISPLAY/WARNING ONLY — quarantine below still keys on the book
            # divergence exactly as ratified.
            from src.walters.venue import (KALSHI_EXEC_NULL, ONE_CAPTURE_RULE, kalshi_exec, kalshi_home_prob,
                                           kalshi_legs, kalshi_legs_captured_at, latest_kalshi_by_selection,
                                           venue_gap)
            _ksnaps = list(s.execute(select(OddsSnapshot).where(
                OddsSnapshot.match_id == m.id,
                OddsSnapshot.source == "kalshi")).scalars())
            # addendum 37 item 3: legs of two events are never a pair; nothing is computed from them
            from src.walters.kalshi_legs import guard_snaps, status_block
            _ksnaps, _kmm = guard_snaps(_ksnaps, s)
            kal = kalshi_home_prob(_ksnaps, m.utc_date)
            _klatest = latest_kalshi_by_selection(_ksnaps, m.utc_date)   # one map for kalshi_legs and F3
            gap_pp, venue_flag = venue_gap(_fair.get("HOME"),
                                           kal["home"] if kal else None)
            from src.walters.line_move import line_move_for_match
            lm = line_move_for_match(s, m, now)
            rows.append({
                "_computed_at": pred.computed_at,   # drift receipt only; popped
                "match_id": m.id,
                "utc_date": m.utc_date.isoformat(),
                "week": m.matchday,
                "stage": m.stage,
                "home_team": m.home_team.name,
                "away_team": m.away_team.name,
                "prediction": {
                    "model_version": pred.model_version,
                    "home_win_prob": p_home,
                    "away_win_prob": pred.away_win_prob,
                    "top_pick": "home_win" if p_home >= 0.5 else "away_win",
                    "tier": _tier(p_home),
                },
                "market": market,
                "market_divergence_pp": divergence_pp,
                "quarantine": (divergence_pp is not None and abs(divergence_pp) >= 15.0),
                # U2 "why" fields (additive, display only): elo_gap is the raw
                # rating difference; home_adv_applied is the Elo bonus the
                # home side gets inside the expectation (fixed config).
                "elo_home": round(elo.ratings.get(m.home_team_id, elo_cfg.default_rating), 1),
                "elo_away": round(elo.ratings.get(m.away_team_id, elo_cfg.default_rating), 1),
                "elo_gap": round(elo.ratings.get(m.home_team_id, elo_cfg.default_rating)
                                 - elo.ratings.get(m.away_team_id, elo_cfg.default_rating), 1),
                "home_adv_applied": elo_cfg.home_advantage,
                **{f"rest_days_{k}": v for k, v in _rest_days(s, m).items()},
                "kalshi_prob": round(kal["home"], 4) if kal else None,
                "kalshi_captured_at": (kal["captured_at"].isoformat()
                                       if kal and kal["captured_at"] else None),
                "venue_gap_pp": gap_pp,
                "venue_flag": venue_flag,
                # LINE-MOVE ALARM (additive, ruling 2026-09-29): inside T-3h,
                # >= 6pp on book or Kalshi -> "late-news?" (null otherwise)
                "line_move": lm,
                "late_news_flag": lm["flag"] if lm else None,
                # K-track (K1, additive): home-side Kalshi quotes + fee-adjusted
                # executable cost; only where Kalshi is two-sided.
                # #93 ruling (2026-09-30): taker AND maker costs, per the series' M.
                # #89: NFL is two-way, so the away pick's cost is the NO side.
                **(kalshi_exec(kal["home_bid"], kal["home_ask"],
                               m.competition.code if m.competition else None,
                               two_way=True) if kal else
                   dict(KALSHI_EXEC_NULL)),
                # ORDER LINE (ARCHITECT 2026-10-04, additive): each leg's ticker + quotes
                "kalshi_legs": kalshi_legs(_klatest),
                "kalshi_legs_captured_at": kalshi_legs_captured_at(_klatest),   # F3 (#1102 PR1): null with kalshi_legs
                # 736 item 4(e)1: the legs the board's capture lacks, written only where it lacks one (the
                # predictions export's form, missing_legs): a board of one capture, and every row with the rule
                # off, is today's row key for key
                **({"kalshi_missing_legs": sorted({"HOME", "AWAY"} - set(_klatest))}
                   if ONE_CAPTURE_RULE["on"] and _klatest and not {"HOME", "AWAY"} <= set(_klatest) else {}),
                "input_quality": {
                    "book_odds": (market or {}).get("bookmaker_count", 0),
                    "injuries": inj,
                    **({"kalshi": "mismatched"} if _kmm else {}),
                },
                **({"kalshi": status_block(_kmm)} if _kmm else {}),
            })
            # THE REHEARSAL ARM (247 items 2(2), 3): the rehearsal_* keys, absent unless the gate covers the game's
            # kickoff; outside `prediction` and under no name the Desk reads (desk_policy.normalize)
            _arm = reh.export_fields(gate, pred, m.utc_date)
            if _arm is not None:
                rows[-1].update(_arm)
        # U2 drift receipt (architect 2026-09-27): games that finished after
        # the earliest exported prediction was written.
        if receipts is not None:
            written = [r.get("_computed_at") for r in rows if r.get("_computed_at")]
            drift = elo_drift_games(s, min(written) if written else None)
            receipts["elo_drift_games"] = [f"{m.away_team.name} @ {m.home_team.name}"
                                           for m in drift]
    for r in rows:
        r.pop("_computed_at", None)
    if out_path:              # addendum 40 item 2: a closing run names its own file, outside exports/
        refuse_out_path(out_path)
        os.makedirs(os.path.dirname(out_path) or ".", exist_ok=True)
        path = out_path
    else:
        os.makedirs(out_dir, exist_ok=True)
        path = os.path.join(out_dir,
                            f"nfl_predictions_{utc_now_naive().strftime('%Y-%m-%d')}.json")
    payload = {
        "exported_at": utc_now_naive().isoformat() + "Z",
        **({"run_started_at": run_started_at} if run_started_at is not None else {}),   # F1 (#1102 PR1)
        "git_sha": _git_sha(),
        "sport": "nfl",
        "model_version": MODEL_VERSION,
        "contains_predictions": True,
        "rehearsal": False,
        "live_since": f"{NFL_LIVE_SINCE:%Y-%m-%d} (Week 3; ratified after two graded weeks)",
        # "certification" and the note's lead: typed, never a registry read (addendum 483 item 5(c), at CERTIFICATION)
        "certification": CERTIFICATION,                                    # addendum 214 item 4(a): additive
        "note": ("UNCERTIFIED (addendum 214): v1 Elo, a shadow; the Desk calls every row PASS, market-only "
                 "until the confirmation read. CONTRACT RULE: rows whose "  # addendum 208: the clause, verbatim
                 "market_divergence_pp has an absolute value of 15 or more carry quarantine=true — "
                 "consumer treats them as watch-flagged, never straight "
                 "plays (rule earned 1-5 across Weeks 1-2). "
                 + QUARANTINE_ROUNDING_NOTE + " "
                 "venue_flag 'STALE-BOOK?' (|book fair - kalshi_prob| >= 8pp) "
                 "is a WARNING ONLY: it marks rows whose book reference — and "
                 "so their divergence/quarantine/edge — should be distrusted; "
                 "it does not change quarantine."),
        "count": len(rows),
        "predictions": rows,
    }
    from src.walters.desk_policy import maybe_annotate     # F1: the Desk per row (opt-in)
    payload = maybe_annotate(payload, desk)   # off: unchanged
    with open(path, "w") as f:
        json.dump(payload, f, indent=2)
    return path


# The Desk's NFL floor (desk_policy.POLICY["NFL"]["eMin"]), kept here as a second constant; no test ties the two.
# The grader's value-shadow cohort uses the same number, at the ANCHOR; it is not the Desk's desk.value_shadow,
# decided at the page (ARCHITECT 2026-12-14, addendum 711 item 5(b); #1268).
VALUE_FLOOR_PP = 4.0


def _book_anchor(s, m):
    """The value-side ANCHOR (architect 2026-09-29): the earliest pre-kickoff
    de-vigged 1X2 BOOK consensus snapshot (never Kalshi) — the claim-time
    analog, since a position is claimed at its first capture. Home prob
    normalized over that capture's selections, or None when the game has no
    book snapshot (games before sync-odds-football appended them). None is
    honest: the value side is then unknown, never guessed from the close.
    Returns (home_prob, captured_at) — the timestamp is recorded on every
    grade (ruling 2026-09-29) so "anchor == market at claim time" is
    visible, not asserted — or (None, None)."""
    snaps = list(s.execute(select(OddsSnapshot).where(
        OddsSnapshot.match_id == m.id, OddsSnapshot.market == "1X2",
        OddsSnapshot.source != "kalshi", OddsSnapshot.captured_at <= m.utc_date)
        .order_by(OddsSnapshot.captured_at)).scalars())
    if not snaps:
        return None, None
    at = snaps[0].captured_at
    first = [x for x in snaps if x.captured_at == at]
    tot = sum(x.devig_prob for x in first) or 0.0
    home = next((x.devig_prob for x in first if x.selection == "HOME"), None)
    return (home / tot, at) if home is not None and tot > 0 else (None, None)


def _anchor_source_time(s, m, at):
    """SOURCE TIME (ARCHITECT 2026-10-09, addendum 32 item 4) of the anchor
    capture: the provider's own update time of the book snapshots stamped `at`
    (the rows _book_anchor reads), the oldest where they differ; None = unknown."""
    if at is None:
        return None
    from src.db.database import attach_source_times
    from src.timeutil import oldest_source_time
    return oldest_source_time(attach_source_times(s, s.execute(select(OddsSnapshot).where(
        OddsSnapshot.match_id == m.id, OddsSnapshot.market == "1X2",
        OddsSnapshot.source != "kalshi", OddsSnapshot.captured_at == at)).scalars()))


def value_grade_for(s, m, pred, close_home) -> dict | None:
    """value_side_grade plus the anchor's provenance (ruling 2026-09-29 on
    #63 (b)): anchor_at, the prediction's computed_at, and whether the
    anchor preceded it (sync precedes predict in every chain, so it should)."""
    anchor_home, anchor_at = _book_anchor(s, m)
    vg = value_side_grade(pred.home_win_prob, anchor_home, close_home)
    if vg is not None:
        vg["anchor_at"] = anchor_at
        vg["anchor_source_updated_at"] = _anchor_source_time(s, m, anchor_at)
        vg["prediction_at"] = pred.computed_at
        vg["anchor_before_prediction"] = (anchor_at <= pred.computed_at
                                          if anchor_at and pred.computed_at else None)
    return vg


def _hm(dt) -> str:
    return dt.strftime("%m-%d %H:%MZ") if dt else "—"


def value_side_grade(p_home: float, anchor_home: float | None, close_home: float | None) -> dict | None:
    """value_side_clv = model p − close p on the VALUE side: the side where
    model − market was positive at the anchor. Beside pick-vs-close (the
    model's top pick vs the close), never replacing it. shadow = the value
    side is not the top pick and cleared the floor at the anchor: THE
    GRADER'S value-shadow cohort, not the Desk's desk.value_shadow, which
    is decided at the page (ARCHITECT 2026-12-14, addendum 711 item 5(b);
    #1268). None without an anchor, without a priced close, or when the
    anchor edge is exactly zero."""
    if anchor_home is None or close_home is None:
        return None
    edge_home = p_home - anchor_home
    if edge_home == 0:
        return None
    v_home = edge_home > 0
    side_p = p_home if v_home else 1 - p_home
    side_close = close_home if v_home else 1 - close_home
    return {"side": "HOME" if v_home else "AWAY",
            "edge_at_anchor_pp": round(abs(edge_home) * 100, 1),
            "value_side_clv": side_p - side_close,
            "shadow": (v_home != (p_home >= 0.5)) and abs(edge_home) * 100 >= VALUE_FLOOR_PP}


def grade_nfl(days_back: int | None = None, progress=None, exports_dir: str = "exports",
              readonly: bool = False) -> dict:
    """
    NFL grading (2026-09-14, built for Week 1's first read): joins
    predictions vs finished games and the latest banked book consensus.
    READ-ONLY — prints the table; outcome persistence arrives with the
    full evaluate integration if the rehearsal is earned.

    ONE RECORD DEFINITION (ARCHITECT 2026-10-06): nfl-grade, the RESULTS.md
    NFL section and the season-to-date results file state the record the same
    way — live_since onward, a tie is a PUSH outside the hit denominator, and
    pre-live rows sit under their own heading, never pooled. Log-loss keeps
    the frozen gate's convention (tie = home loss). The default (`days_back=None`)
    reads the season to date (the latest season holding a finished predicted
    game); `days_back=N` is the rolling read (`nfl-grade --days N`).

    VOID: RE-DATED (ARCHITECT 2026-10-17, addendum 106 item 4): a game void by
    its closing rows in `exports_dir` (redated.void_label) leaves every tally
    and is named on its own line, as the results file labels it.

    `readonly=True` (#706; results-tally's NFL section) reads through
    database.readonly_scope (mode=ro) instead of session_scope.
    """
    from datetime import datetime, timedelta
    import math

    from sqlalchemy import select

    from src.db.database import session_scope
    from src.db.schema import Match, MatchStatus, Odds, Prediction, Sport
    from src.walters.redated import closing_starts, void_counts, void_label
    from src.walters.value import MarketSnapshot

    def report(msg):
        if progress:
            progress(msg)

    def tally():
        return {"games": 0, "decided": 0, "hits": 0, "pushes": 0}

    from src.db.database import readonly_scope
    with (readonly_scope() if readonly else session_scope()) as s:
        now = utc_now_naive()
        finished = (nfl_scoped(select(Prediction, Match)
                               .join(Match, Match.id == Prediction.match_id))
                    .where(Match.status == MatchStatus.FINISHED))
        # both scores required to grade (the #289 rule): an unscored FINISHED row
        # would raise on `home_score > away_score`.
        base = finished.where(Match.home_score.is_not(None), Match.away_score.is_not(None))
        if days_back is not None:
            q = base.where(Match.utc_date >= now - timedelta(days=days_back))
        else:
            seasons = sorted({str(m.season) for _, m in s.execute(finished).all() if m.season is not None})
            season = max(seasons, key=lambda v: (len(v), v)) if seasons else None
            q = base.where(Match.season == season) if season is not None else base
        q = q.order_by(Match.utc_date)
        live, pre = tally(), tally()
        ll = 0.0
        clvs = []
        close_ages = []
        vclvs, vshadow = [], []
        anchor_after = 0
        pre_lines = []
        live_pairs, pre_pairs = [], []        # addendum 63 item 3: decided games with a close
        kalshi_fed = {"live": 0, "pre": 0}    # of those, the closes a Kalshi mid priced (addendum 137 item 4)
        closing, redated = closing_starts(exports_dir)["rows"], []
        for pred, m in s.execute(q).all():
            lab = void_label(closing.get(m.id), m.utc_date)
            if lab:                               # addendum 106 item 4: out of every tally, named below
                redated.append(f"match {m.id} {m.away_team.name} @ {m.home_team.name}: {lab}")
                continue
            y = 1 if m.home_score > m.away_score else 0   # the frozen gate's convention (tie = home loss)
            tie = m.home_score == m.away_score
            p = pred.home_win_prob
            pick_home = p >= 0.5
            hit = None if tie else ((pick_home and y == 1) or (not pick_home and y == 0))
            is_pre = _is_pre_live(m)
            t = pre if is_pre else live
            t["games"] += 1
            if tie:
                t["pushes"] += 1
            else:
                t["decided"] += 1
                t["hits"] += hit
            mark = "PUSH" if tie else ("HIT " if hit else "miss")
            odds_rows = list(s.execute(select(Odds).where(
                Odds.match_id == m.id, Odds.market == "1X2")).scalars())
            from src.walters.close import (KALSHI_SOURCES, close_1x2, minutes_before_start, outcomes_for, priced,
                                           stale_book_close)
            _cl = close_1x2(odds_rows, m.utc_date, outcomes_for(m.sport))   # #167 + #207 contract
            # ARCHITECT 2026-10-19, addendum 137 item 4: a book quote stamped more than 24 h before kickoff grades
            # against the Kalshi two-sided mid of the same session (or is unpriced); the results file reads the same
            _cl = stale_book_close(s, m, _cl)
            if not tie and priced(_cl):
                # addendum 63 item 3: the outcome's probability by the model and by the close, as the results
                # file's rows carry them (graded_block's four-place fair), so the grade and the file read alike
                side = "HOME" if y == 1 else "AWAY"
                (pre_pairs if is_pre else live_pairs).append((p if y == 1 else 1 - p, round(_cl["fair"][side], 4)))
                if _cl.get("source") in KALSHI_SOURCES:   # the record's kalshi_only_closes, as the file counts it
                    kalshi_fed["pre" if is_pre else "live"] += 1
            if is_pre:
                pre_lines.append(f"  {m.away_team.name[:14]:14} @ {m.home_team.name[:15]:15} "
                                 f"{m.away_score:>2}-{m.home_score:<2} model_H={p:.3f} {mark}")
                continue
            ll += -(y * math.log(max(p, 1e-12))
                    + (1 - y) * math.log(max(1 - p, 1e-12)))
            close_h = None
            if priced(_cl):
                close_h = _cl["fair"].get("HOME", 0)
                # #382: the results row's close_minutes_before_start (close_block, the same close)
                close_ages.append(minutes_before_start(_cl["captured_at"], m.utc_date))
            clv = None
            if close_h is not None:
                pick_p = p if pick_home else 1 - p
                close_p = close_h if pick_home else 1 - close_h
                clv = (pick_p - close_p)
                clvs.append(clv)
            vg = value_grade_for(s, m, pred, close_h)
            if vg:
                anchor_after += vg["anchor_before_prediction"] is False
                vclvs.append(vg["value_side_clv"])
                if vg["shadow"]:
                    vshadow.append(vg["value_side_clv"])
            report(f"  {m.away_team.name[:14]:14} @ {m.home_team.name[:15]:15} "
                   f"{m.away_score:>2}-{m.home_score:<2} model_H={p:.3f} "
                   f"close_H={'%.3f' % close_h if close_h is not None else '  — '} "
                   f"{mark} "
                   f"div={'%+.1fpp' % (clv*100) if clv is not None else '—'} "
                   f"value={(vg['side'] + ' %+.1fpp' % (vg['value_side_clv'] * 100) + (' [shadow]' if vg['shadow'] else '')) if vg else '— (no anchor)'}"
                   + (f" anchor={_hm(vg['anchor_at'])} pred={_hm(vg['prediction_at'])}"
                      + (" ⚠ ANCHOR AFTER PREDICTION" if vg["anchor_before_prediction"] is False else "")
                      if vg else ""))
        if live["games"] == 0 and pre["games"] == 0:
            if redated:                           # addendum 106 item 4: every game re-dated, still named and counted
                report(f"  ── void: {void_counts(redated)} (out of every line here)")
                for x in redated:
                    report(f"     {x}")
            return {"ok": False, "reason": "no finished NFL games with predictions in window",
                    "redated": len(redated), "redated_rows": redated}
        n = live["games"]
        from src.walters.close import close_age_summary
        from src.walters.vs_close import block, line
        vs_live, vs_pre = block(live_pairs), block(pre_pairs)
        # every NFL results row carries close_reference (graded_block), so the file's blocks always count the closes
        # a Kalshi mid priced (vs_close.block_from_rows); the grade's say the same
        vs_live["kalshi_only_closes"], vs_pre["kalshi_only_closes"] = kalshi_fed["live"], kalshi_fed["pre"]
        summary = {"ok": True, "live_since": f"{NFL_LIVE_SINCE:%Y-%m-%d}",
                   **live,
                   # ARCHITECT 2026-10-13 (addendum 63 item 3): the record against the close, beside the win rate
                   "vs_close": vs_live,
                   "logloss": round(ll / n, 4) if n else None,
                   "mean_clv_pp": round(sum(clvs) / len(clvs) * 100, 2) if clvs else None,
                   # value side (architect 2026-09-29) — beside, never replacing, pick-vs-close
                   "value_side_n": len(vclvs),
                   "mean_value_side_clv_pp": round(sum(vclvs) / len(vclvs) * 100, 2) if vclvs else None,
                   "value_shadow_n": len(vshadow),
                   "mean_value_shadow_clv_pp": round(sum(vshadow) / len(vshadow) * 100, 2) if vshadow else None,
                   "value_anchor_after_prediction_n": anchor_after,
                   # #382: the close's capture age over the live rows (our capture, not the quote, #348)
                   "close_minutes_before_start": close_age_summary(close_ages),
                   "redated": len(redated), "redated_rows": redated,
                   "pre_live": {**pre, "vs_close": vs_pre}}
        report(f"  ── sides {live['hits']}/{live['decided']} decided"
               + (f" (+{live['pushes']} push)" if live["pushes"] else "")
               + f" · log-loss {summary['logloss']} · "
               f"mean model-close divergence {summary['mean_clv_pp']}pp (n={len(clvs)} priced)")
        report(f"  ── {line(vs_live)}")
        report(f"  ── value side vs close {summary['mean_value_side_clv_pp']}pp "
               f"(n={len(vclvs)} anchored; {n - len(vclvs)} unanchored — no pre-kickoff book snapshot) · "
               f"value-shadow cohort {summary['mean_value_shadow_clv_pp']}pp (n={len(vshadow)}) · "
               f"anchor after prediction: {anchor_after}/{len(vclvs)}")
        report(f"  ── void: {void_counts(redated)} (out of every line here)")     # addendum 109 item 2 Q2
        for x in redated:
            report(f"     {x}")
        if pre["games"]:
            report(f"  ── pre-live (before {NFL_LIVE_SINCE:%Y-%m-%d}; never pooled): "
                   f"{pre['hits']}/{pre['decided']} decided"
                   + (f" (+{pre['pushes']} push)" if pre["pushes"] else ""))
            report(f"  ── pre-live {line(vs_pre)}")
            for line in pre_lines:
                report(line)
        return summary


# nfl_elo_v1 went LIVE at Week 3 (2026-09-22). ARCHITECT 2026-10-05: the season
# record starts here; earlier rows (preseason, rehearsal Weeks 1-2) are listed
# under "pre_live" and never pooled into it.
NFL_LIVE_SINCE = datetime(2026, 9, 22)


def _is_pre_live(m) -> bool:
    return (m.utc_date is not None and m.utc_date < NFL_LIVE_SINCE) or "pre" in (m.stage or "").lower()


def _season_record(rows: list) -> dict:
    """Hits over DECIDED games. A tie is a PUSH (ARCHITECT 2026-10-05): neither
    hit nor miss, out of the hit denominator, counted separately.

    Every block that holds a win rate (the season and each week) carries its
    line against the close, over its decided games with a close (ARCHITECT
    2026-10-13, addendum 63 item 3: "A win rate is never printed without it")."""
    from src.walters.vs_close import block_from_rows
    by_week: dict = {}
    rows_by_week: dict = {}
    for r in rows:
        w = by_week.setdefault(str(r["week"]), {"games": 0, "decided": 0, "hits": 0, "pushes": 0})
        rows_by_week.setdefault(str(r["week"]), []).append(r)
        w["games"] += 1
        if r["graded"].get("push"):
            w["pushes"] += 1
            continue
        w["decided"] += 1
        w["hits"] += 1 if r["graded"]["top_pick_hit"] else 0
    tot = {k: sum(w[k] for w in by_week.values()) for k in ("games", "decided", "hits", "pushes")}
    for k, w in by_week.items():
        w["vs_close"] = block_from_rows(rows_by_week[k])
    return {**tot, "vs_close": block_from_rows(rows),
            "by_week": dict(sorted(by_week.items(), key=lambda kv: (len(kv[0]), kv[0])))}


def export_nfl_results(days_back: int | None = None, out_dir: str = "exports") -> str:
    """Graded NFL results file for the consumer rhythm (2026-09-15).

    WINDOW (ARCHITECT 2026-10-05): the file was a ROLLING 8 days, so a game aged
    out of it — match 15073 (GB–ATL, Week 3 TNF, kickoff 2026-09-25 00:15Z) was
    in the 10-02 file and gone from the 10-05 one (its cutoff ~09-27), and a
    lifetime record summed from the files could not reconcile. Default now:
    SEASON TO DATE — every finished, predicted NFL game of the latest season
    holding a finished game — with the window and the season record in the
    file. `days_back` keeps the old rolling window when asked for.

    VOID: RE-DATED (ARCHITECT 2026-10-17, addendum 106 item 4): a row whose
    match is void by its closing rows in `out_dir` keeps its fields, gains
    "redated" (the label) and leaves both records (season and pre-live).

    THE GRADED EXPORT (#755, addendum 196 item 4(i)): every row (live and
    pre-live) gains "graded_export" ({kind, file, run_id, exported_at}: the
    closing file's row over the slate file's, src/walters/graded_export.py);
    the file's "graded_exports" counts them. The grade is the database's."""
    import json as _json
    import math
    import os as _os
    from datetime import datetime, timedelta

    from sqlalchemy import select

    from src.db.database import session_scope
    from src.db.schema import Match, MatchStatus, Odds, Prediction, Sport
    from src.walters.value import MarketSnapshot

    rows = []
    from src.walters import nfl_rehearsal as reh       # addendum 230 item 1(a) as ruled by 247: the grader's second arm
    host_why = reh.host_reason()                       # host-only; every STORED arm is read (247 item 2(4))
    with session_scope() as s:
        now = utc_now_naive()
        finished = (nfl_scoped(select(Prediction, Match)
                               .join(Match, Match.id == Prediction.match_id))
                    .where(Match.status == MatchStatus.FINISHED))
        # both scores required to GRADE (Codex on #278): a FINISHED row whose scores
        # have not arrived made `home_score > away_score` raise and aborted the whole
        # export. The SEASON is chosen from every finished predicted game first (Codex
        # on #289): filtering scores before that let an unscored opener fall back to
        # republishing the previous season.
        base = finished.where(Match.home_score.is_not(None), Match.away_score.is_not(None))
        if days_back is not None:
            q = base.where(Match.utc_date >= now - timedelta(days=days_back)).order_by(Match.utc_date)
            window = {"kind": "rolling", "days": days_back,
                      "from": (now - timedelta(days=days_back)).isoformat() + "Z"}
        else:
            seasons = sorted({str(m.season) for _, m in s.execute(finished).all() if m.season is not None})
            season = max(seasons, key=lambda v: (len(v), v)) if seasons else None
            q = (base.where(Match.season == season) if season is not None else base).order_by(Match.utc_date)
            window = {"kind": "season_to_date", "season": season}
        for pred, m in s.execute(q).all():
            y = 1 if m.home_score > m.away_score else 0   # the frozen gate's convention (tie = home loss)
            tie = m.home_score == m.away_score
            p = pred.home_win_prob
            pick_home = p >= 0.5
            close_h = None
            odds_rows = list(s.execute(select(Odds).where(
                Odds.match_id == m.id, Odds.market == "1X2")).scalars())
            from src.walters.close import close_1x2, graded_block, outcomes_for, priced, stale_book_close
            _cl = close_1x2(odds_rows, m.utc_date, outcomes_for(m.sport))   # #167 + #207 contract
            _cl = stale_book_close(s, m, _cl)      # addendum 137 item 4 (grade_nfl reads the same close)
            if priced(_cl):
                close_h = _cl["fair"].get("HOME", 0)
            clv = None
            if close_h is not None:
                clv = (p if pick_home else 1 - p) - (close_h if pick_home else 1 - close_h)
            vg = value_grade_for(s, m, pred, close_h)
            rows.append({
                "_pre_live": _is_pre_live(m),
                "match_id": m.id, "utc_date": m.utc_date.isoformat(),
                "week": m.matchday,
                "home_team": m.home_team.name, "away_team": m.away_team.name,
                "predicted": {"model_version": pred.model_version,
                              "top_pick": "home_win" if pick_home else "away_win",
                              "top_pick_prob": round(p if pick_home else 1 - p, 4),
                              "home_win_prob": p},
                "actual": {"home_score": m.home_score, "away_score": m.away_score,
                           "result": "T" if tie else ("H" if y else "A")},
                "graded": {"top_pick_hit": None if tie else ((pick_home and y == 1) or (not pick_home and y == 0)),
                           "push": tie,
                           # log loss keeps the gate's tie convention (ARCHITECT 2026-10-05: untouched)
                           "log_loss": round(-(y * math.log(max(p, 1e-12))
                                               + (1 - y) * math.log(max(1 - p, 1e-12))), 4),
                           "close_home_prob": round(close_h, 4) if close_h is not None else None,
                           # P0-3 (#208): q_close per side for entry-price CLV on ledger positions; the close's
                           # reference and its book stamp's age (addendum 137 item 4: "the row says so")
                           **graded_block(_cl, m.utc_date),
                           # ARCHITECT 2026-10-19 (addendum 137 item 3, #612): model p minus close fair on the pick
                           # (p >= 0.5 picks HOME), a fraction (0.0453 = +4.53pp), on the row's close above (the book,
                           # or the session's Kalshi mid by the stale-book rule); NOT a closing-line value (close
                           # minus entry is the Cockpit P&L's, on fills). Its alias `clv` (ruled to go in the release
                           # after v1.5.0; shipped through v1.6.2) is removed (#621)
                           "model_close_divergence": round(clv, 4) if clv is not None else None,
                           # value side (additive, rulings 2026-09-29): null with no anchor, no priced close, or an
                           # anchor edge of exactly zero (value_side_grade; addendum 711 item 5(d)(ii))
                           "value_side": vg["side"] if vg else None,
                           "value_side_clv": round(vg["value_side_clv"], 4) if vg else None,
                           "value_shadow": vg["shadow"] if vg else None,
                           "value_anchor_at": (vg["anchor_at"].isoformat()
                                               if vg and vg["anchor_at"] else None),
                           # SOURCE TIME (addendum 32 item 4): the anchor capture's provider time
                           "value_anchor_source_updated_at": (vg["anchor_source_updated_at"].isoformat()
                                                              if vg and vg["anchor_source_updated_at"] else None),
                           "value_prediction_at": (vg["prediction_at"].isoformat()
                                                   if vg and vg["prediction_at"] else None)},
            })
            _arm = reh.result_arm(pred, m.home_score, m.away_score, host_why)   # absent unless an arm is stored
            if _arm is not None:
                rows[-1][reh.RESULT_KEY] = _arm
    _os.makedirs(out_dir, exist_ok=True)
    path = _os.path.join(out_dir, f"nfl_NFL_results_{utc_now_naive().strftime('%Y-%m-%d')}.json")
    flags = [r.pop("_pre_live") for r in rows]
    from src.walters.redated import label_rows
    label_rows(rows, out_dir, "utc_date")
    # #755 (addendum 196 item 4(i); addendum 200 item 2): each row names the export it stands behind, the closing row
    # over the slate row (#632's rule), its run_id and exported_at; read-side naming only (graded_export's docstring)
    from src.walters.graded_export import name_rows
    named = name_rows(rows, out_dir, "nfl", "utc_date")
    live = [r for r, f in zip(rows, flags) if not f]
    pre = [r for r, f in zip(rows, flags) if f]

    def _rec(rs):                                 # addendum 106 item 4: a re-dated row leaves every tally
        return {**_season_record([r for r in rs if not r.get("redated")]),
                "redated": sum(1 for r in rs if r.get("redated"))}
    record = {"live_since": f"{NFL_LIVE_SINCE:%Y-%m-%d}", **_rec(live)}
    # 247 items 2(4)-(5): both arms' log-loss, Brier, W-L-P and vs-close, in total and per game week, over the season
    # record's own rows that carry a stored arm; absent when none does (a dormant file is as before)
    _both = reh.record_block([r for r in live if not r.get("redated")], [r for r in live if r.get("redated")])
    if _both is not None:
        record[reh.RECORD_KEY] = _both
    pre_live = {"note": "preseason + pre-live rows (before Week 3); never pooled into the season record",
                "count": len(pre), "record": _rec(pre), "results": pre}
    # THE GRADED RECORD'S LABEL (ARCHITECT 2026-11-23 18:36 ET, addendum 483 item 5(a)): ONE top-level field, a header
    # and not per game, read from the registry now (certification_header: family NFL, keyed on the constant
    # MODEL_VERSION as closing.nfl_certification keys it), with since when from the entry's own certification text, so
    # a game called while v1 stood certified is not relabelled. Never raises: a failed read is "unread" (law 4).
    from src.walters import registry as _registry
    certification = _registry.certification_header("NFL", MODEL_VERSION)
    with open(path, "w") as f:
        _json.dump({"exported_at": utc_now_naive().isoformat() + "Z",
                    "git_sha": _git_sha(),
                    "sport": "nfl",
                    "model_certification": certification,      # addendum 483 item 5(a): the one top-level field
                    "note": "record is variance, not signal — for the consumer to grade against",
                    "window": window, "record": record,
                    "count": len(live), "results": live, "pre_live": pre_live,
                    "graded_exports": named}, f, indent=2)   # #755: rows (live and pre-live) by the export they name
    return path
