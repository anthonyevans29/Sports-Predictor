"""THE BLEND LEAVES THE LIVE MLB PATH (ARCHITECT 2026-12-21, addendum 744 item 4; #746; GATE-CLASS).

  (b) "RULED: THE BLEND LEAVES THE LIVE MLB PATH. No MLB row the live path prices from the 2027 season on is
      blended, whatever the stored configuration says. By code, as 601 item 4(g) did for the layer: no row of
      model_versions is written on either machine, and the version stays "v2"."
  (d) "THE RECORD KEY. factor_breakdown's market_blend stays on every MLB row the path prices: applied false,
      enabled false, w null, market_home null, market_away null, and one new key, retired, value "addendum
      744". A reader that must tell a 2027 row from a 2026 row reads that key, never an absence (601 item
      4(e)'s rule). The stored parameters are left as they are."
  (e) "THE PARITY TEST of 601 item 4(d) moves from the figure before the blend to the stored figure itself: on
      the same fixture rows, profiles and config, with stored book rows and without, the stored home
      probability equals the OFF arm's one call, to the float."

Here: the record and its reader; the branch gone from the live function's code; the K6 fixture priced under stored
configurations with the blend on at 0.5 and 1.0, the recorded run's and the blend off, each storing the OFF call to the
float with the 744 record; no model_versions row written; v2's configuration as the live path builds it from the 13
stored keys, field by field (addendum 749 item 2(e)), and the three numbers beside it (753 item 5(a)); the actionable
receipt's reading of the record; and the section F readers' printed words (4(g)). The parity on the LV fixture is
tests/test_mlb_pitchers_v1.py's test_744_parity_*. Throwaway DB only (tests/conftest.py); nothing under data/, no
network.
"""
import dataclasses
import hashlib
import inspect
import json
import re
import sys
from pathlib import Path

import pytest
from sqlalchemy import text

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(Path(__file__).resolve().parent))

REC_744 = {"applied": False, "enabled": False, "w": None, "market_home": None, "market_away": None,
           "retired": "addendum 744"}
_RECORDED = next(e for e in json.loads((ROOT / "docs" / "registry" / "experiments.json").read_text())
                 if e.get("id") == "mlb-pitchers-v1")["run"]["result"]
# the K6 fixture's two versions as mlb_blend_fixture builds them, and two more: w 1.0 and the recorded run's config
K6_CONFIGS = {"k6-blend-on": {"market_blend_enabled": True, "market_blend_w": 0.5},
              "k744-w1": {"market_blend_enabled": True, "market_blend_w": 1.0},
              "k744-recorded": _RECORDED["baseball_config"],
              "k6-blend-off": {"market_blend_enabled": False, "market_blend_w": 0.5}}

# the baseball_config of v2's production row, as stored on both machines (ARCHITECT 2026-12-22, addendum 749 items 2(a)
# and 2(b)): its 13 keys and values
V2_STORED = {"default_total_line": 8.5, "dispersion_k": 4.0, "home_run_boost": 0.08, "league_era": 4.2,
             "league_runs_per_game": 8.83, "market_blend_enabled": True, "max_runs": 20, "pyth_exponent": 1.83,
             "recal_enabled": True, "run_shrink_enabled": True, "run_shrink_frac": 0.35,
             "starter_eff_ip_enabled": True, "starter_ip_per_start": 7.0}
V2_STORED_SHA256 = "4244429782bb2c3ed74429be43ae0cad0a37d66ba4294abe42b3cf609d94d411"   # of its canonical JSON
# the seven fields the row does not store: "A default that moved would change v2 with no row touched" (749 item 2(e))
V2_FROM_DEFAULTS = {"pitcher_anchor_mode": "team_ra", "pitcher_damping": 0.35, "recal_lo": 0.60, "recal_hi": 0.70,
                    "recal_target": 0.555, "market_blend_w": 0.5, "run_shrink_mean": 4.4}


