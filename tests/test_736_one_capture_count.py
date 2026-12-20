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
from tests.test_1102_capture_fields import _export, _ko, _match, iso  # noqa: F401
from tests.test_736_one_capture import _desk, _fixtures, _legs, _mlb, _nfl, _nfl_export, _nhl, _pl, world  # noqa: F401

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
    assert "PASS→PLAY rows: 1. 737 item 2(f): the operator sees this count before the tag." in text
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
    assert tail["would_be_changes"] == 0 and sum(tail["order_changes"].values()) == 0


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
