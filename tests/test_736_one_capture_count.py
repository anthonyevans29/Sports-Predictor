"""THE ONE-CAPTURE COUNT (ARCHITECT 2026-12-20, addendum 736 item 4(e)4 and 4(e)6; 737 items 2(e) and 2(f); 738 items
4(e)7 and 4(e)8; Refs #1312): scripts/one_capture_count.py on synthetic rows only, in throwaway files (a .backup copy
of the test's own DB, never data/).

Pinned here: the fence (a copy only, refused before any open, exit 2); the boards by competition and month, every
capture and each game's final one, a capture that lacks a leg named; a mismatched game apart; the pages (a closing page,
a fixtures file with desk blocks, the window card) recomputed in both arms through the switch, with the two reports
kept apart: the class changes by direction (the counterexample's PASS to PLAY, whose order has no limit, is a class and
never an executable order; 4 points or more: units down and the limit lost), the held-verdict line (738 item 4(e)8), and
the instrument change as its own kind (738 item 4(e)7); and the fidelity of the count's assemblers against the exports
themselves, in both arms."""
import importlib.util
import json
import sqlite3
from datetime import timedelta, timezone
from pathlib import Path

import pytest

from src.db.schema import Sport
from src.walters import desk_policy as dp
from src.walters import venue as vn
from src.walters.venue import one_capture_rule_off
from tests.test_1102_capture_fields import _export, _ko, _match, _odds, iso  # noqa: F401
from tests.test_736_one_capture import (_desk, _fixtures, _h, _injuries, _legs, _mlb, _nfl, _nfl_export,  # noqa: F401
                                        _nhl, _pl, _probs, world)

ROOT = Path(__file__).resolve().parents[1]
_spec = importlib.util.spec_from_file_location("one_capture_count", ROOT / "scripts" / "one_capture_count.py")
occ = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(occ)


def _copy_of(world) -> Path:
    """A .backup copy of the test's DB (the backup API; law 5's form), beside it in the test's own folder."""
    dst = world.tmp / "copy.db"
    src = sqlite3.connect(str(world.path))
    out = sqlite3.connect(str(dst))
    try:
        src.backup(out)
    finally:
        out.close()
        src.close()
    return dst


def _run(db, exports=None):
    lines = []
    code = occ.run(str(db), None if exports is None else str(exports), say=lines.append)
    tail = json.loads(lines[-1].split(" ", 1)[1]) if code == 0 else None
    return code, lines, tail


# ----------------------------------------------------------------------------------------------------- the fence --

def test_a_db_that_is_not_a_fresh_copy_is_refused_before_any_open(world, tmp_path):
    code, lines, _ = _run(tmp_path / "absent.db")
    assert code == 2 and lines[0].startswith("REFUSED:") and len(lines) == 1
    copy = _copy_of(world)
    side = copy.with_name(copy.name + "-wal")
    side.write_bytes(b"")
    try:
        code, lines, _ = _run(copy)
        assert code == 2 and "sidecar" in lines[0]
    finally:
        side.unlink()
    code, lines, _ = _run(copy, exports=tmp_path / "no-such-folder")
    assert code == 2 and "--exports" in lines[0]


def test_the_copy_is_opened_read_only_and_left_as_it_was(world):
    from src.walters import intl_shadow as us
    copy = _copy_of(world)
    before = us.copy_sha256(copy)
    code, lines, tail = _run(copy)
    assert code == 0 and us.copy_sha256(copy) == before and not us.copy_sidecars(copy)
    assert tail == {"boards": 0, "boards_more_than_one_capture": 0, "final_boards": 0,
                    "final_boards_more_than_one_capture": 0}
    assert "\nPART 2 · THE PAGES: not read (no --exports)" in lines


# ---------------------------------------------------------------------------------------------------- the boards --

