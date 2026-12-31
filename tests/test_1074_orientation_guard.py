"""THE ORIENTATION GUARD (#1074). ARCHITECT 2026-12-03 08:38 ET, addendum 636 item 2, verbatim in part: "On the two
model paths of 635 item 1(b), the production predict and the expansion shadow: a game still to play that carries the
mark, reversed or mismatch, is not priced; it is counted and named by id on the console with the reason, and the shadow
file lists it as missing with that reason. Nothing is flipped and the stored row is not touched. Tests on synthetic rows
for each path and each mark." Addendum 642 item 1 (13:58 ET), in part: the guard sits "in the shared soccer predict
function"; Q1(i) "the predict skips the game and names on the console each marked game that still holds a Prediction
row, with the row's id"; Q1(ii) "the grade passes over a game that carries the mark when it is graded, counts it and
names it by id"; Q5 one reason per mark.

Synthetic rows on throwaway SQLite files only (tests/test_record_vs_close.py iso_db; the shadow's world from
tests/test_leagues_export.py and tests/test_leagues_window.py, its registry a tmp file)."""
from __future__ import annotations

from datetime import datetime, timedelta
from pathlib import Path
from types import SimpleNamespace

import pytest
from click.testing import CliRunner

from src.db.schema import MatchStatus, Result, Sport
from src.ingestion.score_orientation import MISMATCH, PROVIDER_ORIENTATION_KEY, REVERSED
from src.walters import soccer_expansion as sx
from src.walters import training as tr
from tests.test_leagues_export import _export, _iso_has_no_ticker_column  # noqa: F401  (an autouse fixture)
from tests.test_leagues_export import _world as _shadow_world
from tests.test_leagues_window import AT, FROZEN, REG, _game, _priors, _teams, decl, ledger  # noqa: F401
from tests.test_record_vs_close import _comp, iso_db  # noqa: F401  (a fixture: a throwaway SQLite, cwd = tmp_path)
from tests.test_record_vs_close import _game as _graded_game

MARKS = [(REVERSED, "orientation_reversed"), (MISMATCH, "orientation_mismatch")]
ROOT = Path(__file__).resolve().parent.parent
SEASON = "2026/27"
KICK = datetime(2026, 11, 8, 15, 0)


@pytest.fixture(autouse=True)
def _drained():
    tr.take_orientation_receipts()
    yield
    tr.take_orientation_receipts()


def _mark(mid, value):
    """The upsert's own write of the key, as a stored row carries it (a reassignment: the column is plain JSON)."""
    from src.db.database import session_scope
    from src.db.schema import Match
    with session_scope() as s:
        m = s.get(Match, mid)
        m.external_ids = {**(m.external_ids or {}), PROVIDER_ORIENTATION_KEY: value}


def _row(mid):
    from src.db.database import session_scope
    from src.db.schema import Match
    with session_scope() as s:
        m = s.get(Match, mid)
        return (m.status, dict(m.external_ids or {}), m.home_team_id, m.away_team_id, m.utc_date)


# ============================================================================================ the predict --

def _pl_world(n_fixtures=3):
    """A PL world: 12 finished games, `n_fixtures` scheduled ones (provider ids 1001...), a v22 production model.
    Returns the fixtures' ids in kickoff order (tests/test_pl_availability.py's _world, widened)."""
    from src.db.database import session_scope
    from src.db.schema import Competition, Match, ModelVersion, Team
    with session_scope() as s:
        comp = Competition(sport=Sport.SOCCER, code="PL", name="PL", area="X", type="LEAGUE")
        s.add(comp)
        teams = [Team(sport=Sport.SOCCER, name=f"OG {n}") for n in ("Alpha", "Beta", "Gamma", "Delta")]
        s.add_all(teams)
        s.flush()
        a, b, g, d = (t.id for t in teams)
        t0 = datetime(2026, 8, 16, 15, 0)
        res = [(a, b, 2, 1), (g, d, 1, 1), (b, g, 0, 2), (d, a, 1, 3), (a, g, 1, 0), (b, d, 2, 2),
               (g, a, 1, 1), (d, b, 0, 1), (b, a, 1, 1), (d, g, 2, 1), (g, b, 3, 0), (a, d, 2, 0)]
        for i, (h, aw, hs, as_) in enumerate(res):
            s.add(Match(sport=Sport.SOCCER, competition_id=comp.id, season=SEASON, utc_date=t0 + timedelta(days=4 * i),
                        status=MatchStatus.FINISHED, home_team_id=h, away_team_id=aw, home_score=hs, away_score=as_))
        fx = []
        for i, (h, aw) in enumerate([(a, b), (g, d), (b, g)][:n_fixtures]):
            m = Match(sport=Sport.SOCCER, competition_id=comp.id, season=SEASON, utc_date=KICK + timedelta(days=i),
                      status=MatchStatus.SCHEDULED, home_team_id=h, away_team_id=aw,
                      external_ids={"api_football": str(1001 + i)})
            s.add(m)
            fx.append(m)
        s.add(ModelVersion(sport=Sport.SOCCER, model_family="soccer_elo_poisson", version="v22", status="production",
                           parameters={"elo": {"league": {"ratings": {a: 1610.0, b: 1540.0, g: 1580.0, d: 1520.0}},
                                               "cup": {"ratings": {}}},
                                       "team_to_league": {a: "PL", b: "PL", g: "PL", d: "PL"},
                                       "contexts": {}, "poisson": {"dixon_coles_rho": -0.1}}))
        s.flush()
        return [m.id for m in fx]


