"""ONE CAPTURE FOR THE VENUE's PRICE (ARCHITECT 2026-12-20, addendum 736 item 4; 737 item 2; 738 items 4(e)7 and 4(e)8;
Refs #1312), on an isolated throwaway DB and synthetic rows only (no stored game, no served name).

736 item 4(b), verbatim: "THE BOARD's CAPTURE is the newest pre-kickoff captured_at that holds any leg of the game.
EVERY LEG IS READ FROM THAT CAPTURE ALONE: a leg it lacks is absent, never filled from an older capture, and no older
complete capture is put in its place. THE BOARD's NORMALISED PRICE exists only when that one capture holds every leg
with a price: two for a two-way board, three for a three-way. A leg that is in the capture keeps its own bid and ask."
737 item 2(c): "THE RULE GETS ITS OWN SWITCH, in the house's form, so the battery and the count read both arms."
(venue.ONE_CAPTURE_RULE, venue.one_capture_rule_off(), desk_meta.one_capture_rule.)

The acceptance of 4(e), as 737 and 738 amend it, case by case:
1. legs of two captures give no normalised price, and the row says which leg the capture lacks: per reader, R1-R9
   (the readers are enumerated in the PR body from the code);
2. with the legs of one capture every reader's output is the same in both arms (the existing suite and the golden are
   the rest of it);
3. case 6(l) turns from its pinned value to no price;
5. the counterexample, through the export into the Desk: a model-engine row whose pick's leg only an older capture
   holds, at a non-positive exec edge: rule off PASS exec_non_positive; rule on a half-unit PLAY, "exec unknown half
   units", an order line with no limit and no count; and its neighbours (exec between 0 and 4 points: a half-unit
   PLAY in both arms, the tag alone changing; 4 points or more: full units to half; a venue-engine row whose board
   loses a leg: PASS);
7. (738) the instrument change: a two-way AWAY pick whose AWAY leg only an older capture holds: rule off YES on the
   AWAY ticker, rule on NO on the HOME ticker, both order lines pinned whole;
8. (738) a venue row whose two arms both publish PASS while their held verdicts differ (the quote-age hold untouched).
4 and 6 (the read-only count and its two reports) are tests/test_736_one_capture_count.py."""
import json
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace as NS

import pytest
from sqlalchemy import text

from src.db.schema import Sport
from src.walters import desk_policy as dp
from src.walters import venue as vn
from src.walters.venue import one_capture, one_capture_rule_off
from tests.test_1102_capture_fields import _captures, _export, _ko, _match, _odds, iso  # noqa: F401
from tests.test_1102_capture_fields import mc

ARMS = ("on", "off")


def _arm(arm):
    """The rule as merged (on) or held off for the comparison (off)."""
    if arm == "on":
        from contextlib import nullcontext
        return nullcontext()
    return one_capture_rule_off()


@pytest.fixture
def world(iso):
    """test_1102's throwaway DB with the ticker column migrate_kalshi_ticker.py adds (the order line's tickers)."""
    from src.db import database
    with database._engine.begin() as c:
        c.execute(text("ALTER TABLE odds_snapshots ADD COLUMN market_ticker VARCHAR(64)"))
    return iso


def _legs(s, m, rows, market):
    """Kalshi rows: (selection, captured_at, yes bid, yes ask, devig, ticker | None)."""
    from src.db.database import write_kalshi_tickers
    from src.db.schema import OddsSnapshot
    pairs = []
    for sel, at, bid, ask, dv, tk in rows:
        sn = OddsSnapshot(match_id=m.id, market=market, selection=sel, devig_prob=dv, n_books=1, captured_at=at,
                          source="kalshi", yes_bid=bid, yes_ask=ask)
        s.add(sn)
        s.flush()
        if tk:
            pairs.append((sn.id, tk))
    write_kalshi_tickers(s, pairs)


def _injuries(s, m):
    """Both injury lists non-empty (the both-empty rule never decides these rows); synthetic names."""
    from src.db.schema import Injury
    for tid, n in ((m.home_team_id, 2), (m.away_team_id, 3)):
        for i in range(n):
            s.add(Injury(team_id=tid, player_name=f"P{tid}-{i}", player_position="X", type="Missing Fixture",
                         source="test"))


def _probs(s, m, home, draw, away):
    from src.db.schema import Prediction
    s.flush()
    p = s.query(Prediction).filter_by(match_id=m.id).one()
    p.home_win_prob, p.draw_prob, p.away_win_prob = home, draw, away


def _h(ko):
    return lambda mins: ko - timedelta(minutes=mins)


