"""THE LIVE BOARD (#1266; ARCHITECT 2026-12-03, addendum 646 items 3 to 5; its points ruled one by one by addendum 834
item 3 of 2026-12-30). The points below are the ruling's own numbers.

(15) the age is measured to the card's own time and the words say so, 24 hours; (16) names, regions and parts of the day
are declared; (18) the counts; (19) an incomplete price has its own words; (20) no "On now": a game that has started stays
until the next card; (21) postponed, called off, settled without a winner, no longer listed; (22) the update's time;
(23) Kalshi is introduced once; (24) points; (28) no claim on a forecast's inputs.

Made-up cards; one is written by the card's own writer over the tests' throwaway database. The page's functions run under
node, in a machine set to any zone."""
import copy
import json
import re
from datetime import datetime, timedelta, timezone

import pytest

from src.walters import close, window
from tests import cockpit_words as words
from tests.nfl_v2_world import fresh
from tests.test_cockpit_model_view import AS_OF, COVER, GOOD, KO, desk, game, page
from tests.test_cockpit_withheld_row_647 import _cockpit, _fn
from tests.test_window_card import NOW as CARD_NOW
from tests.test_window_card import _exports, seed

AT = "2027-01-16T14:05:00.000000Z"            # Saturday, 9:05 a.m. in New York
NOW = "2027-01-16T14:30:00Z"
HELD = "The forecast for this game is held: our data provider's listing and our own records do not agree on its teams."


def row(mid, home, away, start, comp="NHL", family=None, books=(.56, .44), kalshi=(.52, .48), stamp="2027-01-16T11:00:00", **kw):
    """One card row as window.build_card writes it (its keys are held to the writer's by a test below)."""
    sides = ("HOME", "AWAY") if len(books or kalshi or (0, 0)) == 2 else ("HOME", "DRAW", "AWAY")
    market = None if books is None else {
        "bookmaker_count": 7, "bookmaker_count_quoted": 7, "captured_at": "2027-01-16T14:02:11", "source_updated_at": stamp,
        "fair_prob": dict(zip(sides, books)), "fair_source": "1x2"}
    kal = None if kalshi is None else {"status": "two_sided", "prob": dict(zip(sides, kalshi)), "captured_at": "2027-01-16T14:03:20"}
    return {"match_id": mid, "competition": comp, "family": family or {"PL": "SOCCER"}.get(comp, comp), "utc_date": start,
            "status": "scheduled", "home_team": home, "away_team": away, "market": market, "kalshi": kal, "model": None,
            "time_flag": None, "qb_news": [{"player": "Marker Player"}], **kw}


def model(cert="certified", pick="HOME", p=.6123, **dk):
    return {"model_version": "marker_model_name", "top_pick": pick, "top_pick_prob": p, "p": {}, "certification": cert,
            "exported_at": "2027-01-16T12:04:00Z", "source_file": "marker_file.json", "desk": {"call": "PLAY", "pass_kind": None, **dk}}


def card(*rows, at=AT, hours=24):
    return {"exported_at": at, "window": {"from": at, "to": at, "hours": hours}, "count": 999,
            "receipts": {"with_model": 888, "with_books": 777, "kalshi_two_sided": 666}, "fixtures": list(rows)}


def draw(tmp_path, doc, cover=COVER, docs=(), now=NOW, env="", name="host/latest/window_24h.json"):
    html = _cockpit()
    return page(tmp_path, f"""{env}
      modelDocs={json.dumps(list(docs))}.map((doc,i)=>({{name:"host/latest/f"+i,doc}})); coverageDoc={json.dumps(cover)};
      $("boardView").hidden=true; takeBoard({json.dumps(doc)},"{name}"); say(bdHTML(boardState(),Date.parse("{now}")));""",
                stubs=_fn(html, "kalNormalize") + "\n" + _fn(html, "kalFromFixture"))


def board(tmp_path, *rows, **kw):
    """{home or visitors: the row's cells}, the groups in order, the text outside the tables."""
    top = {k: kw.pop(k) for k in ("at", "hours") if k in kw}
    out = draw(tmp_path, card(*rows, **top), **kw)
    cells = {int(m): [words.shown(re.sub(r' data-l="[^"]*"', "", c)) for c in re.findall(r"<td.*?</td>", t, re.S)]
             for m, t in re.findall(r'<tr role="row" data-match="(\d+)"(.*?)</tr>', out, re.S)}
    groups = [words.shown(g) for g in re.findall(r"<section.*?</div>", out, re.S)]
    return cells, groups, words.shown(re.sub(r"<section.*?</section>", " ", out, flags=re.S)), out


# ----------------------------------------------------------------------------------------- the row

def test_a_row_names_the_favourite_and_sets_kalshi_beside_the_bookmakers(tmp_path):
    cells, _, _, out = board(tmp_path, row(1, "Aldmere", "Brackwell", "2027-01-17T00:00:00"),
                             row(2, "Corley", "Dunmore", "2027-01-16T17:30:00", "PL", books=(.21, .27, .52), kalshi=(.2, .3, .56)))
    assert cells[1] == ["7:00 PM ET", "NHL", cells[1][2], "Aldmere", "56.0%", "52.0%", "−4.0", "Updated 3 h 5 min before this list"]
    assert cells[1][2].startswith("Brackwell at Aldmere")                                    # the visitors first, where that sport does
    assert cells[2][2].startswith("Corley v Dunmore") and cells[2][3:7] == ["Dunmore", "52.0%", "52.8%", "+0.8"]    # Kalshi scaled over the three
    assert [words.shown(h) for h in re.findall(r"<th .*?</th>", out)][:8] == [
        "Start", "Competition", "Game", "Favourite", "Bookmakers", "Kalshi", "Kalshi minus bookmakers, in points", "Bookmaker prices"]
    more = words.shown(re.search(r"<details.*?</details>", out[out.index('data-match="2"'):], re.S).group(0))
    assert "Bookmakers, the average of 7, their margin removed: Corley 21.0%, The draw 27.0%, Dunmore 52.0%." in more
    assert "Kalshi, scaled to add up to 100%: Corley 18.9%, The draw 28.3%, Dunmore 52.8%. The newest price was read Sat, Jan 16, 9:03 AM ET." in more


@pytest.mark.parametrize("kw,want", [
    (dict(), ["Aldmere", "56.0%", "52.0%", "−4.0", "Updated 3 h 5 min before this list"]),
    (dict(kalshi=None), ["Aldmere", "56.0%", "–", "–", "Updated 3 h 5 min before this list"]),
    (dict(books=None), ["Aldmere", "–", "52.0%", "–", "No prices yet"]),
    (dict(books=None, kalshi=None), ["–", "–", "–", "–", "No prices yet"]),
    (dict(books=None, close_unpriced={"books_quoted": 3, "missing": {}}), ["Aldmere", "–", "52.0%", "–", "Bookmaker prices incomplete"]),
    (dict(books=None, comp="NBA"), ["Aldmere", "–", "52.0%", "–", "None stored for NBA"]),
    (dict(books=None, comp="ATP"), ["Aldmere", "–", "52.0%", "–", "None stored for ATP Tour"]),
    (dict(stamp=None), ["Aldmere", "56.0%", "52.0%", "−4.0", "Update time unknown"]),
    (dict(stamp="2027-01-16T14:05:01"), ["Aldmere", "56.0%", "52.0%", "−4.0", "Update time unknown"]),          # after the list
    (dict(stamp="2027-01-15T14:05:00"), ["Aldmere", "56.0%", "52.0%", "−4.0", "Updated 24 h before this list"]),   # more than 24 hours
    (dict(stamp="2027-01-15T14:04:59"), ["Aldmere", "56.0%", "52.0%", "−4.0", "Old: updated 1 day before this list"]),
    (dict(stamp="2027-01-13T15:00:00"), ["Aldmere", "56.0%", "52.0%", "−4.0", "Old: updated 2 days before this list"]),   # rounded down
    (dict(books=(.5, .5)), ["None: level. Shown: Aldmere", "50.0%", "52.0%", "+2.0", "Updated 3 h 5 min before this list"]),
    (dict(books=(.5, .5), kalshi=(.4, .6)), ["None: level. Shown: Brackwell", "50.0%", "60.0%", "+10.0", "Updated 3 h 5 min before this list"]),
    (dict(status="postponed"), ["–"] * 5), (dict(status="cancelled"), ["–"] * 5), (dict(status="settled_scalar"), ["–"] * 5),
])
def test_a_missing_price_is_a_dash_and_each_state_has_its_own_words(tmp_path, kw, want):
    cells, _, _, out = board(tmp_path, row(1, "Aldmere", "Brackwell", "2027-01-17T00:00:00", **kw))
    assert cells[1][3:] == want
    assert out.count('class="mv-old"') == (1 if want[-1].startswith("Old:") else 0)           # amber: an old price and nothing else
    assert "caution" not in out and "var(--" not in out


@pytest.mark.parametrize("status", ["one_sided", "partial", "mismatched", "absent"])
def test_kalshi_shows_only_where_every_outcome_has_a_price(tmp_path, status):
    r = row(1, "Aldmere", "Brackwell", "2027-01-17T00:00:00")
    r["kalshi"]["status"] = status
    cells, _, top, _ = board(tmp_path, r)
    assert cells[1][5:7] == ["–", "–"] and "0 with a price on Kalshi" in top


def test_a_soccer_draw_can_be_the_likeliest_and_three_prices_are_needed(tmp_path):
    level = row(1, "Aldmere", "Brackwell", "2027-01-16T17:30:00", "PL", books=(.33, .36, .31), kalshi=(.3, .4, .3))
    short = row(2, "Corley", "Dunmore", "2027-01-16T17:30:00", "PL", books=(.33, .30, .37), kalshi=(.3, .4))
    cells, _, _, _ = board(tmp_path, level, short)
    assert cells[1][3:7] == ["The draw", "36.0%", "40.0%", "+4.0"] and cells[2][3:7] == ["Dunmore", "37.0%", "–", "–"]


# ----------------------------------------------------------------------------------------- (16), (20), (21): when and where

def test_games_are_grouped_by_the_part_of_the_day_and_the_region(tmp_path):
    rows = [row(1, "A1", "B1", "2027-01-16T12:30:00", "PL", books=(.5, .3, .2), kalshi=None), row(2, "A2", "B2", "2027-01-16T17:00:00", "SA", books=None, kalshi=None),
            row(3, "A3", "B3", "2027-01-16T21:59:00", "NCAAMB", books=None), row(4, "A4", "B4", "2027-01-16T22:00:00", "NBA", books=None),
            row(5, "A5", "B5", "2027-01-17T03:30:00", "NHL"), row(6, "A6", "B6", "2027-01-17T09:59:00", "ATP", books=None),
            row(7, "A7", "B7", "2027-01-17T10:00:00", "ATP", books=None), row(8, "A8", "B8", "2027-01-17T14:00:00", "PL", books=(.5, .3, .2)),
            row(9, "A9", "B9", "2027-01-16T19:00:00", "ZZZ", books=None, kalshi=None)]
    _, groups, _, out = board(tmp_path, *reversed(rows))
    assert groups == ["This morning · Europe 1 game, 7:30 AM ET", "This afternoon · Europe 1 game, 12:00 PM ET", "This afternoon · Other 1 game, 2:00 PM ET",
                      "This afternoon · North America 1 game, 4:59 PM ET", "Tonight · North America 2 games, 5:00 PM to 10:30 PM ET",
                      "Tonight · Tennis 1 game, 4:59 AM ET", "Sunday · Tennis 1 game, 5:00 AM ET", "Sunday · Europe 1 game, 9:00 AM ET"]
    assert "Competition ZZZ (name not on file)" in words.shown(out)


