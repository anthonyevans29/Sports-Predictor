"""THE MODEL VIEW (#1266; ARCHITECT 2026-12-03, addendum 646 items 2 to 5; its points ruled one by one by addendum 834
item 3 of 2026-12-30). The points below are the ruling's own numbers.

(1) a card only where the exclusions hold and the loaded coverage file says LIVE; (2) one card a game, by kind and then
by the newest comparison, only from a row compared before kick-off; (3) the bookmakers' own stamp, one age, said once;
(4) the difference is the file's, never the page's; (6), (7), (8) what the model used and did not; (10), (11), (12) the
last match day and the record; (14) the sentences, word for word; (15) 24 hours; (24), (25) the words; (29) the near tie.

The Desk's blocks are written by the Desk (desk_policy.annotate) over made-up games: no provider payload, no database,
no network. The page's own functions run under node."""
import copy
import json
import re
from datetime import datetime, timedelta, timezone

import pytest

from src.walters import close
from src.walters import desk_policy as dp
from src.walters import kalshi_legs
from tests import cockpit_words as words
from tests.test_cockpit_withheld_row_647 import _cockpit, _const, _fn

KO = datetime(2027, 1, 16, 15, 0)
AS_OF = datetime(2027, 1, 16, 9, 5, 13, tzinfo=timezone.utc)
NOW = "2027-01-16T14:30:00Z"
SIDES = (("HOME", "home_win"), ("DRAW", "draw"), ("AWAY", "away_win"))
COVER = {"date": "2027-01-16", "competitions": [{"code": "PL", "status": "LIVE"}, {"code": "NFL", "status": "MARKET-ONLY"}]}
START, END = "// THE MODEL VIEW (#1266;", "function setTab(mode){"


def region(html=None) -> str:
    html = html or _cockpit()
    a = html.index(START)
    return html[a:html.index(END, a)]


def game(mid, home, away, p, fair, books=6, kalshi=True, injuries=(3, 2), rating=("model", "model"), mark=None, ko=KO,
         ask=None, clock="", stamp="2027-01-16T07:27:40Z", lineup=None, unpriced=(), quoted=None, comp="PL"):
    """One Premier League row as `export` writes it. `p`, `fair`: home, draw, away; `fair` None: no bookmaker's price."""
    sel = {} if fair is None else {k: {"best_price": 1.9, "best_bookmaker": "Book One",
                                       "fair_prob": None if k in unpriced else f, "model_prob": None if mark else m,
                                       "edge_pp": None if mark or k in unpriced else round((m - f) * 100, 2)}
                                   for (k, _), m, f in zip(SIDES, p, fair)}
    prices = fair or p
    market = {"selections": sel, "bookmaker_count": books if fair else 0, "bookmaker_count_quoted": quoted or books,
              "books_captured_at": "2027-01-16T09:00:11Z" if fair else None,
              "books_source_updated_at": stamp if fair else None}
    if quoted:
        market["close_unpriced"] = {"books_quoted": quoted, "missing": {"Book One": ["DRAW"]}}
    if kalshi:
        market["kalshi"] = {"prob": {k: round(f, 4) for (k, _), f in zip(SIDES, prices)}, "normalized": True,
                            "captured_at": "2027-01-16T09:03:07.442000"}
    top = max(range(3), key=lambda i: p[i])
    row = {"match_id": mid, "utc_date": ko.isoformat(), "status": "scheduled", "competition": comp, "season": "2026/27",
           "venue": f"{home} Ground", "home_team": home, "away_team": away, "market": market,
           "prediction": None if mark else {
               "model_version": "marker_model_name", "computed_at": "2027-01-16T09:04:02.118000",
               "probabilities": {f: v for (_, f), v in zip(SIDES, p)}, "top_pick": SIDES[top][1], "top_pick_prob": p[top],
               "tier": "lean", "expected_home": 1.742, "expected_away": 0.963,
               "factor_breakdown": {
                   "home_elo": 1612.4, "away_elo": 1548.7, "home_attack": 1.184, "home_defense": 0.912,
                   "away_attack": 0.957, "away_defense": 1.043, "most_likely_score": [2, 1], "lineup_kind": lineup,
                   "home_injuries_count": injuries[0], "away_injuries_count": injuries[1]}},
           "injuries": {"home_count": injuries[0], "away_count": injuries[1], "home_names": ["Marker Player"],
                        "away_names": []},
           "input_quality": {"rating_source": {"home": rating[0], "away": rating[1]},
                             "strengths_source": {"home": "matches", "away": "matches"}, "lineups": "none",
                             "strengths_backfilled": False, "current_season_matches": 208,
                             "injuries_synced_at": "2027-01-16T09:01:03",
                             "injuries": {s: {"count": n, "synced_at": "2027-01-16T09:01:03"}
                                          for s, n in zip(("home", "away"), injuries)}}}
    if mark:
        row.update(prediction_withheld=mark, prediction_reason=dp.VENUE_UNCONFIRMED_REASON)
    if kalshi:
        a = prices[0] + .01 if ask is None else ask
        row.update(kalshi_bid=round(a - .02, 2), kalshi_ask=round(a, 2), fee_series="KXEPLGAME", fee_m_taker=1.0,
                   fee_m_maker=1.0, exec_cost_taker=round(a + .017, 3), exec_cost_maker=round(a - .006, 3),
                   kalshi_legs={k: {"ticker": f"KXEPLGAME-27JAN16{clock}AAABBB-{t}", "bid": round(f - .01, 2),
                                    "ask": round(f + .01, 2)} for (k, _), f, t in zip(SIDES, prices, ("AAA", "TIE", "BBB"))},
                   kalshi_legs_captured_at={k: "2027-01-16T09:03:07Z" for k, _ in SIDES})
        row["kalshi_legs"]["HOME"].update(bid=row["kalshi_bid"], ask=row["kalshi_ask"])
    return row


def desk(rows, as_of=AS_OF, closing=False, **top):
    """A file of rows with the Desk's own blocks. `closing`: the run before kick-off's file."""
    doc = {"exported_at": as_of.isoformat(), "run_started_at": "2027-01-16T09:00:01Z", "sport": "soccer",
           "competition_code": "PL", "count": len(rows), "predictions": copy.deepcopy(rows)}
    dp.annotate(doc, now=as_of)
    if closing:
        doc["closing"] = {"family": "SOCCER", "start": KO.isoformat() + "Z", "match_ids": [r["match_id"] for r in rows]}
    return {**doc, **top}


GOOD = dict(p=(.612, .221, .167), fair=(.555, .250, .195))
PASS8 = dict(p=(.600, .230, .170), fair=(.520, .260, .220))
NO = "No recommendation: "
# the Desk's call and pass kind for each game, then what the card says after its first sentence (834 item 3(14))
SENTENCES = {
    "home": (GOOD, "PLAY", None, "Recommendation: Aldmere to win."),
    "away": (dict(p=(.220, .240, .540), fair=(.250, .260, .490)), "PLAY", None, "Recommendation: Brackwell to win."),
    "away or draw": (dict(p=(.190, .240, .570), fair=(.300, .260, .440)), "LADDER", None,
                     "Recommendation: Brackwell to win or draw."),
    "draw and one": (dict(p=(.260, .520, .220), fair=(.330, .390, .280)), "LADDER", None,
                     "Recommendation: the draw, together with a win for one of the two teams (which one is not set)."),
    "draw": (dict(p=(.260, .520, .220), fair=(.290, .460, .250)), "PLAY", None, "Recommendation: the draw."),
    "chance": (dict(p=(.421, .279, .300), fair=(.360, .290, .350)), "PASS", "floor",
               NO + "the model gave none of the three outcomes a chance of 50% or more."),
    "gap": (dict(p=(.571, .240, .189), fair=(.544, .250, .206)), "PASS", "floor",
            NO + "the model rated a win for Aldmere at 57.1%, only 2.7 points above the bookmakers' 54.4%; a recommendation "
                 "needs 4 points or more."),
    "gap at the line": (dict(p=(.5897, .2303, .180), fair=(.550, .250, .200)), "PASS", "floor",
                        NO + "the model rated a win for Aldmere at 58.97%, only 3.97 points above the bookmakers' 55.00%; a "
                             "recommendation needs 4 points or more."),
    "gap below": (dict(p=(.530, .260, .210), fair=(.575, .240, .185)), "PASS", "floor",
                  NO + "the bookmakers rated a win for Aldmere more likely (57.5%) than the model did (53.0%)."),
    "gap below by a hair": (dict(p=(.5301, .260, .2099), fair=(.5304, .260, .2096)), "PASS", "floor",
                            NO + "the bookmakers rated a win for Aldmere more likely (53.04%) than the model did (53.01%)."),
    "no price": (dict(p=(.550, .250, .200), fair=None), "PASS", "noref",
                 NO + "we held no bookmaker prices for this game, so there was nothing to compare the model with."),
    "no whole price": (dict(p=(.560, .240, .200), fair=None, quoted=2), "PASS", "noref",
                       NO + "the bookmakers' prices for this game were incomplete, so there was nothing whole to compare the "
                            "model with."),
    "two bookmakers": (dict(p=(.540, .250, .210), fair=(.520, .260, .220), books=2), "PASS", "noref",
                       NO + "the model rated a win for Aldmere at 54.0%, only 2.0 points above the bookmakers' 52.0%; a "
                            "recommendation needs 4 points or more. Only 2 bookmakers had priced all three outcomes."),
    "one bookmaker, chance": (dict(p=(.450, .280, .270), fair=(.400, .290, .310), books=1), "PASS", "noref",
                              NO + "the model gave none of the three outcomes a chance of 50% or more. Only 1 bookmaker had "
                                   "priced all three outcomes."),
    "thin": (dict(p=(.600, .230, .170), fair=(.540, .260, .200), books=3), "PASS", "thin_close",
             NO + "only 3 bookmakers had priced all three outcomes; a recommendation needs four or more."),
    "default": (dict(p=(.620, .220, .160), fair=(.500, .270, .230), rating=("model", "default")), "PASS", "default_rating",
                NO + "the model has no rating of its own for Brackwell yet, so its numbers rest on a starting estimate."),
    "both default": (dict(p=(.620, .220, .160), fair=(.500, .270, .230), rating=("default", "default")), "PASS",
                     "default_rating", NO + "the model has no rating of its own for Aldmere or Brackwell yet, so its numbers "
                                            "rest on a starting estimate."),
    "one sided": (dict(PASS8, injuries=(4, 0)), "PASS", "injuries_one_sided",
                  NO + "Aldmere had 4 names on the injury list and Brackwell had none; we cannot tell whether "
                       "Brackwell's report was missing."),
    "one sided, away": (dict(PASS8, injuries=(0, 1)), "PASS", "injuries_one_sided",
                        NO + "Brackwell had 1 name on the injury list and Aldmere had none; we cannot tell whether "
                             "Aldmere's report was missing."),
    "both empty": (dict(PASS8, injuries=(0, 0)), "PASS", "injuries_both_empty",
                   NO + "neither team had any names on the injury list, and an empty report may only mean it could not be read."),
    "clock": (dict(PASS8, clock="1500"), "PASS", "kickoff_clock",
              NO + "our kick-off time and Kalshi's differ by an hour or more, so we do not know which is right."),
    "cost": (dict(p=(.560, .240, .200), fair=(.510, .270, .220), ask=.56), "PASS", "exec_non_positive",
             NO + "on Kalshi, the price for a win for Aldmere plus its trading fee cost as much as or more than the model's "
                  "own chance."),
}


def result(mid, home, away, p, score, close_fair=None, ref="books", **kw):
    r = "H" if score[0] > score[1] else "A" if score[0] < score[1] else "D"
    return {"match_id": mid, "date": "2027-01-09T15:00:00", "home_team": home, "away_team": away,
            "predicted": {"home_win_prob": p[0], "draw_prob": p[1], "away_win_prob": p[2], "tier": "lean",
                          "model_version": "marker_model_name"},
            "actual": {"home_score": score[0], "away_score": score[1], "result": r},
            "graded": {"log_loss": .1234, "top_pick_hit": True, "close_reference": ref if close_fair else None,
                       "close_fair": dict(zip(("HOME", "DRAW", "AWAY"), close_fair)) if close_fair else None}, **kw}


RESULTS = [result(1, "Aldmere", "Brackwell", (.53123, .25581, .21296), (2, 1), (.4971, .2689, .234)),
           result(2, "Corley", "Dunmore", (.41, .289, .301), (1, 1)),
           result(3, "Eastry", "Fenwick", (.447, .276, .277), (0, 2), (.44, .27, .29))]


def results(rows=RESULTS, day="2027-01-09", vs="books", **top):
    nxt = (datetime.fromisoformat(day) + timedelta(days=1)).date().isoformat()
    figures = {"books": dict(games=2, model_log_loss=.95914, close_log_loss=.96851, kalshi_only_closes=0),
               "worse": dict(games=2, model_log_loss=.97, close_log_loss=.96851, kalshi_only_closes=0),
               "even": dict(games=2, model_log_loss=.96852, close_log_loss=.96849, kalshi_only_closes=0),
               "mixed": dict(games=3, model_log_loss=.95914, close_log_loss=.96851, kalshi_only_closes=1),
               "none": dict(games=0, model_log_loss=None, close_log_loss=None, kalshi_only_closes=0)}[vs]
    return {"exported_at": "2027-01-10T09:00:00Z", "sport": "soccer", "competition_code": "PL",
            "start_date": f"{day}T08:00:00", "end_date": f"{nxt}T08:00:00", "count": len(rows), "results": rows,
            "record": {"games": len(rows), "hits": 1, "vs_close": figures}, **top}


TALLY = {"kind": "results_tally_v1", "exported_at": "2027-01-16T09:00:00Z", "days": 30, "sections": [
    {"title": "MLB", "figures": {"vs_close": {"games": 9, "model_log_loss": .1, "close_log_loss": .2}}},
    {"title": "Soccer (PL)", "figures": {"mean_log_loss": .7777, "vs_close": {
        "games": 41, "model_log_loss": 1.0123, "close_log_loss": .9987, "kalshi_only_closes": 0}}}]}

HARNESS = r"""
const els={}; function mkEl(){ return {innerHTML:"",hidden:false,className:"",on:{},addEventListener(e,f){this.on[e]=f;},querySelectorAll(){return [];}}; }
const window={scrollY:0,innerHeight:800,scrollBy(){}};
const ticks=[]; function setInterval(f){ ticks.push(f); return ticks.length; }
function $(id){ return els[id]||(els[id]=mkEl()); }
let coverageDoc=null, ghLoadSeq=0, ghServerName=null; console.log=(...a)=>{};
const say=x=>process.stdout.write(JSON.stringify(x));
"""