def _pl(s, ko, key, home_ask, split=True):
    """A PL game: model HOME 0.56 against five complete books (fair HOME 0.5048: a 5.5pp fair edge, over the floor
    and its near-floor band); Kalshi DRAW and AWAY at T-30 (the board's capture), HOME at T-120 when `split` (only an
    older capture holds the pick's leg), else at T-30 with them."""
    h = _h(ko)
    m = _match(s, key, ko, Sport.SOCCER, "PL")
    _probs(s, m, 0.56, 0.24, 0.20)
    _odds(s, m, [(f"bk{i}", sel, px, h(60), ko - timedelta(hours=1)) for i in range(5)
                 for sel, px in (("HOME", 2.0), ("DRAW", 3.8), ("AWAY", 4.4))])
    ev = f"KXEPLGAME-26DEC20{key.upper()}"
    _legs(s, m, [("HOME", h(120) if split else h(30), round(home_ask - 0.01, 2), home_ask, home_ask - 0.005,
                  f"{ev}-HOM"),
                 ("DRAW", h(30), 0.24, 0.25, 0.245, f"{ev}-DRA"),
                 ("AWAY", h(30), 0.20, 0.21, 0.205, f"{ev}-AWA")], "1X2")
    _injuries(s, m)
    return m


def _nfl(s, ko, key, split=True):
    """An NFL game whose pick is AWAY (model 0.60 against a fair 0.5385): Kalshi HOME at T-30 (the board's capture),
    AWAY at T-120 when `split`. The quotes mirror (HOME bid = 1 - AWAY ask), so YES on AWAY and NO on HOME cost the
    same, and only the instrument can change."""
    h = _h(ko)
    m = _match(s, key, ko, Sport.NFL, "NFL")
    _probs(s, m, 0.40, None, 0.60)
    _odds(s, m, [(f"bk{i}", sel, px, h(60), ko - timedelta(hours=1)) for i in range(5)
                 for sel, px in (("HOME", 2.1), ("AWAY", 1.8))])
    ev = f"KXNFLGAME-26DEC20{key.upper()}"
    _legs(s, m, [("HOME", h(30), 0.50, 0.51, 0.505, f"{ev}-HOM"),
                 ("AWAY", h(120) if split else h(30), 0.49, 0.50, 0.495, f"{ev}-AWA")], "ML")
    _injuries(s, m)
    return m


def _nhl(s, ko, key, split=True):
    """An NHL fixture (market-only, the venue engine): books fair HOME 0.443 / AWAY 0.557 against Kalshi 0.52 / 0.48,
    AWAY underpriced by 7.7pp; HOME at T-30 (the board's capture), AWAY at T-120 when `split`."""
    h = _h(ko)
    m = _match(s, key, ko, Sport.NHL, "NHL")
    _odds(s, m, [(f"bk{i}", sel, px, h(60), ko - timedelta(hours=1)) for i in range(5)
                 for sel, px in (("HOME", 2.2), ("AWAY", 1.75))])
    ev = f"KXNHLGAME-26DEC20{key.upper()}"
    _legs(s, m, [("HOME", h(30), 0.51, 0.53, 0.52, f"{ev}-HOM"),
                 ("AWAY", h(120) if split else h(30), 0.47, 0.49, 0.48, f"{ev}-AWA")], "ML")
    return m


def _mlb(s, ko, key, split=True):
    """An MLB game: Kalshi HOME at T-30 (the board's capture), AWAY at T-120 when `split`."""
    h = _h(ko)
    m = _match(s, key, ko, Sport.MLB, "MLB")
    _odds(s, m, [(f"bk{i}", sel, px, h(60), None) for i in range(5) for sel, px in (("HOME", 1.9), ("AWAY", 2.0))])
    ev = f"KXMLBGAME-26DEC20{key.upper()}"
    _legs(s, m, [("HOME", h(30), 0.51, 0.53, 0.52, f"{ev}-HOM"),
                 ("AWAY", h(120) if split else h(30), 0.47, 0.49, 0.48, f"{ev}-AWA")], "ML")
    return m


def _nfl_export(tmp, tag):
    from src.walters.nfl_predict import export_nfl_predictions
    doc = json.loads(open(export_nfl_predictions(days_ahead=8, out_dir=str(tmp / tag))).read())
    return doc, {r["match_id"]: r for r in doc["predictions"]}


def _fixtures(tmp, tag, ko, code="NHL"):
    from src.walters.export import export_fixtures
    path = export_fixtures(code, start=(ko - timedelta(days=1)).date().isoformat(),
                           end=(ko + timedelta(days=1)).date().isoformat(), out_dir=str(tmp / tag))
    doc = json.loads(open(path).read())
    return doc, {r["match_id"]: r for r in doc["fixtures"]}


