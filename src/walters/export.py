"""
Prediction export — bulk dump of model predictions with surrounding context
for validation / review.

The full-fidelity output is JSON: every field surfaced including nested
factor breakdown and per-selection edge math. A CSV variant flattens the
headline columns for spreadsheet scanning.

Designed to answer the question "what did the model think on day X, and
why" without needing to click through 30 match-detail pages.
"""
from __future__ import annotations

import csv
import json
import logging
from dataclasses import dataclass
from datetime import datetime, timedelta
from io import StringIO
from pathlib import Path
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import selectinload

from src.db.database import session_scope
from src.db.schema import (
    Competition, Injury, Match, MatchParticipant, MatchStatus, Odds,
    OddsSnapshot, PitcherSeasonStats, Prediction, PredictionOutcome, Sport, Team,
)
from src.web.preview import compute_team_form
from src.walters.value import MarketSnapshot
from src.walters.provenance import git_sha as _git_sha
from src.timeutil import utc_now_naive

log = logging.getLogger(__name__)


# ----------------------------------------------------------------------
# Public API
# ----------------------------------------------------------------------

# Season-keyed promoted-club registry (2026-08-27, user decision: cohort
# flag persists ALL season). Keyed "COMP:SEASON" so it EXPIRES AUTOMATICALLY
# when the season string rolls over — the removal mechanism is the calendar.
# Maintenance: each August, add the new season's promoted set here.
# PL 2026/27 holds the three clubs promoted into it (ARCHITECT 2026-12-23, addendum 758 item 3(d): the field means
# what its name says, promoted into this competition for this season). Typed with two on 2026-08-27, it came up one
# club short until 758 item 3(f).
PROMOTED_THIS_SEASON: dict[str, set[str]] = {
    "PL:2026/27": {"Coventry", "Hull City", "Ipswich"},
}


def export_predictions(
    *,
    sport: Sport,
    start_date: datetime,
    end_date: datetime,
    competition_code: str | None = None,
    statuses: list[MatchStatus] | None = None,
    output_format: str = "json",
    desk: bool | None = None,
    run_started_at: str | None = None,
) -> str:
    """
    Build a structured export of predictions in a date range.

    Args:
        sport:            Sport.SOCCER or Sport.MLB
        start_date:       inclusive UTC datetime lower bound
        end_date:         exclusive UTC datetime upper bound
        competition_code: optional filter (e.g. "PL", "MLB")
        statuses:         optional list of statuses to include (default: any)
        output_format:    "json" or "csv"
        run_started_at:   #1102 PR1, F1: the slate run's held start, ISO Z with microseconds, written verbatim at the
                          top level; no key without it (the closing's export passes none, 526 Q1). JSON only.

    Returns:
        Serialized string in the requested format.
    """
    rows = _collect_rows(
        sport=sport,
        start_date=start_date,
        end_date=end_date,
        competition_code=competition_code,
        statuses=statuses,
    )
    if output_format == "json":
        doc = {
            "exported_at": utc_now_naive().isoformat() + "Z",
            **({"run_started_at": run_started_at} if run_started_at is not None else {}),   # F1 (#1102 PR1)
            "git_sha": _git_sha(),
            "sport": sport.value,
            "start_date": start_date.isoformat(),
            "end_date": end_date.isoformat(),
            "competition_code": competition_code,
            "count": len(rows),
            "predictions": rows,
        }
        # F1 (#151): the Desk's call per row — OFF unless --desk / SP_DESK_CALLS=1
        from src.walters.desk_policy import desk_enabled, maybe_annotate
        if desk_enabled(desk):                 # off: the file is byte-identical to before F1
            doc = maybe_annotate(json.loads(json.dumps(doc, default=_json_safe)), True)
        return json.dumps(doc, indent=2, default=_json_safe)
    if output_format == "csv":
        return _to_csv(rows, sport)
    raise ValueError(f"Unknown output_format: {output_format!r}")


# ----------------------------------------------------------------------
# Row builder
# ----------------------------------------------------------------------

def _collect_rows(
    *,
    sport: Sport,
    start_date: datetime,
    end_date: datetime,
    competition_code: str | None,
    statuses: list[MatchStatus] | None,
) -> list[dict]:
    """Build one dict per match in the window, with prediction + context."""
    out: list[dict] = []
    with session_scope() as s:
        # Resolve competition if filtered
        comp_id = None
        if competition_code:
            comp = s.execute(
                select(Competition).where(Competition.code == competition_code)
            ).scalar_one_or_none()
            if not comp:
                raise ValueError(f"Competition {competition_code!r} not found")
            comp_id = comp.id

        # Query matches in range
        stmt = (
            select(Match)
            .options(
                selectinload(Match.home_team),
                selectinload(Match.away_team),
                selectinload(Match.competition),
            )
            .where(
                Match.sport == sport,
                Match.utc_date >= start_date,
                Match.utc_date < end_date,
            )
            .order_by(Match.utc_date.asc())
        )
        if comp_id is not None:
            stmt = stmt.where(Match.competition_id == comp_id)
        if statuses is not None:
            stmt = stmt.where(Match.status.in_(statuses))

        matches = list(s.execute(stmt).scalars())

        # Pull all predictions for these matches in one go
        match_ids = [m.id for m in matches]
        if not match_ids:
            return out

        # Latest prediction per match (highest model_version per match)
        preds_by_match: dict[int, Prediction] = {}
        for pred in s.execute(
            select(Prediction)
            .where(Prediction.match_id.in_(match_ids))
            .order_by(Prediction.computed_at.desc())
        ).scalars():
            # #569 (c): a prediction re-pointed from a SCHEDULED copy of a game already played is never the game's
            # prediction in an export (ARCHITECT 2026-10-27 09:05 ET, #704 read: "Push the exports-skip line");
            # evaluate_finished never grades it either (src/ingestion/mlb_twins.py marks it)
            if (pred.factor_breakdown or {}).get("dedupe_569"):
                continue
            if pred.match_id not in preds_by_match:
                preds_by_match[pred.match_id] = pred

        # Outcomes (only finished matches)
        outcomes_by_pred: dict[int, PredictionOutcome] = {}
        for outcome in s.execute(
            select(PredictionOutcome)
            .where(PredictionOutcome.prediction_id.in_(
                [p.id for p in preds_by_match.values()]
            ))
        ).scalars():
            outcomes_by_pred[outcome.prediction_id] = outcome

        # Odds for these matches
        odds_by_match: dict[int, list[Odds]] = {}
        for o in s.execute(
            select(Odds).where(Odds.match_id.in_(match_ids))
        ).scalars():
            odds_by_match.setdefault(o.match_id, []).append(o)

        # Kalshi snapshots (second, independent market source). sync-kalshi
        # writes these to OddsSnapshot(source="kalshi", market="ML") — NOT the
        # Odds table — so they must be loaded explicitly here or the export
        # silently shows bookmakers only. Latest capture per (match, selection):
        # rows are append-only, ordered DESC and first-wins per key.
        # GUARD: captures at/after first pitch are IN-GAME prices (Kalshi
        # markets stay open during play) — excluded here so even historical
        # contamination can't reach the export or downstream reads.
        start_by_id = {m.id: m.utc_date for m in matches}
        kalshi_by_match: dict[int, dict[str, OddsSnapshot]] = {}
        for snap in s.execute(
            select(OddsSnapshot)
            .where(
                OddsSnapshot.match_id.in_(match_ids),
                OddsSnapshot.source == "kalshi",
            )
            .order_by(OddsSnapshot.captured_at.desc())
        ).scalars():
            start = start_by_id.get(snap.match_id)
            if (start is not None and snap.captured_at is not None
                    and snap.captured_at >= start):
                continue  # in-game price, never pre-game truth
            per_match = kalshi_by_match.setdefault(snap.match_id, {})
            if snap.selection not in per_match:
                per_match[snap.selection] = snap
        # ONE CAPTURE (ARCHITECT 2026-12-20, addendum 736 item 4(b)): each game's legs are those of its board's capture,
        # the newest among its legs' latest rows; a leg that capture lacks is absent, never an older capture's row
        from src.walters.venue import one_capture as _one_capture
        kalshi_by_match = {mid: _one_capture(legs) for mid, legs in kalshi_by_match.items()}
        # LEGS OF TWO EVENTS ARE NEVER A PAIR (ARCHITECT 2026-10-10, addendum 37 item 3): a game whose current legs
        # name two events, or whose event's legs sit on another game, is read as mismatched: its legs are dropped
        # here, so nothing is computed from them, and the row names the events.
        from src.walters import kalshi_legs as _kl
        kalshi_mismatch = _kl.mismatched(s, match_ids)
        for _mid in kalshi_mismatch:
            kalshi_by_match.pop(_mid, None)

        # MLB pitcher participants + ERA join
        pitchers_by_match: dict[int, list[MatchParticipant]] = {}
        if sport == Sport.MLB:
            for p in s.execute(
                select(MatchParticipant).where(
                    MatchParticipant.match_id.in_(match_ids),
                    MatchParticipant.role == "starting_pitcher",
                )
            ).scalars():
                pitchers_by_match.setdefault(p.match_id, []).append(p)

            # Pre-fetch all pitcher stats relevant to this slate
            pitcher_source_ids = {
                p.player_source_id for ps in pitchers_by_match.values()
                for p in ps if p.player_source_id
            }
            # Keyed by (source_id, season) and read for the game's season (addendum 162 item 1(b)), with the 2026
            # live path's own filter (era set, innings > 0): the row shows the stats that path read, never another
            # season's, and no stats where it had none. Since the pitcher layer's retirement (ARCHITECT 2026-11-30,
            # addendum 601 item 4(a), (f) A3) the price reads no pitcher: this block is WHAT WAS LISTED, information.
            pitcher_stats_by_source_season: dict[tuple[str, str], PitcherSeasonStats] = {}
            if pitcher_source_ids:
                for ps in s.execute(
                    select(PitcherSeasonStats).where(
                        PitcherSeasonStats.player_source_id.in_(pitcher_source_ids)
                    )
                ).scalars():
                    if ps.era is not None and (ps.innings_pitched or 0) > 0:      # the model's own filter
                        pitcher_stats_by_source_season[(ps.player_source_id, ps.season)] = ps
        else:
            pitcher_stats_by_source_season = {}

        # Soccer injuries by team (current snapshot, not historical)
        team_ids = {m.home_team_id for m in matches} | {m.away_team_id for m in matches}
        injuries_by_team: dict[int, list[Injury]] = {}
        if sport == Sport.SOCCER and team_ids:
            for inj in s.execute(
                select(Injury).where(Injury.team_id.in_(team_ids))
            ).scalars():
                injuries_by_team.setdefault(inj.team_id, []).append(inj)

        # Unused-in-model tracked context (weather/umpire/bullpen) — MLB only.
        # Rides alongside each prediction, stamped used_in_model: false, so the
        # betting layer can see what we track vs what the model actually uses.
        unused_context_by_match: dict[int, dict] = {}
        if sport == Sport.MLB:
            try:
                from src.walters.prediction_context import build_unused_context
                unused_context_by_match = build_unused_context(s, matches)
            except Exception:
                unused_context_by_match = {}  # never let context break the export

        # Build per-match row
        for m in matches:
            row = _build_row(
                s, m,
                pred=preds_by_match.get(m.id),
                outcome=outcomes_by_pred.get(
                    preds_by_match[m.id].id if m.id in preds_by_match else None
                ),
                odds=odds_by_match.get(m.id, []),
                kalshi=kalshi_by_match.get(m.id),
                pitchers=pitchers_by_match.get(m.id, []),
                pitcher_stats_by_source_season=pitcher_stats_by_source_season,
                injuries_by_team=injuries_by_team,
                unused_context=unused_context_by_match.get(m.id),
                sport=sport,
                kalshi_mismatch=kalshi_mismatch.get(m.id),
            )
            out.append(row)
    return out


# POSTSEASON STAGE (architect 2026-10-01, policy v1.1 addendum): MLB rows
# carry `stage` from OUR statsapi gameType mapping (Match.stage stores the
# gameType verbatim): R = regular season; F / D / L / W = wild card /
# division / championship / World Series = postseason. Anything else, and the
# host's api-sports fallback rows (stage NULL), export stage = null — never
# guessed (law 4); `stage_raw` carries the stored value. The Desk halves units
# on postseason rows until 30 are graded.
MLB_POSTSEASON_GAME_TYPES = frozenset({"F", "D", "L", "W"})


def mlb_stage(raw: str | None) -> str | None:
    if raw == "R":
        return "regular"
    if raw in MLB_POSTSEASON_GAME_TYPES:
        return "postseason"
    return None


# A GAME WHOSE SIDES THE PROVIDER DISPUTES GETS NO MODEL PRICE (ARCHITECT 2026-12-03 13:58 ET, addendum 642 item 2(a),
# verbatim: "THE EXPORT: for a game still to play that carries the mark, reversed or mismatch, the row is written with its
# market and Kalshi blocks as now, its prediction WITHHELD whatever Prediction row is stored, and the reason beside it, by
# the mark's own readers (score_orientation)."). "Still to play" is read as every status but FINISHED (law 4: a LIVE or
# POSTPONED marked row is withheld too); the mark itself survives a game's end (score_orientation.with_orientation_key),
# so a played game keeps its prediction for the record. Listed for the architect's ruling on #1074.
WITHHELD_PLAYED_STATUSES = frozenset({MatchStatus.FINISHED})
# The families whose prediction export (_build_row) withholds: the Next-24h card (window.py) withholds on the same rows
WITHHELD_SPORTS = frozenset({Sport.MLB, Sport.SOCCER})