def _predictions():
    from src.db.database import session_scope
    from src.db.schema import Prediction
    with session_scope() as s:
        return {p.id: (p.match_id, p.model_version, p.home_win_prob, p.draw_prob, p.away_win_prob)
                for p in s.query(Prediction).all()}


def _warnings(caplog):
    return [r.getMessage() for r in caplog.records if r.name == tr.__name__ and r.levelname == "WARNING"]


@pytest.mark.parametrize("value, reason", MARKS)
def test_predict_a_marked_game_is_not_priced_and_is_named_with_its_reason(iso_db, caplog, value, reason):
    clean, marked, other = _pl_world()
    _mark(marked, value)
    before = _row(marked)
    n = tr._generate_predictions_soccer("PL", SEASON, model_version="v22")
    assert n == 2
    assert {v[0] for v in _predictions().values()} == {clean, other}
    line = f"predict_orientation_held 1 ({reason} 1: {marked})"
    assert tr.take_orientation_receipts() == [line, "predict_orientation_held_rows 0"]
    assert line in _warnings(caplog)
    assert _row(marked) == before                                   # nothing flipped, the row untouched


def test_predict_both_marks_one_line_each_reason_in_order(iso_db):
    clean, rev, mis = _pl_world()
    _mark(mis, MISMATCH)
    _mark(rev, REVERSED)
    assert tr._generate_predictions_soccer("PL", SEASON, model_version="v22") == 1
    assert {v[0] for v in _predictions().values()} == {clean}
    assert tr.take_orientation_receipts()[0] == (
        f"predict_orientation_held 2 (orientation_reversed 1: {rev} · orientation_mismatch 1: {mis})")


@pytest.mark.parametrize("value, reason", MARKS)
def test_predict_a_marked_game_keeps_its_earlier_row_and_names_it(iso_db, value, reason):
    """642 Q1(i): the earlier Prediction row is named with its id; nothing is deleted (the export's withholding is
    DEV 2's, 642 item 2)."""
    from src.db.database import session_scope
    from src.db.schema import Prediction
    clean, marked, _ = _pl_world()
    with session_scope() as s:
        old = Prediction(match_id=marked, model_version="v21", home_win_prob=0.5, draw_prob=0.3, away_win_prob=0.2)
        s.add(old)
        s.flush()
        old_id = old.id
    _mark(marked, value)
    tr._generate_predictions_soccer("PL", SEASON, model_version="v22")
    rows = _predictions()
    assert rows[old_id] == (marked, "v21", 0.5, 0.3, 0.2)            # the same row, the same figures
    assert [k for k, v in rows.items() if v[0] == marked] == [old_id]
    assert tr.take_orientation_receipts() == [
        f"predict_orientation_held 1 ({reason} 1: {marked})",
        f"predict_orientation_held_rows 1: match {marked} prediction {old_id} (v21)"]


def test_predict_the_refresh_of_one_marked_game_writes_nothing_and_names_it(iso_db):
    """The web refresh's path (only_match_id): 0 written, the game named, no raise."""
    _, marked, _ = _pl_world()
    _mark(marked, MISMATCH)
    assert tr.generate_predictions("PL", SEASON, model_version="v22", only_match_id=marked) == 0
    assert _predictions() == {}
    assert tr.take_orientation_receipts()[0] == f"predict_orientation_held 1 (orientation_mismatch 1: {marked})"


