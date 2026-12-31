"""ARCHITECT 2026-11-24 10:03 ET, addendum 497 item 2 step (3): export-results, the mlb MLB call.

Q1, verbatim: "A ROUTINE STATE EXITS 0 AND PRINTS ONE LINE THAT NAMES IT (no open markets, a holdout too small to
compare, a day with no game). No code of its own: a code only the laptop reads would mean two things on two machines.
The line's words are pinned by a test."
Q2, verbatim: "export-results: the mlb MLB call alone first, as you scoped it. The swallow under the soccer results
export is ADDED TO #1102 as its own item and is not touched yet: a non-zero there stops soccer-morning-after before the
host's tally, so it ships only with my ruling on that chain's go_on, which is a stop rule and is mine."

What these tests show, through the CLI (CliRunner) on a throwaway SQLite file (SessionLocal rebound under tmp_path,
cwd tmp_path; data/ is never touched), yesterday pinned to 2026-11-29, the writer (src/walters/export.export_results)
forced to raise where a failure is wanted:
- the mlb MLB call (--sport mlb, --sport baseball, the bare command, the laptop routine's step 4 and mlb-morning's step,
  --days 1 and --days 3): a failed slate day ends the run with ONE named last line and exit 1; every line above it is
  the base's own output, byte for byte (the same run with the new helper made a no-op, which is the base command);
- a day with no graded game is the routine state: its one existing line, exit 0, the file written (Q1);
- every soccer path (soccer-morning-after's --days 7, soccer-refresh's bare call, --days 3) and every other competition
  keeps its output and exit 0 with a failing day, identical to the base (Q2); an unknown code still refuses, exit 2;
- the line's words, and that no runner's reader takes it for something else.
"""
import json
import sys
from datetime import date
from pathlib import Path

import pytest
from click.testing import CliRunner
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from src.db.schema import Sport

HOSTING = Path(__file__).resolve().parents[1] / "deploy" / "hosting"
YESTERDAY = date(2026, 11, 29)
ZERO_LINE = "No graded games for 2026-11-29 (not evaluated yet, or none that day)."
MLB_ARGVS = {
    "mlb": ["export-results", "--sport", "mlb", "--competition", "MLB"],
    "baseball": ["export-results", "--sport", "baseball", "--competition", "MLB"],
    "bare": ["export-results"],
}


@pytest.fixture
def iso_db(tmp_path, monkeypatch):
    """A throwaway SQLite file with the MLB, MLB2 (an mlb code that is not MLB) and PL competitions; cwd tmp_path."""
    import cli
    from src.db import database
    from src.db.schema import Base, Competition
    eng = create_engine(f"sqlite:///{tmp_path / 'iso.db'}", future=True)
    Base.metadata.create_all(eng)
    monkeypatch.setattr(database, "SessionLocal",
                        sessionmaker(bind=eng, autoflush=False, autocommit=False, future=True,
                                     expire_on_commit=False))
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(cli, "_results_yesterday", lambda: YESTERDAY)
    with database.session_scope() as s:
        s.add_all([Competition(sport=Sport.MLB, code="MLB", name="MLB", area="USA", type="LEAGUE"),
                   Competition(sport=Sport.MLB, code="MLB2", name="MLB two", area="USA", type="LEAGUE"),
                   Competition(sport=Sport.SOCCER, code="PL", name="Premier League", area="England",
                               type="LEAGUE")])
    yield tmp_path
    eng.dispose()


def _boom(monkeypatch, only=None):
    """The writer raises (a DB error in its query, say) for every day, or only for the slate days `only` names."""
    from src.walters import export
    real = export.export_results

    def fake(**kw):
        if only is None or kw["start_date"].date() in only:
            raise RuntimeError("db boom")
        return real(**kw)
    monkeypatch.setattr(export, "export_results", fake)


def _invoke(argv):
    import cli
    return CliRunner().invoke(cli.cli, list(argv))


def _base(monkeypatch, argv):
    """The same run with the new helper made a no-op: the base command's output and exit (its one other change, the
    --days 1 return value kept in a name, prints nothing)."""
    import cli
    real = cli._results_failed_exit
    monkeypatch.setattr(cli, "_results_failed_exit", lambda *a, **k: None)
    try:
        return _invoke(argv)
    finally:
        monkeypatch.setattr(cli, "_results_failed_exit", real)


def _files(root):
    ex = root / "exports"
    return sorted(p.name for p in ex.glob("*.json")) if ex.is_dir() else []


