"""
Admin routes — UI for running data syncs and model commands.

All endpoints here are gated by the require_localhost dependency. The
sync/train operations are kicked off as background jobs (see src/web/jobs.py).
Long-running jobs would otherwise hold the HTTP request open until they
finish — we want fire-and-forget with a polling status endpoint.

Endpoints:
    GET  /admin                          → page with action buttons
    POST /admin/jobs/{action_name}       → submit a job, returns job_id
    GET  /admin/jobs/{job_id}            → poll a job's status (HTMX-friendly)
    GET  /admin/jobs                     → list recent jobs
"""
from __future__ import annotations

import logging
from datetime import datetime
from typing import Callable

from fastapi import APIRouter, Depends, Form, HTTPException, Request
from fastapi.responses import HTMLResponse
from sqlalchemy import select

from src.adapters.registry import get_adapter
from src.db.database import session_scope
from src.db.schema import Competition, Sport
from src.ingestion.service import (IngestionService, SyncResult, nfl_team_refused_line, placeholder_filled_line,
                                   provider_id_collision_line, scores_by_team_line, season_unknown_line)
from src.web.guards import require_localhost
from src.web.jobs import Job, runner
from src.timeutil import utc_now_naive

log = logging.getLogger(__name__)

router = APIRouter(prefix="/admin", dependencies=[Depends(require_localhost)])


# Same routing as the CLI: MLB codes go to baseball adapter, everything else soccer.
_BASEBALL_COMP_CODES = {"MLB", "MLB_SPRING"}


def _adapter_for_competition(code: str):
    """Pick the right adapter automatically based on the competition code."""
    sport = "baseball" if code.upper() in _BASEBALL_COMP_CODES else "soccer"
    return get_adapter(sport=sport)


# THE ADMIN PAGE REFUSES, PLAINLY, AND DOES NOT ROUTE (ARCHITECT 2026-11-25 18:46 ET, addendum 555 item 3, #1152,
# verbatim: "For a competition the admin page has no adapter for, its sync jobs print one line that names the
# competition and the command line that does the sync, and write nothing."). The codes the CLI's router
# (cli._sport_for_competition) sends to an adapter other than soccer's or baseball's, the only two the admin has, with
# the CLI's sport for each; tests/test_1152_admin_refuses.py holds this map equal to the CLI's router.
_NO_ADMIN_ADAPTER: dict[str, str] = {"NFL": "nfl", "NCAA": "nfl", "NHL": "nhl", "NBA": "basketball",
                                     "NCAAMB": "basketball", "ATP": "tennis", "WTA": "tennis"}

# The CLI command line that does each admin sync for each of those sports, read from the CLI and its adapters: None
# where no CLI command does it, because the sport's adapter has no such read or one that returns nothing (the
# american-football and hockey adapters' get_match_stats are "Phase 2+ ... not wired yet" and return []; the
# basketball and tennis adapters inherit DataAdapter.list_odds's []). "{c}" is the code, "{season}" the season option
# (always given where the CLI requires it), "{limit}" the limit option; "{window}" is tennis's required date window
# (cli._tennis_check_args: --date-from and --date-to, at most cli.TENNIS_MAX_WINDOW_DAYS days, no --seasons).
# Odds: the admin job's call is service.sync_odds(code, season, limit), which is the CLI's sync-odds for that one
# competition; the chains price NFL and NCAA books together with sync-odds-football, a wider read the line does not
# name.
# Tennis teams: the tour's players are stored from sync-matches' window read (cli._tennis_sync_matches, "THE PLAYERS
# FIRST, FROM THE SAME READ"); sync-teams for a tour has no window and reads the whole series, the season-wide read
# addendum 270 item 5 holds for the architect's block, so the line never names it.
_TENNIS_TEAMS = ("sync-matches --competition {c}{season}{window} (the tour's players are stored from its window read; "
                 "a season-wide read is held, addendum 270 item 5)")