def _versions(configs, **beside):
    """Each version added if absent (another test may have removed MLB model_versions rows since the first build);
    `beside`: what the row's parameters hold beside its baseball_config."""
    from src.db.database import session_scope
    from src.db.schema import ModelVersion, Sport

    with session_scope() as s:
        for v, c in configs.items():
            if s.query(ModelVersion).filter_by(version=v).one_or_none() is None:
                s.add(ModelVersion(sport=Sport.MLB, model_family="mlb_pythag_negbin", version=v, status="candidate",
                                   parameters={"baseball_config": c, **beside}))


# ================================================================================================== (d) ==

def test_the_record_and_its_reader():
    from src.walters import training as tr

    a, b = tr.market_blend_record_744(), tr.market_blend_record_744()
    assert a == REC_744 and a is not b                                     # a new dict per row
    assert list(a) == ["applied", "enabled", "w", "market_home", "market_away", "retired"]
    assert (tr.MARKET_BLEND_RETIRED_KEY, tr.MARKET_BLEND_RETIRED) == ("retired", "addendum 744")
    assert tr.market_blend_retired({"market_blend": REC_744}) is True
    rec_2026 = {"applied": True, "enabled": True, "w": 0.5, "market_home": 0.6, "market_away": 0.4}
    for fb in (None, {}, {"market_blend": None}, {"market_blend": rec_2026},
               {"market_blend": {"retired": "addendum 745"}}, {"market_blend": {"retired": True}}, "retired"):
        assert tr.market_blend_retired(fb) is False, fb                    # never inferred from an absence


# ================================================================================================== (b) ==

def test_the_branch_left_the_live_function():
    """Read from the source of the live function itself, its # comments stripped (as test_746 reads it)."""
    from src.walters import training

    src = inspect.getsource(training._generate_predictions_mlb)
    code = "\n".join(ln.split("#")[0] for ln in src.splitlines())
    for gone in ("market_blend_enabled", "market_blend_w", "close_1x2", "blend_applied(", "MarketSnapshot", '"1X2"'):
        assert gone not in code, gone
    assert "market_blend_record_744()" in code
    assert '"market_blend": _blend_rec' in code


@pytest.mark.parametrize("version", sorted(K6_CONFIGS))
def test_any_stored_configuration_prices_the_off_call(version, monkeypatch):
    """The K6 fixture (a priced book close, no 1X2 rows, an unpriced capture): under every stored configuration the
    stored (p_home, p_away) is the one call's own output and the OFF call on that config, to the float; the record is
    744 item 4(d)'s."""
    import mlb_blend_fixture as F
    import src.models.baseball as bb
    from src.models.baseball import BaseballConfig

    assert _RECORDED["production_version"] == "v2"
    assert _RECORDED["baseball_config"]["market_blend_enabled"] is True
    assert _RECORDED["baseball_config"]["market_blend_w"] == 0.5
    F.build()
    _versions(K6_CONFIGS)
    seen, real = [], bb.predict_game

    def spy(**kw):
        out = real(**kw)
        seen.append((kw, out.p_home, out.p_away))
        return out
    from src.walters import training as tr

    made, real_rec = [], tr.market_blend_record_744

    def rec_spy():
        made.append(real_rec())
        return made[-1]
    monkeypatch.setattr(bb, "predict_game", spy)
    monkeypatch.setattr(tr, "market_blend_record_744", rec_spy)
    got = F.run(version)
    monkeypatch.setattr(bb, "predict_game", real)
    monkeypatch.setattr(tr, "market_blend_record_744", real_rec)
    assert len(seen) == len(F.GAMES)                                       # in kickoff order: F.GAMES' order
    # a new record per row, made inside the per-match loop: one call per game, no dict shared between rows
    assert len(made) == len(F.GAMES) == len({id(r) for r in made}), version
    cfg = BaseballConfig(**K6_CONFIGS[version])
    for g, (kw, ph, pa) in zip(F.GAMES, seen):
        assert kw["config"] == cfg, (version, g)
        off = real(kw["home_profile"], kw["away_profile"], home_pitcher=None, away_pitcher=None, config=cfg)
        assert (got[g][0], got[g][1]) == (ph, pa) == (off.p_home, off.p_away), (version, g)
        assert got[g][2]["market_blend"] == REC_744, (version, g)