@pytest.mark.parametrize("tz", ["Asia/Tokyo", "America/Los_Angeles", "UTC"])
def test_the_times_and_the_groups_are_new_yorks_in_any_zone_and_over_a_change_of_clocks(tmp_path, tz):
    set_tz = f'process.env.TZ="{tz}";'
    _, groups, top, _ = board(tmp_path, row(1, "A", "B", "2027-03-14T05:30:00"), row(2, "C", "D", "2027-03-14T18:00:00"),
                              at="2027-03-14T04:10:00Z", now="2027-03-14T04:20:00Z", env=set_tz)
    # 00:30 is of the evening before; 18:00Z is 2 p.m. once the clocks have moved
    assert groups == ["Tonight · North America 1 game, 12:30 AM ET", "Sunday · North America 1 game, 2:00 PM ET"]
    assert top.startswith("Updated 11:10 PM ET")


def test_a_card_read_late_says_its_day_and_calls_no_past_game_tonights(tmp_path):
    _, groups, top, _ = board(tmp_path, row(1, "A", "B", "2027-01-17T00:00:00"), now="2027-01-18T14:30:00Z")
    assert groups == ["Saturday · North America 1 game, 7:00 PM ET"] and top.startswith("Updated Sat, Jan 16, 9:05 AM ET")
    assert "1 game in the 24 hours after this update" in top


def test_a_started_game_stays_and_says_so_and_an_unconfirmed_time_says_that(tmp_path):
    cells, _, top, _ = board(tmp_path, row(1, "A", "B", "2027-01-16T14:20:00"), row(2, "C", "D", "2027-01-16T17:00:00", "MLB", time_flag="time TBD"))
    assert cells[1][0] == "Started 9:20 AM ET" and cells[2][0] == "Time to be confirmed" and "2 games in the next 24 hours" in top
    assert "score" not in top.lower()                                                       # (20): "On now" waits for the score
    cells, groups, _, _ = board(tmp_path, row(1, "A", "B", NOW[:-1]), row(2, "C", "D", "2027-01-16T14:20:00", status="postponed"),
                                row(3, "E", "F", "2027-01-16T12:00:00", time_flag="time TBD"))
    assert cells[1][0] == "Started 9:30 AM ET" and cells[2][0] == "9:20 AM ET"              # at the minute itself; one that is off started never
    assert groups == ["This morning · North America 3 games, 9:20 AM to 9:30 AM ET"]           # an unconfirmed time is in no span


@pytest.mark.parametrize("status,said", [("postponed", "Postponed"), ("cancelled", "Called off"), ("settled_scalar", "Settled without a winner")])
def test_a_game_that_is_off_says_so_and_shows_no_figure(tmp_path, status, said):
    cells, _, top, out = board(tmp_path, row(1, "Aldmere", "Brackwell", "2027-01-17T00:00:00", "PL", books=(.5, .3, .2), kalshi=(.5, .3, .2), status=status, model=model()))
    assert cells[1][2] == f"Aldmere v Brackwell {said}" and "%" not in " ".join(cells[1]) and "<details" not in out
    assert "1 game in the next 24 hours 0 with a model forecast" in top and "0 with a price on Kalshi" in top and "0 with bookmaker prices" in top


def test_a_row_the_provider_no_longer_lists_is_not_shown_and_not_counted(tmp_path):
    cells, _, top, _ = board(tmp_path, row(1, "A", "B", "2027-01-17T00:00:00"), row(2, "C", "D", "2027-01-17T00:00:00", status="stale_orphan"))
    assert list(cells) == [1] and "1 game in" in top


def test_a_newer_file_that_found_the_game_off_is_believed(tmp_path):
    """The Model view says the game is off; the board, on the hour's older card, says the same."""
    r = row(1, "Aldmere", "Brackwell", "2027-01-16T15:00:00", "PL", books=(.5, .3, .2), kalshi=None)

    def closing(at, mid=1, family="SOCCER"):
        return {"predictions": [], "closing": {"family": family, "called_off": [{"match_id": mid, "status": "POSTPONED"}]}, "desk_meta": {"as_of": at}}
    for at in ("2027-01-16T14:20:00Z", AT):                             # at the same instant the word stands, as on the Model view
        assert "Postponed" in board(tmp_path, r, docs=[closing(at)])[0][1][2]
    for kw in (dict(docs=[closing("2027-01-16T14:00:00Z")]), dict(docs=[closing("2027-01-16T14:20:00Z", 2)]),
               dict(docs=[closing("2027-01-16T14:20:00Z", 1, "NHL")]),
               dict(docs=[closing("2027-01-16T14:20:00Z")], name="laptop/latest/window_24h.json")):                    # the ids are the host's
        assert "Postponed" not in board(tmp_path, r, **kw)[0][1][2]
    # the card's own status goes by the same rule: a newer file that has the game on again, or off for another reason, takes its place
    off, later = row(1, "Aldmere", "Brackwell", "2027-01-16T15:00:00", "PL", books=(.5, .3, .2), status="postponed"), datetime.fromisoformat("2027-01-16T14:20:00+00:00")
    listed = lambda as_of=later, **kw: desk([game(1, "Aldmere", "Brackwell", **GOOD, **kw)], as_of=as_of)      # noqa: E731
    text = board(tmp_path, off, docs=[listed()])[0][1]
    assert "Postponed" not in text[2] and "50.0%" in text[4]
    twice = desk([game(7, "Aldmere", "Brackwell", **GOOD), game(1, "Aldmere", "Brackwell", **GOOD, ko=datetime(2027, 1, 23, 15, 0))], as_of=later)
    twice["predictions"][0]["status"] = "postponed"
    for doc, name in ((listed(as_of=later - timedelta(hours=2)), "host"), (listed(as_of=later - timedelta(hours=2)), "laptop"), (listed(as_of=datetime(2027, 1, 16, 14, 5, tzinfo=timezone.utc)), "host"),
                      (listed(ko=datetime(2027, 1, 16, 18, 0)), "host"), (listed(ko=datetime(2027, 1, 23, 15, 0)), "host"), (twice, "host")):
        text = board(tmp_path, off, docs=[doc], name=f"{name}/latest/window_24h.json")[0][1]             # an older one; or it is on, at another start
        assert "Postponed" in text[2] and "%" not in "".join(text), name
    text = board(tmp_path, off, docs=[{**closing("2027-01-16T14:20:00Z"), "closing": {"family": "SOCCER", "called_off": [{"match_id": 1, "status": "CANCELLED"}]}}])[0][1]
    assert "Called off" in text[2] and "Postponed" not in text[2]
    hidden = {**off, "status": "stale_orphan"}
    assert list(board(tmp_path, hidden, row(2, "C", "D", "2027-01-17T00:00:00"), docs=[listed()])[0]) == [1, 2]
    assert list(board(tmp_path, hidden, row(2, "C", "D", "2027-01-17T00:00:00"))[0]) == [2]
    gone = {**COVER, "now": "2027-01-16T14:20:00Z", "competitions": [{"code": "PL", "status": "LIVE", "void": [[1, "STALE_ORPHAN"]]}]}
    cells, _, top, _ = board(tmp_path, r, row(2, "C", "D", "2027-01-17T00:00:00"), cover=gone)
    assert list(cells) == [2] and "1 game in" in top                                    # (21): not shown and not counted


# ----------------------------------------------------------------------------------------- the model, held games, the counts

def test_a_forecast_is_one_tap_away_and_only_a_live_models(tmp_path):
    r = row(1, "Aldmere", "Brackwell", "2027-01-16T17:30:00", "PL", books=(.5, .3, .2), kalshi=None, model=model())
    cells, _, top, out = board(tmp_path, r)
    said = "The model's most likely outcome: a win for Aldmere, 61.2%. Forecast made Sat, Jan 16, 7:04 AM ET."
    assert said in cells[1][2] and "1 with a model forecast" in top and "<details open" not in out
    assert said not in words.shown(re.sub(r"<details.*?</details>", "", out, flags=re.S))
    for m in (model(cert="uncertified"), model(cert="unread"), {**model(), "desk": None}, model(pass_kind="market_only"),
              model(pass_kind="shadow_league"), model(pass_kind="host_fence"), {k: v for k, v in model().items() if k != "certification"}):
        cells, _, top, _ = board(tmp_path, {**r, "model": m})
        assert "model" not in cells[1][2].lower() and "0 with a model forecast" in top
    cells, _, top, _ = board(tmp_path, r, cover={**COVER, "competitions": [{"code": "PL", "status": "SHADOW"}]})
    assert "model" not in cells[1][2].lower() and "0 with a model forecast" in top


def test_without_the_list_of_live_models_the_count_is_not_known(tmp_path):
    r = row(1, "Aldmere", "Brackwell", "2027-01-16T17:30:00", "PL", books=(.5, .3, .2), model=model())
    cells, _, top, _ = board(tmp_path, r, cover=None)
    assert "How many have a model forecast is not known: the list of competitions with a live model was not loaded." in top
    assert "with a model forecast" not in top and "most likely outcome" not in cells[1][2]
    _, _, top, _ = board(tmp_path, r, cover={"date": "2027-01-15", "competitions": []})
    assert ("0 with a model forecast" in top and "The list of live models loaded is for Friday, January 15. It names only competitions with a game that "
            "day, and the Premier League is not on it, so its forecasts are not counted." in top)


@pytest.mark.parametrize("mark", ["reversed", "mismatch"])
def test_a_held_game_keeps_its_prices_and_shows_no_forecast(tmp_path, mark):
    r = row(1, "Aldmere", "Brackwell", "2027-01-16T17:30:00", "PL", books=(.5, .3, .2), prediction_withheld=mark, prediction_reason="marker reason")
    cells, _, top, _ = board(tmp_path, r)
    assert HELD in cells[1][2] and cells[1][4] == "50.0%" and "0 with a model forecast" in top and "marker" not in " ".join(cells[1])


def test_a_game_a_newer_file_holds_is_held_here_too(tmp_path):
    """646 item 5(c): "shows no forecast from this or any earlier file". The hour's card was written before the mark."""
    r = row(1, "Aldmere", "Brackwell", "2027-01-16T15:00:00", "PL", books=(.5, .3, .2), model=model())
    f = game(1, "Aldmere", "Brackwell", **GOOD, mark="reversed")
    at = datetime.fromisoformat("2027-01-16T14:20:00+00:00")
    cells = board(tmp_path, r, docs=[desk([f], as_of=at)])[0]
    assert HELD in cells[1][2] and "61.2%" not in cells[1][2]
    cells = board(tmp_path, r, docs=[desk([f], as_of=at - timedelta(hours=2))])[0]          # the card read the mark again since, and it was gone
    assert HELD not in cells[1][2] and "61.2%" in cells[1][2]


def both(tmp_path, cards, docs=(), cover=COVER, now=NOW, folder="host"):
    """(the Model view's words, the board's) after these cards, (card, its name) in the order the page loads them, over these files."""
    html = _cockpit()
    load = "\n".join(f"ingestWindowText({json.dumps(json.dumps(c))},{json.dumps(name)});" for c, name in cards)
    out = page(tmp_path, f"""modelDocs={json.dumps(list(docs))}.map((doc,i)=>({{name:"{folder}/latest/f"+i,doc}})); coverageDoc={json.dumps(cover)};
      Date.now=()=>Date.parse("{now}"); $("boardView").hidden=true; $("modelView").hidden=true; {load}
      drawModelCards(); say($("modelCards").innerHTML+"<hr>"+bdHTML(boardState(),Date.now()));""",
               stubs="function renderWindow(){}\n" + "\n".join(_fn(html, f) for f in ("kalNormalize", "kalFromFixture", "ingestWindowText")))
    return [words.shown(x) for x in out.split("<hr>")]


