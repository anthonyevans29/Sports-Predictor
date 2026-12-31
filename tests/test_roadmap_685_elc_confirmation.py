"""Lane leagues after leagues-elc-v1's window PASSED (ARCHITECT 2026-12-09 07:26 ET, addendum 685 items 2, 3 and 4(c);
10:38 ET, addendum 688 item 2): step (c) keeps its text and moves from 2026-12-06 to 2026-12-20 with its moved line, and
one calendar step is added for ELC's 60th confirmation game, due 2026-12-29 by the count of the stored schedule from the
opening (match 9894), placed where its date puts it, before BL1's window step. The lane's state stays "declared"
(687 item 3). ARCHITECT 2026-12-29 17:19 ET, addendum 832 item 3(b): the confirmation step's due moves to 2026-12-31, the
host sitting its one read is made at, with its moved line; it is not marked done by it. ARCHITECT 2026-12-31 08:02 ET,
addendum 839 item 2(f): it moves again, to 2027-01-02, the first sitting whose copy can hold the 60 games as final."""
import json
from pathlib import Path

from src import roadmap as rm

ROOT = Path(__file__).resolve().parents[1]
STEP_C = "step (c) (addendum 156 item 1)"
ELC = "ELC's confirmation (ARCHITECT 2026-12-09 07:26 ET, addendum 685 items 3(b) and 4(c);"
BL1 = "BL1's 60th qualifying close"


def _doc():
    doc = json.loads((ROOT / "docs" / "roadmap.json").read_text(encoding="utf-8"))
    assert rm.validate(doc) == []
    return doc


def _leagues(doc=None):
    return next(ln for ln in (doc or _doc())["lanes"] if ln["lane"] == "leagues")


def _step(ln, start):
    hits = [st for st in ln["steps"] if st["what"].startswith(start)]
    assert len(hits) == 1, start
    return hits[0]


def test_685_step_c_moves_to_12_20_with_its_moved_line():
    ln = _leagues()
    c = _step(ln, STEP_C)
    assert (c["owner"], c["due"], c["done"]["date"]) == ("calendar", "2026-12-20", "2026-12-20")   # 752 item 4(f)
    lines = [m for m in ln["moved"] if m["which"] == c["what"]]
    assert lines == [{
        "moved_on": "2026-12-09", "which": c["what"], "was": "2026-12-06", "now": "2026-12-20",
        "why": lines[0]["why"], "ruling": "ARCHITECT 2026-12-09 07:26 ET, addendum 685 item 4(c)"}]
    assert ("\"step (c) keeps its text and its due moves from 2026-12-06 to 2026-12-20, the next league's, with its "
            "moved line (this addendum; ELC read 12-09, PASS).\"") in lines[0]["why"]
    # the line BL1's declaration took on 11-02 is kept, first, as the base held it (addendum 62 item 3: the head appends)
    assert ln["moved"][0]["moved_on"] == "2026-11-02" and ln["moved"][1] is lines[0]


def test_688_the_elc_confirmation_step_its_due_its_count_and_its_caveat():
    ln = _leagues()
    e = _step(ln, ELC)
    assert (e["owner"], e["due"], e["done"]) == ("calendar", "2027-01-02", None)            # 839 item 2(f)
    for part in ("the 60th qualifying ELC 2026/27 game after the opening (match 9834, kickoff 2026-12-06T12:00:00Z)",
                 "read once by leagues-confirmation-read the day after it",
                 "\"THE 60th: MATCH 9894, KICKOFF 2026-12-29 20:15:00Z, SCHEDULED. The 61st is match 9895 at "
                 "2027-01-01 12:30:00Z, so no tie sits at the boundary.\"",
                 "\"every game assumed to get a three-way close and a stored prospective row; a game moved or lost "
                 "moves the date with a moved line.\"",
                 "addendum 688 item 2(b)", "688 item 2(d)",
                 "The confirmation's one read is allowed from 2026-12-30",
                 "the fence stands from the opening's kickoff, inclusive, until the confirmation is recorded",
                 "ELC stays market-only on the Desk until its own addendum"):
        assert part in e["what"], part


