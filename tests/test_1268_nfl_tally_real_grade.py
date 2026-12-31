"""#1268 (ARCHITECT 2026-12-14, addendum 711 item 5(d)(iii)): "one test that runs the real grade_nfl through
results-tally's NFL section and fails when a key the section reads is absent."

Every other test of the section's lines monkeypatches grade_nfl with a hand-written dict that carries the old names,
so a key renamed in grade_nfl alone passed CI while RESULTS.md and results_tally.json went wrong: a key read by index
turns the whole section into "Grade unavailable.", a key read by .get() falls through to the no-snapshot line, and
nothing fails (DEV 2's answer on #1268, "Hazards a rename meets"). Here the REAL grade_nfl runs on an isolated
throwaway database (synthetic teams and figures only), its dict is wrapped so every key the section reads is recorded,
nested dicts included, and the test fails when any key read is absent from what grade_nfl returned.

The second runs grade_nfl's other return (every game void), and the last proves the check bites: one key removed
from the real dict at a time, the read is named as absent."""
import math
from datetime import datetime, timedelta

import pytest

from tests.test_record_vs_close import iso_db  # noqa: F401  (a fixture: a throwaway SQLite, cwd = tmp_path)
from tests.test_void_redated import write_closing

pytestmark = pytest.mark.usefixtures("iso_db")

# fixed kickoffs of one season (the section reads the season to date, never a rolling window), none at the
# provider's 04:00Z placeholder: two live, one live game MOVED since its closing run (void: re-dated, out of every
# tally and named on the Void line), and one before nfl_predict.NFL_LIVE_SINCE (2026-09-22): pre-live
SHADOW_KO, TOP_KO = datetime(2026, 11, 1, 18, 0), datetime(2026, 11, 8, 18, 0)
MOVED_KO, MOVED_RECORDED = datetime(2026, 11, 15, 20, 25), datetime(2026, 11, 15, 17, 0)
PRE_LIVE_KO = datetime(2026, 9, 10, 0, 20)
MOVED_LABEL = "void: re-dated 2026-11-15 17:00Z → 2026-11-15 20:25Z"
TITLE = "## NFL (live since Week 3, 2026-09-22)"


class _Reads(dict):
    """A dict that records each key read from it (by [] or .get), as a dotted path; nested dicts are wrapped too."""

    def __init__(self, data, seen, prefix=""):
        super().__init__(data)
        self._seen, self._prefix = seen, prefix

    def _wrap(self, key, value):
        return _Reads(value, self._seen, f"{self._prefix}{key}.") if isinstance(value, dict) else value

    def __getitem__(self, key):
        self._seen.append(self._prefix + key)
        return self._wrap(key, super().__getitem__(key))

    def get(self, key, default=None):
        self._seen.append(self._prefix + key)
        return self._wrap(key, super().get(key, default))


def _present(d, path):
    for part in path.split("."):
        if not isinstance(d, dict) or part not in d:
            return False
        d = d[part]
    return True


GAMES = {   # key: (kickoff, (home, away) score, model home p, anchor home p, close home p)
    "shadow": (SHADOW_KO, (27, 7), 0.489, 0.30, 0.355),       # the value side is the dog, past the floor: a shadow
    "top": (TOP_KO, (24, 17), 0.66, 0.60, 0.62),             # the value side is the top pick: not a shadow
    "moved": (MOVED_KO, (21, 20), 0.52, 0.45, 0.50),         # re-dated since its closing run: void
    "pre": (PRE_LIVE_KO, (20, 23), 0.58, 0.55, 0.57),        # pre-live: its own block
}


