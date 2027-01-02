"""ARCHITECT addendum 736 item 2(b) and 2(d), acceptance 1 and 2 (#1310): legacy `improve --sport mlb` and
`ratify-candidate --sport mlb` are REFUSED in #209's form, before any read or write.

The legacy loop's candidate was trained on its own holdout, so it was never a gate. What these tests show, on the
throwaway database tests/conftest.py sets up:
- acceptance 1: a snapshot of the database (every table's row count, every model_versions row in full, and the sha256
  of the whole database dump) is identical before and after each invocation: improve --sport mlb, with --hold-on-pass,
  with --force-input-eval, with env SP_IMPROVE_HOLD_ON_PASS=1; ratify-candidate --sport mlb --version <held>, with and
  without --yes. A row count alone could not see ratify's write on the base (an UPDATE of statuses, no new row), so the
  snapshot holds the rows and the dump too; a control at the end proves it sees an update. The input-candidate state
  file (a write outside the database) does not exist after any of them;
- acceptance 2: each exits 2 and prints exactly one line, "✗ " and the refusal's words;
- no call: improve() and ratify_candidate() raise LegacyMlbImproveRefused for MLB while spies on every reader and writer
  the loop calls record nothing;
- the two refusal texts, literally; the admin page's improve job reports the refusal; soccer's #209 refusal unchanged.
The database is seeded so that a run that did not refuse WOULD write (an ungraded MLB prediction on a finished game
for evaluate_finished, improve's first write; finished MLB games for train_fresh; a production row and a held
candidate for ratify); the seeded rows are removed after, so no other MLB pin sees them.
"""
import hashlib
from datetime import timedelta

import pytest
from click.testing import CliRunner
from sqlalchemy import inspect, text

import src.walters.input_candidates as ic
from src.db.database import get_engine, init_db, session_scope
from src.db.schema import (Competition, Match, MatchStatus, ModelVersion, Prediction, PredictionOutcome, Sport,
                           Team)
from src.timeutil import utc_now_naive
from src.walters import training as tr

COMP, SEASON = "MLB736", "2096"
PROD, HELD = "p736", "h736"

IMPROVE_LINE = ("legacy `improve --sport mlb` is REFUSED (addendum 736 item 2; #1310): its candidate was trained on "
                "its own holdout, so it was never a gate. An MLB model change goes through a declared candidate and "
                "its gate (bar: 0.0050 log-loss). Nothing was evaluated, trained, compared or written.")
RATIFY_LINE = ("`ratify-candidate --sport mlb` is REFUSED (addendum 736 item 2; #1310): the legacy improve loop that "
               "held its candidates was never a gate, so none is ratified. Nothing was read or written.")

# every reader and writer improve() and ratify_candidate() reach for MLB (each exists in training: checked below)
SPIED = ("evaluate_finished", "train_fresh", "_load_holdout_matches", "_score_model_on_holdout",
         "_update_candidate_holdout_stats", "_set_status", "_shelve_current_production", "session_scope")

IMPROVE_RUNS = {
    "plain": (["improve", "--sport", "mlb"], None),
    "hold_on_pass": (["improve", "--sport", "mlb", "--hold-on-pass"], None),
    "force_input_eval": (["improve", "--sport", "mlb", "--force-input-eval"], None),
    "hold_and_force": (["improve", "--sport", "mlb", "--hold-on-pass", "--force-input-eval"], None),
    "env_hold": (["improve", "--sport", "mlb"], {"SP_IMPROVE_HOLD_ON_PASS": "1"}),
}
RATIFY_RUNS = {
    "ratify_no_yes": (["ratify-candidate", "--sport", "mlb", "--version", HELD], None),
    "ratify_yes": (["ratify-candidate", "--sport", "mlb", "--version", HELD, "--yes"], None),
}


def _cleanup():
    with session_scope() as s:
        s.query(ModelVersion).filter(ModelVersion.sport == Sport.MLB,
                                     ModelVersion.version.in_([PROD, HELD])).delete(synchronize_session=False)
        comp = s.query(Competition).filter_by(code=COMP).one_or_none()
        if comp is not None:
            mids = [m for (m,) in s.query(Match.id).filter(Match.competition_id == comp.id)]
            pids = [p for (p,) in s.query(Prediction.id).filter(Prediction.match_id.in_(mids))]
            s.query(PredictionOutcome).filter(PredictionOutcome.prediction_id.in_(pids)).delete(
                synchronize_session=False)
            s.query(Prediction).filter(Prediction.id.in_(pids)).delete(synchronize_session=False)
            s.query(Match).filter(Match.competition_id == comp.id).delete(synchronize_session=False)
            s.query(Team).filter(Team.sport == Sport.MLB,
                                 Team.name.in_(["T736 A", "T736 B"])).delete(synchronize_session=False)
            s.delete(comp)