def _step_argvs():
    sys.path.insert(0, str(HOSTING))
    import chains
    import laptop_routine as lr
    step4 = next(st for st in lr.DAILY if st.label == "4")
    mlb_morning = [s for s in chains.CHAINS["mlb-morning"]["steps"] if s[0] == "export-results"]
    return list(step4.argv), mlb_morning


# ---- (a) the mlb MLB call, --days 1: one named last line, exit 1, every line above it the base's ----------------

@pytest.mark.parametrize("name", sorted(MLB_ARGVS))
def test_a_failed_day_ends_with_the_named_line_and_exit_1(iso_db, monkeypatch, name):
    import cli
    _boom(monkeypatch)
    argv = MLB_ARGVS[name]
    base = _base(monkeypatch, argv)
    assert base.exit_code == 0 and base.output == "✗ Results export failed: db boom\n"     # the base, swallowed
    r = _invoke(argv)
    assert r.exit_code == 1
    assert r.output == base.output + cli.results_failed_line(["2026-11-29"]) + "\n"
    assert r.output.splitlines()[-1] == \
        "export-results: 1 slate day(s) failed (results export raised) for mlb MLB: 2026-11-29"
    assert _files(iso_db) == []                                                   # nothing written, as before


def test_the_routines_step_4_and_mlb_mornings_step_are_this_call(iso_db, monkeypatch):
    step4, mlb_morning = _step_argvs()
    assert step4 == ["export-results", "--sport", "mlb", "--competition", "MLB"]
    assert mlb_morning == [["export-results", "--sport", "mlb", "--competition", "MLB"]]
    _boom(monkeypatch)
    for argv in (step4, *mlb_morning):
        r = _invoke(argv)
        assert r.exit_code == 1 and r.output.splitlines()[-1].startswith("export-results: 1 slate day(s) failed")


def test_with_date_and_out_the_failed_day_is_that_date(iso_db, monkeypatch):
    import cli
    _boom(monkeypatch)
    argv = [*MLB_ARGVS["mlb"], "--date", "2026-10-18", "--out", str(iso_db / "m.json")]
    base = _base(monkeypatch, argv)
    r = _invoke(argv)
    assert base.exit_code == 0 and r.exit_code == 1
    assert r.output == base.output + cli.results_failed_line(["2026-10-18"]) + "\n"
    assert not (iso_db / "m.json").exists()


# ---- (b) the mlb MLB call, --days 3 ------------------------------------------------------------------------------

def test_days_3_every_day_failed_the_window_line_then_the_named_line(iso_db, monkeypatch):
    _boom(monkeypatch)
    argv = [*MLB_ARGVS["mlb"], "--days", "3"]
    base = _base(monkeypatch, argv)
    assert base.exit_code == 0
    assert base.output.splitlines() == [
        "✗ Results export failed: db boom (slate day 2026-11-27)",
        "✗ Results export failed: db boom (slate day 2026-11-28)",
        "✗ Results export failed: db boom",
        "results window: --days 3, slate days 2026-11-27 .. 2026-11-29 (08:00 UTC each) · written 0, yesterday's "
        "always · no graded game, not written 0 · failed 3 (2026-11-27, 2026-11-28, 2026-11-29)"]
    r = _invoke(argv)
    assert r.exit_code == 1
    assert r.output == base.output + ("export-results: 3 slate day(s) failed (results export raised) for mlb MLB: "
                                      "2026-11-27, 2026-11-28, 2026-11-29\n")


def test_days_3_earlier_days_failed_yesterday_written_exit_1(iso_db, monkeypatch):
    _boom(monkeypatch, only={date(2026, 11, 27), date(2026, 11, 28)})
    argv = [*MLB_ARGVS["mlb"], "--days", "3"]
    base = _base(monkeypatch, argv)
    for p in (iso_db / "exports").glob("*.json"):
        p.unlink()
    r = _invoke(argv)
    assert base.exit_code == 0 and r.exit_code == 1
    assert ZERO_LINE in r.output.splitlines()
    assert r.output == base.output + ("export-results: 2 slate day(s) failed (results export raised) for mlb MLB: "
                                      "2026-11-27, 2026-11-28\n")
    assert _files(iso_db) == ["mlb_MLB_results_2026-11-29.json"]                  # yesterday's, always