def test_predict_no_mark_prints_the_zero_line_and_warns_nothing(iso_db, caplog):
    _pl_world()
    assert tr._generate_predictions_soccer("PL", SEASON, model_version="v22") == 3
    assert tr.take_orientation_receipts() == ["predict_orientation_held 0"]
    assert not [w for w in _warnings(caplog) if "orientation" in w]


def test_predict_report_only_mode_is_unchanged(iso_db):
    """The report-only mode (the cup exam, cup_coeff) writes nothing and is not the production predict: unchanged."""
    _, marked, _ = _pl_world()
    _mark(marked, REVERSED)
    rows = tr._generate_predictions_soccer("PL", SEASON, model_version="v22", include_finished=True)
    assert marked in {r["match_id"] for r in rows}
    assert tr.take_orientation_receipts() == []
    assert _predictions() == {}


def test_the_predict_command_prints_the_held_lines_plain(iso_db):
    from cli import cli
    clean, marked, _ = _pl_world()
    _mark(marked, REVERSED)
    out = CliRunner().invoke(cli, ["predict", "--sport", "soccer", "--competition", "PL", "--season", SEASON,
                                   "--version", "v22"])
    assert out.exit_code == 0, out.output
    lines = out.output.splitlines()
    assert f"predict_orientation_held 1 (orientation_reversed 1: {marked})" in lines
    assert "predict_orientation_held_rows 0" in lines
    assert tr.take_orientation_receipts() == []                      # read once and cleared


def test_the_held_lines_are_not_read_as_sync_lines(monkeypatch):
    """deploy/hosting/sp_run reads every step's output with the sync regexes: the guard's names are its own. The lines
    are the ones the guard's own helpers build, plus the shadow command's form."""
    monkeypatch.syspath_prepend(str(ROOT / "deploy" / "hosting"))
    import sp_run
    held = {"orientation_reversed": ["5"], "orientation_mismatch": ["7"]}
    graded = {"orientation_reversed": {5: [9]}, "orientation_mismatch": {7: [10, 11]}}
    with tr.orientation_echoed():
        tr._orientation_grade_line(Sport.SOCCER, graded)
    lines = [tr._held_line("predict_orientation_held", held), tr._held_line("predict_orientation_held", {}),
             "predict_orientation_held_rows 1: match 5 prediction 9 (v21)", *tr.take_orientation_receipts(),
             "    not priced: match 5 · kickoff 2027-03-06T16:00:00 · orientation_reversed (#1074: the provider's "
             "mark; the row untouched)"]
    assert lines[3].startswith("evaluate_orientation_held 2 (") and len(lines) == 5
    for line in lines:
        assert not any(rx.search(line) for rx in sp_run._SYNC_LINES), line
        assert not line.startswith("SP-PAGE")


def test_one_set_of_reason_names_on_both_paths():
    assert sx.ORIENTATION_REASONS == tr.ORIENTATION_REASONS
    assert set(sx.ORIENTATION_REASONS) <= {k for k, _ in sx.MISSING_REASONS}


def test_inside_orientation_echoed_no_warning_copy_is_logged(iso_db, caplog):
    """The CLI prints the lines itself: inside orientation_echoed() they are kept, not also logged."""
    _, marked, _ = _pl_world()
    _mark(marked, REVERSED)
    with tr.orientation_echoed():
        tr._generate_predictions_soccer("PL", SEASON, model_version="v22")
    assert not [w for w in _warnings(caplog) if "orientation" in w]
    assert tr.take_orientation_receipts()[0] == f"predict_orientation_held 1 (orientation_reversed 1: {marked})"


def test_the_predict_command_when_every_game_is_held_names_the_guard_not_strengths(iso_db):
    from cli import cli
    ids = _pl_world()
    for mid in ids:
        _mark(mid, MISMATCH)
    out = CliRunner().invoke(cli, ["predict", "--sport", "soccer", "--competition", "PL", "--season", SEASON,
                                   "--version", "v22"])
    assert out.exit_code == 0, out.output
    assert f"predict_orientation_held 3 (orientation_mismatch 3: {', '.join(map(str, ids))})" in out.output.splitlines()
    assert "held by the orientation guard" in out.output and "Likely cause" not in out.output
    assert _predictions() == {}


# ============================================================================================== the grade --