def _withheld_mark(m: Match) -> str | None:
    """The mark that withholds `m`'s prediction ("reversed" | "mismatch"), read through score_orientation's own readers,
    or None: an unmarked row, or a played one (WITHHELD_PLAYED_STATUSES)."""
    from src.ingestion.score_orientation import MISMATCH, REVERSED, provider_mismatch, provider_reversed
    if m.status in WITHHELD_PLAYED_STATUSES:
        return None
    if provider_reversed(m.external_ids):
        return REVERSED
    if provider_mismatch(m.external_ids):
        return MISMATCH
    return None


def _build_row(
    s,
    m: Match,
    *,
    pred: Prediction | None,
    outcome: PredictionOutcome | None,
    odds: list[Odds],
    kalshi: dict[str, OddsSnapshot] | None = None,
    pitchers: list[MatchParticipant],
    pitcher_stats_by_source_season: dict,
    injuries_by_team: dict,
    unused_context: dict | None = None,
    sport: Sport,
    kalshi_mismatch: list[str] | None = None,
) -> dict:
    """Build one match's export dict. `kalshi_mismatch` = the events of a game whose Kalshi legs are mismatched
    (addendum 37 item 3; its legs are not passed): market.kalshi says so and nothing is computed from them."""
    is_baseball = sport == Sport.MLB

    row: dict[str, Any] = {
        "match_id": m.id,
        "utc_date": m.utc_date.isoformat() if m.utc_date else None,
        "status": m.status.value if m.status else None,
        "competition": m.competition.code if m.competition else None,
        "season": m.season,
        "venue": m.venue,
        "home_team": m.home_team.name if m.home_team else None,
        "away_team": m.away_team.name if m.away_team else None,
        "actual_home_score": m.home_score,
        "actual_away_score": m.away_score,
    }
    if is_baseball:
        row["stage"] = mlb_stage(m.stage)
        row["stage_raw"] = m.stage
    # LINE-MOVE ALARM (ruling 2026-09-29 on #65, item 4): the MLB and soccer
    # prediction exports carry the same additive fields as the NFL export —
    # the operator reads game-day rows here, not only on the window card.
    from src.walters.line_move import line_move_for_match
    lm = line_move_for_match(s, m)
    row["line_move"] = lm
    row["late_news_flag"] = lm["flag"] if lm else None

    # ----- Prediction (withheld on a marked game still to play, addendum 642 item 2(a): the stored row, any row, is not
    # read: pred and its outcome go to None here, so every field built from them below takes today's null path)
    withheld = _withheld_mark(m)
    if withheld:
        pred = None
        outcome = None
    if pred is None:
        row["prediction"] = None
    else:
        probs = {
            "home_win": pred.home_win_prob,
            "draw": pred.draw_prob,
            "away_win": pred.away_win_prob,
        }
        # Top pick by probability
        non_null = {k: v for k, v in probs.items() if v is not None}
        top_pick = max(non_null, key=non_null.get) if non_null else None
        top_pick_prob = non_null[top_pick] if top_pick else None

        # Thing 1 & 2: conviction tier + side-vs-total expression signal.
        # Reporting only — derived from probabilities the model already
        # produced. Lets post-mortems separate actionable picks from
        # coin-flips and see when the total is the stronger read.
        from src.web.preview import classify_tier, expression_signal, bullpen_swing_flag, close_game_flag
        from src.models.baseball import pitcher_layer_retired
        fb_for_tier = pred.factor_breakdown or {}
        layer_retired = is_baseball and pitcher_layer_retired(fb_for_tier)
        if layer_retired:
            # 601 item 4(f) A1, IN SO MANY WORDS: the row carries pitcher_layer "retired", so the price read no
            # starter and no missing-starter shrink pulled it. The cap was the shrink's label and the shrink is
            # gone: starter_known is passed True, never left to a missing key's default (601 item 4(a)).
            starter_known_for_tier = True
        else:                                           # a 2026 row: the layer's own keys, as before
            starter_known_for_tier = (
                fb_for_tier.get("home_starter_known", True)
                and fb_for_tier.get("away_starter_known", True)
            )
        tier = (classify_tier(top_pick_prob, starter_known=starter_known_for_tier)
                if top_pick_prob is not None else None)
        # Totals are only a candidate "stronger expression" when we had a real
        # market line (over_prob is None when the line was unavailable). Without
        # that guard the model could flag an un-actionable phantom total as the
        # stronger read — the Coors failure mode.
        expression = (expression_signal(top_pick_prob, pred.over_prob)
                      if (top_pick_prob is not None and pred.over_prob is not None)
                      else None)
        bp_swing = bullpen_swing_flag(fb_for_tier) if is_baseball else None
        close_game = (close_game_flag(top_pick_prob, fb_for_tier)
                      if is_baseball and top_pick_prob is not None else None)

        row["prediction"] = {
            "model_version": pred.model_version,
            "computed_at": pred.computed_at.isoformat() if pred.computed_at else None,
            "probabilities": {k: round(v, 4) if v is not None else None
                              for k, v in probs.items()},
            "top_pick": top_pick,
            "top_pick_prob": round(top_pick_prob, 4) if top_pick else None,
            "tier": tier["tier"] if tier else None,
            "actionable": tier["actionable"] if tier else None,
            "tier_capped_by_starter": tier["capped_by_starter"] if tier else None,
            "stronger_expression": expression["stronger"] if expression else "side",
            "totals_available": pred.over_under_line is not None,
            # 601 item 4(f) A5: on a retired row both are NULL, never false (law 4): the bullpen keys were the
            # layer's and are not written (601 item 4(e)), so there is nothing to flag or measure.
            "bullpen_swing_flag": None if layer_retired else bp_swing is not None,
            "max_bullpen_swing": None if layer_retired else (bp_swing["max_swing"] if bp_swing else None),
            "close_game_flag": close_game is not None,
            "p_one_run": close_game["p_one_run"] if close_game else (fb_for_tier.get("p_one_run") if is_baseball else None),
            "p_blowup": fb_for_tier.get("p_blowup") if is_baseball else None,
            "p_home_blowup": fb_for_tier.get("p_home_blowup") if is_baseball else None,
            "p_away_blowup": fb_for_tier.get("p_away_blowup") if is_baseball else None,
            "expected_home": round(pred.expected_home_score, 3) if pred.expected_home_score is not None else None,
            "expected_away": round(pred.expected_away_score, 3) if pred.expected_away_score is not None else None,
            "over_under_line": pred.over_under_line,
            "over_prob": round(pred.over_prob, 4) if pred.over_prob is not None else None,
            "to_advance_home_prob": round(pred.to_advance_home_prob, 4) if pred.to_advance_home_prob is not None else None,
            "to_advance_away_prob": round(pred.to_advance_away_prob, 4) if pred.to_advance_away_prob is not None else None,
            # pl-availability-v1 (addendum 198 item 2): the candidate's stored arm never rides inside the prediction
            # block; on the host it reaches a PL row only as the candidate_* keys below (pl_availability.export_fields)
            "factor_breakdown": _strip_arm(pred.factor_breakdown),
        }

        if not is_baseball:
            # S8 (decided 2026-08-15, executed here): soccer totals ship
            # EXCLUDED until a goals pulse exists — the model's over_prob vs
            # the default 2.5 line has zero instrumentation behind it
            # (no pulse, no shrink verification, no ledger), and emitting an
            # unmeasured number violates measure-everything-you-emit. The
            # values stay in the DB for the future goals-pulse work; they
            # just don't ship. totals_available is the explicit signal.
            row["prediction"]["totals_available"] = False
            row["prediction"]["over_under_line"] = None
            row["prediction"]["over_prob"] = None
            if row["prediction"].get("stronger_expression") == "totals":
                row["prediction"]["stronger_expression"] = "side"
            # S4: baseball-only fields don't belong on soccer rows — a soccer
            # row carrying bullpen keys (even as null) invites downstream
            # confusion about what the model consulted.
            for k in ("bullpen_swing_flag", "max_bullpen_swing",
                      "tier_capped_by_starter", "p_one_run", "p_blowup",
                      "p_home_blowup", "p_away_blowup", "close_game_flag"):
                row["prediction"].pop(k, None)

    if withheld:
        # 642 item 2(a)'s "the reason beside it", in the Desk's own words (one constant, desk_policy): the two keys ride
        # only on a withheld row, so an unmarked row is byte-identical to today's
        from src.walters.desk_policy import VENUE_UNCONFIRMED_REASON
        row["prediction_withheld"] = withheld
        row["prediction_reason"] = VENUE_UNCONFIRMED_REASON

    # ----- Outcome (scored matches only)
    # Tracked-but-unused signals ride alongside every row, clearly labelled so
    # the betting layer knows what's in the model vs merely tracked.
    row["unused_context"] = unused_context

    # Honest scenario decomposition: real slices of the model's distribution +
    # context flags with no fabricated weights. Presentation layer only.
    if is_baseball and row.get("prediction"):
        try:
            from src.walters.scenarios import build_scenarios
            row["scenarios"] = build_scenarios(row["prediction"], unused_context)
        except Exception:
            row["scenarios"] = None

    if outcome is None:
        row["outcome"] = None
    else:
        row["outcome"] = {
            "log_loss": round(outcome.log_loss, 4) if outcome.log_loss is not None else None,
            "brier_score": round(outcome.brier_score, 4) if outcome.brier_score is not None else None,
            "top_pick_hit": outcome.top_pick_hit,
            "total_correct": outcome.total_correct,
            "clv_pp": round(outcome.clv * 100, 2) if outcome.clv is not None else None,
            "closing_price": outcome.closing_price,
            "closing_bookmaker": outcome.closing_bookmaker,
            "notes": outcome.notes,
        }

    # ----- Market (best price + de-vigged fair prob per selection, with edge)
    # Two independent sources side by side: bookmaker consensus (Odds table)
    # and Kalshi (OddsSnapshot source="kalshi"), so the betting layer can read
    # book/Kalshi disagreement per game instead of a single blended number.
    row["market"] = _summarize_market(pred, odds, kalshi=kalshi, three_way=(sport == Sport.SOCCER),
                                      before=m.utc_date, session=s)
    if kalshi_mismatch:
        from src.walters.kalshi_legs import status_block
        if row["market"] is None:
            row["market"] = {}
        row["market"]["kalshi"] = status_block(kalshi_mismatch)
    # K-track (additive, architect 2026-09-30): the HOME contract's Kalshi
    # quotes + fee-adjusted executable cost, as the NFL and fixtures exports
    # carry since K1, so the Desk's exec-edge / join-bid columns work for MLB
    # and soccer too. Only where Kalshi is two-sided (the full outcome set),
    # else null. K-track: binding (ARCHITECT 2026-10-20, addendum 146 item 1).
    # #93 ruling (2026-09-30): taker AND maker costs, per the series' M.
    from src.walters.venue import KALSHI_EXEC_NULL, kalshi_exec
    _home = (kalshi or {}).get("HOME")
    # #89: away (NO-side) costs only on a TWO-WAY market. This builder serves
    # MLB and soccer; soccer is 1X2, where NO on HOME is draw-or-away, so its
    # away fields stay null. Two-way = MLB with no DRAW leg captured (any
    # other sport here is not assumed two-way: law 4).
    row.update(kalshi_exec(getattr(_home, "yes_bid", None), getattr(_home, "yes_ask", None),
                           row["competition"],
                           two_way=(sport == Sport.MLB and "DRAW" not in (kalshi or {})))
               if _home is not None and ((row["market"] or {}).get("kalshi") or {}).get("normalized")
               else dict(KALSHI_EXEC_NULL))
    # ORDER LINE (ARCHITECT 2026-10-04, additive): each captured leg's ticker + quotes
    from src.walters.venue import kalshi_legs, kalshi_legs_captured_at
    row["kalshi_legs"] = kalshi_legs(kalshi)
    row["kalshi_legs_captured_at"] = kalshi_legs_captured_at(kalshi)    # F3 (#1102 PR1): null with kalshi_legs

    # ----- Form (last 5 results per team) — uses preview helper
    if m.home_team:
        try:
            home_form = compute_team_form(s, m.home_team, limit=5)
            row["home_form"] = {
                "last_5": home_form.get("form_string"),
                "wins": home_form.get("wins"),
                "draws": home_form.get("draws"),
                "losses": home_form.get("losses"),
                "goals_scored": home_form.get("goals_scored"),
                "goals_conceded": home_form.get("goals_conceded"),
            }
        except Exception as e:
            log.debug("form compute failed for %s: %s", m.home_team.name, e)
            row["home_form"] = None
    if m.away_team:
        try:
            away_form = compute_team_form(s, m.away_team, limit=5)
            row["away_form"] = {
                "last_5": away_form.get("form_string"),
                "wins": away_form.get("wins"),
                "draws": away_form.get("draws"),
                "losses": away_form.get("losses"),
                "goals_scored": away_form.get("goals_scored"),
                "goals_conceded": away_form.get("goals_conceded"),
            }
        except Exception as e:
            log.debug("form compute failed for %s: %s", m.away_team.name, e)
            row["away_form"] = None

    # ----- Sport-specific add-ons
    if is_baseball:
        home_p = next((p for p in pitchers if p.team_id == m.home_team_id), None)
        away_p = next((p for p in pitchers if p.team_id == m.away_team_id), None)

        def _pitcher_dict(p):
            if p is None:
                return None
            stats = (pitcher_stats_by_source_season.get((p.player_source_id, m.season))
                     if p.player_source_id else None)
            return {
                "name": p.player_name,
                "kind": p.kind,
                "era": stats.era if stats else None,
                "whip": stats.whip if stats else None,
                "k_per_9": stats.k_per_9 if stats else None,
                "innings_pitched": stats.innings_pitched if stats else None,
                "games_started": stats.games_started if stats else None,
            }

        row["pitchers"] = {
            "home": _pitcher_dict(home_p),
            "away": _pitcher_dict(away_p),
        }

        # ----- Input quality (information completeness, NOT a judgment).
        # This block tells the CONSUMER how much information stood behind
        # this row so thin rows can be discounted without touching
        # probabilities. (The 2026 price shrank for missing starters; since the
        # pitcher layer's retirement, ARCHITECT 2026-11-30, addendum 601 item
        # 4(b), no price does: a retired row says so with pitcher_layer.)
        # Motivating case: two Kalshi-only games where the model said ~50/50
        # on thin inputs and nothing in the row said "trust this less".
        fb = (pred.factor_breakdown or {}) if pred is not None else {}
        from src.models.baseball import PITCHER_LAYER_KEY, PITCHER_LAYER_RETIRED, pitcher_layer_retired
        iq_retired = pitcher_layer_retired(fb)

        def _starter_quality(side_p, detail):
            if iq_retired:
                # 601 item 4(f) A2: WHAT WAS LISTED stays (listed, kind: information from the stored
                # participants); WHAT THE PRICE READ of a starter is nothing, so stats and shrink_w are NULL, never
                # false (law 4). No starter detail is written on such a row (601 item 4(e)), so ip, gs and
                # ip_capped have no source and are not written.
                if side_p is None:
                    return {"listed": False, "stats": None, "shrink_w": None}
                return {"listed": True, "kind": getattr(side_p, "kind", None), "stats": None, "shrink_w": None}
            if side_p is None:
                return {"listed": False, "stats": False}
            q = {"listed": True,
                 "kind": getattr(side_p, "kind", None),
                 "stats": detail is not None}
            if detail:
                q["ip"] = detail.get("ip")
                q["gs"] = detail.get("gs")
                q["shrink_w"] = detail.get("shrink_w")
                q["ip_capped"] = (detail.get("effective_ip") is not None
                                  and detail["effective_ip"] < detail["ip"])
            return q
        mkt = row.get("market") or {}
        kal = mkt.get("kalshi") or {}
        row["input_quality"] = {
            "home_starter": _starter_quality(home_p, fb.get("home_starter_detail")),
            "away_starter": _starter_quality(away_p, fb.get("away_starter_detail")),
            # 601 item 4(f) A2: NULL on a retired row (the price knew of no starter, it did not fail to), whole,
            # not a per-side dict of nulls; the 2026 reading otherwise
            "starters_known": (None if iq_retired else {
                "home": bool(fb.get("home_starter_known")),
                "away": bool(fb.get("away_starter_known")),
            }),
            "missing_starter_shrink": None if iq_retired else fb.get("missing_starter_shrink"),
            "book_odds": mkt.get("bookmaker_count") or 0,
            "kalshi": ("mismatched" if kal.get("status") == "mismatched"      # addendum 37 item 3
                       else "two_sided" if kal.get("normalized")
                       else "one_sided" if kal else "absent"),
        }
        if iq_retired:                                  # 601 item 4(e): the one key, in input_quality's MLB block too
            row["input_quality"][PITCHER_LAYER_KEY] = PITCHER_LAYER_RETIRED
    else:
        # Soccer: injury count per team
        home_inj = injuries_by_team.get(m.home_team_id, [])
        away_inj = injuries_by_team.get(m.away_team_id, [])
        row["injuries"] = {
            "home_count": len(home_inj),
            "away_count": len(away_inj),
            "home_names": [i.player_name for i in home_inj][:8],  # first 8 only
            "away_names": [i.player_name for i in away_inj][:8],
        }

        # ----- Input quality, soccer variant (S4/S7). Descriptive, not a
        # score — same philosophy as the MLB block. Key facts a consumer
        # needs to weigh a row: how much market corroboration exists, where
        # each side's strengths came from (promoted_default = an admitted
        # prior, its own grading cohort), and — stated, not hidden — that v1
        # tracks NO lineup information: the starting XI (~1h pre-kickoff) is
        # soccer's biggest information asymmetry and rows predate it (S7;
        # ingestion is the flagship post-launch Stage-1 candidate).
        fb_iq = (pred.factor_breakdown or {}) if pred is not None else {}
        mkt_iq = row.get("market") or {}
        kal_iq = mkt_iq.get("kalshi") or {}
        if kal_iq.get("status") == "mismatched":       # addendum 37 item 3
            kal_status = "mismatched"
        elif kal_iq:
            kal_status = "three_way" if kal_iq.get("normalized") else "partial"
        else:
            kal_status = "absent"
        src_h = fb_iq.get("home_strengths_source")
        src_a = fb_iq.get("away_strengths_source")
        row["input_quality"] = {
            "strengths_source": {"home": src_h, "away": src_a},
            # addendum 36 item 2 (ARCHITECT 2026-10-10): where each side's rating came from, "model" (the
            # production table) or "default" (not in it). null = a prediction written before the label existed
            # (unknown; the next predict run labels it).
            "rating_source": {"home": fb_iq.get("home_rating_source"),
                              "away": fb_iq.get("away_rating_source")},
            "strengths_backfilled": fb_iq.get("strengths_backfilled"),
            "current_season_matches": fb_iq.get("current_season_matches"),
            # Season-long cohort flag (survives graduation off the prior;
            # new_to_league below reflects only the CURRENT strengths source)
            "promoted_this_season": {
                "home": row["home_team"] in PROMOTED_THIS_SEASON.get(
                    f"{row['competition']}:{row['season']}", set()),
                "away": row["away_team"] in PROMOTED_THIS_SEASON.get(
                    f"{row['competition']}:{row['season']}", set()),
            },
            "new_to_league": {"home": src_h == "promoted_default",
                              "away": src_a == "promoted_default"},
            "lineups": "none",
            # S10 (2026-08-25): injuries ARE a live model input (capped xG
            # adjustment); state when they were last refreshed so the
            # consumer can discount an adjustment made on old data. The
            # sync wipes-and-replaces per team, so MAX(refreshed_at) across
            # both teams' rows IS the last sync moment. None = no injury
            # rows at all for either team (itself worth knowing).
            "injuries_synced_at": (
                max((i.refreshed_at for i in home_inj + away_inj),
                    default=None).isoformat()
                if (home_inj or away_inj) else None
            ),
            # ONE-SIDED INJURY LISTS (ARCHITECT 2026-10-11, addendum 40 item 6): "A soccer row says, for each side,
            # how many names are listed and when that team's list was last written." synced_at null where the team
            # has no row. injuries_synced_at above and the row's injuries block stay as they are.
            "injuries": {"home": _injury_side(home_inj), "away": _injury_side(away_inj)},
            "book_odds": mkt_iq.get("bookmaker_count") or 0,
            "kalshi": kal_status,
        }
        # pl-availability-v1 (addendum 198 item 2), RETIRED (addendum 719): on the host every PL row keeps the
        # candidate's keys, its missing counts beside the model's; its probabilities are printed for the window's 60
        # alone and are null with the one reason on every other row (762 item 2(b)). Never a call, never a Desk input.
        # Off the host, and on every other competition, the keys are absent.
        from src.walters.pl_availability import RETIRED_TEXT, export_fields, in_window
        cand = export_fields(pred, row["competition"], m)
        if withheld and cand and "candidate_version" in cand:
            # 642 item 2(a): a prediction IS stored and withheld; export_fields(None, ...) would say none is stored. The
            # fence's own "withheld: <note>" form, the figures null (no candidate figure rides a disputed-sides row)
            from src.walters.desk_policy import VENUE_UNCONFIRMED_REASON
            cand = {**cand, "candidate_probabilities": None, "candidate_missing": None,
                    "candidate_reason": f"withheld: {VENUE_UNCONFIRMED_REASON}"
                                        + ("" if in_window(m) else f"; {RETIRED_TEXT}")}   # 762 item 2(b)
        v23 = _v23_fields(s, pred, row["competition"], m)
        if withheld and "v23_version" in v23:
            # the same for soccer-v23's dormant shadow, were it on: no figure, the withheld reason, never "none stored"
            from src.walters.desk_policy import VENUE_UNCONFIRMED_REASON
            v23 = {**v23, "v23_probabilities": None, "v23_reason": f"withheld: {VENUE_UNCONFIRMED_REASON}"}
        cand = {**(cand or {}), **v23}   # + soccer-v23's shadow (436 item 7)
        row.update(cand)

    return row