def page(tmp_path, tail, html=None, stubs=""):
    html = html or _cockpit()
    return words.run_node(tmp_path, "\n".join([HARNESS, stubs, _fn(html, "esc"), _fn(html, "utcMs"), _const(html, "REDATED_DRIFT_MS"), _const(html, "PLACEHOLDER_LABEL"),
                                               _fn(html, "isPlaceholderKickoff"), _fn(html, "redatedLabel"), region(html), tail]))


def cards(tmp_path, docs, cover=COVER, done=(), now=NOW, html=None):
    """The cards as {home team: its text}, and the text of the whole part."""
    out = page(tmp_path, f"""const docs={json.dumps(docs)}.map((doc,i)=>({{name:"f"+i,doc}}));
      for(const d of {json.dumps(list(done))}) takeModelResults(d,"host/latest/x.json");
      say(mvCardsHTML(docs,{json.dumps(cover)},modelResults,Date.parse("{now}")));""", html)
    found = {re.search(r"<h3>(.*?) v ", c).group(1): words.shown(c) for c in re.findall(r"<article.*?</article>", out, re.S)}
    return found, words.shown(re.sub(r"<article.*?</article>", " ", out, flags=re.S)), out


def last(tmp_path, res, docs=(), cover=COVER, tally=TALLY, state="done", lists=None, name="host/latest/x.json"):
    return page(tmp_path, f"""const docs={json.dumps(list(docs))}.map((doc,i)=>({{name:"f"+i,doc}}));
      for(const d of {json.dumps(list(res))}) takeModelResults(d,"{name}");
      say(mvLastHTML({{docs,cover:{json.dumps(cover)},results:modelResults,tally:{json.dumps(tally)},
        lists:{json.dumps(lists or {})},last:{{state:"{state}",found:[]}}}}));""")


def one(tmp_path, row, **kw):
    return cards(tmp_path, [desk([row])], **kw)[0][row["home_team"]]


# ------------------------------------------------------------------------------------- (14), (29): the sentences

@pytest.fixture(scope="module")
def spoken(tmp_path_factory):
    rows = [game(i, "Aldmere", "Brackwell", **s[0], ko=KO + timedelta(minutes=5 * i))
            for i, s in enumerate(SENTENCES.values(), 1)]
    doc = desk(rows)
    out = page(tmp_path_factory.mktemp("s"), f"""const doc={json.dumps(doc)};
      say(mvRows([{{name:"f",doc}}]).map(r=>({{lead:mvLead(r),card:mvCard({{comp:r.comp,row:r,newest:r,kick:r.kick,held:false}},0)}})));""")
    assert len(out) == len(SENTENCES)
    return {k: (p["desk"], o["lead"], o["card"]) for k, p, o in zip(SENTENCES, doc["predictions"], out)}


@pytest.mark.parametrize("case", SENTENCES)
def test_each_reason_of_the_desk_has_its_ruled_sentence(spoken, case):
    _, call, kind, text = SENTENCES[case]
    block, lead, card = spoken[case]
    assert (block["call"], block["pass_kind"]) == (call, kind), block["reasons"]      # the Desk did what the case says
    assert lead.split(". ", 1)[1] == text
    assert not words.offences(words.shown(card)), words.offences(words.shown(card))


def test_every_pass_kind_of_a_premier_league_forecast_is_covered():
    """The kinds desk_policy can write are read from it; one that is not here has no ruled sentence and is named."""
    src = open(dp.__file__, encoding="utf-8").read()
    kinds = set(re.findall(r'pass_kind"?\]?\s*[=:]\s*"(\w+)"', src)) | {v for k, v in vars(dp).items()
                                                                        if k.endswith("_KIND") and isinstance(v, str)}
    said = {s[2] for s in SENTENCES.values() if s[2]}
    assert said <= kinds, said - kinds
    assert {"floor", "noref", "thin_close", "stale_price", "venue_unconfirmed"} <= kinds
    quiet = {"stale_price": "a rule that is switched off", "venue_unconfirmed": "the held game's own sentence",
             "market_only": "no card", "shadow_league": "no card", "host_fence": "no card", "started": "never shown, by (2)"}
    other = kinds - said - set(quiet)          # other sports' kinds, none of which a soccer forecast can carry
    assert not [k for k in other if "soccer" in k.lower()], other


@pytest.mark.parametrize("desk_block,text", [
    ({"call": "PASS", "pass_kind": "a_kind_of_tomorrow"}, "No recommendation."),
    ({"call": "PASS", "pass_kind": None}, "No recommendation."),
    ({"call": "PASS", "pass_kind": "stale_price"}, "No recommendation."),
    ({"call": "LADDER", "pick": "HOME"}, "Whether this game has a recommendation could not be read from the file."),
    ({"call": "HOLD"}, "Whether this game has a recommendation could not be read from the file.")])
def test_an_unknown_kind_or_call_gets_no_invented_reason(tmp_path, desk_block, text):
    doc = desk([game(1, "Aldmere", "Brackwell", **GOOD)])
    doc["predictions"][0]["desk"].update(desk_block)
    card = cards(tmp_path, [doc])[0]["Aldmere"]
    assert f"at 61.2%. {text} Chance" in card, card


def test_a_figure_that_would_print_at_the_line_is_printed_at_two_decimals(tmp_path):
    card = one(tmp_path, game(1, "Aldmere", "Brackwell", p=(.4996, .2604, .24), fair=(.44, .28, .28)))
    assert "at 49.96%. No recommendation: the model gave none" in card and "The model 49.96%" in card and "50.0%" not in card
    card = one(tmp_path, game(1, "Aldmere", "Brackwell", p=(.5897, .2303, .18), fair=(.55, .25, .2)))
    assert "outcome at 58.97%." in card and "The model 58.97% Bookmakers 55.00%" in card and "+3.97" in card
    assert "59.0%" not in card and "+4.0" not in card
    # a gap of exactly four points that the Desk computed a hair under: the page does not call 4.00 less than 4 (#1418)
    row = game(1, "Aldmere", "Brackwell", p=(.56, .24, .2), fair=(.52, .26, .22))
    doc = desk([row])
    d = doc["predictions"][0]["desk"]
    d.update(call="PASS", pass_kind="floor", edge_pp=3.9999999999999925)
    assert "at 56.0%. No recommendation. Chance" in cards(tmp_path, [doc])[0]["Aldmere"]


@pytest.mark.parametrize("p,words_", [
    ((.40, .37, .23), "A win for Aldmere was the model's most likely outcome at 40.0%, with the draw within 3 points of it at 37.0%. No"),
    ((.40, .3699, .2301), "A win for Aldmere was the model's most likely outcome at 40.0%. No"),
    ((.3401, .33, .3299), "at 34.0%, with the draw within 3 points of it at 33.0%. No"),
    ((.34, .33, .33), "at 34.0%, with the draw and a win for Brackwell within 3 points of it at 33.0%. No"),
    ((.30, .345, .355), "A win for Brackwell was the model's most likely outcome at 35.5%, with the draw within 3 points of it at 34.5%. No"),
    ((.31, .36, .33), "The draw was the model's most likely outcome at 36.0%, with a win for Brackwell within 3 points of it at 33.0%. No")])
def test_the_near_tie_is_three_points_on_whole_ten_thousandths(tmp_path, p, words_):
    assert words_ in one(tmp_path, game(1, "Aldmere", "Brackwell", p=p, fair=(.4, .3, .3)))


def test_the_numbers_in_the_sentences_are_the_desks_own(tmp_path):
    got = page(tmp_path, "say({r:MODEL_RULES,h:MODEL_OLD_H,n:MODEL_NEAR,c:Object.keys(MODEL_COMPETITIONS)});")
    assert got["r"] == {"SOCCER": {"chance": round(dp.POLICY["SOCCER"]["pMin"] * 10000), "gap": dp.POLICY["SOCCER"]["eMin"],
                                   "thin": dp.PASSCLASS["minBooks"], "priced": dp.THIN_CLOSE["minBooks"]}}
    assert got["h"] == close.STALE_BOOK_H and got["n"] == 300 and got["c"] == ["PL"]


# ------------------------------------------------------------------------------------------ (1), (2): which cards

@pytest.mark.parametrize("change", [
    dict(engine="model_shadow"), dict(certification={"label": "UNCERTIFIED", "text": "x"}),
    "venue_edge", "market_only", "shadow_league", "host_fence", "no desk block"])
def test_each_exclusion_leaves_the_game_without_a_card(tmp_path, change):
    doc = desk([game(1, "Aldmere", "Brackwell", **GOOD), game(2, "Corley", "Dunmore", **GOOD)])
    assert set(cards(tmp_path, [doc])[0]) == {"Aldmere", "Corley"}
    if isinstance(change, dict):
        found, rest, _ = cards(tmp_path, [{**doc, **change}])
        assert not found and "No game with a live model is in the files loaded." in rest
        return
    d = doc["predictions"][0]
    if change == "no desk block":
        del d["desk"]
    elif change == "venue_edge":
        d["desk"]["engine"] = change
    else:
        d["desk"].update(call="PASS", pass_kind=change)
    assert set(cards(tmp_path, [doc])[0]) == {"Corley"}


def test_the_coverage_file_decides_which_model_is_live(tmp_path):
    doc = desk([game(1, "Aldmere", "Brackwell", **GOOD)])
    for status in ("SHADOW", "MARKET-ONLY", "UNKNOWN", "live", None):
        found, rest, _ = cards(tmp_path, [doc], {"date": "2027-01-16", "competitions": [{"code": "PL", "status": status}]})
        assert not found and "No game with a live model is in the files loaded." in rest, status
    for cover in (None, {}, {"competitions": "PL"}):
        found, rest, _ = cards(tmp_path, [doc], cover)
        assert not found and "The list of competitions with a live model was not loaded, so no forecast is shown." in rest
    found, rest, _ = cards(tmp_path, [doc], {"date": "2027-01-15", "competitions": [{"code": "NFL", "status": "LIVE"}]})
    assert not found and ("The list of live models loaded is for Friday, January 15. It names only competitions with a game "
                          "that day, and the Premier League is not on it, so its forecasts are not shown.") in rest
    # nothing is written for one sport: another competition counts on the day its line reads LIVE, by its own rows
    doc["predictions"][0]["competition"] = "XYZ"
    found, _, _ = cards(tmp_path, [doc], {"date": "2027-01-16", "competitions": [{"code": "XYZ", "status": "LIVE"}]})
    assert "Competition XYZ (name not on file)" in found["Aldmere"]
    doc["sport"] = "mlb"
    text = cards(tmp_path, [doc], {"date": "2027-01-16", "competitions": [{"code": "XYZ", "status": "LIVE"}]})[0]["Aldmere"]
    assert "Not described yet for this competition." in text and "What it did not use" not in text


@pytest.mark.parametrize("ko,here", [
    (datetime(2027, 1, 16, 5, 0), True), (datetime(2027, 1, 17, 4, 59), True),         # the first and the last minute of Jan 16 in New York
    (datetime(2027, 1, 16, 4, 59), False), (datetime(2027, 1, 17, 5, 0), False), (datetime(2027, 1, 19, 20, 0), False)])
def test_a_card_stands_on_its_own_days_list(tmp_path, ko, here):
    """852 item 1(a): "A game whose kick-off's New York date is not the loaded list's date has no card, and your sentence of Q1
    says which day the list is for"."""
    doc = desk([game(1, "Aldmere", "Brackwell", **GOOD), game(2, "Corley", "Dunmore", **GOOD, ko=ko)], AS_OF.replace(day=15))
    say = ("The list of live models loaded is for Saturday, January 16. It speaks for that day alone, so a game of the "
           "Premier League on another day has no card.")
    found, rest, _ = cards(tmp_path, [doc], now="2027-01-15T14:30:00Z")
    assert set(found) == ({"Aldmere", "Corley"} if here else {"Aldmere"}) and rest.count(say) == (0 if here else 1)
    assert not words.offences(rest)
    if here:
        return
    alone = desk([game(2, "Corley", "Dunmore", **GOOD, ko=ko)], AS_OF.replace(day=15))
    found, rest, _ = cards(tmp_path, [alone], now="2027-01-15T14:30:00Z")
    assert not found and say in rest and "No game with a live model" not in rest and "has been played" not in rest
    done = results([result(2, "Corley", "Dunmore", GOOD["p"], (1, 0), date=ko.isoformat())], "2027-01-19")      # played: nothing is held back
    assert "has been played" in cards(tmp_path, [alone], done=[done])[1] and say not in cards(tmp_path, [alone], done=[done])[1]
    elc = desk([game(3, "Eastry", "Fenwick", **GOOD)], AS_OF.replace(day=15))             # another live league, its game on the list's day
    elc["competition_code"] = elc["predictions"][0]["competition"] = "ELC"
    rest = cards(tmp_path, [doc, elc], {**COVER, "competitions": COVER["competitions"] + [{"code": "ELC", "status": "LIVE"}]})[1]
    assert rest.count("It speaks for that day alone") == 1 and say in rest                 # the note names the league it is true of
    other = {"date": "2027-01-16", "competitions": [{"code": "PL", "status": "MARKET-ONLY"}]}
    assert say not in cards(tmp_path, [doc], other)[1]                                  # no live model there: nothing to say of a day
    for undated in ({"competitions": COVER["competitions"]}, {**COVER, "date": None}):
        found, rest, _ = cards(tmp_path, [doc], undated)
        assert not found and "The list of live models loaded is for a day it does not name." in rest


def test_a_game_with_no_start_time_says_so_and_has_no_card(tmp_path):
    """856 item 1(a): "a game whose kick-off time is not known now has no card, and the note calls it a game on another day.
    Say what is so: its start time is not known (law 4)."""
    doc = desk([game(1, "Aldmere", "Brackwell", **GOOD), game(2, "Corley", "Dunmore", **GOOD)])
    doc["predictions"][0]["utc_date"] = None
    said = "The start time of Aldmere v Brackwell is not known, so it has no card."
    found, rest, _ = cards(tmp_path, [doc])
    assert set(found) == {"Corley"} and rest.count(said) == 1 and "on another day" not in rest and not words.offences(rest)
    found, rest, _ = cards(tmp_path, [doc], {**COVER, "date": None})
    assert not found and said in rest
    for quiet in ({"date": "2027-01-16", "competitions": [{"code": "PL", "status": "MARKET-ONLY"}]}, {"date": "2027-01-16", "competitions": []}):
        assert said not in cards(tmp_path, [doc], quiet)[1]                                  # no live model there: no card to miss
    done = results([result(1, "Aldmere", "Brackwell", (.53, .26, .21), (2, 1))], "2027-01-16")
    assert said not in cards(tmp_path, [doc], done=[done])[1]                                # its result is in: there is no card to wait for


def test_no_file_and_no_game_say_so(tmp_path):
    assert "No forecast is loaded yet." in cards(tmp_path, [])[1]
    assert "No game with a live model is in the files loaded." in cards(tmp_path, [desk([])])[1]