def test_days_3_an_earlier_day_that_raises_outside_the_writer_counts(iso_db, monkeypatch):
    """An earlier day's exception after the writer (here the vs-close console line on a stubbed one-row payload) is
    that day's "failed" in the window line, as before; it is named on the last line, exit 1."""
    from src.walters import export, vs_close
    real = export.export_results

    def one_row(**kw):
        if kw["start_date"].date() == date(2026, 11, 28):
            return json.dumps({"count": 1, "results": [], "record": {}})
        return real(**kw)
    monkeypatch.setattr(export, "export_results", one_row)
    monkeypatch.setattr(vs_close, "line", lambda block: (_ for _ in ()).throw(RuntimeError("console boom")))
    argv = [*MLB_ARGVS["mlb"], "--days", "3"]
    base = _base(monkeypatch, argv)
    r = _invoke(argv)
    assert base.exit_code == 0 and r.exit_code == 1
    assert "failed 1 (2026-11-28)" in r.output and "console boom" in r.output
    assert r.output == base.output + ("export-results: 1 slate day(s) failed (results export raised) for mlb MLB: "
                                      "2026-11-28\n")


def test_days_3_with_no_failure_prints_no_new_line(iso_db, monkeypatch):
    argv = [*MLB_ARGVS["mlb"], "--days", "3"]
    base = _base(monkeypatch, argv)
    r = _invoke(argv)
    assert r.exit_code == base.exit_code == 0 and r.output == base.output
    assert not any(ln.startswith("export-results:") for ln in r.output.splitlines())


# ---- (d) the routine state (Q1): a day with no graded game -------------------------------------------------------

@pytest.mark.parametrize("name", sorted(MLB_ARGVS))
def test_a_day_with_no_graded_game_is_one_named_line_exit_0(iso_db, monkeypatch, name):
    r = _invoke(MLB_ARGVS[name])
    assert r.exit_code == 0
    assert r.output == ZERO_LINE + "\n"
    assert _files(iso_db) == ["mlb_MLB_results_2026-11-29.json"]
    assert json.loads((iso_db / "exports" / "mlb_MLB_results_2026-11-29.json").read_text())["count"] == 0


# ---- (c) graded games: unchanged ---------------------------------------------------------------------------------

@pytest.fixture
def graded_db(tmp_path, monkeypatch):
    """tests/test_void_redated.py's MLB world (two graded games, 50548 and 50547) on its own throwaway SQLite file."""
    from src.db import database
    from src.db.schema import Base
    from tests.test_void_redated import _mlb_world
    eng = create_engine(f"sqlite:///{tmp_path / 'graded.db'}", future=True)
    Base.metadata.create_all(eng)
    monkeypatch.setattr(database, "SessionLocal",
                        sessionmaker(bind=eng, autoflush=False, autocommit=False, future=True,
                                     expire_on_commit=False))
    monkeypatch.chdir(tmp_path)
    _mlb_world()
    yield tmp_path
    eng.dispose()


@pytest.mark.parametrize("day", ["2026-10-18", "2026-10-15"])
def test_graded_games_print_as_before_and_exit_0(graded_db, monkeypatch, day):
    argv = [*MLB_ARGVS["mlb"], "--date", day, "--out", str(graded_db / "m.json")]
    base = _base(monkeypatch, argv)
    r = _invoke(argv)
    assert r.exit_code == base.exit_code == 0 and r.output == base.output
    assert r.output.startswith("✓ Wrote 1 results to ")
    assert not any(ln.startswith("export-results:") for ln in r.output.splitlines())
    assert json.loads((graded_db / "m.json").read_text())["count"] == 1


# ---- (e) soccer and every other competition: byte for byte the base, exit 0 (Q2) ---------------------------------

def _soccer_argvs():
    sys.path.insert(0, str(HOSTING))
    import chains
    refresh = [s for s in chains.CHAINS["soccer-refresh"]["steps"] if s[0] == "export-results"]
    assert refresh == [["export-results", "--sport", "soccer", "--competition", "PL"]]
    assert chains.PL_RESULTS_STEP == ["export-results", "--sport", "soccer", "--competition", "PL", "--days", "7"]
    return {"morning-after --days 7": chains.PL_RESULTS_STEP, "refresh --days 1": refresh[0],
            "--days 3": ["export-results", "--sport", "soccer", "--competition", "PL", "--days", "3"]}


def _days_lines(days):
    lines = [f"✗ Results export failed: db boom (slate day 2026-11-{29 - k})" for k in range(days - 1, 0, -1)]
    lines.append("✗ Results export failed: db boom")
    if days > 1:
        first = f"2026-11-{30 - days}"
        dates = ", ".join(f"2026-11-{29 - k}" for k in range(days - 1, -1, -1))
        lines.append(f"results window: --days {days}, slate days {first} .. 2026-11-29 (08:00 UTC each) · written 0, "
                     f"yesterday's always · no graded game, not written 0 · failed {days} ({dates})")
    return lines