HOST, TEN = "host/latest/window_24h.json", "2027-01-16T10:05:00.000000Z"
PRICED = dict(comp="PL", books=(.5, .3, .2), kalshi=None)
OFF = "This game was postponed, so no forecast is shown."


def pl(at=AT, home="Aldmere", away="Brackwell", start="2027-01-16T15:00:00", **kw):
    return card(row(1, home, away, start, **{**PRICED, "model": model(), **kw}), at=at)


def found_off(at, status="POSTPONED"):
    return {"predictions": [], "closing": {"family": "SOCCER", "called_off": [{"match_id": 1, "status": status}]}, "desk_meta": {"as_of": at}}


def compared(hour, minute=0):
    return desk([game(1, "Aldmere", "Brackwell", **GOOD)], datetime(2027, 1, 16, hour, minute, tzinfo=timezone.utc))


@pytest.mark.parametrize("mark", ["reversed", "mismatch"])
def test_a_game_the_hourly_card_holds_shows_no_forecast_on_either_view(tmp_path, mark):
    """646 item 5(c): "A WITHHELD GAME shows no forecast from this or any earlier file". The mark comes with the hour's own
    look at the day's games; the morning's comparison, still loaded, was made before it."""
    held, slate = pl(prediction_withheld=mark, model=None), compared(9, 5)
    m, b = both(tmp_path, [(pl(), HOST)], [slate])
    assert "61.2%" in m and "61.2%" in b
    for order in ([(held, HOST)], [(held, HOST), (pl(TEN), "host/2027-01-16/window_24h.json")], [(pl(TEN), HOST), (held, HOST)]):   # an older card loaded after it lifts nothing
        m, b = both(tmp_path, order, [slate])
        assert HELD in m and HELD in b and "61.2%" not in m + b and "0 with a model forecast" in b
    # a later comparison without the mark, a later card without it
    m, b = both(tmp_path, [(held, HOST)], [slate, compared(14, 20)])
    assert "61.2%" in m and HELD not in m
    m, b = both(tmp_path, [(pl(TEN, prediction_withheld=mark, model=None), HOST), (pl(), HOST)], [slate])
    assert "61.2%" in m and "61.2%" in b and HELD not in m + b


@pytest.mark.parametrize("flip", [False, True])
def test_two_rows_of_one_game_in_a_newer_card(tmp_path, flip):
    """The board shows an older card, loaded last; the newer one lists the game twice at one time, under two ids. A mark on
    either row holds it. A row called off beside one still to be played is a listing withdrawn, and the game is on."""
    def newer(**kw):
        rows = [row(1, "Aldmere", "Brackwell", "2027-01-16T15:00:00", **PRICED, **kw), row(7, "Aldmere", "Brackwell", "2027-01-16T15:00:00", **PRICED)]
        return card(*(rows[::-1] if flip else rows), at=AT), HOST
    for kw, held in (({"prediction_withheld": "mismatch"}, True), ({"status": "cancelled"}, False), ({"status": "stale_orphan"}, False)):
        m, b = both(tmp_path, [newer(**kw), (pl(TEN), HOST)], [compared(9, 5)])
        assert (HELD in b) == held and ("61.2%" in b) == (not held) and "Called off" not in b and "1 game in" in b and (HELD in m) == held
    gone = card(*[row(i, "Aldmere", "Brackwell", "2027-01-16T15:00:00", **PRICED, status="cancelled") for i in (1, 7)], at=AT), HOST
    assert "Called off" in both(tmp_path, [gone, (pl(TEN), HOST)], [compared(9, 5)])[1]
    # the old listing gone and the game postponed: the word says what became of the game, whichever row comes first
    two = [row(i, "Aldmere", "Brackwell", "2027-01-16T15:00:00", **PRICED, status=s) for i, s in ((1, "stale_orphan"), (7, "postponed"))]
    m, b = both(tmp_path, [(card(*(two[::-1] if flip else two), at=AT), HOST), (pl(TEN), HOST)], [compared(9, 5)])
    assert OFF in m and "Postponed" in b and "1 game in" in b


@pytest.mark.parametrize("status,said", [("CANCELLED", "Called off"), ("POSTPONED", "Postponed"), ("STALE_ORPHAN", None)])
def test_a_card_with_two_rows_of_one_game_names_the_one_found_off(tmp_path, status, said):
    """The board has a row for each listing. The run before kick-off found one of the two off and priced the other."""
    twins = card(*[row(i, "Aldmere", "Brackwell", "2027-01-16T15:00:00", **PRICED, model=model()) for i in (1, 7)], at=AT)
    run = {**desk([game(7, "Aldmere", "Brackwell", **GOOD)], datetime(2027, 1, 16, 14, 20, tzinfo=timezone.utc)), "closing": found_off("")["closing"]}
    run["closing"]["called_off"][0]["status"] = status
    b = both(tmp_path, [(twins, HOST)], [run])[1]
    assert b.count("61.2%") == 1 and "1 with a model forecast" in b and (said is None or said in b) and ("2 games in" if said else "1 game in") in b


def test_a_word_under_another_id_counts_for_a_row_that_has_none_of_its_own(tmp_path):
    """An older card of the host's lists the game twice, and the newest file names it off under one of the two ids alone: the
    other listing is gone from it, or has moved to another start."""
    one = lambda i, **kw: row(i, "Aldmere", "Brackwell", "2027-01-16T15:00:00", **PRICED, **kw)       # noqa: E731
    off = card(one(7, status="postponed"), at=AT), HOST
    b = both(tmp_path, [off, (card(one(41, model=model()), one(47, model=model()), at=TEN), "laptop/latest/window_24h.json")])[1]
    assert b.count("Postponed") == 2 and "%" not in b.split("Aldmere v Brackwell", 1)[1]
    twins = card(one(1, model=model()), one(7, model=model()), at=TEN), "host/2027-01-15/window_24h.json"
    late = row(1, "Aldmere", "Brackwell", "2027-01-16T19:00:00", **PRICED)
    for newest in (off, (card(one(7, status="postponed"), late, at=AT), HOST)):
        m, b = both(tmp_path, [newest, twins], [compared(9, 5)])
        assert b.count("Postponed") == 2 and "61.2%" not in b
    # one of them no longer listed: that says nothing of the other, which is on, or has a word of its own
    b = both(tmp_path, [(card(one(1, status="stale_orphan"), at=AT), HOST), twins])[1]
    assert "1 game in" in b and b.count("61.2%") == 1
    b = both(tmp_path, [(card(one(1, status="stale_orphan"), one(7, status="postponed"), at=AT), HOST), twins])[1]
    assert "1 game in" in b and b.count("Postponed") == 1 and "61.2%" not in b
    # the ids of the laptop's card are its own: the host's word is of both its rows. And the one row of a game takes a word under another id
    old = card(one(1, model=model()), row(2, "Corley", "Dunmore", "2027-01-16T15:00:00", **PRICED), at="2027-01-16T03:05:00Z"), HOST
    b = both(tmp_path, [off, old])[1]
    assert b.count("Postponed") == 1 and "61.2%" not in b and "50.0%" in b
    # where the newest card has one listing withdrawn and the other on, a row of neither id is on: a laptop's two, or the host's one
    lap = card(one(41, model=model()), one(47, model=model()), at=TEN), "laptop/latest/window_24h.json"
    old = card(one(3, model=model()), row(2, "Corley", "Dunmore", "2027-01-16T15:00:00", **PRICED), at=TEN), HOST
    for shown, n in ((old, 1), (lap, 2)):
        b = both(tmp_path, [(card(one(1, status="cancelled"), one(7), at=AT), HOST), shown])[1]
        assert "Called off" not in b and b.count("61.2%") == n


def test_the_other_listing_of_a_game_brings_no_row_back(tmp_path):
    """A card gives one game two rows, one of them withdrawn, and a newer comparison lists the other one alone: on again, or off."""
    one = lambda i, **kw: row(i, "Aldmere", "Brackwell", "2027-01-16T15:00:00", **PRICED, model=model(), **kw)       # noqa: E731

    def later(i, status="scheduled", day=16):
        doc = desk([game(i, "Aldmere", "Brackwell", **GOOD, ko=datetime(2027, 1, day, 15, 0))], datetime(2027, 1, 16, 14, 20, tzinfo=timezone.utc))
        doc["predictions"][0]["status"] = status
        return doc
    for ids, name, seen in (((41, 47), "laptop/latest/window_24h.json", 1), ((1, 7), "", 7), ((1, 7), HOST, 7)):
        for status, words_ in (("stale_orphan", None), ("postponed", "Postponed"), ("cancelled", "Called off")):
            b = both(tmp_path, [(card(one(ids[0], status=status), one(ids[1]), at=AT), name)], [later(seen)])[1]
            assert b.count("61.2%") == 1 and "1 with a model forecast" in b and ("2 games in" if words_ else "1 game in") in b, (name, status)
            assert (words_ in b) if words_ else ("Postponed" not in b and "Called off" not in b), (name, status)
    b = both(tmp_path, [(card(one(1, status="stale_orphan"), one(7), at=AT), HOST)], [later(7, "postponed")])[1]
    assert "1 game in" in b and b.count("Postponed") == 1 and "%" not in b.split("Aldmere v Brackwell", 1)[1]
    b = both(tmp_path, [(card(one(1, status="postponed"), one(7), at=AT), HOST)], [later(1)])[1]
    assert "Postponed" not in b and b.count("61.2%") == 2               # the row's own id: on again
    b = both(tmp_path, [(card(one(41, status="postponed"), at=AT), "laptop/latest/window_24h.json")], [later(1)])[1]
    assert "Postponed" not in b and b.count("61.2%") == 1               # the one row of a game: under another id too
    b = both(tmp_path, [(card(one(1), at=AT), HOST)], [later(1, "postponed", 23)])[1]
    assert "Postponed" in b and "61.2%" not in b                        # off, and given its new start
    # off at this start by a file, and on at another by a newer one: this row shows the old start
    moved = later(1, day=23)
    twice = {**moved, "predictions": later(7, "postponed")["predictions"] + moved["predictions"]}
    for docs in ([found_off("2027-01-16T14:10:00Z"), moved], [twice]):
        b = both(tmp_path, [(card(one(1), at=AT), HOST)], docs)[1]
        assert "Postponed" in b and "61.2%" not in b and "50.0%" not in b