def test_no_model_versions_row_is_written():
    """4(b): "no row of model_versions is written". Every model_versions row, in full, and the model_version on each
    written Prediction are identical before and after a run under the blend-on version."""
    import mlb_blend_fixture as F
    from src.db.database import get_engine, session_scope
    from src.db.schema import Prediction
    from src.walters.training import _generate_predictions_mlb

    ids = F.build()
    _versions({F.V_ON: K6_CONFIGS[F.V_ON]})
    _generate_predictions_mlb(F.COMP, F.SEASON, model_version=F.V_ON)

    def snap():
        with get_engine().connect() as c:
            rows = [tuple(r) for r in c.execute(text("SELECT * FROM model_versions ORDER BY id")).all()]
        with session_scope() as s:
            mvs = {g: s.query(Prediction).filter_by(match_id=mid).one().model_version for g, mid in ids.items()}
        return rows, mvs

    before = snap()
    _generate_predictions_mlb(F.COMP, F.SEASON, model_version=F.V_ON)
    after = snap()
    assert before == after
    assert set(after[1].values()) == {F.V_ON}


def test_v2s_configuration_is_pinned_field_by_field(monkeypatch):
    """749 item 2(e): "THE FREEZE OF 744 item 4(f) COVERS THEM ... it pins, field by field, the configuration the live
    path builds from those 13 stored keys, the seven defaults among them, so that a moved default fails CI." Read where
    the live path hands it to predict_game, from a stored row whose configuration holds the 13 keys alone. The row also
    carries what 749 item 2(a) says production's does, an edit log and a games count (both made up here): the log records
    what was typed and never sets a field."""
    import mlb_blend_fixture as F
    import src.models.baseball as bb

    canon = json.dumps(V2_STORED, sort_keys=True, separators=(",", ":"), ensure_ascii=True).encode("ascii")
    assert (len(V2_STORED), len(canon), hashlib.sha256(canon).hexdigest()) == (13, 302, V2_STORED_SHA256)
    assert (len(V2_FROM_DEFAULTS), set(V2_STORED) & set(V2_FROM_DEFAULTS)) == (7, set())
    F.build()
    _versions({"k749-v2": V2_STORED}, trained_on_games=1,
              manual_config_edits=[{"field": "recal_lo", "from": 0.60, "to": 0.61, "at": "2026-01-01T00:00:00"}])
    seen, real = [], bb.predict_game

    def spy(**kw):
        seen.append(kw["config"])
        return real(**kw)
    monkeypatch.setattr(bb, "predict_game", spy)
    F.run("k749-v2")
    assert len(seen) == len(F.GAMES)
    pinned = {**V2_STORED, **V2_FROM_DEFAULTS}
    for cfg in seen:
        got = {f.name: getattr(cfg, f.name) for f in dataclasses.fields(cfg)}
        # a field added to the dataclass has a default v2's row does not store: it fails here too
        assert sorted(got) == sorted(pinned)
        moved = {k: (got[k], pinned[k]) for k in pinned if (type(got[k]), got[k]) != (type(pinned[k]), pinned[k])}
        assert not moved, f"v2's configuration moved, field: (built, pinned): {moved}"