_CLI_SYNC: dict[str, dict[str, str | None]] = {
    "sync-teams": {"nfl": "sync-teams --competition {c}{season}", "nhl": "sync-teams --competition {c}{season}",
                   "basketball": "sync-teams --competition {c}{season}", "tennis": _TENNIS_TEAMS},
    "sync-matches": {"nfl": "sync-matches --competition {c}{season}", "nhl": "sync-matches --competition {c}{season}",
                     "basketball": "sync-matches --competition {c}{season}",
                     "tennis": "sync-matches --competition {c}{season}{window}"},
    "sync-stats": dict.fromkeys(("nfl", "nhl", "basketball", "tennis")),
    "sync-odds": {"nfl": "sync-odds --competition {c}{season}{limit}",
                  "nhl": "sync-odds --competition {c}{season}{limit}", "basketball": None, "tennis": None},
    "sync-injuries": {"nfl": "sync-injuries --competition {c}{season}",
                      "nhl": "sync-injuries --competition {c}{season}", "basketball": None, "tennis": None},
    "sync-lineups": dict.fromkeys(("nfl", "nhl", "basketball", "tennis")),
    "sync-pitchers": dict.fromkeys(("nfl", "nhl", "basketball", "tennis")),
    "sync-players": dict.fromkeys(("nfl", "nhl", "basketball", "tennis")),
}

# The CLI's commands among these whose --season is required (click's required=True): the line always carries one.
_SEASON_REQUIRED = frozenset({"sync-stats", "sync-injuries"})


def _no_adapter_line(action: str, competition_code: str, *, season=None, seasons=0, limit=None) -> str | None:
    """The refusal's one line for a code the admin has no adapter for, else None. It names the competition and the
    CLI command line that does that sync for it, or says plainly that no CLI command does it; it is returned before any
    adapter, service or DB session is made, so nothing is written. The code is named as the store keys it (upper case,
    trimmed). Every one of these codes keeps an int-style season (CLAUDE.md, "Season strings"), so a season of another
    shape (the form's soccer-shaped default) is not echoed: YYYY stands in its place. A seasons form names --seasons
    and no --season, as the job would read it."""
    code = (competition_code or "").strip().upper()
    sport = _NO_ADMIN_ADAPTER.get(code)
    if sport is None:
        return None
    head = f"REFUSED: the admin page has no adapter for {code}; nothing written."
    cmd = _CLI_SYNC[action][sport]
    if cmd is None:
        return f"{head} No CLI command does {action} for {code} either: its adapter reads nothing for it."
    if sport != "tennis" and seasons and seasons > 0:
        season_opt = f" --seasons {seasons}"
    elif season not in (None, "") or action in _SEASON_REQUIRED:
        s = str(season or "").strip()
        season_opt = f" --season {s if (s.isdigit() and len(s) == 4) else 'YYYY'}"
    else:
        season_opt = ""
    limit_opt = f" --limit {limit}" if limit not in (None, "") else ""
    cmd = cmd.format(c=code, season=season_opt, limit=limit_opt, window=" --date-from YYYY-MM-DD --date-to YYYY-MM-DD")
    return f"{head} The sync is the CLI's: python cli.py {cmd}"


# --------------------------------------------------------------------------
# Job wrappers — each one matches a CLI command.
# Signatures take **kwargs so the runner's `job=` kwarg is absorbed.
# --------------------------------------------------------------------------


def _job_sync_competitions(*, sport: str = "soccer", **kwargs) -> str:
    """Sport defaults to soccer so existing callers don't break."""
    service = IngestionService(get_adapter(sport=sport))
    sport_enum = Sport.SOCCER if sport == "soccer" else Sport.MLB
    result = service.sync_competitions(sport_enum)
    return f"created={result.created} updated={result.updated} skipped={result.skipped}"


def _job_sync_teams(*, competition_code: str, season: str, **kwargs) -> str:
    if line := _no_adapter_line("sync-teams", competition_code, season=season):     # addendum 555 item 3
        return line
    from src.ingestion import sync_hold
    if sync_hold.is_held(competition_code):     # #921: the admin UI's job honors SP_SYNC_HOLD as the CLI step does
        return sync_hold.held_line(competition_code)
    service = IngestionService(_adapter_for_competition(competition_code))
    result = service.sync_teams(competition_code, season)
    out = f"created={result.created} updated={result.updated} skipped={result.skipped}"
    if result.names_kept:      # #764: never silent
        from src.ingestion.service import names_kept_line
        out += f" {names_kept_line(len(result.names_kept))}"
    if result.nfl_member_team_refused:      # addendum 542 item 1(a): "counted on its own receipt line"
        from src.ingestion.service import nfl_member_team_refused_line
        out += f" · {nfl_member_team_refused_line(result.nfl_member_team_refused)}"
    return out


