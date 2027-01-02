"""HOW THE OUTLOOK CHANGED, on the Cockpit's Model view (#1266; ARCHITECT 2026-12-30, addendum 834 item 3(13): "way (i), the
page reads the dated folders ... read at the tap and not at the load ... its gaps said on the view as the plan lists them";
2026-12-03, addendum 646 item 2(c): "how the outlook changed since the first forecast (the model, the players reported out,
bookmakers and Kalshi at each stored forecast, each price with its age where it was old; where an old price hides a move, the
view says we cannot tell)").

Made-up games; the Desk's blocks are the Desk's own, and one test reads what the export itself writes, from a database file of its own.
No provider payload, no network."""
import json
import re
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

import pytest

from deploy.hosting import closing
from deploy.hosting.chains import CHAINS
from tests import cockpit_words as words
from tests.test_642_venue_unconfirmed import _export, _game, _set_mark, iso  # noqa: F401  (the fixture: a database file of its own)
from tests.test_cockpit_live_board import card, model, row
from tests.test_cockpit_model_view import COVER, GOOD, KO, NOW, desk, game, page, result, results, tree
from tests.test_cockpit_withheld_row_647 import _cockpit, _fn

ROOT = Path(__file__).resolve().parents[1]
DAY = "soccer_PL_2027-01-16_to_2027-01-19.json"
LAST = "closing_SOCCER_2027-01-16T1500Z.json"
SUN = datetime(2027, 1, 17, 14, 0)                       # a Sunday game of the same round
SUNDAY = {**COVER, "date": "2027-01-17"}


def utc(d, h, m=0, month=1):
    return datetime(2027, month, d, h, m, tzinfo=timezone.utc)


def at(when, p, fair, injuries=(3, 2), stamp=None, kal=None, legs=None, lists=None, made=None, ko=SUN, mid=1, closing=False, **kw):
    """One comparison's file: the game the test is about, and one more of the same round. `legs`, `lists`: the reading times of
    Kalshi's three prices and of the two injury lists."""
    doc = desk([game(mid, "Aldmere", "Brackwell", p=p, fair=fair, injuries=injuries, ko=ko, **kw), game(9, "Corley", "Dunmore", ko=ko, **GOOD)],
               when, closing)
    r = doc["predictions"][0]
    r["market"]["books_source_updated_at"] = (when - timedelta(minutes=50)).isoformat() if stamp is None else stamp or None
    if "kalshi" in r["market"]:
        read = (when - timedelta(minutes=2)).isoformat() if kal is None else kal or None
        r["market"]["kalshi"]["captured_at"] = read
        r["kalshi_legs_captured_at"] = dict(zip(("HOME", "DRAW", "AWAY"), (read,) * 3 if legs is None else legs)) if legs != () else None
    for side, x in zip(("home", "away"), lists or ((when - timedelta(minutes=5)).isoformat(),) * 2):
        r["input_quality"]["injuries"][side]["synced_at"] = x
    if r["prediction"]:
        r["prediction"]["computed_at"] = made or (when - timedelta(minutes=1)).isoformat()
    return doc


A = at(utc(16, 11, 5), (.521, .260, .219), (.501, .268, .231), (3, 2))
B = at(utc(17, 11, 5), (.540, .252, .208), (.505, .266, .229), (3, 5))
C = at(utc(17, 13, 25), (.548, .249, .203), (.509, .264, .227), (3, 5), closing=True)
SUN_LAST = "closing_SOCCER_2027-01-17T1400Z.json"
THREE = tree(**{"2027-01-16": {DAY: A}, "2027-01-17": {DAY: B, SUN_LAST: C, "closing_SOCCER_2027-01-17T1630Z.json": {}, "nfl_predictions_2027-01-17.json": {}}})


def tap(tmp_path, files, docs=None, cover=SUNDAY, now="2027-01-17T13:40:00Z", ready=True, fail=(), then="", key="PL Aldmere v Brackwell"):
    """The view with `docs` loaded, then the tap. {before, reading, after: the cards' markup; asked: every path read}."""
    docs = [B] if docs is None else docs
    stubs = f"""const TREE={json.dumps(files)}, asked=[]; let FAIL={json.dumps(list(fail))}; Date.now=()=>Date.parse("{now}");
      async function ghReady(){{ return {json.dumps(ready)}; }}
      async function ghCall(p){{ asked.push(p); if(FAIL.includes(p)) throw new Error("boom"); if(!(p in TREE)) throw new Error("404 "+p); return JSON.stringify(TREE[p]); }}
      {_fn(_cockpit(), "ghEntries")}
      {_fn(_cockpit(), "kalNormalize")}
      {_fn(_cockpit(), "kalFromFixture")}
      const setTimeout=(f,ms)=>globalThis.setTimeout(f,ms>=30000?5:ms);      // the wait for an answer that never comes, cut short"""
    return page(tmp_path, f"""coverageDoc={json.dumps(cover)}; modelDocs={json.dumps(docs)}.map((doc,i)=>({{name:"host/latest/f"+i,doc}}));
      const box=$("modelCards"), press=k=>box.on.click({{target:{{className:"ghost mv-past",dataset:{{k}}}}}}), settle=()=>new Promise(r=>setTimeout(r,30));
      (async()=>{{ drawModelCards(); const out={{before:box.innerHTML}}; press({json.dumps(key)}); out.reading=box.innerHTML; await settle();
        {then} out.after=box.innerHTML; out.asked=asked; out.state=Object.fromEntries(Object.entries(modelPast).map(([k,v])=>[k,v.state])); say(out); }})();""", stubs=stubs)


def part(html, home="Aldmere"):
    """(the part's own words, {comparison: its words}) on one game's card."""
    card = next(c for c in re.findall(r"<article.*?</article>", html, re.S) if f"<h3>{home} v" in c)
    own = re.search(r"<h4>How the outlook changed</h4>(.*?)</details>", card, re.S).group(1)
    return words.shown(own), {m: words.shown(t) for m, t in re.findall(r'<tbody data-at="([^"]+)">(.*?)</tbody>', own, re.S)}


KEPT = "We keep each day's list as it was last written, and the comparison made just before each kick-off, so one made in between may be missing here."


def test_nothing_is_read_before_the_tap_and_then_only_this_games_files(tmp_path):
    got = tap(tmp_path, THREE)
    assert part(got["before"])[0] == "The earlier comparisons of this game have not been looked for. Find them"
    assert part(got["reading"])[0] == "Looking for the earlier comparisons of this game…"
    assert got["asked"] == ["host", "host/2027-01-16", "host/2027-01-17", f"host/2027-01-16/{DAY}", f"host/2027-01-17/{DAY}", f"host/2027-01-17/{SUN_LAST}"]
    assert part(got["after"], "Corley")[0].startswith("The earlier comparisons of this game have not been looked for.")