def test_the_boards_by_competition_and_month_every_capture_and_the_final_one(world):
    from src.db.database import session_scope
    ko = _ko()
    h = lambda m: ko - timedelta(minutes=m)
    with session_scope() as s:
        _pl(s, ko, "plb", 0.58)                     # T-120 HOME alone; T-30 DRAW + AWAY: priced from two captures
        _nfl(s, ko, "nflb", split=False)            # one capture (T-30) holding both legs
        _nhl(s, ko, "nhlb")                         # T-120 AWAY alone; T-30 HOME: priced from two captures
        m = _match(s, "inplay", ko, Sport.MLB, "MLB")
        _legs(s, m, [("HOME", ko, 0.5, 0.51, 0.5, None), ("AWAY", ko + timedelta(minutes=3), 0.5, 0.51, 0.5, None)],
              "ML")                                 # at and after kickoff: never a board
        x = _match(s, "mm", ko, Sport.MLB, "MLB")   # legs naming two events: mismatched, apart
        _legs(s, x, [("HOME", h(30), 0.5, 0.51, 0.5, "KXMLBGAME-26DEC20AAA-HOM"),
                     ("AWAY", h(30), 0.5, 0.51, 0.5, "KXMLBGAME-26DEC20BBB-AWA")], "ML")
    code, lines, tail = _run(_copy_of(world))
    assert code == 0
    mon = occ.month(ko)
    text = "\n".join(lines)
    assert f"  PL {mon}: one capture, priced 0 " not in text
    # every capture: PL's T-120 (HOME alone, unpriced in both) and T-30 (two captures); NFL's one; NHL's two
    assert f"  PL {mon}: MORE THAN ONE CAPTURE 1 · unpriced in both 1" in text
    assert f"  NFL {mon}: one capture, priced 1" in text
    assert f"  NHL {mon}: MORE THAN ONE CAPTURE 1 · unpriced in both 1" in text
    assert tail == {"boards": 5, "boards_more_than_one_capture": 2, "final_boards": 3,
                    "final_boards_more_than_one_capture": 2}
    assert "  PL: HOME absent 1 (of them final boards: 1)" in text and "  NHL: AWAY absent 1 (of them final boards: 1)" \
        in text
    assert "games mismatched (no reader reads their legs) 1" in text and "games with no capture before kickoff 1" in text


def test_the_count_s_boards_are_the_readers_own_legs_in_each_arm():
    """boards() reads the legs venue.latest_kalshi_by_selection reads under each arm, capture by capture."""
    from types import SimpleNamespace as NS
    from datetime import datetime
    ko = datetime(2039, 3, 1, 15, 0)
    rows = [NS(id=i, source="kalshi", selection=sel, captured_at=ko - timedelta(minutes=m), devig_prob=0.3,
               yes_bid=None, yes_ask=None)
            for i, (sel, m) in enumerate((("HOME", 200), ("DRAW", 200), ("AWAY", 200), ("HOME", 90), ("AWAY", 30),
                                          ("DRAW", 30), ("HOME", 5)))]
    for cap, off, on in occ.boards(rows, ko, occ.THREE):
        upto = [r for r in rows if r.captured_at <= cap]
        with one_capture_rule_off():
            assert vn.latest_kalshi_by_selection(upto, ko) == off
        assert vn.latest_kalshi_by_selection(upto, ko) == on


# ---------------------------------------------------------------------------------------------------- the pages --

def _page(world, doc, at, name, sub="host/2039-01-01"):
    """A page as the host writes it: the export's own document, its desk annotated at `at`, exported_at at `at`."""
    d, _ = _desk(dict(doc, exported_at=at.isoformat() + "Z"), at)
    folder = world.tmp / "exports" / sub
    folder.mkdir(parents=True, exist_ok=True)
    (folder / name).write_text(json.dumps(d))
    return d


def test_the_pages_two_reports_kept_apart_the_counterexample_a_class_never_an_order(world):
    from src.db.database import session_scope
    ko = _ko()
    at = ko - timedelta(minutes=10)
    with session_scope() as s:
        _pl(s, ko, "plp", 0.58)                     # the counterexample: PASS exec_non_positive -> half-unit PLAY
        _pl(s, ko, "plq", 0.48)                     # exec >= 4: full units -> half; the limit lost
        _pl(s, ko, "plr", 0.58, split=False)        # one capture: nothing changes
    doc, _ = _export(Sport.SOCCER, "PL", ko)
    _page(world, doc, at, f"closing_SOCCER_{ko:%Y-%m-%dT%H%M}Z.json")
    code, lines, tail = _run(_copy_of(world), world.tmp / "exports")
    assert code == 0
    text = "\n".join(lines)
    mon = occ.month(ko)
    assert tail["rows_compared"] == 3
    assert tail["class_changes"] == {"PASS→PLAY": 1, "units down": 1}
    assert tail["order_changes"] == {"count changed": 0, "instrument changed": 0, "limit gained": 0, "limit lost": 1,
                                     "repriced": 0}                     # the PASS->PLAY has no limit: never an order
    assert tail["pass_to_play"] == 1 and tail["held_verdict_changes"] == 0
    assert f"  PL {mon}: PASS→PLAY 1 · units down 1" in text
    assert f"  PL {mon}: limit lost 1" in text
    assert ("PASS→PLAY rows: 1 (published calls 1; NFL market-only would-be calls 0). 737 item 2(f): the operator sees "
            "this count before the tag.") in text
    assert (tail["pass_to_play_published"], tail["pass_to_play_would_be"]) == (1, 0)
    assert tail["control"] == 2                     # the page was written under the rule: OFF differs on the split two


