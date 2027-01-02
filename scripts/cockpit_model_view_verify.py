"""
Cockpit "Model" tab headless verification (#1266; ARCHITECT addendum 646, its points ruled by addendum 834 item 3).

Loads made-up mirror files through a stubbed connector, as "Load latest from host" does, and opens the Model tab at phone
width and at desktop width. The games, the Desk's own blocks and the results are those of tests/test_cockpit_model_view.py,
which holds each sentence; this script holds what only a browser shows. Checks:
- a game that the mirror's hourly card holds, and no comparison yet, shows no forecast;
- what the host said of a game, its mark or that it is off, stands when the laptop's files are loaded after the host's, though
  the laptop has the game at another start: on this tab and on the Live board (876 item 2(a));
- the tab opens its view, hides the others, and the page still opens and lands after a load as it did before;
- one card for each game of the list's own day with a live model, none without the coverage file;
- once the start passes with the tab open, only the game of the run before kick-off reads "Kicked off at";
- the reader finds the last match day by itself once the connector is in use, and asks for no path but the mirror's;
- the expanders are closed until they are tapped, and stay open when the last match day arrives;
- nothing scrolls sideways at 390 pixels; no page error; the shown words hold none of the banned ones;
- the times are New York's in a browser set to another zone.
Writes nothing to the repo (two screenshots, where --shots names a folder); no database, no network. Needs Playwright and
Chromium.
Run:  python3 scripts/cockpit_model_view_verify.py [--shots FOLDER]
"""
import argparse
import json
import os
import sys
from datetime import timedelta
from pathlib import Path

from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
os.environ.setdefault("DATABASE_URL", "sqlite://")      # the Desk's module alone is used; no database file is ever opened

from tests import cockpit_words as words  # noqa: E402
from tests import test_cockpit_model_view as made  # noqa: E402

CHECKS = []
NOW = "2027-01-16T14:30:00Z"
CONNECTOR = """(tree)=>{ window.asked=[]; window.claude={use:async n=>{ if(n!=="mcp") throw new Error(n);
  return {listTools:async()=>({servers:[{server:"GitHub",tools:[{name:"get_file_contents"}]}]}),
    callTool:async(s,t,a)=>{ window.asked.push(a.path); if(!(a.path in tree)) throw Object.assign(new Error("404 Not Found"),{code:"tool_error"});
      return {content:[{type:"text",text:JSON.stringify(tree[a.path])}]}; }}; }}; }"""


def check(label, ok, detail=""):
    CHECKS.append(bool(ok))
    print(f"  {'PASS' if ok else 'FAIL'}  {label}" + (f"  — {detail}" if detail and not ok else ""))


def mirror(cover=True):
    rows = [made.game(i, f"Aldmere {i}", f"Brackwell {i}", **s[0]) for i, s in enumerate(made.SENTENCES.values(), 1)]
    rows.append(made.game(90, "Corley", "Dunmore", **made.GOOD, mark="reversed"))
    rows.append(made.game(92, "Garston", "Hexby", **made.GOOD))         # held since by the hourly card alone
    run = made.desk(rows[:1], made.AS_OF.replace(hour=14, minute=25), True)
    elsewhere = made.game(91, "Eastry", "Fenwick", **made.GOOD, ko=made.KO + timedelta(days=1))
    latest = {"soccer_PL.json": made.desk(rows + [elsewhere]), "closing_SOCCER.json": run, "soccer_PL_results.json": made.results([], "2027-01-15", vs="none"),
              "results_tally.json": made.TALLY, "window_24h.json": made.hourly(home="Garston", away="Hexby", mark="reversed")}
    latest["window_24h.json"]["fixtures"][0]["match_id"] = 92
    if cover:
        latest["coverage.json"] = {**made.COVER, "kind": "coverage_v1"}
    day = "soccer_PL_results_{}.json".format
    tree = made.tree(**{"2027-01-16": {day("2027-01-15"): made.results([], "2027-01-15", vs="none")},
                        "2027-01-10": {day("2027-01-09"): made.results()}})
    tree["host/latest"] = [{"name": n, "path": f"host/latest/{n}", "type": "file"} for n in latest]
    return {**tree, **{f"host/latest/{n}": d for n, d in latest.items()}}, len(rows)