def _job_sync_matches(
    *, competition_code: str, season: str | None, seasons: int, **kwargs
) -> str:
    if line := _no_adapter_line("sync-matches", competition_code, season=season, seasons=seasons):  # 555 item 3
        return line
    from src.ingestion import sync_hold
    if sync_hold.is_held(competition_code):     # #921: the admin UI's job honors SP_SYNC_HOLD as the CLI step does
        return sync_hold.held_line(competition_code)
    service = IngestionService(_adapter_for_competition(competition_code))
    is_mlb = competition_code.upper() in _BASEBALL_COMP_CODES
    job: Job = kwargs.get("job")  # type: ignore[assignment]
    if seasons > 0:
        current_year = utc_now_naive().year
        # Soccer seasons span two years (e.g. 2025/26); MLB seasons are single-year.
        # For soccer, we adjust by month — anything before July is "last season".
        if not is_mlb and utc_now_naive().month < 7:
            current_year -= 1
        totals = {"created": 0, "updated": 0, "skipped": 0}
        both = SyncResult()                          # addendum 292 item 3(c): the two lists over every season
        for offset in range(seasons):
            year = current_year - offset
            if is_mlb:
                season_str = str(year)
            else:
                season_str = f"{year}/{str(year + 1)[-2:]}"
            if job:
                job.append_log(f"→ {competition_code} {season_str}")
            r = service.sync_matches(competition_code, season=season_str)
            totals["created"] += r.created
            totals["updated"] += r.updated
            totals["skipped"] += r.skipped
            both.orientation_reversed += r.orientation_reversed
            both.teams_mismatch_refused += r.teams_mismatch_refused
            both.provider_id_collision += r.provider_id_collision
            both.provider_id_season_unknown += r.provider_id_season_unknown
            both.placeholder_filled += r.placeholder_filled              # addendum 500 Q1: never silent
            both.nfl_team_refused += r.nfl_team_refused
            # beside each listing id (527 item 1 (3)): padded to this season's count, so a short list never shifts
            # the next season's match ids onto the wrong listing ids
            n = len(r.nfl_team_refused)
            both.nfl_team_refused_match += (list(r.nfl_team_refused_match) + [None] * n)[:n]
            if job:
                job.append_log(
                    f"  created={r.created} updated={r.updated} skipped={r.skipped}"
                )
                if r.provider_id_collision:     # addendum 310 3(b); 312 item 2: creations only, when N > 0
                    job.append_log(f"  {provider_id_collision_line(r.provider_id_collision)}")
                if r.placeholder_filled:        # addendum 500 Q1: its own line, in the season's block, when N > 0
                    job.append_log(f"  {placeholder_filled_line(r.placeholder_filled)}")
                job.append_log(f"  {scores_by_team_line(r)}")
        return (
            f"created={totals['created']} updated={totals['updated']} "
            f"skipped={totals['skipped']} {scores_by_team_line(both)}{_collisions(both)}"
        )
    r = service.sync_matches(competition_code, season=season)
    # SCORES BY TEAM (ARCHITECT 2026-11-08, addendum 292 item 3(c), #876): the two counts with their match ids
    return f"created={r.created} updated={r.updated} skipped={r.skipped} {scores_by_team_line(r)}{_collisions(r)}"


def _collisions(r) -> str:
    """ARCHITECT 2026-11-09, addendum 310 item 3(b) (#902): the job summary names a new row created because the listed
    provider id was held only by a row of another season (addendum 312 item 2), and a listing refused because a season
    could not be compared, when there is one."""
    out = f" · {provider_id_collision_line(r.provider_id_collision)}" if r.provider_id_collision else ""
    if r.provider_id_season_unknown:
        out += f" · {season_unknown_line(r.provider_id_season_unknown)}"
    if r.placeholder_filled:                # addendum 500 Q1: "its own receipt line with the match ids"
        out += f" · {placeholder_filled_line(r.placeholder_filled)}"
    if r.nfl_team_refused:                      # addendum 500 Q9 and 3(a): the NFL-team refusal's count line
        out += f" · {nfl_team_refused_line(r.nfl_team_refused, r.nfl_team_refused_match)}"
    return out