@pytest.mark.parametrize("name", ["morning-after --days 7", "refresh --days 1", "--days 3"])
def test_soccer_with_a_failing_day_is_unchanged_exit_0(iso_db, monkeypatch, name):
    _boom(monkeypatch)
    argv = _soccer_argvs()[name]
    days = int(argv[argv.index("--days") + 1]) if "--days" in argv else 1
    base = _base(monkeypatch, argv)
    r = _invoke(argv)
    assert r.exit_code == base.exit_code == 0
    assert r.output == base.output
    assert r.output.splitlines() == _days_lines(days)                             # the probe's lines, literally
    assert _files(iso_db) == []


@pytest.mark.parametrize("argv", [
    ["export-results", "--sport", "mlb", "--competition", "MLB2"],
    ["export-results", "--sport", "mlb", "--competition", "MLB2", "--days", "3"],
    ["export-results", "--sport", "soccer", "--competition", "MLB"],
])
def test_another_competition_with_a_failing_day_is_unchanged_exit_0(iso_db, monkeypatch, argv):
    _boom(monkeypatch)
    base = _base(monkeypatch, argv)
    r = _invoke(argv)
    assert r.exit_code == base.exit_code == 0 and r.output == base.output
    assert not any(ln.startswith("export-results:") for ln in r.output.splitlines())


def test_the_helper_is_scoped_by_sport_and_competition_alone():
    import cli
    for sport, code in ((Sport.SOCCER, "PL"), (Sport.SOCCER, "MLB"), (Sport.MLB, "MLB2"), (Sport.MLB, "mlb"),
                        (Sport.MLB, "")):
        assert cli._results_failed_exit(sport, code, ["2026-11-29"]) is None
    assert cli._results_failed_exit(Sport.MLB, "MLB", []) is None
    with pytest.raises(SystemExit) as e:
        cli._results_failed_exit(Sport.MLB, "MLB", ["2026-11-29"])
    assert e.value.code == 1


# ---- (g) an unknown code still refuses, exit 2 -------------------------------------------------------------------

@pytest.mark.parametrize("extra", [[], ["--days", "3"]])
def test_an_unknown_code_still_refuses_exit_2(iso_db, extra):
    r = _invoke(["export-results", "--sport", "mlb", "--competition", "NOPE", *extra])
    assert r.exit_code == 2 and len(r.output.splitlines()) == 1
    assert r.output.startswith("REFUSED: unknown competition code 'NOPE': ")
    assert _files(iso_db) == []


# ---- (i) the words; (h) no runner's reader takes the line for something else -------------------------------------

def test_the_lines_words_are_pinned():
    import cli
    assert cli.results_failed_line(["2026-11-29"]) == \
        "export-results: 1 slate day(s) failed (results export raised) for mlb MLB: 2026-11-29"
    assert cli.results_failed_line(["2026-11-27", "2026-11-29"]) == \
        "export-results: 2 slate day(s) failed (results export raised) for mlb MLB: 2026-11-27, 2026-11-29"


def test_no_new_line_is_read_by_a_runner_as_something_else():
    """sp_run's retry classifier, exception line and count lines, its SP-PAGE prefix, the laptop routine's sync echo
    and closing's failure markers: none takes the new line for another thing; it never starts with ✓ or ✗."""
    import re

    import cli
    sys.path.insert(0, str(HOSTING))
    import closing
    import laptop_routine
    import sp_run
    new = [cli.results_failed_line(["2026-11-29"]),
           cli.results_failed_line(["2026-11-23", "2026-11-24", "2026-11-25", "2026-11-26", "2026-11-27",
                                    "2026-11-28", "2026-11-29"])]
    counts = [v for k, v in vars(sp_run).items() if k.endswith("_LINE") and isinstance(v, re.Pattern)]
    for ln in new:
        assert not sp_run._TRANSIENT.search(ln) and not sp_run._EXC_LINE.match(ln), ln
        assert not laptop_routine.SYNC_ECHO.search(ln), ln
        assert not any(p.search(ln) for p in counts), ln
        assert not any(ln.startswith(m) for ms in closing.STEP_FAILURE_MARKERS.values() for m in ms), ln
        assert not ln.startswith(("SP-PAGE:", "✓", "✗")) and "refus" not in ln.lower(), ln
        assert sp_run.transient_class(1, [ln]) is None                          # never retried