def _desk(doc, now):
    """The Desk's published blocks for a document, as the slate annotates it (a copy; the document is untouched)."""
    d = json.loads(json.dumps(doc))
    dp.annotate(d, now=now.replace(tzinfo=timezone.utc))
    key = "predictions" if d.get("predictions") is not None else "fixtures"
    return d, {r["match_id"]: r["desk"] for r in d[key]}


def _both(fn):
    """fn() under each arm: {"on": ..., "off": ...}."""
    out = {}
    for arm in ARMS:
        with _arm(arm):
            out[arm] = fn()
    return out


# ----------------------------------------------------------------------------------------- the helper, the switch --

T0 = datetime(2039, 3, 1, 13, 0)
KO6L = datetime(2039, 3, 1, 15, 0)       # a synthetic kickoff (#1324's case 6(l)); no stored game


def _k(sel, prob, at, **kw):
    return NS(source="kalshi", selection=sel, devig_prob=prob, captured_at=at, **kw)


def test_one_capture_keeps_a_board_of_one_capture_whole_and_drops_a_leg_only_an_older_capture_holds():
    same = {"HOME": _k("HOME", 0.5, T0), "AWAY": _k("AWAY", 0.5, T0)}
    assert one_capture(same) == same
    split = {"HOME": _k("HOME", 0.5, T0 + timedelta(minutes=5)), "AWAY": _k("AWAY", 0.5, T0)}
    assert one_capture(split) == {"HOME": split["HOME"]}
    near = {"HOME": _k("HOME", 0.5, T0 + timedelta(microseconds=1)), "AWAY": _k("AWAY", 0.5, T0)}
    assert set(one_capture(near)) == {"HOME"}                                 # a capture is an exact stamp
    with one_capture_rule_off():
        assert one_capture(split) is split
    assert one_capture({}) == {} and one_capture(None) is None


def test_a_leg_whose_capture_is_unknown_is_older_than_any_stamped_row():
    """A row with no captured_at (a legacy DB only; the ORM column is NOT NULL) stands behind any stamped row, as
    every reader already takes it; a board of unstamped rows alone is left as it is (law 4: nothing is made up)."""
    legs = {"HOME": _k("HOME", 0.5, T0), "AWAY": _k("AWAY", 0.5, None)}
    assert set(one_capture(legs)) == {"HOME"}
    bare = {"HOME": _k("HOME", 0.5, None), "AWAY": _k("AWAY", 0.5, None)}
    assert one_capture(bare) == bare


def test_the_switch_is_in_the_house_form_on_at_merge_and_restored_whatever_happens_inside():
    assert vn.ONE_CAPTURE_RULE == {"on": True}
    with pytest.raises(RuntimeError):
        with one_capture_rule_off():
            assert vn.ONE_CAPTURE_RULE["on"] is False
            raise RuntimeError("inside")
    assert vn.ONE_CAPTURE_RULE["on"] is True
    with one_capture_rule_off():
        with one_capture_rule_off():
            pass
        assert vn.ONE_CAPTURE_RULE["on"] is False                             # the inner restore is to off
    assert vn.ONE_CAPTURE_RULE["on"] is True


def test_desk_meta_receipts_the_switch_beside_the_leg_guard():
    doc = {"sport": "mlb", "predictions": []}
    dp.annotate(doc, now=datetime(2026, 12, 20, 12, 0, tzinfo=timezone.utc))
    keys = list(doc["desk_meta"])
    assert doc["desk_meta"]["one_capture_rule"] is True
    assert keys.index("one_capture_rule") == keys.index("kalshi_leg_guard") + 1
    with one_capture_rule_off():
        doc = {"sport": "mlb", "predictions": []}
        dp.annotate(doc, now=datetime(2026, 12, 20, 12, 0, tzinfo=timezone.utc))
    assert doc["desk_meta"]["one_capture_rule"] is False


# ------------------------------------------------------------------------------- 4(e)3: case 6(l) turns to no price --

def test_4e3_case_6l_turns_from_its_pinned_value_to_no_price():
    """#1324's 6(l) (tests/test_736_assessment_cases.py::test_736_l_venue_price_read_across_captures), read here
    under both arms: three-way legs 0.42 / 0.29 / 0.29 at T-120 and HOME 0.48 / AWAY 0.26 at T-60. The board's
    capture is T-60, which lacks the DRAW: no price. Off, the pinned 0.466019 (each leg's newest row)."""
    snaps = [_k("HOME", 0.42, KO6L - timedelta(minutes=120)), _k("DRAW", 0.29, KO6L - timedelta(minutes=120)),
             _k("AWAY", 0.29, KO6L - timedelta(minutes=120)), _k("HOME", 0.48, KO6L - timedelta(minutes=60)),
             _k("AWAY", 0.26, KO6L - timedelta(minutes=60))]
    assert vn.kalshi_home_prob(snaps, KO6L, three_way=True) is None
    with one_capture_rule_off():
        assert round(vn.kalshi_home_prob(snaps, KO6L, three_way=True)["home"], 6) == 0.466019