def test_the_instrument_change_is_its_own_kind(world, nfl_market_only_off):
    from src.db.database import session_scope
    ko = _ko()
    at = ko - timedelta(minutes=10)
    with session_scope() as s:
        _nfl(s, ko, "nflp")
    doc, _ = _nfl_export(world.tmp, "nflpage")
    _page(world, doc, at, f"closing_NFL_{ko:%Y-%m-%dT%H%M}Z.json")
    code, lines, tail = _run(_copy_of(world), world.tmp / "exports")
    assert code == 0 and tail["rows_compared"] == 1
    assert tail["order_changes"]["instrument changed"] == 1 and sum(tail["order_changes"].values()) == 1
    assert tail["class_changes"] == {} and tail["control"] == 1


def test_the_nfl_market_only_record_s_would_be_call_is_read_on_its_own_line(world):
    """With addendum 214 on (as merged), an NFL row publishes PASS market_only in both arms; its record's would-be
    call is compared on its own line (here unchanged: the instrument changes, not the class)."""
    from src.db.database import session_scope
    ko = _ko()
    with session_scope() as s:
        _nfl(s, ko, "nflw")
    doc, _ = _nfl_export(world.tmp, "nflw")
    _page(world, doc, ko - timedelta(minutes=10), f"closing_NFL_{ko:%Y-%m-%dT%H%M}Z.json")
    code, lines, tail = _run(_copy_of(world), world.tmp / "exports")
    assert code == 0 and tail["rows_compared"] == 1 and tail["class_changes"] == {}
    assert tail["would_be_changes"] == {} and sum(tail["order_changes"].values()) == 0


def test_the_held_verdict_line_reads_the_fixtures_and_the_card(world):
    """738 item 4(e)8 on the files that hold venue rows: both arms publish PASS; the held verdict goes from present
    (OFF, the engine measured a pair) to absent (ON, single venue)."""
    from src.db.database import session_scope
    from src.walters.window import build_card
    ko = _ko()
    at = ko - timedelta(minutes=10)
    with session_scope() as s:
        _nhl(s, ko, "nhlh")
    doc, _ = _fixtures(world.tmp, "fx", ko)
    _page(world, doc, at, "fixtures_NHL_2039-01-01_to_2039-01-02.json")
    card = build_card(now=at, hours=1, export_dir=str(world.tmp / "none"))
    folder = world.tmp / "exports" / "host" / "2039-01-01"
    (folder / "window_24h.json").write_text(json.dumps(card, default=str))
    code, lines, tail = _run(_copy_of(world), world.tmp / "exports")
    assert code == 0 and tail["rows_compared"] == 2
    assert tail["held_verdict_changes"] == 2 and tail["class_changes"] == {}
    assert f"  NHL {occ.month(ko)}: held present → absent 2" in "\n".join(lines)


def test_latest_and_links_are_never_read_and_an_older_copy_of_a_start_is_superseded(world):
    from src.db.database import session_scope
    ko = _ko()
    at = ko - timedelta(minutes=10)
    with session_scope() as s:
        _pl(s, ko, "pls", 0.58)
    doc, _ = _export(Sport.SOCCER, "PL", ko)
    name = f"closing_SOCCER_{ko:%Y-%m-%dT%H%M}Z.json"
    _page(world, doc, at - timedelta(minutes=5), name, sub="host/2039-01-01")
    _page(world, doc, at, name, sub="host/2039-01-02")
    _page(world, doc, at, name, sub="host/latest")
    code, lines, tail = _run(_copy_of(world), world.tmp / "exports")
    assert code == 0 and tail["rows_compared"] == 1
    assert any("1 older copies not read" in x for x in lines)


# -------------------------------------------------------------------------- fidelity: the count's assemblers --