def _strip_arm(fb) -> dict:
    from src.walters.pl_availability import strip_arm
    return _v23_strip(strip_arm(fb))


def _injury_side(lst: list) -> dict:
    """Addendum 40 item 6: one team's listed names and when its list was last written (null: no row)."""
    stamp = max((i.refreshed_at for i in lst if i.refreshed_at is not None), default=None)
    return {"count": len(lst), "synced_at": stamp.isoformat() if stamp else None}


def _summarize_market(
    pred: Prediction | None,
    odds: list[Odds],
    kalshi: dict[str, "OddsSnapshot"] | None = None,
    three_way: bool = False,
    before=None,
    session=None,
) -> dict | None:
    """
    Per-selection summary: best price, de-vigged fair probability, edge vs model.

    #167 (ruled 2026-10-01): computed on the LAST capture session before
    `before` (the match's kickoff) — src/walters/close.py — never on every
    row the odds table accumulated (the general sync_odds path appended).

    Only computes 1X2 (the main market); totals/spreads omitted to keep
    the export readable. The full per-bookmaker grid is in Odds anyway.

    If Kalshi snapshots exist for the game, a "kalshi" sub-block is attached
    with the latest capture per side — kept SEPARATE from the book consensus
    (never blended) so book-vs-Kalshi disagreement stays readable downstream.
    """
    kalshi_block = _summarize_kalshi(pred, kalshi, three_way=three_way)
    if not odds:
        # Kalshi may still have priced the game even when book odds are absent.
        if kalshi_block:
            return {"selections": {}, "bookmaker_count": 0, "kalshi": kalshi_block}
        return None
    # P0-2 (#207, ARCHITECT-RULE 2026-10-01): the ONE close contract
    # (src/walters/close.py) — complete same-session books only, de-vigged
    # per book then averaged; the export block IS the Desk's reference.
    from src.walters.close import BINARY, THREE_WAY, book_capture_fields, close_1x2, priced
    cl = close_1x2(odds, before, THREE_WAY if three_way else BINARY)
    if not priced(cl):
        out = {"selections": {}, "bookmaker_count": 0}
        if cl is not None:      # quoted, but no book carried the full outcome set
            out["bookmaker_count_quoted"] = cl["books_quoted"]
            out["close_unpriced"] = {"books_quoted": cl["books_quoted"], "missing": cl["missing"]}
        if kalshi_block:
            out["kalshi"] = kalshi_block
        return out

    selections = {}
    for sel in cl["outcomes"]:
        bookmaker, best_price = cl["best"][sel]
        fair_prob = cl["fair"][sel]
        # Model prob for this selection (HOME → home_win_prob, etc.)
        model_prob = None
        if pred:
            if sel == "HOME":
                model_prob = pred.home_win_prob
            elif sel == "DRAW":
                model_prob = pred.draw_prob
            elif sel == "AWAY":
                model_prob = pred.away_win_prob
        edge_pp = None
        if model_prob is not None and fair_prob is not None:
            edge_pp = round((model_prob - fair_prob) * 100, 2)
        selections[sel] = {
            "best_price": best_price,
            "best_bookmaker": bookmaker,
            "fair_prob": round(fair_prob, 4) if fair_prob is not None else None,
            "model_prob": round(model_prob, 4) if model_prob is not None else None,
            "edge_pp": edge_pp,
        }
    out = {
        "selections": selections,
        "bookmaker_count": cl["books"],
        "bookmaker_count_quoted": cl["books_quoted"],
        "overround_pct": round((cl["overround"] - 1) * 100, 2),
        **book_capture_fields(cl, session),     # F2, F4 (#1102 PR1): the priced block only
    }
    if kalshi_block:
        # Book-vs-Kalshi disagreement per side (Kalshi normalized prob minus
        # book fair prob, in pp). Positive = Kalshi likes the side more than
        # the books do. Only computable where both sources priced the side.
        disagreement = {}
        for sel, kprob in (kalshi_block.get("prob") or {}).items():
            fair = (selections.get(sel) or {}).get("fair_prob")
            if kprob is not None and fair is not None:
                disagreement[sel] = round((kprob - fair) * 100, 2)
        if disagreement:
            kalshi_block["vs_book_pp"] = disagreement
        out["kalshi"] = kalshi_block
    return out