def test_one_card_a_game_by_kind_then_by_the_newest_comparison(tmp_path):
    def at(p, h, m, closing=False, mid=1):
        return desk([game(mid, "Aldmere", "Brackwell", p=(p, .25, round(.75 - p, 4)), fair=(.5, .27, .23))],
                    AS_OF.replace(hour=h, minute=m, second=0), closing)
    early, late = at(.61, 9, 5), at(.62, 14, 40)
    run1, run2 = at(.63, 14, 20, True), at(.64, 14, 25, True)
    for docs, want in (([early, late], "62.0%"), ([late, early], "62.0%"),
                       ([run1, late, early], "63.0%"), ([late, run1], "63.0%"),        # the run before kick-off over a later day's row
                       ([run2, run1, late], "64.0%"), ([run1, run2], "64.0%"),
                       ([at(.65, 15, 0), early], "61.0%"),                              # compared at the kick-off itself: not before it
                       ([at(.65, 15, 30, True), run1], "63.0%"),
                       ([early, at(.62, 14, 40, mid=77)], "62.0%")):                    # another machine's id for the same game
        found, _, raw = cards(tmp_path, docs)
        assert raw.count("<article") == 1 and f"most likely outcome at {want}" in found["Aldmere"], (want, found)
    two = desk([game(1, "Aldmere", "Brackwell", **GOOD), game(2, "Aldmere", "Brackwell", **GOOD, ko=KO + timedelta(hours=4))])
    assert cards(tmp_path, [two])[2].count("<article") == 2                             # the same teams at another start


def test_a_started_game_keeps_its_card_until_its_result_is_loaded(tmp_path):
    """852 item 1(b): "The page says "Kicked off at" only where the row it shows is the run before kick-off's own ... Where the
    start time has passed and the row shown is an earlier comparison, the card claims no kick-off"."""
    doc, run = desk([game(1, "Aldmere", "Brackwell", **GOOD)]), desk([game(1, "Aldmere", "Brackwell", **GOOD)], AS_OF.replace(hour=14, minute=25), True)
    later, passed = "2027-01-16T15:00:00Z", "Its start time, 10:00 AM ET, has passed, and the last comparison before it was not loaded."
    for docs in ([run], [doc, run]):
        card = cards(tmp_path, docs, now=later)[0]["Aldmere"]
        assert "Kicked off at 10:00 AM ET. The comparison below was made Sat, Jan 16, 9:25 AM ET. Chance when compared, 34 minutes before kick-off" in card
        assert "61.2%" in card and "start time" not in card
    card = cards(tmp_path, [doc], now=later)[0]["Aldmere"]
    assert passed + " The comparison below was made Sat, Jan 16, 4:05 AM ET. Chance when compared, 5 hours 54 minutes before its start time" in card
    assert "61.2%" in card and "icked off" not in card and "kick-off" not in card
    for docs in ([doc], [run]):                                                          # before the start: neither sentence
        card = cards(tmp_path, docs, now="2027-01-16T14:59:59Z")[0]["Aldmere"]
        assert "icked off" not in card and "start time" not in card and "before kick-off" in card
    after = desk([game(1, "Aldmere", "Brackwell", **GOOD)], AS_OF.replace(hour=15, minute=1))
    card = cards(tmp_path, [after], now=later)[0]["Aldmere"]
    assert card.endswith("The comparison made before kick-off was not loaded.") and "%" not in card
    done = results([result(1, "Aldmere", "Brackwell", GOOD["p"], (1, 0), date="2027-01-16T15:00:00")], "2027-01-16")
    found, rest, _ = cards(tmp_path, [doc], now=later, done=[done])
    assert not found and "Every game with a live model in the files loaded has been played." in rest
    other = results([result(1, "Corley", "Dunmore", GOOD["p"], (1, 0))], "2027-01-16")     # an id alone is not the game
    assert cards(tmp_path, [doc], now=later, done=[other])[0]
    del doc["desk_meta"]
    assert "is not in the file, so it is not shown." in cards(tmp_path, [doc])[0]["Aldmere"]


def test_a_game_called_off_shows_no_figure_until_a_later_comparison(tmp_path):
    """No sentence of the ruling covers it: a loaded file that says the game is off is believed over the day's file."""
    day = desk([game(1, "Aldmere", "Brackwell", **GOOD), game(2, "Corley", "Dunmore", **GOOD)])

    def run(status, mid=1):
        doc = desk([game(2, "Corley", "Dunmore", **GOOD)], AS_OF.replace(hour=14, minute=20), True)
        doc["closing"]["called_off"] = [{"match_id": mid, "status": status}]
        return doc
    for status, said in (("POSTPONED", "This game was postponed, so no forecast is shown."),
                         ("CANCELLED", "This game was called off, so no forecast is shown."),
                         ("STALE_ORPHAN", "This game is no longer listed as one to be played, so no forecast is shown.")):
        for docs, cover in (([day, run(status)], COVER), ([run(status), day], COVER),
                            ([day], {**COVER, "now": "2027-01-16T12:00:00Z", "competitions": [
                                {"code": "PL", "status": "LIVE", "void": [[1, status]]}]})):
            for now in (NOW, "2027-01-16T16:00:00Z"):
                found = cards(tmp_path, docs, cover, now=now)[0]
                assert found["Aldmere"].endswith("Aldmere v Brackwell " + said), found["Aldmere"]
                assert "%" not in found["Aldmere"] and "61.2%" in found["Corley"] and not words.offences(found["Aldmere"])
    again = desk([game(1, "Aldmere", "Brackwell", **GOOD)], AS_OF.replace(hour=14, minute=40))
    assert "61.2%" in cards(tmp_path, [day, run("POSTPONED"), again])[0]["Aldmere"]      # listed again since
    assert "61.2%" in cards(tmp_path, [day, run("POSTPONED", 9)])[0]["Aldmere"]
    for word, said in (("postponed", "was postponed"), ("cancelled", "was called off"), ("stale_orphan", "is no longer listed")):
        own = copy.deepcopy(again)                                   # the row's own status, though its comparison is later
        own["predictions"][0]["status"] = word
        for docs in ([own], [day, own], [day, run("POSTPONED"), own]):
            card = cards(tmp_path, docs)[0]["Aldmere"]
            assert said in card and "%" not in card
    other = {**COVER, "now": "2027-01-16T12:00:00Z", "competitions": [
        {"code": "PL", "status": "LIVE", "void": []}, {"code": "NCAAMB", "status": "MARKET-ONLY", "void": [[1, "CANCELLED"]]}]}
    college = run("CANCELLED")
    college["closing"]["family"] = "NFL"
    assert "61.2%" in cards(tmp_path, [day, college], other)[0]["Aldmere"]               # another competition's game 1
    raw = page(tmp_path, f"""say(mvCardsHTML([{{name:"laptop/latest/a.json",doc:{json.dumps(day)}}},{{name:"host/latest/b.json",doc:{json.dumps(run("POSTPONED"))}}}],{json.dumps(COVER)},[],0));""")
    assert "postponed" not in raw                                    # the laptop's ids are not the host's


def test_a_game_called_off_stays_so_when_the_file_that_said_it_is_replaced(tmp_path):
    """The next kick-off's file takes the place of the one that named the game (exports_mirror keeps one a kind)."""
    day = desk([game(1, "Aldmere", "Brackwell", **GOOD), game(2, "Corley", "Dunmore", **GOOD)])
    named, after = desk([], AS_OF.replace(hour=12), True), desk([game(2, "Corley", "Dunmore", **GOOD)], AS_OF.replace(hour=14), True)
    named["closing"]["called_off"] = [{"match_id": 1, "status": "POSTPONED"}]
    again = desk([game(1, "Aldmere", "Brackwell", **GOOD)], AS_OF.replace(hour=14, minute=40))
    html = _cockpit()
    assert _fn(html, "loadDocs").index("keepModelCalledOff()") < _fn(html, "loadDocs").index("takeCoverage(fs)")
    for first, cover in (([day, named], COVER), ([day], {**COVER, "now": "2027-01-16T12:00:00Z", "competitions": [
            {"code": "PL", "status": "LIVE", "void": [[1, "POSTPONED"]]}]})):
        got = page(tmp_path, f"""const put=(docs,cover)=>{{ keepModelCalledOff(); modelDocs=docs.map((doc,i)=>({{name:"host/latest/"+i,doc}})); coverageDoc=cover; }};
          const box=$("modelCards"), out=[]; Date.now=()=>Date.parse("2027-01-16T14:45:00Z"); $("modelView").hidden=false;
          put({json.dumps(first)},{json.dumps(cover)}); renderModelView(); renderModelView(); put({json.dumps([day, after])},{json.dumps(COVER)}); renderModelView(); out.push(box.innerHTML);
          put({json.dumps([day, after])},{json.dumps(COVER)}); renderModelView(); out.push(box.innerHTML,modelOff.length);
          put({json.dumps([again, after])},{json.dumps(COVER)}); renderModelView(); out.push(box.innerHTML); say(out);""")
        for shown in got[:2]:
            assert "This game was postponed" in shown and shown.count("Recommendation:") == 1
        assert got[2] == 1 and "postponed" not in got[3] and got[3].count("Recommendation:") == 2


HOST, HAND, LAPTOP = "host/latest/window_24h.json", "", "laptop/latest/window_24h.json"
TEN, TWO = "2027-01-16T10:05:00.000000Z", "2027-01-16T14:05:00.000000Z"
OFF = "This game was postponed, so no forecast is shown."


def hourly(at=TWO, home="Aldmere", away="Brackwell", start="2027-01-16T15:00:00", comp="PL", mark=None, status="scheduled"):
    """The hourly card of the next 24 hours, by the fields this view reads of it (src/walters/window.py)."""
    row = {"match_id": 1, "home_team": home, "away_team": away, "competition": comp, "family": "SOCCER" if comp == "PL" else comp, "utc_date": start, "status": status}
    return {"exported_at": at, "window": {}, "fixtures": [{**row, **({"prediction_withheld": mark} if mark else {})}]}


def after(tmp_path, *hours, docs=None, hidden=False, cover=COVER):
    """The view's words with these comparisons loaded (by default the morning's), then these cards, (card, its name) in the order they load."""
    slate = [desk([game(1, "Aldmere", "Brackwell", **GOOD)])] if docs is None else docs
    html = _cockpit()
    load = "\n".join(f"ingestWindowText({json.dumps(json.dumps(c))},{json.dumps(name)});" for c, name in hours)
    return words.shown(page(tmp_path, f"""modelDocs={json.dumps(slate)}.map((doc,i)=>({{name:"host/latest/f"+i,doc}})); coverageDoc={json.dumps(cover)};
      Date.now=()=>Date.parse("2027-01-16T14:30:00Z"); $("modelView").hidden={json.dumps(hidden)}; drawModelCards(); {load}
      if({json.dumps(hidden)}) drawModelCards(); say($("modelCards").innerHTML);""", stubs="function renderWindow(){}\n" + _fn(html, "ingestWindowText")))


def compared(hour, minute=0, **kw):
    return desk([game(1, "Aldmere", "Brackwell", **GOOD, **kw)], AS_OF.replace(hour=hour, minute=minute))


def found_off(at, status="POSTPONED"):
    return {"predictions": [], "closing": {"family": "SOCCER", "called_off": [{"match_id": 1, "status": status}]}, "desk_meta": {"as_of": at}}


@pytest.mark.parametrize("mark", ["reversed", "mismatch"])
@pytest.mark.parametrize("hidden", [False, True])
def test_a_game_the_hourly_card_holds_shows_no_forecast(tmp_path, mark, hidden):
    """646 item 5(c): "A WITHHELD GAME shows no forecast from this or any earlier file". The mark comes with the hour's own
    look at the day's games; the morning's comparison, still loaded, was made before it (862 item 2(a))."""
    held, clear, early = hourly(mark=mark), hourly(), hourly(TEN)
    see = lambda *hours, **kw: after(tmp_path, *hours, hidden=hidden, **kw)      # noqa: E731
    out = see((clear, HOST))
    assert "61.2%" in out and "Recommendation:" in out and HELD not in out
    for order in ([(held, HOST)], [(held, HAND)], [(held, HOST), (early, "host/2027-01-16/window_24h.json")], [(early, HOST), (held, HOST)]):
        out = see(*order)                                                       # an older card loaded after it lifts nothing
        assert HELD in out and "%" not in out and "Recommendation:" not in out
    for order, docs in (([(hourly(TEN, mark=mark), HOST), (clear, HOST)], None), ([(held, HOST)], [compared(9, 5), compared(14, 20)])):
        out = see(*order, docs=docs)                                            # a later card without the mark, a later comparison without it
        assert HELD not in out and "61.2%" in out
    out = see((held, HOST), docs=[compared(9, 5), compared(14, 20, mark=mark)])
    assert HELD in out and "%" not in out


def test_the_newest_word_on_a_mark_stands_once_its_file_is_gone(tmp_path):
    """The run before kick-off carried the mark. While it is loaded it is the comparison shown, and it holds no forecast. Once
    the next kick-off's file has its place, the hourly card made since is the newest word on the game."""
    slate, marked = compared(9, 5), desk([game(1, "Aldmere", "Brackwell", **GOOD, mark="reversed")], AS_OF.replace(hour=14, minute=0), True)
    html = _cockpit()
    got = page(tmp_path, f"""const box=$("modelCards"), out=[], put=(...docs)=>{{ keepModelCalledOff(); modelDocs=docs.map((doc,i)=>({{name:"host/latest/"+i,doc}})); drawModelCards(); out.push(box.innerHTML); }};
      coverageDoc={json.dumps(COVER)}; Date.now=()=>Date.parse("2027-01-16T14:30:00Z"); put({json.dumps(slate)},{json.dumps(marked)});
      for(const c of {json.dumps([hourly(TEN), hourly()])}){{ ingestWindowText(JSON.stringify(c),"{HOST}"); drawModelCards(); out.push(box.innerHTML); put({json.dumps(slate)}); put({json.dumps(slate)},{json.dumps(marked)}); }} say(out);""",
               stubs="function renderWindow(){}\n" + _fn(html, "ingestWindowText"))
    loaded, early, early_gone, _, late, late_gone, _ = [words.shown(x) for x in got]
    for held in (loaded, early, early_gone, late):
        assert HELD in held and "%" not in held
    assert HELD not in late_gone and "61.2%" in late_gone