# ------------------------------------------------------------------ 4(e)1: per reader, no price and the leg named --

def test_r1_r2_the_venue_readers_two_way_and_three_way():
    a, b = KO6L - timedelta(minutes=120), KO6L - timedelta(minutes=30)
    two = [_k("HOME", 0.55, b, yes_bid=0.54, yes_ask=0.56), _k("AWAY", 0.47, a)]
    three = [_k("HOME", 0.5, b), _k("DRAW", 0.25, b), _k("AWAY", 0.27, a)]
    assert vn.kalshi_home_prob(two, KO6L) is None and vn.kalshi_home_prob(three, KO6L, three_way=True) is None
    assert set(vn.latest_kalshi_by_selection(two, KO6L)) == {"HOME"}
    assert set(vn.latest_kalshi_by_selection(three, KO6L)) == {"HOME", "DRAW"}
    with one_capture_rule_off():
        off2 = vn.kalshi_home_prob(two, KO6L)
        assert round(off2["home"], 6) == round(0.55 / 1.02, 6) and off2["captured_at"] == b
        assert vn.kalshi_home_prob(three, KO6L, three_way=True) is not None
        assert set(vn.latest_kalshi_by_selection(two, KO6L)) == {"HOME", "AWAY"}
    # in-play rows never make the board: a capture at kickoff is not the newest pre-kickoff capture
    late = two + [_k("AWAY", 0.4, KO6L)]
    assert set(vn.latest_kalshi_by_selection(late, KO6L)) == {"HOME"}


def test_r3_r7_the_nfl_file_names_the_missing_leg_and_the_closing_watch_reads_the_same_legs(world):
    from src.db.database import session_scope
    ko = _ko()
    with session_scope() as s:
        mid = _nfl(s, ko, "nflr3").id
    out = _both(lambda: (_nfl_export(world.tmp, f"r3{vn.ONE_CAPTURE_RULE['on']}")[1][mid], _captures(world, mid, ko)))
    (on, cap_on), (off, cap_off) = out["on"], out["off"]
    assert on["kalshi_prob"] is None and on["kalshi_captured_at"] is None and on["venue_gap_pp"] is None
    assert on["kalshi_missing_legs"] == ["AWAY"] and "kalshi" not in on["input_quality"]
    assert set(on["kalshi_legs"]) == {"HOME"} and on["kalshi_legs"]["HOME"]["bid"] == 0.50      # its own bid and ask
    assert on["kalshi_bid"] is None and on["kalshi_ask"] is None and on["exec_cost_taker"] is None   # no K-track
    assert on["kalshi_legs_captured_at"] == {"HOME": mc.iso_z(ko - timedelta(minutes=30))}
    assert {k: mc.iso_z(v) for k, v in cap_on["kalshi_legs"].items()} == on["kalshi_legs_captured_at"]   # R7 == F3
    assert off["kalshi_prob"] is not None and "kalshi_missing_legs" not in off          # the rule off: today's row
    assert set(off["kalshi_legs"]) == {"HOME", "AWAY"} and off["kalshi_bid"] == 0.50
    assert {k: mc.iso_z(v) for k, v in cap_off["kalshi_legs"].items()} == off["kalshi_legs_captured_at"]
    assert set(off["kalshi_legs_captured_at"].values()) == {mc.iso_z(ko - timedelta(minutes=30)),
                                                            mc.iso_z(ko - timedelta(minutes=120))}


def test_r7_two_captures_inside_one_whole_second_are_two_captures_for_the_closing_watch_as_for_the_export(world):
    """price_captures groups the board on the stored captured_at text, never on whole seconds (parse_utc's): HOME at
    .3s and AWAY at .7s of one second are two captures, so the board holds AWAY alone, as venue.one_capture reads it."""
    from src.db.database import session_scope
    from src.db.schema import OddsSnapshot
    ko = _ko()
    t = (ko - timedelta(minutes=30)).replace(microsecond=0)
    with session_scope() as s:
        m = _match(s, "nflss", ko, Sport.NFL, "NFL")
        _legs(s, m, [("HOME", t.replace(microsecond=300000), 0.50, 0.51, 0.505, None),
                     ("AWAY", t.replace(microsecond=700000), 0.49, 0.50, 0.495, None)], "ML")
        mid = m.id
    with session_scope() as s:
        rows = s.query(OddsSnapshot).filter(OddsSnapshot.match_id == mid).all()
        export_on = sorted(vn.latest_kalshi_by_selection(rows, ko))
        with one_capture_rule_off():
            export_off = sorted(vn.latest_kalshi_by_selection(rows, ko))
    assert export_on == sorted(_captures(world, mid, ko)["kalshi_legs"]) == ["AWAY"]
    with one_capture_rule_off():
        assert export_off == sorted(_captures(world, mid, ko)["kalshi_legs"]) == ["AWAY", "HOME"]


