"""ARCHITECT 2026-12-22 08:30 ET, addendum 752 item 4 (#322): lane pd after leagues-pd-v1's window PASSED and
soccer-expansion-v1's confirmation was recorded CONFIRMED (addenda 751 and 752): the record step done, two steps
appended, earliest_live 2026-12-22 -> 2027-02-09 with its moved line. Lane leagues: step (c) done on 2026-12-20 (750
item 5(a)) and FL1's step appended (746 item 6). The quoted texts are the architect's, verbatim."""
from __future__ import annotations

import copy
import json
from pathlib import Path

from src import roadmap as rm

ROOT = Path(__file__).resolve().parents[1]
PD_DONE = (
    "addendum 752 items 1 and 2 (ARCHITECT 2026-12-22): soccer-expansion-v1's confirmation recorded by the "
    "operator's block at 13:23Z on the host's copy of 2026-12-22 09:30Z, after leagues-pd-v1's verdict (447 "
    "C2): CONFIRMED, pooled log-loss 0.964108 on the frozen cohort of 60 against the reference 1.074830 and "
    "the bar 1.0986; the record is commit f845cfd9")
PD_STEP_1 = (
    "leagues-pd-v1's confirmation (ARCHITECT 2026-12-22, addenda 751 and 752; the window was read ONCE on "
    "12-22 and PASSED, status confirming): the 60th qualifying La Liga 2026/27 game after the opening (match "
    "16299, kickoff 2026-12-20T17:30:00Z), in the window's order (447 C1), is final, at the same bar. By the "
    "stored schedule on the host's copy of 2026-12-22 the 60th falls in the round stored at one placeholder "
    "time on 2027-02-07 (match 16361 by id, the 61st at the same stored time), whose last day is taken as "
    "Monday 2027-02-08; every game assumed to get a three-way close and a stored prospective row.")
PD_STEP_2 = (
    "leagues-pd-v1's confirmation read and its record, once, by the architect's block, the day after the 60th "
    "is final (leagues-confirmation-read).")
PD_WHY = (
    "earliest_live moves from 2026-12-22 to 2027-02-09: on 2026-12-22 the pd lane's own confirmation was "
    "recorded CONFIRMED and leagues-pd-v1's window PASSED (addenda 751 and 752), so of the union's needs (223 "
    "item 2(a)) one remains, the leagues path's confirmation of 60 more at the same bar; by the stored "
    "schedule on the host's copy of 2026-12-22 its 60th game falls in the round stored at 2027-02-07 (match "
    "16361 by id), last day Monday 2027-02-08, and its one read is the day after. The date is the read's and "
    "never its outcome's (59 item 5(c)); a call follows only the Desk's own addendum. No bar moves.")
C_DONE = (
    "addenda 750, 751 and 752 (ARCHITECT 2026-12-22): La Liga's 60th window member (match 16299) kicked off "
    "2026-12-20T17:30Z and Serie A's (match 17428) 2026-12-20T19:45Z; each window was read ONCE on 2026-12-22 "
    "on the host's copy of that day: leagues-pd-v1 PASSED (0.923569 against the close's 0.929674, below by "
    "0.006105) and confirms under lane pd's steps; leagues-sa-v1 was REJECTED (1.003527 against the close's "
    "0.988287, above by 0.015241): Serie A stays shadow through 2026/27 and the successor lane (#656) carries "
    "it (220 item 3's FAIL clause)")
FL1_STEP = (
    "the 60th 2026/27 window fixture of FL1 is final, the date step (c)'s own text gives for it (addendum 746 "
    "item 6)")
# the end of lane pd's live_needs as the file held it before 752 (written by addendum 226 item 4(a))
NEEDS_TAIL = (
    " The confirmation waits: its cohort's fixtures after 2026-11-02T18:10:00Z stay fenced by leagues-pd-v1's "
    "window, and it is recorded the same morning, after the leagues read (223 item 2(a)). Then the Desk's "
    "SOCCER policy unchanged, half units until 30 calls are graded in the league.")


