"""THE WINDOW PAGE'S BODY (ARCHITECT 2026-12-24, addendum 798 item 3(d); Issue #1375).

The finding (798 item 3(a)): the body was the first 25 changes of a fire in the card's order, the title counted every
change, the priority was high where any change was urgent, in the body or not, and no line said that changes were left
out. The ruling, verbatim: "the urgent classes first in the body, then a changed call, then the rest in the card's order
as now; and, where the body shows fewer changes than the title counts, a last line that says how many it does not show.
With tests, my probe's case among them. No class is added or dropped, no threshold moves, the cap stays 25."

Made-up rows only; the pager reads a card file and sends through a stand-in for sp_notify.deliver.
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
