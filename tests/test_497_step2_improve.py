"""ARCHITECT 2026-11-24 10:03 ET, addendum 497 item 2 step (2): improve's exit.

Q1, verbatim: "A ROUTINE STATE EXITS 0 AND PRINTS ONE LINE THAT NAMES IT (no open markets, a holdout too small to
compare, a day with no game). No code of its own: a code only the laptop reads would mean two things on two machines.
The line's words are pinned by a test."
Q5, verbatim: ""Holdout too small" is a routine state (Q1). improve's change is money-path, NOT gate-class, IF the PR
shows by test that the verdict and every printed figure of a run are unchanged and only the exit differs on "Could not
score one of the models". If a line of the comparison itself has to move, stop and say so: that would be gate-class."

What these tests show, through the CLI (CliRunner) on a throwaway ledger, the scorer and the holdout stubbed as
tests/test_improve_hold_on_pass.py stubs them, the input-candidate cadence file under tmp_path:
- every scenario (the holdout too small, the candidate, the production or both unscored, a REJECTED comparison, a PASS
  held, a PASS promoted, no production model, held or promoted), with and without --force-input-eval: the run's
  output above its new last line is line for line the output of the same run with the outcome helper made a no-op
  (the base command, which ended after the input-candidate block), and a run with no new line prints exactly that;
- the exit is 1 only for the three unscored runs, 0 for every other (REJECTED stays 0, 479 item 4(b));
- the base's own lines, literally, and the statuses written, exactly as before;
- the new lines' words, and that no runner's reader takes one for something else.

ARCHITECT addendum 736 item 2(b) (#1310): `improve --sport mlb` is now REFUSED before its first write, exit 2, one
line. The run these tests compared is unreachable for MLB, so the tests that drove it now show, on the same ledger and
stubs and for every scenario: every former flag set (with and without --hold-on-pass and --force-input-eval, and env
SP_IMPROVE_HOLD_ON_PASS=1) exits 2 with exactly the one refusal line; no base line, no table, no input-candidate block
and no line starting "improve: " is printed; improve() raises before any outcome and the statuses stay as seeded. The
lines' words (pure functions) and the runner readers' tests are kept as they were.
"""
import re
import sys
from pathlib import Path

import pytest
from click.testing import CliRunner
from sqlalchemy import select

import src.walters.input_candidates as ic
import src.walters.training as tr
from src.db.database import init_db, session_scope
from src.db.schema import ModelVersion, Sport

UNSCORED = "improve: could not score one of the models on the holdout ({n} games): {which}"
TOO_SMALL = "improve: nothing to compare (holdout too small: {n} < 30 games)"


class _TR:
    def __init__(self, v):
        self.version = v


@pytest.fixture
def world(monkeypatch, tmp_path):
    """MLB ledger: "p1" in production (or none); train_fresh mints "c2"; the holdout and the scores are set per run."""
    init_db()
    fam = tr._family_for(Sport.MLB)
    state = tmp_path / "input_candidates.json"
    monkeypatch.setattr(ic, "STATE_PATH", str(state))

    def fake_train(sport, notes=""):
        with session_scope() as s:
            s.add(ModelVersion(sport=sport, model_family=fam, version="c2",
                               parent_version=tr._current_production_version(s, sport),
                               status="candidate", parameters={}))
        return _TR("c2")

    monkeypatch.setattr(tr, "evaluate_finished", lambda sport: 0)
    monkeypatch.setattr(tr, "train_fresh", fake_train)
    monkeypatch.setattr(tr, "_update_candidate_holdout_stats", lambda *a, **k: None)

    def setup(n, cand, prod, production=True):
        state.unlink(missing_ok=True)                   # every run starts with the input evaluation due
        with session_scope() as s:
            s.query(ModelVersion).filter(ModelVersion.sport == Sport.MLB).delete()
            if production:
                s.add(ModelVersion(sport=Sport.MLB, model_family=fam, version="p1", status="production",
                                   parameters={}))
        monkeypatch.setattr(tr, "_load_holdout_matches", lambda s, sport, cutoff: [object()] * n)
        monkeypatch.setattr(tr, "_score_model_on_holdout", lambda s, v, h, sport: cand if v == "c2" else prod)
    return setup


