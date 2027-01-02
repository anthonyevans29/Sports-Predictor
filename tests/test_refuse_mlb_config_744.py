"""ARCHITECT 2026-12-21, addendum 744 item 4(f) (#746): "THE CONFIGURATION IS FROZEN (499 Q9). set-config and
set-home-boost refuse for MLB, every field, before any write: one named line citing this item, exit 2. This takes in
601 item 4(f) A25, which leaves PR TWO. The parameters stay in the stored row and in the dataclass. train --sport mlb
is untouched: it mints a candidate row and promotes nothing, and once #1325 is on a machine no command promotes one
there." And 4(h): "nobody runs set-config or set-home-boost there, from the command line or from any page."

In tests/test_refuse_mlb_improve_736.py's form, on the throwaway database tests/conftest.py sets up:
- every BaseballConfig field (and one unknown name), every --sport spelling, with and without --yes: a snapshot of the
  database (every table's row count, every model_versions row in full, the sha256 of the whole dump) is identical
  before and after, exit 2, exactly one line, "✗ " and the refusal's words; a control proves the snapshot sees an
  update;
- the refusal is reached before any call: spies on the session, the editor and the training readers record nothing;
- the editor itself refuses MLB for any other caller; soccer passes its guard;
- Click's own usage errors write nothing; no page names either command; train --sport mlb is untouched.
The database is seeded so that a run that did not refuse WOULD write (an MLB production row whose stored values differ
from the ones given); the seeded rows are removed after, and any other MLB production row is set aside during the
test and restored after.
"""
import hashlib
from datetime import timedelta
from pathlib import Path

import pytest
from click.testing import CliRunner
from sqlalchemy import inspect, text

from src.db.database import get_engine, init_db, session_scope
from src.db.schema import Competition, Match, MatchStatus, ModelVersion, Sport, Team
from src.models.baseball import BaseballConfig
from src.timeutil import utc_now_naive
from src.walters import training as tr

ROOT = Path(__file__).resolve().parent.parent
COMP, SEASON = "MLB744C", "2097"
PROD = "p744"
SET_ASIDE = "set-aside-744"

SET_CONFIG_LINE = (
    "`set-config` is REFUSED for MLB (addendum 744 item 4(f); #746): MLB v2's configuration is frozen (499 Q9), every "
    "field; the parameters stay in the stored row and in the dataclass. An MLB model change is a declared candidate "
    "against the pitcher-less arm at 0.0050 (499 Q1(b)). Nothing was read or written.")
HOME_BOOST_LINE = (
    "`set-home-boost` is REFUSED for MLB (addendum 744 item 4(f); #746): MLB v2's configuration is frozen (499 Q9), "
    "home_run_boost with every other field; the parameters stay in the stored row and in the dataclass. An MLB model "
    "change is a declared candidate against the pitcher-less arm at 0.0050 (499 Q1(b)). Nothing was read or written.")

FIELDS = sorted(BaseballConfig().as_dict())
UNKNOWN = "no_such_field"
SEEDED_CONFIG = {"home_run_boost": 0.08, "market_blend_enabled": True, "market_blend_w": 0.5}
SPORTS = ([], ["--sport", "mlb"], ["--sport", "baseball"])
CONFIRM = ((["--yes"], None), ([], "y\n"))


def _value(field):
    """A value the editor would accept and that differs from the seeded one: a run that did not refuse would write."""
    import cli

    if field == "pitcher_anchor_mode":
        return "league"
    if field == "market_blend_enabled":
        return "false"
    if field in ("recal_enabled", "run_shrink_enabled", "starter_eff_ip_enabled"):
        return "true"
    if field in cli._EDITABLE_BASEBALL_FIELDS:
        typ, lo, hi = cli._EDITABLE_BASEBALL_FIELDS[field]
        return str(typ(lo + (hi - lo) * 0.3))
    return "1"


def _cleanup():
    with session_scope() as s:
        s.query(ModelVersion).filter(ModelVersion.sport == Sport.MLB,
                                     ModelVersion.version == PROD).delete(synchronize_session=False)
        comp = s.query(Competition).filter_by(code=COMP).one_or_none()
        if comp is not None:
            s.query(Match).filter(Match.competition_id == comp.id).delete(synchronize_session=False)
            s.query(Team).filter(Team.sport == Sport.MLB,
                                 Team.name.in_(["T744 A", "T744 B"])).delete(synchronize_session=False)
            s.delete(comp)


