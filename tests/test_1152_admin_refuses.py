"""#1152: the admin page refuses, plainly, and does not route.

ARCHITECT 2026-11-25 18:46 ET, addendum 555 item 3, verbatim: "DEV 1 — #1152, RULED: THE ADMIN PAGE REFUSES, PLAINLY,
AND DOES NOT ROUTE. For a competition the admin page has no adapter for, its sync jobs print one line that names the
competition and the command line that does the sync, and write nothing. Turning seven jobs that raise into seven that
write, with a season string the store does not use, is not a fix; a clean refusal is."

#1152's own test, from its body: "an admin job for NCAA with the real router, not a monkeypatched one". Here the
admin's router is the real one; get_adapter and IngestionService are replaced only by traps that fail the test if a
refused job reaches them.
"""
from __future__ import annotations

import inspect
import re

import pytest
from sqlalchemy import func, select

import cli
from src.db.database import session_scope
from src.db.schema import Competition, Match, Team
from src.web.routes import admin
from tests.test_match_series_fields import fresh_db  # noqa: F401

REFUSED = ("NFL", "NCAA", "NHL", "NBA", "NCAAMB", "ATP", "WTA")
SPORT = {"NFL": "nfl", "NCAA": "nfl", "NHL": "nhl", "NBA": "basketball", "NCAAMB": "basketball", "ATP": "tennis",
         "WTA": "tennis"}
WINDOW = " --date-from YYYY-MM-DD --date-to YYYY-MM-DD"
HEAD = "REFUSED: the admin page has no adapter for {c}; nothing written."

# (admin job, its action, the form's kwargs)
JOBS = [
    (admin._job_sync_teams, "sync-teams", {"season": "2026"}),
    (admin._job_sync_matches, "sync-matches", {"season": "2026", "seasons": 0}),
    (admin._job_sync_stats, "sync-stats", {"season": "2026", "limit": 50}),
    (admin._job_sync_odds, "sync-odds", {"season": None, "limit": 20}),
    (admin._job_sync_injuries, "sync-injuries", {"season": "2026"}),
    (admin._job_sync_lineups, "sync-lineups", {"season": "2026", "limit": 20}),
    (admin._job_sync_pitchers, "sync-pitchers", {"season": "2026", "limit": 30}),
    (admin._job_sync_players, "sync-players", {"season": "2026"}),
]

# The command line each (action, sport) names for the JOBS kwargs, written out by hand from cli.py and the adapters;
# None: no CLI command does it (the sport's adapter has no such read, or one that returns nothing), and the line says so.
TENNIS_TEAMS = ("sync-matches --competition {c} --season 2026" + WINDOW + " (the tour's players are stored from its "
                "window read; a season-wide read is held, addendum 270 item 5)")
EXPECTED = {
    ("sync-teams", "nfl"): "sync-teams --competition {c} --season 2026",
    ("sync-teams", "nhl"): "sync-teams --competition {c} --season 2026",
    ("sync-teams", "basketball"): "sync-teams --competition {c} --season 2026",
    ("sync-teams", "tennis"): TENNIS_TEAMS,
    ("sync-matches", "nfl"): "sync-matches --competition {c} --season 2026",
    ("sync-matches", "nhl"): "sync-matches --competition {c} --season 2026",
    ("sync-matches", "basketball"): "sync-matches --competition {c} --season 2026",
    ("sync-matches", "tennis"): "sync-matches --competition {c} --season 2026" + WINDOW,
    ("sync-odds", "nfl"): "sync-odds --competition {c} --limit 20",
    ("sync-odds", "nhl"): "sync-odds --competition {c} --limit 20",
    ("sync-odds", "basketball"): None, ("sync-odds", "tennis"): None,
    ("sync-injuries", "nfl"): "sync-injuries --competition {c} --season 2026",
    ("sync-injuries", "nhl"): "sync-injuries --competition {c} --season 2026",
    ("sync-injuries", "basketball"): None, ("sync-injuries", "tennis"): None,
}
for _a in ("sync-stats", "sync-lineups", "sync-pitchers", "sync-players"):
    EXPECTED.update({(_a, s): None for s in ("nfl", "nhl", "basketball", "tennis")})


def _expected(action, code):
    cmd = EXPECTED[(action, SPORT[code])]
    if cmd is None:
        return f"{HEAD.format(c=code)} No CLI command does {action} for {code} either: its adapter reads nothing for it."
    return f"{HEAD.format(c=code)} The sync is the CLI's: python cli.py {cmd.format(c=code)}"


@pytest.fixture
def traps(fresh_db, monkeypatch):
    """The real router stays; anything a refused job must not reach fails the test."""
    monkeypatch.setattr(admin, "get_adapter", lambda **k: pytest.fail(f"a refused job built an adapter: {k}"))
    monkeypatch.setattr(admin, "IngestionService", lambda *a, **k: pytest.fail("a refused job built a service"))
    monkeypatch.delenv("SP_SYNC_HOLD", raising=False)


