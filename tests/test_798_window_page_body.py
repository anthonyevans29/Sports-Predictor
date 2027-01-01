"""THE WINDOW PAGE'S BODY (ARCHITECT 2026-12-24, addendum 798 item 3(d); Issue #1375).

The finding (798 item 3(a)): the body was the first 25 changes of a fire in the card's order, the title counted every
change, the priority was high where any change was urgent, in the body or not, and no line said that changes were left
out. The ruling, verbatim: "the urgent classes first in the body, then a changed call, then the rest in the card's order
as now; and, where the body shows fewer changes than the title counts, a last line that says how many it does not show.
With tests, my probe's case among them. No class is added or dropped, no threshold moves, the cap stays 25."

THE BYTES (ARCHITECT 2026-12-25, addendum 801 item 3): sp_notify.deliver sends the first 4000 bytes of a body, so a
long body lost its tail and the new last line first. Ruled, verbatim: "page_body builds the body to the bytes that are
sent. ONE constant names that limit: deliver cuts by it and page_body builds to it, so the two cannot part." 3(d): "your
two reproduced cases, each with the body inside the limit, the last line there, and the shown and the not shown summing
to the title's count; and that deliver cuts nothing from a body that page_body returns."

Made-up rows only; the pager reads a card file and sends through a stand-in for sp_notify.deliver, or, where the bytes
are the point, through the real deliver with only the network call replaced (no topic file is read: the environment
names a made-up topic and a local server that is never reached).
"""
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "deploy" / "hosting"))
import sp_window_page as wp  # noqa: E402

DAY = datetime(2026, 10, 4, 15, 30, tzinfo=timezone.utc)        # 11:30 ET: not quiet, after the digest hour
NIGHT = datetime(2026, 10, 5, 6, 0, tzinfo=timezone.utc)        # 02:00 ET: quiet hours


def _row(i, **g):
    return dict({"match_id": i, "home_team": f"Home{i:02d}", "away_team": f"Away{i:02d}", "sport": "nfl",
                 "competition": "NFL", "utc_date": "2026-10-04T17:00:00", "status": "scheduled",
                 "market": {"fair_prob": {"HOME": 0.6}}, "kalshi": None, "tier": "lean", "quarantine": False,
                 "venue_flag": None, "edge_pp": 3.0, "engine": "model_edge"}, **g)


def _card(rows):
    return {"fixtures": rows, "t90_signatures": {}}


def _pager(tmp_path, monkeypatch):
    monkeypatch.setenv("SP_RECEIPTS", str(tmp_path / "receipts.jsonl"))
    monkeypatch.setenv("SP_WINDOW_STATE", str(tmp_path / "ws.json"))
    sent = []
    import sp_notify
    monkeypatch.setattr(sp_notify, "deliver", lambda kind, title, body, extra=None, topic_var="NTFY_TOPIC",
                        priority="default": sent.append({"title": title, "body": body, "priority": priority}) or True)
    p = tmp_path / "card.json"

    def fire(rows, when=DAY):
        p.write_text(json.dumps(_card(rows)))
        sent.clear()
        rec = wp.run(p, now_utc=when)
        return rec, [s for s in sent if not s["title"].startswith("Next 24h digest")]
    return fire


def test_the_architects_probe_thirty_newly_priced_and_one_quarantine_in_one_fire(tmp_path, monkeypatch):
    """798 item 3(b), the probe: 30 rows newly priced and then one row's quarantine turned on, in one fire. Before:
    one page, titled 31 changes, at high priority, its body the 25 newly priced lines and not the quarantine's."""
    fire = _pager(tmp_path, monkeypatch)
    fire([_row(i, market=None) for i in range(1, 31)] + [_row(31)])           # baseline: 30 unpriced, one priced
    rec, pages = fire([_row(i) for i in range(1, 31)] + [_row(31, quarantine=True)])
    assert rec["deltas"]["new_priced"] == 30 and rec["deltas"]["quarantine"] == 1
    assert len(pages) == 1
    page = pages[0]
    assert page["title"] == "Next 24h: 31 change(s)"                           # the title counts every change
    assert page["priority"] == "high"                                          # as before
    body = page["body"].split("\n")
    # the quarantine comes first, then the first 24 newly priced in the card's order, then the line that says 6
    assert "Away31 @ Home31" in body[0] and body[1] == "  ↳ QUARANTINE ON"
    shown = [i for i in range(1, 32) if any(f"Away{i:02d} @ Home{i:02d}" in ln for ln in body)]
    assert shown == list(range(1, 25)) + [31]
    assert page["body"].count("  ↳ ") == wp.BODY_MAX == 25
    assert body[-1] == "+ 6 more change(s) not shown"