def run(pw, width, dark, zone, shots, cover=True):
    tree, n = mirror(cover)
    print(f"{width} px, {'dark' if dark else 'light'}, browser zone {zone}, coverage file {'loaded' if cover else 'missing'}")
    browser = pw.chromium.launch()
    page = browser.new_context(viewport={"width": width, "height": 900}, device_scale_factor=2 if shots else 1, timezone_id=zone,
                               color_scheme="dark" if dark else "light").new_page()
    errors = []
    page.on("pageerror", lambda e: errors.append(str(e)))
    page.clock.install(time=NOW)
    page.add_init_script(f"({CONNECTOR})({json.dumps(tree)})")
    page.goto((ROOT / "tools" / "cockpit.html").as_uri())
    page.wait_for_timeout(200)
    hidden = "id=>document.getElementById(id).hidden"
    first = page.evaluate("['cardView','deskView','modelView'].map(id=>document.getElementById(id)).filter(e=>e&&!e.hidden).map(e=>e.id)")
    check("the page does not open on the Model tab", "modelView" not in first, first)
    page.click("#tabModel")
    check("before a load it says nothing is loaded and offers the search",
          "No forecast is loaded yet." in page.inner_text("#modelView") and page.locator("#mvFind").count() == 1)
    check("and has asked the connector for nothing", page.evaluate("window.asked") == [])
    page.click("#ghLatestBtn")
    page.wait_for_function("document.getElementById('ghNote').textContent.includes('Loaded')")
    check("a load still lands where it did, not on the Model tab", page.evaluate(hidden, "modelView"))
    page.click("#tabModel")
    page.locator("#modelCards details").first.evaluate_all("d=>d.forEach(x=>x.open=true)") if cover else None
    page.wait_for_function("modelLast.state!=='reading'&&modelLast.state!=='idle'")
    check("the other views are hidden", all(page.evaluate(hidden, v) for v in ("todayView", "nextView", "deskView", "ledgerView")))
    cards = page.locator("#modelCards article").count()
    text = page.inner_text("#modelView")
    if cover:
        check("one card for each game of the list's day", cards == n, f"{cards} of {n}")
        held = page.locator("#modelCards article", has_text="Garston v Hexby").inner_text()
        check("the game that the hourly card alone holds shows no forecast", made.HELD in held and "%" not in held, held[:200])
        check("and the other day's game is said to have none", "It speaks for that day alone, so a game of the Premier League "
              "on another day has no card." in text and "Eastry v Fenwick" not in text)
        check("the last match day was found by the reader", "Last match day: Saturday, January 9" in text, page.evaluate("modelLast"))
        check("the opened expander stayed open when it arrived", page.locator("#modelCards details[open]").count() == 1)
        page.evaluate("document.querySelector('#modelLastDay details').open=true")
        page.click("#tabDesk")
        page.click("#tabModel")
        check("and the record's stays open over a tap of the tab", page.locator("#modelLastDay details[open]").count() == 1)
    else:
        check("no card, and it says why", cards == 0 and "The list of competitions with a live model was not loaded" in text)
        check("no last match day either", "Last match day:" not in text and "Log-loss" not in text)
    if cover:
        count = "e=>['Kicked off at','Its start time, 10:00 AM ET, has passed'].map(t=>e.innerText.split(t).length-1)"
        before = page.locator("#modelCards").evaluate(count)
        opened = page.locator("#modelCards details").first.evaluate("d=>[d.dataset.k,d.open]")
        page.clock.run_for(8 * 3600 * 1000)
        after = page.locator("#modelCards").evaluate(count)
        check("the start passes with the tab open: one game's run says it kicked off, the others' cards do not",
              before == [0, 0] and after == [1, n - 3], f"{before} before, {after} after, {n} cards, two of them held")
        check("and the expander is open after that redraw", opened[1] and page.evaluate(
            "k=>[...document.querySelectorAll('#modelCards details')].find(d=>d.dataset.k===k).open", opened[0]))
    page.evaluate("document.querySelectorAll('#modelView details').forEach(d=>d.open=true)")
    check("nothing scrolls sideways", not page.evaluate("document.documentElement.scrollWidth>innerWidth"))
    bad = words.offences(words.shown(page.locator("#modelView").evaluate("e=>e.innerHTML")))
    check("no banned word is shown", not bad, bad)
    if cover:
        check("the times are New York's", "Sat, Jan 16, 10:00 AM ET" in text)
    check("only the mirror's own paths were asked for", all(p == "host" or p.startswith("host/") for p in page.evaluate("window.asked")))
    check("no page error", not errors, errors[:3])
    if shots and cover:
        Path(shots).mkdir(parents=True, exist_ok=True)
        page.evaluate("document.querySelectorAll('#modelView details').forEach((d,i)=>d.open=i<2)")
        page.locator("#modelView").screenshot(path=str(Path(shots) / f"model_{width}{'_dark' if dark else ''}.png"))
    browser.close()