def test_r4_the_predictions_export_soccer_and_mlb(world):
    from src.db.database import session_scope
    ko = _ko()
    with session_scope() as s:
        pl = _pl(s, ko, "plr4", 0.58).id
        mlb = _mlb(s, ko, "mlbr4").id
    soc = _both(lambda: _export(Sport.SOCCER, "PL", ko)[1][pl])
    base = _both(lambda: _export(Sport.MLB, "MLB", ko)[1][mlb])
    k = soc["on"]["market"]["kalshi"]
    assert (k["normalized"], k["prob"], k["missing_legs"]) == (False, None, ["HOME"])
    assert soc["on"]["kalshi_bid"] is None and set(soc["on"]["kalshi_legs"]) == {"DRAW", "AWAY"}
    assert soc["on"]["input_quality"]["kalshi"] == "partial"
    assert set(soc["on"]["kalshi_legs_captured_at"]) == {"DRAW", "AWAY"}
    assert soc["off"]["market"]["kalshi"]["normalized"] is True and "missing_legs" not in soc["off"]["market"]["kalshi"]
    assert soc["off"]["kalshi_bid"] == 0.57 and soc["off"]["input_quality"]["kalshi"] == "three_way"
    k = base["on"]["market"]["kalshi"]
    assert (k["normalized"], k["missing_legs"]) == (False, ["AWAY"]) and base["on"]["kalshi_bid"] is None
    assert base["off"]["market"]["kalshi"]["normalized"] is True and base["off"]["kalshi_bid"] == 0.51


def test_r5_the_fixtures_export_names_the_missing_leg(world):
    from src.db.database import session_scope
    ko = _ko()
    with session_scope() as s:
        mid = _nhl(s, ko, "nhlr5").id
    out = _both(lambda: _fixtures(world.tmp, f"r5{vn.ONE_CAPTURE_RULE['on']}", ko)[1][mid])
    on, off = out["on"], out["off"]
    assert on["kalshi"]["status"] == "one_sided" and on["kalshi"]["missing_legs"] == ["AWAY"]
    assert set(on["kalshi"]["prob"]) == {"HOME"} and on["kalshi_bid"] is None and set(on["kalshi_legs"]) == {"HOME"}
    assert on["input_quality"]["kalshi"] == "one_sided"
    assert off["kalshi"]["status"] == "two_sided" and "missing_legs" not in off["kalshi"] and off["kalshi_bid"] == 0.51
    assert dp.kal_from_fixture(on["kalshi"], on["market"]["fair_prob"]) is None                  # no price reaches the Desk


def test_r6_the_window_card(world):
    from src.db.database import session_scope
    from src.walters.window import build_card
    ko = _ko()
    with session_scope() as s:
        mid = _nhl(s, ko, "nhlr6").id
    now = ko - timedelta(minutes=10)
    out = _both(lambda: {r["match_id"]: r for r in build_card(now=now, hours=1, export_dir=str(world.tmp / "none"))[
        "fixtures"]}[mid])
    on, off = out["on"], out["off"]
    assert on["kalshi_home_norm"] is None and on["venue_gap_pp"] is None and on["kalshi"]["missing_legs"] == ["AWAY"]
    assert off["kalshi_home_norm"] == round(0.52 / 1.0, 4) and off["venue_gap_pp"] is not None


def test_r8_the_line_move_reads_one_capture_per_point_and_no_point_from_an_incomplete_board():
    ko = datetime(2039, 3, 1, 17, 0)
    old, ref, cur = ko - timedelta(hours=5), ko - timedelta(hours=2), ko - timedelta(minutes=40)
    board = [_k("HOME", 0.50, old), _k("AWAY", 0.50, old), _k("HOME", 0.44, ref), _k("AWAY", 0.56, ref)]
    from src.walters.line_move import line_move
    done = line_move(board + [_k("HOME", 0.62, cur), _k("AWAY", 0.38, cur)], ko, ko - timedelta(minutes=20))
    with one_capture_rule_off():
        assert line_move(board + [_k("HOME", 0.62, cur), _k("AWAY", 0.38, cur)], ko,
                         ko - timedelta(minutes=20)) == done                   # captures of every leg: the same
    assert done["venues"]["kalshi"]["move_pp"] == 12.0
    half = board + [_k("HOME", 0.62, cur)]                                     # the board's capture lacks the AWAY
    on = line_move(half, ko, ko - timedelta(minutes=20))
    assert "kalshi" not in on["venues"] and on["flag"] is None                 # no older complete capture stands in
    with one_capture_rule_off():
        off = line_move(half, ko, ko - timedelta(minutes=20))
    assert off["venues"]["kalshi"]["to"] == round(0.62 / (0.62 + 0.56), 4)    # HOME of one, AWAY carried forward


