"""ARCHITECT 2026-12-23, addendum 758 item 3 (Refs #1347): the Premier League's promoted list for 2026/27 was one
club short. (d) RULED: "the field means what its name says, promoted into this competition for this season.
Ipswich joins the PL 2026/27 set. new_to_league keeps its own meaning". (f): "a test that pins the three names for
PL 2026/27 and that a side outside the set reads false." Synthetic rows on the throwaway database only; no
prediction, probability or call changes (758 item 3(d))."""
import json
from datetime import datetime, timedelta

from sqlalchemy import select

from src.db.database import init_db, session_scope
from src.db.schema import Competition, Match, MatchStatus, Prediction, Sport, Team
from src.walters.export import PROMOTED_THIS_SEASON, export_predictions

KICKOFF = datetime(2041, 3, 3, 15, 0)        # far from every other test's window


def test_the_pl_2026_27_set_names_the_three_promoted_clubs():
    assert PROMOTED_THIS_SEASON["PL:2026/27"] == {"Coventry", "Hull City", "Ipswich"}


def _pl_game(s, season: str, home: str, away: str, hours: int) -> int:
    comp = s.execute(select(Competition).where(Competition.sport == Sport.SOCCER,
                                               Competition.code == "PL")).scalar_one_or_none()
    if comp is None:
        comp = Competition(sport=Sport.SOCCER, code="PL", name="PL", area="X", type="LEAGUE")
        s.add(comp)
        s.flush()
    teams = []
    for side, name in (("h", home), ("a", away)):
        t = Team(sport=Sport.SOCCER, name=name, external_ids={"t758": f"{season}-{hours}-{side}"})
        s.add(t)
        teams.append(t)
    s.flush()
    m = Match(sport=Sport.SOCCER, competition_id=comp.id, season=season, utc_date=KICKOFF + timedelta(hours=hours),
              status=MatchStatus.SCHEDULED, home_team_id=teams[0].id, away_team_id=teams[1].id)
    s.add(m)
    s.flush()
    s.add(Prediction(match_id=m.id, model_version="t758", home_win_prob=0.4, draw_prob=0.3, away_win_prob=0.3))
    return m.id


def test_the_export_reads_true_for_each_promoted_side_and_false_for_a_side_outside_the_set():
    init_db()
    with session_scope() as s:
        ids = {
            "ipswich_home": _pl_game(s, "2026/27", "Ipswich", "T758 Outside A", 0),
            "hull_away": _pl_game(s, "2026/27", "T758 Outside B", "Hull City", 2),
            "coventry_home": _pl_game(s, "2026/27", "Coventry", "T758 Outside C", 4),
            "last_season": _pl_game(s, "2025/26", "Ipswich", "Hull City", 6),
        }
    rows = {r["match_id"]: r for r in json.loads(export_predictions(
        sport=Sport.SOCCER, start_date=KICKOFF - timedelta(days=1), end_date=KICKOFF + timedelta(days=1),
        competition_code="PL"))["predictions"]}
    flag = {k: rows[v]["input_quality"]["promoted_this_season"] for k, v in ids.items()}
    assert flag["ipswich_home"] == {"home": True, "away": False}
    assert flag["hull_away"] == {"home": False, "away": True}
    assert flag["coventry_home"] == {"home": True, "away": False}
    # the set is keyed by competition and season: the same clubs in another season read false
    assert flag["last_season"] == {"home": False, "away": False}