def _snaps(mid):
    from types import SimpleNamespace as NS

    from src.db.database import session_scope
    from src.db.schema import OddsSnapshot
    with session_scope() as s:
        rows = s.query(OddsSnapshot).filter(OddsSnapshot.match_id == mid, OddsSnapshot.source == "kalshi").all()
        tick = dict(s.execute(__import__("sqlalchemy").text(
            "SELECT id, market_ticker FROM odds_snapshots WHERE market_ticker IS NOT NULL")).all())
        return [NS(id=r.id, match_id=r.match_id, source="kalshi", selection=r.selection, captured_at=r.captured_at,
                   devig_prob=r.devig_prob, yes_bid=r.yes_bid, yes_ask=r.yes_ask) for r in rows], tick


@pytest.mark.parametrize("arm", ["on", "off"])
def test_the_count_assembles_each_row_s_kalshi_fields_as_the_exports_do(world, arm):
    from contextlib import nullcontext

    from src.db.database import session_scope
    ko = _ko()
    with session_scope() as s:
        pl, nfl, nhl, mlb = (_pl(s, ko, "plf", 0.58).id, _nfl(s, ko, "nflf").id, _nhl(s, ko, "nhlf").id,
                             _mlb(s, ko, "mlbf").id)
    with (one_capture_rule_off() if arm == "off" else nullcontext()):
        rows = {**_export(Sport.SOCCER, "PL", ko)[1], **_export(Sport.MLB, "MLB", ko)[1],
                **_nfl_export(world.tmp, f"ff{arm}")[1]}
        fx = _fixtures(world.tmp, f"fx{arm}", ko)[1]
        for mid, sport, fn in ((pl, "SOCCER", "p"), (mlb, "MLB", "p"), (nfl, "NFL", "n"), (nhl, "NHL", "f")):
            snaps, tick = _snaps(mid)
            row = (fx if fn == "f" else rows)[mid]
            got = (occ.prediction_fields(snaps, ko, sport, row, tick) if fn == "p"
                   else occ.nfl_fields(snaps, ko, "NFL", row, tick) if fn == "n"
                   else occ.fixture_fields(snaps, ko, sport, "NHL", row, tick))
            for k, v in got.items():
                from src.walters.export import _json_safe
                assert json.loads(json.dumps(v, default=_json_safe)) == row[k], (sport, k)


# ---------------------------------------------------------------------------- the console: nothing else touched --

def test_the_script_as_run_writes_nothing_and_never_opens_the_app_s_database(world, tmp_path):
    """Run as the architect runs it (a process of its own, from another folder): exit 0, the last line its JSON tag,
    and the app's configured database never created (law 5): no data/ beside it, no file at DATABASE_URL."""
    import os
    import subprocess
    import sys
    from src.db.database import session_scope
    ko = _ko()
    with session_scope() as s:
        _pl(s, ko, "plx", 0.58)
    copy = _copy_of(world)
    cwd, app = tmp_path / "cwd", tmp_path / "app"
    cwd.mkdir()
    app.mkdir()
    env = dict(os.environ, DATABASE_URL=f"sqlite:///{app / 'never.db'}")
    r = subprocess.run([sys.executable, str(ROOT / "scripts" / "one_capture_count.py"), "--db", str(copy)],
                       cwd=cwd, env=env, capture_output=True, text=True, timeout=300)
    assert r.returncode == 0, r.stderr[-2000:]
    last = r.stdout.strip().splitlines()[-1]
    assert last.startswith("ONE-CAPTURE-COUNT ") and json.loads(last.split(" ", 1)[1])["final_boards"] == 1
    assert not (app / "never.db").exists() and not (cwd / "data").exists() and list(cwd.iterdir()) == []


# ------------------------------------------------------------- review before the PR: the page's unit, the 2(f) line --