def test_the_hosts_word_stands_on_a_laptops_card(tmp_path):
    """646 item 5(c) and 865 item 2(a): a file of the laptop's lifts no word of the host's, made before it or after. The
    teams and the start say that it is the same game; the laptop's ids are its own."""
    lap, other = "laptop/latest/window_24h.json", lambda at: card(row(41, "Aldmere", "Brackwell", "2027-01-16T15:00:00", **PRICED, model=model()), at=at)
    held = lambda at: (pl(at, prediction_withheld="reversed", model=None), HOST)       # noqa: E731
    for marked, shown in ((held(AT), other(TEN)), (held(TEN), other(AT))):
        b = both(tmp_path, [marked, (shown, lap)], [compared(9, 5)])[1]
        assert HELD in b and "61.2%" not in b and "50.0%" in b
    b = both(tmp_path, [held(TEN), (pl(AT), HOST), (other(AT), lap)], [compared(9, 5)])[1]
    assert HELD not in b and "61.2%" in b                              # the host's own later card lifted it
    for off, shown in ((AT, TEN), (TEN, AT)):
        b = both(tmp_path, [(pl(off, status="postponed", model=None), HOST), (other(shown), lap)], [compared(9, 5)])[1]
        assert "Postponed" in b and "61.2%" not in b                  # nor its word that the game is off, by a later clock
        b = both(tmp_path, [(pl(off, status="stale_orphan", model=None), HOST), (other(shown), lap)], [compared(9, 5)])[1]
        assert "No game is on the list loaded." in b                  # nor that it is listed no longer
    b = both(tmp_path, [(pl(TEN, status="postponed", model=None), HOST), (pl(AT), HOST), (other(AT), lap)], [compared(9, 5)])[1]
    assert "Postponed" not in b and "61.2%" in b
    b = both(tmp_path, [(other(TEN), lap)], [compared(9, 5), found_off("2027-01-16T14:20:00Z")])[1]
    assert "Postponed" in b and "61.2%" not in b                      # an id of the host's, whose teams the host's own list gives (876 item 2)
    assert "Postponed" not in both(tmp_path, [(other(TEN), lap)], [found_off("2027-01-16T14:20:00Z")])[1]                      # and where no file of the host's does
    # the laptop's own comparison holds the game on the laptop's own card, made before it
    mine = desk([game(41, "Aldmere", "Brackwell", **GOOD, mark="reversed")], datetime(2027, 1, 16, 14, 0, tzinfo=timezone.utc))
    m, b = both(tmp_path, [(other(TEN), lap)], [mine], folder="laptop")
    assert HELD in b and "61.2%" not in b and HELD in m


# ------------------------------------------------- the host's word on the laptop's rows, at any start (876 item 2(a) and (b))

def loads(tmp_path, *sittings, now="2027-01-16T14:40:00Z"):
    """Sittings of loads in their order, each load {a file's name in its folder: the file}, as the page takes them: the day's list,
    the hour's card, then the comparisons, which replace those of the load before. [[(the Model view's words, the board's)]]."""
    html, js = _cockpit(), ""
    for steps in sittings:
        js += "modelDocs=[]; modelOff=[]; modelSaid={}; modelDrawn={}; coverageDoc=null; coverageName=''; boardDoc=null; seen=[];\n"
        for files in steps:
            kinds = {n: "cover" if "coverage" in n else "card" if "window" in n else "doc" for n in files}
            docs = [[n, d] for n, d in files.items() if kinds[n] == "doc"]
            js += "keepModelCalledOff();" + "".join(f"coverageDoc={json.dumps(d)}; coverageName={json.dumps(n)};" for n, d in files.items() if kinds[n] == "cover")
            js += "".join(f"ingestWindowText({json.dumps(json.dumps(d))},{json.dumps(n)});" for n, d in files.items() if kinds[n] == "card")
            js += f"modelDocs={json.dumps(docs)}.map(([name,doc])=>({{name,doc}}));" if docs else ""
            js += 'drawModelCards(); seen.push([$("modelCards").innerHTML,bdHTML(boardState(),Date.now())]);\n'
        js += "out.push(seen);\n"
    got = page(tmp_path, f"""let seen=[]; const out=[]; Date.now=()=>Date.parse("{now}"); $("boardView").hidden=true; $("modelView").hidden=true; {js} say(out);""",
               stubs="function renderWindow(){}\n" + "\n".join(_fn(html, f) for f in ("kalNormalize", "kalFromFixture", "ingestWindowText")))
    return [[tuple(words.shown(x) for x in y) for y in one] for one in got]


def listed(machine, hour, minute=0, apart=0, mark=None, status="scheduled", mid=None, name="soccer_PL", comp="PL", sides=("Aldmere", "Brackwell")):
    """One machine's comparison of the game, whose start there is `apart` minutes after the host's first."""
    ko = datetime(2027, 1, 16, 15, 0) + timedelta(minutes=apart)
    doc = desk([game(mid or {"laptop": 71}.get(machine, 1), *sides, **GOOD, mark=mark, ko=ko, comp=comp)], datetime(2027, 1, 16, hour, minute, tzinfo=timezone.utc))
    doc["predictions"][0]["status"] = status
    return {f"{machine}/latest/{name}.json" if machine else f"{name}.json": {**doc, "competition_code": comp}}


def hour(machine, at, apart=0, mid=None, mark=None, **kw):
    start = (datetime(2027, 1, 16, 15, 0) + timedelta(minutes=apart)).isoformat()
    f = row(mid or {"laptop": 71}[machine] if machine == "laptop" else mid or 1, "Aldmere", "Brackwell", start, **{**PRICED, "model": None if mark else model(), **kw}, **({"prediction_withheld": mark} if mark else {}))
    return {f"{machine}/latest/window_24h.json": card(f, at=f"2027-01-16T{at}:00.000000Z")}


RUN_OFF = {"host/latest/closing_SOCCER.json": found_off("2027-01-16T14:25:00Z")}
DAY_OFF = {"host/latest/coverage.json": {**COVER, "now": "2027-01-16T14:20:00Z", "competitions": [{"code": "PL", "status": "LIVE", "void": [[1, "POSTPONED"]]}]}}
WORDS = {                                                               # what the host's files of one load say, and what each view then reads
    "the run before kick-off: postponed": ({**listed("host", 9, 5), **hour("host", "14:05"), **RUN_OFF}, OFF, "Postponed"),
    "the day's list: postponed": ({**listed("host", 9, 5), **hour("host", "14:05"), **DAY_OFF}, OFF, "Postponed"),
    "the hour's card: postponed": ({**listed("host", 9, 5), **hour("host", "14:05", status="postponed")}, OFF, "Postponed"),
    "the comparison: postponed": ({**listed("host", 14, 6, status="postponed"), **hour("host", "14:05")}, OFF, "Postponed"),
    "the comparison: held": ({**listed("host", 14, 6, mark="mismatch"), **hour("host", "14:05")}, HELD, HELD),
    "the hour's card: held": ({**listed("host", 9, 5), **hour("host", "14:05", mark="reversed")}, HELD, HELD),
    "both: held": ({**listed("host", 14, 6, mark="mismatch"), **hour("host", "14:05", mark="mismatch")}, HELD, HELD),
}
LISTS = {"coverage.json": COVER}                                        # the day's list, which every one of these loads carries


def dated(files, day):
    """The comparison and the card from a day's own folder."""
    return {n.replace("latest", day) if "coverage" not in n else n: d for n, d in files.items()}


def test_the_hosts_word_holds_on_the_laptops_rows_at_any_start(tmp_path):
    """Every order and case that 876 item 2(b) names, in both views: the same start and 30 and 90 minutes apart, postponed and
    held, the laptop's list made before the host's word and after it, with an hourly card of its own and without one."""
    cases = []
    for name, (host, view, board_) in WORDS.items():
        host = {**LISTS, **host}
        again = {**LISTS, **listed("host", 14, 32), **hour("host", "14:33")}                  # the host's later files list the game, unmarked
        moved = {**LISTS, **listed("host", 14, 32, 210), **hour("host", "14:33", 210)}        # and at another start, by the list and the card
        for apart in (0, 30, 90):
            for made in ((9, 20), (14, 30)):
                plain = {**LISTS, **listed("laptop", *made, apart)}
                lap = {**plain, **hour("laptop", "%02d:%02d" % (made[0], made[1] + 5), apart)}
                cases += [((name, apart, made), view, board_, steps, says) for steps, says in (
                    ([host, lap], (1, 1)), ([host, plain], (1, 1)),                          # the host's files, then the laptop's
                    ([host, lap, host], (1, 1, 1)), ([lap, host], (0, 1)), ([lap, host, lap], (0, 1, 1)),      # and the other way round
                    ([host, lap, again], (1, 1, 0)), ([host, again, lap], (1, 0, 0)),       # a later list of the host's lifts it, before or after
                    *([([host, moved, lap], (1, 0, 0))] if apart else []),                   # (at the word's own start, only one that names it)
                    ([host, {**LISTS, **listed("host", 9, 5)}, lap], (1, 1, 1)),             # an earlier one of its own does not,
                    ([host, dated({**LISTS, **listed("host", 9, 5)}, "2027-01-15"), lap], (1, 1, 1)), ([host, {**LISTS, **by_hand(listed("host", 9, 5))}, lap], (1, 1, 1)),
                    ([host, dated(lap, "2027-01-16")], (1, 1)),                               # from a day's folder, each of the two
                )]
    got = loads(tmp_path, *[c[3] for c in cases])
    for (what, view, board_, steps, says), seen in zip(cases, got):
        for n, (said, (m, b)) in enumerate(zip(says, seen)):
            at = (what, [sorted(f for f in s if f != "coverage.json") for s in steps], n)
            if said:
                assert view in m and "%" not in m and board_ in b and "61.2%" not in b, at
            else:
                assert "61.2%" in m and "61.2%" in b and HELD not in m + b and "ostponed" not in m + b, at
    assert len(cases) == 7 * 2 * (3 * 11 + 2)


def test_a_laptops_list_chosen_by_hand_keeps_the_hosts_word_too(tmp_path):
    """Its name says no folder, so only the same teams and start say whose game it is (any start is for the laptop's rows alone)."""
    hosts = {**LISTS, **WORDS["the run before kick-off: postponed"][0]}
    same, moved, later = loads(tmp_path, *[[hosts, listed("", h, m, apart, mid=71)] for h, m, apart in ((11, 20, 0), (11, 20, 30), (14, 30, 0))])
    assert OFF in same[1][0] and "%" not in same[1][0]
    assert OFF not in moved[1][0] and "61.2%" in moved[1][0]
    assert "61.2%" in later[1][0]                                       # made after the word, it lifts it as before: it could be the host's


def test_the_other_sports_keep_the_teams_and_the_start(tmp_path):
    """876 item 2(a): "For soccer alone". In another sport two games of one pair can stand a few hours apart."""
    def files(machine, mid, at, apart=0, **kw):
        start = (KO + timedelta(minutes=apart)).isoformat()
        return {f"{machine}/latest/window_24h.json": card(row(mid, "Aldmere", "Brackwell", start, comp="MLB", model=model(), **kw), at=at)}
    def lists(machine, mid, at, apart=0, **kw):       # and the Model tab, were the sport's model live
        doc = desk([game(mid, "Aldmere", "Brackwell", **GOOD, ko=KO + timedelta(minutes=apart), comp="MLB", mark=kw.get("prediction_withheld"))], at, sport="mlb")
        doc["predictions"][0]["status"] = kw.get("status", "scheduled")
        return {"host/latest/coverage.json": {**COVER, "competitions": [{"code": "MLB", "status": "LIVE"}]}, f"{machine}/latest/mlb.json": {**doc, "competition_code": "MLB"}}
    for word, text, view in ((dict(status="postponed"), "Postponed", "This game was postponed"), (dict(prediction_withheld="mismatch"), HELD, HELD)):
        got = loads(tmp_path, *[[{**files("host", 1, AT, **word), **lists("host", 1, AS_OF, **word)}, {**files("laptop", 71, TEN, apart), **lists("laptop", 71, AS_OF, apart)}]
                                for apart in (0, 30, 180)])
        assert [text in x[1][1] for x in got] == [True, False, False], word
        assert [view in x[1][0] for x in got] == [True, False, False] and ["%" in x[1][0] for x in got] == [False, True, True], word
        after = datetime(2027, 1, 16, 14, 30, tzinfo=timezone.utc)          # a later file of the laptop's lifts nothing that the host said
        (_, (m, b)), = loads(tmp_path, [{**files("host", 1, AT, **word), **lists("host", 1, AS_OF, **word)}, {**files("laptop", 71, "2027-01-16T14:31:00Z"), **lists("laptop", 71, after)}])
        assert text in b and view in m and "%" not in m, word


