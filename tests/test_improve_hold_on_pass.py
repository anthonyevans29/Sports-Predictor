"""H0-5 guard (2026-09-27): unattended `improve` may propose and reject, but a
PASS never auto-promotes under hold_on_pass — it is HELD, pages via an SP-PAGE
line, and only `ratify-candidate` promotes it (and only against an unchanged
baseline). The gate itself is stubbed here; only the promotion branch is tested.

ARCHITECT addendum 736 item 2(b) (#1310): `improve --sport mlb` and
`ratify-candidate --sport mlb` are now REFUSED before any read or write (the
loop's candidate was trained on its own holdout, so it was never a gate). The
loop these tests drove is unreachable for MLB, so each test now shows the
guard's intent through the refusal: with a PASS stubbed, nothing is promoted
and nothing is held, no SP-PAGE line is printed, and ratify promotes nothing,
whatever the hold, the baseline or the row's status. The stubs stay, so a run
that reached the loop would write and fail these tests. ratify_candidate's own
guards (stale baseline, not held, --yes) are tested through soccer at the end."""
import pytest
from click.testing import CliRunner
from sqlalchemy import select

import src.walters.training as tr
from src.db.database import init_db, session_scope
from src.db.schema import ModelVersion, Sport


class _TR:
    def __init__(self, v):
        self.version = v


@pytest.fixture
def ledger(monkeypatch):
    """Fresh MLB model ledger: PROD in production; train_fresh mints CAND."""
    init_db()
    fam = tr._family_for(Sport.MLB)
    with session_scope() as s:
        s.query(ModelVersion).filter(ModelVersion.sport == Sport.MLB).delete()
        s.add(ModelVersion(sport=Sport.MLB, model_family=fam, version="hold-prod",
                           status="production", parameters={}))

    def fake_train(sport, notes=""):
        with session_scope() as s:
            s.add(ModelVersion(sport=sport, model_family=fam, version="hold-cand",
                               parent_version=tr._current_production_version(s, sport),
                               status="candidate", parameters={}))
        return _TR("hold-cand")

    monkeypatch.setattr(tr, "evaluate_finished", lambda sport: 0)
    monkeypatch.setattr(tr, "train_fresh", fake_train)
    monkeypatch.setattr(tr, "_load_holdout_matches", lambda s, sport, cutoff: [object()] * 40)
    monkeypatch.setattr(tr, "_update_candidate_holdout_stats", lambda *a, **k: None)
    return fam


def _status():
    with session_scope() as s:
        return {mv.version: mv.status for mv in s.execute(
            select(ModelVersion).where(ModelVersion.sport == Sport.MLB)).scalars()}


def _scores(monkeypatch, cand, prod):
    monkeypatch.setattr(tr, "_score_model_on_holdout",
                        lambda s, v, h, sport: cand if v == "hold-cand" else prod)


def _held_row(fam, version="hold-cand", parent="hold-prod"):
    with session_scope() as s:
        s.add(ModelVersion(sport=Sport.MLB, model_family=fam, version=version, parent_version=parent,
                           status="held", parameters={}))


def test_pass_is_never_promoted_nor_held_under_hold(ledger, monkeypatch):
    _scores(monkeypatch, 0.680, 0.690)  # beats by 0.010 >= 0.005: a PASS, were it compared
    with pytest.raises(tr.LegacyMlbImproveRefused):
        tr.improve(sport=Sport.MLB, hold_on_pass=True)
    assert _status() == {"hold-prod": "production"}         # no candidate minted, nothing held


def test_pass_is_never_promoted_without_hold(ledger, monkeypatch):
    _scores(monkeypatch, 0.680, 0.690)
    with pytest.raises(tr.LegacyMlbImproveRefused):
        tr.improve(sport=Sport.MLB)                         # the default (no hold) promoted a PASS before 736
    assert _status() == {"hold-prod": "production"}


def test_reject_is_refused_alike(ledger, monkeypatch):
    _scores(monkeypatch, 0.689, 0.690)  # 0.001 < 0.005
    for hold in (True, False):
        with pytest.raises(tr.LegacyMlbImproveRefused):
            tr.improve(sport=Sport.MLB, hold_on_pass=hold)
    assert _status() == {"hold-prod": "production"}         # no rejected candidate written either


def test_cli_refuses_pages_nothing_and_ratify_promotes_nothing(ledger, monkeypatch):
    import cli
    _scores(monkeypatch, 0.680, 0.690)
    runner = CliRunner()
    out = runner.invoke(cli.cli, ["improve", "--sport", "mlb"],
                        env={"SP_IMPROVE_HOLD_ON_PASS": "1"})
    assert out.exit_code == 2, out.output
    assert out.output == f"✗ {tr.MLB_IMPROVE_REFUSAL}\n"
    assert "SP-PAGE" not in out.output
    assert _status() == {"hold-prod": "production"}
    # a held row (as an earlier loop left one): ratify refuses it, with and without --yes
    _held_row(ledger)
    for extra in ([], ["--yes"]):
        r = runner.invoke(cli.cli, ["ratify-candidate", "--sport", "mlb", "--version", "hold-cand", *extra])
        assert r.exit_code == 2 and r.output == f"✗ {tr.MLB_RATIFY_REFUSAL}\n", r.output
    assert _status() == {"hold-prod": "production", "hold-cand": "held"}