def _nfl_q(s, ko, key, home_q, away_q):
    """A two-way NFL AWAY pick (0.60) whose AWAY leg (bid, ask) only an older capture holds (T-120) and whose board is
    the HOME leg's capture (T-30). With the rule on the pick is priced as NO on the board's HOME leg, at 1 - its bid
    (side_quotes); that equals the older AWAY ask only where the two captures' quotes mirror, so the call, its units
    and its order can move either way."""
    h = _h(ko)
    m = _match(s, key, ko, Sport.NFL, "NFL")
    _probs(s, m, 0.40, None, 0.60)
    _odds(s, m, [(f"bk{i}", sel, px, h(60), ko - timedelta(hours=1)) for i in range(5)
                 for sel, px in (("HOME", 2.1), ("AWAY", 1.8))])
    ev = f"KXNFLGAME-26DEC20{key.upper()}"
    _legs(s, m, [("HOME", h(30), home_q[0], home_q[1], (home_q[0] + home_q[1]) / 2, f"{ev}-HOM"),
                 ("AWAY", h(120), away_q[0], away_q[1], (away_q[0] + away_q[1]) / 2, f"{ev}-AWA")], "ML")
    _injuries(s, m)
    return m


def _nfl_exec(s, ko, key):
    """An AWAY ask above the pick (0.62): OFF PASS exec_non_positive with no order line; ON NO on the board's HOME leg
    (bid 0.50: cost 0.50), a PLAY with a limit (side_quotes, order_line)."""
    return _nfl_q(s, ko, key, (0.50, 0.51), (0.60, 0.62))


# (HOME bid/ask at T-30, AWAY bid/ask at T-120): OFF YES on the AWAY leg at its ask; ON NO on the HOME leg at 1 - bid.
REPRICED = {
    "nflrd": ((0.45, 0.46), (0.49, 0.50)),     # OFF @0.50, a full unit; ON @0.55, exec under 4 points: half
    "nflru": ((0.55, 0.56), (0.56, 0.57)),     # OFF @0.57, half; ON @0.45, a full unit
    "nflrp": ((0.37, 0.38), (0.49, 0.50)),     # OFF a PLAY; ON @0.63, exec at or below 0: PASS
    "nflrg": ((0.50, 0.51), (0.61, 0.62)),     # OFF @0.62, PASS; ON @0.50, a PLAY with a limit
}


def _pre_tag_page(world, ko, tag, name):
    """The export as written before the tag (the rule off), its desk annotated at T-10."""
    at = ko - timedelta(minutes=10)
    with one_capture_rule_off():
        doc, _ = _nfl_export(world.tmp, tag)
    return _page(world, doc, at, name)


@pytest.mark.parametrize("neighbour", [False, True])
def test_a_page_with_no_order_line_is_priced_at_its_own_unit_so_a_gained_limit_is_counted(world, nfl_market_only_off,
                                                                                           neighbour):
    """A page whose rows publish no order still names its unit (desk_meta.unit): the ON arm's PLAY is sized at it and
    its limit counted, whatever the page's other rows published (before: 'limit gained' 0 alone, 1 beside an order)."""
    from src.db.database import session_scope
    ko = _ko()
    with session_scope() as s:
        mid = _nfl_exec(s, ko, "nflu").id
        if neighbour:
            _nfl(s, ko, "nflv", split=False)            # one capture: a PLAY with an order, the same in both arms
    page = _pre_tag_page(world, ko, f"u{neighbour}", f"closing_NFL_{ko:%Y-%m-%dT%H%M}Z.json")
    row = next(r for r in page["predictions"] if r["match_id"] == mid)
    assert (row["desk"]["call"], row["desk"]["pass_kind"], row["desk"]["order"]) == ("PASS", "exec_non_positive", None)
    if not neighbour:
        assert dp.file_unit_basis(page) is None and page["desk_meta"]["unit"]["label"] == dp.LEGACY_CONTRACTS_LABEL
    code, lines, tail = _run(_copy_of(world), world.tmp / "exports")
    assert code == 0 and tail["rows_compared"] == 1 + neighbour
    assert tail["class_changes"] == {"PASS→PLAY": 1}
    assert tail["order_changes"] == {"count changed": 0, "instrument changed": 0, "limit gained": 1, "limit lost": 0,
                                     "repriced": 0}