def _summarize_kalshi(
    pred: Prediction | None,
    kalshi: dict[str, "OddsSnapshot"] | None,
    three_way: bool = False,
) -> dict | None:
    """
    Serialize the latest Kalshi capture per side.

    Raw yes-probs come from two SEPARATE Kalshi markets (one per team), each a
    bid/ask midpoint — the pair rarely sums to exactly 1. When both sides are
    present we also emit a sum-normalized pair ("prob") so comparisons against
    the de-vigged book consensus are apples-to-apples; edges use the normalized
    number. With only one side priced, "prob" carries the raw value unchanged
    and "normalized" is false so downstream knows not to trust the complement.
    """
    if not kalshi:
        return None
    raw = {sel: round(snap.devig_prob, 4) for sel, snap in kalshi.items()
           if snap.devig_prob is not None}
    if not raw:
        return None
    total = sum(raw.values())
    # Full outcome set: 3 legs for soccer 1X2 (three_way) or when a DRAW
    # market exists, else 2 (MLB moneyline). Normalizing a PARTIAL set would
    # silently inflate the present legs, so partial sets ship normalized=False.
    # CORRECTION (#113, architect 2026-09-30): the set size came only from
    # which snapshots existed, so a SOCCER game with no TIE snapshot was
    # normalized over HOME + AWAY as if two-way. Soccer now always needs all
    # three legs; an incomplete soccer set ships prob null (never raw — a
    # raw two-leg pair reads like a price) and names the missing legs.
    legs = {"HOME", "DRAW", "AWAY"} if (three_way or "DRAW" in kalshi) else {"HOME", "AWAY"}
    two_sided = legs <= set(raw) and total > 0
    missing = sorted(legs - set(raw))
    if two_sided:
        prob = {sel: round(v / total, 4) for sel, v in raw.items()}
    elif three_way:
        prob = None
    else:
        prob = dict(raw)
    model_edge = {}
    if pred:
        model_by_sel = {"HOME": pred.home_win_prob, "AWAY": pred.away_win_prob,
                        "DRAW": getattr(pred, "draw_prob", None)}
        for sel, kprob in (prob or {}).items():
            mp = model_by_sel.get(sel)
            if mp is not None and kprob is not None:
                model_edge[sel] = round((mp - kprob) * 100, 2)
    captured = max(
        (snap.captured_at for snap in kalshi.values() if snap.captured_at),
        default=None,
    )
    return {
        "raw_yes_prob": raw,
        "raw_sum": round(total, 4),
        "prob": prob,
        "normalized": two_sided,
        **({"missing_legs": missing} if missing else {}),
        "model_edge_pp": model_edge or None,
        "captured_at": captured.isoformat() if captured else None,
    }


# ----------------------------------------------------------------------
# CSV serialization (headline columns only, no nested structure)
# ----------------------------------------------------------------------

def _to_csv(rows: list[dict], sport: Sport) -> str:
    """Flatten headline columns into CSV. Loses nested data — use JSON for full."""
    from src.models.baseball import PITCHER_LAYER_RETIRED, pitcher_layer_retired
    is_baseball = sport == Sport.MLB
    buf = StringIO()

    columns = [
        "match_id", "utc_date", "competition", "home_team", "away_team",
        "status", "actual_home_score", "actual_away_score",
        "top_pick", "top_pick_prob",
        "tier", "actionable", "stronger_expression",
        "bullpen_swing_flag", "max_bullpen_swing",
        "p_home", "p_draw", "p_away",
        "expected_home", "expected_away",
        "to_advance_home_prob", "to_advance_away_prob",
        "best_home_price", "best_home_book",
        "best_away_price", "best_away_book",
        "edge_home_pp", "edge_away_pp",
        "log_loss", "top_pick_hit", "clv_pp",
        "home_last_5", "away_last_5",
    ]
    if is_baseball:
        columns.extend([
            "home_pitcher_name", "home_pitcher_era",
            "away_pitcher_name", "away_pitcher_era",
            # ARCHITECT 2026-11-30, addendum 610 item 3(4): ONE column, appended LAST so that no column moves:
            # "retired" on a row whose factor_breakdown carries pitcher_layer "retired", empty on a row that does not.
            "pitcher_layer",
        ])
    else:
        # addendum 36 item 2: each side's rating source (model | default; empty = unlabelled) (Codex on #411)
        columns.extend(["home_injuries", "away_injuries", "home_rating_source", "away_rating_source"])

    writer = csv.DictWriter(buf, fieldnames=columns, extrasaction="ignore")
    writer.writeheader()

    for row in rows:
        flat = {
            "match_id": row["match_id"],
            "utc_date": row["utc_date"],
            "competition": row["competition"],
            "home_team": row["home_team"],
            "away_team": row["away_team"],
            "status": row["status"],
            "actual_home_score": row["actual_home_score"],
            "actual_away_score": row["actual_away_score"],
        }
        pred = row.get("prediction")
        if pred:
            flat["top_pick"] = pred["top_pick"]
            flat["top_pick_prob"] = pred["top_pick_prob"]
            flat["tier"] = pred.get("tier")
            flat["actionable"] = pred.get("actionable")
            flat["stronger_expression"] = pred.get("stronger_expression")
            flat["bullpen_swing_flag"] = pred.get("bullpen_swing_flag")
            flat["max_bullpen_swing"] = pred.get("max_bullpen_swing")
            probs = pred["probabilities"]
            flat["p_home"] = probs["home_win"]
            flat["p_draw"] = probs["draw"]
            flat["p_away"] = probs["away_win"]
            flat["expected_home"] = pred["expected_home"]
            flat["expected_away"] = pred["expected_away"]
            flat["to_advance_home_prob"] = pred.get("to_advance_home_prob")
            flat["to_advance_away_prob"] = pred.get("to_advance_away_prob")

        mkt = row.get("market") or {}
        sels = mkt.get("selections", {})
        if "HOME" in sels:
            flat["best_home_price"] = sels["HOME"]["best_price"]
            flat["best_home_book"] = sels["HOME"]["best_bookmaker"]
            flat["edge_home_pp"] = sels["HOME"]["edge_pp"]
        if "AWAY" in sels:
            flat["best_away_price"] = sels["AWAY"]["best_price"]
            flat["best_away_book"] = sels["AWAY"]["best_bookmaker"]
            flat["edge_away_pp"] = sels["AWAY"]["edge_pp"]

        outcome = row.get("outcome")
        if outcome:
            flat["log_loss"] = outcome["log_loss"]
            flat["top_pick_hit"] = outcome["top_pick_hit"]
            flat["clv_pp"] = outcome["clv_pp"]

        if row.get("home_form"):
            flat["home_last_5"] = row["home_form"]["last_5"]
        if row.get("away_form"):
            flat["away_last_5"] = row["away_form"]["last_5"]

        if is_baseball:
            pitchers = row.get("pitchers") or {}
            hp = pitchers.get("home")
            ap = pitchers.get("away")
            if hp:
                flat["home_pitcher_name"] = hp.get("name")
                flat["home_pitcher_era"] = hp.get("era")
            if ap:
                flat["away_pitcher_name"] = ap.get("name")
                flat["away_pitcher_era"] = ap.get("era")
            fb_csv = (pred or {}).get("factor_breakdown") or {}
            flat["pitcher_layer"] = PITCHER_LAYER_RETIRED if pitcher_layer_retired(fb_csv) else ""
        else:
            inj = row.get("injuries") or {}
            flat["home_injuries"] = inj.get("home_count")
            flat["away_injuries"] = inj.get("away_count")
            rs = (row.get("input_quality") or {}).get("rating_source") or {}
            flat["home_rating_source"] = rs.get("home")
            flat["away_rating_source"] = rs.get("away")

        writer.writerow(flat)

    return buf.getvalue()


def _json_safe(o):
    """Default serializer for JSON for types that aren't natively JSON."""
    if isinstance(o, datetime):
        return o.isoformat()
    if hasattr(o, "value"):  # Enum
        return o.value
    return str(o)


# ----------------------------------------------------------------------
# Results export — pairs each graded prediction with its actual outcome,
# for the external prediction model to consume in the morning run.
# ----------------------------------------------------------------------

class UnknownCompetition(ValueError):
    """export_results was asked for a competition code the database does not hold (addendum 64 item 3, #511)."""

    def __init__(self, code: str):
        self.code = code
        super().__init__(f"unknown competition code {code!r}: no competition with that code is stored; the export "
                         "never falls back to every row (ARCHITECT 2026-10-13, addendum 64 item 3)")


def result_row(s, pred, oc, m) -> dict:
    """One graded row as export-results writes it: the prediction, the outcome and the grading close (read in `s`). The
    ONE builder of a results row: export_results and the PL positive-edge receipt's database read (#706) both call it."""
    # THE grading close (odds → snapshot → kalshi_only, ARCHITECT 2026-10-05), not the odds table alone: MLB replaces its
    # odds table, so a results row read only the table and stayed unpriced.
    from src.walters.close import grading_close_block as _close_block
    home = m.home_team.name if m.home_team else None
    away = m.away_team.name if m.away_team else None
    # S17 (2026-09-01): the label MUST consider the draw. Bournemouth-
    # Everton (MW2) had draw 0.3389 > home 0.3383; grading was correct
    # (evaluate includes draw) but this label said home_win. Include
    # draw_prob and assert label/grade consistency — loudly.
    probs = {"home_win": pred.home_win_prob,
             "draw": getattr(pred, "draw_prob", None),
             "away_win": pred.away_win_prob}
    nn = {k: v for k, v in probs.items() if v is not None}
    top_side = max(nn, key=nn.get) if nn else None
    _res_to_pick = {"H": "home_win", "D": "draw", "A": "away_win"}
    if (top_side and oc.actual_result is not None
            and oc.top_pick_hit is not None):
        _expected_hit = (_res_to_pick.get(oc.actual_result.value)
                         == top_side)
        if _expected_hit != bool(oc.top_pick_hit):
            log.error(
                "S17 ASSERTION: match %s label %s vs graded hit=%s "
                "(actual %s) — label/grade inconsistency",
                m.id, top_side, oc.top_pick_hit,
                oc.actual_result.value)
    proj_total = None
    if pred.expected_home_score is not None and pred.expected_away_score is not None:
        proj_total = round(pred.expected_home_score + pred.expected_away_score, 2)
    actual_total = None
    if oc.actual_home_score is not None and oc.actual_away_score is not None:
        actual_total = oc.actual_home_score + oc.actual_away_score
    row = {
        "match_id": m.id,
        "date": m.utc_date.isoformat() if m.utc_date else None,
        "away_team": away, "home_team": home,
        # what we predicted
        "predicted": {
            "top_pick": top_side,
            "top_pick_prob": round(nn[top_side], 4) if top_side else None,
            "home_win_prob": pred.home_win_prob,
            "draw_prob": getattr(pred, "draw_prob", None),
            "away_win_prob": pred.away_win_prob,
            "projected_total": proj_total,
            "over_under_line": pred.over_under_line,
            "over_prob": pred.over_prob,
        },
        # what happened
        "actual": {
            "home_score": oc.actual_home_score,
            "away_score": oc.actual_away_score,
            "total_runs": actual_total,
            "result": oc.actual_result.value if oc.actual_result else None,
        },
        # how the prediction graded
        "graded": {
            "top_pick_hit": oc.top_pick_hit,
            "total_correct": oc.total_correct,
            "total_error": (round(actual_total - proj_total, 2)
                            if (actual_total is not None and proj_total is not None) else None),
            "log_loss": oc.log_loss,
            "brier_score": oc.brier_score,
            # ARCHITECT 2026-10-19 (addendum 137 item 3, #612): the stored model-close divergence (RESULTS.md:
            # VERIFIED or RETAINED-LEGACY), model p minus close fair on the pick, a fraction (0.0453 =
            # +4.53pp); NOT a closing-line value (close minus entry is the Cockpit P&L's, on fills). Its alias
            # `clv` (ruled to go in the release after v1.5.0; shipped through v1.6.2) is removed (#621)
            "model_close_divergence": oc.clv,
            "closing_price": oc.closing_price,
            **_close_block(s, m),                # q_close per side for entry-price CLV (#208)
        },
    }
    # pl-availability-v1 (addendum 198 items 2-3): the grader's second arm, on the host for a PL game, beside
    # `predicted` and `graded` (unchanged); fenced on a window game until the verdict, and since the rule was retired
    # scored for the window's 60 alone: elsewhere its counts, no price and no score (762 item 2(b); result_arm)
    from src.walters.pl_availability import RESULT_KEY, result_arm
    arm = result_arm(s, pred, oc, m)
    if arm is not None:
        row[RESULT_KEY] = arm
    return row