def test_each_comparison_stands_with_the_model_the_injury_lists_the_bookmakers_and_kalshi(tmp_path):
    said, rows = part(tap(tmp_path, THREE)["after"])
    assert list(rows) == ["2027-01-16T11:05:00.000Z", "2027-01-17T11:05:00.000Z", "2027-01-17T13:25:00.000Z"]      # oldest first; the loaded one once
    assert said.startswith("The model gave a win for Aldmere 52.1% at the first comparison we hold and 54.8% at the last. The files do not say how much each input moved it.")
    assert rows["2027-01-16T11:05:00.000Z"] == (
        "Sat, Jan 16, 6:05 AM ET, 26 hours 55 minutes before the start The model 52.1% 26.0% 21.9% Bookmakers 50.1% 26.8% 23.1% Kalshi 50.1% 26.8% 23.1% "
        "Names on the injury list when the forecast was made: Aldmere 3, Brackwell 2. Bookmakers: the average of 6, their margin removed; up to 50 min old at comparison. "
        "Kalshi: its prices scaled to add up to 100%; the newest was read Sat, Jan 16, 6:03 AM ET.")
    assert "Names on the injury list when the forecast was made: Aldmere 3, Brackwell 5." in rows["2027-01-17T11:05:00.000Z"] and "cannot tell" not in said
    assert said.endswith(f"{KEPT} These were looked for at Sun, Jan 17, 8:40 AM ET. One made since is not here. Look again")
    assert "Try again" not in said and not words.offences(said)


def test_after_the_tap_the_card_stands_on_the_comparison_found(tmp_path):
    """The rule of one card a game is the same rule (834 item 3(2)): the run before kick-off's own row over the day's."""
    got = tap(tmp_path, THREE, now="2027-01-17T14:20:00Z")
    assert "the last comparison before it was not loaded" in words.shown(got["before"])
    lead = words.shown(got["after"].split("<table", 1)[0])
    assert "Kicked off at 9:00 AM ET. The comparison below was made Sun, Jan 17, 8:25 AM ET." in lead and "54.8%" in lead


OLD_BOOK = "For at least one bookmaker we held no price updated since the comparison before, so we cannot tell how much the bookmakers moved."


@pytest.mark.parametrize("kw,said", [
    (dict(stamp="2027-01-16T10:15:00Z"), OLD_BOOK),
    (dict(stamp="2027-01-17T11:05:01Z"), "We do not know when these bookmakers' prices were updated, so we cannot tell how much they moved since the comparison before."),   # after this one
    (dict(stamp="2027-01-16T11:05:00Z"), OLD_BOOK),                                                 # at the very instant of the one before
    (dict(stamp="2027-01-16T11:05:01Z"), None),
    (dict(stamp="2027-01-16T10:15:00Z", books=1), "For the bookmaker we held no price updated since the comparison before, so we cannot tell how much the bookmakers moved."),
    (dict(stamp=""), "We do not know when these bookmakers' prices were updated, so we cannot tell how much they moved since the comparison before."),
    (dict(kal="2027-01-16T11:03:00"), "We stored no new Kalshi price since the comparison before, so we cannot tell how much they moved."),
    (dict(kal="2027-01-16T11:03:00", legs=()), "We stored no new Kalshi price since the comparison before, so we cannot tell how much they moved."),   # a file from before the three times
    (dict(legs=("2027-01-17T11:03:00", "2027-01-16T11:05:00", "2027-01-15T11:03:00")),                # the newest of the three was read since
     "We stored no new Kalshi price for some of the outcomes since the comparison before, so we cannot tell how much they moved."),
    (dict(legs=("2027-01-17T11:03:00", None, "2027-01-17T11:03:00")),
     "We did not record when Kalshi's prices were read, so we cannot tell how much they moved since the comparison before."),
    (dict(lists=("2027-01-16T11:00:00Z", "2027-01-16T11:05:00Z")), "The injury lists had not been read again since the comparison before."),
    (dict(lists=("2027-01-17T11:00:00Z", "2027-01-16T07:00:00Z")), "The injury list of Brackwell had not been read again since the comparison before."),
    (dict(lists=(None, "2027-01-17T11:00:00Z")), None),
    (dict(kal=""), "We did not record when Kalshi's prices were read, so we cannot tell how much they moved since the comparison before."),
    (dict(made="2027-01-16T11:04:00+00:00"), "The model had made no new forecast since the comparison before."),
])
def test_what_hides_a_move_is_said(tmp_path, kw, said):
    b = at(utc(17, 11, 5), (.540, .252, .208), (.505, .266, .229), **kw)
    text, rows = part(tap(tmp_path, tree(**{"2027-01-16": {DAY: A}, "2027-01-17": {DAY: b}}), docs=[b])["after"])
    first, second = rows.values()
    every = [x for x in (OLD_BOOK, "cannot tell", "made no new forecast", "not been read again") if x in second]
    assert (said in second if said else not every) and not any(x in first for x in ("cannot tell", "no new forecast"))
    assert not words.offences(text)


def test_a_comparison_between_two_that_shows_nothing_hides_no_old_price(tmp_path):
    """Held, or with no whole book: the next one is set beside the last that did show the price."""
    since = "since the comparison of Sat, Jan 16, 6:05 AM ET"
    old = dict(stamp="2027-01-16T10:15:00Z", kal="2027-01-16T11:03:00", made="2027-01-16T11:04:00+00:00")
    b = at(utc(17, 11, 5), (.521, .260, .219), (.501, .268, .231), **old)
    held = at(utc(16, 20, 5), (.521, .260, .219), (.501, .268, .231), mark="mismatch", **old)
    bare = at(utc(16, 20, 5), (.521, .260, .219), None, kalshi=False, stamp="", made="2027-01-16T11:04:00+00:00")
    for mid, model in ((held, since), (bare, "since the comparison before")):
        last_ = list(part(tap(tmp_path, tree(**{"2027-01-16": {DAY: A, "soccer_PL_2027-01-16.json": mid}, "2027-01-17": {DAY: b}}), docs=[b])["after"])[1].values())[2]
        assert (f"The model had made no new forecast {model}." in last_
                and f"For at least one bookmaker we held no price updated {since}, so we cannot tell how much the bookmakers moved." in last_
                and f"We stored no new Kalshi price {since}, so we cannot tell how much they moved." in last_)


def test_the_first_sentence_says_no_more_than_the_files_do(tmp_path):
    same = at(utc(17, 11, 5), (.5212, .260, .2188), (.505, .266, .229))                              # another figure, the same as printed
    files = tree(**{"2027-01-16": {DAY: A}, "2027-01-17": {DAY: same}})
    said = part(tap(tmp_path, files, docs=[same])["after"])[0]
    assert "The model gave a win for Aldmere 52.1% at the first comparison we hold and the same at the last. Chance at" in said
    files["host"].insert(0, {"name": "2027-01-15"})                                                   # an earlier folder that does not read
    assert "at the first comparison we could read and the same" in part(tap(tmp_path, files, docs=[same])["after"])[0]


def refresh(when, *a, **kw):
    """The refresh's own form (chains, freshen:SOCCER: no --desk): no Desk block on a row or on the file, and its own time. The
    test below holds it to what the export writes."""
    doc = at(when, *a, **kw)
    doc.pop("desk_meta")
    for r in doc["predictions"]:
        r.pop("desk")
    return {**doc, "exported_at": when.strftime("%Y-%m-%dT%H:%M:%S.255315Z")}