def test_only_the_hosts_own_word_on_these_two_teams_counts(tmp_path):
    """Two machines give one id to two games, and a card chosen by hand carries no folder: the names decide."""
    for step in ((hourly(mark="reversed"), LAPTOP), (hourly(mark="reversed", comp="NHL"), HOST), (hourly(None, mark="reversed"), HOST),
                 (hourly(mark="reversed", home="Corley", away="Dunmore"), HAND), (hourly(status="postponed", home="Corley", away="Dunmore"), HAND)):
        out = after(tmp_path, step)
        assert "61.2%" in out and HELD not in out and OFF not in out
    both = hourly(mark="reversed")
    both["fixtures"] = [None, both["fixtures"][0], *hourly(comp="NHL")["fixtures"], *hourly(home="Corley")["fixtures"], *hourly(away="Dunmore")["fixtures"]]
    assert HELD in after(tmp_path, (both, HOST))                                 # one id in four rows, and a row that is none


@pytest.mark.parametrize("last", [1, 7])
def test_a_word_on_either_id_of_one_game_counts(tmp_path, last):
    """Two host rows with the same teams and start are one card, whichever of the two ids the word names."""
    twins = [desk([game(i, "Aldmere", "Brackwell", **GOOD)], AS_OF + timedelta(minutes=i == last)) for i in (1, 7)]
    assert "61.2%" in after(tmp_path, docs=twins)
    assert OFF in after(tmp_path, docs=[*twins, found_off("2027-01-16T14:10:00Z")])
    assert HELD in after(tmp_path, (hourly(mark="reversed"), HOST), docs=twins)


@pytest.mark.parametrize("flip", [False, True])
def test_two_rows_of_one_game_in_one_file(tmp_path, flip):
    """The provider's fixture came again under a new id, so one file lists the game twice at one time. A mark on either row
    holds it; a row called off beside one still to be played is a listing withdrawn, and the game is on."""
    def card(**kw):
        both = [hourly(**kw)["fixtures"][0], {**hourly()["fixtures"][0], "match_id": 7}]
        return {**hourly(), "fixtures": both[::-1] if flip else both}
    held = (card(mark="mismatch"), HOST)
    assert HELD in after(tmp_path, held)
    twin = [game(1, "Aldmere", "Brackwell", **GOOD, mark="mismatch"), game(7, "Aldmere", "Brackwell", **GOOD)]
    run = {"closing_SOCCER.json": desk(twin[::-1] if flip else twin, AS_OF.replace(hour=14, minute=20), True)}
    got = sitting(tmp_path, ({**DAY, **run}, None, None), ({**DAY, **NEXT}, None, None), (SUNDAY, None, PLAYED))
    assert HELD in got[0][0] and HELD in got[1][0] and WAS_HELD in got[2][1]
    for status in ("cancelled", "stale_orphan"):
        first, second = card(status=status), card()
        second["fixtures"] = [{**f, "status": status if f["match_id"] == 7 else f["status"]} for f in second["fixtures"]]
        for one in (first, second):
            out = after(tmp_path, (one, HOST))
            assert "61.2%" in out and "no forecast is shown" not in out
    off = card(status="postponed")
    off["fixtures"] = [{**f, "status": "postponed"} for f in off["fixtures"]]
    assert OFF in after(tmp_path, (off, HOST))


def test_the_laptops_files_lift_no_hold_by_being_loaded(tmp_path):
    """865 item 2(a): a laptop's later comparison never lifts the host's hold, nor its word that a game is off; the host's own
    does. The laptop's own mark counts in the laptop's own comparisons."""
    lap = lambda doc, n="soccer_PL": {f"laptop/latest/{n}.json": doc}            # noqa: E731
    slate = desk([game(41, "Aldmere", "Brackwell", **GOOD)])
    got = sitting(tmp_path, (DAY, (hourly(mark="reversed"), HOST), None), (lap(slate), None, None), (lap(desk([game(41, "Aldmere", "Brackwell", **GOOD)], AS_OF.replace(hour=14, minute=20))), None, None))
    assert all(HELD in x[0] for x in got) and "%" not in got[1][0] + got[2][0]
    later = lap(desk([game(41, "Aldmere", "Brackwell", **GOOD)], AS_OF.replace(hour=14, minute=20)))
    for said in ({"host/latest/a.json": compared(14, mark="reversed")}, {"host/latest/a.json": compared(14)}):    # held in a comparison still loaded; and not held
        assert (HELD in sitting(tmp_path, ({**said, **later}, None, None))[0][0]) == (said["host/latest/a.json"]["predictions"][0]["prediction"] is None)
    off = (hourly(status="postponed"), HOST)
    got = sitting(tmp_path, (DAY, off, None), (later, None, None), ({"host/latest/b.json": compared(14, 30)}, None, None))
    assert OFF in got[0][0] and OFF in got[1][0] and "61.2%" in got[2][0]
    marked = desk([game(41, "Aldmere", "Brackwell", **GOOD, mark="reversed")], AS_OF.replace(hour=14, minute=20))
    out = sitting(tmp_path, ({**lap(marked), **lap(run_of(10)["closing_SOCCER.json"], "closing_SOCCER")}, None, None))[0][0]
    assert HELD in out and "%" not in out
    clear = lap(desk([game(41, "Aldmere", "Brackwell", **GOOD)], AS_OF.replace(hour=14, minute=30)), "soccer_PL_later")
    assert HELD not in sitting(tmp_path, ({**lap(marked), **clear}, None, None))[0][0]


@pytest.mark.parametrize("status,sentence", [
    ("postponed", OFF), ("cancelled", "This game was called off, so no forecast is shown."),
    ("stale_orphan", "This game is no longer listed as one to be played, so no forecast is shown.")])
def test_a_game_the_hourly_card_finds_off_is_named_so_before_its_start(tmp_path, status, sentence):
    """852 item 1(b): the card's status is kept, "so that a postponement is named before the start". A card can say that and
    carry no mark, so its word on the mark is never read without it: the forecast would be back for a game that is off."""
    out = after(tmp_path, (hourly(status=status), HOST))
    assert sentence in out and "%" not in out
    out = after(tmp_path, (hourly(TEN, mark="reversed"), HOST), (hourly(status=status), HOST))
    assert sentence in out and "%" not in out
    assert "61.2%" in after(tmp_path, (hourly(TEN, status=status), HOST), (hourly(), HOST))
    assert "61.2%" in after(tmp_path, (hourly(status=status), HOST), docs=[compared(9, 5), compared(14, 20)])


@pytest.mark.parametrize("hours,docs,cover,off", [
    ([TWO], [(9, 5), "14:10", (14, 20)], None, None),                   # a later comparison lifts what a run before kick-off found
    ([TWO], [(9, 5), "14:10", "14:20 CANCELLED"], None, "called off"),   # the newest of two words
    ([TWO], [(5, 0)], "07:20", None),                                   # the day's list says postponed, the hour's card lists it again
    ([TEN], [(9, 5), "14:10"], None, "postponed"),
])
def test_the_newest_word_on_a_game_called_off_stands(tmp_path, hours, docs, cover, off):
    files = [compared(*d) if isinstance(d, tuple) else found_off(f"2027-01-16T{d[:5]}:00Z", d[6:] or "POSTPONED") for d in docs]
    lists = COVER if cover is None else {**COVER, "now": f"2027-01-16T{cover}:00Z", "competitions": [{"code": "PL", "status": "LIVE", "void": [[1, "POSTPONED"]]}]}
    out = after(tmp_path, *[(hourly(at), HOST) for at in hours], docs=files, cover=lists)
    if off is None:
        assert "61.2%" in out and "no forecast is shown" not in out
    else:
        assert f"This game was {off}, so no forecast is shown." in out and "%" not in out


def test_a_card_that_lists_the_game_at_another_start_lifts_nothing_said_of_the_old_one(tmp_path):
    new = hourly(start="2027-01-16T17:30:00")
    assert OFF in after(tmp_path, (new, HOST), docs=[compared(9, 5), found_off("2027-01-16T13:10:00Z")])
    assert OFF in after(tmp_path, (hourly(TEN, status="postponed"), HOST), (new, HOST))
    assert HELD in after(tmp_path, (hourly(TEN, mark="reversed"), HOST), (new, HOST))
    assert OFF in after(tmp_path, (hourly(start="2027-01-16T17:30:00", status="postponed"), HOST))       # off, and given its new start
    held = after(tmp_path, (hourly(start="2027-01-16T17:30:00", mark="reversed"), HOST))
    assert HELD in held and "%" not in held                             # and so with a mark: it holds the game at whatever start it names


def test_a_card_made_after_the_run_before_kick_off_counts(tmp_path):
    docs = [compared(9, 5), run_of(5)["closing_SOCCER.json"]]
    for word, said in ((dict(mark="reversed"), HELD), (dict(status="postponed"), OFF)):
        out = after(tmp_path, (hourly("2027-01-16T14:15:00Z", **word), HOST), docs=docs)
        assert said in out and "%" not in out
        assert "61.2%" in after(tmp_path, (hourly("2027-01-16T14:04:00Z", **word), HOST), docs=docs)


def test_a_game_called_off_again_is_off(tmp_path):
    first, again = ({**DAY, "closing_SOCCER.json": found_off(f"2027-01-16T{at}:00Z")} for at in ("13:10", "14:20"))
    got = sitting(tmp_path, (first, None, None), ({**DAY, "host/latest/b.json": compared(13, 40)}, None, None), ({**again, "host/latest/b.json": compared(13, 40)}, None, None))
    assert [OFF in x[0] for x in got] == [True, False, True]


def test_the_start_that_counts_is_the_newest_comparisons(tmp_path):
    """The day's list has the old start and a later comparison the new one. The hour's card without the mark lifts the hold where it
    lists the game at the new start, and lifts nothing where it still has the old one."""
    old, new, one = KO.isoformat(), "2027-01-16T17:30:00", "2027-01-16T13:05:00Z"
    slate = [compared(9, 5), compared(12, 0, ko=datetime.fromisoformat(new))]
    for docs in (slate, slate[::-1]):
        out = after(tmp_path, (hourly(one, start=old, mark="reversed"), HOST), (hourly(start=new), HOST), docs=docs)
        assert HELD not in out and "61.2%" in out
        out = after(tmp_path, (hourly(one, start=new, mark="reversed"), HOST), (hourly(start=old), HOST), docs=docs)
        assert HELD in out and "%" not in out


def test_a_card_that_the_other_tab_cannot_draw_still_holds_its_game(tmp_path):
    html, card = _cockpit(), hourly(mark="reversed")
    card["fixtures"].append(None)
    got = page(tmp_path, f"""modelDocs=[{{name:"host/latest/f",doc:{json.dumps(DAY["host/latest/soccer_PL.json"])}}}]; coverageDoc={json.dumps(COVER)}; Date.now=()=>Date.parse("2027-01-16T14:30:00Z");
      $("modelView").hidden=false; drawModelCards(); const read=ingestWindowText({json.dumps(json.dumps(card))},"{HOST}"); say([read,$("nextSummary").textContent,$("modelCards").innerHTML]);""",
               stubs="function renderWindow(d){ d.fixtures.map(f=>f.market); }\n" + _fn(html, "ingestWindowText"))
    assert got[0] is False and got[1].startswith("Could not read window card") and HELD in got[2]


def test_a_card_this_view_cannot_read_stops_nothing_else(tmp_path):
    """The Next 24h tab reads the same file: its own words and the load's count of cards read are as they were."""
    html = _cockpit()
    got = page(tmp_path, f"""$("modelView").hidden=false; const a=ingestWindowText({json.dumps(json.dumps({**hourly(), "fixtures": [None, 7, {}, {"match_id": 1}]}))},"{HOST}");
      const b=ingestWindowText("not a file","{HOST}"), c=ingestWindowText({json.dumps(json.dumps(hourly()))}); say([a,b,c,drawn,Object.keys(modelSaid).length]);""",
               stubs="const drawn=[]; function renderWindow(d){ drawn.push(d.fixtures.length); }\n" + _fn(html, "ingestWindowText"))
    assert got == [True, False, True, [4, 1], 2]
    assert "ingestWindowText(w.text,w.name)" in html                             # a load passes the folder, which says whose ids they are


def ways_in(tmp_path, way, *loads, cover=COVER):
    """The page's own `loadDocs` behind each of the two ways in that take every file at once: the prediction-file picker, and the button
    that reads with a token. Each load is {name: document or text}. After each: (what the view shows, the button's note, the
    Next 24h line, the tab the page lands on, the files refused, the slate's rows, the summary line)."""
    html = _cockpit()
    picker = re.search(r'\$\("predFile"\)\.addEventListener\("click",.*?\n\}\);', html, re.S).group(0)
    text = [{n: d if isinstance(d, str) else json.dumps(d) for n, d in files.items()} for files in loads]
    press = """for(const files of loads){ tab=null; $("mirrorNote").textContent="";
      const chosen={value:"window_24h.json"}; if(way==="picker"){ $("predFile").on.click({target:chosen}); if(chosen.value!=="") throw new Error("the last choice stays"); }
      if(way==="picker") await $("predFile").on.change({target:{files:Object.entries(files).map(([name,t])=>({name,text:async()=>t}))}});
      else{ served=files; await loadLatestFromHost(); }
      drawModelCards(); out.push([$("modelCards").innerHTML,$("mirrorNote").textContent,$("nextSummary").textContent||"",tab,refusedFiles.slice(),rows.length,$("summary").textContent||""]); }"""
    got = page(tmp_path, f"""const loads={json.dumps(text)}, way={json.dumps(way)}, out=[]; let served={{}}; coverageDoc={json.dumps(cover)}; Date.now=()=>Date.parse("2027-01-16T14:30:00Z");
      for(const x of ["mirrorToken","mirrorRepo"]) $(x).value=""; globalThis.fetch=async url=>{{ const n=decodeURIComponent(url.split("/").pop()), list=Object.keys(served).map(name=>({{type:"file",name}}));
        return n==="latest"?{{ok:true,json:async()=>list}}:{{ok:served[n]!=="gone",text:async()=>served[n]}}; }};
      (async()=>{{ {press} say(out); }})();""", stubs="""let rows=[], shadowRows=[], fileParlays=null, refusedFiles=[], fileMetas=[], sampleNS=null, sportLabel="", tab=null, coverageName="", coverageNote="";
      function lsGet(k){ return k==="bd_mirror_token"?"t":null; } function lsSet(){} const MIRROR_TOKEN_KEY="bd_mirror_token", MIRROR_REPO_KEY="r", MIRROR_REPO_DEFAULT="o/r";
      function normalize(d){ return (d.predictions||d.fixtures||[]).map(p=>({fileDesk:p.desk,sport:d.sport})); } function normalizeShadow(){ return []; } function autoClaim(){ return null; }
      function renderLedgerExportsLine(){} function policy(){} function renderCard(){} function renderShadow(){} function renderToday(){} function todayFailed(){} function setTab(m){ tab=m; }
      function renderWindow(d){ d.fixtures.map(f=>f.market); $("nextSummary").textContent=d.fixtures.length+" games"; }
    """ + "\n".join(_fn(html, n) for n in ("ingestWindowText", "takeWindowCards", "takeCoverage", "loadDocs", "loadLatestFromHost")) + picker)
    return [[words.shown(x[0]), *x[1:]] for x in got]


