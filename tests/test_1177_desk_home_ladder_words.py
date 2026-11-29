"""#1177 (ARCHITECT 2026-11-28, addendum 590 item 6; the reader finding ruled 2026-11-29, addendum 592 item 4).

590 item 6(a), verbatim: "THE "2-WAY BOARD" WORDS ON A THREE-WAY HOME PICK: your (a). The branch splits. A three-way
HOME pick at the ladder edge reads: "edge ≥ Npp on home (3-way) → reduced-size straight (the double chance is for away
and draw picks), half units", N as the branch prints it, and the tag "ladder-size straight on a home pick". The two-way
rows keep their words and tag byte for byte. Size, call and class do not change. ... The golden's rows of that shape
move by this ruling and no others."
590 item 6(b): "A LADDER's CLASS READING CAUTION: your (c), AS BUILT. The class is the row's treatment, not its call: a
PLAY under the big-edge caution reads caution too. One comment line and one pin say so. No golden row moves."
592 item 4(d): "Three-way" is the branch's own flag (the book market carries a draw price).

Synthetic only: invented teams and tickers, rows in the exports' own shape (tests/test_bulletin.py's row), annotated
by the Desk itself. No DB, no network."""
import copy
import gzip
import json
from pathlib import Path

import pytest

from src import privacy_patterns as pv
from src.walters import desk_policy as dp
from tests.test_bulletin import NOW, row

GOLDEN = Path(__file__).resolve().parent / "golden" / "desk_js_v1_1.json.gz"
NEW_REASON = ("edge ≥ 10pp on home (3-way) → reduced-size straight (the double chance is for away and draw picks), "
              "half units")
NEW_TAG = "ladder-size straight on a home pick"
OLD_REASON = "edge ≥ 10pp → reduced-size straight (2-way board: no DC instrument), half units"
OLD_TAG = "ladder-size on 2-way board"
K = {"comp": "PL", "series": "KXTESTGAME"}


def desk(r):
    doc = dp.annotate({"sport": "soccer", "exported_at": "2026-11-08T15:25:00Z", "predictions": [copy.deepcopy(r)]},
                      now=NOW)
    return doc["predictions"][0]["desk"]


HOME_3WAY = row(9501, "Alpha Owls", "Beta Hawks", 0.60, fair_h=0.48, fair_d=0.27, draw=0.22, bid=0.47, ask=0.48, **K)
HOME_2WAY = row(9502, "Gamma FC", "Delta United", 0.60, fair_h=0.48, bid=0.47, ask=0.48, **K)   # no DRAW fair
AWAY_3WAY = row(9503, "Epsilon Town", "Zeta City", 0.20, fair_h=0.45, fair_d=0.30, draw=0.25, bid=0.44, ask=0.45, **K)


def test_a_three_way_home_pick_at_the_ladder_edge_reads_the_ruled_words_and_tag():
    d = desk(HOME_3WAY)
    assert HOME_3WAY["market"]["selections"].get("DRAW") is not None           # the book carries a draw price
    assert (d["call"], d["cls"], d["units"]) == ("PLAY", "caution", 0.5)          # size, call and class as before
    assert NEW_REASON in d["reasons"] and NEW_TAG in d["tags"]
    assert OLD_REASON not in d["reasons"] and OLD_TAG not in d["tags"]
    assert dp.LADDER_HOME_TAG == NEW_TAG


def test_a_two_way_row_keeps_its_words_and_tag_byte_for_byte():
    """A soccer row whose book carries no draw price reaches the branch as two-way (592 item 4(d)): the old words,
    which are true of that row, byte for byte."""
    d = desk(HOME_2WAY)
    assert (d["call"], d["cls"], d["units"]) == ("PLAY", "caution", 0.5)
    assert OLD_REASON in d["reasons"] and OLD_TAG in d["tags"]
    assert NEW_REASON not in d["reasons"] and NEW_TAG not in d["tags"]


def test_a_three_way_away_pick_is_the_ladder_as_before():
    d = desk(AWAY_3WAY)
    assert d["call"] == "LADDER" and "ladder: big away/draw edge → DC" in d["tags"]
    assert NEW_TAG not in d["tags"] and OLD_TAG not in d["tags"]


def test_590_6b_a_ladder_under_the_big_edge_caution_reads_caution_as_built():
    """590 item 6(b), AS BUILT: the class is the row's treatment, not its call. A LADDER at or above the soccer
    caution's 10pp keeps its call and reads caution, as a PLAY there does (tests/test_desk_pass_units.py:196-200 hold
    the same; this pin names the ruling)."""
    d = desk(AWAY_3WAY)
    assert (d["call"], d["cls"], d["units"]) == ("LADDER", "caution", 0.5)
    assert "big-edge caution half units" in d["tags"]
    p = desk(HOME_3WAY)
    assert (p["call"], p["cls"]) == ("PLAY", "caution") and "big-edge caution half units" in p["tags"]


def test_the_golden_moved_exactly_its_36_three_way_home_rows():
    g = json.loads(gzip.decompress(GOLDEN.read_bytes()))
    per = []
    for sc in g["scenarios"]:
        calls = sc["js"]["calls"]
        per.append(sum(1 for c in calls if NEW_TAG in (c.get("tags") or [])))
        assert not any(OLD_TAG in (c.get("tags") or []) or OLD_REASON in (c.get("reasons") or []) for c in calls)
        for c in calls:
            if NEW_TAG in (c.get("tags") or []):
                assert (c["call"], c["cls"], c["units"]) == ("PLAY", "caution", 0.5)
                assert c["tags"][1] == NEW_TAG and c["reasons"][1] == NEW_REASON
    assert per == [14, 12, 10]


@pytest.mark.parametrize("text", [NEW_REASON, NEW_TAG, f"  - {NEW_REASON}", f"- tags: edge ≥ floor, {NEW_TAG}"])
def test_the_new_words_pass_every_bulletin_guard(text):
    assert pv.bulletin_offence(text) is None