def test_the_hourly_refresh_writes_the_days_list_under_a_name_of_its_own(tmp_path):
    """The host's refresh of the last hour before a game (chains, freshen:SOCCER) names no end day: the next 36 hours."""
    name, mid = "soccer_PL_2027-01-17.json", refresh(utc(17, 12, 40), (.544, .250, .206), (.507, .265, .228))
    got = tap(tmp_path, tree(**{"2027-01-16": {DAY: A}, "2027-01-17": {DAY: B, name: mid}}))
    said, rows = part(got["after"])
    assert len(rows) == 3 and "54.4%" in rows["2027-01-17T12:40:00.255Z"] and "54.4% at the last" in said
    assert "at 54.0%. No recommendation" in words.shown(got["after"])                                 # the card's own row carries the Desk's block
    for mark in ("mismatch", "reversed"):                                                             # its mark holds the card all the same
        marked = refresh(utc(17, 12, 40), (.544, .250, .206), (.507, .265, .228), mark=mark)
        card = tap(tmp_path, tree(**{"2027-01-16": {DAY: A}, "2027-01-17": {DAY: B, name: marked}}))["after"].split("Corley")[0]
        assert "The forecast for this game is held" in card and "%" not in card
    # one written 36 hours before the start is read, one of a day earlier or of the day after is not
    got = tap(tmp_path, tree(**{"2027-01-15": {"soccer_PL_2027-01-15.json": A}, "2027-01-16": {"soccer_PL_2027-01-16.json": A},
                                "2027-01-17": {DAY: B, "soccer_PL_2027-01-18.json": A}}))
    assert [x for x in got["asked"] if x.endswith(".json")] == ["host/2027-01-16/soccer_PL_2027-01-16.json", f"host/2027-01-17/{DAY}"]
    step = CHAINS["freshen:SOCCER"]["steps"][-1]
    assert step[0] == "export-predictions" and not {"--out", "--start", "--end", "--date", "--desk"} & set(step)
    src = open("cli.py", encoding="utf-8").read()
    assert "SLATE_WINDOW_H = 36 " in src and 'stamp = start_date.strftime("%Y-%m-%d")' in src and 'out_path = f"exports/{sport_enum.value}{comp_part}_{stamp}.{suffix}"' in src


@pytest.mark.parametrize("mark", [None, "reversed"])
def test_the_refresh_as_the_export_itself_writes_it(iso, tmp_path, monkeypatch, mark):       # noqa: F811
    from src.db.database import session_scope
    monkeypatch.delenv("SP_DESK_CALLS", raising=False)
    with session_scope() as s:
        mid = _game(s, "w")
    day, _ = _export(desk=True)
    if mark:
        _set_mark(iso, mid, mark)
    late, rows = _export(desk=None)
    form = refresh(utc(17, 12, 40), (.544, .250, .206), (.507, .265, .228), mark=mark)
    assert "desk" not in rows[mid] and not late.get("desk_meta") and late["exported_at"].endswith("Z") and rows[mid].get("prediction_withheld") == mark
    assert bool(rows[mid]["prediction"]) == (mark is None) == bool(form["predictions"][0]["prediction"])
    monkeypatch.chdir(ROOT)
    files = tree(**{"2030-01-05": {"soccer_PL_2030-01-05_to_2030-01-08.json": day, "soccer_PL_2030-01-05.json": late}})
    day["desk_meta"]["as_of"] = "2026-12-01T11:05:00Z"
    got = tap(tmp_path, files, docs=[day], cover={**COVER, "date": "2030-01-05"}, now="2030-01-05T14:30:00Z", key="PL w Home v w Away")["after"]
    if mark:
        assert "The forecast for this game is held" in got and "%" not in words.shown(got)
    else:
        said, found = part(got, "w Home")
        assert len(found) == 2 and "55.0% at the first comparison we hold and the same at the last." in said and not words.offences(said)


def test_a_later_tap_finds_what_the_host_has_written_since(tmp_path):
    """The page stays open: at the first tap the run before kick-off had not run, and the day's list was the morning's."""
    morning = tree(**{"2027-01-16": {DAY: A}, "2027-01-17": {DAY: B}})
    now_ = {**THREE, f"host/2027-01-17/{DAY}": at(utc(17, 12, 30), (.541, .252, .207), (.505, .266, .229))}
    then = f"""const n=asked.length; Object.assign(TREE,{json.dumps(now_)}); Date.now=()=>Date.parse("2027-01-17T13:50:00Z");
      press("PL Aldmere v Brackwell"); out.again=box.innerHTML; await settle(); out.more=asked.slice(n);"""
    got = tap(tmp_path, morning, now="2027-01-17T12:00:00Z", then=then)
    said, rows = part(got["after"])
    assert list(rows) == ["2027-01-16T11:05:00.000Z", "2027-01-17T11:05:00.000Z", "2027-01-17T12:30:00.000Z", "2027-01-17T13:25:00.000Z"]
    assert "These were looked for at Sun, Jan 17, 8:50 AM ET." in said and "Looking for the earlier comparisons" in got["again"]
    assert got["more"] == ["host", "host/2027-01-16", "host/2027-01-17", f"host/2027-01-17/{DAY}", f"host/2027-01-17/{SUN_LAST}"]      # yesterday's folder is over


def test_a_later_look_that_does_not_read_leaves_what_was_found(tmp_path):
    """On the card and in its part: the words tell of this look, and the time is that of the look that did read."""
    off = "ghReady=async()=>false;"
    for bad, state, why in (([f"host/2027-01-17/{SUN_LAST}"], "done", "Some of the files could not be read, so"), (["host"], "failed", "The files could not be read again just now, and"),
                            (off, "offline", "Your GitHub connector is not connected in this view, so the files could not be read again just now, and")):
        go = bad if bad is off else f"FAIL={json.dumps(bad)};"
        got = tap(tmp_path, THREE, then=f"""{go} Date.now=()=>Date.parse("2027-01-17T13:50:00Z"); press("PL Aldmere v Brackwell"); await settle();""")
        assert got["state"] == {"PL Aldmere v Brackwell": state} and "54.8%" in words.shown(got["after"].split("<table", 1)[0])
        said, rows = part(got["after"])
        assert len(rows) == 3 and f"{why} a comparison may be missing here. Try again" in said and "Look again" not in said and not words.offences(said)
        assert f"These were looked for at Sun, Jan 17, {'8:50' if state == 'done' else '8:40'} AM ET." in said


def test_the_words_of_a_look_that_lost_a_file_stand_until_a_look_reads_them_all(tmp_path):
    """Saturday's file never read; then the folders do not read, or the connector is off: still "we could read". What was found stands while a look runs."""
    first = "The model gave a win for Aldmere 54.0% at the first comparison we could read and 54.8% at the last."
    for go in ("FAIL.push('host');", "ghReady=async()=>false;"):
        got = tap(tmp_path, THREE, fail=[f"host/2027-01-16/{DAY}"], then=f"""{go} press("PL Aldmere v Brackwell"); out.during=box.innerHTML; await settle(); out.second=box.innerHTML;
          FAIL=[]; ghReady=async()=>true; press("PL Aldmere v Brackwell"); await settle();""")
        for html in (got["during"], got["second"]):
            assert part(html)[0].startswith(first) and len(part(html)[1]) == 2
        said = part(got["during"])[0]
        assert said.endswith("so one made in between may be missing here. Looking for the earlier comparisons of this game…") and "mv-past" not in got["during"].split("<h3>Corley")[0]
        assert part(got["after"])[0].startswith("The model gave a win for Aldmere 52.1% at the first comparison we hold and 54.8%")