@pytest.mark.parametrize("way", ["picker", "token"])
@pytest.mark.parametrize("mark", ["reversed", "mismatch"])
def test_a_hold_that_only_the_card_carries_is_seen_on_every_way_in(tmp_path, way, mark):
    """867 item 1(d): "THE TOKEN BUTTON AND THE PREDICTION-FILE PICKER HAND AN HOURLY CARD TO THE CARD's OWN READER, as the
    connector's buttons do, so that a hold which only the card carries is seen on every way in." Whatever its place among the files."""
    slate, held, clear = compared(9, 5), hourly(mark=mark), hourly()
    for files in ({"soccer_PL.json": slate, "window_24h.json": held}, {"window_24h.json": held, "soccer_PL.json": slate}):
        shown, note, line, tab, refused, n, _ = ways_in(tmp_path, way, files)[0]
        assert HELD in shown and "%" not in shown and "Recommendation:" not in shown
        assert (line, tab, refused, n) == ("1 games", True, [], 1)
        assert "refused" not in note and (way == "picker" or note.endswith(" · window card 1"))
    shown = ways_in(tmp_path, way, {"soccer_PL.json": slate, "window_24h.json": clear})[0][0]
    assert HELD not in shown and "61.2%" in shown
    # with the day's coverage among them, as the mirror's folder has it; and beside a file that cannot be read, which stops the slate
    shown, note, line, tab, *_ = ways_in(tmp_path, way, {"soccer_PL.json": slate, "window_24h.json": held, "coverage.json": {**COVER, "kind": "coverage_v1"}})[0]
    assert HELD in shown and "%" not in shown and (line, tab) == ("1 games", True) and (way == "picker" or " · window card 1" in note)
    shown, note, *_, summary = ways_in(tmp_path, way, {"soccer_PL.json": slate, "torn.json": "{torn", "window_24h.json": held})[0]
    assert HELD in shown and "%" not in shown and "torn.json" in summary and (way == "picker" or " · window card 1" in note)


@pytest.mark.parametrize("way", ["picker", "token"])
def test_what_a_file_said_outlives_the_next_load(tmp_path, way):
    """The page's own load, twice: the second brings the day's list alone, made before the word."""
    slate = {"soccer_PL.json": compared(9, 5)}
    for said, words_ in (({"window_24h.json": hourly(mark="reversed")}, HELD), ({"window_24h.json": hourly(status="postponed")}, OFF),
                         ({"closing_SOCCER.json": found_off("2027-01-16T13:10:00Z")}, OFF), (run_of(25, "reversed"), HELD)):
        for shown in (x[0] for x in ways_in(tmp_path, way, {**slate, **said}, slate)):
            assert words_ in shown and "%" not in shown


def test_the_folder_goes_with_each_file(tmp_path):
    """It says whose word a file's is: a laptop's comparison, made later, lifts nothing that the host's card said (865 item 2(a))."""
    host, slate = {"host/latest/soccer_PL.json": compared(9, 5), "host/latest/window_24h.json": hourly(mark="reversed")}, {"laptop/latest/soccer_PL.json": compared(14, 20)}
    assert all(HELD in x[0] and "%" not in x[0] for x in ways_in(tmp_path, "picker", host, slate))
    lap = {"host/latest/soccer_PL.json": compared(9, 5), "laptop/latest/window_24h.json": hourly(mark="reversed")}
    assert HELD not in ways_in(tmp_path, "picker", lap)[0][0]           # nor does a laptop's card hold the host's game: its ids are its own


@pytest.mark.parametrize("way", ["picker", "token"])
def test_a_card_loaded_by_itself_leaves_the_slate_and_opens_its_own_tab(tmp_path, way):
    slate = {"soccer_PL.json": compared(9, 5)}
    cover = {**COVER, "kind": "coverage_v1"}
    got = ways_in(tmp_path, way, slate, {"window_24h.json": hourly(mark="reversed")}, {"window_24h.json": hourly(), "coverage.json": cover})
    assert [x[3] for x in got] == [True, "next", "today"] and [x[5] for x in got] == [1, 1, 1]
    assert "61.2%" in got[0][0] and HELD in got[1][0]
    assert way == "picker" or all(x[1].count(" · window card 1") == 1 for x in got[1:])
    empty = ways_in(tmp_path, way, slate, {"window_24h.json": {**hourly(), "fixtures": []}})[1]      # a day with no game in it is a card too
    assert empty[2:6] == ["0 games", "next", [], 1] and "61.2%" in empty[0] and (way == "picker" or " · window card 1" in empty[1])


@pytest.mark.parametrize("way", ["picker", "token"])
def test_of_two_cards_in_one_load_the_newest_stands(tmp_path, way):
    """Two downloads of a day sort by their names: "window_24h (1).json" stands before "window_24h.json"."""
    new, old = hourly(mark="reversed"), hourly(TEN)
    new["fixtures"].append({**new["fixtures"][0], "match_id": 2, "home_team": "Corley"})
    for files in ({"window_24h (1).json": new, "window_24h.json": old}, {"window_24h (1).json": old, "window_24h.json": new}):
        shown, note, line, *_ = ways_in(tmp_path, way, {"soccer_PL.json": compared(9, 5), **files})[0]
        assert HELD in shown and line == "2 games" and (way == "picker" or " · window card 2" in note)


@pytest.mark.parametrize("way", ["picker", "token"])
def test_what_is_no_card_goes_where_it_went(tmp_path, way):
    """A file without the Desk's blocks is refused as before, whatever its name; and a card that was not read is not counted."""
    bare = {"sport": "nhl", "fixtures": [{"home_team": "a", "away_team": "b"}]}
    for name in ("soccer_PL.json", "window_24h.json"):                  # a file that is no JSON stops the load and is named, a card's too
        assert name in ways_in(tmp_path, way, {name: "{torn"})[0][-1]
    got = ways_in(tmp_path, way, {"window_24h.json": bare, "soccer_PL.json": compared(9, 5)}, {"soccer_PL.json": compared(9, 5), "window_24h.json": "gone"},
                  {"soccer_PL.json": compared(9, 5), "window_24h.json": {"window": {}, "fixtures": {}}})
    assert got[0][4] == [("host/latest/" if way == "token" else "") + "window_24h.json"] and "61.2%" in got[0][0]
    assert [x[2] for x in got] == ["", "", ""] and (way == "picker" or all(x[1].count(" · window card 0") == 1 for x in got))
    torn = {"window": {}, "fixtures": [None]}                           # the Next 24h tab could not draw it: it says so, and it is not counted
    got = ways_in(tmp_path, way, {"soccer_PL.json": compared(9, 5), "window_24h.json": torn})[0]
    assert got[2].startswith("Could not read window card") and "61.2%" in got[0] and (way == "picker" or " · window card 0" in got[1])
    got = ways_in(tmp_path, way, {"soccer_PL.json": compared(9, 5), "window_24h.json": torn, "z.json": compared(9, 5)})[0]
    assert got[3:] == [True, [], 2, ""]                                 # and it stops nothing that stands after it


def sitting(tmp_path, *steps, now="2027-01-16T15:45:00Z", cover=COVER):
    """One sitting's loads in their order: each step is ({name: comparisons file}, (hourly card, its name) or None, results or None).
    After each: (the cards' words, the last match day's)."""
    html = _cockpit()
    js = "".join(f"""keepModelCalledOff(); modelDocs=Object.entries({json.dumps(docs)}).map(([name,doc])=>({{name,doc}})); drawModelCards();
      {f'ingestWindowText({json.dumps(json.dumps(card[0]))},"{card[1]}"); drawModelCards();' if card else ''} {f'takeModelResults({json.dumps(done)},"host/latest/soccer_PL_results.json");' if done else ''}
      modelLast={{state:"done",found:[]}}; drawModelLast(); out.push([$("modelCards").innerHTML,$("modelLastDay").innerHTML]);\n""" for docs, card, done in steps)
    return [[words.shown(x) for x in y] for y in page(tmp_path, f"""const out=[]; coverageDoc={json.dumps(cover)}; Date.now=()=>Date.parse("{now}"); {js} say(out);""",
                                                      stubs="function renderWindow(){}\n" + _fn(html, "ingestWindowText"))]


DAY = {"host/latest/soccer_PL.json": desk([game(1, "Aldmere", "Brackwell", **GOOD), game(2, "Corley", "Dunmore", **GOOD)])}
NEXT = {"closing_SOCCER.json": desk([game(2, "Corley", "Dunmore", **GOOD)], AS_OF.replace(hour=14, minute=50), True)}       # another kick-off's run
SUNDAY = {"host/latest/soccer_PL.json": desk([game(3, "Eastry", "Fenwick", **GOOD, ko=KO + timedelta(days=1))], AS_OF + timedelta(days=1))}
PLAYED = results([result(1, "Aldmere", "Brackwell", GOOD["p"], (2, 1), date=KO.isoformat()),
                  result(2, "Corley", "Dunmore", GOOD["p"], (0, 1), date=KO.isoformat())], "2027-01-16")
WAS_HELD = "The forecast for this game was held before kick-off."


def run_of(minute, mark=None, ko=KO):
    """The run before Aldmere v Brackwell's kick-off, at 14:MM UTC."""
    return {"closing_SOCCER.json": desk([game(1, "Aldmere", "Brackwell", **GOOD, mark=mark, ko=ko)], AS_OF.replace(hour=14, minute=minute), True)}


def test_a_held_game_stays_held_when_the_file_that_said_it_is_replaced(tmp_path):
    """646 item 5(c): "A WITHHELD GAME shows no forecast from this or any earlier file". The mark came with the run before
    kick-off; the next kick-off's file takes that run's place, and the day's list, made before the mark, is still loaded."""
    steps = [({**DAY, **run_of(25, "reversed")}, None, None), ({**DAY, **NEXT}, None, None), ({**DAY, **NEXT}, None, PLAYED), (SUNDAY, None, PLAYED)]
    got = sitting(tmp_path, *steps)
    for shown, _ in got[:3]:
        assert HELD in shown and shown.count("Recommendation:") == 1
    for _, last in got[2:]:                                             # the next day's list names the game no longer
        assert last.count(WAS_HELD) == 1 and last.count("61.2%") == 1 and "counts 1 game whose forecast was held before kick-off" in last
    other = sitting(tmp_path, ({"laptop/latest/a.json": run_of(25, "reversed")["closing_SOCCER.json"]}, None, None), ({**DAY, **NEXT}, None, PLAYED))[1]
    assert HELD not in other[0] and WAS_HELD not in other[1]            # another machine's id is another game's


def test_a_file_without_comparisons_stops_no_other_files_word(tmp_path):
    """The files stand in the folder's order, and the first may be a list without a model, a shadow's or the laptop's."""
    marked = run_of(25, "reversed")
    for first in ({"sport": "nhl", "fixtures": []}, {"predictions": None}, None, {**compared(9, 5), "engine": "model_shadow"}):
        got = sitting(tmp_path, ({"host/latest/a.json": first or {}, **DAY, **marked}, None, None), ({**DAY, **NEXT}, None, None))
        assert HELD in got[1][0], first
    got = sitting(tmp_path, ({"laptop/latest/a.json": compared(9, 5), **DAY, **marked}, None, None), ({**DAY, **NEXT}, None, None))
    assert HELD in got[1][0]
    one = run_of(25, "reversed")["closing_SOCCER.json"]
    one["predictions"].insert(0, None)                                  # nor does a row that is none
    assert HELD in sitting(tmp_path, ({"closing_SOCCER.json": one}, None, None), ({**DAY, **NEXT}, None, None))[1][0]


@pytest.mark.parametrize("before", ["card", "run"])
def test_what_lifted_a_hold_is_kept_as_the_hold_is(tmp_path, before):
    """The run before kick-off read the sides again and priced the game. The next kick-off's file takes its place: the hold it
    lifted does not come back, on the card or on the last match day."""
    marked = (DAY, (hourly(TWO, mark="mismatch"), HOST), None) if before == "card" else ({**DAY, **run_of(6, "mismatch")}, None, None)
    got = sitting(tmp_path, marked, ({**DAY, **run_of(26)}, None, None), ({**DAY, **NEXT}, None, None), (SUNDAY, None, PLAYED))
    assert HELD in got[0][0] and [HELD in x[0] for x in got[1:]] == [False] * 3
    assert WAS_HELD not in got[3][1] and got[3][1].count("61.2%") == 2
    got = sitting(tmp_path, (DAY, (hourly(TWO, status="postponed"), HOST), None), ({**DAY, **run_of(26)}, None, None), ({**DAY, **NEXT}, None, None))
    assert OFF in got[0][0] and OFF not in got[1][0] and OFF not in got[2][0]


def test_the_last_match_day_goes_by_the_newest_word_on_the_mark(tmp_path):
    held, clear = (hourly(TWO, mark="reversed"), HOST), (hourly("2027-01-16T14:35:00Z"), HOST)
    assert WAS_HELD in sitting(tmp_path, (DAY, held, None), (SUNDAY, None, PLAYED))[1][1]
    assert WAS_HELD not in sitting(tmp_path, (DAY, held, None), (DAY, clear, None), (SUNDAY, None, PLAYED))[2][1]
    listed = {**COVER, "now": "2027-01-16T14:40:00Z", "competitions": [{"code": "PL", "status": "LIVE", "void": [[1, "POSTPONED"]]}]}
    assert WAS_HELD in sitting(tmp_path, (DAY, held, None), (SUNDAY, None, PLAYED), cover=listed)[1][1]       # a word on its status is none on the mark
    got = sitting(tmp_path, (DAY, (hourly("2027-01-16T14:39:00Z", mark="reversed", status="postponed"), HOST), None), (DAY, None, PLAYED), cover=listed)
    assert OFF in got[0][0] and WAS_HELD in got[1][1]                   # with the slate still loaded too
    listed_so = {"host/latest/soccer_PL.json": desk([game(1, "Aldmere", "Brackwell", **GOOD, mark="reversed"), game(2, "Corley", "Dunmore", **GOOD)])}
    last_day = sitting(tmp_path, (listed_so, None, None), (SUNDAY, None, PLAYED))[1][1]
    assert last_day.count(WAS_HELD) == 1 and last_day.count("61.2%") == 1       # the mark of a day's list alone
    moved = KO + timedelta(hours=2, minutes=30)                         # cleared, at the start it was then played at
    there = results([result(1, "Aldmere", "Brackwell", GOOD["p"], (2, 1), date=moved.isoformat())], "2027-01-16")
    late = (hourly(TWO, start=moved.isoformat()), HOST)
    got = sitting(tmp_path, (DAY, (hourly(TEN, mark="mismatch"), HOST), None), (DAY, late, None), (DAY, None, there), (SUNDAY, None, there), now="2027-01-16T21:00:00Z")
    assert [WAS_HELD in x[1] for x in got] == [False] * 4 and "61.2%" in got[2][1] and "61.2%" in got[3][1]
    # the result is the held game by its id, though it was played at another start; or by its teams and start, though the id is another
    for mid, start in ((1, KO + timedelta(hours=3)), (71, KO)):
        done = results([result(mid, "Aldmere", "Brackwell", GOOD["p"], (2, 1), date=start.isoformat())], "2027-01-16")
        assert WAS_HELD in sitting(tmp_path, (DAY, held, None), (SUNDAY, None, done))[1][1]
    done = results([result(71, "Aldmere", "Brackwell", GOOD["p"], (2, 1), date=(KO + timedelta(hours=3)).isoformat())], "2027-01-16")
    assert WAS_HELD not in sitting(tmp_path, (DAY, held, None), (SUNDAY, None, done))[1][1]
    elsewhere = (hourly(TWO, mark="reversed", home="Garston", away="Hexby"), HOST)
    assert WAS_HELD not in sitting(tmp_path, (DAY, elsewhere, None), (SUNDAY, None, PLAYED))[1][1]