def test_r8_the_reference_is_the_board_as_of_the_window_s_start_never_an_older_complete_capture():
    """The board as of T-3h holds HOME alone (AWAY refused that sync): there is no venue price as of T-3h, so the
    reference is the first point inside the window (the module's own fallback), never the older complete capture."""
    ko = datetime(2039, 3, 1, 20, 0)
    t5h, t3h30, cur = ko - timedelta(hours=5), ko - timedelta(hours=3, minutes=30), ko - timedelta(minutes=30)
    rows = [_k("HOME", 0.40, t5h), _k("AWAY", 0.60, t5h), _k("HOME", 0.62, t3h30),
            _k("HOME", 0.56, cur), _k("AWAY", 0.44, cur)]
    from src.walters.line_move import line_move
    assert vn.kalshi_home_prob([x for x in rows if x.captured_at <= ko - timedelta(hours=3)], ko) is None
    on = line_move(rows, ko, ko - timedelta(minutes=20))
    assert "kalshi" not in on["venues"] and on["flag"] is None      # the reference is the current point: no move
    later = rows + [_k("HOME", 0.70, ko - timedelta(minutes=10)), _k("AWAY", 0.30, ko - timedelta(minutes=10))]
    k = line_move(later, ko, ko - timedelta(minutes=5))["venues"]["kalshi"]
    assert (k["from"], k["from_at"]) == (0.56, cur.isoformat())      # the first complete capture inside the window
    with one_capture_rule_off():
        off = line_move(rows, ko, ko - timedelta(minutes=20))["venues"]["kalshi"]
    assert off["from"] == round(0.62 / (0.62 + 0.60), 4)             # before the rule: HOME of one, AWAY carried


def test_r9_kalshi_disagreement_pairs_the_board_s_legs_alone(world):
    from click.testing import CliRunner

    import cli
    from src.db.database import session_scope
    ko = _ko()
    with session_scope() as s:
        _mlb(s, ko, "mlbr9")
    out = _both(lambda: CliRunner().invoke(cli.cli, ["kalshi-disagreement"]).output)
    assert "1 paired sides" in out["on"] and "2 paired sides" in out["off"]


# --------------------------------------------------------------- 4(e)2: a board of one capture reads the same --

def test_4e2_a_board_of_one_capture_reads_the_same_in_both_arms_through_every_export(world):
    from src.db.database import session_scope
    ko = _ko()
    with session_scope() as s:
        ids = {"pl": _pl(s, ko, "pl2", 0.58, split=False).id, "nfl": _nfl(s, ko, "nfl2", split=False).id,
               "nhl": _nhl(s, ko, "nhl2", split=False).id, "mlb": _mlb(s, ko, "mlb2", split=False).id}

    def strip(doc):
        return {k: v for k, v in doc.items() if k not in ("exported_at", "desk_meta")}

    def read():
        return {"pl": strip(_export(Sport.SOCCER, "PL", ko)[0]), "mlb": strip(_export(Sport.MLB, "MLB", ko)[0]),
                "nfl": strip(_nfl_export(world.tmp, f"e2{vn.ONE_CAPTURE_RULE['on']}")[0]),
                "nhl": strip(_fixtures(world.tmp, f"f2{vn.ONE_CAPTURE_RULE['on']}", ko)[0]),
                "caps": {k: _captures(world, v, ko) for k, v in ids.items()}}
    out = _both(read)
    assert out["on"] == out["off"]
    assert "kalshi_missing_legs" not in out["on"]["nfl"]["predictions"][0]             # one capture: nothing new


# ------------------------------------------------------------------- 4(e)5: the counterexample and its neighbours --

def _pl_calls(world, ko, ask, key):
    from src.db.database import session_scope
    with session_scope() as s:
        mid = _pl(s, ko, key, ask).id
    return mid, _both(lambda: _desk(_export(Sport.SOCCER, "PL", ko)[0], ko - timedelta(minutes=10))[1][mid])