def test_while_a_later_look_runs_no_button_stands_beside_its_line(tmp_path):
    """Two files are written again: the first fails at once and the second is slow. The view is drawn in between, as it is every minute."""
    then = f"""const real=ghCall; FAIL=["host/2027-01-17/{DAY}"]; let slow; ghCall=p=>p.endsWith("{SUN_LAST}")?new Promise(r=>{{ slow=()=>r(real(p)); }}):real(p);
      press({json.dumps("PL Aldmere v Brackwell")}); await new Promise(r=>globalThis.setTimeout(r,2)); drawModelCards(); out.during=box.innerHTML; slow(); await settle();"""
    got = tap(tmp_path, THREE, then=then)
    during, after = part(got["during"])[0], part(got["after"])[0]
    assert during.endswith("Looking for the earlier comparisons of this game…") and "could not be read" not in during and "Try again" not in during
    assert "Some of the files could not be read, so a comparison may be missing here. Try again" in after


def test_an_answer_that_never_comes_ends_the_look_and_blocks_no_other(tmp_path):
    """After one call that is not answered the look makes no other: the reader waits half a minute, not half a minute a file."""
    never = "const was=ghCall, mute=new Set(%s); ghCall=p=>{ if(mute.has(p)){ asked.push(p); return new Promise(()=>{}); } return was(p); };"
    nothing = ("The earlier comparisons could not be read, so nothing is said of them. Try again", {})
    last = {f"host/2027-01-17/{DAY}": 1, "host/2027-01-16": 0, "host/2027-01-17": 0, f"host/2027-01-16/{DAY}": 0}      # the comparisons read before it
    for path, n in last.items():
        got = tap(tmp_path, THREE, then=f"""modelPastClear(); {never % json.dumps([path])} const from=asked.length; press("PL Aldmere v Brackwell"); await settle(); await settle(); out.first=box.innerHTML; out.more=asked.slice(from);
          mute.clear(); press("PL Corley v Dunmore"); await settle();""")
        said = part(got["first"])
        assert got["more"][-1] == path and (said == nothing if not n else
                                            len(said[1]) == 2 and "Some of the files could not be read, so a comparison may be missing here. Try again" in said[0])
        assert len(part(got["after"], "Corley")[1]) == 3 and "could not be read" not in part(got["after"], "Corley")[0]
    for go in (never % '["host"]', "ghReady=()=>new Promise(()=>{});"):
        got = tap(tmp_path, THREE, then=f"""modelPastClear(); {go} press("PL Aldmere v Brackwell"); await settle(); await settle();""")
        assert part(got["after"]) == nothing


def one(html, home):
    return words.shown(next(c for c in re.findall(r"<article.*?</article>", html, re.S) if f"<h3>{home} v" in c))


def test_a_tap_keeps_what_its_files_say_of_the_other_games(tmp_path):
    """646 item 5(c): "no forecast from this or any earlier file". The search is for one game; the file it reads holds the round."""
    other = lambda got: one(got["after"], "Corley")
    hold = json.loads(json.dumps(C))
    hourly = refresh(utc(17, 12, 40), (.5, .3, .2), (.5, .3, .2))
    for name, doc in ((SUN_LAST, hold), ("soccer_PL_2027-01-17.json", hourly)):
        doc["predictions"][1].update(prediction_withheld="mismatch", prediction=None)
        got = tap(tmp_path, tree(**{"2027-01-17": {DAY: B, name: doc}}))
        assert "61.2%" in one(got["before"], "Corley")
        assert "The forecast for this game is held" in other(got) and "%" not in other(got)
    # called off by the run before kick-off, and listed again by a later file of the same look: on. Without that file: off
    off = json.loads(json.dumps(C))
    off["closing"]["called_off"] = [{"match_id": 9, "status": "POSTPONED"}]
    off["predictions"].pop()
    later = refresh(utc(17, 13, 35), (.5, .3, .2), (.5, .3, .2))
    assert "This game was postponed" in other(tap(tmp_path, tree(**{"2027-01-17": {DAY: B, SUN_LAST: off}})))
    assert "61.2%" in other(tap(tmp_path, tree(**{"2027-01-17": {DAY: B, SUN_LAST: off, "soccer_PL_2027-01-17.json": later}})))
    # listed again at a later start of the same day: on at that start, and never again at the one it was called off for
    late = json.loads(json.dumps(later))
    late["predictions"][1]["utc_date"] = "2027-01-17T19:00:00"
    got = tap(tmp_path, tree(**{"2027-01-17": {DAY: B, SUN_LAST: off, "soccer_PL_2027-01-17.json": late}}))
    assert got["after"].count("<h3>Corley") == 1 and "2:00 PM ET" in other(got).split("Corley v", 1)[0] and "has passed" not in other(got) and "61.2%" in other(got)


def test_what_a_tap_found_is_said_on_the_board_and_on_the_last_match_day_at_once(tmp_path):
    """A look can end with the board open, or after the last match day was drawn: no forecast of a held game on either."""
    marked = at(utc(17, 13, 25), (.548, .249, .203), (.509, .264, .227), closing=True, mark="reversed")
    hour = card(row(1, "Aldmere", "Brackwell", "2027-01-17T14:00:00", "PL", books=(.5, .27, .23), kalshi=(.5, .27, .24), model=model()), at="2027-01-17T13:05:00Z")
    done = results([result(1, "Aldmere", "Brackwell", (.53123, .25581, .21296), (2, 1))], "2027-01-17", vs="none")
    for hidden in (True, False):
        got = tap(tmp_path, tree(**{"2027-01-16": {DAY: A}, "2027-01-17": {DAY: B, SUN_LAST: marked}}), then=f"""modelPastClear(); modelSaid={{}}; $("boardView").hidden={json.dumps(hidden)};
          boardDoc={json.dumps(hour)}; boardHost=true; takeModelResults({json.dumps(done)},"host/latest/soccer_PL_results.json"); modelLast={{state:"done",seq:0,found:[]}};
          renderBoard(); drawModelLast(); const two=()=>[$("boardBody").innerHTML,$("modelLastDay").innerHTML]; out.then=two(); press("PL Aldmere v Brackwell"); await settle(); out.now=two();""")
        board, day = map(words.shown, got["then"])
        assert "a win for Aldmere, 61.2%" in board and "53.1%" in day
        board, day = map(words.shown, got["now"])
        assert "The forecast for this game was held before kick-off." in day and "53.1%" not in day
        assert ("61.2%" in board) is hidden and ("The forecast for this game is held" in board) is not hidden      # a board that is not open is drawn when it opens


def test_a_hold_in_a_file_of_an_earlier_day_reaches_the_last_match_day(tmp_path):
    """The game played on Saturday is on no list loaded since. A tap on a Sunday game reads Saturday's list, which held it."""
    sat = json.loads(json.dumps(A))
    sat["predictions"].append(game(3, "Eastry", "Fenwick", (.5, .28, .22), None, ko=datetime(2027, 1, 16, 15, 0), mark="mismatch"))
    done = results([result(3, "Eastry", "Fenwick", (.447, .276, .277), (2, 0))], "2027-01-16", vs="none")
    got = tap(tmp_path, tree(**{"2027-01-16": {DAY: sat}, "2027-01-17": {DAY: B}}), then=f"""modelPastClear(); modelSaid={{}}; takeModelResults({json.dumps(done)},"host/latest/soccer_PL_results.json");
      modelLast={{state:"done",seq:0,found:[]}}; drawModelLast(); out.was=$("modelLastDay").innerHTML; press("PL Aldmere v Brackwell"); await settle(); out.now=$("modelLastDay").innerHTML;""")
    assert "44.7%" in words.shown(got["was"]) and "44.7%" not in words.shown(got["now"]) and "The forecast for this game was held before kick-off." in words.shown(got["now"])