def test_each_files_word_goes_by_its_own_time(tmp_path):
    """A comparison is of its Desk's own time, not of the write; a card with no time says nothing, whenever it is read; and a
    shadow's file is no word on the live model's game."""
    timed = desk([game(1, "Aldmere", "Brackwell", **GOOD)], AS_OF.replace(hour=14, minute=0), exported_at="2027-01-16T14:10:00Z")
    shadow = desk([game(1, "Aldmere", "Brackwell", **GOOD)], AS_OF.replace(hour=14, minute=20), engine="model_shadow")
    card = (hourly(TWO, mark="reversed"), HOST)
    for docs in ({"host/latest/a.json": timed}, {**DAY, "host/latest/b.json": shadow}):
        assert HELD in sitting(tmp_path, (docs, card, None))[0][0]
    got = sitting(tmp_path, ({}, (hourly(None, mark="reversed"), HOST), None), (DAY, None, None))
    assert HELD not in got[1][0] and "61.2%" in got[1][0]


@pytest.mark.parametrize("mark,held", [("a kind not known yet", True), ("", False), (None, False), (True, False), (1, False), (["reversed"], False)])
def test_what_counts_as_a_mark(tmp_path, mark, held):
    """A written reason, whichever it is: in a comparison and in the hourly card alike. A shadow's file marks nothing."""
    slate, card = compared(9, 5), hourly()
    slate["predictions"][0]["prediction_withheld"] = card["fixtures"][0]["prediction_withheld"] = mark
    assert (HELD in sitting(tmp_path, ({"host/latest/a.json": slate}, None, None))[0][0]) == held
    assert (HELD in after(tmp_path, (card, HOST))) == held
    shadow = {"host/latest/b.json": {**compared(14, 20, mark="reversed"), "engine": "model_shadow"}}
    assert all("61.2%" in x[0] for x in sitting(tmp_path, ({**DAY, **shadow}, None, None), (DAY, None, None)))


@pytest.mark.parametrize("minutes,lifted", [(15, True), (60, True), (61, False)])
def test_a_start_moved_by_an_hour_or_less_is_the_same_start(tmp_path, minutes, lifted):
    """The listing that clears a mark writes the start as served in the same read, so the two come together."""
    moved = (KO + timedelta(minutes=minutes)).isoformat()
    out = after(tmp_path, (hourly(TEN, mark="mismatch"), HOST), (hourly(TWO, start=moved), HOST))
    assert (HELD not in out and "61.2%" in out) if lifted else (HELD in out and "%" not in out)
    late = KO + timedelta(minutes=minutes)                              # a comparison lifts it at whatever start, loaded or replaced since
    got = sitting(tmp_path, (DAY, (hourly(TEN, mark="mismatch"), HOST), None), ({**DAY, **run_of(26, ko=late)}, None, None), ({**DAY, **NEXT}, None, None))
    assert HELD in got[0][0] and HELD not in got[1][0] and HELD not in got[2][0]


def test_a_kick_off_passes_with_the_view_open(tmp_path):
    doc = desk([game(1, "Aldmere", "Brackwell", **GOOD)], AS_OF.replace(hour=14, minute=25), True)
    got = page(tmp_path, f"""modelDocs=[{{name:"f",doc:{json.dumps(doc)}}}]; coverageDoc={json.dumps(COVER)}; const box=$("modelCards"), out=[ticks.length];
      Date.now=()=>Date.parse("2027-01-16T14:59:00Z"); renderModelView(); renderModelView(); out.push(ticks.length,box.innerHTML);
      Date.now=()=>Date.parse("2027-01-16T15:01:00Z"); $("modelView").hidden=true; ticks[0](); out.push(box.innerHTML);
      $("modelView").hidden=false; ticks[0](); out.push(box.innerHTML); say(out);""")
    assert got[:2] == [0, 1] and "Kicked off at" not in got[2] + got[3] and "Kicked off at 10:00 AM ET" in got[4]


def test_a_run_for_the_old_date_does_not_stand_over_the_new_dates_comparison(tmp_path):
    """A game moved to another day: the page's own rule for a re-dated game (redatedLabel) says which run is of it."""
    old = desk([game(1, "Aldmere", "Brackwell", **GOOD, ko=datetime(2027, 1, 11, 20))],
               datetime(2027, 1, 11, 19, 25, tzinfo=timezone.utc), True)
    new = desk([game(1, "Aldmere", "Brackwell", p=(.40, .31, .29), fair=(.4, .3, .3))])
    for docs in ([old, new], [new, old]):
        card = cards(tmp_path, docs)[0]["Aldmere"]
        assert "at 40.0%" in card and "61.2%" not in card
    after = desk([game(1, "Aldmere", "Brackwell", p=(.40, .31, .29), fair=(.4, .3, .3))], AS_OF.replace(hour=15, minute=1))
    card = cards(tmp_path, [old, after], now="2027-01-16T15:05:00Z")[0]["Aldmere"]     # nor does it say that the new one kicked off
    assert "Its start time, 10:00 AM ET, has passed" in card and "icked off" not in card
    late = desk([game(1, "Aldmere", "Brackwell", **GOOD, ko=KO + timedelta(minutes=30))], AS_OF.replace(hour=8), True)
    assert "61.2%" in cards(tmp_path, [late, new])[0]["Aldmere"]      # half an hour's drift is the same start


@pytest.mark.parametrize("minutes", [15, 60])
def test_a_run_for_a_start_that_has_moved_since_claims_no_kick_off_at_the_new_one(tmp_path, minutes):
    """852 item 1(b): the run before kick-off "names what was called off at its start", so only at its own."""
    run = desk([game(1, "Aldmere", "Brackwell", **GOOD)], AS_OF.replace(hour=14, minute=25), True)
    moved = desk([game(1, "Aldmere", "Brackwell", **GOOD, ko=KO + timedelta(minutes=minutes))], AS_OF.replace(hour=14, minute=45))
    card = cards(tmp_path, [run, moved], now="2027-01-16T16:05:00Z")[0]["Aldmere"]
    assert f"Its start time, {'10:15' if minutes == 15 else '11:00'} AM ET, has passed" in card and "icked off" not in card and "61.2%" in card


def test_a_day_is_read_by_its_parts_and_never_by_how_a_browser_writes_a_date(tmp_path):
    """Two browser versions of 2022 and 2023 wrote en-CA's date month first; every card would have gone."""
    got = page(tmp_path, """Object.defineProperty(Intl.DateTimeFormat.prototype,"format",{get(){ throw new Error("a locale's own order"); }});
      say([Date.parse("2027-01-16T04:59:00Z"),Date.parse("2027-01-16T05:00:00Z"),Date.parse("2027-07-05T03:59:00Z")].map(mvEastern));""")
    assert got == ["2027-01-15", "2027-01-16", "2027-07-04"]


HELD = "The forecast for this game is held: our data provider's listing and our own records do not agree on its teams."


@pytest.mark.parametrize("mark", ["reversed", "mismatch"])
def test_a_held_game_shows_that_sentence_and_no_figure(tmp_path, mark):
    day = desk([game(1, "Aldmere", "Brackwell", **GOOD)])
    held = game(1, "Aldmere", "Brackwell", **GOOD, mark=mark)
    run = desk([held], AS_OF.replace(hour=14, minute=21), True)
    slate = desk([held], AS_OF.replace(hour=14, minute=21))
    for docs in ([run], [slate], [day, run], [run, day], [day, slate],
                 [desk([game(1, "Aldmere", "Brackwell", **GOOD)], AS_OF, True), slate]):   # a later mark holds an earlier run's row
        card = cards(tmp_path, docs)[0]["Aldmere"]
        assert card.endswith(HELD) and "%" not in card and "Recommendation" not in card and "ookmaker" not in card, card
    # and a later forecast without the mark releases it
    freed = desk([game(1, "Aldmere", "Brackwell", **GOOD)], AS_OF.replace(hour=14, minute=40))
    assert "61.2%" in cards(tmp_path, [slate, freed])[0]["Aldmere"]


# ----------------------------------------------------------------------- (3), (4), (15): the comparison and its ages

@pytest.mark.parametrize("stamp,text", [
    (AS_OF - timedelta(minutes=97, seconds=33), "up to 97 min old at comparison."),
    (AS_OF - timedelta(seconds=20), "up to less than a minute old at comparison."),
    (AS_OF - timedelta(hours=24), "up to 24 h old at comparison."),
    (AS_OF - timedelta(hours=24, seconds=1), "Old: the oldest was updated 1 day before the comparison."),
    (AS_OF - timedelta(days=3, hours=23), "Old: the oldest was updated 3 days before the comparison."),
    (AS_OF + timedelta(minutes=1), "update time unknown."), (None, "update time unknown.")])
def test_the_bookmakers_age_is_theirs_and_said_once(tmp_path, stamp, text):
    stamp = stamp.strftime("%Y-%m-%dT%H:%M:%SZ") if stamp else None
    found, _, raw = cards(tmp_path, [desk([game(1, "Aldmere", "Brackwell", **GOOD, stamp=stamp)])])
    assert f"Bookmakers: the average of 6, their margin removed; {text} Kalshi" in found["Aldmere"], found
    assert raw.count("mv-old") == (1 if text.startswith("Old") else 0) and "4:00 AM" not in found["Aldmere"]


def test_the_difference_is_the_files_and_a_missing_figure_is_a_dash(tmp_path):
    row = game(1, "Aldmere", "Brackwell", **GOOD)
    row["market"]["selections"]["HOME"]["edge_pp"] = 7.77        # not what a subtraction would give
    row["market"]["selections"]["DRAW"]["edge_pp"] = None
    row["market"]["selections"]["AWAY"]["edge_pp"] = -0.04
    card = one(tmp_path, row)
    assert "Kalshi 55.5% +7.8 The draw" in card and "Kalshi 25.0% – A win for Brackwell" in card
    assert "Kalshi 19.5% 0.0 Bookmakers:" in card
    row = game(1, "Aldmere", "Brackwell", **GOOD)
    row["market"]["kalshi"] = {"prob": None, "normalized": False, "raw_yes_prob": {"HOME": .5}, "captured_at": "2027-01-16T09:03:07"}
    card = one(tmp_path, row)
    assert "Kalshi: not every outcome had a price, so none is shown." in card and card.count("Kalshi –") == 3
    bare = one(tmp_path, game(1, "Aldmere", "Brackwell", p=GOOD["p"], fair=None, kalshi=False))
    assert "Bookmakers: no prices held. Kalshi: no prices held." in bare and bare.count("Bookmakers –") == 3
    row = game(1, "Aldmere", "Brackwell", **GOOD)
    row["market"]["kalshi"]["normalized"] = False                # prices that were not scaled are not called scaled
    assert "Kalshi: not every outcome had a price, so none is shown." in one(tmp_path, row)
    assert "Bookmakers: one bookmaker, its margin removed;" in one(tmp_path, game(1, "Aldmere", "Brackwell", **GOOD, books=1))
    row = game(1, "Aldmere", "Brackwell", **GOOD)
    row["market"] = None                                         # a row the export wrote with no market block at all
    assert "Bookmakers: no prices held." in one(tmp_path, row)


def test_kalshis_price_is_a_time_and_never_an_age(tmp_path):
    card = one(tmp_path, game(1, "Aldmere", "Brackwell", **GOOD))
    assert "Kalshi: its prices scaled to add up to 100%; the newest was read Sat, Jan 16, 4:03 AM ET." in card
    row = game(1, "Aldmere", "Brackwell", **GOOD)
    row["market"]["kalshi"]["captured_at"] = "2027-01-14T09:03:07"      # a day of its own is never left out
    assert "the newest was read Thu, Jan 14, 4:03 AM ET." in one(tmp_path, row)
    row["market"]["kalshi"] = kalshi_legs.status_block(["KXEPLGAME-27JAN16AAABBB", "KXEPLGAME-27JAN23AAABBB"])
    card = one(tmp_path, row)
    assert "Kalshi: the prices we read may not all be for this game, so none is shown." in card and card.count("Kalshi –") == 3


# ------------------------------------------------------------------------------- (6), (7), (8), (28): the expanders