def test_the_order_is_urgent_then_a_changed_call_then_the_rest_each_in_the_cards_order():
    ds = [{"cls": c, "id": i} for i, c in enumerate(
        ["new_priced", "call", "quarantine", "tier", "line_move", "call", "stale", "kickoff", "model",
         "quarantine", "qb_news", "t90_news"])]
    got = [(d["cls"], d["id"]) for d in wp.body_order(ds)]
    assert got == [("quarantine", 2), ("line_move", 4), ("quarantine", 9),      # URGENT, in the card's order
                   ("call", 1), ("call", 5),                                    # then a changed call
                   ("new_priced", 0), ("tier", 3), ("stale", 6), ("kickoff", 7), ("model", 8),
                   ("qb_news", 10), ("t90_news", 11)]                           # then the rest, as now
    assert [d["id"] for d in ds] == list(range(12))                             # the list it was given is not moved


def test_the_last_line_comes_only_where_the_body_shows_fewer_than_the_title_counts(monkeypatch):
    monkeypatch.setattr(wp, "line", lambda d: f"L{d['id']}")
    many = lambda n: [{"cls": "new_priced", "id": i} for i in range(n)]
    assert wp.page_body(many(1)) == "L0"
    assert wp.page_body(many(25)).split("\n") == [f"L{i}" for i in range(25)]          # 25: all shown, no line
    assert wp.page_body(many(26)).split("\n") == [f"L{i}" for i in range(25)] + ["+ 1 more change(s) not shown"]
    assert wp.page_body(many(40)).split("\n")[-1] == "+ 15 more change(s) not shown"
    assert "not shown" not in wp.page_body(many(25))


def test_no_class_is_added_or_dropped_and_the_cap_stays_25():
    assert wp.BODY_MAX == 25
    assert wp.CLASSES == ("new_priced", "tier", "quarantine", "stale", "kickoff", "t90_news", "line_move", "model",
                          "call", "qb_news")
    assert wp.URGENT == ("quarantine", "line_move")
    assert wp.FRESHEN_CLASSES == ("t90_news", "line_move")
    assert wp.NOT_SHOWN.format(n=3) == "+ 3 more change(s) not shown"


def test_a_fire_with_no_urgent_or_call_change_pages_as_before(tmp_path, monkeypatch):
    """Under the cap and with no urgent or call change, the body is the card's order, line for line, as the old
    send[:25] made it, at default priority, with no last line."""
    fire = _pager(tmp_path, monkeypatch)
    fire([_row(i, market=None) for i in range(1, 4)] + [_row(4)])
    rec, pages = fire([_row(i) for i in range(1, 4)] + [_row(4, tier="strong")])
    assert len(pages) == 1 and pages[0]["title"] == "Next 24h: 4 change(s)" and pages[0]["priority"] == "default"
    heads = [ln for ln in pages[0]["body"].split("\n") if not ln.startswith("  ↳")]
    assert len(heads) == 4 and all(f"Away0{i} @ Home0{i}" in h for i, h in enumerate(heads, start=1))
    assert pages[0]["body"].endswith("  ↳ tier lean -> strong") and "not shown" not in pages[0]["body"]


def test_a_changed_call_comes_before_the_rest_on_a_real_card(tmp_path, monkeypatch):
    desk = lambda call, units: {"model": {"top_pick": "HOME", "top_pick_prob": 0.6, "model_version": "v1",
                                          "desk": {"call": call, "units": units, "edge_pp": 3.0}}}
    fire = _pager(tmp_path, monkeypatch)
    fire([_row(1, market=None), _row(2, market=None), _row(3, **desk("PASS", 0))])
    rec, pages = fire([_row(1), _row(2), _row(3, **desk("PLAY", 1))])
    assert rec["deltas"]["call"] == 1 and rec["deltas"]["new_priced"] == 2
    body = pages[0]["body"].split("\n")
    assert "Away03 @ Home03" in body[0] and body[1].startswith("  ↳ call changed:")
    assert "Away01 @ Home01" in body[2] and "Away02 @ Home02" in body[4]