def _doc() -> dict:
    doc = json.loads((ROOT / "docs" / "roadmap.json").read_text(encoding="utf-8"))
    assert rm.validate(doc) == []
    return doc


def _lane(doc: dict, lid: str) -> dict:
    return next(ln for ln in doc["lanes"] if ln["lane"] == lid)


def test_752_lane_pd_the_record_step_is_done_and_two_steps_follow():
    ln = _lane(_doc(), "pd")
    rec, one, two = ln["steps"][1:]
    assert (rec["due"], rec["done"]["date"]) == ("2026-12-22", "2026-12-22")
    # item 4(b): "with this receipt and the record PR's number added"
    assert rec["done"]["receipt"] == PD_DONE + "; the record PR is #1337"
    assert one == {"what": PD_STEP_1, "owner": "calendar", "due": "2027-02-08", "done": None}
    assert two == {"what": PD_STEP_2, "owner": "operator", "due": "2027-02-09", "done": None}
    # item 4(c): "The state stays confirming"
    assert ln["state"] == "confirming" and rm.next_step(ln)[1] is one


def test_752_lane_pd_earliest_live_moves_with_its_line():
    ln = _lane(_doc(), "pd")
    assert ln["earliest_live"] == "2027-02-09" and len(ln["moved"]) == 4
    assert ln["moved"][3] == {
        "moved_on": "2026-12-22", "which": "earliest_live", "was": "2026-12-22", "now": "2027-02-09", "why": PD_WHY,
        "ruling": "ARCHITECT 2026-12-22 08:30 ET, addendum 752 item 4(d) (MOVED LINE, lane pd, verbatim in why)"}
    # item 4(e), settled by addendum 753 item 3(a): the id stays, because with leagues-pd-v1 coverage's La Liga tag loses
    # the entry's id and declared stamp (deploy/hosting/coverage_map.py shadow_of)
    assert ln["registry_id"] == "soccer-expansion-v1"
    # "The lane's live_needs text is not rewritten": its tail here, its front in tests/test_records_226.py
    assert ln["live_needs"].endswith(NEEDS_TAIL)


def test_752_lane_leagues_step_c_is_done_and_fl1_has_its_step():
    ln = _lane(_doc(), "leagues")
    c = next(st for st in ln["steps"] if st["what"].startswith("step (c) (addendum 156 item 1)"))
    assert (c["due"], c["done"]) == ("2026-12-20", {"date": "2026-12-20", "receipt": C_DONE})
    after = ln["steps"][ln["steps"].index(c) + 1:]
    assert after[-1] == {"what": FL1_STEP, "owner": "calendar", "due": "2027-01-16", "done": None}
    # item 4(f): "No Serie A step. The lane's state stays declared."
    # 752 moved no date of this lane; its third and fourth moved lines are ELC's (addenda 832 item 3(b), 839 item 2(f))
    assert ln["state"] == "declared" and ln["earliest_live"] is None and len(ln["moved"]) == 4
    assert [st["what"][:5] for st in after[:-1]] == ["ELC's", "BL1's"]


def test_752_a_head_without_the_moved_line_fails_the_base_check():
    head = _doc()                                    # lane pd's date and lines as 752 left them, then as main held them
    _lane(head, "pd")["earliest_live"], _lane(head, "pd")["moved"] = "2027-02-09", _lane(head, "pd")["moved"][:4]
    base = copy.deepcopy(head)
    _lane(base, "pd")["earliest_live"], _lane(base, "pd")["moved"] = "2026-12-22", _lane(base, "pd")["moved"][:3]
    assert rm.check_moves(base, head) == []
    _lane(head, "pd")["moved"].pop()
    errs = rm.check_moves(base, head)
    assert len(errs) == 1 and errs[0].startswith("lane 'pd': earliest_live 2026-12-22 -> 2027-02-09 has no moved line")