def test_the_board_and_the_card_agree_on_a_mark_that_a_later_word_lifted(tmp_path):
    """The host's list held the game, its hourly card cleared it, and the laptop's list stands loaded when the tap brings the held list back."""
    held = at(utc(17, 11, 5), (.540, .252, .208), (.505, .266, .229), mark="mismatch")
    laptop = at(utc(17, 13, 30), (.545, .252, .203), (.505, .266, .229), mid=71)
    hour = lambda h: card(row(1, "Aldmere", "Brackwell", "2027-01-17T14:00:00", "PL", books=(.5, .27, .23), kalshi=(.5, .27, .24), model=model()), at=f"2027-01-17T{h}Z")
    go = """modelPastClear(); modelSaid={};  $("boardView").hidden=false; takeBoard(HOUR,"host/latest/window_24h.json"); keepCardStatuses(HOUR,"host/latest/window_24h.json");
      modelDocs=[{name:"host/latest/a",doc:HELD}]; keepModelCalledOff(); modelDocs=[{name:"laptop/latest/a",doc:LAPTOP}]; drawModelCards(); renderBoard();
      const two=()=>[box.innerHTML,$("boardBody").innerHTML]; out.then=two(); press("PL Aldmere v Brackwell"); await settle(); out.now=two();"""
    def run(files, h, lap):
        got = tap(tmp_path, files, now="2027-01-17T13:50:00Z", then=go.replace("HOUR", json.dumps(hour(h))).replace("HELD", json.dumps(held)).replace("LAPTOP", json.dumps(lap)))
        return [[words.shown(x) for x in got[k]] for k in ("then", "now")]
    files = tree(**{"2027-01-16": {DAY: A}, "2027-01-17": {DAY: held}})
    for shown, board in run(files, "13:10:00", laptop):
        assert "54.5%" in shown and "61.2%" in board and "forecast for this game is held" not in shown + board
    # a run that held it after that card, and the day's list written again after the run, clear: one rule on both
    run_ = at(utc(17, 13, 25), (.548, .249, .203), (.509, .264, .227), closing=True, mark="reversed")
    again = at(utc(17, 13, 45), (.545, .252, .203), (.505, .266, .229))
    shown, board = run(tree(**{"2027-01-17": {DAY: again, SUN_LAST: run_}}), "13:10:00", laptop)[1]
    assert "The forecast for this game is held" in shown and "The forecast for this game is held" in board and "54.8%" not in shown + board


def test_a_mark_in_a_file_read_for_another_game_is_set_against_that_games_own_last_run(tmp_path):
    """The newest word on the mark decides (862 item 2(a)). The look reads the lists of the round, which hold every game, and of the runs
    before kick-off those of its own game. A list that marks another game sends it to that game's run; no list with a mark, no such file."""
    own = "closing_SOCCER_2027-01-17T1630Z.json"
    def eastry(doc, mark=None):                                       # the later game beside the two of `doc`
        r = at(utc(17, 11, 5), (.525, .255, .220), (.505, .266, .229), ko=datetime(2027, 1, 17, 16, 30), mid=5, mark=mark)["predictions"][0]
        if "desk_meta" not in doc:
            r.pop("desk")
        return {**doc, "predictions": doc["predictions"] + [{**r, "home_team": "Eastry", "away_team": "Fenwick"}]}
    day = eastry(B)
    def look(mark, run=True, run_mark=None, **kw):
        late, last = eastry(refresh(utc(17, 12, 40), (.544, .250, .206), (.507, .265, .228)), mark), eastry({**at(utc(17, 15, 55), *[(.5, .3, .2)] * 2, closing=True), "predictions": []}, run_mark)
        return tap(tmp_path, tree(**{"2027-01-17": {DAY: day, "soccer_PL_2027-01-17.json": late, SUN_LAST: C, **({own: last} if run else {})}}), docs=[day], now="2027-01-17T18:10:00Z", **kw)
    got = look("mismatch")
    assert "52.5%" in one(got["before"], "Eastry") and "52.5%" in one(got["after"], "Eastry") and "Kicked off at 11:30 AM ET." in one(got["after"], "Eastry")
    assert got["asked"].count(f"host/2027-01-17/{own}") == 1
    for held in (look("mismatch", run_mark="mismatch"), look("reversed", run=False)):              # the run marks it too, or there is none
        assert "The forecast for this game is held" in one(held["after"], "Eastry") and "%" not in one(held["after"], "Eastry")
    assert f"host/2027-01-17/{own}" not in look(None)["asked"]
    for name, whole in ((own, True), (SUN_LAST, False)):                                          # one that does not read: no gap of this game's, unless it is its own
        said = part(look("mismatch", fail=[f"host/2027-01-17/{name}"])["after"])[0]
        assert ("at the first comparison we hold" in said and "Look again" in said) is whole and ("so a comparison may be missing here. Try again" in said) is not whole


def test_a_look_for_another_game_says_truly_what_this_ones_part_may_lack(tmp_path):
    """Its table takes in what the other look found, and the time under it stays that of its own look."""
    then = f"""out.own=box.innerHTML; Object.assign(TREE,{json.dumps(THREE)}); Date.now=()=>Date.parse("2027-01-17T13:50:00Z"); press("PL Corley v Dunmore"); await settle();"""
    got = tap(tmp_path, tree(**{"2027-01-16": {DAY: A}, "2027-01-17": {DAY: B}}), now="2027-01-17T12:00:00Z", then=then)
    said, rows = part(got["own"])
    assert len(rows) == 2 and "These were looked for at Sun, Jan 17, 7:00 AM ET. One made since is not here. Look again" in said
    said, rows = part(got["after"])
    assert len(rows) == 3 and "These were looked for at Sun, Jan 17, 7:00 AM ET. One made since may be missing here. Look again" in said and not words.offences(said)


def test_what_a_look_found_stands_until_the_next_load(tmp_path):
    """A second look finds the day's list moved to another start, and so reads no run of the old one: what the first read of the other game
    stands. A file written again under its own name is two comparisons, and the same writing read twice is one."""
    moved = at(utc(17, 13, 40), (.560, .240, .200), (.515, .262, .223), ko=datetime(2027, 1, 17, 17, 30))
    moved["predictions"][1].update(utc_date=SUN.isoformat())
    run = json.loads(json.dumps(C))
    run["predictions"][1]["prediction"]["probabilities"].update(home_win=.655, draw=.200, away_win=.145)
    run["predictions"][1]["prediction"]["top_pick_prob"] = .655
    got = tap(tmp_path, tree(**{"2027-01-17": {DAY: moved, SUN_LAST: run}}), now="2027-01-17T14:10:00Z", then="""out.first=box.innerHTML; press("PL Aldmere v Brackwell"); await settle();""")
    for html in (got["first"], got["after"]):
        assert "65.5%" in one(html, "Corley") and "was not loaded" not in one(html, "Corley")
    hourly = "soccer_PL_2027-01-17.json"
    wrote = lambda m, p: refresh(utc(17, 12, m), (p, .25, .75 - p), (.507, .265, .228))
    got = tap(tmp_path, tree(**{"2027-01-17": {DAY: B, hourly: wrote(20, .544)}}), now="2027-01-17T12:30:00Z",
              then=f"""TREE["host/2027-01-17/{hourly}"]={json.dumps(wrote(50, .546))}; for(const _ of [1,2]){{ press("PL Aldmere v Brackwell"); await settle(); }} out.docs=modelPast["PL Aldmere v Brackwell"].docs.length;""")
    assert [m[11:16] for m in part(got["after"])[1]] == ["11:05", "12:20", "12:50"] and got["docs"] == 3