def test_quiet_hours_page_only_the_urgent_and_the_last_line_counts_what_they_hold(tmp_path, monkeypatch):
    fire = _pager(tmp_path, monkeypatch)
    fire([_row(i) for i in range(1, 31)])
    rec, pages = fire([_row(i, quarantine=True, tier="strong") for i in range(1, 28)]
                      + [_row(i) for i in range(28, 31)], when=NIGHT)
    assert rec["quiet_hours"] and rec["suppressed"] == 27                  # the 27 tier changes are held, as before
    assert len(pages) == 1 and pages[0]["title"] == "Next 24h: 27 change(s)" and pages[0]["priority"] == "high"
    assert pages[0]["body"].count("  ↳ QUARANTINE ON") == 25
    assert pages[0]["body"].split("\n")[-1] == "+ 2 more change(s) not shown"


def test_run_sends_the_page_body_and_nothing_else_builds_one():
    src = (Path(__file__).resolve().parents[1] / "deploy" / "hosting" / "sp_window_page.py").read_text()
    run = src[src.index("def run("):src.index("def main(")]
    assert "body = page_body(send)" in run and "[:25]" not in run
    assert 'f"Next 24h: {len(send)} change(s)"' in run                     # the title still counts every change


# ---- THE BYTES THAT ARE SENT (addendum 801 item 3) ----------------------------------------------------------------

import sp_notify  # noqa: E402

# The line move of the review's PL case (801 item 3(d)): both venues alarm, so its line is among the longest a page has.
_LM = {"flag": "late-news?", "venues": {"book": {"from": 0.489, "to": 0.560, "move_pp": 7.1, "alarm": True},
                                        "kalshi": {"from": 0.480, "to": 0.560, "move_pp": 8.0, "alarm": True}}}


def _pl_row(i, **g):
    """The review's PL row: three-letter names, a certified model and a Desk PLAY call."""
    return dict({"match_id": i, "home_team": "Home", "away_team": "Away", "home_short": f"H{i:02d}",
                 "away_short": f"A{i:02d}", "sport": "soccer", "competition": "PL",
                 "utc_date": "2026-10-04T17:00:00", "status": "scheduled",
                 "market": {"fair_prob": {"HOME": 0.41, "DRAW": 0.27, "AWAY": 0.32}}, "kalshi": None,
                 "tier": "lean", "quarantine": False, "venue_flag": None, "edge_pp": 5.2, "engine": "model_edge",
                 "model": {"top_pick": "HOME", "top_pick_prob": 0.462, "model_version": "v22",
                           "certification": "certified",
                           "desk": {"call": "PLAY", "units": 1, "edge_pp": 5.1, "market_ref": 0.411}}}, **g)


def _nfl_model_row(i, ver):
    """The review's NFL row: an uncertified model and a market-only PASS; `ver` re-runs the model, one change a game."""
    return {"match_id": i, "home_team": f"H{i}", "away_team": f"A{i}", "home_short": "Bills", "away_short": "Chiefs",
            "sport": "nfl", "competition": "NFL", "utc_date": "2026-10-04T17:00:00", "status": "scheduled",
            "market": {"fair_prob": {"HOME": 0.584, "AWAY": 0.416}}, "kalshi": None, "tier": "lean",
            "quarantine": False, "venue_flag": None, "edge_pp": 2.8, "engine": "model_edge",
            "model": {"top_pick": "HOME", "top_pick_prob": 0.612 if ver == "a" else 0.631, "model_version": ver,
                      "certification": "uncertified",
                      "desk": {"call": "PASS", "units": 0, "edge_pp": 2.8, "market_ref": 0.584,
                               "pass_kind": "market_only"}}}


def _wire(tmp_path, monkeypatch):
    """The real run() and the real sp_notify.deliver; only urlopen is replaced, so the test sees the bytes that would
    reach ntfy. page_body is wrapped to keep what it was given and what it returned."""
    monkeypatch.setenv("SP_RECEIPTS", str(tmp_path / "receipts.jsonl"))
    monkeypatch.setenv("SP_WINDOW_STATE", str(tmp_path / "ws.json"))
    monkeypatch.setenv("NTFY_CARD_TOPIC", "t798-made-up-topic")
    monkeypatch.setenv("NTFY_SERVER", "http://127.0.0.1:9")
    posted, built = [], []

    class R:
        status = 200

        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

    monkeypatch.setattr(sp_notify.urllib.request, "urlopen", lambda req, timeout=20: posted.append(req) or R())
    real = wp.page_body
    monkeypatch.setattr(wp, "page_body", lambda send: built.append((list(send), real(send))) or built[-1][1])
    p = tmp_path / "card.json"

    def fire(rows, when=DAY):
        p.write_text(json.dumps(_card(rows)))
        posted.clear()
        built.clear()
        rec = wp.run(p, now_utc=when)
        pages = [r for r in posted if not r.headers["Title"].startswith("Next 24h digest")]
        return rec, pages, built
    return fire