def _status():
    with session_scope() as s:
        return {mv.version: mv.status for mv in s.execute(
            select(ModelVersion).where(ModelVersion.sport == Sport.MLB)).scalars()}


def _run(monkeypatch, setup, scenario, extra, base):
    """One CLI run of the scenario; base=True makes the outcome helper a no-op (the command as it was before)."""
    import cli
    n, cand, prod, production, hold = scenario
    setup(n, cand, prod, production)
    with monkeypatch.context() as m:
        if base:
            m.setattr(cli, "_improve_outcome", lambda result: None)
        r = CliRunner().invoke(cli.cli, ["improve", "--sport", "mlb", *(["--hold-on-pass"] if hold else []), *extra])
    assert r.exception is None or isinstance(r.exception, SystemExit), r.output
    return r.exit_code, r.output.splitlines(), _status()


# (n, cand, prod, production model present, --hold-on-pass) -> (new last line or None, exit, statuses)
SCENARIOS = {
    "holdout_too_small": ((5, 0.6, 0.7, True, True), TOO_SMALL.format(n=5), 0,
                          {"p1": "production", "c2": "rejected"}),
    "candidate_unscored": ((40, None, 0.69, True, True), UNSCORED.format(n=40, which="candidate c2"), 1,
                           {"p1": "production", "c2": "rejected"}),
    "production_unscored": ((40, 0.68, None, True, True), UNSCORED.format(n=40, which="production p1"), 1,
                            {"p1": "production", "c2": "rejected"}),
    "both_unscored": ((40, None, None, True, True), UNSCORED.format(n=40, which="candidate c2 and production p1"),
                      1, {"p1": "production", "c2": "rejected"}),
    "rejected": ((40, 0.689, 0.690, True, True), None, 0, {"p1": "production", "c2": "rejected"}),
    "pass_held": ((40, 0.680, 0.690, True, True), None, 0, {"p1": "production", "c2": "held"}),
    "pass_promoted": ((40, 0.680, 0.690, True, False), None, 0, {"p1": "shelved", "c2": "production"}),
    "no_production_held": ((40, None, None, False, True), None, 0, {"c2": "held"}),
    "no_production_promoted": ((5, None, None, False, False), None, 0, {"c2": "production"}),
}


FLAG_SETS = {
    "plain": ([], None),
    "hold_on_pass": (["--hold-on-pass"], None),
    "force_input_eval": (["--force-input-eval"], None),
    "hold_and_force": (["--hold-on-pass", "--force-input-eval"], None),
    "env_hold": ([], {"SP_IMPROVE_HOLD_ON_PASS": "1"}),
    "env_hold_and_force": (["--force-input-eval"], {"SP_IMPROVE_HOLD_ON_PASS": "1"}),
}


@pytest.mark.parametrize("flags", list(FLAG_SETS))
def test_every_former_flag_set_exits_2_with_the_one_refusal_line(world, flags, tmp_path):
    """736 item 2(b): whatever the scenario the stubs set up, and whatever the flags, the run is the refusal alone."""
    import cli
    extra, env = FLAG_SETS[flags]
    for name, ((n, cand, prod, production, _hold), _last, _code, _statuses) in SCENARIOS.items():
        world(n, cand, prod, production)
        before = _status()
        r = CliRunner().invoke(cli.cli, ["improve", "--sport", "mlb", *extra], env=env)
        assert r.exit_code == 2, (name, r.output)
        assert r.output.splitlines() == [f"✗ {tr.MLB_IMPROVE_REFUSAL}"], (name, r.output)
        assert not any(ln.startswith("improve: ") for ln in r.output.splitlines()), name
        assert _status() == before == ({"p1": "production"} if production else {}), name
        assert not (tmp_path / "input_candidates.json").exists(), name     # the cadence file is never written


def test_no_base_line_is_printed_for_mlb(world, monkeypatch):
    """The base's own lines (the verdict, the reason, the table, the input-candidate block, the SP-PAGE line) are not
    reached for MLB, with the outcome helper live or a no-op."""
    for name in SCENARIOS:
        for base in (False, True):
            code, lines, status = _run(monkeypatch, world, SCENARIOS[name][0], ["--force-input-eval"], base=base)
            assert code == 2 and lines == [f"✗ {tr.MLB_IMPROVE_REFUSAL}"], (name, base, lines)
            text = "\n".join(lines)
            for word in ("✓ Candidate", "Log loss", "Input-candidate evaluation", "SP-PAGE", "improve: "):
                assert word not in text, (name, word)