def _job_sync_stats(*, competition_code: str, season: str, limit: int, **kwargs) -> str:
    if line := _no_adapter_line("sync-stats", competition_code, season=season, limit=limit):  # 555 item 3
        return line
    adapter = _adapter_for_competition(competition_code)
    service = IngestionService(adapter)
    from src.db.schema import Match, MatchStats, MatchStatus

    job: Job = kwargs.get("job")  # type: ignore[assignment]
    with session_scope() as s:
        comp = s.execute(
            select(Competition).where(Competition.code == competition_code)
        ).scalar_one_or_none()
        if not comp:
            return f"competition {competition_code} not in DB"

        match_q = select(Match).where(
            Match.competition_id == comp.id,
            Match.season == season,
            Match.status == MatchStatus.FINISHED,
        )
        matches = s.execute(match_q).scalars().all()
        matches = [m for m in matches if not m.stats][:limit]
        keys = [
            (m.id, (m.external_ids or {}).get(adapter.source_name)) for m in matches
        ]
        keys = [(mid, sid) for mid, sid in keys if sid]

    if not keys:
        return "nothing to fetch (no eligible matches)"

    if job:
        job.append_log(f"fetching stats for {len(keys)} matches")
    written = 0
    for match_id, source_id in keys:
        try:
            stats_list = adapter.get_match_stats(source_id)
        except Exception as e:
            if job:
                job.append_log(f"  ✗ match {match_id}: {e}")
            continue
        with session_scope() as s2:
            service.persist_match_stats(s2, match_id, stats_list, adapter.source_name)
        written += 1
        if job and written % 10 == 0:
            job.append_log(f"  ...{written}/{len(keys)} written")

    return f"wrote stats for {written} matches"


def _job_sync_odds(
    *, competition_code: str, season: str | None, limit: int, **kwargs
) -> str:
    """
    Pull odds for a competition. Soccer uses API-Football (per-match);
    MLB uses API-Baseball (per-day window) to fill the MLB Stats API gap.
    """
    if line := _no_adapter_line("sync-odds", competition_code, season=season, limit=limit):  # 555 item 3
        return line
    service = IngestionService(_adapter_for_competition(competition_code))
    if competition_code.upper() == "MLB":
        if not season:
            return "MLB requires season (year)"
        try:
            season_int = int(season)
        except ValueError:
            return f"Invalid MLB season {season!r}"
        r = service.sync_odds_mlb(season=season_int, days_ahead=7)
        return f"created={r.created} games={r.updated} skipped={r.skipped}"
    r = service.sync_odds(competition_code, season=season, limit=limit)
    from src.ingestion.service import odds_by_team_line, odds_mismatch_line
    # addendum 295 item 5(b): the swapped rows, listed; addendum 297 C(ii): the rows refused for a "mismatch" key, listed
    return (f"created={r.created} skipped={r.skipped} · {odds_by_team_line(r.orientation_swapped)} · "
            f"{odds_mismatch_line(r.orientation_mismatch_unpriced)}")


def _job_sync_injuries(*, competition_code: str, season: str, **kwargs) -> str:
    if line := _no_adapter_line("sync-injuries", competition_code, season=season):  # addendum 555 item 3
        return line
    if competition_code.upper() == "MLB":
        return ("not supported — API-Baseball has no /injuries endpoint, "
                "MLB Stats API doesn't either")
    service = IngestionService(_adapter_for_competition(competition_code))
    r = service.sync_injuries(competition_code, season=season)
    return f"created={r.created} skipped={r.skipped}"


def _job_sync_lineups(
    *, competition_code: str, season: str, limit: int, **kwargs
) -> str:
    """Phase 4: pull projected lineups for upcoming fixtures + confirmed lineups
    for matches within 20 minutes of kickoff. (Soccer only.)"""
    if line := _no_adapter_line("sync-lineups", competition_code, season=season, limit=limit):  # 555 item 3
        return line
    service = IngestionService(_adapter_for_competition(competition_code))
    job: Job = kwargs.get("job")  # type: ignore[assignment]
    r = service.sync_lineups(
        competition_code, season=season, limit=limit, on_log=job.append_log if job else None
    )
    return f"projected={r.created} confirmed={r.updated} skipped={r.skipped}"


def _job_train(*, sport: str = "soccer", **kwargs) -> str:
    from src.walters.training import train_fresh
    sport_enum = Sport.SOCCER if sport == "soccer" else Sport.MLB
    result = train_fresh(sport=sport_enum, notes="from admin UI")
    return f"trained {result.version} on {result.train_size} matches"


def _job_predict(*, competition_code: str, season: str, **kwargs) -> str:
    from src.walters.training import generate_predictions
    sport_enum = Sport.MLB if competition_code.upper() in _BASEBALL_COMP_CODES else Sport.SOCCER
    n = generate_predictions(competition_code, season, sport=sport_enum)
    return f"wrote {n} predictions"


def _job_evaluate(*, sport: str = "soccer", **kwargs) -> str:
    from src.walters.training import evaluate_finished
    sport_enum = Sport.SOCCER if sport == "soccer" else Sport.MLB
    n = evaluate_finished(sport=sport_enum)
    return f"evaluated {n} predictions"