def test_the_three_numbers_beside_the_configuration_are_pinned(tmp_path, monkeypatch):
    """ARCHITECT 2026-12-22, addendum 753 item 5(a): "THE FREEZE COVERS THEM. 744 item 5 freezes the reference arm, not
    a list of fields: whatever prices a 2027 row is in it". The three that no configuration holds, each by value at what
    the live path hands on: the 30 finished games below which earlier seasons are read, the 1,000 earlier rows (the
    latest), and the middle total line (of an even count, the upper of the two in the middle). In its own database
    file: over a thousand games stay out of the one the other tests share."""
    from datetime import datetime, timedelta

    from sqlalchemy import create_engine
    from sqlalchemy.orm import sessionmaker

    import src.models.baseball as bb
    from src.db import database
    from src.db.schema import Base, Competition, Match, MatchStatus, Odds, Prediction, Sport, Team
    from src.walters.training import _generate_predictions_mlb

    eng = create_engine(f"sqlite:///{tmp_path / 'numbers.db'}", future=True)
    Base.metadata.create_all(eng)
    monkeypatch.setattr(database, "SessionLocal", sessionmaker(bind=eng, autoflush=False, autocommit=False,
                                                               future=True, expire_on_commit=False))
    _versions({"k753-v2": V2_STORED})
    opening, first_start = datetime(2094, 4, 1, 23, 0), datetime(2094, 7, 1, 23, 0)
    # the lines each scheduled game holds, in the order stored, and the one the over is read against
    lines = [([9.5, 7.5, 9.0, 8.0], 9.0), ([10.0, 7.0, 8.5], 8.5), ([7.5, 9.5], 9.5), ([], None)]

    def handed_on(code, finished, earlier):
        """One competition of `finished` games this season and `earlier` last season, one a day; returns the kickoffs
        estimate_run_profiles was given, the total lines predict_game was given, and the stored lines."""
        with database.session_scope() as s:
            c = Competition(sport=Sport.MLB, code=code, name=code, area="US", type="LEAGUE")
            teams = [Team(sport=Sport.MLB, name=f"{code} T{i}") for i in range(2)]
            s.add_all([c, *teams])
            s.flush()

            def game(season, start, status, **scores):
                m = Match(sport=Sport.MLB, competition_id=c.id, season=season, utc_date=start, status=status,
                          home_team_id=teams[0].id, away_team_id=teams[1].id, **scores)
                s.add(m)
                return m
            for d in range(earlier):                                       # stored oldest first
                game("2093", opening - timedelta(days=earlier - d), MatchStatus.FINISHED, home_score=5, away_score=3)
            for d in range(finished):
                game("2094", opening + timedelta(days=d), MatchStatus.FINISHED, home_score=4, away_score=2)
            for i, (held, _) in enumerate(lines):
                m = game("2094", first_start + timedelta(days=i), MatchStatus.SCHEDULED)
                s.flush()
                for n, line in enumerate(held):
                    s.add(Odds(match_id=m.id, bookmaker=f"bk{n}", market="TOTALS", selection="OVER", line=line,
                               price_decimal=1.9, captured_at=first_start - timedelta(days=1), source="k753"))
        kickoffs, totals = [], []
        real_profiles, real_predict = bb.estimate_run_profiles, bb.predict_game

        def profiles_spy(rows, **kw):
            kickoffs.extend(r["utc_date"] for r in rows)
            return real_profiles(rows, **kw)

        def predict_spy(**kw):
            totals.append(kw["market_total_line"])
            return real_predict(**kw)
        with monkeypatch.context() as mp:
            mp.setattr(bb, "estimate_run_profiles", profiles_spy)
            mp.setattr(bb, "predict_game", predict_spy)
            _generate_predictions_mlb(code, "2094", model_version="k753-v2")
        with database.session_scope() as s:
            stored = [r.over_under_line for r in
                      s.query(Prediction).join(Match, Match.id == Prediction.match_id)
                      .join(Competition, Competition.id == Match.competition_id)
                      .filter(Competition.code == code).order_by(Match.utc_date)]
        return kickoffs, totals, stored

    try:
        # 30: at 30 finished games no earlier season is read; at 29 it is
        at_30, totals, stored = handed_on("K753A", finished=30, earlier=5)
        assert (len(at_30), min(at_30)) == (30, opening)
        at_29, _, _ = handed_on("K753B", finished=29, earlier=5)
        assert (len(at_29), min(at_29)) == (29 + 5, opening - timedelta(days=5))
        # 1,000: of 1,002 earlier games the latest 1,000 are read, and the two oldest are not
        capped, _, _ = handed_on("K753C", finished=29, earlier=1002)
        earlier = [k for k in capped if k < opening]
        assert (len(capped), len(earlier), min(earlier)) == (29 + 1000, 1000, opening - timedelta(days=1000))
        # the middle line, handed to the price and stored on the row; with no line held, none is handed on
        assert totals == [want for _, want in lines]
        assert stored[:3] == [want for _, want in lines[:3]]
    finally:
        eng.dispose()