def _old_body(send):
    """What the body was before 798 item 3(d) and 801 item 3: the first 25 changes, in the card's order."""
    return "\n".join(wp.line(d) for d in send[:25])


def _read(page, built, title_n):
    """The page as it reached ntfy, checked against 801 item 3(d): the body inside the limit, nothing of it cut, the
    last line there, and the shown and the not shown summing to the title's count. Returns (shown, not_shown)."""
    send, body = built[0]
    assert page.headers["Title"] == f"Next 24h: {title_n} change(s)" and len(send) == title_n
    assert len(body.encode()) <= sp_notify.BODY_BYTES == 4000                   # the body inside the limit
    assert page.data == body.encode()                                          # deliver cut nothing from it
    last = body.split("\n")[-1]
    assert last.startswith("+ ") and last.endswith(" more change(s) not shown")  # the last line is there
    not_shown = int(last.split()[1])
    shown = body.count("\n  ↳ ")                                               # one ↳ line per change here
    assert shown + not_shown == title_n                                        # they sum to the title's count
    # and the body is the longest that fits: one more change, with the last line it would need, passes the limit
    order = wp.body_order(send)
    if shown < min(len(send), wp.BODY_MAX):
        more = [wp.line(d) for d in order[:shown + 1]]
        rest = len(send) - shown - 1
        assert len("\n".join(more + ([wp.NOT_SHOWN.format(n=rest)] if rest else [])).encode()) > 4000
    return shown, not_shown


def test_the_reviews_first_case_thirty_model_updates_fit_the_bytes_and_say_what_they_leave_out(tmp_path, monkeypatch):
    """801 item 3(d), case one: 30 model updates on an NFL card. The old body was past 4000 bytes, so deliver cut its
    tail: 24 changes whole and no word of the rest. Now the body fits and its last line counts the rest."""
    fire = _wire(tmp_path, monkeypatch)
    fire([_nfl_model_row(i, "a") for i in range(1, 31)])
    rec, pages, built = fire([_nfl_model_row(i, "b") for i in range(1, 31)])
    assert rec["deltas"]["model"] == 30 and len(pages) == 1
    assert len(_old_body(built[0][0]).encode()) > 4000                          # the case is the review's: it was cut
    shown, not_shown = _read(pages[0], built, 30)
    assert shown < wp.BODY_MAX and not_shown == 30 - shown                     # the bytes, not the 25, left them out
    assert pages[0].headers["Priority"] == "default"                           # the priority as before


def test_the_reviews_second_case_twelve_line_moves_and_twenty_eight_tier_changes(tmp_path, monkeypatch):
    """801 item 3(d), case two: 12 line moves and 28 tier changes on a PL card with Desk calls. The old body passed
    4000 bytes; the line moves, the longest lines, now come first and the last line counts what the bytes leave out."""
    fire = _wire(tmp_path, monkeypatch)
    fire([_pl_row(i) for i in range(1, 41)])
    rec, pages, built = fire([_pl_row(i, line_move=_LM, late_news_flag="late-news?") for i in range(1, 13)]
                             + [_pl_row(i, tier="strong") for i in range(13, 41)])
    assert rec["deltas"]["line_move"] == 12 and rec["deltas"]["tier"] == 28 and len(pages) == 1
    assert len(_old_body(built[0][0]).encode()) > 4000
    shown, not_shown = _read(pages[0], built, 40)
    assert shown < wp.BODY_MAX
    assert pages[0].data.decode().count("LINE MOVE inside T-3h") == 12          # every urgent change is shown
    assert pages[0].headers["Priority"] == "high"


def test_a_fire_of_25_or_fewer_whose_body_would_pass_the_limit_shows_fewer_and_says_so(tmp_path, monkeypatch):
    """801 item 3(c): "a fire of 25 changes or fewer whose body would pass the limit shows fewer and says so. That is
    798 item 3(d)'s own sentence, not a new rule." 25 line moves: under the cap, over the bytes."""
    fire = _wire(tmp_path, monkeypatch)
    fire([_pl_row(i) for i in range(1, 26)])
    rec, pages, built = fire([_pl_row(i, line_move=_LM, late_news_flag="late-news?") for i in range(1, 26)])
    assert rec["deltas"]["line_move"] == 25 and len(pages) == 1
    assert len(_old_body(built[0][0]).encode()) > 4000
    shown, not_shown = _read(pages[0], built, 25)
    assert 0 < shown < 25 and not_shown == 25 - shown