@pytest.fixture
def seeded():
    """One MLB production row "p744" with stored values that differ from every value given, and 40 finished MLB games
    (train_fresh's input). Any other MLB production row is set aside (status SET_ASIDE) for the test, so "p744" is the
    one production row, and restored after."""
    init_db()
    _cleanup()
    fam = tr._family_for(Sport.MLB)
    with session_scope() as s:
        others = [mv.id for mv in s.query(ModelVersion).filter(ModelVersion.sport == Sport.MLB,
                                                               ModelVersion.status == "production")]
        for mv in s.query(ModelVersion).filter(ModelVersion.id.in_(others)):
            mv.status = SET_ASIDE
        c = Competition(sport=Sport.MLB, code=COMP, name="744 fixture", area="US", type="LEAGUE")
        s.add(c)
        s.flush()
        a, b = Team(sport=Sport.MLB, name="T744 A"), Team(sport=Sport.MLB, name="T744 B")
        s.add_all([a, b])
        s.flush()
        now = utc_now_naive()
        for g in range(40):
            s.add(Match(sport=Sport.MLB, competition_id=c.id, season=SEASON,
                        utc_date=now - timedelta(days=1 + g % 25), status=MatchStatus.FINISHED,
                        home_team_id=a.id, away_team_id=b.id, home_score=3 + g % 4, away_score=2 + g % 5))
        s.add(ModelVersion(sport=Sport.MLB, model_family=fam, version=PROD, status="production",
                           parameters={"baseball_config": dict(SEEDED_CONFIG)}))
    try:
        yield
    finally:
        _cleanup()
        with session_scope() as s:
            for mv in s.query(ModelVersion).filter(ModelVersion.id.in_(others)):
                mv.status = "production"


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


def _runs():
    """(name, argv, input, line): set-config for every field and the unknown one, set-home-boost; every --sport
    spelling; with --yes and without (a "y" typed at the prompt)."""
    out = []
    for f in FIELDS + [UNKNOWN]:
        for sp in SPORTS:
            for flag, typed in CONFIRM:
                argv = ["set-config", "--field", f, "--value", _value(f), *sp, *flag]
                out.append((" ".join(argv), argv, typed, SET_CONFIG_LINE))
    for sp in SPORTS:
        for flag, typed in CONFIRM:
            argv = ["set-home-boost", "--value", "0.15", *sp, *flag]
            out.append((" ".join(argv), argv, typed, HOME_BOOST_LINE))
    return out


def test_the_two_refusal_texts_are_pinned():
    import cli

    assert cli.MLB_SET_CONFIG_REFUSAL == SET_CONFIG_LINE
    assert cli.MLB_SET_HOME_BOOST_REFUSAL == HOME_BOOST_LINE
    assert issubclass(cli.MlbConfigFrozen, RuntimeError)
    assert not issubclass(cli.MlbConfigFrozen, ValueError)
    for line in (SET_CONFIG_LINE, HOME_BOOST_LINE):
        assert "[" not in line                                           # nothing Rich markup could misread
        assert "addendum 744 item 4(f)" in line


def test_every_field_is_enumerated():
    import cli

    assert len(FIELDS) == 20
    assert set(cli._EDITABLE_BASEBALL_FIELDS) | {"pitcher_anchor_mode", "recal_enabled", "market_blend_enabled",
                                                 "run_shrink_enabled", "starter_eff_ip_enabled"} == set(FIELDS)
    assert len(_runs()) == 132


def test_every_field_every_spelling_nothing_changes_one_line_exit_2(seeded):
    import cli

    for name, argv, typed, line in _runs():
        before = _snap()
        r = CliRunner().invoke(cli.cli, argv, input=typed)
        after = _snap()
        assert before[0] == after[0], name                             # every table's row count
        assert before[1] == after[1], name                             # every model_versions row, in full
        assert before[2] == after[2], name                             # the whole database
        assert r.exit_code == 2, (name, r.output)
        assert r.output == f"✗ {line}\n", (name, r.output)               # one line, exactly
        assert len(r.output.splitlines()) == 1, name
    with session_scope() as s:
        mv = s.query(ModelVersion).filter_by(version=PROD).one()
        assert mv.status == "production" and mv.parameters == {"baseball_config": SEEDED_CONFIG}
    # the control: the snapshot sees an update that adds no row
    before = _snap()
    with session_scope() as s:
        s.query(ModelVersion).filter_by(version=PROD).one().notes = "control"
    after = _snap()
    assert before[0] == after[0] and before[1] != after[1] and before[2] != after[2]


