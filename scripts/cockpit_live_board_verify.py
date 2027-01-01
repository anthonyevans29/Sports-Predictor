"""
Cockpit "Live board" tab headless verification (#1266; ARCHITECT addendum 646, its points ruled by addendum 834 item 3).

Loads a made-up hourly card through a stubbed connector, as "Load latest from host" does, and opens the Live board tab at
phone width and at desktop width. The rows are those of tests/test_cockpit_live_board.py, which holds each figure and
sentence; this script holds what only a browser shows. Checks:
- before a load it says so; a load still lands where it did, not on this tab; the tab hides the other views;
- one row for each game of the card, in groups by the part of the day and the region, each price's age in words;
- on a phone every figure carries its own column's name, and on a wide screen the names are the table's head;
- a game that starts with the tab open reads "Started"; the expanders are closed until tapped and stay open over a redraw;
- a game the card says is postponed is named so on the Model tab too, before its start (addendum 852 item 1(b));
- nothing scrolls sideways; no page error; the shown words hold none of the banned ones and no player's name;
- the times are New York's in a browser set to another zone.
Writes nothing to the repo (two screenshots, where --shots names a folder); no database, no network. Needs Playwright and
Chromium.
Run:  python3 scripts/cockpit_live_board_verify.py [--shots FOLDER]
"""
import argparse
import json
import os
import sys
from pathlib import Path

from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
os.environ.setdefault("DATABASE_URL", "sqlite://")      # the Desk's module alone is used; no database file is ever opened

from scripts.cockpit_model_view_verify import CHECKS, CONNECTOR, NOW, check  # noqa: E402
from tests import cockpit_words as words  # noqa: E402
from tests import test_cockpit_live_board as board  # noqa: E402
from tests import test_cockpit_model_view as made  # noqa: E402

THREE, GOOD = {"books": (.5, .3, .2), "kalshi": (.52, .3, .21)}, made.GOOD


def rows():
    r = board.row
    return [
        r(1, "Aldmere", "Brackwell", "2027-01-16T15:00:00", "PL", **THREE, model=board.model()),
        r(2, "Corley", "Dunmore", "2027-01-16T17:30:00", "PL", status="postponed", **THREE),
        r(3, "Eastry", "Fenwick", "2027-01-16T20:00:00", "PL", books=None, kalshi=(.4, .3, .33), prediction_withheld="reversed"),
        r(4, "A Town With A Rather Long Name Indeed", "Grantholme Wanderers Athletic", "2027-01-17T00:00:00", "NHL",
          stamp="2027-01-13T15:00:00"),
        r(5, "Harrow", "Ilminster", "2027-01-17T00:30:00", "NBA", books=None),
        r(6, "Player One", "Player Two", "2027-01-17T03:00:00", "ATP", books=None),
        r(7, "Jarrow", "Kelso", "2027-01-17T12:30:00", "PL", books=(.5, .3, .2), kalshi=None, stamp=None),
    ]


def mirror():
    slate = made.desk([made.game(1, "Aldmere", "Brackwell", **GOOD), made.game(2, "Corley", "Dunmore", **GOOD, ko=made.KO.replace(hour=17, minute=30))])
    latest = {"soccer_PL.json": slate, "coverage.json": {**made.COVER, "kind": "coverage_v1"},
              "window_24h.json": board.card(*rows())}
    return {"host": [], "host/latest": [{"name": n, "path": f"host/latest/{n}", "type": "file"} for n in latest],
            **{f"host/latest/{n}": d for n, d in latest.items()}}