def test_of_one_files_two_rows_the_one_at_this_start_is_the_comparison(tmp_path):
    """The pair listed twice in Saturday morning's list, at 9:00 AM and at 12:30 PM; by the refresh of that day both listings stand at 9:00 AM."""
    here = at(utc(16, 11, 5), (.521, .260, .219), (.501, .268, .231))["predictions"][0]
    there = at(utc(16, 11, 5), (.470, .290, .240), (.5, .27, .23), ko=datetime(2027, 1, 17, 17, 30), mid=7)["predictions"][0]
    both = refresh(utc(16, 13, 20), (.530, .255, .215), (.507, .265, .228))
    both["predictions"].append({**both["predictions"][0], "match_id": 7})
    for two in ([here, there], [there, here]):
        said, rows = part(tap(tmp_path, tree(**{"2027-01-16": {"soccer_PL_2027-01-16.json": both, DAY: {**A, "predictions": two}}, "2027-01-17": {DAY: B}}))["after"])
        assert len(rows) == 3 and "52.1%" in rows["2027-01-16T11:05:00.000Z"] and "52.1% at the first comparison we hold" in said


@pytest.mark.parametrize("ko,left", [(datetime(2027, 1, 17, 14, 30), True), (datetime(2027, 1, 17, 17, 30), True), (SUN, False)])
def test_with_the_laptops_list_a_comparison_at_another_start_is_said_to_be_left_out(tmp_path, ko, left):
    """The laptop's id is its own, so before the host's own move of the game is read nothing says that its earlier row is the same game.
    A second look says the same, and makes no second card of it."""
    sat = at(utc(16, 11, 5), (.521, .260, .219), (.501, .268, .231), ko=ko)
    laptop = at(utc(17, 11, 40), (.544, .250, .206), (.505, .266, .229), mid=71)
    got = tap(tmp_path, tree(**{"2027-01-16": {DAY: sat}, "2027-01-17": {DAY: B}}), docs=[laptop],
              then='out.first=box.innerHTML; press("PL Aldmere v Brackwell"); await settle();')
    for html in (got["first"], got["after"]):
        said, rows = part(html)
        assert html.count("<h3>Aldmere v") == 1 and len(rows) == (2 if left else 3)
        assert ("What we compared when this game had a different start time is left out." in said) is left and ("at the first comparison shown here" in said) is left


def test_a_comparison_left_out_at_the_present_start_is_not_called_one_at_another(tmp_path):
    """The game moved by half an hour, and the host's file at the new start is read first. Its comparison stays out of the
    table, so the words are "shown here"; the sentence about a different start would be untrue of it."""
    new = SUN + timedelta(minutes=30)
    sat = refresh(utc(16, 13, 20), (.525, .258, .217), (.503, .267, .230), ko=new)
    laptop = at(utc(17, 11, 40), (.544, .250, .206), (.505, .266, .229), mid=71)
    sun = at(utc(17, 12, 40), (.540, .252, .208), (.504, .266, .230), ko=new)
    got = tap(tmp_path, tree(**{"2027-01-16": {"soccer_PL_2027-01-16.json": sat, DAY: A}, "2027-01-17": {DAY: sun}}), docs=[laptop],
              then='out.first=box.innerHTML; press("PL Aldmere v Brackwell"); await settle();')
    for html in (got["first"], got["after"]):
        said, rows = part(html)
        assert html.count("<h3>Aldmere v") == 1 and sorted(rows) == ["2027-01-16T11:05:00.000Z", "2027-01-17T11:40:00.000Z", "2027-01-17T12:40:00.000Z"]
        assert "is left out" not in said and "at the first comparison shown here" in said


def test_a_second_listing_in_the_same_file_leaves_nothing_out(tmp_path):
    """The pair stands twice in Saturday's list: that comparison is in the table, by the listing at this start."""
    sat = {**A, "predictions": A["predictions"] + at(utc(16, 11, 5), (.47, .29, .24), (.5, .27, .23), ko=datetime(2027, 1, 17, 17, 30), mid=7)["predictions"][:1]}
    said, rows = part(tap(tmp_path, tree(**{"2027-01-16": {DAY: sat}, "2027-01-17": {DAY: B}}))["after"])
    assert len(rows) == 2 and "52.1% at the first comparison we hold" in said and "is left out" not in said


def test_the_search_for_the_last_match_day_ends_where_the_connector_never_answers(tmp_path):
    got = tap(tmp_path, THREE, then="""ghReady=()=>new Promise(()=>{}); $("modelView").hidden=false; modelFindLast(); out.during=$("modelLastDay").innerHTML; await settle(); out.last=$("modelLastDay").innerHTML;""")
    assert "Looking for the last match day" in got["during"] and "mvFind" not in got["during"]
    assert "could not be read, so nothing is said of it." in words.shown(got["last"]) and 'id="mvFind"' in got["last"]


@pytest.mark.parametrize("d", [17, 18])
def test_two_cards_of_one_pair_each_find_their_own_files(tmp_path, d):
    """The game listed again under another id and a later start: a press on either card looks for the files of both."""
    late, last = datetime(2027, 1, d, 17, 30), f"closing_SOCCER_2027-01-{d}T1730Z.json"
    both = at(utc(17, 11, 5), (.540, .252, .208), (.505, .266, .229))
    both["predictions"].append(at(utc(17, 11, 5), (.522, .262, .216), (.5, .27, .23), ko=late, mid=7)["predictions"][0])
    close = at(utc(d, 16, 55), (.600, .220, .180), (.540, .255, .205), ko=late, mid=7, closing=True)
    days = {"2027-01-17": {DAY: both, SUN_LAST: C}}
    days.setdefault(f"2027-01-{d}", {})[last] = close
    got = tap(tmp_path, tree(**days), docs=[both], cover={**COVER, "date": f"2027-01-{d}"}, now=f"2027-01-{d}T17:35:00Z")
    assert [x for x in got["asked"] if "closing" in x] == [f"host/2027-01-17/{SUN_LAST}", f"host/2027-01-{d}/{last}"] and got["asked"].count("host") == 1
    parts = [words.shown(x) for x in re.findall(r"<h4>How the outlook changed</h4>(.*?)</details>", got["after"], re.S)]
    assert sorted(x[:96] for x in parts if "Aldmere" in x) == ["The model gave a win for Aldmere 52.2% at the first comparison we hold and 60.0% at the last. Th",
                                                              "The model gave a win for Aldmere 54.0% at the first comparison we hold and 54.8% at the last. Th"][:19 - d]      # on Monday, the day's list has the one card