class _Reached(Exception):
    pass


def test_refused_before_any_call(monkeypatch):
    """Both commands, every --sport spelling, with the session, the editor and the training readers it calls spied:
    the one line, exit 2, nothing called."""
    import cli

    calls = []

    def spy_for(name):
        def spy(*a, **k):
            calls.append(name)
            raise _Reached(name)
        return spy
    monkeypatch.setattr(cli, "session_scope", spy_for("session_scope"))
    monkeypatch.setattr(cli, "_apply_production_config_edit", spy_for("_apply_production_config_edit"))
    monkeypatch.setattr(tr, "_current_production_version", spy_for("_current_production_version"))
    monkeypatch.setattr(tr, "_family_for", spy_for("_family_for"))
    for sp in SPORTS:
        for argv, line in ((["set-config", "--field", "home_run_boost", "--value", "0.2"], SET_CONFIG_LINE),
                           (["set-config", "--field", UNKNOWN, "--value", "1"], SET_CONFIG_LINE),
                           (["set-home-boost", "--value", "0.2"], HOME_BOOST_LINE)):
            r = CliRunner().invoke(cli.cli, argv + sp + ["--yes"])
            assert r.exit_code == 2 and r.output == f"✗ {line}\n", (argv, sp, r.output)
    assert calls == []


def test_the_editor_refuses_mlb_for_any_caller(monkeypatch):
    import cli

    def sentinel(*a, **k):
        raise _Reached("session_scope")
    monkeypatch.setattr(cli, "session_scope", sentinel)
    for f in FIELDS + [UNKNOWN]:
        with pytest.raises(cli.MlbConfigFrozen) as ei:
            cli._apply_production_config_edit(Sport.MLB, f, _value(f), True)
        assert str(ei.value) == SET_CONFIG_LINE, f
    # the control: another sport passes the guard and the field check, and reaches the session
    with pytest.raises(_Reached):
        cli._apply_production_config_edit(Sport.SOCCER, "home_run_boost", "0.2", True)


def test_clicks_own_errors_write_nothing(seeded):
    """A malformed invocation keeps Click's own usage error, exit 2 before the callback, and writes nothing."""
    import cli

    for argv in (["set-config", "--field", "home_run_boost"],
                 ["set-config", "--value", "1"],
                 ["set-home-boost", "--value", "abc"],
                 ["set-config", "--sport", "soccer", "--field", "home_run_boost", "--value", "0.2", "--yes"]):
        before = _snap()
        r = CliRunner().invoke(cli.cli, argv)
        assert r.exit_code == 2, (argv, r.output)
        assert "REFUSED" not in r.output, argv
        assert _snap() == before, argv


def test_no_page_runs_either():
    """4(h): "from the command line or from any page". No page names either command or the editor."""
    from src.web.routes import admin

    names = ("set-config", "set-home-boost", "set_config_cmd", "set_home_boost_cmd", "_apply_production_config_edit")
    files = [p for p in (ROOT / "src" / "web").rglob("*") if p.suffix in (".py", ".html", ".js")]
    assert len(files) > 10
    for p in files:
        body = p.read_text(encoding="utf-8")
        for n in names:
            assert n not in body, (str(p.relative_to(ROOT)), n)
    assert admin.ACTIONS and not [k for k in admin.ACTIONS if "config" in k or "boost" in k]


def test_train_mlb_is_untouched(seeded):
    """4(f): "train --sport mlb is untouched: it mints a candidate row and promotes nothing"."""
    def rows():
        with session_scope() as s:
            return {mv.version: (mv.status, mv.parameters, mv.parent_version)
                    for mv in s.query(ModelVersion).filter(ModelVersion.sport == Sport.MLB)}

    before = rows()
    res = tr.train_fresh(Sport.MLB)
    try:
        after = rows()
        assert set(after) - set(before) == {res.version}
        assert after[res.version][0] == "candidate" and after[res.version][2] == PROD
        assert {v: after[v] for v in before} == before                 # every earlier row, unchanged in full
        assert after[PROD][0] == "production"
    finally:
        with session_scope() as s:
            s.query(ModelVersion).filter(ModelVersion.sport == Sport.MLB,
                                         ModelVersion.version == res.version).delete(synchronize_session=False)