def _grade_world(*marks, sport=Sport.SOCCER):
    """One finished, ungraded game per entry of `marks` (None: unmarked), each with a prediction. Returns
    [(match id, prediction id)]."""
    from src.db.database import session_scope
    from src.db.schema import Match, Prediction
    out = []
    with session_scope() as s:
        c = _comp(s, sport, "PL" if sport == Sport.SOCCER else "MLB")
        for i, value in enumerate(marks):
            ko = datetime(2026, 11, 1, 15, 0) + timedelta(days=i)
            if sport == Sport.SOCCER:
                mid = _graded_game(s, c, sport, f"g{i}", ko, 2, 1, None, priced=False, three=(0.5, 0.3, 0.2),
                                   season=SEASON, outcome=False)
            else:
                mid = _graded_game(s, c, sport, f"g{i}", ko, 5, 3, 0.6, priced=False, outcome=False)
            m = s.get(Match, mid)
            m.full_time_result = Result.HOME
            if value is not None:
                m.external_ids = {**(m.external_ids or {}), PROVIDER_ORIENTATION_KEY: value}
            s.flush()
            (pid,) = s.query(Prediction.id).filter_by(match_id=mid).one()
            out.append((mid, pid))
    return out


def _outcomes():
    from src.db.database import session_scope
    from src.db.schema import Prediction, PredictionOutcome
    with session_scope() as s:
        return sorted(p.match_id for p in s.query(Prediction).join(PredictionOutcome).all())


def test_grade_passes_over_marked_games_counts_and_names_them_every_run(iso_db, caplog):
    (clean, _), (rev, prev), (mis, pmis) = _grade_world(None, REVERSED, MISMATCH)
    before = _predictions()
    rows_before = {m: _row(m) for m in (rev, mis)}
    assert tr.evaluate_finished(sport=Sport.SOCCER) == 1
    assert _outcomes() == [clean]
    line = (f"evaluate_orientation_held 2 (orientation_reversed 1: {rev} (prediction {prev}) · "
            f"orientation_mismatch 1: {mis} (prediction {pmis}))")
    assert tr.take_orientation_receipts() == [line]
    assert line in _warnings(caplog)
    assert tr.evaluate_finished(sport=Sport.SOCCER) == 0                # never graded while marked
    assert tr.take_orientation_receipts() == [line]                     # named again
    assert _predictions() == before                                     # nothing deleted
    assert _row(rev) == rows_before[rev] and _row(mis) == rows_before[mis]   # nothing flipped or touched


@pytest.mark.parametrize("value, reason", MARKS)
def test_grade_each_mark_alone(iso_db, value, reason):
    ((mid, pid),) = _grade_world(value)
    assert tr.evaluate_finished(sport=Sport.SOCCER) == 0
    assert _outcomes() == []
    assert tr.take_orientation_receipts() == [f"evaluate_orientation_held 1 ({reason} 1: {mid} (prediction {pid}))"]


def test_grade_names_only_what_it_would_grade(iso_db):
    """Not named: a marked game already graded (its outcome stands; the guard reads at grading time) and a marked game
    with no stored result (the grade skips it before the mark, as today)."""
    from src.db.database import session_scope
    from src.db.schema import Match
    (done, _), (nores, _) = _grade_world(None, None)
    assert tr.evaluate_finished(sport=Sport.SOCCER) == 2
    tr.take_orientation_receipts()
    _mark(done, REVERSED)
    _mark(nores, MISMATCH)
    with session_scope() as s:
        s.get(Match, nores).full_time_result = None
    from src.db.schema import PredictionOutcome
    with session_scope() as s:                                            # re-open nores as ungraded
        for oc in s.query(PredictionOutcome).all():
            if oc.prediction.match_id == nores:
                s.delete(oc)
    assert tr.evaluate_finished(sport=Sport.SOCCER) == 0
    assert tr.take_orientation_receipts() == ["evaluate_orientation_held 0"]
    assert _outcomes() == [done]


def test_grade_no_mark_prints_the_zero_line(iso_db):
    _grade_world(None)
    assert tr.evaluate_finished(sport=Sport.SOCCER) == 1
    assert tr.take_orientation_receipts() == ["evaluate_orientation_held 0"]


def test_grade_mlb_is_graded_as_before(iso_db):
    """The ruling names soccer: a marked MLB game is graded as today, and an MLB grade notes nothing."""
    ((mid, _),) = _grade_world(REVERSED, sport=Sport.MLB)
    assert tr.evaluate_finished(sport=Sport.MLB) == 1
    assert _outcomes() == [mid]
    assert tr.take_orientation_receipts() == []