def test_the_actionable_receipt_reads_the_744_record_as_model_alone():
    from src.walters import mlb_actionable as MA

    assert MA.blend_of({"market_blend": REC_744}) == "model alone"
    assert MA.BLENDS == ("blended", "model alone", "not recorded")


# ================================================================================================== (g) ==

# section F's readers whose printed words claimed a blend: the words gone, and what each says after (744 item 4(g))
OLD_PHRASES = ("raise w", "→ blend toward market", "the blend was built to tame", "confirms the blend's premise",
               "let blend work", "blend is doing the compression", "the fix is to blend toward the market",
               "— the 2026 form;", "compress to 50-60%; that's expected", "With blend live,", "the blended form",
               "the book never enters it")
NEW_PHRASES = {
    "recheck_cmd": (
        "Window start (default 2026-06-18, the market blend's go-live). The blend priced 2026 rows only: from the "
        "2027 season no MLB row is blended (addendum 744 item 4(b)).",
        "One-pass post-blend re-check; its 2026 rows were priced with the blend where it fired. Read-only. From the "
        "2027 season no MLB row is blended (addendum 744 item 4(b)): a 2027 row read here is the model alone. Answers "
        "the agenda we set in 2026:",
        "═══ POST-BLEND RE-CHECK (since {since}) — 2026 rows were priced with the blend where it fired; from the "
        "2027 season no MLB row is blended (addendum 744 item 4(b)), and a window reaching 2027 holds both ═══",
        "Post-blend (2026) most picks compressed to 50-60%; that was expected.",
        "Picks still landing in 60-70% post-blend (the blend priced 2026 rows only): n={bn},",
        "With the blend live (2026), few picks should reach 60-70% via disagreement.",
        "Pre-blend (2026): agree +5pp",
        "blend too weak. The weight is frozen with the configuration (set-config refuses MLB, addendum 744 item "
        "4(f)).",
        "recal is likely redundant; the configuration is frozen (addendum 744 item 4(f)), so a change is a declared "
        "candidate.",
        "(in 2026 the blend did the compression; the configuration is frozen, addendum 744 item 4(f)).",
    ),
    "calibration_market_cmd": (
        "in 2026 the market blend answered that; from the 2027 season it has left the live MLB path (addendum 744 "
        "item 4(b)) and the configuration is frozen (744 item 4(f)): a fix is a declared candidate.",
        "(the model is wrong when it fights the book). Even gap → overconfidence or variance. Either is a question "
        "for a declared candidate: the market blend left the live MLB path (addendum 744 item 4(b)) and the "
        "configuration is frozen (744 item 4(f)).",
    ),
    "market_alignment_cmd": (
        "some real edges and a few against-favorite picks. From the 2027 season the model number is unblended "
        "(addendum 744 item 4(b)): no book price enters its win probability.",
    ),
    "clv_report_cmd": (
        "(the premise of the 2026 market blend, which left the live MLB path from the 2027 season: addendum 744 "
        "item 4(b))",
    ),
}


def _words(fn):
    """The function's source with adjacent string literals joined and whitespace collapsed: the printed words."""
    src = inspect.getsource(fn)
    src = re.sub(r'"\s*\n\s*f?"', "", src)
    return " ".join(src.split())


def test_the_readers_say_what_holds_after():
    import cli

    for name, phrases in NEW_PHRASES.items():
        cmd = getattr(cli, name)
        words = _words(cmd.callback)
        for old in OLD_PHRASES:
            assert old not in words, (name, old)
        for new in phrases:
            assert " ".join(new.split()) in words, (name, new)
    since = next(p for p in cli.recheck_cmd.params if p.name == "since")
    assert since.help == NEW_PHRASES["recheck_cmd"][0] and since.default == "2026-06-18"