@pytest.mark.parametrize("mark", ["mismatch", "reversed"])
def test_where_one_file_gives_the_game_two_rows_the_marked_one_speaks_for_it(tmp_path, mark):
    """One comparison, one row: held in either order (mvHeld), and without a mark the one that the card stands on."""
    plain, marked = (at(utc(16, 11, 5), (.521, .260, .219), (.501, .268, .231), mid=m, mark=k)["predictions"][0] for m, k in ((1, None), (7, mark)))
    for two in ([plain, marked], [marked, plain]):
        said, rows = part(tap(tmp_path, tree(**{"2027-01-16": {DAY: {**A, "predictions": two}}, "2027-01-17": {DAY: B}}))["after"])
        assert "The forecast for this game was held at this comparison." in rows["2027-01-16T11:05:00.000Z"] and "52.1%" not in said
    other = at(utc(17, 11, 5), (.480, .280, .240), None, kalshi=False, stamp="", mid=7)["predictions"][0]
    twice = {**B, "predictions": [B["predictions"][0], other]}
    got = tap(tmp_path, tree(**{"2027-01-16": {DAY: A}, "2027-01-17": {DAY: twice}}), docs=[twice])
    assert "at 48.0%. No recommendation" in words.shown(got["after"]) and "48.0% at the last." in part(got["after"])[0]


def test_a_start_that_a_found_file_moved_is_looked_for_in_the_same_tap(tmp_path):
    """The page was loaded before the game was put back: the day's list found holds the new start, and the run before it has a name of its own."""
    late = datetime(2027, 1, 17, 17, 30)
    again = at(utc(17, 12, 30), (.560, .240, .200), (.515, .262, .223), ko=late)
    close = at(utc(17, 16, 55), (.600, .220, .180), (.540, .255, .205), ko=late, closing=True)
    last = "closing_SOCCER_2027-01-17T1730Z.json"
    files = tree(**{"2027-01-16": {DAY: A}, "2027-01-17": {DAY: again, last: close}})
    for docs in ([B], [at(utc(17, 11, 5), (.540, .252, .208), (.505, .266, .229), mid=71)]):              # the host's own list, or another machine's
        got = tap(tmp_path, files, docs=docs, now="2027-01-17T17:40:00Z")
        said, rows = part(got["after"])
        assert list(rows) == ["2027-01-17T12:30:00.000Z", "2027-01-17T16:55:00.000Z"] and got["asked"].count("host") == 2
        assert said.startswith("The model gave a win for Aldmere 56.0% at the first comparison shown here and 60.0% at the last.")
        assert "Kicked off at 12:30 PM ET. The comparison below was made Sun, Jan 17, 11:55 AM ET." in words.shown(got["after"].split("Aldmere v Brackwell", 1)[1])


def test_the_hold_a_tap_found_outlives_the_next_load(tmp_path):
    """646 item 5(c). A new load puts away what the tap found, and the file that carried the mark may be no longer in latest/."""
    marked = at(utc(17, 13, 25), (.548, .249, .203), (.509, .264, .227), closing=True, mark="reversed")
    files = tree(**{"2027-01-16": {DAY: A}, "2027-01-17": {DAY: B, SUN_LAST: marked}})
    load = lambda doc: f"""keepModelCalledOff(); modelDocs=[{{name:"host/latest/a.json",doc:{json.dumps(doc)}}}]; modelPastClear(); drawModelCards();"""
    held = "The forecast for this game is held"
    card = lambda got: got["after"].split("Corley")[0]
    assert held in card(tap(tmp_path, files, then=load(B))) and "%" not in card(tap(tmp_path, files, then=load(B)))
    assert held not in card(tap(tmp_path, files, then=load(at(utc(17, 13, 45), (.5, .3, .2), (.5, .3, .2)))))         # a later comparison without it
    hourly = tree(**{"2027-01-16": {DAY: A}, "2027-01-17": {DAY: B, "soccer_PL_2027-01-17.json": refresh(utc(17, 12, 40), (.5, .3, .2), (.5, .3, .2), mark="reversed")}})
    for then in ("", load(B)):                                                                        # the hourly refresh's mark as well: it has a time of its own
        assert held in card(tap(tmp_path, hourly, then=then)) and "%" not in card(tap(tmp_path, hourly, then=then))


def test_the_tap_finds_its_game_whatever_the_ids_and_the_start(tmp_path):
    """The laptop numbers its games apart from the host, and a file found can hold another start."""
    laptop = at(utc(17, 11, 5), (.540, .252, .208), (.505, .266, .229), mid=71)
    got = tap(tmp_path, THREE, docs=[laptop])
    assert len(part(got["after"])[1]) == 3
    earlier = at(utc(17, 13, 25), (.548, .249, .203), (.509, .264, .227), ko=datetime(2027, 1, 17, 17, 30))
    got = tap(tmp_path, tree(**{"2027-01-17": {DAY: B, "soccer_PL_2027-01-17.json": earlier}}))
    said, rows = part(got["after"])
    assert "Find them" not in said and "What we compared when this game had a different start time is left out." in said and list(rows) == []


def test_an_old_price_says_its_age_and_a_missing_one_is_a_dash(tmp_path):
    b = at(utc(17, 11, 5), (.540, .252, .208), (.505, .266, .229), stamp="2027-01-15T06:00:00Z")
    none = at(utc(16, 11, 5), (.521, .260, .219), None, kalshi=False, stamp="")
    html = tap(tmp_path, tree(**{"2027-01-16": {DAY: none}, "2027-01-17": {DAY: b}}), docs=[b])["after"]
    first, second = part(html)[1].values()
    assert "Bookmakers – – – Kalshi – – –" in first and "Bookmakers: no prices held. Kalshi: no prices held." in first
    assert "Old: the oldest was updated 2 days before the comparison" in second and '<span class="mv-old">Old: the oldest was updated 2 days' in html
    assert "cannot tell" not in second                                                              # nothing before it to have moved from
    # Kalshi's price of each outcome has its own time: one too wide to keep at the later reads leaves an old one standing
    for draw, old in (("2027-01-13T09:00:00Z", " Old: its oldest price was read 3 days before the comparison."), ("2027-01-15T11:05:00Z", "")):
        a = at(utc(16, 11, 5), (.521, .260, .219), (.501, .268, .231), legs=("2027-01-16T11:03:00Z", draw, "2027-01-16T11:03:00Z"))
        first = list(part(tap(tmp_path, tree(**{"2027-01-16": {DAY: a}, "2027-01-17": {DAY: B}}))["after"])[1].values())[0]
        assert first.endswith(f"the newest was read Sat, Jan 16, 6:03 AM ET.{old}")


def test_a_held_game_shows_no_earlier_forecast(tmp_path):
    """646 item 5(c): "A WITHHELD GAME shows no forecast from this or any earlier file". The mark is in a file the page had not loaded."""
    marked = at(utc(17, 13, 25), (.548, .249, .203), (.509, .264, .227), closing=True, mark="mismatch")
    got = tap(tmp_path, tree(**{"2027-01-16": {DAY: A}, "2027-01-17": {DAY: B, SUN_LAST: marked}}))
    card = next(c for c in re.findall(r"<article.*?</article>", got["after"], re.S) if "Aldmere" in c)
    assert "The forecast for this game is held" in card and "%" not in card and "outlook" not in card
    # held once and cleared since: that comparison shows no figure, and the next one is not set beside it
    was = at(utc(16, 11, 5), (.521, .260, .219), (.501, .268, .231), mark="mismatch", stamp="2027-01-16T10:15:00Z")
    b = at(utc(17, 11, 5), (.540, .252, .208), (.505, .266, .229), stamp="2027-01-16T10:15:00Z")
    said, rows = part(tap(tmp_path, tree(**{"2027-01-16": {DAY: was}, "2027-01-17": {DAY: b}}), docs=[b])["after"])
    first, second = rows.values()
    assert first.endswith("before the start The forecast for this game was held at this comparison.") and "%" not in first
    assert "54.0%" in second and "cannot tell" not in second and "at the first comparison we hold" not in said