def test_what_the_model_used_and_how_current_it_was(tmp_path):
    found, _, raw = cards(tmp_path, [desk([game(1, "Aldmere", "Brackwell", **GOOD)])])
    card = found["Aldmere"]
    for text in ("What the model used Team ratings: Aldmere 1,612, Brackwell 1,549. A higher number is a stronger team.",
                 "Scoring, compared with the league's usual level, not goals a game: Aldmere 1.18, Brackwell 0.96. A higher number means more goals scored.",
                 "Conceding, compared with the league's usual level, not goals a game: Aldmere 0.91, Brackwell 1.04. A lower number means fewer goals let in.",
                 "Names on the injury list when the forecast was made: Aldmere 3, Brackwell 2.",
                 "It expected these goals: Aldmere 1.74, Brackwell 0.96.",
                 "Its single most likely score was 2–1. That is one score among many, so it can differ from the most likely outcome.",
                 "What it did not use Confirmed line-ups. Bookmakers' prices and Kalshi's prices.",
                 "How the outlook changed The earlier comparisons of this game have not been looked for. Find them",
                 "Forecast made Sat, Jan 16, 4:04 AM ET.", 
                 "Injury lists, last read: Aldmere Sat, Jan 16, 4:01 AM ET, Brackwell Sat, Jan 16, 4:01 AM ET.",
                 "Bookmakers' prices, the oldest of them last updated: Sat, Jan 16, 2:27 AM ET.",
                 "Kalshi's prices, the newest of them read: Sat, Jan 16, 4:03 AM ET.",
                 "League games played this season when the forecast was made, all teams together: 208. Forecast and",
                 "Forecast and prices compared: Sat, Jan 16, 4:05 AM ET."):
        assert text in card, text
    assert "last five" not in card and raw.count("<details") == 2 and not re.search(r"<details[^>]*\bopen\b", raw)
    for kind in ("projected", "confirmed"):
        card = one(tmp_path, game(1, "Aldmere", "Brackwell", **GOOD, lineup=kind))
        assert f"Line-ups: {kind}." in card and "Confirmed line-ups." not in card
    row = game(1, "Aldmere", "Brackwell", **GOOD, rating=("model", "default"))
    row["input_quality"].update(strengths_source={"home": "promoted_default", "away": "matches"}, strengths_backfilled=True)
    card = one(tmp_path, row)
    assert "Team ratings: Aldmere 1,612, Brackwell 1,549 (a starting estimate)." in card
    assert "goals a game: Aldmere 1.18 (an assumed figure for a team new to the league), Brackwell 0.96." in card
    assert "goals a game: Aldmere 0.91 (an assumed figure for a team new to the league), Brackwell 1.04." in card
    assert "all teams together: 208. Earlier seasons were added to them." in card
    row = game(1, "Aldmere", "Brackwell", **GOOD)
    row["prediction"]["factor_breakdown"] = {}
    row["input_quality"] = {}
    row["prediction"]["computed_at"] = None
    card = one(tmp_path, row)
    assert "last read: Aldmere time not recorded, Brackwell time not recorded." in card
    assert "Team ratings: Aldmere not in the file, Brackwell not in the file." in card and "Forecast made time not recorded." in card


def test_each_teams_report_has_its_own_time(tmp_path):
    row = game(1, "Aldmere", "Brackwell", **GOOD)
    row["input_quality"]["injuries"]["home"]["synced_at"] = "2027-01-13T09:00:00"
    card = one(tmp_path, row)
    assert "last read: Aldmere Wed, Jan 13, 4:00 AM ET, Brackwell Sat, Jan 16, 4:01 AM ET." in card


def test_the_counts_of_players_out_are_each_from_their_own_field(tmp_path):
    """(6): "Each from its own field; neither is worked out from the other." """
    row = game(1, "Aldmere", "Brackwell", **PASS8, injuries=(4, 0))
    row["prediction"]["factor_breakdown"].update(home_injuries_count=9, away_injuries_count=8)
    card = one(tmp_path, row)
    assert "Aldmere had 4 names on the injury list and Brackwell had none;" in card
    assert "Names on the injury list when the forecast was made: Aldmere 9, Brackwell 8." in card


# ------------------------------------------------------------------------------ (10), (11), (12): the last match day

@pytest.mark.parametrize("vs,lead,figures", [
    ("books", "The model estimated that day's outcomes better than the bookmakers' last prices before kick-off.",
     "Log-loss over 2 games: the model 0.9591, the bookmakers' last prices before kick-off 0.9685. Lower is better."),
    ("worse", "The bookmakers' last prices before kick-off estimated that day's outcomes better than the model.", "0.9700"),
    ("even", "The model and the bookmakers' last prices before kick-off estimated that day's outcomes equally well.", "0.9685"),
    ("mixed", "The model estimated that day's outcomes better than the last prices before kick-off.",
     "The last prices are bookmakers' for 2 games, Kalshi's for 1."),
    ("none", "We held no full set of bookmakers' prices from before kick-off for these games, so there is nothing to compare the model with.", "")])
def test_the_last_match_day_leads_with_which_was_better(tmp_path, vs, lead, figures):
    text = words.shown(last(tmp_path, [results(vs=vs)]))
    assert text.startswith("Last match day: Saturday, January 9 Premier League " + lead), text
    assert figures in text and not words.offences(text), words.offences(text)
    note = "These are the last prices we held before kick-off, not the prices shown beside each forecast."
    assert text.count(note) == (1 if vs == "none" else 2)                # the day's figures and the record's
    left = "We held no full set of bookmakers' prices from before kick-off for 1 of the 3 games, so it is not in these figures."
    assert (left in text) == (vs in ("books", "worse", "even"))
    assert "log_loss" not in text and "0.1234" not in text and "0.7777" not in text


def test_each_game_of_the_day_shows_its_score_and_the_chances(tmp_path):
    raw = last(tmp_path, [results()])
    text = words.shown(raw)
    assert "Aldmere 2–1 Brackwell The model 53.1% ✓ 25.6% 21.3% Bookmakers 49.7% ✓ 26.9% 23.4%" in text, text
    assert text.count("✓ marks what happened. A game that has not been graded is not in this list.") == 1
    assert "Corley 1–1 Dunmore The model 41.0% 28.9% ✓ 30.1% We held no full set of bookmakers' prices from before kick-off." in text
    assert "Eastry 0–2 Fenwick The model 44.7% 27.6% 27.7% ✓ Bookmakers 44.0% 27.0% 29.0% ✓" in text
    kal = results([result(1, "Aldmere", "Brackwell", (.5, .3, .2), (1, 0), (.5, .3, .2), ref="kalshi_only"),
                   {**result(2, "Corley", "Dunmore", (.5, .3, .2), (1, 0), (.5, .3, .2)), "redated": {"why": "x"}}])
    text = words.shown(last(tmp_path, [kal]))
    assert "Kalshi 50.0% ✓" in text and "Corley" not in text              # a void row is no game of the day


def test_the_record_is_the_tallys_own_window_and_nothing_is_said_without_it(tmp_path):
    raw = last(tmp_path, [results()])
    assert re.search(r"<details class=\"mv-more\" data-k=\"PL record\"><summary>The record over the last 30 days</summary>", raw)
    text = words.shown(raw)
    assert "The bookmakers' last prices before kick-off estimated the outcomes better than the model. Log-loss over 41 games: " \
           "the model 1.0123, the bookmakers' last prices before kick-off 0.9987." in text
    assert "The record was not loaded." in words.shown(last(tmp_path, [results()], tally=None))
    empty = copy.deepcopy(TALLY)
    empty["sections"][1]["figures"] = {}
    assert "The record loaded holds no game to compare." in words.shown(last(tmp_path, [results()], tally=empty))


def test_a_game_held_before_kick_off_shows_its_score_and_no_chance(tmp_path):
    held = desk([game(1, "Aldmere", "Brackwell", **GOOD, mark="reversed", ko=datetime(2027, 1, 9, 15))],
                datetime(2027, 1, 9, 14, 20, tzinfo=timezone.utc), True)
    text = words.shown(last(tmp_path, [results()], docs=[held]))
    assert "Aldmere 2–1 Brackwell The forecast for this game was held before kick-off. Corley" in text
    assert "53.1%" not in text and "49.7%" not in text and "That day's record counts 1 game whose forecast was held" in text


def test_the_last_match_day_is_of_a_live_model_only(tmp_path):
    shadow = {"date": "2027-01-16", "competitions": [{"code": "PL", "status": "SHADOW"}]}
    absent = {"date": "2027-01-16", "competitions": []}
    assert "Log-loss" not in last(tmp_path, [results()], cover=shadow)
    assert "Log-loss" not in last(tmp_path, [results()], cover=absent)
    assert "Log-loss" in last(tmp_path, [results()], cover=absent, lists={"2027-01-09": COVER})
    assert "Log-loss" not in last(tmp_path, [results()], cover=shadow, lists={"2027-01-09": COVER})
    assert "Log-loss" not in last(tmp_path, [results()], cover=None)


@pytest.mark.parametrize("state,text", [
    ("idle", "The last match day has not been looked for yet. Find the last match day"), ("reading", "Looking for the last match day…"),
    ("none", "No match day with a result was found in the last two weeks of files."),
    ("failed", "The last match day could not be read, so nothing is said of it. Find the last match day"),
    ("offline", "The files are read through your GitHub connector, which is not connected in this view, so the last match "
                "day was not looked for. Find the last match day"),
    ("done", "The last match day found is not of a model the list loaded names as live, so it is not shown. Find the last match day"),
    ("nolive", "The list loaded names no live model, so no last match day is shown."),
    ("unlisted", "A match day was found, but no list says the model was live that day, so it is not shown.")])
def test_each_state_of_the_search_says_itself(tmp_path, state, text):
    assert words.shown(last(tmp_path, [], state=state)) == text
    assert not words.offences(text)


@pytest.mark.parametrize("state", ["idle", "failed", "offline", "done", "none", "reading"])
def test_a_day_that_is_shown_as_the_last_is_not_followed_by_words_against_it(tmp_path, state):
    text = words.shown(last(tmp_path, [results()], state=state))
    assert text.startswith("Last match day: Saturday, January 9")
    end = {"done": "", "none": "", "reading": "Checking for a later match day…",
           "failed": "We could not check for a later match day. Find the last match day"}.get(
        state, "We have not checked for a later match day. Find the last match day")
    assert "nothing is said of it" not in text and text.rsplit("shown beside each forecast.", 1)[1].strip() == end


def test_a_newer_load_takes_the_last_from_the_older_loads_file(tmp_path):
    """The page stays open over two loads: the second load's file, though empty, is the newest one's."""
    empty = results([], "2027-01-13", vs="none")
    for state in ("failed", "reading"):
        text = words.shown(last(tmp_path, [results(), empty], state=state))
        assert text.startswith("A match day in the files loaded: Saturday, January 9"), text


def test_any_newer_load_takes_the_last_from_the_older_loads_file(tmp_path):
    """A dated folder's or the laptop's load brings no newest file of its own, so nothing is called the last after it.
    The page's own ghApplyLoad is run, whatever files the load holds."""
    html = _cockpit()
    stubs = """let ghPartial=null; const GH_REPO="r"; function ghNoteSet(){} function ghKind(n){ return /_results_/.test(n)?"results":"desk"; }
      function ingestWindowText(){ return false; } async function loadDocs(){ return {coverage:1,refused:[]}; }
      async function ingestResultsDocs(fs){ for(const f of fs) takeModelResults(JSON.parse(f.text),f.name); }
      """ + _fn(html, "ghApplyLoad")
    got = page(tmp_path, f"""const day={json.dumps(results())}, none={json.dumps(results([], "2027-01-13", vs="none"))};
      const file=(name,doc)=>({{name,text:JSON.stringify(doc)}}), load=fs=>ghApplyLoad(fs[0].name,fs,fs.length,0,[],false,0), out=[];
      const flags=()=>modelResults.map(x=>x.day+" "+x.latest).sort().join(", ");
      (async()=>{{ await load([file("host/latest/soccer_PL_results_2027-01-09.json",day)]); out.push(flags());
        await load([file("host/2027-01-14/coverage_2027-01-14.json",{{}})]); out.push(flags());
        await load([file("host/latest/soccer_PL_results_2027-01-09.json",day)]); out.push(flags());
        await load([file("host/2027-01-14/soccer_PL_results_2027-01-13.json",none)]); out.push(flags()); say(out); }})();""", stubs=stubs)
    assert got == ["2027-01-09 true", "2027-01-09 false", "2027-01-09 true", "2027-01-09 false, 2027-01-13 false"]


def test_a_results_file_among_the_forecast_files_is_read_as_results(tmp_path):
    """The token's path hands every file to loadDocs, which asks the view first and keeps no file of played games."""
    got = page(tmp_path, f"""const day={json.dumps(results())}, tally={json.dumps(TALLY)}, slate={json.dumps(desk([game(1, "A", "B", **GOOD)]))};
      say([takeModelResults(slate,"host/latest/a"),takeModelResults(day,"laptop/latest/b"),modelResults.length,takeModelResults(day,"host/latest/c"),
        takeModelResults(tally,"host/latest/d"),modelResults.length,!!modelTally,takeModelResults(null,"x")]);""")
    assert got == [False, True, 0, True, True, 1, True, False]
    assert "if(!takeModelResults(doc,f.name)) modelDocs.push({name:f.name,doc});" in _fn(_cockpit(), "loadDocs")

def test_a_file_that_is_not_known_to_be_the_newest_is_not_called_the_last(tmp_path):
    older = last(tmp_path, [results()], state="failed", name="soccer_PL_results_2027-01-09.json")
    assert words.shown(older).startswith("A match day in the files loaded: Saturday, January 9")
    two = last(tmp_path, [results(), results(day="2027-01-12")])
    assert words.shown(two).startswith("Last match day: Tuesday, January 12") and two.count("mv-last") == 1


def test_which_files_are_kept(tmp_path):
    """One day's file, the newest writing of it; the newest tally; no file of the laptop's; no window but one day's."""
    new, old = results(), results(vs="worse", exported_at="2027-01-10T08:00:00Z")
    late, soon = TALLY, {**TALLY, "days": 7, "exported_at": "2027-01-15T09:00:00Z"}
    wide = results(day="2027-01-12", end_date="2027-01-19T08:00:00")
    got = page(tmp_path, f"""const kept=()=>[modelResults.map(x=>[x.day,x.doc.record.vs_close.model_log_loss]),modelTally&&modelTally.days], out=[];
      for(const batch of {json.dumps([[new, old, late, soon], [old, new, soon, late], [wide], [{**new, "record": None}, None, 3]])}){{
        modelResults=[]; modelTally=null; for(const d of batch) takeModelResults(d,"soccer.json"); out.push(kept()); }}
      modelResults=[]; modelTally=null; for(const d of {json.dumps([new, late])}) takeModelResults(d,"laptop/latest/soccer.json"); out.push(kept()); say(out);""")
    assert got == [[[["2027-01-09", .95914]], 30], [[["2027-01-09", .95914]], 30], [[], None], [[], None], [[], None]]


# ------------------------------------------------------------------------------------ (10): the reader of its own

def find(tmp_path, tree, cover=COVER, ready=True, fail=None):
    stubs = f"""const TREE={json.dumps(tree)}, asked=[]; let FAIL={json.dumps(fail)};
      async function ghReady(say){{ return {json.dumps(ready)}; }}
      async function ghCall(p){{ asked.push(p); if(p===FAIL) throw new Error("boom"); if(!(p in TREE)) throw new Error("404 "+p); return JSON.stringify(TREE[p]); }}
      {_fn(_cockpit(), "ghEntries")}"""
    return page(tmp_path, f"""coverageDoc={json.dumps(cover)}; ghLoadSeq=3;
      modelFindLast().then(()=>say({{asked,last:{{state:modelLast.state,seq:modelLast.seq,found:modelLast.found}},html:$("modelLastDay").innerHTML,days:modelResults.map(x=>x.day)}}));""", stubs=stubs)


def tree(**folders):
    """A mirror: {folder date: {file: document}} and `latest`."""
    out = {"host": [{"name": n, "path": f"host/{n}", "type": "dir"} for n in ["latest", *folders]] + [{"name": "x.md", "type": "file"}]}
    for f, files in folders.items():
        out[f"host/{f}"] = [{"name": n, "path": f"host/{f}/{n}", "type": "file"} for n in files]
        out.update({f"host/{f}/{n}": d for n, d in files.items()})
    return out