def run(pw, width, dark, zone, shots):
    print(f"{width} px, {'dark' if dark else 'light'}, browser zone {zone}")
    browser = pw.chromium.launch()
    page = browser.new_context(viewport={"width": width, "height": 900}, device_scale_factor=2 if shots else 1, timezone_id=zone,
                               color_scheme="dark" if dark else "light").new_page()
    errors = []
    page.on("pageerror", lambda e: errors.append(str(e)))
    page.clock.install(time=NOW)
    page.add_init_script(f"({CONNECTOR})({json.dumps(mirror())})")
    page.goto((ROOT / "tools" / "cockpit.html").as_uri())
    page.wait_for_timeout(200)
    hidden = "id=>document.getElementById(id).hidden"
    page.click("#tabBoard")
    check("before a load it says no list is loaded", page.inner_text("#boardBody").strip() == "No list of games is loaded yet.")
    page.click("#ghLatestBtn")
    page.wait_for_function("document.getElementById('ghNote').textContent.includes('Loaded')")
    check("a load still lands where it did, not on this tab", page.evaluate(hidden, "boardView"))
    page.click("#tabBoard")
    check("the tab hides the other views", not page.evaluate(hidden, "boardView") and all(
        page.evaluate(hidden, v) for v in ("todayView", "nextView", "modelView", "deskView", "ledgerView", "cardView")))
    text = page.inner_text("#boardBody")
    ids = page.locator("#boardBody tr[data-match]").evaluate_all("r=>r.map(x=>+x.dataset.match)")
    check("one row for each game of the card, earliest first in its group", ids == [1, 2, 3, 4, 5, 6, 7], ids)
    heads = page.locator("#boardBody h2").all_inner_texts()
    check("the groups: the part of the day and the region", heads == [
        "This morning · Europe", "This afternoon · Europe", "Tonight · North America", "Tonight · Tennis", "Sunday · Europe"], heads)
    check("each price's age is in words", [page.locator(f"tr[data-match='{i}'] .bd-age").inner_text().split("\n")[-1].strip() for i in range(1, 8)] == [
        "Updated 3 h 5 min before this list", "–", "No prices yet", "Old: updated 2 days before this list", "None stored for NBA",
        "None stored for ATP Tour", "Update time unknown"], text)
    labels = page.locator("tr[data-match='1'] td").evaluate_all("t=>t.map(x=>getComputedStyle(x,'::before').content.replaceAll('\"',''))")
    shown_head = page.locator("#boardBody thead").first.evaluate("e=>e.getBoundingClientRect().width>200")
    check("a phone's figures carry their column's names, a wide screen's stand under the table's head",
          labels[3:] == board_heads(page)[3:] and not shown_head if width < 1000 else set(labels) <= {"none", "normal"} and shown_head, labels)
    check("the expanders are closed until they are tapped", page.locator("#boardBody details[open]").count() == 0)
    page.locator("tr[data-match='1'] summary").click()
    more = page.inner_text("tr[data-match='1'] details")
    check("one tap shows every side's price and the forecast", "The draw 30.0%" in more and "The model's most likely outcome: a win for Aldmere, 61.2%." in more, more)
    page.click("#tabModel")
    cards = page.inner_text("#modelCards")
    check("the card's postponement is named on the Model tab before the start",
          "This game was postponed, so no forecast is shown." in cards and "This game was postponed" not in cards.split("Corley")[0], cards[:300])
    page.click("#tabBoard")
    check("the expander is open still when the tab is opened again", page.locator("tr[data-match='1'] details[open]").count() == 1)
    before = page.inner_text("tr[data-match='1'] .bd-start").strip()
    page.clock.run_for(40 * 60 * 1000)
    after = page.inner_text("tr[data-match='1'] .bd-start").strip()
    check("a start passes with the tab open: the row stays and says so", (before.split("\n")[-1], after.split("\n")[-1]) == ("10:00 AM ET", "Started 10:00 AM ET"), [before, after])
    check("and the expander is open after that redraw", page.locator("tr[data-match='1'] details[open]").count() == 1)
    page.evaluate("document.querySelectorAll('#boardBody details').forEach(d=>d.open=true)")
    wide = page.evaluate("[document.documentElement.scrollWidth,innerWidth]")
    check("nothing scrolls sideways", wide[0] <= wide[1], wide)
    # a word broken in two, or a cell that spills over: no figure or name may be, at any width
    tight = page.evaluate("""()=>[...document.querySelectorAll('#boardBody td,#boardBody th')].filter(c=>getComputedStyle(c.closest('thead')||c).position!=='absolute')
      .map(c=>{ const r=document.createRange(), out=[]; if(c.scrollWidth>c.clientWidth+1) out.push('spills: '+c.textContent);
        const w=document.createTreeWalker(c,NodeFilter.SHOW_TEXT); for(let n;n=w.nextNode();) if(n.parentElement.getClientRects().length) for(const m of n.data.matchAll(/\\S+/g)){
          r.setStart(n,m.index); r.setEnd(n,m.index+m[0].length); if(new Set([...r.getClientRects()].map(x=>Math.round(x.top))).size>1) out.push('broken: '+m[0]); }
        return out; }).flat()""")
    check("no word is broken in two and no cell spills", not tight, tight[:6])
    if width >= 1000:
        lefts = page.locator("#boardBody thead tr").evaluate_all("t=>[...new Set(t.map(r=>[...r.children].map(c=>Math.round(c.getBoundingClientRect().left)).join()))]")
        check("the groups' columns stand under one another", len(lefts) == 1, lefts)
    raw = page.locator("#boardBody").evaluate("e=>e.innerHTML")
    bad = words.offences(words.shown(raw))
    check("no banned word is shown", not bad, bad)
    check("no player's name is in the page, shown or not", "Marker Player" not in raw)
    check("the times are New York's", "Updated 9:05 AM ET" in text and "7:00 PM ET" in text)
    check("no page error", not errors, errors[:3])
    if shots:
        Path(shots).mkdir(parents=True, exist_ok=True)
        page.evaluate("document.querySelectorAll('#boardBody details').forEach((d,i)=>d.open=i<1)")
        page.locator("#boardView").screenshot(path=str(Path(shots) / f"board_{width}{'_dark' if dark else ''}.png"))
    browser.close()


def board_heads(page):
    return page.locator("#boardBody thead").first.locator("th").evaluate_all("t=>t.map(x=>x.textContent)")


def main():
    ap = argparse.ArgumentParser(description=__doc__.strip().splitlines()[0])
    ap.add_argument("--shots", help="a folder for the screenshots; none are taken without it")
    a = ap.parse_args()
    with sync_playwright() as pw:
        run(pw, 390, False, "Asia/Tokyo", a.shots)
        run(pw, 1100, True, "America/New_York", a.shots)
        run(pw, 320, False, "UTC", None)
        run(pw, 800, False, "UTC", None)
    print(f"{sum(CHECKS)}/{len(CHECKS)} checks passed")
    return 0 if all(CHECKS) else 1


if __name__ == "__main__":
    sys.exit(main())