def _job_improve(*, sport: str = "soccer", **kwargs) -> str:
    from src.walters.training import LegacyMlbImproveRefused, LegacySoccerImproveRefused, improve
    sport_enum = Sport.SOCCER if sport == "soccer" else Sport.MLB
    try:
        r = improve(sport=sport_enum)
    except (LegacySoccerImproveRefused, LegacyMlbImproveRefused) as e:
        return f"REFUSED: {e}"
    promoted = "PROMOTED" if r.promoted else "REJECTED"
    return f"candidate {r.candidate_version} {promoted}: {r.reasoning}"


def _job_sync_pitchers(
    *, competition_code: str, season: str, limit: int, **kwargs
) -> str:
    """Pull probable starting pitchers for upcoming MLB games."""
    if line := _no_adapter_line("sync-pitchers", competition_code, season=season, limit=limit):  # 555 item 3
        return line
    service = IngestionService(_adapter_for_competition(competition_code))
    job: Job = kwargs.get("job")  # type: ignore[assignment]
    r = service.sync_pitchers(
        competition_code, season=season, limit=limit,
        on_log=job.append_log if job else None,
    )
    return f"projected={r.created} confirmed={r.updated} skipped={r.skipped}"


def _job_sync_players(
    *, competition_code: str, season: str, **kwargs
) -> str:
    """Pull squad + season stats for every team in the competition."""
    if line := _no_adapter_line("sync-players", competition_code, season=season):  # addendum 555 item 3
        return line
    service = IngestionService(_adapter_for_competition(competition_code))
    job: Job = kwargs.get("job")  # type: ignore[assignment]
    r = service.sync_players(
        competition_code, season=season,
        on_log=job.append_log if job else None,
    )
    return f"new_players={r.created} teams_synced={r.updated} skipped={r.skipped}"


# Mapping from action name → (callable, friendly description)
# The form_keys list tells the UI which inputs to send.
ACTIONS: dict[str, dict] = {
    "sync-competitions": {
        "fn": _job_sync_competitions,
        "description": "Refresh competition list",
        "form_keys": ["sport"],
        "destructive": False,
        "sports": {"soccer", "baseball"},
    },
    "sync-teams": {
        "fn": _job_sync_teams,
        "description": "Refresh teams in a competition/season",
        "form_keys": ["competition_code", "season"],
        "destructive": False,
        "sports": {"soccer", "baseball"},
    },
    "sync-matches": {
        "fn": _job_sync_matches,
        "description": "Sync matches for a competition/season",
        "form_keys": ["competition_code", "season", "seasons"],
        "destructive": False,
        "sports": {"soccer", "baseball"},
    },
    "sync-stats": {
        "fn": _job_sync_stats,
        "description": "Pull per-match stats (slow, 1 API request each)",
        "form_keys": ["competition_code", "season", "limit"],
        "destructive": False,
        "sports": {"soccer", "baseball"},
    },
    "sync-odds": {
        "fn": _job_sync_odds,
        "description": "Pull bookmaker odds for upcoming fixtures (soccer + MLB)",
        "form_keys": ["competition_code", "season", "limit"],
        "destructive": False,
        "sports": {"soccer", "baseball"},
    },
    "sync-injuries": {
        "fn": _job_sync_injuries,
        "description": "Refresh team injury lists (soccer only — MLB has no data source)",
        "form_keys": ["competition_code", "season"],
        "destructive": False,
        "sports": {"soccer"},
    },
    "sync-lineups": {
        "fn": _job_sync_lineups,
        "description": "Pull projected/confirmed lineups for upcoming fixtures",
        "form_keys": ["competition_code", "season", "limit"],
        "destructive": False,
        "sports": {"soccer"},
    },
    "sync-players": {
        "fn": _job_sync_players,
        "description": "Refresh full squads + season stats for power-rating computation",
        "form_keys": ["competition_code", "season"],
        "destructive": False,
        "sports": {"soccer"},
    },
    "sync-pitchers": {
        "fn": _job_sync_pitchers,
        "description": "Pull probable starting pitchers for upcoming games",
        "form_keys": ["competition_code", "season", "limit"],
        "destructive": False,
        "sports": {"baseball"},
    },
    "train": {
        "fn": _job_train,
        "description": "Train a fresh model from all historical data",
        "form_keys": ["sport"],
        "destructive": False,
        "sports": {"soccer", "baseball"},
    },
    "predict": {
        "fn": _job_predict,
        "description": "Generate predictions for upcoming fixtures",
        "form_keys": ["competition_code", "season"],
        "destructive": False,
        "sports": {"soccer", "baseball"},
    },
    "evaluate": {
        "fn": _job_evaluate,
        "description": "Score finished predictions",
        "form_keys": ["sport"],
        "destructive": False,
        "sports": {"soccer", "baseball"},
    },
    "improve": {
        "fn": _job_improve,
        "description": "Refused for both sports (soccer #209, MLB addendum 736 item 2): the job says why, runs nothing",
        "form_keys": ["sport"],
        "destructive": False,
        "sports": {"soccer", "baseball"},
    },
}