def test_a_game_called_off_in_a_file_found_says_so(tmp_path):
    gone = at(utc(17, 13, 25), (.548, .249, .203), (.509, .264, .227), closing=True)
    gone["predictions"] = gone["predictions"][1:]
    gone["closing"]["called_off"] = [{"match_id": 1, "status": "POSTPONED"}]
    got = tap(tmp_path, tree(**{"2027-01-17": {DAY: B, SUN_LAST: gone}}))
    assert "This game was postponed, so no forecast is shown." in got["after"] and "Corley v Dunmore" in got["after"]


def test_only_comparisons_before_the_start_and_for_this_date_of_the_game_count(tmp_path):
    moved = at(utc(16, 11, 5), (.521, .260, .219), (.501, .268, .231), ko=datetime(2027, 1, 18, 20))      # it was Monday's, and is Sunday's now
    late = at(utc(17, 14, 5), (.600, .220, .180), (.509, .264, .227))
    said, rows = part(tap(tmp_path, tree(**{"2027-01-16": {DAY: moved}, "2027-01-17": {DAY: late}}), docs=[B])["after"])
    assert not rows and said.startswith("Only one comparison of this game was found, made Sun, Jan 17, 6:05 AM ET, so there is nothing to set beside it.")
    assert "What we compared when this game had a different start time is left out." in said and "60.0%" not in said


def test_a_shadows_file_is_never_a_comparison(tmp_path):
    for top in ({"engine": "model_shadow"}, {"certification": "uncertified"}):
        said, rows = part(tap(tmp_path, tree(**{"2027-01-16": {DAY: {**A, **top}}, "2027-01-17": {DAY: B}}))["after"])
        assert not rows and said.startswith("Only one comparison")


def test_a_part_that_does_not_read_is_said_and_can_be_asked_again(tmp_path):
    part_of = "Some of the files could not be read, so a comparison may be missing here. Try again"
    for bad in ("host/2027-01-16", f"host/2027-01-16/{DAY}", f"host/2027-01-17/{SUN_LAST}"):
        got = tap(tmp_path, THREE, fail=[bad])
        said, rows = part(got["after"])
        assert part_of in said and len(rows) == 2 and got["state"] == {"PL Aldmere v Brackwell": "done"}
        # the second try reads again only what did not read
        again = tap(tmp_path, THREE, fail=[bad], then='FAIL=[]; const n=asked.length; press("PL Aldmere v Brackwell"); await settle(); out.more=asked.slice(n);')
        assert len(part(again["after"])[1]) == 3 and "could not be read" not in part(again["after"])[0]
        assert bad in again["more"] and [x for x in again["more"] if x.startswith("host/2027-01-16/")] == ([bad] if bad.startswith("host/2027-01-16/") else
                                                                                                          [f"host/2027-01-16/{DAY}"] if bad == "host/2027-01-16" else [])
    for bad in (["host"], ["host/2027-01-16", "host/2027-01-17"]):
        got = tap(tmp_path, THREE, fail=bad)
        assert part(got["after"]) == ("The earlier comparisons could not be read, so nothing is said of them. Try again", {})
    assert part(tap(tmp_path, THREE, ready=False)["after"])[0] == (
        "The files are read through your GitHub connector, which is not connected in this view, so the earlier comparisons were not looked for. Try again")


def test_a_second_game_of_the_round_reads_no_file_of_a_day_that_is_over_twice(tmp_path):
    got = tap(tmp_path, THREE, then='press("PL Corley v Dunmore"); await settle();')
    assert got["asked"].count(f"host/2027-01-16/{DAY}") == 1 and got["asked"].count(f"host/2027-01-17/{DAY}") == 2
    assert len(part(got["after"])[1]) == len(part(got["after"], "Corley")[1]) == 3


def test_a_new_load_begins_again_and_an_older_search_says_nothing_after_it(tmp_path):
    got = tap(tmp_path, THREE, then="modelPastClear(); drawModelCards();")
    assert part(got["after"])[0].endswith("Find them") and got["state"] == {}
    late = tap(tmp_path, THREE, then='press("PL Aldmere v Brackwell"); press("PL Aldmere v Brackwell"); modelPastClear(); drawModelCards(); await settle();')
    assert part(late["after"])[0].endswith("Find them") and late["state"] == {}
    html = _cockpit()
    assert "modelPastClear();" in _fn(html, "loadDocs")


def test_the_names_and_the_days_looked_in_are_the_hosts_own(tmp_path):
    """The two names are the ones the host writes, and no day on which it writes a round's file lies outside the folders read."""
    html = _cockpit()
    got = page(tmp_path, "say([MODEL_COMPETITIONS.PL.day.source,MODEL_COMPETITIONS.PL.last.source,MODEL_PAST_DAYS]);", html)
    day_re, last_re, back = re.compile(got[0].replace("\\/", "/")), re.compile(got[1]), got[2]
    assert last_re.match(closing.closing_name("SOCCER", utc(17, 14))).groups() == ("2027-01-17", "14", "00")
    for n in range(28):
        written = date(2027, 1, 4) + timedelta(days=n)
        a, b = day_re.match(closing.slate_file("SOCCER", written)).groups()
        assert a <= written.isoformat()
        assert (date.fromisoformat(b) - (written - timedelta(days=1))).days <= back                 # written by hand the day before, too
    assert not day_re.match("soccer_PL_results_2027-01-16.json") and not day_re.match("soccer_PL_2027-01-16_to_2027-01-19_x.json")


def test_a_competition_with_no_named_files_says_so_and_offers_no_tap(tmp_path):
    docs = [{**B, "competition_code": "ELC", "predictions": [{**r, "competition": "ELC"} for r in B["predictions"]]}]
    cover = {"date": "2027-01-17", "competitions": [{"code": "ELC", "status": "LIVE"}]}
    got = tap(tmp_path, THREE, docs=docs, cover=cover, key="ELC Aldmere v Brackwell")
    assert part(got["after"])[0] == "Not available yet for this competition." and got["asked"] == []


def test_the_days_own_game_at_noon_and_the_words(tmp_path):
    """A Saturday game: the day's list and the run before its kick-off lie in one folder."""
    a = at(utc(16, 9, 5), (.612, .221, .167), (.555, .250, .195), ko=KO)
    z = at(utc(16, 14, 25), (.605, .224, .171), (.560, .247, .193), ko=KO, closing=True)
    got = tap(tmp_path, tree(**{"2027-01-16": {DAY: a, LAST: z}}), docs=[a], cover=COVER, now=NOW)
    said, rows = part(got["after"])
    assert len(rows) == 2 and "61.2% at the first comparison we hold and 60.5% at the last" in said
    assert not words.offences(words.shown(got["after"]))