@pytest.fixture
def seeded(monkeypatch, tmp_path):
    """One MLB production row, one held row gated against it, 40 finished MLB games inside a 30-day holdout and one
    ungraded MLB prediction on the first of them: a run that did not refuse would write (evaluate_finished grades the
    prediction; train_fresh inserts a row; ratify updates two). The input-candidate state file is pointed at
    tmp_path. Every seeded row is removed after."""
    init_db()
    state = tmp_path / "input_candidates.json"
    monkeypatch.setattr(ic, "STATE_PATH", str(state))
    _cleanup()
    fam = tr._family_for(Sport.MLB)
    with session_scope() as s:
        c = Competition(sport=Sport.MLB, code=COMP, name="736 fixture", area="US", type="LEAGUE")
        s.add(c)
        s.flush()
        a, b = Team(sport=Sport.MLB, name="T736 A"), Team(sport=Sport.MLB, name="T736 B")
        s.add_all([a, b])
        s.flush()
        now = utc_now_naive()
        games = []
        for g in range(40):
            games.append(Match(sport=Sport.MLB, competition_id=c.id, season=SEASON,
                               utc_date=now - timedelta(days=1 + g % 25), status=MatchStatus.FINISHED,
                               home_team_id=a.id, away_team_id=b.id, home_score=3 + g % 4,
                               away_score=2 + g % 5))
        s.add_all(games)
        s.flush()
        s.add(Prediction(match_id=games[0].id, model_version=PROD, home_win_prob=0.55, draw_prob=None,
                         away_win_prob=0.45, factor_breakdown={}))
        s.add(ModelVersion(sport=Sport.MLB, model_family=fam, version=PROD, status="production",
                           parameters={"baseball_config": {}}))
        s.add(ModelVersion(sport=Sport.MLB, model_family=fam, version=HELD, status="held", parent_version=PROD,
                           parameters={"baseball_config": {}}))
    yield state
    _cleanup()


def _snap():
    """(every table's row count, every model_versions row in full, sha256 of the whole database dump)."""
    eng = get_engine()
    with eng.connect() as c:
        counts = {t: c.execute(text(f'SELECT COUNT(*) FROM "{t}"')).scalar() for t in inspect(eng).get_table_names()}
        rows = [tuple(r) for r in c.execute(text("SELECT * FROM model_versions ORDER BY id")).all()]
    raw = eng.raw_connection()
    try:
        dump = hashlib.sha256("\n".join(raw.driver_connection.iterdump()).encode("utf-8")).hexdigest()
    finally:
        raw.close()
    return counts, rows, dump


def _status(version):
    with session_scope() as s:
        return s.query(ModelVersion).filter(ModelVersion.sport == Sport.MLB,
                                            ModelVersion.version == version).one().status


def test_the_two_refusal_texts_are_pinned():
    assert tr.MLB_IMPROVE_REFUSAL == IMPROVE_LINE
    assert tr.MLB_RATIFY_REFUSAL == RATIFY_LINE
    assert issubclass(tr.LegacyMlbImproveRefused, RuntimeError)
    assert not issubclass(tr.LegacyMlbImproveRefused, ValueError)      # the CLI turns a ValueError into exit 1
    assert "[" not in IMPROVE_LINE + RATIFY_LINE                         # nothing Rich markup could misread


def test_acceptance_1_and_2_nothing_changes_and_one_line_exit_2(seeded):
    """Each invocation: the snapshot is identical before and after, the state file does not exist, exit 2, exactly one
    line. Then the control: an update of the held row's status moves the snapshot."""
    import cli
    runs = [(name, argv, env, IMPROVE_LINE) for name, (argv, env) in IMPROVE_RUNS.items()]
    runs += [(name, argv, env, RATIFY_LINE) for name, (argv, env) in RATIFY_RUNS.items()]
    for name, argv, env, line in runs:
        before = _snap()
        r = CliRunner().invoke(cli.cli, argv, env=env)
        after = _snap()
        assert before[0] == after[0], name                             # every table's row count
        assert before[1] == after[1], name                             # every model_versions row, in full
        assert before[2] == after[2], name                             # the whole database
        assert not seeded.exists(), name                               # no input-candidate state written
        assert r.exit_code == 2, (name, r.output)
        assert r.output == f"✗ {line}\n", (name, r.output)               # one line, exactly
        assert len(r.output.splitlines()) == 1, name
    assert _status(HELD) == "held" and _status(PROD) == "production"
    # the control: the snapshot sees an update that adds no row
    before = _snap()
    with session_scope() as s:
        s.query(ModelVersion).filter(ModelVersion.version == HELD).one().status = "rejected"
    after = _snap()
    assert before[0] == after[0] and before[1] != after[1] and before[2] != after[2]