# --------------------------------------------------------------------------
# Routes
# --------------------------------------------------------------------------


@router.get("", response_class=HTMLResponse)
async def admin_page(request: Request):
    """The main admin page with action buttons and recent jobs feed."""
    from src.web.dependencies import resolve_sport, sport_for_competition
    from src.db.schema import Sport

    templates = request.state.templates
    active_sport = resolve_sport(request)  # "soccer" or "baseball"
    sport_enum = Sport.SOCCER if active_sport == "soccer" else Sport.MLB

    # Competitions for the dropdowns — filter to active sport so MLB users
    # don't see PL in their dropdown when running sync-pitchers, etc.
    with session_scope() as s:
        comps = list(
            s.execute(
                select(Competition)
                .where(Competition.sport == sport_enum)
                .order_by(Competition.area, Competition.name)
            ).scalars()
        )
        comps_dicts = [
            {"code": c.code, "name": c.name, "area": c.area} for c in comps
        ]

    # Filter actions to those applicable to the active sport
    visible_actions = {
        name: meta for name, meta in ACTIONS.items()
        if active_sport in meta.get("sports", {"soccer", "baseball"})
    }

    recent_jobs = [j.as_dict() for j in runner.list_recent(limit=15)]

    return templates.TemplateResponse(
        request,
        "admin.html",
        {
            "comps": comps_dicts,
            "actions": visible_actions,
            "active_sport": active_sport,
            "recent_jobs": recent_jobs,
            "current_year": utc_now_naive().year,
        },
    )


@router.post("/jobs/{action_name}")
async def submit_job(
    action_name: str,
    request: Request,
    competition_code: str | None = Form(default=None),
    season: str | None = Form(default=None),
    seasons: int | None = Form(default=None),
    limit: int | None = Form(default=None),
    sport: str | None = Form(default=None),
    confirm: str | None = Form(default=None),
):
    """Submit a background job. Returns the job's status partial for HTMX swap."""
    action = ACTIONS.get(action_name)
    if action is None:
        raise HTTPException(status_code=404, detail=f"Unknown action {action_name}")

    if action.get("destructive") and confirm != "yes":
        raise HTTPException(
            status_code=400,
            detail="This action is destructive; confirmation required.",
        )

    kwargs: dict = {}
    for key in action["form_keys"]:
        val = locals().get(key)
        if val in (None, ""):
            raise HTTPException(status_code=400, detail=f"Missing field: {key}")
        kwargs[key] = val

    job = runner.submit(
        name=action_name,
        description=_format_description(action, kwargs),
        fn=action["fn"],
        **kwargs,
    )

    templates = request.state.templates
    return templates.TemplateResponse(
        request,
        "partials/job_card.html",
        {"job": job.as_dict()},
    )


@router.get("/jobs/{job_id}")
async def job_status(job_id: str, request: Request):
    """Return the job's status partial. Polled by HTMX every couple seconds."""
    job = runner.get(job_id)
    if job is None:
        raise HTTPException(status_code=404, detail=f"Job {job_id} not found")
    templates = request.state.templates
    return templates.TemplateResponse(
        request,
        "partials/job_card.html",
        {"job": job.as_dict()},
    )


@router.get("/jobs")
async def list_jobs(request: Request):
    """Return the recent jobs feed partial."""
    templates = request.state.templates
    return templates.TemplateResponse(
        request,
        "partials/job_feed.html",
        {"recent_jobs": [j.as_dict() for j in runner.list_recent(limit=15)]},
    )


def _format_description(action: dict, kwargs: dict) -> str:
    base = action["description"]
    if kwargs:
        parts = [f"{k}={v}" for k, v in kwargs.items()]
        return f"{base} ({', '.join(parts)})"
    return base