def test_any_start_is_for_these_two_teams_in_this_competition(tmp_path):
    """A cup tie of the same two clubs at the same ground is another game, and so is the return match."""
    lap = {**LISTS, **listed("laptop", 9, 20), **hour("laptop", "09:25")}
    tie = lambda comp, sides=("Aldmere", "Brackwell"), **kw: {**LISTS, **listed("host", 14, 6, 5 * 1440, comp=comp, sides=sides, name="soccer_X", mid=5, **kw)}       # noqa: E731
    cases = [(tie(c, s, **w), hit) for w in (dict(mark="mismatch"), dict(status="postponed"))
             for c, s, hit in (("PL", ("Aldmere", "Brackwell"), True), ("FAC", ("Aldmere", "Brackwell"), False), ("PL", ("Brackwell", "Aldmere"), False),
                               ("PL", ("Aldmere", "Corley"), False), ("PL", ("Corley", "Brackwell"), False))]
    run = {**listed("host", 9, 5, 5 * 1440, comp="FAC", mid=5), "host/latest/closing_SOCCER.json": {**found_off("2027-01-16T14:25:00Z")}}
    run["host/latest/closing_SOCCER.json"]["closing"] = {"family": "SOCCER", "called_off": [{"match_id": 5, "status": "POSTPONED"}]}
    cases.append(({**LISTS, **run}, False))                             # a run names the sport alone: the id says which competition
    for (host, hit), (_, (m, b)) in zip(cases, loads(tmp_path, *[[host, lap] for host, _ in cases])):
        assert (("61.2%" not in m) == hit) and (("61.2%" not in b) == hit), (host.keys(), hit)


def test_what_lifts_the_hosts_word_on_a_laptops_row(tmp_path):
    """A later list of the host's at any start; a later card where it lists the game at the start the word was said of, or at the
    row's, an hour either way; and at the row's own start only what names that start, as before: a game put off to another day is
    off today."""
    lap = lambda apart: {**LISTS, **listed("laptop", 9, 20, apart), **hour("laptop", "09:25", apart)}         # noqa: E731
    week = 7 * 1440
    for name, off in (("postponed", {**listed("host", 9, 5), **RUN_OFF}), ("held", listed("host", 14, 6, mark="mismatch"))):
        off = {**LISTS, **off, **hour("host", "14:05", mark="mismatch" if name == "held" else None)}
        cases = [(0, listed("host", 14, 30, week), True), (30, listed("host", 14, 30, week), False), (90, listed("host", 14, 30, week), False),
                 (30, listed("host", 9, 0, week), True),                # made before the word
                 (30, hour("host", "14:30", 180), True), (90, hour("host", "14:30", 180), True), (90, hour("host", "14:30", 30), False),
                 (90, hour("host", "14:30", 150), False), (90, hour("host", "14:30", 151), True), (90, hour("host", "14:30", 60), False),
                 (300, hour("host", "14:30", 61), True), (300, hour("host", "14:30", 60), False), (30, {**LISTS, **listed("laptop", 14, 30, 30)}, True)]
        for (apart, later, stays), seen in zip(cases, loads(tmp_path, *[[off, later, lap(apart)] for apart, later, _ in cases])):
            m, b = seen[2]
            assert ("61.2%" not in m) == stays and ("61.2%" not in b) == stays, (name, apart, list(later), stays)


def test_a_listing_withdrawn_beside_one_still_to_be_played_calls_nothing_off(tmp_path):
    """The provider's fixture came again under a new id: of the host's two rows one is withdrawn, and the game is on."""
    both_ = {**LISTS, **listed("host", 14, 6, status="stale_orphan")}
    other = listed("host", 14, 6, 90, mid=7)["host/latest/soccer_PL.json"]["predictions"]
    two = {**both_, "host/latest/soccer_PL.json": {**both_["host/latest/soccer_PL.json"], "predictions": both_["host/latest/soccer_PL.json"]["predictions"] + other}}
    lap = {**LISTS, **listed("laptop", 9, 20, 300), **hour("laptop", "09:25", 300)}
    (_, on), (_, off) = loads(tmp_path, [two, lap], [both_, lap])
    assert "61.2%" in on[0] and "61.2%" in on[1]
    assert "no forecast is shown" in off[0] and "No game is on the list loaded." in off[1]


def rows_of(one, *others):
    """The first file, with the other files' rows in it too."""
    (name, doc), = one.items()
    return {name: {**doc, "predictions": doc["predictions"] + [p for o in others for d in o.values() for p in d["predictions"]]}}


def test_of_the_hosts_games_the_word_is_of_the_one_it_names(tmp_path):
    """The run before kick-off names an id: the two teams and the start are those the host's own files gave it before the word."""
    dun = lambda m, h, k, **kw: listed(m, h, k, sides=("Dunmore", "Eastry"), **kw)                            # noqa: E731
    lap = {**LISTS, **rows_of(listed("laptop", 9, 20, 30), dun("laptop", 9, 20, apart=30, mid=72))}
    drawn = lambda seen: seen[-1][0].split(" ET ")[1:]         # a card each, by kick-off and then by name      # noqa: E731
    two = {**LISTS, **rows_of(dun("host", 9, 5, mid=2), listed("host", 9, 5)), **RUN_OFF}
    a, d = drawn(loads(tmp_path, [two, lap])[0])
    assert OFF in a and OFF not in d and "61.2%" in d
    # a start moved after the word, and a file of the laptop's chosen by hand, where that id is another game, say nothing of it
    hand = {**LISTS, **dun("", 14, 10, mid=1)}
    moved = hour("host", "14:30", 180)
    got = loads(tmp_path, [{**LISTS, **listed("host", 9, 5), **RUN_OFF}, moved, lap], [{**LISTS, **listed("host", 9, 5)}, hand, {**LISTS, **RUN_OFF}, lap])
    for seen in got:
        a, d = drawn(seen)
        assert OFF in a and OFF not in d and "61.2%" in d


def test_two_rows_of_one_file_and_two_words_at_other_starts(tmp_path):
    """The stricter of two rows in one file, and of two words that say the game is off the newer, without a withdrawn listing's."""
    at = lambda status=None, mark=None, apart=0, mid=1: listed("host", 14, 6, apart, status=status or "scheduled", mark=mark, mid=mid)            # noqa: E731
    lap = {**LISTS, **listed("laptop", 9, 20, 300), **hour("laptop", "09:25", 300)}
    off = lambda h, m, status, apart: {**LISTS, **listed("host", h, m, apart, status=status)}                 # noqa: E731
    cases = [([{**LISTS, **rows_of(at(mark="mismatch"), at(apart=90, mid=7))}], HELD, HELD),
             ([{**LISTS, **rows_of(at("stale_orphan"), at("postponed", apart=90, mid=7))}], "This game was postponed", "Postponed"),
             ([{**LISTS, **rows_of(at("postponed"), at("stale_orphan", apart=90, mid=7))}], "This game was postponed", "Postponed"),
             ([off(9, 5, "postponed", 0), off(14, 6, "cancelled", 90)], "This game was called off", "Called off"),
             ([off(14, 6, "cancelled", 90), off(9, 5, "postponed", 0)], "This game was called off", "Called off"),
             ([{**LISTS, **listed("host", 14, 6, mark="mismatch"), **RUN_OFF}], OFF, "Postponed")]            # marked, then found off
    for (steps, view, board_), seen in zip(cases, loads(tmp_path, *[[*s, lap] for s, _, _ in cases])):
        m, b = seen[-1]
        assert view in m and "%" not in m and board_ in b and "61.2%" not in b, (view, board_, m, b)


def by_hand(files):
    """The same files chosen by hand: their names say no folder."""
    return {n.split("/")[-1]: d for n, d in files.items()}


def test_a_file_chosen_by_hand_is_the_hosts_where_it_says_what_a_file_of_the_hosts_said(tmp_path):
    """Its name does not say whose it is. One with the host's number, teams and start is; any other may be the laptop's, and lifts
    nothing on a laptop's row at another start."""
    lap = {**LISTS, **listed("laptop", 9, 20, 30), **hour("laptop", "09:25", 30)}
    for off in ({**listed("host", 9, 5), **RUN_OFF}, listed("host", 14, 6, mark="mismatch")):
        for by, stays in ((by_hand(listed("laptop", 14, 30, 30)), True), (by_hand(hour("laptop", "14:30")), True), (by_hand(listed("host", 14, 30, 30)), True),
                          (by_hand(hour("host", "14:30")), False), (by_hand(listed("host", 14, 30)), False), (listed("host", 14, 30, 30), False), (hour("host", "14:30"), False)):
            m, b = loads(tmp_path, [{**LISTS, **off}, {**LISTS, **by}, lap])[0][-1]
            assert ("61.2%" not in m) == stays and ("61.2%" not in b) == stays, (stays, by)


def test_a_list_of_the_day_chosen_by_hand_gives_an_id_no_teams(tmp_path):
    """The laptop's own list of the day by hand: its number is another game at the host, and that game is on."""
    dun = lambda m, h, k, **kw: listed(m, h, k, sides=("Dunmore", "Eastry"), **kw)                            # noqa: E731
    hosts = {**LISTS, **rows_of(listed("host", 9, 5), dun("host", 9, 5, mid=71))}
    lap = {**LISTS, **rows_of(listed("laptop", 9, 20), dun("laptop", 9, 20, mid=72))}
    void = {"coverage.json": {**DAY_OFF["host/latest/coverage.json"], "competitions": [{"code": "PL", "status": "LIVE", "void": [[71, "POSTPONED"]]}]}}
    cards = loads(tmp_path, [hosts, void, lap])[0][-1][0].split(" ET ")[1:]
    assert len(cards) == 2 and all("61.2%" in c and "ostponed" not in c for c in cards)


def test_the_hosts_own_rows_take_a_file_chosen_by_hand_as_they_did(tmp_path):
    """A later file of the host's, by the button, takes the place of what one chosen by hand said of the same listing."""
    hand = by_hand(hour("host", "10:05", 90, mark="mismatch"))
    hosts = {**LISTS, **listed("host", 9, 5), **hour("host", "14:05", 90)}
    (held, _), (m, b) = loads(tmp_path, [{**LISTS, **listed("host", 9, 5, 90), **hand}, hosts])[0]
    assert HELD in held and HELD not in m and "61.2%" in m and "61.2%" in b


def test_a_row_of_the_hosts_beside_the_laptops_keeps_its_own_rule(tmp_path):
    """Where the files loaded hold both machines' rows of one game, the one shown says which rule it is."""
    word = {**LISTS, **listed("host", 14, 20, 90, mark="mismatch", mid=7)}                                    # of the host's other listing of the game
    both_ = {**LISTS, **listed("host", 14, 6), **listed("laptop", 15, 10)}                                    # the laptop's was made after the start
    alone = {**LISTS, **listed("laptop", 14, 6)}
    (_, (shown, _)), (_, (lap, _)) = loads(tmp_path, [word, both_], [word, alone], now="2027-01-16T15:20:00Z")
    assert "61.2%" in shown and HELD not in shown and HELD in lap and "%" not in lap