def test_ratify_refuses_mlb_before_its_own_checks(ledger, monkeypatch):
    _held_row(ledger)
    with session_scope() as s:  # production moved after the hold
        s.execute(select(ModelVersion).where(ModelVersion.version == "hold-prod")
                  ).scalar_one().status = "shelved"
        s.add(ModelVersion(sport=Sport.MLB, model_family=ledger, version="hold-other",
                           status="production", parameters={}))
    # stale, non-held, missing: each refused as MLB, before the stale/held checks read the row
    for version in ("hold-cand", "hold-other", "no-such-version"):
        with pytest.raises(tr.LegacyMlbImproveRefused, match="ratify-candidate --sport mlb` is REFUSED"):
            tr.ratify_candidate(Sport.MLB, version)
    assert _status() == {"hold-prod": "shelved", "hold-cand": "held", "hold-other": "production"}


# ratify_candidate's own guards still run for `ratify-candidate --sport soccer`, a command that can still promote a model
# to production: main tested them through MLB, which 736 now refuses, so they are tested here through soccer (the logic
# is the same; no held soccer row can be minted by improve since #209, so the rows are seeded).
SOC_PROD, SOC_CAND, SOC_OTHER = "soc736-prod", "soc736-cand", "soc736-other"
_PARKED = "parked-736-test"


def _soc_status():
    with session_scope() as s:
        return {mv.version: mv.status for mv in s.execute(
            select(ModelVersion).where(ModelVersion.sport == Sport.SOCCER,
                                       ModelVersion.version.in_([SOC_PROD, SOC_CAND, SOC_OTHER]))).scalars()}


@pytest.fixture
def soccer_ledger():
    """A soccer production row and a held candidate gated against it. Any soccer production row already in the
    throwaway database is parked for the test and restored after; the seeded rows are removed after."""
    init_db()
    fam = tr._family_for(Sport.SOCCER)
    mine = [SOC_PROD, SOC_CAND, SOC_OTHER]
    with session_scope() as s:
        s.query(ModelVersion).filter(ModelVersion.sport == Sport.SOCCER,
                                     ModelVersion.version.in_(mine)).delete(synchronize_session=False)
        parked = [mv.id for mv in s.execute(select(ModelVersion).where(
            ModelVersion.sport == Sport.SOCCER, ModelVersion.status == "production")).scalars()]
        s.query(ModelVersion).filter(ModelVersion.id.in_(parked)).update({"status": _PARKED},
                                                                          synchronize_session=False)
        s.add(ModelVersion(sport=Sport.SOCCER, model_family=fam, version=SOC_PROD, status="production",
                           parameters={}))
        s.add(ModelVersion(sport=Sport.SOCCER, model_family=fam, version=SOC_CAND, parent_version=SOC_PROD,
                           status="held", parameters={}))
    yield fam
    with session_scope() as s:
        s.query(ModelVersion).filter(ModelVersion.sport == Sport.SOCCER,
                                     ModelVersion.version.in_(mine)).delete(synchronize_session=False)
        s.query(ModelVersion).filter(ModelVersion.id.in_(parked)).update({"status": "production"},
                                                                          synchronize_session=False)


def test_soccer_ratify_refuses_stale_baseline_and_non_held(soccer_ledger):
    with session_scope() as s:  # production moved after the hold
        s.execute(select(ModelVersion).where(ModelVersion.sport == Sport.SOCCER,
                                             ModelVersion.version == SOC_PROD)).scalar_one().status = "shelved"
        s.add(ModelVersion(sport=Sport.SOCCER, model_family=soccer_ledger, version=SOC_OTHER,
                           status="production", parameters={}))
    with pytest.raises(ValueError, match="stale verdict"):
        tr.ratify_candidate(Sport.SOCCER, SOC_CAND)
    with pytest.raises(ValueError, match="not 'held'"):
        tr.ratify_candidate(Sport.SOCCER, SOC_OTHER)
    assert _soc_status() == {SOC_PROD: "shelved", SOC_CAND: "held", SOC_OTHER: "production"}


def test_soccer_cli_ratify_is_explicit_and_promotes(soccer_ledger):
    import cli
    runner = CliRunner()
    # ratification must be explicit
    assert runner.invoke(cli.cli, ["ratify-candidate", "--sport", "soccer", "--version", SOC_CAND]).exit_code == 2
    assert _soc_status() == {SOC_PROD: "production", SOC_CAND: "held"}
    ok = runner.invoke(cli.cli, ["ratify-candidate", "--sport", "soccer", "--version", SOC_CAND, "--yes"])
    assert ok.exit_code == 0 and "RATIFIED" in ok.output, ok.output
    assert _soc_status() == {SOC_PROD: "shelved", SOC_CAND: "production"}
