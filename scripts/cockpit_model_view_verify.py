"""
Cockpit "Model" tab headless verification (#1266; ARCHITECT addendum 646, its points ruled by addendum 834 item 3).

Loads made-up mirror files through a stubbed connector, as "Load latest from host" does, and opens the Model tab at phone
width and at desktop width. The games, the Desk's own blocks and the results are those of tests/test_cockpit_model_view.py,
which holds each sentence; this script holds what only a browser shows. Checks:
- a game that the mirror's hourly card holds, and no comparison yet, shows no forecast;
- the tab opens its view, hides the others, and the page still opens and lands after a load as it did before;
- one card for each game of the list's own day with a live model, none without the coverage file;
- once the start passes with the tab open, only the game of the run before kick-off reads "Kicked off at";
- the reader finds the last match day by itself once the connector is in use, and asks for no path but the mirror's;
- "How the outlook changed" is read at its own tap, from one game's files in the dated folders (addendum 834 item 3(13));
  its table breaks no figure or name in two at 320 pixels and no sentence under it runs past its box; a look that ends moves neither
  the card being read nor the focus, nor the last match day, nor a row of the Live board; the table opens below the button; a card
  that its own look finds held comes onto the screen; two cards of one pair of teams keep their expanders apart;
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
from tests import test_cockpit_live_board as board  # noqa: E402
from tests import test_cockpit_model_view as made  # noqa: E402

CHECKS = []
NOW = "2027-01-16T14:30:00Z"
# a word of the table on how the outlook changed that stands on two lines
BROKEN = """()=>[...document.querySelectorAll('#modelCards details[open] .mv-res td,#modelCards details[open] .mv-res th')].map(c=>{ const r=document.createRange(), out=[],
  w=document.createTreeWalker(c,NodeFilter.SHOW_TEXT); for(let n;n=w.nextNode();) for(const m of n.data.matchAll(/\\S+/g)){ r.setStart(n,m.index); r.setEnd(n,m.index+m[0].length);
    if(new Set([...r.getClientRects()].map(x=>Math.round(x.top))).size>1) out.push(m[0]); } return out; }).flat()"""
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
    day, early = "soccer_PL_results_{}.json".format, made.desk(rows, made.AS_OF.replace(hour=7))
    tree = made.tree(**{"2027-01-16": {day("2027-01-15"): made.results([], "2027-01-15", vs="none"),
                                       "soccer_PL_2027-01-16_to_2027-01-19.json": early, "closing_SOCCER_2027-01-16T1500Z.json": run},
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
        asked = page.evaluate("window.asked.length")
        page.locator("#modelCards button.mv-past").first.click()
        page.wait_for_function("Object.values(modelPast).some(x=>x.state==='done')")
        past = page.locator("#modelCards details[open] .mv-res tbody")
        check("a tap shows how one game's outlook changed, oldest first", past.count() == 3 and "2:05 AM ET" in past.first.inner_text(), past.count())
        check("it read that game's own files alone, and the expander stayed open", page.evaluate("n=>window.asked.slice(n)", asked) == [
            "host", "host/2027-01-16", "host/2027-01-16/soccer_PL_2027-01-16_to_2027-01-19.json", "host/2027-01-16/closing_SOCCER_2027-01-16T1500Z.json"])
        check("the button tapped is gone, and its expander's line holds the focus", page.evaluate(
            "document.activeElement.tagName==='SUMMARY'&&document.activeElement.closest('details')===document.querySelector('#modelCards details[open]')"))
        check("it says when it looked, and offers to look again", "These were looked for at Sat, Jan 16, 9:30 AM ET." in page.locator("#modelCards").inner_text()
              and page.locator("#modelCards details[open] button.mv-past").inner_text() == "Look again")
        page.locator("#modelCards details[open] button.mv-past").focus()
        during = page.evaluate("()=>{ document.activeElement.click(); return document.activeElement.innerText; }")
        page.wait_for_function("Object.values(modelPast).every(x=>x.state==='done')")
        now = page.evaluate("document.activeElement.innerText")
        check("a later look has the focus on the line that says so, and at its end on the button", "Looking for the earlier comparisons" in during and now == "Look again", [during[:60], now[:60]])
        for w in (320, width):
            page.set_viewport_size({"width": w, "height": 900})
            check(f"at {w} px no figure or name of that table is broken in two, and the page does not scroll sideways", page.evaluate(BROKEN) == []
                  and not page.evaluate("document.documentElement.scrollWidth>innerWidth"), page.evaluate(BROKEN)[:6])
        # a look for the second card ends while the sixth is being read, the focus on its own button
        place = "()=>{ const a=document.querySelectorAll('#modelCards article')[5]; return Math.round(a.getBoundingClientRect().top); }"
        page.evaluate("""()=>{ const a=document.querySelectorAll('#modelCards article'); for(const i of [1,5]) a[i].querySelector('details').open=true;
          a[5].querySelector('button.mv-past').focus(); a[5].scrollIntoView({block:'center'}); }""")
        was = page.evaluate(place)
        page.evaluate("modelFindPast(document.querySelectorAll('#modelCards article')[1].querySelector('button.mv-past').dataset.k)")
        check("a look that ends above the reader moves neither the card being read nor the focus", page.locator("#modelCards article").nth(1).locator(".mv-res tbody").count() > 1
              and abs(page.evaluate(place) - was) <= 1 and page.evaluate("document.activeElement===document.querySelectorAll('#modelCards article')[5].querySelector('button.mv-past')"),
              [was, page.evaluate(place), page.evaluate("document.activeElement.outerHTML.slice(0,80)")])
        page.evaluate("document.querySelectorAll('#modelCards article details').forEach((d,i)=>{ if(i) d.open=false; })")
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
        page.clock.fast_forward(8 * 3600 * 1000)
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


# the last is the fourth's pair at a later start
PAIRS = [("Ashby", "Birkdale"), ("Colne", "Driffield"), ("Middlesbrough", "Southampton"), ("Norwood", "Oundle"), ("Norwood", "Oundle")]
# the lines of the sentences under each comparison that run past the edge of the table's box
CUT = """()=>[...document.querySelectorAll('#modelCards .mv-res tbody :is(th,td)[colspan]')].flatMap(c=>{ const edge=c.closest('.tablewrap').getBoundingClientRect().right+1, r=document.createRange(); r.selectNodeContents(c);
  return [...r.getClientRects()].filter(x=>x.right>edge).map(x=>Math.round(x.right-edge)); })"""
ONES = "[...document.querySelectorAll('#modelCards article')].filter(a=>a.innerText.includes('Norwood v Oundle'))"
FOCUS = "(()=>{ const a=document.activeElement; return a.tagName+' '+a.innerText.slice(0,40); })()"


def five(run_marks=(1, 2), day_marks=()):
    """The mirror with five games: the morning's list, the run before the first kick-off and a match day before them."""
    late = made.KO + timedelta(hours=3, minutes=30)
    start = lambda i: late if i == 5 else made.KO
    rows = lambda marks=(): [made.game(i, h, a, **made.GOOD, ko=start(i), mark="mismatch" if i in marks else None) for i, (h, a) in enumerate(PAIRS, 1)]
    hour = board.card(*[board.row(i, h, a, start(i).isoformat(), "PL", books=(.5, .27, .23), kalshi=(.5, .27, .24), model=board.model())
                        for i, (h, a) in enumerate(PAIRS, 1)], at=made.AS_OF.strftime("%Y-%m-%dT%H:%M:%SZ"))
    latest = {"soccer_PL.json": made.desk(rows()), "results_tally.json": made.TALLY, "window_24h.json": hour, "coverage.json": {**made.COVER, "kind": "coverage_v1"}}
    tree = made.tree(**{"2027-01-16": {"soccer_PL_2027-01-16_to_2027-01-19.json": made.desk(rows(day_marks), made.AS_OF.replace(hour=7)),
                                       "closing_SOCCER_2027-01-16T1500Z.json": made.desk(rows(run_marks)[:4], made.AS_OF.replace(hour=14, minute=25), True)},
                        "2027-01-10": {"soccer_PL_results_2027-01-09.json": made.results()}})
    tree["host/latest"] = [{"name": n, "path": f"host/latest/{n}", "type": "file"} for n in latest]
    return {**tree, **{f"host/latest/{n}": d for n, d in latest.items()}}