def _counts():
    with session_scope() as s:
        return tuple(s.execute(select(func.count()).select_from(t)).scalar_one() for t in (Competition, Team, Match))


def _candidate_codes():
    """Every upper-case quoted token in cli.py and src/ (competition codes among them), for the behaviour check."""
    from pathlib import Path
    root = Path(cli.__file__).resolve().parent
    text = (root / "cli.py").read_text() + "".join(p.read_text() for p in (root / "src").rglob("*.py"))
    return set(re.findall(r"""["']([A-Z][A-Z0-9_]{1,11})["']""", text))


def test_the_refused_map_is_exactly_the_cli_routers_other_adapters():
    """The admin's map is the CLI router's: by behaviour, over every code-shaped token in the code base, a code is in
    the map exactly when cli._sport_for_competition sends it to an adapter other than soccer's or baseball's, and the
    map's sport is the router's. A sport added to the CLI's router fails this test until the admin refuses it too (or
    gains its adapter by its own ruling)."""
    codes = _candidate_codes() | set(REFUSED)
    assert len(codes) > 100
    for code in codes:
        routed = cli._sport_for_competition(code)
        assert (routed not in ("soccer", "baseball")) == (code in admin._NO_ADMIN_ADAPTER), code
    for code, sport in admin._NO_ADMIN_ADAPTER.items():
        assert sport == cli._sport_for_competition(code) == SPORT[code], code
    assert set(admin._NO_ADMIN_ADAPTER) == set(REFUSED)
    for code in ("PL", "CL", "UNL", "WC", "MLB", "MLB_SPRING"):
        assert admin._no_adapter_line("sync-teams", code, season="2026") is None, code


@pytest.mark.parametrize("code", REFUSED)
@pytest.mark.parametrize("job, action, kw", JOBS, ids=[j[1] for j in JOBS])
def test_every_sync_job_refuses_with_one_line_and_writes_nothing(traps, code, job, action, kw):
    before = _counts()
    out = job(competition_code=code, **kw)
    assert out == _expected(action, code)
    assert "\n" not in out                                                      # one line
    assert _counts() == before                                                  # nothing written


def test_the_code_is_named_as_the_store_keys_it_and_the_seasons_form_names_seasons(traps):
    """A lower-case or padded code is refused under the stored code (IngestionService._get_competition compares it
    exactly); the seasons form names --seasons and no --season, as the job reads it."""
    out = admin._job_sync_matches(competition_code=" ncaa ", season="2026", seasons=2)
    assert out == (f"{HEAD.format(c='NCAA')} The sync is the CLI's: python cli.py sync-matches --competition NCAA "
                   "--seasons 2")


@pytest.mark.parametrize("season", ["2026/27", "26", "", None, "2026-27"])
def test_a_season_the_store_does_not_use_is_not_echoed(traps, season):
    """Every refused code keeps an int-style season; the form's default (2026/27) or any other shape is replaced by
    YYYY, and a command whose --season is required carries YYYY when none is given."""
    teams = admin._job_sync_teams(competition_code="NFL", season=season)
    stats = admin._job_sync_injuries(competition_code="NHL", season=season)
    assert season is None or season == "" or teams.endswith("sync-teams --competition NFL --season YYYY"), teams
    if season in (None, ""):
        assert teams.endswith("sync-teams --competition NFL"), teams
    assert stats.endswith("sync-injuries --competition NHL --season YYYY"), stats   # --season required: YYYY
    odds = admin._job_sync_odds(competition_code="NFL", season=season, limit=0)
    assert odds.endswith("sync-odds --competition NFL" + (" --season YYYY" if season else "") + " --limit 0"), odds
    assert "2026/27" not in teams + stats + odds


def test_tennis_matches_names_the_window_and_no_seasons(traps):
    out = admin._job_sync_matches(competition_code="ATP", season=None, seasons=3)
    assert out.endswith("python cli.py sync-matches --competition ATP" + WINDOW), out


def _parse(line):
    """The command line the refusal names, parsed by the CLI's own click command (never run). Placeholders become
    values of their shape."""
    import shlex
    from datetime import date, timedelta
    argv = shlex.split(line.split("python cli.py ", 1)[1].split(" (", 1)[0].replace("YYYY-MM-DD", "@D").replace("YYYY", "2026"))
    d0 = date(2026, 12, 18)
    days = iter([d0.isoformat(), (d0 + timedelta(days=6)).isoformat()])
    argv = [next(days) if a == "@D" else a for a in argv]
    cmd = cli.cli.commands[argv[0]]
    ctx = cmd.make_context(argv[0], argv[1:])
    return argv[0], ctx.params