def test_deliver_cuts_nothing_from_a_body_that_page_body_returns(tmp_path, monkeypatch):
    """801 item 3(d), the last test: whatever page_body returns, deliver posts it whole. Fires of 1 to 60 changes, half
    of them the review's line move (both venues alarmed, two lines) and half a change of a set width, two bytes a
    character, from 2 bytes to one change past the limit alone; each body sent through the real deliver."""
    monkeypatch.setenv("SP_RECEIPTS", str(tmp_path / "receipts.jsonl"))
    monkeypatch.setenv("NTFY_CARD_TOPIC", "t798-made-up-topic")
    monkeypatch.setenv("NTFY_SERVER", "http://127.0.0.1:9")
    posted = []

    class R:
        status = 200

        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

    monkeypatch.setattr(sp_notify.urllib.request, "urlopen", lambda req, timeout=20: posted.append(req.data) or R())
    real_line = wp.line
    g = next(iter(wp.snapshot(_card([_pl_row(1, line_move=_LM, late_news_flag="late-news?")])).values()))
    lm = {"cls": "line_move", "id": "1", "g": g}                               # as deltas() builds one
    assert "PL A01 @ H01" in real_line(lm) and "book 0.489->0.560 (+7.1pp)" in real_line(lm)
    assert len(real_line(lm).encode()) > 200 and real_line(lm).count("\n") == 1
    for width in (1, 40, 400, 5000):
        monkeypatch.setattr(wp, "line", lambda d, w=width: ("é" * w) if d["cls"] == "model" else real_line(d))
        for n in (1, 2, 15, 25, 26, 60):
            send = [lm] * (n // 2) + [{"cls": "model", "id": str(i)} for i in range(n - n // 2)]
            body = wp.page_body(send)
            posted.clear()
            assert sp_notify.deliver("card", "t", body, topic_var="NTFY_CARD_TOPIC") is True
            assert posted == [body.encode()] and len(posted[0]) <= sp_notify.BODY_BYTES     # nothing of it cut
            rows = body.split("\n")
            told = int(rows[-1].split()[1]) if rows[-1].endswith(" more change(s) not shown") else 0
            shown = sum(1 for r in rows if r == "é" * width) + body.count("LINE MOVE inside T-3h")
            assert shown + told == n and shown <= wp.BODY_MAX                   # every change shown or counted


def test_one_constant_names_the_limit_so_deliver_and_page_body_cannot_part(tmp_path, monkeypatch):
    """801 item 3(b): "ONE constant names that limit: deliver cuts by it and page_body builds to it, so the two cannot
    part." It is sp_notify.BODY_BYTES, 4000 as the cut always was; deliver holds no other number for it, and
    page_body reads it when it builds, so a change to it moves both."""
    assert sp_notify.BODY_BYTES == 4000
    src = (Path(__file__).resolve().parents[1] / "deploy" / "hosting" / "sp_notify.py").read_text()
    deliver = src[src.index("def deliver("):src.index("def main(")]
    assert "body.encode()[:BODY_BYTES]" in deliver and "4000" not in deliver
    wsrc = (Path(__file__).resolve().parents[1] / "deploy" / "hosting" / "sp_window_page.py").read_text()
    pb = wsrc[wsrc.index("def page_body("):wsrc.index("def run(")]
    assert "sp_notify.BODY_BYTES" in pb and "4000" not in pb
    monkeypatch.setattr(wp, "line", lambda d: "x" * 199)                       # 200 bytes a change with its newline
    many = [{"cls": "model", "id": i} for i in range(40)]
    assert wp.page_body(many).split("\n")[-1] == "+ 21 more change(s) not shown"   # 19 shown: 3829 bytes
    monkeypatch.setattr(sp_notify, "BODY_BYTES", 1000)
    body = wp.page_body(many)
    assert len(body.encode()) <= 1000 and body.split("\n")[-1] == "+ 36 more change(s) not shown"
    # and deliver cuts by the same constant: lowered, it posts 1000 bytes of a longer body, and page_body's body whole
    monkeypatch.setenv("SP_RECEIPTS", str(tmp_path / "receipts.jsonl"))
    monkeypatch.setenv("NTFY_CARD_TOPIC", "t798-made-up-topic")
    monkeypatch.setenv("NTFY_SERVER", "http://127.0.0.1:9")
    posted = []

    class R:
        status = 200

        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

    monkeypatch.setattr(sp_notify.urllib.request, "urlopen", lambda req, timeout=20: posted.append(req.data) or R())
    sp_notify.deliver("card", "t", "y" * 2500, topic_var="NTFY_CARD_TOPIC")
    sp_notify.deliver("card", "t", body, topic_var="NTFY_CARD_TOPIC")
    assert posted == [b"y" * 1000, body.encode()]


def test_the_bytes_edge_room_is_kept_only_for_a_last_line_the_body_needs(monkeypatch):
    """Lines of 199 bytes (200 with the newline): 19 and the last line make 3829 bytes. At the edge exactly the
    change fits; a byte short, it does not. A last change that fits whole is shown whole, with no last line owed;
    one that fits only without the room for "+ 1 more" leaves two to the last line."""
    monkeypatch.setattr(wp, "line", lambda d: "x" * 199)
    many = lambda n: [{"cls": "model", "id": i} for i in range(n)]
    monkeypatch.setattr(sp_notify, "BODY_BYTES", 3829)
    assert wp.page_body(many(40)).count("x" * 199) == 19 and len(wp.page_body(many(40)).encode()) == 3829
    monkeypatch.setattr(sp_notify, "BODY_BYTES", 3828)
    assert wp.page_body(many(40)).count("x" * 199) == 18
    monkeypatch.setattr(sp_notify, "BODY_BYTES", 4000)
    assert wp.page_body(many(20)) == "\n".join(["x" * 199] * 20)                 # 3999 bytes: all 20, no last line
    assert wp.page_body(many(21)).split("\n")[-1] == "+ 2 more change(s) not shown"
    monkeypatch.setattr(wp, "line", lambda d: "x" * 5000)                      # one change past the limit alone
    assert wp.page_body(many(3)) == "+ 3 more change(s) not shown"


def test_the_ruled_order_comes_before_the_bytes_cut(tmp_path, monkeypatch):
    """801 item 3(b): "Lines are added in the ruled order while the encoded body [...] still fits". The review's PL case
    turned round: 28 tier changes in rows 1 to 28, then the 12 line moves in rows 29 to 40. A body cut by bytes in the
    card's order would hold the tier changes and lose the line moves; the ruled order puts the 12 first, and they fit."""
    fire = _wire(tmp_path, monkeypatch)
    fire([_pl_row(i) for i in range(1, 41)])
    rec, pages, built = fire([_pl_row(i, tier="strong") for i in range(1, 29)]
                             + [_pl_row(i, line_move=_LM, late_news_flag="late-news?") for i in range(29, 41)])
    assert rec["deltas"]["line_move"] == 12 and rec["deltas"]["tier"] == 28 and len(pages) == 1
    shown, not_shown = _read(pages[0], built, 40)
    text = pages[0].data.decode()
    assert shown < wp.BODY_MAX and text.count("LINE MOVE inside T-3h") == 12   # every urgent change is shown
    heads = [ln for ln in text.split("\n") if ln.startswith("Sun ")]
    assert [h.split(" PL ")[1].split(" ")[0] for h in heads[:12]] == [f"A{i}" for i in range(29, 41)]   # first
    assert all("LINE MOVE" not in ln for ln in text.split("\n")[24:])        # 12 line moves = 24 lines, then tiers


def test_the_bytes_cut_stops_at_the_first_change_that_does_not_fit(monkeypatch):
    """801 item 3(b): changes are added in the ruled order WHILE the body still fits, so the body shows a leading run of
    that order and never a later, shorter change in place of an earlier one that did not fit."""
    widths = {0: 3000, 1: 1500, 2: 10}
    monkeypatch.setattr(wp, "line", lambda d: "x" * widths[d["id"]])
    three = [{"cls": "model", "id": i} for i in range(3)]
    assert wp.page_body(three).split("\n") == ["x" * 3000, "+ 2 more change(s) not shown"]
    # an urgent change that does not fit is not passed over for a smaller change of a lower group
    urgent = [{"cls": "line_move", "id": 0}, {"cls": "line_move", "id": 1}, {"cls": "tier", "id": 2}]
    assert wp.page_body(urgent).split("\n") == ["x" * 3000, "+ 2 more change(s) not shown"]