@pytest.fixture
def spies(monkeypatch):
    calls = []
    for fn in SPIED:
        assert callable(getattr(tr, fn)), fn                           # the name exists in training as spied

        def spy(*a, _n=fn, **k):
            calls.append(_n)
            raise AssertionError(f"{_n} reached")
        monkeypatch.setattr(tr, fn, spy)
    return calls


@pytest.mark.parametrize("hold", [False, True], ids=["default", "hold_on_pass"])
def test_improve_mlb_is_refused_before_any_call(spies, hold):
    with pytest.raises(tr.LegacyMlbImproveRefused) as ei:
        tr.improve(sport=Sport.MLB, hold_on_pass=hold)
    assert str(ei.value) == IMPROVE_LINE
    assert spies == []


def test_ratify_mlb_is_refused_before_any_call(spies):
    for version in (HELD, "no-such-version"):
        with pytest.raises(tr.LegacyMlbImproveRefused) as ei:
            tr.ratify_candidate(Sport.MLB, version)
        assert str(ei.value) == RATIFY_LINE
    assert spies == []


def test_the_cli_refusals_are_reached_before_any_call(spies):
    """Through the CLI with every training reader and writer spied: the same one line, exit 2, nothing called."""
    import cli
    for name, (argv, env) in {**IMPROVE_RUNS, **RATIFY_RUNS}.items():
        r = CliRunner().invoke(cli.cli, argv, env=env)
        line = IMPROVE_LINE if argv[0] == "improve" else RATIFY_LINE
        assert r.exit_code == 2 and r.output == f"✗ {line}\n", (name, r.output)
    assert spies == []


def test_the_cli_ratify_handler_prints_the_one_line(monkeypatch):
    """ratify-candidate's except LegacyMlbImproveRefused (behind its early mlb check, so reached here through a
    soccer call whose ratify_candidate is made to raise it): the same one plain line, exit 2."""
    import cli

    def refuse(sport, version):
        raise tr.LegacyMlbImproveRefused(RATIFY_LINE)
    monkeypatch.setattr(tr, "ratify_candidate", refuse)
    r = CliRunner().invoke(cli.cli, ["ratify-candidate", "--sport", "soccer", "--version", HELD, "--yes"])
    assert r.exit_code == 2 and r.output == f"✗ {RATIFY_LINE}\n", r.output


def test_admin_improve_job_reports_the_refusal(spies):
    from src.web.routes import admin
    out = admin._job_improve(sport="baseball")
    assert out == f"REFUSED: {IMPROVE_LINE}"
    assert spies == []


def test_soccer_improve_is_unchanged(spies):
    """#209's refusal, as before: its own words, printed by Rich, exit 2 (tests/test_refuse_soccer_improve_209.py)."""
    import cli
    for argv in (["improve", "--sport", "soccer"], ["improve"]):
        r = CliRunner().invoke(cli.cli, argv)
        assert r.exit_code == 2, r.output
        assert " ".join(r.output.split()) == " ".join(f"✗ {tr.SOCCER_IMPROVE_REFUSAL}".split())
        assert "REFUSED" in r.output and "soccer-refresh" in r.output
    with pytest.raises(tr.LegacySoccerImproveRefused):
        tr.improve(sport=Sport.SOCCER)
    assert spies == []


def test_the_texts_say_that_the_loop_is_refused(monkeypatch):
    """ARCHITECT, addendum 844 item 1(c) Q4 (#1426): the help texts, train's hint and the two page texts tell a reader
    that improve refuses, where they told him to run it."""
    from pathlib import Path
    from types import SimpleNamespace

    import cli
    from src.web.routes.admin import ACTIONS

    def out(*args):
        res = CliRunner().invoke(cli.cli, list(args))
        assert res.exit_code == 0, res.output
        return " ".join(res.output.split())

    assert "REFUSED for both sports, exit 2, nothing written" in out("improve", "--help")
    assert "REFUSED for MLB" in out("ratify-candidate", "--help")
    monkeypatch.setattr(tr, "train_fresh", lambda **kw: SimpleNamespace(version="v0-test", train_size=1))
    hint = out("train", "--sport", "mlb")
    assert "It stays a candidate" in hint and "cli.py improve" not in hint
    assert ACTIONS["improve"]["description"].startswith("Refused for both sports")
    page = (Path(cli.__file__).parent / "src/web/templates/predictions.html").read_text(encoding="utf-8")
    assert "train + improve" not in page and "its improve job is refused for both sports" in page
    for doc in (tr.__doc__, tr.improve.__doc__):                       # 870 item 6: the loop's two docstrings
        assert "REFUSES both sports" in doc