def test_4e5_the_counterexample_a_pass_at_a_non_positive_exec_edge_becomes_a_half_unit_play_with_no_order(world):
    """737 item 2(d)5: the pick's leg (HOME) only an older capture holds, at a non-positive exec edge. Three-way:
    no NO substitution exists (side_quotes, order_line), so the pick is unpriced under the rule."""
    ko = _ko()
    _, d = _pl_calls(world, ko, 0.58, "pl5")
    off, on = d["off"], d["on"]
    assert (off["call"], off["units"], off["pass_kind"], off["tags"]) == ("PASS", 0, "exec_non_positive",
                                                                          ["exec ≤ 0 pass"])
    assert off["exec"]["cost"] == 0.597 and off["order"] is None
    assert (on["call"], on["units"], on["pass_kind"]) == ("PLAY", 0.5, None)
    assert "exec unknown half units" in on["tags"] and on["exec"] is None
    o = on["order"]
    assert (o["limit"], o["contracts"], o["text"], o["ticker"], o["side"]) == (None, None, None, None, None)
    assert o["why"] == "no Kalshi ticker on file for the HOME leg (sync-kalshi-* after migrate_kalshi_ticker.py)"


def test_4e5_neighbour_an_exec_edge_between_0_and_4_points_is_a_half_unit_play_in_both_arms_its_limit_lost(world):
    """No change of class; the tag changes, and the OFF arm's executable order (a limit and a count) is lost: no ticker
    for the absent HOME leg and no NO substitution on a three-way board (4(e)6(ii): limit lost)."""
    ko = _ko()
    _, d = _pl_calls(world, ko, 0.52, "pl5b")
    off, on = d["off"], d["on"]
    assert 0 < off["exec"]["edge_pp"] < 4 and off["exec"]["final_edge_pp"] > 0
    assert (off["call"], off["units"]) == (on["call"], on["units"]) == ("PLAY", 0.5)
    assert "exec < 4pp half units" in off["tags"] and "exec unknown half units" in on["tags"]
    assert off["order"]["contracts"] and off["order"]["limit"] is not None
    assert on["order"]["contracts"] is None and on["order"]["limit"] is None


def test_4e5_neighbour_an_exec_edge_of_4_points_or_more_goes_from_full_units_to_half(world):
    ko = _ko()
    _, d = _pl_calls(world, ko, 0.48, "pl5c")
    off, on = d["off"], d["on"]
    assert off["exec"]["edge_pp"] >= 4 and "exec clears" in off["tags"] and off["units"] == dp.BASE_UNITS
    assert (on["call"], on["units"]) == ("PLAY", 0.5) and "exec unknown half units" in on["tags"]


def test_4e5_neighbour_a_venue_engine_row_whose_board_loses_a_leg_is_a_pass(world):
    """The quote-age hold publishes PASS in both arms (4(e)8 below); with the hold off, the engine's own call shows:
    VENUE off, PASS on (single venue: no pair)."""
    from src.db.database import session_scope
    ko = _ko()
    with session_scope() as s:
        mid = _nhl(s, ko, "nhl5").id
    with dp.quote_age_rule_off():
        d = _both(lambda: _desk(_fixtures(world.tmp, f"v5{vn.ONE_CAPTURE_RULE['on']}", ko)[0],
                                ko - timedelta(minutes=10))[1][mid])
    assert (d["off"]["call"], d["off"]["units"], d["off"]["side"]) == ("VENUE", 0.25, "AWAY")
    assert (d["on"]["call"], d["on"]["units"], d["on"]["pass_kind"]) == ("PASS", 0, "noref")
    assert d["on"]["reason"] == "single venue — no pair" and d["on"]["order"] is None