def test_832_the_elc_confirmation_moves_to_the_host_sitting_with_its_moved_line():
    doc = _doc()
    ln = _leagues(doc)
    e, mv = _step(ln, ELC), ln["moved"][2]
    assert (mv["moved_on"], mv["which"], mv["was"], mv["now"]) == ("2026-12-29", e["what"], "2026-12-29", "2026-12-31")
    assert "which 688 item 2(d) allows (832 item 3(b))" in mv["why"]
    assert mv["ruling"] == (
        "ARCHITECT 2026-12-29 17:19 ET, addendum 832 item 3(b) (the step is not marked done by it), verbatim: \"(b) MOVED "
        "LINE, lane leagues, the step \"ELC's confirmation\": its due goes from 2026-12-29 to 2026-12-31. Why: the step's "
        "text has the read on the day after the 60th game, and the read is made at the first host sitting after that game, "
        "Thu 2026-12-31, which 688 item 2(d) allows; whether the game is final with its close and its stored row is what "
        "Thursday's preflight reads. Its text and its owner are unchanged, and it is not marked done.\"")
    _the_line_is_what_lets_the_date_move(doc, 2)


def test_839_the_elc_confirmation_moves_to_saturdays_sitting_with_its_moved_line():
    doc = _doc()
    ln = _leagues(doc)
    e, mv = _step(ln, ELC), ln["moved"][3]
    assert (mv["moved_on"], mv["which"], mv["was"], mv["now"]) == ("2026-12-31", e["what"], "2026-12-31", "2027-01-02")
    assert "counts 49 of the 60 final on the host's copy" in mv["why"] and "(839 item 2(f))" in mv["why"]
    assert mv["ruling"] == (
        "ARCHITECT 2026-12-31 08:02 ET, addendum 839 item 2(f) (the step is not marked done by it), verbatim: \"(f) MOVED "
        "LINE, lane leagues, the step \"ELC's confirmation\": its due goes from 2026-12-31 to 2027-01-02. Why: today's "
        "preflight counts 49 of the 60 final on the host's copy; Tuesday's eleven are made final there by Friday's chain of "
        "2027-01-01 14:00Z, so the first sitting whose copy can hold them is Saturday's, which the operator has taken. Its "
        "text and its owner are unchanged, and it is not marked done.\"")
    _the_line_is_what_lets_the_date_move(doc, 3)


def _the_line_is_what_lets_the_date_move(doc, i):
    """The check against the file as main held it before moved line `i`: clean with the line, one error without it."""
    head = json.loads(json.dumps(doc))
    mv = _leagues(head)["moved"][i]
    del _leagues(head)["moved"][i + 1:]                                # the file as line i's own PR left it
    _step(_leagues(head), ELC).update(due=mv["now"], done=None)
    base, bare = json.loads(json.dumps(head)), json.loads(json.dumps(head))
    _step(_leagues(base), ELC)["due"] = mv["was"]
    del _leagues(base)["moved"][i]
    del _leagues(bare)["moved"][i]
    assert rm.check_moves(base, head) == []                            # with the line: clean
    errs = rm.check_moves(base, bare)                                  # without it: the date moves unwritten
    assert len(errs) == 1 and f"due {mv['was']} -> {mv['now']} has no moved line" in errs[0]


def test_the_step_sits_where_its_date_puts_it_and_the_lane_stays_declared():
    ln = _leagues()
    whats = [st["what"] for st in ln["steps"]]
    c, e, b = (whats.index(_step(ln, s)["what"]) for s in (STEP_C, ELC, BL1))
    # step (c), then ELC's, then BL1's window step, then FL1's (addendum 746 item 6)
    assert c + 1 == e and e + 1 == b == len(whats) - 2
    assert [st["due"] for st in ln["steps"][c:]] == ["2026-12-20", "2027-01-02", "2027-01-13", "2027-01-16"]
    # 685 item 4(c): roadmap.STATES has no state for one league confirming and four in their windows
    assert ln["state"] == "declared" and "confirming" in rm.STATES and ln["earliest_live"] is None
    assert rm.next_step(ln)[1] is ln["steps"][e]                # step (c) done (addendum 752 item 4(f))


def test_a_head_without_the_moved_line_fails_check_moves():
    base = _doc()
    head = json.loads(json.dumps(base))
    _leagues(head)["moved"] = _leagues(head)["moved"][:1]       # 685's line dropped: the date moves unwritten
    _step(_leagues(base), STEP_C)["due"] = "2026-12-06"          # the base as main held it before this PR
    _leagues(base)["moved"] = _leagues(base)["moved"][:1]
    errs = rm.check_moves(base, head)
    assert len(errs) == 1 and "due 2026-12-06 -> 2026-12-20 has no moved line" in errs[0]
    assert rm.check_moves(base, _doc()) == []                   # with the line: clean