FORMS = [{"season": s, "seasons": n, "limit": lim} for s in (None, "", "2026", "2026/27") for n in (0, 2)
         for lim in (None, 0, 20)]


@pytest.mark.parametrize("code", REFUSED)
@pytest.mark.parametrize("job, action, kw", JOBS, ids=[j[1] for j in JOBS])
def test_the_named_command_line_parses_in_the_cli_and_carries_the_code(traps, code, job, action, kw):
    """Each named line, over every form the admin can give (season empty, a year or soccer-shaped; seasons 0 or N;
    limit none, 0 or N), is one the CLI's own parser takes (required options present, no unknown option), for the
    competition named; tennis's passes the tennis path's own argument checks."""
    params_of = inspect.signature(job).parameters
    for form in FORMS:
        out = job(competition_code=code, **{k: v for k, v in form.items() if k in params_of})
        assert out.startswith(HEAD.format(c=code)) and "\n" not in out, (form, out)
        if EXPECTED[(action, SPORT[code])] is None:
            assert "The sync is the CLI's" not in out, out
            continue
        name, params = _parse(out)
        assert params["competition_code"] == code, (form, out)
        assert "2026/27" not in out, out
        if SPORT[code] == "tennis":
            assert name == "sync-matches" and params["seasons"] == 0, out
            cli._tennis_check_args(code, params["season"], params["seasons"], params["date_from"], params["date_to"])


def _reads(cls, name):
    """True when the adapter reads something for this method: a class of its own (before DataAdapter in its MRO)
    defines it with a body other than a bare `return []`."""
    from src.adapters.base import DataAdapter
    owner = next((c for c in cls.__mro__ if name in vars(c)), None)
    if owner is None or owner is DataAdapter or owner is object:
        return False
    body = inspect.getsource(getattr(cls, name)).splitlines()[1:]
    code = [x.split("#")[0].strip() for x in body]
    return [x for x in code if x] != ["return []"]


def test_the_line_names_a_command_exactly_where_the_adapter_reads():
    """Where the line names a command, the sport's adapter reads something for that action; where it says no CLI
    command does it, the adapter has no such read of its own or one that is a bare `return []` (american football's
    and hockey's stats, "Phase 2+ ... not wired yet"; basketball's and tennis's). The admin's actions and the adapter
    method each calls."""
    from src.adapters import registry
    from src.adapters.base import DataAdapter
    method = {"sync-teams": "list_teams", "sync-matches": "list_matches", "sync-stats": "get_match_stats",
              "sync-odds": "list_odds", "sync-injuries": "list_injuries", "sync-lineups": "list_lineup_confirmed",
              "sync-pitchers": "get_probable_pitchers", "sync-players": "list_players"}
    for (action, sport), cmd in EXPECTED.items():
        cls = registry._REGISTRY[registry.DEFAULT_FOR_SPORT[sport]]
        assert issubclass(cls, DataAdapter)
        assert _reads(cls, method[action]) == (cmd is not None), (action, sport)
    # the stand-in readers are real: the soccer adapter reads lineups and players, MLB's pitchers
    assert _reads(registry._REGISTRY[registry.DEFAULT_FOR_SPORT["soccer"]], "list_lineup_confirmed")
    assert _reads(registry._REGISTRY[registry.DEFAULT_FOR_SPORT["baseball"]], "get_probable_pitchers")


def test_the_refusal_comes_before_the_hold_and_before_any_session(traps, monkeypatch):
    """A refused code builds nothing even when it is also held, and opens no DB session (the stats job's first read)."""
    monkeypatch.setenv("SP_SYNC_HOLD", "NCAA")
    monkeypatch.setattr(admin, "session_scope", lambda: pytest.fail("a refused job opened a session"))
    assert admin._job_sync_teams(competition_code="NCAA", season="2026").startswith("REFUSED: ")
    assert admin._job_sync_stats(competition_code="NCAA", season="2026", limit=5).startswith("REFUSED: ")
    assert admin._job_sync_matches(competition_code="NCAA", season="2026", seasons=0).startswith("REFUSED: ")
    assert admin._job_sync_matches(competition_code="NCAA", season=None, seasons=2).startswith("REFUSED: ")


def test_a_routed_code_is_not_refused_and_reaches_its_adapter(monkeypatch):
    """PL and MLB keep the admin's own routing: the job builds its adapter, as before."""
    monkeypatch.delenv("SP_SYNC_HOLD", raising=False)
    built = []

    class Stop(Exception):
        pass

    def _adapter(**k):
        built.append(k["sport"])
        raise Stop

    monkeypatch.setattr(admin, "get_adapter", _adapter)
    for code, sport in (("PL", "soccer"), ("MLB", "baseball")):
        with pytest.raises(Stop):
            admin._job_sync_teams(competition_code=code, season="2026")
        assert built[-1] == sport