def test_4e5_two_way_a_pass_whose_older_pick_leg_does_not_mirror_the_board_becomes_a_full_unit_play_with_a_limit(
        world):
    """737 item 2(d)5 on a two-way board, the model engine's (MLB, with 744 item 2's market-only rule off; the
    published call under that rule is read at the end): the pick's leg (AWAY) only an older capture
    holds. Under the rule the pick is priced as NO on the board's HOME leg at 1 - its bid (side_quotes); the older
    AWAY ask is 0.56 and 1 - the HOME bid 0.53 is 0.47, so the two captures do not mirror and the PASS at a
    non-positive exec edge becomes a full-unit PLAY with an executable order (a limit and a count): a class change
    and a limit gained, both of 737 item 2(f)'s kind. Where the quotes mirror only the instrument changes (4e7)."""
    from src.db.database import session_scope
    ko = _ko()
    h = _h(ko)
    with session_scope() as s:
        m = _match(s, "mlb2w", ko, Sport.MLB, "MLB")
        _probs(s, m, 0.46, None, 0.54)                      # the AWAY pick, under the 8-point quarantine of the books
        _odds(s, m, [(f"bk{i}", sel, px, h(60), None) for i in range(5) for sel, px in (("HOME", 1.9), ("AWAY", 2.0))])
        ev = "KXMLBGAME-26DEC20MLB2W"
        _legs(s, m, [("HOME", h(30), 0.53, 0.54, 0.535, f"{ev}-HOM"),
                     ("AWAY", h(120), 0.55, 0.56, 0.555, f"{ev}-AWA")], "ML")
        mid = m.id
    read = lambda: _desk(_export(Sport.MLB, "MLB", ko)[0], ko - timedelta(minutes=10))[1][mid]  # noqa: E731
    with dp.mlb_market_only_rule_off():
        d = _both(read)
    off, on = d["off"], d["on"]
    assert off["pick"] == on["pick"] == "AWAY"
    assert (off["call"], off["units"], off["pass_kind"], off["tags"]) == ("PASS", 0, "exec_non_positive",
                                                                          ["exec ≤ 0 pass"])
    assert off["exec"]["cost"] == 0.569 and off["exec"]["no_side"] is False and off["order"] is None   # 0.56 + fee
    assert (on["call"], on["units"], on["pass_kind"]) == ("PLAY", dp.BASE_UNITS, None)
    assert on["tags"] == ["edge ≥ floor", "exec clears"]
    assert on["exec"]["no_side"] is True and on["exec"]["cost"] == 0.479 and on["exec"]["edge_pp"] > 4  # 0.47 + fee
    n = int(on["units"] * 10)                                                 # conftest's basis: 10 contracts per 1u
    o = on["order"]
    assert (o["ticker"], o["side"], o["limit"], o["contracts"]) == (f"{ev}-HOM", "NO", 0.47, n)
    assert o["text"] == f"BUY NO {ev}-HOM @ 0.47 × {n}" and o["why"] is None
    # as merged since #1332 (744 item 2): the published call is PASS market_only in both arms, and the change above
    # stands in the row's record alone
    d = _both(read)
    for arm, call in (("off", "PASS"), ("on", "PLAY")):
        r = d[arm]
        assert (r["call"], r["units"], r["pass_kind"], r["order"]) == ("PASS", 0, dp.MLB_MARKET_ONLY_KIND, None)
        assert r["market_only_hold"]["would_call"] == call


# -------------------------------------------------------------------------- 4(e)7 (738): the instrument change --

def test_4e7_a_two_way_away_pick_whose_away_leg_only_an_older_capture_holds_changes_its_instrument(world,
                                                                                                  nfl_market_only_off):
    from src.db.database import session_scope
    ko = _ko()
    with session_scope() as s:
        m = _nfl(s, ko, "nfl7")
        mid, ev = m.id, "KXNFLGAME-26DEC20NFL7"
    d = _both(lambda: _desk(_nfl_export(world.tmp, f"i7{vn.ONE_CAPTURE_RULE['on']}")[0], ko - timedelta(minutes=10))[1][
        mid])
    off, on = d["off"], d["on"]
    assert off["pick"] == on["pick"] == "AWAY" and off["call"] == on["call"] == "PLAY"
    assert off["units"] == on["units"]
    n = int(off["units"] * 10)                                                # conftest's basis: 10 contracts per 1u
    unit = "1u = 10 contracts (SP_UNIT_USD unset)"
    assert off["order"] == {"ticker": f"{ev}-AWA", "side": "YES", "limit": 0.5,
                            "limit_basis": "take at the ask (spread 1c)", "contracts": n, "unit": unit,
                            "text": f"BUY YES {ev}-AWA @ 0.50 × {n}", "why": None}
    assert on["order"] == {"ticker": f"{ev}-HOM", "side": "NO", "limit": 0.5,
                           "limit_basis": "take at the ask (spread 1c)", "contracts": n, "unit": unit,
                           "text": f"BUY NO {ev}-HOM @ 0.50 × {n}", "why": None}
    assert off["exec"]["no_side"] is False and on["exec"]["no_side"] is True
    assert off["exec"]["cost"] == on["exec"]["cost"]


# ------------------------------------------------------------------------------ 4(e)8 (738): the held verdict --

def test_4e8_a_venue_row_publishes_pass_in_both_arms_while_its_held_verdicts_differ(world):
    from src.db.database import session_scope
    ko = _ko()
    with session_scope() as s:
        mid = _nhl(s, ko, "nhl8").id
    d = _both(lambda: _desk(_fixtures(world.tmp, f"h8{vn.ONE_CAPTURE_RULE['on']}", ko)[0],
                            ko - timedelta(minutes=10))[1][mid])
    off, on = d["off"], d["on"]
    assert (off["call"], off["units"], off["pass_kind"]) == (on["call"], on["units"], on["pass_kind"]) == (
        "PASS", 0, "noref")
    hold = off["venue"]["quote_age_hold"]
    assert hold["engine_eligible"] is True and off["side"] == "AWAY" and off["div_pp"] is not None
    assert off["reason"] == dp.QUOTE_AGE_REASON
    assert "quote_age_hold" not in on["venue"] and on["side"] is None and on["div_pp"] is None
    assert on["reason"] == "single venue — no pair"