def export_results(
    *,
    sport: Sport,
    start_date: datetime,
    end_date: datetime,
    competition_code: str | None = None,
    output_format: str = "json",
    exports_dir: str = "exports",
) -> str:
    """
    Export GRADED games (prediction + actual outcome) in a date range. Unlike
    export_predictions (forward-looking, scheduled games), this is backward-
    looking: what did we predict, and what happened. Only includes games with a
    written outcome. Keyed by match so the consumer can join to the prediction
    file it already has.

    VOID: RE-DATED (ARCHITECT 2026-10-17, addendum 106 item 4): a row whose
    match is void by its closing rows in `exports_dir` (redated.void_label)
    keeps its fields, gains "redated" (the label), and leaves every tally here.

    THE GRADED EXPORT (#755, addendum 196 item 4(i)): every row gains "graded_export" ({kind, file, run_id,
    exported_at}: the closing file's row over the slate file's, src/walters/graded_export.py); the payload's
    "graded_exports" counts the rows by kind and names a file that could not be read. The grade itself is the
    database's, unchanged.
    """
    from src.db.schema import Prediction, PredictionOutcome, Match, Team
    from sqlalchemy import select
    from src.db.database import session_scope

    rows = []
    with session_scope() as s:
        q = (
            select(Prediction, PredictionOutcome, Match)
            .join(PredictionOutcome, PredictionOutcome.prediction_id == Prediction.id)
            .join(Match, Match.id == Prediction.match_id)
            .where(Match.sport == sport,
                   Match.utc_date >= start_date,
                   Match.utc_date < end_date,
                   PredictionOutcome.actual_home_score.isnot(None))
        )
        if competition_code is not None:          # an empty code is a code: it fails the lookup, never "every row"
            from src.db.schema import Competition
            comp = s.execute(
                select(Competition).where(Competition.code == competition_code)
            ).scalar_one_or_none()
            # ARCHITECT 2026-10-13 (addendum 64 item 3, #511): "export-results with a competition code it does not know
            # refuses, exit 2, naming the code; it never falls back to every row."
            if comp is None:
                raise UnknownCompetition(competition_code)
            q = q.where(Match.competition_id == comp.id)

        for pred, oc, m in s.execute(q).all():
            rows.append(result_row(s, pred, oc, m))

    rows.sort(key=lambda r: (r["date"] or "", r["match_id"]))
    from src.walters.redated import label_rows
    from src.walters.vs_close import block_from_rows
    redated = label_rows(rows, exports_dir, "date")
    # #755 (addendum 196 item 4(i); addendum 200 item 2): each row names the export it stands behind, the closing row
    # over the slate row (#632's rule), its run_id and exported_at; read-side naming only (graded_export's docstring)
    from src.walters.graded_export import name_rows
    named = name_rows(rows, exports_dir, sport.value, "date")
    tallied = [r for r in rows if not r.get("redated")]       # addendum 106 item 4: out of every tally, row kept
    payload = {
        "exported_at": utc_now_naive().isoformat() + "Z",
        "git_sha": _git_sha(),
        "sport": sport.value,
        "start_date": start_date.isoformat(),
        "end_date": end_date.isoformat(),
        "competition_code": competition_code,
        "count": len(rows),
        # ARCHITECT 2026-10-13 (addendum 63 item 3): the record block, its win rate and, over the decided games that
        # have a close, the record against the close. Every row here is decided (MLB never grades a tied final; a
        # soccer draw is an outcome), so the win rate's denominator is `games` (a re-dated row is not tallied).
        "record": {"games": len(tallied), "hits": sum(1 for r in tallied if r["graded"]["top_pick_hit"]),
                   "vs_close": block_from_rows(tallied), "redated": redated},
        "totals_pulse": _compute_totals_pulse(tallied),
        "graded_exports": named,               # #755: rows by the kind of export they name, unreadable files named
        "results": rows,
    }
    if output_format == "json":
        return json.dumps(payload, indent=2, default=_json_safe)
    raise ValueError(f"Unknown output_format: {output_format!r}")