def two_machines(pw, apart):
    """The host's files, the laptop's, the host's again, each by the button a reader presses."""
    print(f"the laptop's files after the host's, its starts {apart} minutes later")
    def card(ids, start, mark=None):       # the hourly card, by the card's own fields
        doc = made.hourly(start=start.isoformat())
        doc["fixtures"] = [{**doc["fixtures"][0], "match_id": i, "home_team": h, "away_team": a, **({"prediction_withheld": mark} if mark and h == "Garston" else {})}
                           for i, (h, a) in zip(ids, (("Aldmere", "Brackwell"), ("Garston", "Hexby")))]
        return doc
    rows = lambda ids, start: [made.game(i, h, a, **made.GOOD, ko=start) for i, (h, a) in zip(ids, (("Aldmere", "Brackwell"), ("Garston", "Hexby")))]      # noqa: E731
    later = made.KO + timedelta(minutes=apart)
    off = made.desk([], made.AS_OF.replace(hour=14, minute=25), True)
    off["closing"]["called_off"] = [{"match_id": 1, "status": "POSTPONED"}]
    sides = {"host": {"soccer_PL.json": made.desk(rows((1, 92), made.KO)), "closing_SOCCER.json": off, "window_24h.json": card((1, 92), made.KO, "reversed")},
             "laptop": {"soccer_PL.json": made.desk(rows((71, 72), later), made.AS_OF.replace(hour=14, minute=27)), "window_24h.json": card((71, 72), later)}}
    tree = {}
    for role, files in sides.items():
        files["coverage.json"] = {**made.COVER, "kind": "coverage_v1"}
        tree[f"{role}/latest"] = [{"name": n, "path": f"{role}/latest/{n}", "type": "file"} for n in files]
        tree.update({f"{role}/latest/{n}": d for n, d in files.items()})
    browser = pw.chromium.launch()
    page, errors = browser.new_page(), []
    page.on("pageerror", lambda e: errors.append(str(e)))
    page.clock.install(time=NOW)
    page.add_init_script(f"({CONNECTOR})({json.dumps(tree)})")
    page.goto((ROOT / "tools" / "cockpit.html").as_uri())
    for role in ("host", "laptop", "host"):
        page.evaluate("v=>{ document.getElementById('ghLaptop').checked=v; document.getElementById('ghNote').textContent=''; }", role == "laptop")
        page.evaluate("document.getElementById('ghLatestBtn').click()")
        page.wait_for_function("document.getElementById('ghNote').textContent.includes('Loaded')")
        page.click("#tabModel")
        seen = {n: page.locator("#modelCards article", has_text=n).inner_text() for n in ("Aldmere v Brackwell", "Garston v Hexby")}
        check(f"the {role}'s files: the Model tab shows no forecast of either game, and says why", made.OFF in seen["Aldmere v Brackwell"]
              and made.HELD in seen["Garston v Hexby"] and "%" not in "".join(seen.values()), seen)
        page.click("#tabBoard")
        text = [" ".join(x.split()) for x in page.locator("#boardBody tr[data-match]").all_inner_texts()]
        check("and so does the Live board", len(text) == 2 and "Postponed" in text[0] and made.HELD in text[1] and "most likely outcome" not in " ".join(text), text)
    check("no page error", not errors, errors[:3])
    browser.close()


def main():
    ap = argparse.ArgumentParser(description=__doc__.strip().splitlines()[0])
    ap.add_argument("--shots", help="a folder for the screenshots; none are taken without it")
    a = ap.parse_args()
    with sync_playwright() as pw:
        run(pw, 390, False, "Asia/Tokyo", a.shots)
        run(pw, 1100, True, "America/New_York", a.shots)
        run(pw, 390, False, "UTC", None, cover=False)
        two_machines(pw, 0)
        two_machines(pw, 30)
    print(f"{sum(CHECKS)}/{len(CHECKS)} checks passed")
    return 0 if all(CHECKS) else 1


if __name__ == "__main__":
    sys.exit(main())
