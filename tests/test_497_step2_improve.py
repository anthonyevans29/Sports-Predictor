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


@pytest.mark.parametrize("extra", [[], ["--force-input-eval"]], ids=["input_eval_due", "input_eval_forced"])
@pytest.mark.parametrize("name", list(SCENARIOS))
def test_only_the_last_line_and_the_unscored_exit_differ_from_the_base(world, monkeypatch, name, extra):
    scenario, last, code, statuses = SCENARIOS[name]
    b_code, b_lines, b_status = _run(monkeypatch, world, scenario, extra, base=True)
    h_code, h_lines, h_status = _run(monkeypatch, world, scenario, extra, base=False)
    assert b_code == 0, b_lines                                     # the base exited 0 on every one of these
    assert h_code == code, h_lines
    assert b_status == h_status == statuses                         # the same verdict written, as before
    if last is None:
        assert h_lines == b_lines                                   # nothing added
    else:
        assert h_lines[:-1] == b_lines and h_lines[-1] == last      # every earlier line identical; one line, last
    # the input-candidate block printed, and before the new line
    assert any("Input-candidate evaluation" in ln for ln in b_lines)


def test_the_base_lines_themselves_are_unchanged(world, monkeypatch):
    """The base's own lines, literally: the verdict and the reason, and no table where nothing was compared; the
    table's figures where it was."""
    code, lines, _ = _run(monkeypatch, world, SCENARIOS["holdout_too_small"][0], [], base=False)
    assert lines[:2] == ["✓ Candidate c2: REJECTED", "  Holdout too small (5 < 30). Candidate rejected."]
    assert not any("Log loss" in ln for ln in lines) and code == 0
    for name in ("candidate_unscored", "production_unscored", "both_unscored"):
        code, lines, _ = _run(monkeypatch, world, SCENARIOS[name][0], [], base=False)
        assert lines[:2] == ["✓ Candidate c2: REJECTED", "  Could not score one of the models on holdout. Rejected."]
        assert not any("Log loss" in ln for ln in lines) and code == 1
    code, lines, _ = _run(monkeypatch, world, SCENARIOS["rejected"][0], [], base=False)
    assert lines[:2] == ["✓ Candidate c2: REJECTED",
                         "  Candidate log-loss 0.6890 did not beat production 0.6900 by 0.0050. Rejected."]
    text = "\n".join(lines)
    assert "0.6900" in text and "0.6890" in text and "Log loss" in text and code == 0
    assert not any(ln.startswith("improve: ") for ln in lines)


def test_the_result_is_as_before_beside_its_outcome(world):
    """improve() itself: the same verdict, losses, size and reasoning as before; outcome names the two returns that
    compare nothing and no other."""
    rows = {
        "holdout_too_small": (False, False, None, None, 5, "Holdout too small (5 < 30). Candidate rejected.",
                              tr.OUTCOME_HOLDOUT_TOO_SMALL),
        "candidate_unscored": (False, False, None, 0.69, 40,
                               "Could not score one of the models on holdout. Rejected.", tr.OUTCOME_UNSCORED),
        "production_unscored": (False, False, 0.68, None, 40,
                                "Could not score one of the models on holdout. Rejected.", tr.OUTCOME_UNSCORED),
        "both_unscored": (False, False, None, None, 40,
                          "Could not score one of the models on holdout. Rejected.", tr.OUTCOME_UNSCORED),
        "rejected": (False, False, 0.689, 0.690, 40,
                     "Candidate log-loss 0.6890 did not beat production 0.6900 by 0.0050. Rejected.", None),
        "pass_held": (False, True, 0.680, 0.690, 40, None, None),
        "pass_promoted": (True, False, 0.680, 0.690, 40, None, None),
        "no_production_held": (False, True, None, None, 40, None, None),
        "no_production_promoted": (True, False, None, None, 5,
                                   "No existing production model — candidate promoted.", None),
    }
    for name, (promoted, held, cand, prod, n, reasoning, outcome) in rows.items():
        (sn, scand, sprod, production, hold), _, code, statuses = SCENARIOS[name]
        world(sn, scand, sprod, production)
        r = tr.improve(sport=Sport.MLB, hold_on_pass=hold)
        assert (r.promoted, r.held, r.candidate_log_loss, r.production_log_loss, r.holdout_size) == \
               (promoted, held, cand, prod, n), name
        assert r.candidate_version == "c2" and r.production_version == ("p1" if production else None)
        if reasoning is not None:
            assert r.reasoning == reasoning, name
        assert r.outcome == outcome, name
        assert tr.improve_outcome(r)[1] == code, name
        assert _status() == statuses, name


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