def _seed(exports, keys=tuple(GAMES)):
    """The games named, each finished and predicted with a book anchor (the earliest snapshot) and a book close (one
    hour before kickoff), all of season 2026; the moved game's closing run, recorded at its old start, written to
    `exports` as a closing run writes it. Returns the moved game's line as grade_nfl names it, or None."""
    from src.db.database import session_scope
    from src.db.schema import Competition, Match, MatchStatus, Odds, OddsSnapshot, Prediction, Sport, Team
    named = None
    with session_scope() as s:
        c = Competition(sport=Sport.NFL, code="NFL", name="NFL", area="USA", type="LEAGUE")
        s.add(c)
        s.flush()
        for key in keys:
            ko, (hs, aws), p, anchor, close = GAMES[key]
            h = Team(sport=Sport.NFL, name=f"T1268 {key} Home", external_ids={"t1268": f"{key}h"})
            a = Team(sport=Sport.NFL, name=f"T1268 {key} Away", external_ids={"t1268": f"{key}a"})
            s.add_all([h, a])
            s.flush()
            m = Match(sport=Sport.NFL, competition_id=c.id, season="2026", utc_date=ko, status=MatchStatus.FINISHED,
                      home_team_id=h.id, away_team_id=a.id, home_score=hs, away_score=aws,
                      external_ids={"t1268": key})
            s.add(m)
            s.flush()
            s.add(Prediction(match_id=m.id, model_version="t1268", home_win_prob=p, away_win_prob=1 - p,
                             computed_at=ko - timedelta(days=1)))
            for sel, q in (("HOME", anchor), ("AWAY", 1 - anchor)):        # the anchor: the earliest book snapshot
                s.add(OddsSnapshot(match_id=m.id, market="1X2", selection=sel, devig_prob=q, n_books=5,
                                   captured_at=ko - timedelta(days=3), source="api_american_football"))
            for sel, q in (("HOME", close), ("AWAY", 1 - close)):          # the close: one hour before kickoff
                s.add(Odds(match_id=m.id, bookmaker="bk", market="1X2", selection=sel, price_decimal=1 / q,
                           source="api_american_football", captured_at=ko - timedelta(hours=1)))
            if key == "moved":
                write_closing(exports, MOVED_RECORDED, [{"match_id": m.id, "home_team": h.name, "away_team": a.name,
                                                         "utc_date": MOVED_RECORDED.isoformat()}], fam="NFL")
                named = f"match {m.id} {a.name} @ {h.name}: {MOVED_LABEL}"
    return named


def _run_section(tmp_path, monkeypatch, drop=()):
    """results_tally with the REAL grade_nfl, its dict wrapped to record the section's reads; `drop` removes those
    keys from the real dict first. Returns (the NFL section's text, the real dict, the dict handed over, the reads)."""
    import src.walters.nfl_predict as nfp
    from src.walters.export import results_tally
    real_grade, seen, got = nfp.grade_nfl, [], {}

    def wrapped(*a, **k):
        r = real_grade(*a, **k)
        got["real"] = r
        handed = {k2: v for k2, v in r.items() if k2 not in drop}
        got["handed"] = handed
        return _Reads(handed, seen)

    monkeypatch.setattr(nfp, "grade_nfl", wrapped)
    exports = tmp_path / "exports"
    exports.mkdir(exist_ok=True)
    out = tmp_path / "RESULTS.md"
    results_tally(days=30, out_path=str(out), exports_dir=str(exports))
    txt = out.read_text()
    assert TITLE in txt
    nfl = txt.split(TITLE, 1)[1].split("\n## ", 1)[0]
    return nfl, got["real"], got["handed"], seen