def test_a_card_chosen_by_hand_goes_by_the_hosts_list_beside_it(tmp_path):
    """The host's list loaded shows the game under the card's id, so the id is the host's, though a newer list had moved it."""
    steps = [{**LISTS, **listed("host", 9, 5)}, {**LISTS, **listed("host", 14, 6, 90), **RUN_OFF}]
    hand = lambda mid: {"window_24h.json": card(row(mid, "Aldmere", "Brackwell", "2027-01-16T15:00:00", model=model(), **PRICED), at=AT)}         # noqa: E731
    its, other = loads(tmp_path, *[[*steps, {**LISTS, **listed("host", 9, 5), **hand(mid)}] for mid in (1, 71)])
    assert "Postponed" in its[-1][1] and "Postponed" not in other[-1][1]


def voids(*off, comp="PL", at="14:20"):
    """The host's list of the day, which counts these listings as no game."""
    return {"host/latest/coverage.json": {**COVER, "now": f"2027-01-16T{at}:00Z", "competitions": [{"code": comp, "status": "LIVE", "void": [list(x) for x in off]}]}}


def run_of(mid, status="POSTPONED", machine="host", at="14:25"):
    return {f"{machine}/latest/closing_SOCCER.json": {**found_off(f"2027-01-16T{at}:00Z"), "closing": {"family": "SOCCER", "called_off": [{"match_id": mid, "status": status}]}}}


def test_a_withdrawn_listing_whose_game_came_again_takes_no_row_away(tmp_path):
    """The provider's fixture came again under a new id. The day's list is made after the comparison, and counts the old listing as
    no game. The game is on, unless the host says so of the new one too."""
    old, new = listed("host", 9, 5), lambda apart=0, h=9, **kw: listed("host", h, 5, apart, mid=7, **kw)         # noqa: E731
    gone, on, off, stale = "no longer listed", "61.2%", "ostponed", voids((1, "STALE_ORPHAN"))
    cases = [(rows_of(old, new()), stale, on, on), (rows_of(old, new(90)), stale, gone, on),        # at its own start, only what names that start lifts it
             (rows_of(old, new()), voids((1, "POSTPONED")), off, off),                             # a word that the game itself is off holds
             (rows_of(old, new()), voids((1, "STALE_ORPHAN"), (7, "STALE_ORPHAN")), gone, gone), (rows_of(old, new()), voids((1, "STALE_ORPHAN"), (7, "POSTPONED")), off, off),
             (rows_of(old, new()), {**stale, **run_of(7)}, off, off), (rows_of(old, new(status="postponed")), stale, gone, gone), (old, stale, gone, gone),
             (rows_of(old, new(sides=("Aldmere", "Corley"))), stale, gone, gone), (rows_of(old, new(sides=("Corley", "Brackwell"))), stale, gone, gone),
             (rows_of(old, new(comp="FAC")), stale, gone, gone), (rows_of(old, new()), {**stale, **run_of(7, at="08:00")}, on, on),
             (rows_of(old, new()), {**stale, "closing_SOCCER.json": run_of(5)["host/latest/closing_SOCCER.json"]}, on, on)]
    for apart in (0, 30, 300):
        lap = {**LISTS, **listed("laptop", 9, 20, apart), **hour("laptop", "09:25", apart)}
        for (doc, word, same, moved), seen in zip(cases, loads(tmp_path, *[[{**doc, **word}, lap] for doc, word, _, _ in cases])):
            (m, b), says = seen[-1], moved if apart else same
            assert says in m and (says in b if says != gone else "No game is on the list loaded." in b), (apart, says, list(word), m, b)
    lap = {**LISTS, **listed("laptop", 9, 20), **hour("laptop", "09:25")}
    earlier = [{**LISTS, **new(h=8)}, {**old, **stale}]                      # the other listing was there before, and is gone from the newer list
    by_card = [{**old, **hour("host", "14:05", mid=7), **stale}]             # and here the card alone has it
    hand = [{**old, **stale}, {**LISTS, **by_hand(listed("laptop", 14, 30))}]                                  # that other number is the laptop's own
    own = {**lap, **{"laptop/latest/coverage.json": voids((7, "POSTPONED"))["host/latest/coverage.json"]}}    # and so is the number this list names
    own.pop("coverage.json")
    far = [{**old, **hour("host", "14:05", 90, mid=7), **stale}]             # a card lifts within an hour of the two starts alone
    back = [{**old, **stale}, {**LISTS, **listed("host", 14, 32, 10)}]        # the same number again, ten minutes on: as for any other word
    at = lambda apart: {**LISTS, **listed("laptop", 9, 20, apart), **hour("laptop", "09:25", apart)}          # noqa: E731
    got = [x[-1] for x in loads(tmp_path, [*earlier, lap], [*hand, at(30)], [*far, at(300)], [*back, lap], [*by_card, lap], [{**rows_of(old, new()), **stale}, own], [*far, at(30)], [*back, at(10)])]
    assert all(gone in m and "No game is on the list loaded." in b for m, b in got[:4]), got[:4]
    assert all(on in m and on in b for m, b in got[4:]), got[4:]


def test_a_listing_withdrawn_says_nothing_of_a_mark(tmp_path):
    """The marked listing is withdrawn and another one is on: no later file says that the mark is gone."""
    for new in (0, 30):
        host = {**LISTS, **rows_of(listed("host", 9, 5, mark="mismatch"), listed("host", 9, 5, new, mid=7)), **voids((1, "STALE_ORPHAN"))}
        for apart in (30, 90):
            lap = {**LISTS, **listed("laptop", 9, 20, apart), **hour("laptop", "09:25", apart)}
            later = {**LISTS, **listed("host", 14, 32, new, mid=7)}
            (_, held), (_, _, on) = loads(tmp_path, [host, lap], [host, later, lap])
            assert HELD in held[0] and "%" not in held[0] and HELD in held[1], (new, apart)
            assert "61.2%" in on[0] and "61.2%" in on[1], (new, apart)


def test_a_word_keeps_the_start_it_was_said_of(tmp_path):
    """The host's card, made after the run and at the start that the run spoke of, stands in front of the list that said it first."""
    steps = [{**LISTS, **listed("host", 8, 0)}, {**LISTS, **listed("host", 9, 5, 90), **RUN_OFF}, {**LISTS, **listed("host", 9, 5, 90), **hour("host", "14:30", 90)}]
    (_, _, _, (m, b)), = loads(tmp_path, [*steps, {**LISTS, **listed("laptop", 9, 20), **hour("laptop", "09:25")}])
    assert "61.2%" in m and "61.2%" in b                                     # said of 4:30 PM's, and lifted there
    # the same where the newer card was loaded before the list that names the game
    steps = [{**LISTS, **listed("host", 8, 0, 90)}, {**LISTS, **hour("host", "14:30")}, {**LISTS, **listed("host", 9, 5), **RUN_OFF}]
    for apart in (0, 90):
        m, b = loads(tmp_path, [*steps, {**LISTS, **listed("laptop", 9, 20, apart), **hour("laptop", "09:25", apart)}])[0][-1]
        assert "61.2%" in m and "61.2%" in b, apart
    # the same where a later list takes the place of the one that named the game
    for word in (RUN_OFF, DAY_OFF):
        steps = [{**LISTS, **listed("host", 8, 0)}, {**LISTS, **listed("host", 9, 5, 150), **word}, {**LISTS, **listed("host", 14, 32, 150)}]
        for n, shown in ((2, False), (3, True)):
            for apart in (0, 150):
                lap = {**LISTS, **listed("laptop", 9, 20, apart), **hour("laptop", "09:25", apart)}
                m, b = loads(tmp_path, [*steps[:n], lap])[0][-1]
                if shown or apart:                                                   # (at the old start the word is another start's, which nothing lifted)
                    assert ("61.2%" in m, "61.2%" in b) == (shown, shown), (list(word), n, apart)


def test_a_list_by_hand_with_the_hosts_card_beside_it_lifts_as_it_did_alone(tmp_path):
    """The card by the button says the same listing: number, teams and start. So the list is the host's."""
    off = {**LISTS, **listed("host", 14, 6, mark="mismatch")}
    lap = {**LISTS, **listed("laptop", 9, 20, 30), **hour("laptop", "09:25", 30)}
    before, by, after = hour("host", "14:07", 210), {**LISTS, **by_hand(listed("host", 14, 32, 210))}, hour("host", "14:33", 210)
    got = loads(tmp_path, [off, before, by, lap], [off, before, by, after, lap], [off, by, after, lap], [off, by, lap])
    assert ["61.2%" in x[-1][0] and "61.2%" in x[-1][1] for x in got] == [True, True, True, False]


def test_a_card_by_hand_with_two_rows_of_one_game_goes_by_its_own_words(tmp_path):
    """One listing was called off and the other is on. Such a card names no machine, so a number does not say which of its rows is meant."""
    one, new = listed("host", 9, 0), listed("host", 9, 5, mid=7)
    run = {"host/latest/closing_SOCCER.json": {**RUN_OFF["host/latest/closing_SOCCER.json"], "predictions": new["host/latest/soccer_PL.json"]["predictions"],
                                               "closing": {"family": "SOCCER", "called_off": [{"match_id": 1, "status": "CANCELLED"}]}}}
    (name, off), (_, on) = (*by_hand(hour("host", "14:05", status="cancelled")).items(), *hour("host", "14:05", mid=7).items())
    rows = lambda x: [s.split(" Competition ")[0] + " " + s for s in x.split("Start 10:00 AM ET")[1:]]                          # noqa: E731
    both_ = {**LISTS, **rows_of(one, new)}
    first, (_, second) = loads(tmp_path, [{**LISTS, **one}, {**LISTS, **new, **run}, {name: {**off, "fixtures": off["fixtures"] + on["fixtures"]}}],
                               [{**both_, **voids((1, "POSTPONED"))}, {name: {**on, "fixtures": hour("host", "14:05")["host/latest/window_24h.json"]["fixtures"] + on["fixtures"]}}])
    assert ["Called off" in r for r in rows(first[-1][1])] == [True, False] and ["61.2%" in r for r in rows(first[-1][1])] == [False, True]
    assert "61.2%" in rows(second[1])[1]


def test_an_older_list_of_the_hosts_changes_nothing_that_a_newer_one_said(tmp_path):
    lap = {**LISTS, **listed("laptop", 9, 20, 300), **hour("laptop", "09:25", 300)}
    held = {**LISTS, **listed("host", 9, 5, mark="mismatch")}
    on = {**LISTS, **listed("host", 14, 32, 90), **hour("host", "14:33", 90)}                                 # a later list lifts it at any start
    first = {**LISTS, **listed("host", 8, 0, 90)}
    got = loads(tmp_path, [held, on, lap], [first, held, on, lap], [held, on, first, lap],
                [{**LISTS, **listed("host", 14, 20, 90)}, {**LISTS, **listed("host", 14, 30, mark="mismatch")}, first, hour("host", "14:33", 90), lap])
    assert ["61.2%" in x[-1][0] and "61.2%" in x[-1][1] for x in got] == [True, True, True, False]
    # where the card has lifted what the list beside it said, the list does not say it again
    card_on = [{**LISTS, **listed("host", 14, 6, mark="mismatch")}, hour("host", "14:33")], [{**LISTS, **listed("host", 14, 6, status="postponed")}, hour("host", "14:33")]
    by = [[{**LISTS, **by_hand(listed("host", 14, 6, **kw))}, by_hand(hour("host", "14:33"))] for kw in (dict(mark="mismatch"), dict(status="postponed"))]
    for x in loads(tmp_path, *[[*s, lap] for s in (*card_on, *by)]):
        assert "61.2%" in x[-1][0] and "61.2%" in x[-1][1]