def test_the_evaluate_command_prints_the_line_plain(iso_db):
    from cli import cli
    _, (rev, prev) = _grade_world(None, REVERSED)
    out = CliRunner().invoke(cli, ["evaluate", "--sport", "soccer"])
    assert out.exit_code == 0, out.output
    lines = out.output.splitlines()
    assert f"evaluate_orientation_held 1 (orientation_reversed 1: {rev} (prediction {prev}))" in lines
    assert "✓ Evaluated 1 predictions." in lines                       # the receipt line, byte for byte


# ======================================================================================= the expansion shadow --

@pytest.mark.parametrize("value, reason", MARKS)
def test_shadow_entry_returns_the_marks_reason_after_the_status_check(value, reason):
    fx = SimpleNamespace(id=1, utc_date=AT, status=MatchStatus.SCHEDULED, stage=REG,
                         external_ids={PROVIDER_ORIENTATION_KEY: value})
    assert sx.shadow_entry([], fx, FROZEN, None) == (None, reason)
    assert sx.shadow_entry([], fx, FROZEN, AT) == (None, "before_declared_at")          # an earlier reason stands
    post = SimpleNamespace(**{**vars(fx), "status": MatchStatus.POSTPONED})
    assert sx.shadow_entry([], post, FROZEN, None) == (None, "status_postponed")
    assert sx.shadow_entry([], fx, FROZEN, None, prospective=False) == (None, "below_min_prior")   # parity: unread
    assert reason in {k for k, _ in sx.MISSING_REASONS} and reason in sx.ORIENTATION_REASONS


@pytest.mark.parametrize("ext", [None, {}, {"api_football": "9"}])
def test_shadow_entry_an_unmarked_fixture_reads_as_before(ext):
    fx = SimpleNamespace(id=1, utc_date=AT, status=MatchStatus.SCHEDULED, stage=REG, external_ids=ext)
    assert sx.shadow_entry([], fx, FROZEN, None) == (None, "below_min_prior")


def _shadow_marked(ledger, value):
    _shadow_world(ledger, decl("SA"))
    t = _teams("SA")
    rest = _priors("SA", t)
    now = AT + timedelta(days=1)
    _game(2101, "SA", now + timedelta(hours=3), rest[0], MatchStatus.SCHEDULED)                 # a row
    _game(2102, "SA", now + timedelta(hours=4), rest[1], MatchStatus.SCHEDULED)                 # marked
    _mark(2102, value)
    return now


@pytest.mark.parametrize("value, reason", MARKS)
def test_shadow_file_lists_a_marked_game_missing_with_its_reason(iso_db, ledger, tmp_path, value, reason):
    now = _shadow_marked(ledger, value)
    before = _row(2102)
    _, doc = _export(now, out=tmp_path)
    assert [r["match_id"] for r in doc["predictions"]] == [2101]                 # never a null-prediction row
    assert [(x["match_id"], x["reason"]) for x in doc["missing"]] == [(2102, reason)]
    assert doc["counts"]["SA"] == {"priced": 1, reason: 1}
    assert _row(2102) == before                                                  # the row untouched


@pytest.mark.parametrize("value, reason", MARKS)
def test_the_shadow_command_names_each_marked_game_by_id(iso_db, ledger, tmp_path, monkeypatch, value, reason):
    import cli
    now = _shadow_marked(ledger, value)
    monkeypatch.setenv("SP_EXPORTS_MIRROR_ROLE", "host")
    monkeypatch.setattr(sx, "utc_now_naive", lambda: now)
    r = CliRunner().invoke(cli.cli, ["export-soccer-expansion-shadow"])
    # this world stores no PD game, so PD refuses by name and the command exits 2, as tests/test_leagues_export.py's
    # test_7 pins; the guard changes no exit code
    assert r.exit_code == 2 and "PD · refused: not stored" in r.output, r.output
    ko = (now + timedelta(hours=4)).isoformat()
    lines = r.output.splitlines()
    assert (f"    not priced: match 2102 · kickoff {ko} · {reason} (#1074: the provider's mark; the row "
            "untouched)") in lines, r.output
    assert sum("not priced:" in x for x in lines) == 1                       # 2101 is priced, never named
    assert f"missing {reason} 1" in r.output and "SA · exporting" in r.output