def test_improve_mlb_raises_before_any_outcome(world):
    """improve() itself: refused for every scenario and both holds, before a result or an outcome exists; the statuses
    are as seeded (no candidate minted, nothing rejected, held or promoted)."""
    for name, ((n, cand, prod, production, hold), _last, _code, _statuses) in SCENARIOS.items():
        world(n, cand, prod, production)
        for h in (hold, not hold):
            with pytest.raises(tr.LegacyMlbImproveRefused) as ei:
                tr.improve(sport=Sport.MLB, hold_on_pass=h)
            assert str(ei.value) == tr.MLB_IMPROVE_REFUSAL, name
        assert _status() == ({"p1": "production"} if production else {}), name


def test_soccer_is_still_refused_with_exit_2():
    import cli
    r = CliRunner().invoke(cli.cli, ["improve", "--sport", "soccer"])
    assert r.exit_code == 2 and not any(ln.startswith("improve: ") for ln in r.output.splitlines())


# ---- the lines themselves ----------------------------------------------------------------------------------------

def _result(cand, prod, n=40, outcome=tr.OUTCOME_UNSCORED):
    return tr.ImproveResult(candidate_version="c9", production_version="p8", promoted=False,
                            candidate_log_loss=cand, production_log_loss=prod, holdout_size=n,
                            reasoning="x", outcome=outcome)


def test_the_lines_words_are_pinned():
    assert tr.holdout_too_small_line(0) == "improve: nothing to compare (holdout too small: 0 < 30 games)"
    assert tr.holdout_too_small_line(29) == "improve: nothing to compare (holdout too small: 29 < 30 games)"
    assert tr.unscored_line(_result(None, 0.7)) == \
        "improve: could not score one of the models on the holdout (40 games): candidate c9"
    assert tr.unscored_line(_result(0.7, None, n=31)) == \
        "improve: could not score one of the models on the holdout (31 games): production p8"
    assert tr.unscored_line(_result(None, None)) == \
        "improve: could not score one of the models on the holdout (40 games): candidate c9 and production p8"
    assert tr.EXIT_UNSCORED == 1
    assert tr.OUTCOME_HOLDOUT_TOO_SMALL == "holdout_too_small" and tr.OUTCOME_UNSCORED == "unscored"
    assert tr.improve_outcome(_result(None, 0.7)) == ([tr.unscored_line(_result(None, 0.7))], 1)
    assert tr.improve_outcome(_result(None, None, n=3, outcome=tr.OUTCOME_HOLDOUT_TOO_SMALL)) == \
        (["improve: nothing to compare (holdout too small: 3 < 30 games)"], 0)
    # read from the outcome alone, never from the reasoning or the losses
    assert tr.improve_outcome(_result(None, None, outcome=None)) == ([], 0)


def test_no_new_line_is_read_by_a_runner_as_something_else():
    """No runner's reader takes a new line for another thing: sp_run's retry classifier and exception line, its count
    lines, its SP-PAGE prefix, the laptop routine's sync echo, and closing's failure markers; neither line starts with
    the command's own ✓/✗."""
    hosting = Path(__file__).resolve().parents[1] / "deploy" / "hosting"
    sys.path.insert(0, str(hosting))
    import closing
    import laptop_routine
    import sp_run
    new = [tr.holdout_too_small_line(5), tr.unscored_line(_result(None, 0.7)), tr.unscored_line(_result(0.7, None)),
           tr.unscored_line(_result(None, None))]
    counts = [v for k, v in vars(sp_run).items() if k.endswith("_LINE") and isinstance(v, re.Pattern)]
    for ln in new:
        assert not sp_run._TRANSIENT.search(ln) and not sp_run._EXC_LINE.match(ln), ln
        assert not laptop_routine.SYNC_ECHO.search(ln), ln
        assert not any(p.search(ln) for p in counts), ln
        assert not any(ln.startswith(m) for ms in closing.STEP_FAILURE_MARKERS.values() for m in ms), ln
        assert not ln.startswith(("SP-PAGE:", "✓", "✗")) and "refus" not in ln.lower(), ln
    assert sp_run.transient_class(1, [new[1]]) is None                     # never retried