def test_what_the_hosts_files_chosen_by_hand_said_holds_too(tmp_path):
    """A mark or a status that such a file gives with the teams, and a run before kick-off, which is the host's alone."""
    lap = {**LISTS, **listed("laptop", 9, 20, 30), **hour("laptop", "09:25", 30)}
    cases = [(by_hand(listed("host", 14, 6, mark="mismatch")), HELD), (by_hand(listed("host", 14, 6, status="postponed")), "ostponed"),
             (by_hand(hour("host", "14:05", mark="mismatch")), HELD), (by_hand(RUN_OFF), "ostponed")]
    for (hand, says), x in zip(cases, loads(tmp_path, *[[{**LISTS, **listed("host", 9, 5)}, {**LISTS, **hand}, lap] for hand, _ in cases])):
        assert says in x[-1][0] and "%" not in x[-1][0] and says in x[-1][1], (hand.keys(), says)
    for (hand, says), x in zip(cases[:3], loads(tmp_path, *[[{**LISTS, **hand}, lap] for hand, _ in cases[:3]])):         # with no file by the button
        assert says in x[-1][0] and "%" not in x[-1][0] and says in x[-1][1], (hand.keys(), says)
    # the day's list, by hand and then by the button; and all of the host's by hand, its own card with them
    day = by_hand(DAY_OFF)
    (m, b), (_, own) = (x[-1] for x in loads(tmp_path, [{**LISTS, **listed("host", 9, 5)}, day, DAY_OFF, lap], [{**by_hand(listed("host", 9, 5)), **day, **by_hand(hour("host", "14:05"))}]))
    assert "ostponed" in m and "ostponed" in b and "Postponed" in own


def test_the_laptops_own_run_names_no_game_of_the_hosts(tmp_path):
    hosts = {**LISTS, **listed("host", 9, 5), **hour("host", "14:05")}
    (_, (m, b)), = loads(tmp_path, [{**LISTS, **listed("laptop", 9, 20), **run_of(1, machine="laptop")}, hosts])
    assert "61.2%" in m and "61.2%" in b and "ostponed" not in m + b


def test_the_hosts_word_stands_on_a_laptops_list_made_after_the_start(tmp_path):
    for word, says in ((RUN_OFF, OFF), ({}, HELD)):
        host = {**LISTS, **listed("host", 14, 6, mark=None if word else "mismatch"), **word}
        (_, (m, _)), = loads(tmp_path, [host, {**LISTS, **listed("laptop", 15, 40, 30)}], now="2027-01-16T15:45:00Z")
        assert says in m and "%" not in m


def test_the_next_day_and_the_other_competitions_of_soccer(tmp_path):
    """The Model tab has no card for another day or for a competition with no live model; the board's card of the laptop's has both."""
    for apart, comp in ((1440, "PL"), (30, "ELC"), (0, "ELC")):
        for word, says in ((dict(status="postponed"), "Postponed"), (dict(mark="mismatch"), HELD)):
            one = {**LISTS, **listed("host", 14, 6, comp=comp, **word)}
            (_, (m, b)), = loads(tmp_path, [one, {**LISTS, **listed("laptop", 9, 20, apart, comp=comp), **hour("laptop", "09:25", apart, comp=comp, family="SOCCER")}])
            assert says in b and "61.2%" not in b and "%" not in m, (apart, comp, says)


def test_in_the_other_sports_a_run_reaches_the_laptops_row_at_the_same_start_alone(tmp_path):
    """And a pair's second game of the day is another game, whichever of the two is off."""
    def doc(machine, *games):
        d = desk([game(mid, "Aldmere", "Brackwell", **GOOD, ko=KO + timedelta(minutes=apart), comp="MLB") for mid, apart in games], sport="mlb")
        return {f"{machine}/latest/mlb.json": {**d, "competition_code": "MLB"}}
    cover = {**DAY_OFF["host/latest/coverage.json"], "competitions": [{"code": "MLB", "status": "LIVE"}]}
    run = {"host/latest/closing_MLB.json": {**found_off("2027-01-16T14:25:00Z"), "closing": {"family": "MLB", "called_off": [{"match_id": 1, "status": "POSTPONED"}]}}}
    day = {"host/latest/coverage.json": {**cover, "competitions": [{"code": "MLB", "status": "LIVE", "void": [[1, "STALE_ORPHAN"]]}]}}
    for off, word in ((run, "This game was postponed"), (day, "no longer listed")):
        for apart, hit in ((0, True), (30, False)):
            m = loads(tmp_path, [{"host/latest/coverage.json": cover, **doc("host", (1, 0), (2, 240)), **off}, {"laptop/latest/coverage.json": cover, **doc("laptop", (71, apart), (72, 240))}])[0][-1][0]
            first, second = m.split(" ET ")[1:3]
            assert (word in first) == hit and ("61.2%" in first) != hit and "61.2%" in second, (word, apart)
    # the laptop's card may give the game two rows: the word is on both
    slate = card(*[row(mid, "Aldmere", "Brackwell", "2027-01-16T15:00:00", comp="MLB") for mid in (71, 73)], at="2027-01-16T09:25:00.000000Z")
    (_, (_, b)), = loads(tmp_path, [{"host/latest/coverage.json": cover, **doc("host", (1, 0)), **run}, {"laptop/latest/window_24h.json": slate}])
    assert b.count("Postponed") == 2
    # the laptop runs baseball's own run before kick-off, so one chosen by hand may be the laptop's, and its number another game
    (_, _, (m, _)), = loads(tmp_path, [{"host/latest/coverage.json": cover, **doc("host", (1, 0), (2, 240))}, {"coverage.json": cover, **by_hand(run)}, {"laptop/latest/coverage.json": cover, **doc("laptop", (71, 0), (72, 240))}])
    assert "ostponed" not in m and m.count("61.2%") >= 2


def test_the_laptops_own_list_of_games_names_no_game_of_the_hosts(tmp_path):
    """The day's list names a game by an id alone, and each machine has its own ids."""
    day = DAY_OFF["host/latest/coverage.json"]
    hosts, laps = {**LISTS, **listed("host", 9, 5), **hour("host", "14:05")}, {**listed("laptop", 9, 20), **hour("laptop", "14:10")}
    own, the_hosts = loads(tmp_path, [hosts, {**laps, "laptop/latest/coverage.json": day}], [hosts, {**laps, "host/latest/coverage.json": day}])
    assert all("61.2%" in x and "ostponed" not in x for x in own[1])
    assert all("61.2%" not in x and "ostponed" in x for x in the_hosts[1])


def test_the_hosts_own_rows_go_by_what_they_did(tmp_path):
    """The run before kick-off calls off one listing of a game, by its id; a row of the host's under another id is not touched."""
    other = {**LISTS, **listed("host", 9, 5, mid=7), **hour("host", "14:05", mid=7)}
    hosts = {**LISTS, **listed("host", 9, 4), **RUN_OFF}
    (_, (m, b)), = loads(tmp_path, [hosts, other])
    assert "61.2%" in m and "61.2%" in b and "ostponed" not in m + b


def test_a_cards_word_counts_for_its_own_two_teams_alone(tmp_path):
    """Two machines give one id to two games, and a card chosen by hand carries no folder: the names decide."""
    other = pl(home="Corley", away="Dunmore", status="postponed", model=None)
    m, b = both(tmp_path, [(other, "")], [compared(9, 5)])
    assert "61.2%" in m and OFF not in m and "Corley v Dunmore Postponed" in b
    m, b = both(tmp_path, [(pl(), HOST), (pl(TEN, home="Corley", away="Dunmore", model=None), "")], [compared(9, 5), found_off("2027-01-16T14:20:00Z")])
    assert OFF not in b and "Postponed" not in b                       # the run before kick-off names an id of the host's, and no team
    m, b = both(tmp_path, [(pl(), "")], [compared(9, 5), found_off("2027-01-16T14:20:00Z")])
    assert OFF in m and "Postponed" in b                               # the host's own card chosen by hand: its game under that id is this one


@pytest.mark.parametrize("cards,docs,cover,off", [
    ([AT], [(9, 5), "14:10", (14, 20)], None, None),                   # a later comparison lifts it, on both
    ([AT], [(9, 5), "14:10", "14:20 CANCELLED"], None, "called off"),   # the newest of two words, on both
    ([AT], [(5, 0)], "07:20", None),                                   # the day's list says postponed, the hour's card lists it again
    ([TEN], [(9, 5), "14:10"], None, "postponed"),
])
def test_both_views_go_by_the_newest_word_on_a_game_called_off(tmp_path, cards, docs, cover, off):
    files = [compared(*d) if isinstance(d, tuple) else found_off(f"2027-01-16T{d[:5]}:00Z", d[6:] or "POSTPONED") for d in docs]
    lists = COVER if cover is None else {**COVER, "now": f"2027-01-16T{cover}:00Z", "competitions": [{"code": "PL", "status": "LIVE", "void": [[1, "POSTPONED"]]}]}
    m, b = both(tmp_path, [(pl(at), HOST) for at in cards], files, lists)
    if off is None:
        assert "61.2%" in m and "61.2%" in b and "Postponed" not in b and "no forecast is shown" not in m
    else:
        assert f"This game was {off}, so no forecast is shown." in m and off.capitalize() in b and "%" not in m


def test_a_card_that_lists_the_game_at_another_start_lifts_nothing_said_of_the_old_one(tmp_path):
    new = pl(start="2027-01-16T17:30:00")
    for cards_, docs in (([(new, HOST)], [compared(9, 5), found_off("2027-01-16T13:10:00Z")]),
                         ([(pl(TEN, status="postponed", model=None), HOST), (new, HOST)], [compared(9, 5)])):
        assert OFF in both(tmp_path, cards_, docs)[0]


def test_a_game_on_another_day_than_the_list_of_live_models_has_no_forecast_here(tmp_path):
    """834 item 3(18): "the rows the Model view's rule would show"; 852 item 1(a): "A game whose kick-off's New York date is not
    the loaded list's date has no card"."""
    note = ("The list of live models loaded is for Saturday, January 16. It speaks for that day alone, so the forecast of a game of "
            "the Premier League on another day is not shown or counted.")
    sunday = row(2, "Corley", "Dunmore", "2027-01-17T12:30:00", **PRICED, model=model())
    cells, _, top, _ = board(tmp_path, row(1, "Aldmere", "Brackwell", "2027-01-16T17:30:00", **PRICED, model=model()), sunday)
    assert "61.2%" in cells[1][2] and "61.2%" not in cells[2][2] and "1 with a model forecast" in top and note in top
    late = row(3, "Eastry", "Fenwick", "2027-01-17T04:59:00", **PRICED, model=model())        # 11:59 p.m. in New York is still the day
    cells, _, top, _ = board(tmp_path, late)
    assert "61.2%" in cells[3][2] and "another day" not in top


def test_a_college_game_with_no_time_yet_is_given_none(tmp_path):
    """The provider's "to be decided" is midnight in New York: no evening before, and never "Started"."""
    tbd = dict(comp="NCAA", family="NCAAF")
    cells, groups, _, _ = board(tmp_path, row(1, "A", "B", "2027-01-16T04:00:00", **tbd), row(2, "C", "D", "2027-01-16T17:00:00", **tbd),
                                row(3, "E", "F", "2027-01-16T04:00:00"))
    assert [cells[i][0] for i in (1, 2, 3)] == ["Time to be confirmed", "12:00 PM ET", "Started 11:00 PM ET"]
    assert groups[-1] == "Time to be confirmed · North America 1 game"