def test_the_page_s_unit_is_read_from_its_order_lines_then_its_desk_meta_never_a_day_file():
    usd = dp.unit_basis_usd(25)                         # a synthetic unit: no figure of the operator's
    order = {"predictions": [{"desk": {"order": {"unit": usd["label"]}}}],
             "desk_meta": {"unit": {"label": dp.UNIT_UNREAD_LABEL}}}
    assert occ.page_unit_basis(order)["mode"] == "usd"                     # the order lines first (rescore's read)
    meta = {"predictions": [{"desk": {"call": "PASS", "order": None}}], "desk_meta": {"unit": {"label": usd["label"]}}}
    b = occ.page_unit_basis(meta)
    assert (b["mode"], b["value"], b["state"]) == ("usd", 25.0, "file")
    b = occ.page_unit_basis({"desk_meta": {"unit": {"label": dp.UNIT_UNREAD_LABEL}}})
    assert (b["mode"], b["state"]) == ("unread", "file")
    b = occ.page_unit_basis({"desk_meta": {"unit": {"label": dp.LEGACY_CONTRACTS_LABEL}}})
    assert (b["mode"], b["value"]) == ("contracts", dp.ORDER_UNIT_CONTRACTS)
    for doc in ({}, {"desk_meta": None}, {"desk_meta": {"unit": {"label": "1u = something else"}}}):
        b = occ.page_unit_basis(doc)
        assert (b["mode"], b["why"]) == ("unread", "no unit in the file")


def test_the_card_is_read_at_the_reference_fill_and_no_day_file_is_read(world, monkeypatch):
    """The card holds no unit: its rows are recomputed under unit_override (the reference fill) in both arms, so a run
    with no test pin never reaches the running machine's day file (desk_policy.day_unit_basis)."""
    from src.db.database import session_scope
    from src.walters.window import build_card
    ko = _ko()
    at = ko - timedelta(minutes=10)
    with session_scope() as s:
        _nhl(s, ko, "nhlc")
    doc, _ = _fixtures(world.tmp, "fxc", ko)
    _page(world, doc, at, "fixtures_NHL_2039-01-01_to_2039-01-02.json")
    card = build_card(now=at, hours=1, export_dir=str(world.tmp / "none"))
    (world.tmp / "exports" / "host" / "2039-01-01" / "window_24h.json").write_text(json.dumps(card, default=str))
    copy = _copy_of(world)
    calls = []

    def day(now=None, read=False):                      # recorded, never read: no file of this machine is opened
        calls.append((now, read))
        return dp.unit_unread("test")
    monkeypatch.setattr(dp, "day_unit_basis", day)
    monkeypatch.setattr(dp, "UNIT_PIN", None)           # as a real run has it: no pin
    code, lines, tail = _run(copy, world.tmp / "exports")
    assert code == 0 and tail["rows_compared"] == 2 and tail["held_verdict_changes"] == 2
    assert calls == []


def test_an_nfl_would_be_pass_to_play_is_in_the_2f_line_and_the_tail_by_direction(world):
    """Design Q6: an NFL row's class is its market-only would-be call. With 214 on (as merged) the row publishes PASS
    market_only in both arms; its would-be call goes PASS -> PLAY, which 737 item 2(f)'s line counts."""
    from src.db.database import session_scope
    ko = _ko()
    with session_scope() as s:
        _nfl_exec(s, ko, "nflx")
    _pre_tag_page(world, ko, "x", f"closing_NFL_{ko:%Y-%m-%dT%H%M}Z.json")
    code, lines, tail = _run(_copy_of(world), world.tmp / "exports")
    text = "\n".join(lines)
    assert code == 0 and tail["class_changes"] == {} and tail["would_be_changes"] == {"PASS→PLAY": 1}
    assert (tail["pass_to_play"], tail["pass_to_play_published"], tail["pass_to_play_would_be"]) == (1, 0, 1)
    assert ("PASS→PLAY rows: 1 (published calls 0; NFL market-only would-be calls 1). 737 item 2(f): the operator sees "
            "this count before the tag.") in text
    assert f"  NFL {occ.month(ko)}: PASS→PLAY 1" in text


def test_a_fixtures_row_the_desk_never_annotated_is_not_compared(world):
    """A FINISHED fixture carries no desk block: no call to compare, never a row in either report's denominator."""
    from src.db.database import session_scope
    from src.db.schema import MatchStatus
    ko = _ko()
    at = ko - timedelta(minutes=10)
    with session_scope() as s:
        _nhl(s, ko, "nhly")
        f = _nhl(s, ko - timedelta(hours=30), "nhlz")
        f.status = MatchStatus.FINISHED
        f.home_score, f.away_score = 2, 1
    doc, _ = _fixtures(world.tmp, "fxy", ko)
    page = json.loads(json.dumps(dict(doc, exported_at=at.isoformat() + "Z")))
    dp.annotate(page, now=at.replace(tzinfo=timezone.utc))           # as the slate writes it
    assert sorted(isinstance(r.get("desk"), dict) for r in page["fixtures"]) == [False, True]
    folder = world.tmp / "exports" / "host" / "2039-01-01"
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "fixtures_NHL_2039-01-01_to_2039-01-02.json").write_text(json.dumps(page))
    code, lines, tail = _run(_copy_of(world), world.tmp / "exports")
    assert code == 0 and tail["rows_compared"] == 1