def test_the_real_grade_feeds_every_key_the_nfl_section_reads(tmp_path, monkeypatch):
    named = _seed(tmp_path / "exports")
    nfl, r, handed, seen = _run_section(tmp_path, monkeypatch)
    assert r["ok"] is True and r["games"] == 2 and r["decided"] == 2
    assert r["value_side_n"] == 2 and r["value_shadow_n"] == 1                # the shadow game, and the top-pick one
    assert r["redated"] == 1 and r["redated_rows"] == [named]                  # the moved game: void, named
    assert r["pre_live"]["games"] == 1

    # THE CHECK (711 item 5(d)(iii)): every key the section read is in what the real grade_nfl returned
    absent = sorted({p for p in seen if not _present(handed, p)})
    assert absent == [], f"results-tally's NFL section read keys grade_nfl did not return: {absent}"

    # the reads cover each line the section prints from the grade (so a section that read nothing cannot pass)
    assert {"ok", "hits", "decided", "pushes", "vs_close", "logloss", "mean_clv_pp", "mean_value_side_clv_pp",
            "value_side_n", "value_shadow_n", "mean_value_shadow_clv_pp", "close_minutes_before_start",
            "redated", "redated_rows", "pre_live", "pre_live.games", "pre_live.hits", "pre_live.decided",
            "pre_live.pushes", "pre_live.vs_close"} <= set(seen)

    # and the lines carry the real figures, the value side's with the grader's cohort (711 item 5(b))
    assert "Grade unavailable." not in nfl
    assert f"- Sides: **{r['hits']}/{r['decided']}**" in nfl
    assert f"- Mean log-loss: {r['logloss']:.4f}" in nfl
    assert f"- Mean model-close divergence (pick): {r['mean_clv_pp']:+.2f}pp" in nfl
    assert (f"- Mean model-close divergence (value side): {r['mean_value_side_clv_pp']:+.2f}pp "
            f"(n=2 anchored; value-shadow cohort, the grader's (the value side at the earliest pre-kickoff book "
            f"anchor; not the Desk's desk.value_shadow, decided at the page) "
            f"{r['mean_value_shadow_clv_pp']:+.2f}pp, n=1)") in nfl
    assert "counted on graded.value_shadow" not in nfl
    assert math.isclose(r["mean_value_shadow_clv_pp"], round((0.489 - 0.355) * 100, 2))
    assert f"- Void: re-dated 1 · placeholder kickoff 0 (out of every line above): {named}\n" in nfl
    assert "### NFL pre-live (before 2026-09-22; never pooled)" in nfl and "- Sides: 0/1 · pushes 0" in nfl


def test_every_game_void_the_section_reads_only_keys_the_real_grade_returns(tmp_path, monkeypatch):
    """grade_nfl's other return: every game in the window re-dated, ok False. The section's branch for it reads the
    void keys; the same check holds there."""
    named = _seed(tmp_path / "exports", keys=("moved",))
    nfl, r, handed, seen = _run_section(tmp_path, monkeypatch)
    assert r["ok"] is False and r["redated"] == 1 and r["redated_rows"] == [named]
    assert {"ok", "redated", "redated_rows"} <= set(seen)
    absent = sorted({p for p in seen if not _present(handed, p)})
    assert absent == [], f"results-tally's NFL section read keys grade_nfl did not return: {absent}"
    assert "No graded games in window." in nfl
    assert f"- Void: re-dated 1 · placeholder kickoff 0 (out of every line above): {named}\n" in nfl


@pytest.mark.parametrize("key, gone", [
    ("value_shadow_n", "- Sides: "),                       # read by index: the whole section is "Grade unavailable."
    ("mean_value_side_clv_pp", "n=2 anchored"),            # read by .get(): falls through to the no-snapshot line
    ("redated_rows", "T1268 moved"),                       # read by .get(): the Void line loses the game's name
    ("pre_live", "### NFL pre-live"),                      # read by .get(): the pre-live block vanishes
])
def test_a_key_the_section_reads_removed_from_the_real_grade_is_named_absent(tmp_path, monkeypatch, key, gone):
    _seed(tmp_path / "exports")
    nfl, r, handed, seen = _run_section(tmp_path, monkeypatch, drop=(key,))
    assert key in r and key not in handed                                       # the real grade returned it
    assert key in seen and not _present(handed, key)                            # the section read it: the check bites
    assert gone not in nfl                                                      # and the file says less, silently