def reading(pw):
    """Where the reader is when a look ends: each case in a page of its own."""
    print("what a look leaves in its place")
    browser = pw.chromium.launch(ignore_default_args=["--hide-scrollbars"])

    def fresh(w=390, h=844, tree=None):
        page = browser.new_context(viewport={"width": w, "height": h}).new_page()
        page.clock.install(time=NOW)
        page.add_init_script(f"({CONNECTOR})({json.dumps(tree or five())})")
        page.goto((ROOT / "tools" / "cockpit.html").as_uri())
        page.click("#ghLatestBtn")
        page.wait_for_function("document.getElementById('ghNote').textContent.includes('Loaded')")
        page.click("#tabModel")
        page.wait_for_function("modelLast.state==='done'")
        return page

    def card(page, n):
        return page.locator("#modelCards article").nth(n)

    def put(page, what, at):
        """Scroll until `what` stands at `at` of the screen's height."""
        page.evaluate(f"at=>scrollBy({{top:({what}).getBoundingClientRect().top-innerHeight*at,behavior:'instant'}})", at)

    def ended(page):
        page.wait_for_function("Object.values(modelPast).some(x=>x.state==='done')")

    def press(page, n, at=None, mouse=True):
        """The n-th card's own button, pressed where it stands."""
        b = card(page, n).locator("button.mv-past")
        if at is not None:
            put(page, f"document.querySelectorAll('#modelCards article')[{n}].querySelector('button.mv-past')", at)
        b.click() if mouse else b.evaluate("b=>b.click()")
        ended(page)

    def moved(page, what, at):
        """How far `what` moves, in pixels, when the third card's look ends, pressed out of sight: it stood at `at` of the screen's height."""
        top = f"()=>({what}).getBoundingClientRect().top"
        put(page, what, at)
        was = page.evaluate(top)
        press(page, 2, mouse=False)
        return round(page.evaluate(top) - was)

    def opened(page, n, k=0):
        card(page, n).locator("details").nth(k).evaluate("d=>{ d.open=true; }")
        return page

    far = moved(opened(fresh(), 2), "document.querySelector('#modelLastDay')", .45)
    check("the last match day stays where it was", abs(far) <= 1, far)
    far = moved(opened(opened(fresh(), 2), 2, 1), "document.querySelectorAll('#modelCards article')[2].querySelectorAll('details')[1]", .3)
    check("and so does the other expander of the same card", abs(far) <= 1, far)
    far = moved(opened(fresh(), 2), f"{ONES}[1]", .3)
    check("and so does the second of two cards of one pair", abs(far) <= 1, far)
    page = fresh()
    page.click("#tabBoard")
    far = moved(page, "[...document.querySelectorAll('#boardBody tr[data-match]')].find(r=>r.dataset.match==='5')", .4)
    held = page.locator("#boardBody").evaluate("e=>e.textContent.split('is held').length-1")
    check("and so does a row of the Live board when two games above it turn out to be held", abs(far) <= 1 and held == 2, [far, held])

    lost = []
    for w, h in ((320, 568), (390, 844), (1100, 800)):
        for at in (.3, .6, .9):
            page = opened(fresh(w, h), 1)
            press(page, 1, at)
            held, top, bottom = card(page, 1).evaluate("a=>[a.innerText.includes('is held'),a.getBoundingClientRect().top,a.getBoundingClientRect().bottom]")
            if not (held and 0 <= top and bottom <= h):
                lost.append([w, at, held, round(top), round(bottom)])
    check("a card that its own look finds held stands on the screen, wherever its button was pressed", not lost, lost)
    page = opened(fresh(), 1)
    card(page, 1).locator("button.mv-past").focus()
    page.keyboard.press("Enter")
    ended(page)
    check("and by keyboard the focus is then on its name", page.evaluate(FOCUS) == "H3 Colne v Driffield", page.evaluate(FOCUS))

    page = opened(fresh(), 2)
    press(page, 2, .2)
    top = card(page, 2).locator(".mv-res").evaluate("t=>t.getBoundingClientRect().top")
    check("a table asked for high on the screen opens below the button, not above the screen", .2 * 844 <= top <= .5 * 844, top)
    page = opened(fresh(), 2)
    put(page, "document.querySelectorAll('#modelCards article')[2].querySelector('button.mv-past')", .5)
    next_ = "document.querySelectorAll('#modelCards article')[3].getBoundingClientRect().top"
    was = page.evaluate("()=>{ const c=document.querySelectorAll('#modelCards article'), b=c[2].querySelector('button.mv-past'); b.focus(); b.click(); scrollBy({top:" + next_ + "-innerHeight*.2,behavior:'instant'}); return " + next_ + "; }")
    ended(page)
    check("but a reader who has scrolled on meanwhile stays at the next card", abs(page.evaluate(next_) - was) <= 1, [was, page.evaluate(next_)])

    page = opened(fresh(), 3)
    press(page, 3)
    state = f"{ONES}.map(a=>[a.innerText.includes('is held'),[...a.querySelectorAll('details')].map(d=>d.open),a.contains(document.activeElement)])"
    check("of two cards of one pair the one that was opened is open, and has the focus", page.evaluate(state) == [[False, [True, False], True], [False, [False, False], False]], page.evaluate(state))
    for n, want in ((3, [[True, [], True], [False, [False, False], False]]), (4, [[True, [], False], [False, [True, False], True]])):
        page = opened(fresh(tree=five(run_marks=(4,))), n)
        press(page, n)
        check(f"and the same where the first of them turns out to be held, with the {'first' if n == 3 else 'second'} one opened", page.evaluate(state) == want, page.evaluate(state))

    page = opened(fresh(320, 568, five(day_marks=(3,))), 2)
    press(page, 2)
    words_ = card(page, 2).locator(".mv-res").inner_text()
    check("at 320 px, beside a scroll bar and with long names, no sentence under a comparison runs past its box", "was held at this comparison" in words_
          and page.evaluate("innerWidth-document.documentElement.clientWidth") > 0 and page.evaluate(CUT) == [], page.evaluate(CUT)[:6])
    browser.close()


def main():
    ap = argparse.ArgumentParser(description=__doc__.strip().splitlines()[0])
    ap.add_argument("--shots", help="a folder for the screenshots; none are taken without it")
    a = ap.parse_args()
    with sync_playwright() as pw:
        run(pw, 390, False, "Asia/Tokyo", a.shots)
        run(pw, 1100, True, "America/New_York", a.shots)
        run(pw, 390, False, "UTC", None, cover=False)
        reading(pw)
    print(f"{sum(CHECKS)}/{len(CHECKS)} checks passed")
    return 0 if all(CHECKS) else 1


if __name__ == "__main__":
    sys.exit(main())