R = "soccer_PL_results_{}.json".format


def test_the_reader_finds_the_newest_day_that_holds_a_game(tmp_path):
    none = lambda d: results([], d, vs="none")  # noqa: E731
    t = tree(**{"2027-01-14": {R("2027-01-13"): none("2027-01-13"), R("2027-01-09"): results()},
                "2027-01-16": {R("2027-01-15"): none("2027-01-15"), "mlb_results_2027-01-15.json": {}, "closing_SOCCER.json": {}},
                "2027-01-15": {R("2027-01-15"): none("2027-01-15"), R("2027-01-14"): none("2027-01-14")},
                "2027-01-10": {R("2027-01-09"): results(), R("2027-01-02"): results(day="2027-01-02")}})
    got = find(tmp_path, t)
    assert got["last"] == {"state": "done", "seq": 3, "found": ["PL|2027-01-09"]}
    assert words.shown(got["html"]).startswith("Last match day: Saturday, January 9 Premier League The model estimated")
    # newest folder first, a name already read empty is not read again, and it stops at the first day with a game
    assert got["asked"] == ["host", "host/2027-01-16", f"host/2027-01-16/{R('2027-01-15')}", "host/2027-01-15",
                            f"host/2027-01-15/{R('2027-01-14')}", "host/2027-01-14", f"host/2027-01-14/{R('2027-01-13')}",
                            f"host/2027-01-14/{R('2027-01-09')}"]


@pytest.mark.parametrize("fail", ["host", "host/2027-01-16", "host/2027-01-16/" + R("2027-01-15")])
def test_a_read_that_fails_is_never_an_older_day_called_the_last(tmp_path, fail):
    t = tree(**{"2027-01-16": {R("2027-01-15"): results(day="2027-01-15")}, "2027-01-10": {R("2027-01-09"): results()}})
    got = find(tmp_path, t, fail=fail)
    assert got["last"]["state"] == "failed" and got["days"] == []
    text = words.shown(got["html"])
    assert text == "The last match day could not be read, so nothing is said of it. Find the last match day"
    wrong = copy.deepcopy(t)
    wrong["host/2027-01-16/" + R("2027-01-15")] = results()          # a file of another day under that name
    assert find(tmp_path, wrong)["last"]["state"] == "failed"


def test_the_other_ends_of_the_search(tmp_path):
    t = tree(**{"2027-01-10": {R("2027-01-09"): results()}, "2027-01-09": {"coverage_2027-01-09.json": COVER}})
    assert find(tmp_path, t, ready=False)["asked"] == []
    assert find(tmp_path, t, ready=False)["last"]["state"] == "offline"
    assert find(tmp_path, tree(**{"2027-01-10": {}}))["last"]["state"] == "none"
    shadow = find(tmp_path, t, cover={"date": "2027-01-16", "competitions": [{"code": "PL", "status": "SHADOW"}]})
    assert shadow["asked"] == [] and shadow["last"]["state"] == "nolive"
    # a day whose list does not name the league: the match day's own list decides
    off = {"date": "2027-01-16", "competitions": [{"code": "NFL", "status": "MARKET-ONLY"}]}
    got = find(tmp_path, t, cover=off)
    assert got["last"]["state"] == "done" and "host/2027-01-09/coverage_2027-01-09.json" in got["asked"]
    del t["host/2027-01-09/coverage_2027-01-09.json"]
    t["host/2027-01-09"] = []
    assert find(tmp_path, t, cover=off)["last"]["state"] == "unlisted"


def test_the_reader_runs_by_itself_only_where_the_connector_is_in_use(tmp_path):
    stubs = "let ran=0; async function ghReady(){ ran++; return false; }"
    got = page(tmp_path, """renderModelView(); const first=ran; ghServerName="s"; renderModelView(); renderModelView();
      setTimeout(()=>{ renderModelView(); const same=ran; ghLoadSeq=1; renderModelView(); const next=ran;
        setTimeout(()=>{ coverageDoc={competitions:[]}; renderModelView(); say([first,same,next,ran]); },20); },20);""", stubs=stubs)
    assert got == [0, 1, 2, 3]                                           # never before a load; once for each load, and each list


def test_a_newer_search_ends_an_older_ones_say(tmp_path):
    """A load that lands while a search reads starts a search of its own; the older one writes no state after it."""
    t = tree(**{"2027-01-10": {R("2027-01-09"): results()}})
    stubs = f"""const TREE={json.dumps(t)}; let gate=null, n=0; async function ghReady(){{ return true; }}
      async function ghCall(p){{ if(p==="host"&&++n===1) await new Promise((_,no)=>gate=no); return JSON.stringify(TREE[p]); }}
      {_fn(_cockpit(), "ghEntries")}"""
    got = page(tmp_path, f"""coverageDoc={json.dumps(COVER)}; ghServerName="s"; renderModelView(); const out=[modelLast.state];
      setTimeout(()=>{{ ghLoadSeq=1; renderModelView(); setTimeout(()=>{{ out.push(modelLast.state,modelLast.seq); gate(new Error("late"));
        setTimeout(()=>{{ out.push(modelLast.state,n); say(out); }},20); }},20); }},20);""", stubs=stubs)
    assert got == ["reading", "done", 1, "done", 2]                      # two searches in all: the older one starts no third


def test_a_card_leaves_when_the_search_brings_its_result(tmp_path):
    """And the cards are drawn again only where their words change, so an opened expander stays open."""
    old = desk([game(3, "Corley", "Dunmore", **GOOD, ko=datetime(2027, 1, 9, 15)), game(1, "Eastry", "Fenwick", **GOOD, ko=datetime(2027, 1, 9, 20))],
               datetime(2027, 1, 9, 14, 20, tzinfo=timezone.utc))
    t = tree(**{"2027-01-10": {R("2027-01-09"): results()}})
    stubs = f"""const TREE={json.dumps(t)}; async function ghReady(){{ return true; }} async function ghCall(p){{ return JSON.stringify(TREE[p]); }}
      {_fn(_cockpit(), "ghEntries")}"""
    got = page(tmp_path, f"""const box=$("modelCards"); let drawn=0, html=""; Object.defineProperty(box,"innerHTML",{{get(){{return html;}},set(v){{html=v; drawn++;}}}});
      coverageDoc={json.dumps({**COVER, "date": "2027-01-09"})}; modelDocs=[{{name:"f",doc:{json.dumps(old)}}}]; renderModelView(); renderModelView(); const a=[drawn,html];
      modelFindLast().then(()=>say([...a,drawn,html]));""", stubs=stubs)
    assert got[0] == 1 and "Corley v Dunmore" in got[1] and got[2] == 2
    assert "Corley v Dunmore" not in got[3] and "Eastry v Fenwick" in got[3]


# ---------------------------------------------------------------------------- (24), (25): the words, and the fence

def test_the_whole_view_speaks_a_readers_words(tmp_path):
    rows = [game(i, f"Aldmere {i}", f"Brackwell {i}", **s[0]) for i, s in enumerate(SENTENCES.values(), 1)]
    rows.append(game(90, "Corley", "Dunmore", **GOOD, mark="reversed"))
    found, rest, raw = cards(tmp_path, [desk(rows)])
    text = words.shown(raw)
    assert len(found) == len(rows) and not words.offences(text), words.offences(text)
    assert text.count(words.GLOSS) == 1 and "Kalshi, " + words.GLOSS in rest          # (23): once a view
    assert "Model minus bookmakers, in points" in text and "percentage" not in text
    assert "marker" not in raw.lower() and "KXEPL" not in raw                         # no model's name, no player, no ticker
    assert not re.search(r"\d(?:AM|PM)| [AP]M(?! ET)", text)                          # every time says ET


def test_the_page_around_the_view_says_it_in_the_same_words():
    html = _cockpit()
    view = html[html.index('<div id="modelView"'):html.index('<div id="ledgerView"')]
    assert not words.offences(words.shown(view)) and "<button id=\"tabModel\" class=\"ghost\">Model</button>" in html


def test_the_words_test_itself_reads_what_a_reader_reads():
    text = words.shown('<p title="an edge">Fair <b aria-label="the desk">x</b></p><i class="pass_kind"></i>&amp;')
    assert text == "an edge Fair the desk x &" and words.offences(text) == ["desk", "edge", "fair"]
    assert words.offences("PASS, a pass; +4.0pp and 3 pp; undefined; pass_kind; $5") == ["pp", "PASS", "pass_kind", "$", "undefined"]
    assert words.offences("A win for Fairford, recalled; the edges") == []


FENCED = ("order", "exec", "exec_cost", "injury_names", "home_names", "away_names", "value_shadow", "shadow_units",
          "goals_against", "ledger", "candidate", "kalshi_bid", "kalshi_ask", "kalshi_legs", "best_price", "best_bookmaker",
          "units", "factor_notes", "model_version", "tier", "log_loss", "mean_log_loss", "top_pick_hit", "home_form",
          "away_form", "raw_yes_prob", "vs_book_pp", "books_captured_at", "reason", "reasons", "line_move")


def test_the_view_reads_a_declared_list_of_fields(tmp_path):
    """Every key the view asks a row or a results file for is recorded by a proxy: the fenced ones are never asked for."""
    doc = desk([game(1, "Aldmere", "Brackwell", **GOOD), game(2, "Corley", "Dunmore", **PASS8, injuries=(4, 0))])
    got = page(tmp_path, f"""const keys=new Set(), seen=new Map();
      const spy=o=>{{ if(o===null||typeof o!=="object") return o; if(!seen.has(o)) seen.set(o,new Proxy(o,{{get(t,k){{ if(typeof k==="string"&&!Array.isArray(t)) keys.add(k); return spy(t[k]); }}}})); return seen.get(o); }};
      const doc=spy({json.dumps(doc)}), res=spy({json.dumps(results(vs="mixed"))}), tally=spy({json.dumps(TALLY)}), cover={json.dumps(COVER)};
      const docs=[{{name:"f",doc}}]; takeModelResults(res,"host/latest/x.json"); takeModelResults(tally,"host/latest/t.json");
      const a=mvCardsHTML(docs,cover,[],Date.parse("{NOW}")), b=mvLastHTML({{docs,cover,results:modelResults,tally:modelTally,lists:{{}},last:{{state:"done",found:[]}}}});
      say({{keys:[...keys].filter(k=>k!=="toJSON").sort(),n:[a.length,b.length]}});""")
    assert min(got["n"]) > 1000 and "probabilities" in got["keys"] and "vs_close" in got["keys"]
    assert not set(got["keys"]) & set(FENCED), set(got["keys"]) & set(FENCED)


def test_the_view_writes_nothing_and_names_nothing_fenced():
    src = region().split("// THE LIVE BOARD (#1266;")[0]          # the board has its own: tests/test_cockpit_live_board.py
    code = re.sub(r"//.*", "", src)
    assert not re.search(r"localStorage|saveLedger|loadLedger|gradeLedger|storeSet|window\.storage|sendPrompt|sampleNS|\brows\b\s*=[^>=]", code)
    for key in ("home_names", "away_names", "shadow_units", "value_shadow", "SP_ODDS_CAPTURE", "odds_capture",
                "injury_factor", "no_side", "v23", "ledger", "stake"):
        assert key not in code, key
    assert not re.search(r"kalshi_legs(?!_captured_at\b)", code)        # when each outcome's price was read, and never its order prices
    assert "..." not in re.sub(r"\[\.\.\.new Set\(|\{\.\.\.g\.row,kick:g\.kick\}|timeZone:\"America/New_York\",\.\.\.o|\(\.\.\.rest\.map|\[\.\.\.Object\.keys\(MODEL_COMPETITIONS\),\.\.\.listed\]", "", code)
    assert "JSON.stringify" not in code and "Object.entries" not in code


def test_only_an_accepted_file_reaches_the_view():
    """The document is kept after the loader's refusals, and reset where the loader resets its rows."""
    html = _cockpit()
    load, ingest = _fn(html, "loadDocs"), _fn(html, "ingestResultsDocs")
    assert load.index("modelDocs=[]") < load.index("modelDocs.push({name:f.name,doc})")
    assert load.index("rr.some(r=>!r.fileDesk)") < load.index("modelDocs.push(") < load.index("rows=rows.concat(rr)")
    assert load.index('doc.engine==="model_shadow"') < load.index("modelDocs.push(") and html.count("modelDocs.push(") == 1
    assert ingest.count("takeModelResults(doc,f.name)") == 1 and "renderModelView()" in ingest


def test_a_file_the_view_cannot_draw_stops_nothing_else(tmp_path):
    got = page(tmp_path, """modelDocs=[{name:"f",doc:{predictions:[{desk:{engine:"model_edge",pass_kind:null},competition:"PL",home_team:{},away_team:"b"}],get certification(){throw new Error("x")}}}];
      coverageDoc={date:"2027-01-16",competitions:[{code:"PL",status:"LIVE"}]}; renderModelView(); say([$("modelCards").innerHTML,$("modelLastDay").innerHTML]);""")
    said = "This part of the view could not be drawn from the files loaded."
    assert [words.shown(x) for x in got] == [said, said]
    got = page(tmp_path, f"""modelDocs=[{{name:"f",doc:{json.dumps(desk([game(1, "Aldmere", "Brackwell", **GOOD)]))}}}]; coverageDoc={json.dumps(COVER)};
      modelResults=[{{code:"PL",day:"2027-01-09",doc:{{results:[],get record(){{throw new Error("x")}}}}}}]; renderModelView();
      say([$("modelCards").innerHTML,$("modelLastDay").innerHTML]);""")
    assert "61.2%" in got[0] and words.shown(got[1]) == said          # one part's bad file leaves the other drawn


def test_markup_in_a_name_is_text(tmp_path):
    row = game(1, "<img src=x onerror=1>", "A & \"B\"", **GOOD, lineup="<b>x</b>")
    raw = page(tmp_path, f"""say(mvCardsHTML([{{name:"f",doc:{json.dumps(desk([row]))}}}],{json.dumps(COVER)},[],0));""")
    assert "<img" not in raw and "<b>x</b>" not in raw and "&lt;img src=x onerror=1&gt;" in raw
    res = results([result(1, "<img src=x>", "B", (.5, .3, .2), (1, 0))])
    assert "<img" not in last(tmp_path, [res])


def test_without_node_ci_fails_and_a_desk_machine_skips():
    """834 item 3(25), both arms."""
    with pytest.raises(pytest.fail.Exception, match="node is not installed"):
        words.node({"CI": "true"}, lambda _: None)
    with pytest.raises(pytest.skip.Exception, match="node is not installed"):
        words.node({}, lambda _: None)
    assert words.node({"CI": "true"}, lambda _: "/x/node") == "/x/node"