def _compute_totals_pulse(rows, blowup_threshold: float = 6.0):
    """
    Robust daily totals diagnostics, serialized so the audit layer sees them (not
    just the console). Separates central tendency (mean/median), robustness
    (trimmed mean), and outliers (blowup count, non-blowup mean/MAE). A point
    projection can't predict blowups, so a couple of them distort the raw mean —
    these fields expose that immediately. Diagnostic only; not a calibration verdict.
    """
    errs = sorted(r["graded"]["total_error"] for r in rows
                  if r["graded"].get("total_error") is not None)
    m = len(errs)
    if m == 0:
        return None
    mean_e = sum(errs) / m
    median_e = errs[m // 2] if m % 2 else (errs[m // 2 - 1] + errs[m // 2]) / 2
    # trimmed mean: floor k at 1 once n>=6 so the trim actually bites on small slates
    k = max(1, int(m * 0.10)) if m >= 6 else 0
    trimmed = errs[k:m - k] if (m - 2 * k) > 0 else errs
    trimmed_mean = sum(trimmed) / len(trimmed)
    typical = [e for e in errs if abs(e) <= blowup_threshold]
    blowups = m - len(typical)
    non_blowup_mean = (sum(typical) / len(typical)) if typical else None
    non_blowup_mae = (sum(abs(e) for e in typical) / len(typical)) if typical else None
    return {
        "games": m,
        "mean_error": round(mean_e, 3),
        "median_error": round(median_e, 3),
        "trimmed_mean_error": round(trimmed_mean, 3),
        "blowup_count": blowups,
        "blowup_threshold": blowup_threshold,
        "non_blowup_mean_error": round(non_blowup_mean, 3) if non_blowup_mean is not None else None,
        "non_blowup_mae": round(non_blowup_mae, 3) if non_blowup_mae is not None else None,
    }


# Why a competition's fixtures file carries no model output (payload note).
_MARKET_ONLY_REASON = {
    "NHL": ("NHL model track SUSPENDED (Phase 2 closed 2026-09-25: four "
            "schedule-only candidates, floor ~0.691 vs the 0.6866 bar) — "
            "market-only until the H2 goalie-feed probe reopens it."),
    "NCAA": "College football is market-only by doctrine (own gate later).",
    "UNL": "Nations League is market-only by doctrine.",
    # ARCHITECT 2026-11-05, addendum 261 item 1 (lane basketball-market-only): "NO model and NO call until a candidate
    # is declared at its own frozen gate written before any result"; 1(f): "A MODEL: NONE DECLARED". Here, the NBA is
    # one of the code's market-only sets, which gives coverage its MARKET-ONLY status and PAPER lines
    # (coverage_map.market_only_sets) and export-fixtures its note.
    "NBA": "NBA basketball is market-only (addendum 261 item 1): no model declared, no call; the record is PAPER.",
    # NCAAMB (ARCHITECT 2026-11-05, addendum 261 item 1(c); 2026-11-12, addendum 352 item 3(iv): "No model reads college
    # basketball and none is declared").
    "NCAAMB": ("NCAA men's basketball is market-only (addendum 261 item 1(c)): no model declared, no call; the record "
               "is PAPER."),
    # ARCHITECT 2026-11-05, addendum 261 item 4 (lane tennis-market-only, #838): no model and no call; 2(e): "A MODEL:
    # NONE DECLARED". As NBA's line above: coverage's MARKET-ONLY status and PAPER lines, export-fixtures' note.
    "ATP": "ATP tennis is market-only (addendum 261 item 4): no model declared, no call; the record is PAPER.",
    "WTA": "WTA tennis is market-only (addendum 261 item 4): no model declared, no call; the record is PAPER.",
    # THE SECOND WAVE (ARCHITECT 2026-12-08, addendum 678 item 2, verbatim in part: "MARKET-ONLY CAPTURE AND NOTHING
    # ELSE: [...] no model, no gate, no venue call, no Desk call (the CL's template)."; ARCHITECT 2026-12-18, addendum
    # 731 item 4(b), verbatim: "With the export's entry the six read MARKET-ONLY."). As NBA's line above: coverage's
    # MARKET-ONLY status and PAPER lines, export-fixtures' note. Unlike NBA's and tennis's, a soccer code here also
    # joins paper.three_way_comps (the market-only sets less CLOSE_RECORD_COMPS), so results-tally's close record scores
    # its three-way close once a finished game of its window holds a stored Kalshi 1X2 leg.
    "EL1": ("League One (England) is market-only (addendum 678 item 2): no model declared, no call; the record is "
            "PAPER."),
    "SCO": ("The Premiership (Scotland) is market-only (addendum 678 item 2): no model declared, no call; the record "
            "is PAPER."),
    "NED": ("The Eredivisie (Netherlands) is market-only (addendum 678 item 2): no model declared, no call; the record "
            "is PAPER."),
    "CZE": ("The Fortuna Liga (Czechia) is market-only (addendum 678 item 2): no model declared, no call; the record "
            "is PAPER."),
    "AUT": ("The Bundesliga (Austria) is market-only (addendum 678 item 2): no model declared, no call; the record is "
            "PAPER."),
    "SUI": ("The Super League (Switzerland) is market-only (addendum 678 item 2): no model declared, no call; the "
            "record is PAPER."),
}
_CUP_REASON = ("Cup model track SUSPENDED 2026-09-25 (rotation information "
               "floor) — market-only for the season.")


def competition_family(sport, competition_code: str | None) -> str:
    """The row's family label (DELINEATION, ARCHITECT 2026-10-07): college
    football is stored in the Sport.NFL family under competition NCAA, so a
    football row says which one it is: "NCAAF" for NCAA, "NFL" for NFL (the
    Kalshi series families KXNCAAFGAME / KXNFLGAME). Any other sport's family
    is its sport, upper-cased. The window card keys its certification read on
    it (addendum 473 item 3(a): window.build_card reads
    registry.certification_of(family, model_version)), so a change to a family
    value changes that read."""
    sp = str(getattr(sport, "value", sport) or "").lower()
    if sp == "nfl":
        return "NCAAF" if str(competition_code or "").upper() == "NCAA" else "NFL"
    return sp.upper() or "?"


def _fixture_row(s, m, competition_code: str, labels, counts: dict) -> dict:
    """One market-only fixtures row (the grammar the Cockpit renders). Shared by
    export_fixtures and the Next-24h window card (2026-09-27), extracted
    verbatim so both files speak the same row shape. Reads matches, odds and
    odds_snapshots only."""
    from sqlalchemy import select as _select

    from src.db.schema import Odds as _Odds, OddsSnapshot as _Snapshot
    from src.walters import spread_fallback as _fb
    from src.walters.venue import KALSHI_EXEC_NULL as _KNULL, kalshi_exec as _kexec, kalshi_legs as _kalshi_legs
    from src.timeutil import oldest_source_time as _oldest_src
    from src.db.database import attach_source_times

    all_odds = list(s.execute(_select(_Odds).where(_Odds.match_id == m.id)).scalars())
    labels.update((o.market, o.selection) for o in all_odds)
    # the LAST pre-kickoff capture session under the ONE close contract (#167;
    # P0-2 #207, ARCHITECT-RULE 2026-10-01): complete same-session books only,
    # de-vigged per book then averaged; incomplete boards are unpriced
    from src.walters.close import close_1x2 as _close, outcomes_for as _oc, priced as _priced
    _cl = _close(all_odds, m.utc_date, _oc(m.sport))
    close_unpriced = None
    if _cl is not None and not _priced(_cl):
        close_unpriced = {"books_quoted": _cl["books_quoted"], "missing": _cl["missing"]}
        counts["close_unpriced"] += 1
    market = None
    if _priced(_cl):
        cap = _cl["captured_at"]
        # SOURCE TIME (ARCHITECT 2026-10-09, addendum 32 item 4): beside the capture
        # time, the provider's own update time of the session's rows (the oldest
        # where they differ; null = unknown, never fresh)
        src_upd = _oldest_src(attach_source_times(s, _cl["rows"]))    # the guarded reader (addendum 35)
        market = {
            "bookmaker_count": _cl["books"],
            "bookmaker_count_quoted": _cl["books_quoted"],
            "captured_at": cap.isoformat() if cap else None,
            "source_updated_at": src_upd.isoformat() if src_upd else None,
            "fair_prob": {k: round(v, 4) for k, v in _cl["fair"].items()},
            "fair_source": _fb.FAIR_SOURCE_1X2,
        }
        counts["with_books"] += 1
    elif _fb.FALLBACK_LIVE and _fb.sigma_for(competition_code) is not None:
        # Spread->win-prob fallback (2026-09-26): american-football
        # family only, 1X2 absent, spreads present. Labelled, never
        # blended with a 1X2 consensus.
        sp = _fb.latest_pre_kickoff(all_odds, m.utc_date, _fb.SPREAD_MARKET,
                                    with_line=True)
        market = _fb.derive_spread_market(sp.values(), competition_code)
        if market is not None:
            cap = max((o.captured_at for o in sp.values() if o.captured_at),
                      default=None)
            market["captured_at"] = cap.isoformat() if cap else None
            src_upd = _oldest_src(attach_source_times(s, sp.values()))     # SOURCE TIME (addendum 32 item 4)
            market["source_updated_at"] = src_upd.isoformat() if src_upd else None
            counts["with_spread_derived"] += 1
    kal: dict[str, object] = {}
    for snap in s.execute(_select(_Snapshot).where(
            _Snapshot.match_id == m.id, _Snapshot.source == "kalshi")
            .order_by(_Snapshot.captured_at.desc())).scalars():
        if snap.captured_at is not None and snap.captured_at >= m.utc_date:
            continue
        kal.setdefault(snap.selection, snap)
    from src.walters.venue import ONE_CAPTURE_RULE as _OCR
    from src.walters.venue import one_capture as _one_capture
    kal = _one_capture(kal)          # 736 item 4(b): the legs of the board's capture alone
    # addendum 37 item 3: mismatched legs are never read as a set; nothing is computed from them
    from src.walters import kalshi_legs as _kl
    _mm = _kl.mismatched(s, [m.id]).get(m.id)
    if _mm:
        kal = {}
    # CORRECTION #117 (architect 2026-09-30): a soccer market is complete only
    # with HOME, DRAW and AWAY. A soccer fixture missing a leg (usually the TIE)
    # is "partial" (the predictions export's soccer word): never "two_sided",
    # so no exec fields and no two-way normalization downstream.
    _soccer = str(getattr(m.sport, "value", m.sport)).lower() == "soccer"
    _legs = {"HOME", "DRAW", "AWAY"} if _soccer else {"HOME", "AWAY"}
    kal_status = ("mismatched" if _mm else "two_sided" if _legs <= set(kal)
                  else ("partial" if _soccer else "one_sided") if kal else "absent")
    counts[f"kalshi_{kal_status}"] += 1
    kalshi = None
    if _mm:
        kalshi = _kl.status_block(_mm)
    elif kal:
        kalshi = {"status": kal_status,
                  "prob": {k: round(v.devig_prob, 4) for k, v in kal.items()},
                  "captured_at": max(v.captured_at for v in kal.values()).isoformat(),
                  # 736 item 4(e)1: the row says which leg the board's capture lacks (the predictions export's form);
                  # with the rule off the block is today's, key for key
                  **({"missing_legs": sorted(_legs - set(kal))}
                     if _OCR["on"] and not _legs <= set(kal) else {})}
    row = {
        "match_id": m.id,
        # DELINEATION (ARCHITECT 2026-10-07): every row names its competition;
        # a college row reads competition NCAA, family NCAAF (never NFL)
        "competition": competition_code,
        "family": competition_family(m.sport, competition_code),
        "utc_date": m.utc_date.isoformat(),
        "status": m.status.value if hasattr(m.status, "value") else str(m.status),
        "stage": m.stage,
        "matchday": m.matchday,
        "home_team": m.home_team.name if m.home_team else None,
        "away_team": m.away_team.name if m.away_team else None,
        "home_score": m.home_score,
        "away_score": m.away_score,
        "market": market,
        "kalshi": kalshi,
        # K-track (K1, additive): home-side quotes + executable cost,
        # two-sided Kalshi only (K-track: binding, addendum 146 item 1).
        # #93 ruling (2026-09-30): taker AND maker costs, per the series' M.
        # #89: away (NO-side) costs only on a two-way market; a soccer fixture
        # is 1X2 (NO on HOME = draw-or-away), so its away fields stay null.
        **(_kexec(getattr(kal.get("HOME"), "yes_bid", None),
                  getattr(kal.get("HOME"), "yes_ask", None), competition_code,
                  two_way=(not _soccer and "DRAW" not in kal))
           if kal_status == "two_sided" else dict(_KNULL)),
        # ORDER LINE (ARCHITECT 2026-10-04, additive): each captured leg's ticker + quotes
        "kalshi_legs": _kalshi_legs(kal),
        "input_quality": {"book_odds": market["bookmaker_count"] if market else 0,
                          "kalshi": kal_status},
    }
    if close_unpriced is not None:   # P0-2 (#207): quoted books, but no complete outcome set
        row["close_unpriced"] = close_unpriced
    return row


def export_fixtures(
    competition_code: str,
    start: str | None = None,
    end: str | None = None,
    out_dir: str = "exports",
    receipts: dict | None = None,
    desk: bool | None = None,
) -> str:
    """
    MARKET-ONLY fixtures export (U-request 2026-09-08): matches, results
    where finished, book consensus where odds exist, Kalshi presence. Reads
    matches + odds + odds_snapshots ONLY — physically incapable of carrying
    model output; the top-level flag says so explicitly. The fixtures shape
    the Cockpit renders for gated/market-only competitions (UNL, NCAA, cups,
    and — from 2026-10-07 — NHL).

    Book consensus (2026-09-25): latest capture per (bookmaker, selection),
    captures at/after kickoff excluded (in-game), then the de-vigged mean.
    Spread fallback (2026-09-26): american-football family (NFL/NCAA) with no
    1X2 consensus but SPREADS present -> fair_prob derived from the median
    book home spread via the normal-margin transform (spread_fallback.py);
    every market block carries fair_source "1X2" | "spread_derived".
    Kalshi: the legs of the board's capture (736 item 4(b), venue.one_capture: each selection's latest pre-kickoff
    OddsSnapshot(source="kalshi"), then only the legs of the newest capture among them);
    status two_sided / one_sided / absent (the predictions export's vocabulary).
    `receipts`, if given, is filled with counts for the CLI to print —
    including the odds (market, selection) labels actually seen (law 1).
    """
    import json as _json
    import os as _os
    from collections import Counter as _Counter
    from datetime import datetime as _dt, timedelta as _td

    from sqlalchemy import select as _select

    from src.db.database import session_scope as _scope
    from src.db.schema import Competition as _Comp, Match as _Match

    labels: _Counter = _Counter()
    counts = {"fixtures": 0, "with_books": 0, "with_spread_derived": 0, "close_unpriced": 0,
              "duplicates_suppressed": 0, "stale_orphans_excluded": 0,
              "kalshi_two_sided": 0,
              "kalshi_one_sided": 0, "kalshi_partial": 0, "kalshi_absent": 0,
              "kalshi_mismatched": 0}
    with _scope() as s:
        comp = s.execute(_select(_Comp).where(
            _Comp.code == competition_code)).scalars().first()
        if comp is None:
            raise ValueError(f"unknown competition {competition_code}")
        q = _select(_Match).where(_Match.competition_id == comp.id)
        lo = _dt.fromisoformat(start) if start else utc_now_naive() - _td(days=2)
        hi = (_dt.fromisoformat(end) + _td(days=1)) if end else utc_now_naive() + _td(days=7)
        q = q.where(_Match.utc_date >= lo, _Match.utc_date < hi).order_by(_Match.utc_date)
        rows = []
        ms = list(s.execute(q).scalars())
        # a STALE_ORPHAN (retired provider id, no live twin; dedupe-matches
        # --orphans) is never a fixture — excluded and counted (law 4)
        counts["stale_orphans_excluded"] = sum(1 for m in ms if m.status == MatchStatus.STALE_ORPHAN)
        ms = [m for m in ms if m.status != MatchStatus.STALE_ORPHAN]
        # THE 2023 FENCE (ARCHITECT 2026-10-26 15:15 ET, on #697): "export-fixtures REFUSES a date range touching
        # fenced 2023 games (format untouched)". Refused before anything is written.
        if competition_code.upper() == "NCAA":
            from src.ingestion.resync_diff import _fenced_2023_ids
            from src.walters.ncaa_backtest import FenceRefused, v2_2023_fence_refusal
            fenced = _fenced_2023_ids(s, competition_code, ms)
            if fenced:
                raise FenceRefused(v2_2023_fence_refusal("export-fixtures --competition NCAA")
                                   + f" ({len(fenced)} fenced game(s) in {lo:%Y-%m-%d}..{hi:%Y-%m-%d}; "
                                     "narrow the dates or wait for the recorded run)")
        # ARCHITECT 2026-10-03 (priority): until a duplicate fixture is merged
        # (dedupe-matches), the export carries ONE row per fixture — the
        # FINISHED row when the pair has one, else the older (referenced) row.
        # Same home AND away within 12h = one fixture; counted in the receipt.
        keep, by_pair = set(), {}
        for m in ms:
            by_pair.setdefault((m.home_team_id, m.away_team_id), []).append(m)
        for grp in by_pair.values():
            grp.sort(key=lambda x: (x.utc_date, x.id))
            while grp:
                head = grp[0]
                clus = [x for x in grp if abs(x.utc_date - head.utc_date) <= _td(hours=12)]
                fin = [x for x in clus if x.status == MatchStatus.FINISHED]
                keep.add((min(fin, key=lambda x: x.id) if fin else min(clus, key=lambda x: x.id)).id)
                counts["duplicates_suppressed"] += len(clus) - 1
                grp = [x for x in grp if x not in clus]
        for m in ms:
            if m.id in keep:
                rows.append(_fixture_row(s, m, competition_code, labels, counts))
        counts["fixtures"] = len(rows)
        comp_type = (comp.type or "").upper()
    _os.makedirs(out_dir, exist_ok=True)
    label = (f"{start}_to_{end}" if start and end
             else utc_now_naive().strftime("%Y-%m-%d"))
    path = _os.path.join(out_dir, f"fixtures_{competition_code}_{label}.json")
    reason = _MARKET_ONLY_REASON.get(competition_code.upper(),
                                     _CUP_REASON if comp_type in ("CUP", "INTL") else
                                     "This competition is market-only.")
    payload = {
        "exported_at": utc_now_naive().isoformat() + "Z",
        "git_sha": _git_sha(),
        "competition_code": competition_code,
        "contains_predictions": False,
        "note": ("Market-only fixtures file: schedule, results, book consensus, "
                 "Kalshi presence. NO model output. " + reason),
        "count": len(rows),
        "fixtures": rows,
    }
    from src.walters.desk_policy import desk_enabled, maybe_annotate   # F1: venue Desk per row (opt-in)
    if desk_enabled(desk):
        payload = maybe_annotate(_json.loads(_json.dumps(payload, default=_json_safe)), True)
    with open(path, "w") as f:
        _json.dump(payload, f, indent=2)
    if receipts is not None:
        receipts.update(counts)
        receipts["odds_labels"] = dict(sorted(labels.items()))
    return path


# #706: the NFL section's source line (grade_nfl's one record definition, read through readonly_scope)
_NFL_SOURCE = ("the database, read-only (mode=ro): the NFL predictions joined to the finished games (nfl-grade's join; "
               "no prediction_outcomes rows during the rehearsal), season to date from live_since, not the rolling "
               "window; a game void by the closing files on disk left out; no export file read")


def results_tally(days: int = 30, out_path: str = "RESULTS.md", report=None, exports_dir: str = "exports",
                  machine_line: str | None = None, collect: dict | None = None) -> str:
    """Rolling results document (2026-09-15, user request): last-N-day
    sides/log-loss/CLV per sport, regenerated on demand. Auto-generated —
    do not hand-edit. Each sport that reports a close also gets its close's
    capture age over its window (#382): median and largest
    close_minutes_before_start, with n; `report` (a callable) receives the
    same figures, one line per sport, for the console. A game void by its
    closing rows in `exports_dir` (ARCHITECT 2026-10-17, addendum 106 item 4)
    leaves every line of its section, which then names it on a line of its own.
    The EXEC COHORTS section (ARCHITECT 2026-10-20, addendum 146 item 1(v);
    src/walters/exec_cohorts.py) counts the PLAY calls of this machine's
    closing files on disk per closing family by desk.exec.edge_pp (exec >= 4,
    0 < exec < 4 split QB-clean / QB-tagged, exec <= 0, exec unknown), with
    W-L-P and notional units at desk.exec.cost, and the pre-registered cohort's
    n=30 line; one console line. THE CLOSE'S RECORD (addendum 146 item 5(b);
    src/walters/paper.py) scores the FINISHED games of the window (log-loss,
    the favourite's record, n, each exclusion counted), PAPER, never a call:
    NHL and NCAA on the kalshi_only two-way close; CL, and each other
    market-only three-way competition with a stored Kalshi 1X2 leg, on the
    three-way close of addendum 150 (one capture, normalized, the 90-minute
    result, unpriced games on their own line by cause); every line names its close
    kind and the two never pool; one console line.
    `machine_line` (the host's export, addendum 289 item 3; host_results_tally): replaces the REGENERATED header line;
    None keeps it. `collect` (a dict): receives `sections`, one entry per "## " section in the file's order (its title,
    its lines verbatim, the figures its computation returned, `unavailable` when it printed "Grade unavailable."), and
    `console`, the lines `report` receives; the file and the console are the same with or without it."""
    import math
    from datetime import datetime, timedelta

    from sqlalchemy import select

    from src.db.schema import (Match, MatchStatus, Prediction,
                               PredictionOutcome, Sport)

    lines = [f"# Results — rolling {days} days",
             f"\n_Auto-generated by `python cli.py results-tally` at "
             f"{utc_now_naive().strftime('%Y-%m-%d %H:%M')}Z. "
             f"Record is variance, not signal._\n",
             machine_line if machine_line is not None else
             "_REGENERATED, NOT AUTHORITATIVE IN GIT (ruling 2026-10-01): this file is rebuilt from the "
             "laptop's DB on demand. Any committed copy is a stale snapshot: the DB, BACKLOG.md and the "
             "graded exports are the record._\n",
             "_MODEL-CLOSE DIVERGENCE (P0-3 #208, ARCHITECT 2026-10-01): the stored metric formerly "
             "labelled \"CLV\" is model p − close fair on the model's pick, renamed \"model-close "
             "divergence\"; true CLV (close − entry) is measured on executed ledger positions in the "
             "Cockpit P&L. Basis (#167, ruled 2026-10-01): the close is the LAST pre-kickoff capture session. "
             "Soccer divergence before 2026-10-01 was computed on an AVERAGE of every stored capture (the "
             "general odds sync appended) and is re-stated by `clv-restate --apply`. MLB keeps one "
             "capture per game (replace-on-sync); it differs only where that capture landed after "
             "first pitch (M11 rollover games): that capture is never an in-game 'close'; with no pre-kickoff "
             "book session such a game grades against the mid of the last two-sided pre-pitch Kalshi quote within "
             "the 2c cap (close_reference kalshi_only, ARCHITECT 2026-10-05), and is unpriced otherwise. "
             "CLOSE CONTRACT (#207): a book counts only with a complete same-session outcome set "
             "(soccer HOME/DRAW/AWAY, others HOME/AWAY), de-vigged per book then averaged. A stored "
             "divergence the contract reproduces is VERIFIED; any other stored value is RETAINED-LEGACY and is "
             "reported separately, never pooled into the headline. A divergence stored against a close priced "
             "from a Kalshi mid (kalshi_only, or the stale-book rule's kalshi below) is read from Kalshi's two-way "
             "rows; it reproduces and counts as VERIFIED (#615); a three-way board never takes a Kalshi grading "
             "close (the PAPER record's three-way close, addendum 150, is its own). "
             "STALE BOOK CLOSE (ARCHITECT 2026-10-19, "
             "addendum 137 item 4): a graded game whose book quote carries a provider stamp more than 24 hours "
             "before kickoff grades against the Kalshi two-sided mid captured in the same last pre-kickoff session "
             "(the row says close_reference kalshi, with the stamp's age in hours; unpriced when that session "
             "holds no two-sided Kalshi quote within the 2c cap); a NULL or absent stamp keeps the book close. A "
             "stamp is stored for NFL, NCAA and soccer book odds (soccer since #615; a three-way board keeps its book "
             "close, labelled); MLB's odds answer carries none (#628), so an MLB book close is never switched._\n"]
    from src.walters.close import close_age_line
    from src.walters.vs_close import line as _vs_line
    _secs: list = []            # addendum 289 item 3: (section text, its figures, unavailable), in the file's order

    def _add(text: str, figures=None, unavailable: bool = False) -> None:
        lines.append(text)
        _secs.append((text, figures, unavailable))
    _ages: list = []            # (sport label, close_age_summary) for each sport that reports a close (#382)
    _console: list = []         # addendum 146 items 1(v) and 5(b): one console line each, after the close ages
    from src.walters.redated import closing_starts, void_counts, void_label
    closing = closing_starts(exports_dir)["rows"]
    # #706 (ARCHITECT 2026-10-27 08:20 ET): "Both read the database read-only (prediction_outcomes, mode=ro) as the
    # primary source, the closing files beside, export files secondary; a receipt line says which source it read."
    from src.db.database import readonly_scope
    with readonly_scope() as s:
        cutoff = utc_now_naive() - timedelta(days=days)
        _src = (f"- Source: the database, read-only (mode=ro): prediction_outcomes of the matches from "
                f"{cutoff:%Y-%m-%d %H:%M}Z (rolling {days} days); a game void by the closing files on disk left out; "
                "no export file read\n")
        for sport, label, code in ((Sport.MLB, "MLB", None), (Sport.SOCCER, "Soccer (PL)", "PL")):
            # Outcomes link via prediction_id -> Prediction -> Match
            # (2026-09-15 hotfix: first ship guessed match_id; read the
            # schema, then write the join).
            q = (select(PredictionOutcome, Match)
                 .join(Prediction,
                       Prediction.id == PredictionOutcome.prediction_id)
                 .join(Match, Match.id == Prediction.match_id)
                 .where(Match.sport == sport, Match.utc_date >= cutoff))
            if code:
                # ARCHITECT 2026-10-13 (addendum 64 item 3, #511): "The RESULTS.md section headed Soccer (PL) reads PL
                # rows and no other: its query filters by the competition it names."
                from src.db.schema import Competition as _Comp
                q = q.join(_Comp, _Comp.id == Match.competition_id).where(_Comp.code == code)
            rows = s.execute(q).all()
            # addendum 106 item 4: a re-dated game leaves every line of the section and is named on its own
            labels = {m.id: lab for _, m in rows if (lab := void_label(closing.get(m.id), m.utc_date))}
            redated = [f"match {m.id} {m.away_team.name if m.away_team else '?'} @ "
                       f"{m.home_team.name if m.home_team else '?'}: {labels[m.id]}" for _, m in rows if m.id in labels]
            rows = [(oc, m) for oc, m in rows if m.id not in labels]
            void_line = (f"- Void: {void_counts(redated)} (out of every line above): " + "; ".join(redated) + "\n"
                         if redated else "")
            n = len(rows)
            if not n:
                _add(f"## {label}\n\nNo graded games in window.\n\n{_src}" + void_line, {"games": 0, "void": redated})
                continue
            hits = sum(1 for oc, m in rows if oc.top_pick_hit)
            lls = [oc.log_loss for oc, m in rows if oc.log_loss is not None]
            # P0-2 (#207): the verified-close and retained-legacy CLV cohorts
            # are reported SEPARATELY, never pooled in the headline.
            from src.db.schema import Odds as _Odds
            from src.walters.clv_restate import clv_cohort
            preds = {p.id: p for p in s.execute(select(Prediction).where(
                Prediction.id.in_([oc.prediction_id for oc, _ in rows]))).scalars()}
            odds_by: dict = {}
            for o in s.execute(select(_Odds).where(_Odds.market == "1X2", _Odds.match_id.in_(
                    [m.id for _, m in rows]))).scalars():
                odds_by.setdefault(o.match_id, []).append(o)
            from src.db.schema import OddsSnapshot as _Snp
            from src.walters.close import kalshi_close_market_filter
            snaps_by: dict = {}
            # #615 (comment 6270315541): every 1X2 snapshot plus Kalshi's two-way ML rows, as clv_restate.restate()
            # loads them, so a close priced from a Kalshi mid (kalshi_only, or the stale-book rule's kalshi) is read
            for x in s.execute(select(_Snp).where(kalshi_close_market_filter(_Snp),
                                                  _Snp.match_id.in_([m.id for _, m in rows]))).scalars():
                snaps_by.setdefault(x.match_id, []).append(x)
            coh = {"verified": [], "legacy": []}
            # #382: the results rows' close (grading_close_block) and its capture age, per row in the window
            from src.walters.close import close_age_summary, grading_close_block
            gcbs = [grading_close_block(s, m) for _, m in rows]
            age = close_age_summary(g["close_minutes_before_start"] for g in gcbs)
            _ages.append((label, age))
            # ARCHITECT 2026-10-13 (addendum 63 item 3): the record against the close, over this section's games, read
            # as the results file reads its rows (the same prediction, outcome and grading close)
            from src.walters.vs_close import block_from_rows, outcome_row
            vs = block_from_rows(outcome_row(preds.get(oc.prediction_id), oc, g) for (oc, m), g in zip(rows, gcbs))
            for oc, m in rows:
                c = clv_cohort(oc, preds.get(oc.prediction_id), m, odds_by.get(m.id, []),
                               snaps_by.get(m.id, [])) \
                    if preds.get(oc.prediction_id) is not None else ("legacy" if oc.clv is not None else None)
                if c:
                    coh[c].append(oc.clv)
            ver, leg = coh["verified"], coh["legacy"]
            # addendum 289 item 3: the JSON's figures are the ones this section prints, at the precision it prints them
            _add(
                f"## {label}\n\n- Sides: **{hits}/{n}** ({hits/n:.1%})\n"
                + f"- {_vs_line(vs)}\n"
                + (f"- Mean log-loss: {sum(lls)/len(lls):.4f} (n={len(lls)})\n" if lls else "- Mean log-loss: — (n=0)\n")
                + (f"- Mean model-close divergence, verified close: {sum(ver)/len(ver)*100:+.2f}pp (n={len(ver)})\n"
                   if ver else "- Mean model-close divergence, verified close: — (n=0)\n")
                + (f"- Retained-legacy model-close divergence (separate cohort, not in the headline): "
                   f"{sum(leg)/len(leg)*100:+.2f}pp (n={len(leg)})\n" if leg else "")
                + close_age_line(age) + void_line + _src,
                {"games": n, "hits": hits, "vs_close": vs,
                 "mean_log_loss": round(sum(lls) / len(lls), 4) if lls else None, "log_loss_n": len(lls),
                 "divergence_verified_pp": round(sum(ver) / len(ver) * 100, 2) if ver else None,
                 "verified_n": len(ver),
                 "divergence_legacy_pp": round(sum(leg) / len(leg) * 100, 2) if leg else None, "legacy_n": len(leg),
                 "close_age": age, "void": redated})
        # NFL from the grade join (no outcome rows during rehearsal). ONE record
        # definition (ARCHITECT 2026-10-06): season to date from live_since, a tie
        # is a push outside the hit denominator, pre-live rows on their own line.
        # THE GRADED RECORD'S HEADER (ARCHITECT 2026-11-23 18:36 ET, addendum 483 item 5(a)): one line, the section's
        # first after its title, in every branch below ("Grade unavailable." included), certified included; read ONCE,
        # before the grade, from the registry (family NFL, keyed on the constant MODEL_VERSION as closing and
        # exec_cohorts key it), with since when from the entry's own certification text, so a game called while v1
        # stood certified is not relabelled. A header and not per game. certification_header never raises; a failed
        # import is read as not read (law 4), never as certified, and never the section's failure.
        try:
            from src.walters import registry as _registry
            from src.walters.nfl_predict import MODEL_VERSION as _nfl_mv
            _nfl_head = _registry.certification_header("NFL", _nfl_mv)["header"]
        except Exception as _e:                                     # noqa: BLE001  (a label, never the section)
            _nfl_head = f"the NFL model — certification not read ({type(_e).__name__})"
        _nfl_title = f"## NFL (live since Week 3, 2026-09-22)\n\n{_nfl_head}\n\n"
        try:
            from src.walters.nfl_predict import grade_nfl
            r = grade_nfl(days_back=None, exports_dir=exports_dir, readonly=True)
            if r.get("ok"):
                pl = r.get("pre_live") or {}
                nfl_age = r.get("close_minutes_before_start")       # #382; absent = no close reported
                if nfl_age is not None:
                    _ages.append(("NFL (season to date, live rows)", nfl_age))
                _add(
                    _nfl_title + f"- Sides: **{r['hits']}/{r['decided']}**"
                    + (f" ({r['hits']/r['decided']:.1%})" if r["decided"] else "")
                    + f" · pushes {r['pushes']} (ties: outside the hit denominator)\n"
                    # ARCHITECT 2026-10-13 (addendum 63 item 3): beside the win rate, always
                    + f"- {_vs_line(r.get('vs_close'))}\n"
                    # its n and its convention said on the line (ARCHITECT 2026-12-22, addendum 752 item 7(a), #1335);
                    # the number is as it was: grade_nfl's mean over every live graded game, a tie read as a home loss
                    + (f"- Mean log-loss: {r['logloss']:.4f} (n={r['games']}: every graded game; a tie scored as a "
                       "home loss, the gate's convention; the vs-close line leaves ties out)\n"
                       if r.get("logloss") is not None else "")
                    + (f"- Mean model-close divergence (pick): {r['mean_clv_pp']:+.2f}pp\n"
                       if r.get("mean_clv_pp") is not None else "")
                    # #687 (ARCHITECT 2026-10-26 11:55 ET): "results-tally names which value-shadow definition its
                    # cohort line counts (graded.value_shadow, the earlier anchor, vs desk.value_shadow, the day's
                    # set)". Text only: neither definition changes. CORRECTED by addendum 711 item 5(b) (#1268): the
                    # cohort is THE GRADER'S, grade_nfl's own count (the value side at the earliest pre-kickoff book
                    # anchor, recomputed from the database over the live graded games), not a count of the results
                    # file's graded.value_shadow, whose rows also cover pre-live and re-dated games; and not the
                    # Desk's desk.value_shadow, decided at the page.
                    + (f"- Mean model-close divergence (value side): {r['mean_value_side_clv_pp']:+.2f}pp"
                       f" (n={r['value_side_n']} anchored; value-shadow cohort, the grader's (the value side at "
                       f"the earliest pre-kickoff book anchor; not the Desk's desk.value_shadow, decided at the page) "
                       + (f"{r['mean_value_shadow_clv_pp']:+.2f}pp" if r['mean_value_shadow_clv_pp'] is not None else "—")
                       + f", n={r['value_shadow_n']})\n"
                       if r.get("mean_value_side_clv_pp") is not None else
                       "- Mean model-close divergence (value side): — (no games with a pre-kickoff book snapshot yet)\n")
                    + (close_age_line(nfl_age) if nfl_age is not None else "")
                    + (f"- Void: {void_counts(r.get('redated_rows') or [])} (out of every line above): "
                       + "; ".join(r.get("redated_rows") or []) + "\n" if r.get("redated") else "")
                    + f"- Source: {_NFL_SOURCE}\n"
                    + (f"\n### NFL pre-live (before 2026-09-22; never pooled)\n\n"
                       f"- Sides: {pl['hits']}/{pl['decided']} · pushes {pl['pushes']}\n"
                       f"- {_vs_line(pl.get('vs_close'))}\n"
                       if pl.get("games") else ""), r)
            elif r.get("redated"):                # addendum 106 item 4: every game re-dated, named as MLB/Soccer do
                _add(_nfl_title + "No graded games in window.\n\n"
                     f"- Void: {void_counts(r.get('redated_rows') or [])} (out of every line above): "
                     + "; ".join(r.get("redated_rows") or []) + "\n"
                     + f"- Source: {_NFL_SOURCE}\n", r)
            else:                                 # Codex on #711: an empty read still says which source it read
                _add(_nfl_title + "No graded games in window.\n\n"
                     f"- Source: {_NFL_SOURCE}\n", r)
        except Exception:
            _add(_nfl_title + "Grade unavailable.\n", None, True)
    # EXEC COHORTS (ARCHITECT 2026-10-20, addendum 146 item 1(v)): the closing files' PLAY calls by exec edge, per
    # closing family, read-only, so the n=30 read of item 1(i) is automatic
    try:
        from src.walters import exec_cohorts as _xc
        _xt = _xc.tally(exports_dir)
        _add(_xc.section(_xt, exports_dir), _exec_figures(_xt))
        _console.append(_xc.console_line(_xt))
    except Exception:
        _add("## EXEC COHORTS — PLAY calls by exec edge, per closing family\n\nGrade unavailable.\n", None, True)
    # NHL SHADOW (architect 2026-09-30): the failed reference model's live CLV,
    # in its own section, never a record line beside the live sports.
    try:
        from src.walters.nhl_shadow import grade as _nhl_grade, results_section
        _nr = _nhl_grade(days=days, export_dir=exports_dir)   # graded once, for the file and the JSON; the caller's
        # export set, never the default's (#881 item 2, Codex on #880: a non-default exports_dir mixed two sets)
        _add(results_section(days, graded=_nr), _nr)
    except Exception:
        _add("## NHL — REFERENCE MODEL, FAILED GATE (shadow)\n\nGrade unavailable.\n", None, True)
    # UNL SHADOW (ARCHITECT 2026-10-02): intl-elo-v2 in its confirmation window, live CLV only.
    try:
        from src.walters.intl_shadow import grade as _unl_grade, results_section as _unl_section
        _ur = _unl_grade(days=days, export_dir=exports_dir)   # as the NHL section: graded once, the caller's set
        _add(_unl_section(days, graded=_ur), _ur)
    except Exception:
        _add("## UNL — SHADOW, CONFIRMATION WINDOW\n\nGrade unavailable.\n", None, True)
    # THE CLOSE'S RECORD (ARCHITECT 2026-10-20, addendum 146 item 5(b)): the market-only competitions on their two
    # close kinds, never pooled: the kalshi_only two-way close (NHL, NCAA; NBA, ATP, WTA by addendum 261 item 0) and the three-way Kalshi close of addendum
    # 150 (CL and the other market-only three-way competitions); the bar a college or cup candidate is scored
    # against; PAPER, never a call
    try:
        from src.walters import paper as _paper
        _rec = _paper.close_record(days)
        _add(_paper.close_record_section(_rec, days), _rec)
        _console.append(_paper.close_record_console(_rec, days))
    except Exception:
        _add("## THE CLOSE'S RECORD — market-only, PAPER\n\nGrade unavailable.\n", None, True)
    lines.append("\nDeep detail: `BACKLOG.md`. Change history: `CHANGELOG.md`.\n")
    with open(out_path, "w") as f:
        f.write("\n".join(lines))
    said = ["close capture age (close_minutes_before_start; our capture, not the quote, #348):"]
    for label, a in _ages:
        said.append(f"  {label}: " + (f"median {a['median']:g} min · largest {a['max']} min · n={a['n']}"
                                      if a["n"] else "no close in window (n=0)"))
    said.extend(_console)
    if report:
        for x in said:
            report(x)
    if collect is not None:
        collect["sections"] = [_tally_section(t, f, u) for t, f, u in _secs]
        collect["console"] = list(said)
    return out_path


# THE HOST'S RESULTS-TALLY EXPORT (ARCHITECT 2026-11-08 07:50 ET, addendum 289 item 3, verbatim: "results-tally's
# RESULTS.md and its JSON written on the HOST by the morning-after chain and mirrored, so the compare morning reads one
# tally per machine (the laptop's is regenerated; the host's is the record of production) — read-only on the DB, a file
# under exports/, the mirror's top-level rule carries it"; addendum 230 item 2(b) / 248 item 2(c): "results-tally on the
# host (DB mode=ro) as the last step of soccer-morning-after, its RESULTS.md and a JSON beside it to the mirror").
# Undated names, rewritten each run: the mirror dates each copy by its mtime (<role>/<date>/RESULTS.md and
# <role>/<date>/results_tally.json) and keeps the newest per kind (<role>/latest/RESULTS.md, <role>/latest/
# results_tally.json). Also the LAST step of pl-midweek-grade (ARCHITECT 2026-12-07, addendum 669 item 3, Form C of 650
# item 3; Q3: "THE TALLY's LINE: reworded to name both chains [...] No figure moves"): the header line names both
# chains; nothing else in either file changes. Two kinds, RESULTS and results_tally: one shared stem would be one kind, and the mirror's latest/
# keeps one file per kind (exports_mirror.plan).
HOST_TALLY_DIR = "exports"
HOST_TALLY_MD = "RESULTS.md"
HOST_TALLY_JSON = "results_tally.json"
TALLY_JSON_KIND = "results_tally_v1"
HOST_TALLY_LINE = ("_THE HOST'S TALLY (ARCHITECT 2026-11-08, addendum 289 item 3): written on the host by `results-tally "
                   "--host-export` (the last step of soccer-morning-after and of pl-midweek-grade) from the host's "
                   "database, every section "
                   "read mode=ro, with results_tally.json beside it, and mirrored: \"the laptop's is regenerated; the "
                   "host's is the record of production\". Not authoritative in git: the DB, BACKLOG.md and the graded "
                   "exports are the record._\n")
# The per-row lists a section's computation returns beside its figures. Left out (a list under either key, at any
# depth): the shadows' per-call `lines`, the per-game `rows` of the UNL grade and the three-way close record. COUNTED (a
# list under one of these keys, at any depth, becomes its length under the same key): the exec cohorts' per-PLAY-row run
# stamps (`runs`), the LADDER rows' exec edges (`ladder_edges`), the unreadable closing files (`unreadable`), the void
# labels (`void`, `redated`, NFL's `redated_rows`) and the close record's per-game capture-quality rows (`stale`,
# `superseded`). Any other list of dicts is counted too: a per-row list by its shape. What is left is the
# computation's own counts, means and labels (`families`, `certification`, a `ci95` pair), made JSON-safe.
TALLY_ROW_KEYS = ("lines", "rows")
TALLY_COUNTED_KEYS = ("runs", "ladder_edges", "unreadable", "void", "redated", "redated_rows", "stale", "superseded")


def _tally_jsonable(v):
    """A section's figures as JSON: tuple keys joined by " · ", tuples and sets as lists (a set sorted), datetimes as
    ISO-8601 with Z (naive = UTC, as the store), a float that is not finite as null; TALLY_ROW_KEYS lists left out,
    TALLY_COUNTED_KEYS lists and any list of dicts replaced by their length."""
    import math
    from datetime import date as _date, timezone as _tz
    if isinstance(v, dict):
        return {(" · ".join(str(x) for x in k) if isinstance(k, tuple) else str(k)):
                (len(x) if k in TALLY_COUNTED_KEYS and isinstance(x, (list, tuple)) else _tally_jsonable(x))
                for k, x in v.items() if not (k in TALLY_ROW_KEYS and isinstance(x, (list, tuple)))}
    if isinstance(v, (set, frozenset)):
        return sorted((_tally_jsonable(x) for x in v), key=str)
    if isinstance(v, (list, tuple)):
        if any(isinstance(x, dict) for x in v):
            return len(v)
        return [_tally_jsonable(x) for x in v]
    if isinstance(v, datetime):
        return (v.astimezone(_tz.utc).replace(tzinfo=None) if v.tzinfo else v).isoformat() + "Z"
    if isinstance(v, _date):
        return v.isoformat()
    if isinstance(v, float):
        return v if math.isfinite(v) else None
    if v is None or isinstance(v, (str, int, bool)):
        return v
    return str(v)


def _exec_figures(t: dict) -> dict:
    """exec_cohorts.tally's return, its cells keyed by family then cell ({fam: {cell: counts}}) rather than by the
    (family, cell) pair."""
    cells: dict = {}
    for (fam, key), c in (t.get("cells") or {}).items():
        cells.setdefault(fam, {})[key] = c
    return {**t, "cells": cells}


def _tally_section(text: str, figures, unavailable: bool) -> dict:
    head, _, body = text.lstrip("\n").partition("\n")
    return {"title": head[3:].strip() if head.startswith("## ") else head.strip(),
            "lines": [x for x in body.splitlines() if x.strip()],
            "figures": None if figures is None else _tally_jsonable(figures),
            "unavailable": unavailable}


def host_results_tally(days: int = 30, report=None, exports_dir: str = "exports",
                       out_dir: str = HOST_TALLY_DIR) -> tuple[str, str]:
    """THE HOST'S EXPORT (addendum 289 item 3; 230 item 2(b)): results_tally with EVERY section's database read through
    a mode=ro engine (database.readonly_binding: the MLB, Soccer (PL) and NFL sections' own readonly_scope, and the exec
    cohorts, the NHL and UNL shadows and the close's record, which open their own sessions), written to
    <out_dir>/RESULTS.md and, beside it, <out_dir>/results_tally.json (kind results_tally_v1): the sections in the
    file's order, each with its title, its lines verbatim, the figures its computation returned (no new statistic;
    the per-row lists left out or counted, TALLY_ROW_KEYS / TALLY_COUNTED_KEYS) and `unavailable`; the console lines; the
    stamps. The repo's RESULTS.md is not written. Each file is published by a temporary name and a rename, so the
    mirror never copies half of one, and the PAIR is published all-or-nothing (#881): a failed rename of the JSON puts
    the previous RESULTS.md back (or removes the new one on a first export) and raises; a refused database
    (ReadOnlyRefused) writes neither. Returns (md path, json path).
    The machine is the caller's to check (the command refuses off the host)."""
    import os
    import secrets
    from src.db.database import readonly_binding
    md, js = os.path.join(out_dir, HOST_TALLY_MD), os.path.join(out_dir, HOST_TALLY_JSON)
    # hidden temporary names (coverage_map.write_document's form): pull_exports.SAFE_NAME and the mirror skip them.
    # Each name is THIS run's own (the pid and a random token, Codex on #1006): a reused pid never names, so never
    # removes, an earlier run's file (a previous Markdown a failed rollback kept is that run's only copy)
    run = f"{os.getpid()}.{secrets.token_hex(6)}"
    tmp_md = os.path.join(out_dir, f".{HOST_TALLY_MD}.{run}.tmp")
    tmp_js = os.path.join(out_dir, f".{HOST_TALLY_JSON}.{run}.tmp")
    prev_md = os.path.join(out_dir, f".{HOST_TALLY_MD}.{run}.prev.tmp")    # #881: the previous Markdown, held
    got: dict = {}
    keep_prev = False
    try:
        with readonly_binding():
            # the folder is made only once the read-only binding has accepted the database: a refused database
            # (ReadOnlyRefused, raised on entering the binding) leaves the filesystem untouched (Codex on #880)
            os.makedirs(out_dir, exist_ok=True)
            results_tally(days=days, out_path=tmp_md, report=report, exports_dir=exports_dir,
                          machine_line=HOST_TALLY_LINE, collect=got)
        doc = {"kind": TALLY_JSON_KIND,
               "exported_at": utc_now_naive().isoformat() + "Z",
               "git_sha": _git_sha(),
               "machine": "host",
               "days": days,
               "markdown": HOST_TALLY_MD,
               "database": "read-only (mode=ro), every section (database.readonly_binding)",
               "closing_files": f"{str(exports_dir).rstrip('/')}/closing_*.json on this machine",
               "note": ("results-tally's own figures, section by section in RESULTS.md's order (addendum 289 item 3; "
                        "230 item 2(b)): each section's lines as the file prints them, and the counts and means its "
                        "computation returned (a few, such as NFL's value_anchor_after_prediction_n, are printed on "
                        "the console, not in the file; no new statistic); per-row lists left out or counted. This "
                        "machine's own tally of its own DB and closing files, never a call, never a position."),
               "sections": got.get("sections") or [],
               "console": got.get("console") or []}
        with open(tmp_js, "w") as f:
            json.dump(doc, f, indent=2, allow_nan=False)
            f.flush()
            os.fsync(f.fileno())
        with open(tmp_md, "rb") as f:
            os.fsync(f.fileno())
        # THE PAIR, ALL-OR-NOTHING (#881 item 1, Codex on #880): the previous RESULTS.md is held under a hidden name
        # (a hard link, else a copy) before the new one is renamed in. Whatever stops the two renames (an OSError, a
        # KeyboardInterrupt delivered after a rename has completed), the state is read from the FILESYSTEM, never from
        # which line raised: the Markdown swapped and the JSON not means the previous Markdown is put back (on a first
        # export the new one removed), so the mirror, which sp_run runs even after a non-zero exit, never carries a new
        # Markdown beside an old or missing JSON; both swapped means the pair is complete and is left as it is
        held = False
        if os.path.exists(md):
            try:
                os.link(md, prev_md)
            except OSError:                        # a filesystem with no hard links: a copy holds the same bytes
                import shutil
                shutil.copy2(md, prev_md)
            held = True
        try:
            os.replace(tmp_md, md)
            os.replace(tmp_js, js)
        except BaseException as e:
            if not os.path.lexists(tmp_md) and os.path.lexists(tmp_js):    # the Markdown swapped, the JSON not
                try:
                    if held:
                        os.replace(prev_md, md)
                    else:
                        os.unlink(md)
                except OSError as rollback:
                    keep_prev = held                # the previous Markdown's only copy: kept, hidden, named below
                    kept = (f"the previous {HOST_TALLY_MD} is kept as {os.path.basename(prev_md)}" if held
                            else f"there was no previous {HOST_TALLY_MD}")
                    try:
                        os.unlink(md)               # never a new Markdown beside the old JSON
                        left = f"the new {HOST_TALLY_MD} is removed"
                    except OSError as stuck:        # said, never swallowed (Codex on #1006)
                        beside = (f"it stands beside the previous {HOST_TALLY_JSON}, and the exports mirror after "
                                  f"this step can carry the mixed pair" if os.path.lexists(js) else
                                  f"it stands with no {HOST_TALLY_JSON} beside it, and the exports mirror after "
                                  f"this step can carry the Markdown without its JSON")     # what is on disk
                        left = (f"the new {HOST_TALLY_MD} could NOT be removed ({type(stuck).__name__}: "
                                f"{stuck.strerror}): {beside}")
                    raise e from OSError(f"the rollback failed ({type(rollback).__name__}: {rollback.strerror}); "
                                         f"{kept}; {left}")
            raise
    finally:
        for t in (tmp_md, tmp_js) + (() if keep_prev else (prev_md,)):
            if os.path.exists(t):
                os.unlink(t)
    return md, js


def _v23_fields(s, pred, competition, m) -> dict:
    """soccer-v23's PASS shadow on a PL row (ARCHITECT 2026-11-21 08:04 ET, addendum 436 item 7;
    src/walters/soccer_v23_shadow.py): its `v23_*` keys on the host while the registry in the checkout records its PASS
    (confirming), else {} (dormant: the row byte-identical). The gate is read once per session. Placed at the end of
    the module so no cited export.py:<line> moves."""
    from src.walters import soccer_v23_shadow as v23s
    if (competition or "").strip().upper() != v23s.COMPETITION:
        return {}
    return v23s.export_fields(v23s.page_gate(s), pred, competition, m) or {}


def _v23_strip(fb: dict) -> dict:
    """The shadow arm's stored key never rides in an exported factor_breakdown (436 item 7: it reaches a page only as
    the `v23_*` keys)."""
    from src.walters.soccer_v23_shadow import strip
    return strip(fb)