@pytest.mark.parametrize("published", [True, False])
def test_two_way_boards_whose_captures_do_not_mirror_are_counted_in_every_direction(world, request, published):
    """737 item 2(d)6 on two-way boards: where the two captures' quotes do not mirror, NO on the opponent's newer leg
    costs other than YES on the pick's older leg, and each kind of both reports occurs, every one pinned here. NFL
    with 214 off: the published calls; with 214 on (as merged): both arms publish PASS market_only, and the same
    changes are the would-be calls' (design Q6), in 737 item 2(f)'s line."""
    from src.db.database import session_scope
    if published:
        request.getfixturevalue("nfl_market_only_off")
    ko = _ko()
    with session_scope() as s:
        for key, (hq, aq) in REPRICED.items():
            _nfl_q(s, ko, key, hq, aq)
    _pre_tag_page(world, ko, f"r{published}", f"closing_NFL_{ko:%Y-%m-%dT%H%M}Z.json")
    code, lines, tail = _run(_copy_of(world), world.tmp / "exports")
    text = "\n".join(lines)
    kinds = {"PASS→PLAY": 1, "PLAY→PASS": 1, "units down": 1, "units up": 1}
    assert code == 0 and tail["rows_compared"] == 4
    if published:
        assert tail["class_changes"] == kinds and tail["would_be_changes"] == {}
        assert tail["order_changes"] == {"limit gained": 1, "limit lost": 1, "repriced": 2, "count changed": 2,
                                         "instrument changed": 2}
        assert (tail["pass_to_play_published"], tail["pass_to_play_would_be"]) == (1, 0)
    else:
        assert tail["class_changes"] == {} and tail["would_be_changes"] == kinds
        assert sum(tail["order_changes"].values()) == 0      # a market-only PASS carries no order in either arm
        assert (tail["pass_to_play_published"], tail["pass_to_play_would_be"]) == (0, 1)
    assert f"  NFL {occ.month(ko)}: PASS→PLAY 1 · PLAY→PASS 1 · units down 1 · units up 1" in text
    assert tail["pass_to_play"] == 1 and "PASS→PLAY rows: 1 (" in text


def test_a_window_card_s_published_verdict_is_compared_beside_its_held_verdict(world):
    """738 item 3(b): both layers. With the quote-age hold off, the card publishes the engine's verdict: VENUE with the
    rule off (a pair of legs from two captures) and PASS noref with it on (one leg: single venue), counted in the
    class report by direction; with the hold on (as merged) both arms publish PASS and the held line counts it."""
    from src.db.database import session_scope
    from src.walters.window import build_card
    ko = _ko()
    at = ko - timedelta(minutes=10)
    with session_scope() as s:
        _nhl(s, ko, "nhlw")
    folder = world.tmp / "exports" / "host" / "2039-01-01"
    folder.mkdir(parents=True, exist_ok=True)
    with dp.quote_age_rule_off():
        with one_capture_rule_off():
            card = build_card(now=at, hours=1, export_dir=str(world.tmp / "none"))
        (folder / "window_24h.json").write_text(json.dumps(card, default=str))
        code, lines, tail = _run(_copy_of(world), world.tmp / "exports")
    assert code == 0 and tail["rows_compared"] == 1
    assert tail["class_changes"] == {"VENUE→PASS": 1} and tail["held_verdict_changes"] == 0
    assert f"  NHL {occ.month(ko)}: VENUE→PASS 1" in "\n".join(lines)
    code, lines, tail = _run(_copy_of(world), world.tmp / "exports")       # the hold on: PASS in both arms
    assert code == 0 and tail["class_changes"] == {} and tail["held_verdict_changes"] == 1
    a = {"venue": {"eligible": True, "side": "HOME"}}
    assert occ.card_change(a, {"venue": {"eligible": True, "side": "AWAY"}}) == "VENUE side changed"
    assert occ.card_change({"venue": {"eligible": False}}, a) == "PASS→VENUE"
    assert occ.card_change(a, a) is None and occ.card_change({}, {"venue": {"eligible": False, "kind": "x"}}) is None