def test_before_five_in_the_morning_a_list_of_the_day_before_says_so(tmp_path):
    rows = [row(1, "A", "B", "2027-01-16T15:00:00"), row(2, "C", "D", "2027-01-17T00:00:00")]
    _, groups, top, _ = board(tmp_path, *rows, now="2027-01-17T05:30:00Z")                    # Sunday, 12:30 a.m.
    assert top.startswith("Updated Sat, Jan 16, 9:05 AM ET")
    assert groups == ["Saturday · North America 1 game, 10:00 AM ET", "Tonight · North America 1 game, 7:00 PM ET"]
    _, groups, top, _ = board(tmp_path, *rows, now="2027-01-17T04:30:00Z")                    # Saturday, 11:30 p.m.
    assert top.startswith("Updated 9:05 AM ET") and groups[0].startswith("This morning")


def test_the_counts_are_of_the_rows_shown_and_never_the_cards_own(tmp_path):
    rows = [row(1, "A", "B", "2027-01-17T00:00:00"), row(2, "C", "D", "2027-01-17T00:00:00", stamp=None),
            row(3, "E", "F", "2027-01-17T00:00:00", "NCAA", family="NCAAF", stamp="2027-01-14T00:00:00", kalshi=None),
            row(4, "G", "H", "2027-01-16T17:30:00", "PL", books=(.5, .3, .2), kalshi=(.5, .3, .2), model=model()),
            row(5, "I", "J", "2027-01-16T17:30:00", "SA", family="SOCCER", books=None, kalshi=None)]
    _, _, top, out = board(tmp_path, *rows)
    assert top == ("Updated 9:05 AM ET 5 games in the next 24 hours 1 with a model forecast 4 competitions 3 sports "
                   "3 with a price on Kalshi, a market where people trade on the result 4 with bookmaker prices "
                   "1 with bookmaker prices more than 24 hours old when this list was made 1 with bookmaker prices whose update time is unknown")
    for n in ("999", "888", "777", "666"):
        assert n not in out


def test_a_price_with_no_stamp_says_when_we_read_it_one_tap_away(tmp_path):
    cells = board(tmp_path, row(1, "A", "B", "2027-01-17T00:00:00", stamp=None))[0]
    assert "We last fetched these at Sat, Jan 16, 9:02 AM ET; the bookmakers' own update time is not recorded for them." in cells[1][2]
    assert cells[1][7] == "Update time unknown"


def test_no_card_a_bad_card_and_an_empty_one_say_so(tmp_path):
    assert words.shown(draw(tmp_path, None)) == "The list of games could not be read."
    html = _cockpit()
    assert words.shown(page(tmp_path, 'say(bdHTML({doc:null,bad:false},0))', stubs=_fn(html, "kalNormalize"))) == "No list of games is loaded yet."
    assert words.shown(draw(tmp_path, card())) == "Updated 9:05 AM ET No game is on the list loaded."


# ----------------------------------------------------------------------------------------- names, words, the fence, the writer

def test_every_competition_a_card_can_carry_has_a_declared_name(tmp_path):
    from src.adapters import api_american_football, api_basketball, api_football, kalshi_tennis, mlb_stats_api
    from src.walters import intl_inventory
    codes = (set(api_football._CODE_TO_LEAGUE_ID) | set(api_football._CODE_TO_META) | set(intl_inventory.INTL_CODES) | set(api_american_football._CODE_TO_LEAGUE)
             | set(api_basketball._COMPETITIONS) | set(mlb_stats_api._COMPETITIONS) | set(kalshi_tennis.SERIES_TITLE) | {"NHL"})
    names = page(tmp_path, "say([BOARD_COMPETITIONS,Object.keys(MODEL_COMPETITIONS).map(k=>[k,MODEL_COMPETITIONS[k].name])])")
    assert not codes - set(names[0]), sorted(codes - set(names[0]))
    assert all(names[0][k]["name"] == n for k, n in names[1])                                # one name for one competition, on both views
    assert {k for k, c in names[0].items() if not c["books"]} == {"NBA", "NCAAMB", "ATP", "WTA"}
    assert {names[0][c]["name"] for c in ("NHL", "NFL", "NBA", "MLB")} == {"NHL", "NFL", "NBA", "MLB"}      # (16): "the names a fan uses"
    by_name = {}
    for k, c in names[0].items():
        by_name.setdefault(c["name"], set()).add(k)
    assert [v for v in by_name.values() if len(v) > 1] == [{"UEL", "EL"}]                    # one competition under its two codes


def test_the_age_and_the_parts_of_the_day_are_the_ruled_ones(tmp_path):
    old, parts, fresh = page(tmp_path, "say([BOARD_OLD_H,BOARD_DAY_PARTS,BOARD_FRESH_H])")
    assert old == close.STALE_BOOK_H == 24 and parts == [["This morning", 5, 12], ["This afternoon", 12, 17], ["Tonight", 17, 29]] and fresh == 4


def everything(tmp_path):
    rows = [row(i, f"Aldmere {i}", f"Brackwell {i}", "2027-01-17T00:00:00", **k) for i, k in enumerate([
        dict(), dict(stamp=None), dict(stamp="2027-01-13T00:00:00"), dict(books=None), dict(kalshi=None), dict(books=None, close_unpriced={"books_quoted": 2, "missing": {}}),
        dict(books=None, comp="NBA"), dict(comp="ZZZ"), dict(status="postponed"), dict(status="cancelled"), dict(status="settled_scalar"), dict(books=(.5, .5)),
        dict(comp="PL", books=(.5, .3, .2), kalshi=(.5, .3, .2), model=model()), dict(comp="PL", books=(.5, .3, .2), prediction_withheld="reversed"),
        dict(comp="MLB", time_flag="marker_time_flag")], 1)]
    rows[0]["market"]["bookmaker_count"] = 1
    return card(*rows)


def test_the_words_are_a_fans(tmp_path):
    for kw in (dict(), dict(cover=None), dict(cover={"date": None, "competitions": []})):
        text = words.shown(draw(tmp_path, everything(tmp_path), **kw))
        assert words.offences(text) == [] and text.count(words.GLOSS) == 1 and text.index(words.GLOSS) - text.index("Kalshi") < 10      # (23)
        assert "marker" not in text.lower()
    assert "One bookmaker, its margin removed" in text
    assert words.offences(words.shown(re.search(r'<div id="boardView".*?</div></div>', _cockpit(), re.S).group(0))) == []


def test_the_board_reads_named_fields_alone_and_writes_nothing(tmp_path):
    html = _cockpit()
    src = html[html.index("// THE LIVE BOARD (#1266; ARCHITECT"):html.index("function setTab(mode){")]
    code = re.sub(r"//.*", "", src)
    assert not re.search(r"localStorage|saveLedger|loadLedger|gradeLedger|storeSet|window\.storage|sendPrompt|sampleNS|\brows\b\s*=[^>=]|fetch\(|ghCall|callTool", code)
    for key in ("qb_news", "player", "_names", "units", "value_shadow", "desk_venue", "kalshi_legs", "exec_cost", "kalshi_bid", "kalshi_ask", "venue_flag", "edge_pp",
                "quarantine", "line_move", "late_news", "candidate", "v23", "ledger", "stake", "model_version", "source_file", "receipts", "with_model", "home_score", "JSON.stringify"):
        assert key not in code, key
    # every key the view does not name changes nothing in it
    doc = everything(tmp_path)
    noisy = copy.deepcopy(doc)
    for r in noisy["fixtures"]:
        r.update(desk_venue={"eligible": True, "reason": "marker"}, quarantine=True, edge_pp=99.9, venue_flag="marker", line_move={"marker": 1}, late_news_flag="marker",
                 kalshi_legs={"HOME": {"ticker": "marker"}}, kalshi_bid=.11, exec_cost_taker=.12, home_score=9, away_score=8, tier="marker")
        if r["model"]:
            r["model"].update(candidate_probabilities={"HOME": .999}, v23_probabilities={"HOME": .998}, tier="marker")
    assert draw(tmp_path, noisy) == draw(tmp_path, doc)


def test_the_card_as_its_own_writer_makes_it(tmp_path, monkeypatch):
    """The names this view reads are the names window.build_card writes (law 1), on a stored game with books and Kalshi.
    On a database file of its own: rows left in the shared one break the cup tests, which run later and add their own."""
    fresh(tmp_path / "card.db", monkeypatch)
    seeded = seed()
    exports = tmp_path / "exports"
    exports.mkdir()
    _exports(exports, seeded)
    doc = json.loads(json.dumps(window.build_card(now=CARD_NOW, hours=24, export_dir=str(exports))))
    doc["fixtures"] = [f for f in doc["fixtures"] if f["match_id"] in seeded.values()]
    for f in doc["fixtures"]:
        assert set(row(1, "A", "B", "2027-01-17T00:00:00")) <= set(f) and set(model()) - {"p"} <= set(f["model"])
        assert set(row(1, "A", "B", "x")["market"]) <= set(f["market"])
    at = (CARD_NOW + timedelta(minutes=5)).isoformat() + "Z"
    cells, groups, top, _ = board(tmp_path, *doc["fixtures"], at=doc["exported_at"], now=at)
    nfl, soc = cells[seeded["nfl"]], cells[seeded["soc"]]
    assert nfl[1] == "NFL" and nfl[2].startswith("W-BUF at W-KC") and nfl[3] == "W-KC" and nfl[5] == "45.0%" and nfl[7] == "Update time unknown"
    assert soc[1] == "Premier League" and soc[2].startswith("W-Ars v W-Che") and soc[5:7] == ["–", "–"]
    assert "2 games in the next 24 hours" in top and len(groups) == 2


def test_the_card_that_the_next_24h_tab_takes_is_the_boards(tmp_path):
    html = _cockpit()
    take = _fn(html, "ingestWindowText")
    js = _fn(html, "kalNormalize") + "\n" + _fn(html, "kalFromFixture") + "\nlet drawn=[]; function renderWindow(d){ drawn.push(d.exported_at); }\n" + take
    got = page(tmp_path, f"""$("boardView").hidden=true; const a=ingestWindowText({json.dumps(json.dumps(card()))},"host/latest/window_24h.json"), one=boardDoc&&boardDoc.exported_at;
      const b=ingestWindowText("not a file","x"), two=[boardDoc,boardBad]; const c=ingestWindowText({json.dumps(json.dumps(card()))},"laptop/latest/window_24h.json"); say([a,one,b,two,c,boardLaptop,drawn.length]);""", stubs=js)
    assert got == [True, AT, False, [None, True], True, True, 2]
    assert "ingestWindowText(w.text,w.name)" in html


def test_a_card_the_view_cannot_draw_stops_nothing_else(tmp_path):
    html = _cockpit()
    got = page(tmp_path, """$("boardView").hidden=false; takeBoard({exported_at:"2027-01-16T14:05:00Z",get fixtures(){ throw new Error("x"); }},"x"); say($("boardBody").innerHTML);""",
               stubs=_fn(html, "kalNormalize") + "\n" + _fn(html, "kalFromFixture"))
    assert words.shown(got) == "This part of the view could not be drawn from the files loaded."


def test_markup_in_a_name_is_text(tmp_path):
    out = draw(tmp_path, card(row(1, "<img src=x onerror=1>", "B&amp;<b>", "2027-01-17T00:00:00", "<i>", books=None)))
    assert "<img" not in out and "<i>" not in out and "&lt;img" in out
