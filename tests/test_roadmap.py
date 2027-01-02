"""THE ROADMAP (ARCHITECT 2026-10-13, addendum 59 item 5, #486): docs/roadmap.json and `python cli.py roadmap`.

(e), verbatim in part: "Validation, in code and as a test on the real file, so a bad file cannot merge: lane ids
unique; issue an integer; state and owner from their sets; every date a real date; a lane that is not live or closed
has a step not done; due dates never go backwards down a lane's steps; earliest_live, where set, is not before the last
step's due date; every moved line has its six parts." Read-only, no database, no network; exit 0 whatever is overdue,
2 (naming the entry) on a file that does not validate.
"""
from __future__ import annotations

import copy
import json
import socket
from datetime import date, timedelta

import pytest
from click.testing import CliRunner

from src import roadmap as rm


def _real():
    return json.loads(rm.ROADMAP_PATH.read_text(encoding="utf-8"))


def _cli(*args):
    from cli import cli
    return CliRunner().invoke(cli, ["roadmap", *args])


# --- the real files: a bad one cannot merge ---

def test_the_real_roadmap_file_validates():
    assert rm.validate(_real()) == []
    assert rm.load()["lanes"]


def test_the_real_taxonomy_milestone_dates_validate():
    assert rm.validate_milestones(json.loads(rm.TAXONOMY_PATH.read_text(encoding="utf-8"))) == []


def test_the_file_lives_outside_data_and_is_tracked_json():
    assert rm.ROADMAP_PATH.relative_to(rm.ROOT).parts[0] == "docs"
    assert "data" not in rm.ROADMAP_PATH.relative_to(rm.ROOT).parts


def test_item_6_the_two_ledger_dates_are_moved():
    """Addendum 59 item 6: "Cutover ~Oct 8" 2026-10-08 -> 2026-10-30; "Executable-edge ruling (2 wks of ladders)"
    2026-10-13 -> 2026-10-20. The titles stay."""
    ms = {m["title"]: m["due_on"] for m in json.loads(rm.TAXONOMY_PATH.read_text(encoding="utf-8"))["milestones"]}
    assert ms["Cutover ~Oct 8"] == "2026-10-30"
    assert ms["Executable-edge ruling (2 wks of ladders)"] == "2026-10-20"


# --- the print ---

def test_the_print_on_the_ruled_day_lists_each_lane_in_order_with_its_next_step():
    out = _cli("--today", "2026-10-13")
    assert out.exit_code == 0, out.output
    lines = out.output.splitlines()
    titles = [ln["title"] for ln in _real()["lanes"]]
    heads = [ln for ln in lines if " · #" in ln and not ln.startswith(" ")]
    assert [h.split(" · #")[0] for h in heads] == titles
    first = _real()["lanes"][0]
    i = lines.index(next(h for h in heads if h.startswith(first["title"])))
    assert lines[i] == (f"{first['title']} · #{first['issue']} · {first['state']} · earliest live "
                        f"{first['earliest_live'] or 'not set'} · vs close: {first['vs_close']}")
    nxt = next(st for st in first["steps"] if st["done"] is None)     # the first step not done (addendum 422 item 3 done-marked unl's first)
    days = (date.fromisoformat(nxt["due"]) - date(2026, 10, 13)).days     # read from the file: its dates move by ruling
    assert lines[i + 1] == f"  next: {nxt['what']} · {nxt['owner']} · due {nxt['due']} · in {days} days"
    # done since addendum 168 item 5 (the H2 cutover, 2026-10-26 13:45:11Z): the line says done whatever the day
    assert "  Cutover ~Oct 8 · 2026-10-30 · done 2026-10-26" in lines
    # done since addendum 154 item 3 (ruled 2026-10-20, addendum 146): the line says done whatever the day
    assert "  Executable-edge ruling (2 wks of ladders) · 2026-10-20 · done 2026-10-20" in lines
    assert lines[-1] == "overdue: 0"


def test_overdue_steps_and_milestones_are_counted_and_the_exit_stays_0(tmp_path, monkeypatch):
    doc = _real()
    tax = {"milestones": [{"title": "M1", "due_on": "2026-10-15", "description": ""},
                          {"title": "M2", "due_on": None, "description": ""}]}
    by = {ln["lane"]: ln for ln in doc["lanes"]}
    for st in by["ncaa"]["steps"] + by["cups"]["steps"]:        # the two lanes' steps, none done, whatever the file says
        st["done"] = None
    (tmp_path / "r.json").write_text(json.dumps(doc))
    (tmp_path / "t.json").write_text(json.dumps(tax))
    monkeypatch.setattr(rm, "ROADMAP_PATH", tmp_path / "r.json")
    monkeypatch.setattr(rm, "TAXONOMY_PATH", tmp_path / "t.json")
    out = _cli("--today", "2026-10-17")
    assert out.exit_code == 0, out.output
    lines = out.output.splitlines()
    # ncaa: its first step (due 2026-10-16) is a day late; cups: its first two steps (10-14, 10-15) are late
    assert f"  next: {by['ncaa']['steps'][0]['what']} · architect · due 2026-10-16 · OVERDUE 1 day" in lines
    assert any(ln.startswith(f"  next: {by['cups']['steps'][0]['what']}") and
               ln.endswith("OVERDUE 3 days (+1 more step overdue)") for ln in lines)
    assert "  M1 · 2026-10-15 · OVERDUE 2 days" in lines and not any("M2" in ln for ln in lines)
    assert lines[-1] == "overdue: 4"                    # ncaa 1 + cups 2 + milestone M1


def test_a_done_step_is_not_next_and_not_overdue():
    doc = _real()
    lane = next(ln for ln in doc["lanes"] if ln["lane"] == "cups")
    for st in lane["steps"]:
        st["done"] = None
    lane["steps"][0]["done"] = {"date": "2026-10-14", "receipt": "the probe's console, pasted on #78"}
    assert rm.validate(doc) == []
    assert rm.next_step(lane)[0] == 2
    assert rm.overdue_steps(lane, date(2026, 10, 15)) == []
    assert rm.overdue_steps(lane, date(2026, 10, 16)) == [2]


@pytest.mark.parametrize("due, today, text", [
    ("2026-10-14", "2026-10-13", "in 1 day"), ("2026-10-15", "2026-10-13", "in 2 days"),
    ("2026-10-20", "2026-10-13", "in 7 days"), ("2026-10-13", "2026-10-13", "today"),
    ("2026-10-12", "2026-10-13", "OVERDUE 1 day"), ("2026-10-11", "2026-10-13", "OVERDUE 2 days"),
    ("2026-10-08", "2026-10-13", "OVERDUE 5 days"),
])
def test_the_count_of_days(due, today, text):
    """5(e)'s forms "in N days", "today" or "OVERDUE N days"; addendum 61 item 5: "One day is singular: 'in 1 day',
    'OVERDUE 1 day'"."""
    assert rm.when(date.fromisoformat(due), date.fromisoformat(today)) == text


def test_a_lane_with_no_step_left_prints_none(tmp_path, monkeypatch):
    doc = _real()
    doc["lanes"][0]["state"] = "live"
    for st in doc["lanes"][0]["steps"]:
        st["done"] = {"date": "2026-11-12", "receipt": "the confirmation record"}
    lines, n = rm.report(date(2026, 11, 13), path=_write(tmp_path, doc))
    assert lines[2] == "  next: none (live)"


def test_today_defaults_to_the_machines_local_date():
    out = _cli()
    assert out.exit_code == 0, out.output
    assert f"today {date.today().isoformat()}" in out.output.splitlines()[0]


def test_lanes_data_is_the_print_as_data_with_no_eta_for_an_undated_lane(tmp_path):
    """ARCHITECT 2026-10-18, addendum 125 item 2(a) (#589): `coverage --json` carries "the lanes of docs/roadmap.json
    with their competitions, status and dated ETAs, read as `cli.py roadmap` reads them (no new source of truth; if a
    lane carries no date it prints "no ETA")". lanes_data() is load() and the print's own lane_lines(): each lane's
    two lines are the print's, in its order; the ETA is "earliest live <date>", or "no ETA" where earliest_live is
    null; the next step is the print's (done steps skipped, overdue counted); a lane with no competitions reads null."""
    day = date(2026, 10, 18)
    printed = _cli("--today", day.isoformat()).output.splitlines()
    got = rm.lanes_data(day)
    real = _real()["lanes"]
    assert [g["lane"] for g in got] == [ln["lane"] for ln in real]
    heads = [i for i, ln in enumerate(printed) if " · #" in ln and not ln.startswith(" ")]
    assert [(printed[i], printed[i + 1].strip()) for i in heads] == [(g["line"], g["next_line"]) for g in got]
    for g, ln in zip(got, real):
        assert (g["title"], g["issue"], g["state"], g["competitions"]) == (ln["title"], ln["issue"], ln["state"],
                                                                          ln.get("competitions"))
        assert g["eta"] == (f"earliest live {ln['earliest_live']}" if ln["earliest_live"] else "no ETA")
    assert {g["lane"] for g in got if g["eta"] == "no ETA"} == {"leagues", "nfl-qb", "mlb-pitchers",
                                                                 "pl-availability",       # addendum 198
                                                                 "nfl-confirm",           # addendum 215 item 1
                                                                 "nfl-v2",                # addendum 265 item 4
                                                                 "mlb-retire",            # addendum 472 item 1: earliest_live null
                                                                 "cups",                  # addendum 256 item 5
                                                                 "availability-record",   # addendum 252 item 7
                                                                 "soccer-v23",            # addendum 216 item 3
                                                                 "basketball-market-only",  # addendum 261 item 1(f)
                                                                 "tennis-market-only",    # addendum 261 item 2(e)
                                                                 "ncaa",                  # addendum 302 item 3
                                                                 "nhl",                   # addendum 375 item 3(a)
                                                                 "inferred-layer",        # addendum 375 item 3(c)
                                                                 "mlb-successor",         # addendum 632 item 5: earliest_live null
                                                                 "nfl-2027",              # addendum 731 item 1(l): earliest_live null
                                                                 "record-tools",          # addendum 864 item 2: tooling, earliest_live null
                                                                 "cockpit-host-word"}     # addendum 876 item 2(b): a cure, earliest_live null
    # ncaa: since ARCHITECT 2026-11-09 09:35 ET, addendum 302 item 3, the one run's step done on the #79 console and the
    # two on-PASS steps cleared by the FAIL; ARCHITECT 2026-11-09 12:50 ET, addendum 309 item 3(1): state "to declare"
    # with ONE dated step, the 2027 candidate's declaration due 2027-02-01 (owner architect): its next step
    ncaa = next(g for g in got if g["lane"] == "ncaa")
    assert ncaa["state"] == "to declare" and ncaa["eta"] == "no ETA"
    # ARCHITECT 2026-12-25 10:52 ET, addendum 809 item 1 (808 item 2(b)): #1379's code step, due 2027-01-08, goes on the
    # lane in due order before the declaration. Done 2026-12-31 on #1398's merge (ARCHITECT 2026-12-31 09:26 ET, addendum
    # 842 item 2(d)): the declaration, the lane's last, is its next step again
    assert ncaa["next_line"].startswith("next: the 2027 college candidate declares, with 302 item 3's spread pre-check ")
    assert ncaa["next_line"].endswith(" · architect · due 2027-02-01 · in 106 days"), ncaa["next_line"]    # day 10-18
    last = _lane(_real(), "ncaa")["steps"][-1]
    assert last["what"].startswith("the 2027 college candidate declares, with 302 item 3's spread pre-check on the "
                                   "declared constants before any gate run (ARCHITECT 2026-11-09 12:50 ET")
    assert (last["owner"], last["due"], last["done"]) == ("architect", "2027-02-01", None)
    doc = _real()
    _lane(doc, "unl")["state"] = "live"
    for st in _lane(doc, "unl")["steps"]:
        st["done"] = {"date": "2026-11-12", "receipt": "the confirmation record"}
    del _lane(doc, "pd")["competitions"]
    one = {g["lane"]: g for g in rm.lanes_data(day, path=_write(tmp_path, doc))}
    assert (one["unl"]["next"], one["unl"]["next_line"], one["unl"]["overdue"]) == (None, "next: none (live)", 0)
    assert one["pd"]["competitions"] is None
    with pytest.raises(rm.RoadmapError):                          # the print's refusal, never a guessed lane
        rm.lanes_data(day, path=_write(tmp_path, _broken(lambda d: _lane(d, "pd").__setitem__("title", "")), "b.json"))


def test_a_today_that_is_not_a_real_date_exits_2():
    out = _cli("--today", "2026-02-30")
    assert out.exit_code == 2 and "not a real date" in out.output


def test_the_command_opens_no_database_and_no_network(monkeypatch):
    import cli as climod
    from src.db import database

    def no(*a, **k):
        raise AssertionError("the roadmap touched the database or the network")
    monkeypatch.setattr(climod, "session_scope", no)
    monkeypatch.setattr(database, "session_scope", no)
    monkeypatch.setattr(database._engine, "connect", no)
    monkeypatch.setattr(socket, "create_connection", no)
    monkeypatch.setattr(socket.socket, "connect", no)
    out = _cli("--today", "2026-10-13")
    assert out.exit_code == 0, out.output


# --- the validation: each rule refuses, names the entry, and the command exits 2 ---

def _write(tmp_path, doc, name="r.json"):
    p = tmp_path / name
    p.write_text(json.dumps(doc))
    return p


def _broken(edit):
    doc = copy.deepcopy(_real())
    edit(doc)
    return doc


def _lane(doc, lane_id):
    return next(ln for ln in doc["lanes"] if ln["lane"] == lane_id)


_MOVE = {"moved_on": "2026-10-20", "which": "steps[2].due", "was": "2026-10-20", "now": "2026-10-22",
         "why": "the declaration came two days late", "ruling": "addendum 60 item 1"}
# Lane ncaa holds one real moved line since ARCHITECT 2026-11-09 09:35 ET, addendum 302 item 3 (earliest_live 2026-11-24
# cleared by ncaa-elo-v2's FAIL), so a moved line appended to it below is its second: "moved 2"

BROKEN = [
    ("lane ids unique", lambda d: _lane(d, "pd").__setitem__("lane", "unl"), "lane 'unl': lane id not unique"),
    ("issue an integer", lambda d: _lane(d, "ncaa").__setitem__("issue", "79"), "lane 'ncaa': issue '79' is not an integer"),
    ("issue not a bool", lambda d: _lane(d, "ncaa").__setitem__("issue", True), "lane 'ncaa': issue True is not an integer"),
    ("state from its set", lambda d: _lane(d, "nhl").__setitem__("state", "paused"), "lane 'nhl': state 'paused' is not one of"),
    ("owner from its set", lambda d: _lane(d, "nhl")["steps"][1].__setitem__("owner", "schedule"),
     "lane 'nhl' step 2: owner 'schedule' is not one of"),
    ("a real due date", lambda d: _lane(d, "ncaa")["steps"][2].__setitem__("due", "2026-11-31"),
     "lane 'ncaa' step 3: due '2026-11-31' is not a real date"),
    ("a due date written YYYY-MM-DD", lambda d: _lane(d, "ncaa")["steps"][2].__setitem__("due", "2026-11-8"),
     "lane 'ncaa' step 3: due '2026-11-8' is not a real date"),
    ("a real done date", lambda d: _lane(d, "cups")["steps"][0].__setitem__("done", {"date": "yesterday", "receipt": "x"}),
     "lane 'cups' step 1: done date 'yesterday' is not a real date"),
    ("a done step carries its receipt", lambda d: _lane(d, "cups")["steps"][0].__setitem__("done", "2026-10-14"),
     "lane 'cups' step 1: done is neither null nor {date, receipt}"),
    ("a real earliest_live", lambda d: _lane(d, "unl").__setitem__("earliest_live", "2026-11-31"),
     "lane 'unl': earliest_live '2026-11-31' is not a real date"),
    ("a lane not live or closed has a step not done",
     lambda d: [_lane(d, "cups").__setitem__("state", "blocked")] +
     [st.__setitem__("done", {"date": "2026-10-14", "receipt": "r"}) for st in _lane(d, "cups")["steps"]],
     "lane 'cups': state 'blocked' and no step left to do"),
    ("due dates never go backwards", lambda d: _lane(d, "ncaa")["steps"][4].__setitem__("due", "2026-11-07"),
     "lane 'ncaa' step 5: due 2026-11-07 goes backwards from step 4's 2026-11-08"),
    # lane nhl's last step is the 2027-01-19 ruling step since addendum 640 item 3 (earliest_live cleared)
    ("earliest_live not before the last step's due", lambda d: _lane(d, "nhl").__setitem__("earliest_live", "2026-11-20"),
     "lane 'nhl': earliest_live 2026-11-20 is before the last step's due date 2027-01-19"),
    ("every moved line has its six parts",
     lambda d: _lane(d, "ncaa")["moved"].append({"moved_on": "2026-10-20", "which": "steps[2].due", "was": "2026-10-20",
                                                 "now": "2026-10-22", "why": "late"}),
     "lane 'ncaa' moved 2: missing ruling"),
    ("a moved line's dates are real",
     lambda d: _lane(d, "ncaa")["moved"].append({"moved_on": "2026-10-20", "which": "steps[2].due", "was": "2026-10-20",
                                                 "now": "soon", "why": "late", "ruling": "addendum 60 item 1"}),
     "lane 'ncaa' moved 2: now 'soon' is not a real date"),
    ("a lane keeps its keys", lambda d: _lane(d, "pd").pop("vs_close"), "lane 'pd': missing vs_close"),
    ("a lane id", lambda d: d["lanes"][1].__setitem__("lane", " "), "lane 2: no lane id"),
    ("a title", lambda d: _lane(d, "pd").__setitem__("title", ""), "lane 'pd': no title"),
    ("a registry id or null", lambda d: _lane(d, "pd").__setitem__("registry_id", ""),
     "lane 'pd': registry_id '' is neither null nor an id"),
    ("live_needs", lambda d: _lane(d, "pd").__setitem__("live_needs", " "), "lane 'pd': no live_needs"),
    ("text the print can write", lambda d: _lane(d, "pd").__setitem__("title", "\ud83d"), "lane 'pd': no title"),
    ("steps a list", lambda d: _lane(d, "pd").__setitem__("steps", "two"), "lane 'pd': steps is not a list"),
    ("a step an object", lambda d: _lane(d, "pd")["steps"].__setitem__(0, "x"), "lane 'pd' step 1: not an object"),
    ("a step keeps its keys", lambda d: _lane(d, "pd")["steps"][0].pop("due"), "lane 'pd' step 1: missing due"),
    ("a step's what", lambda d: _lane(d, "pd")["steps"][0].__setitem__("what", ""), "lane 'pd' step 1: no what"),
    ("a done step's receipt kept", lambda d: _lane(d, "cups")["steps"][0].__setitem__("done", {"date": "2026-10-14"}),
     "lane 'cups' step 1: done is neither null nor {date, receipt}"),
    ("a done step's receipt not blank",
     lambda d: _lane(d, "cups")["steps"][0].__setitem__("done", {"date": "2026-10-14", "receipt": " "}),
     "lane 'cups' step 1: done with no receipt"),
    ("moved a list", lambda d: _lane(d, "pd").__setitem__("moved", "none"), "lane 'pd': moved is not a list"),
    ("a moved line an object", lambda d: _lane(d, "pd")["moved"].insert(0, "x"), "lane 'pd' moved 1: not an object"),
    ("a confirming lane has a step left",
     lambda d: [st.__setitem__("done", {"date": "2026-11-12", "receipt": "r"}) for st in _lane(d, "unl")["steps"]],
     "lane 'unl': state 'confirming' and no step left to do"),
    ("a lane to declare has a step left",      # nfl-qb (nhl was closed by addendum 496, reopened by 639)
     lambda d: [st.__setitem__("done", {"date": "2026-10-23", "receipt": "r"}) for st in _lane(d, "nfl-qb")["steps"]],
     "lane 'nfl-qb': state 'to declare' and no step left to do"),
    ("within a lane no two steps share a what (addendum 60 item 3)",
     lambda d: _lane(d, "ncaa")["steps"][3].__setitem__("what", _lane(d, "ncaa")["steps"][1]["what"]),
     "lane 'ncaa' step 4: what"),
    ("a cleared now only for earliest_live (addendum 61 item 4)",
     lambda d: _lane(d, "ncaa")["moved"].append({**_MOVE, "now": None}), "lane 'ncaa' moved 2: missing now"),
    ("was is always a real date (addendum 61 item 4)",
     lambda d: _lane(d, "ncaa")["moved"].append({**_MOVE, "which": "earliest_live", "was": None, "now": None}),
     "lane 'ncaa' moved 2: missing was"),
    ("competitions a list (addendum 111 item 2)", lambda d: _lane(d, "pd").__setitem__("competitions", "PD"),
     "lane 'pd': competitions 'PD' is not a list of competition codes"),
    ("competitions not empty", lambda d: _lane(d, "pd").__setitem__("competitions", []),
     "lane 'pd': competitions [] is not a list of competition codes"),
    ("a competition code is text", lambda d: _lane(d, "cups").__setitem__("competitions", ["CL", 7]),
     "lane 'cups': competitions ['CL', 7] is not a list of competition codes"),
    ("a competition code is not blank", lambda d: _lane(d, "cups").__setitem__("competitions", ["CL", " "]),
     "lane 'cups': competitions ['CL', ' '] is not a list of competition codes"),
    ("a competition code as the DB stores it, unpadded",
     lambda d: _lane(d, "nhl").__setitem__("competitions", [" NHL"]),
     "lane 'nhl': competitions [' NHL'] is not a list of competition codes"),
    ("a competition code named once", lambda d: _lane(d, "leagues").__setitem__("competitions", ["SA", "BL1", "SA"]),
     "lane 'leagues': competitions ['SA', 'BL1', 'SA'] names a code twice"),
]

# Addendum 111 item 2 (ARCHITECT 2026-10-17 10:35 ET, #575), verbatim: "Nations League [UNL]; La Liga [PD]; the
# four-league lane [SA, BL1, FL1, ELC]; College [NCAA]; Hockey [NHL]; Cups [CL, EFL, UEL]; NFL QB [NFL]; MLB pitcher
# [MLB]."
# ARCHITECT 2026-11-01 10:05 ET, addendum 198 item 5: "the roadmap lane (declared; ...)": lane pl-availability, [PL].
# ARCHITECT 2026-11-02 10:15 ET, addendum 214 item 4(d): "a new lane "nfl-confirm"" (item 3: nfl_elo_v1 "as a SHADOW:
# its predictions keep being exported on every NFL page"), [NFL].
# ARCHITECT 2026-11-02 10:35 ET, addendum 215 item 3: "a lane "nfl-v2" on the roadmap": nfl_elo_v2's lane, [NFL].
# ARCHITECT 2026-11-03 07:55 ET, addendum 226 item 4(a): "lane leagues: PD into `competitions`" (223 item 2(f) Q2: "lane
# pd keeps [PD] for its own confirmation; a competition in two lanes is the truth").
# ARCHITECT 2026-11-05 11:40 ET, addendum 261 item 1: "LANE basketball-market-only (Issue: Code files it; competitions
# NBA, NCAAMB, WNBA; Sport.BASKETBALL = "basketball")".
# ARCHITECT 2026-11-23 15:51 ET, addendum 472 item 1: lane mlb-retire on #746, "competitions ["MLB"]".
# ARCHITECT 2026-12-03 08:12 ET, addendum 632 item 5: lane mlb-successor on #1231, "competitions MLB".
# ARCHITECT 2026-12-18 09:09 ET, addendum 731 item 1(l): lane nfl-2027 on #780; the order names no competitions.
# ARCHITECT 2026-12-31 13:50 ET, addendum 864 item 2: lane record-tools on #1445, tooling for no competition.
# ARCHITECT 2027-01-01 18:21 ET, addendum 876 item 2(b): lane cockpit-host-word on #1448; the order names no code.
RULED_COMPETITIONS = {"unl": ["UNL"], "pd": ["PD"], "leagues": ["PD", "SA", "BL1", "FL1", "ELC"], "ncaa": ["NCAA"],
                      "nhl": ["NHL"], "cups": ["CL", "EFL", "UEL"], "nfl-qb": ["NFL"], "nfl-v2": ["NFL"],
                      "nfl-confirm": ["NFL"], "mlb-pitchers": ["MLB"], "pl-availability": ["PL"],
                      "availability-record": None,   # addendum 252: tooling, prices nothing (never SHADOW evidence)
                      "soccer-v23": ["PL"],       # addendum 216 item 3: the PASS shadow is on the host's PL pages
                      "basketball-market-only": ["NBA", "NCAAMB", "WNBA"],   # addendum 261 item 1: market-only
                      "tennis-market-only": ["ATP", "WTA"],   # addendum 261 item 2: "competitions ATP, WTA"
                      "inferred-layer": None,   # addendum 375 item 3(c): a data layer across sports, no competitions ruled
                      "mlb-retire": ["MLB"],   # addendum 472 item 1: competitions ["MLB"]
                      "mlb-successor": ["MLB"],   # addendum 632 item 5: competitions MLB
                      "nfl-2027": None,   # addendum 731 item 1(l): the order names no competitions, so none is set
                      "record-tools": None,   # addendum 864 item 2: tooling, no competition
                      "cockpit-host-word": None}   # addendum 876 item 2: soccer on the page, no code named, so none is set


def test_each_lane_carries_the_ruled_competitions():
    assert {ln["lane"]: ln.get("competitions") for ln in _real()["lanes"]} == RULED_COMPETITIONS
    assert rm.OPTIONAL_LANE_KEYS == ("competitions",) and "competitions" not in rm.LANE_KEYS


def test_competitions_is_optional():
    """A lane without the field validates (the field is the only optional key); the print does not show it."""
    assert rm.validate(_broken(lambda d: [ln.pop("competitions", None) for ln in d["lanes"]])) == []
    printed = _cli("--today", "2026-10-17").output.splitlines()
    # A step's own what, as it stands in docs/roadmap.json, is prose and may say "competitions": tennis's wiring step
    # ("competitions ATP and WTA", unchanged) became the lane's printed next step when the records PR marked the probe
    # step done (addendum 269 item 5, addendum 270 item 6). Only that verbatim what text is removed before the check;
    # the field never prints, on any line of any lane.
    whats = sorted({st["what"] for ln in _real()["lanes"] for st in ln["steps"]}, key=len, reverse=True)

    def _without_whats(line):
        for what in whats:
            line = line.replace(what, "")
        return line

    assert printed and not any("competitions" in _without_whats(line) or "'UNL'" in line for line in printed)

# (d): "the day it was moved, which date, what it was, what it is now, why, and the addendum and item"
SIX_PARTS = ("moved_on", "which", "was", "now", "why", "ruling")


def test_the_six_parts_are_the_ruled_six():
    assert tuple(rm.MOVED_PARTS) == SIX_PARTS


@pytest.mark.parametrize("part", SIX_PARTS)
def test_every_moved_line_has_its_six_parts_each_one(part):
    doc = _broken(lambda d: _lane(d, "ncaa")["moved"].append({k: v for k, v in _MOVE.items() if k != part}))
    assert any(e.startswith(f"lane 'ncaa' moved 2: missing {part}") for e in rm.validate(doc)), rm.validate(doc)


@pytest.mark.parametrize("part", ["moved_on", "was", "now"])
def test_each_date_of_a_moved_line_is_a_real_date(part):
    doc = _broken(lambda d: _lane(d, "ncaa")["moved"].append({**_MOVE, part: "2026-13-01"}))
    assert any(e.startswith(f"lane 'ncaa' moved 2: {part} '2026-13-01' is not a real date") for e in rm.validate(doc))


@pytest.mark.parametrize("state", ["live", "closed"])
def test_a_live_or_closed_lane_may_have_every_step_done(state):
    def edit(d):
        ln = _lane(d, "cups")
        ln["state"] = state
        for st in ln["steps"]:
            st["done"] = {"date": "2026-10-15", "receipt": "the ruling on the data"}
    assert rm.validate(_broken(edit)) == []


def test_two_steps_due_the_same_day_do_not_go_backwards():
    assert rm.validate(_broken(lambda d: _lane(d, "ncaa")["steps"][3].__setitem__("due", "2026-11-08"))) == []


def test_a_milestone_due_today_is_today_and_not_overdue(tmp_path, monkeypatch):
    monkeypatch.setattr(rm, "TAXONOMY_PATH", _write(tmp_path, {"milestones": [
        {"title": "M0", "due_on": "2026-10-13", "description": ""}]}, "t.json"))
    out = _cli("--today", "2026-10-13")
    lines = out.output.splitlines()
    assert out.exit_code == 0 and "  M0 · 2026-10-13 · today" in lines and lines[-1] == "overdue: 0"


def test_a_file_nested_past_the_parsers_depth_exits_2(tmp_path, monkeypatch):
    p = tmp_path / "r.json"
    p.write_text("[" * 200000)
    monkeypatch.setattr(rm, "ROADMAP_PATH", p)
    out = _cli("--today", "2026-10-13")
    assert out.exit_code == 2 and "cannot be read as JSON" in out.output


@pytest.mark.parametrize("rule, edit, msg", BROKEN, ids=[b[0] for b in BROKEN])
def test_each_rule_refuses_and_names_the_entry(rule, edit, msg, tmp_path, monkeypatch):
    doc = _broken(edit)
    errs = rm.validate(doc)
    assert any(e.startswith(msg) for e in errs), errs
    monkeypatch.setattr(rm, "ROADMAP_PATH", _write(tmp_path, doc))
    out = _cli("--today", "2026-10-13")
    assert out.exit_code == 2, out.output
    assert out.output.startswith("ROADMAP REFUSED (does not validate):") and msg in out.output


def test_a_moved_line_with_its_six_parts_validates():
    doc = _broken(lambda d: _lane(d, "ncaa")["moved"].append(
        {"moved_on": "2026-10-20", "which": "steps[2].due", "was": "2026-10-20", "now": "2026-10-22",
         "why": "the declaration came two days late", "ruling": "addendum 60 item 1"}))
    assert rm.validate(doc) == []


def test_a_file_that_is_not_json_exits_2(tmp_path, monkeypatch):
    p = tmp_path / "r.json"
    p.write_text("{not json")
    monkeypatch.setattr(rm, "ROADMAP_PATH", p)
    out = _cli("--today", "2026-10-13")
    assert out.exit_code == 2 and "cannot be read as JSON" in out.output


@pytest.mark.parametrize("bad", ["2026-W01-1", "2026-W42-5", "20261013xx", "2026111199", "20261016  ",
                                 "2026-10-13T00", " 2026-10-13", "２０２６-10-13"])
def test_only_a_calendar_date_written_yyyy_mm_dd_is_a_real_date(bad):
    """Codex on #488: date.fromisoformat reads the ISO week 2026-W01-1 as 2025-12-29; it is not a YYYY-MM-DD date."""
    assert rm.real_date(bad) is None
    assert rm.real_date("2026-10-13") == date(2026, 10, 13)
    doc = _broken(lambda d: _lane(d, "cups")["steps"][0].__setitem__("due", bad))
    assert any(e.startswith("lane 'cups' step 1: due") for e in rm.validate(doc))


def test_an_iso_week_today_exits_2():
    out = _cli("--today", "2026-W01-1")
    assert out.exit_code == 2 and "not a real date" in out.output


@pytest.mark.parametrize("tax, msg", [
    (["not", "an", "object"], "the taxonomy: not an object"),
    ({"milestones": "none"}, "the taxonomy: no 'milestones' list"),
    ({"milestones": ["bad"]}, "milestone 1: not an object"),
    ({"milestones": [{"due_on": "2026-10-30"}]}, "milestone 1: no title"),
    ({"milestones": [{"title": "Cutover ~Oct 8", "description": ""}]}, "milestone 'Cutover ~Oct 8': no due_on"),
    ({"milestones": [{"description": ""}]}, "milestone 1: no due_on"),
    ({"milestones": [{"title": "M", "due_on": "2026-10-20", "done": "yes"}]},
     "milestone 'M': done is neither null nor {date, receipt}"),
    ({"milestones": [{"title": "M", "due_on": "2026-10-20", "done": {"date": "2026-10-32", "receipt": "r"}}]},
     "milestone 'M': done date '2026-10-32' is not a real date"),
    ({"milestones": [{"title": "M", "due_on": "2026-10-20", "done": {"date": "2026-10-20", "receipt": " "}}]},
     "milestone 'M': done with no receipt"),
])
def test_a_taxonomy_of_the_wrong_shape_exits_2_and_names_the_entry(tax, msg, tmp_path, monkeypatch):
    """Codex on #488: a taxonomy of valid JSON in the wrong shape refuses (exit 2, naming it), never a traceback."""
    monkeypatch.setattr(rm, "TAXONOMY_PATH", _write(tmp_path, tax, "t.json"))
    out = _cli("--today", "2026-10-13")
    assert out.exit_code == 2 and msg in out.output, out.output


def test_the_ledger_guide_shows_the_moved_milestone_dates():
    """Codex on #488: docs/LEDGER.md's milestone table carries the same two dates as the taxonomy (item 6)."""
    guide = (rm.ROOT / "docs" / "LEDGER.md").read_text(encoding="utf-8")
    assert "| Cutover ~Oct 8 | due 2026-10-30" in guide
    assert "| Executable-edge ruling (2 wks of ladders) | due 2026-10-20" in guide


def test_a_milestone_date_that_is_not_real_exits_2_and_names_it(tmp_path, monkeypatch):
    monkeypatch.setattr(rm, "TAXONOMY_PATH", _write(tmp_path, {"milestones": [{"title": "Cutover ~Oct 8",
                                                                                "due_on": "2026-10-32"}]}, "t.json"))
    out = _cli("--today", "2026-10-13")
    assert out.exit_code == 2 and "milestone 'Cutover ~Oct 8': due_on '2026-10-32'" in out.output


# --- addendum 61 items 4 and 5 ---

def test_the_plural_tail_stays_plural_past_one(tmp_path, monkeypatch):
    doc = _real()
    for st in _lane(doc, "ncaa")["steps"]:                      # none done, whatever the file says
        st["done"] = None
    tax = {"milestones": []}
    monkeypatch.setattr(rm, "ROADMAP_PATH", _write(tmp_path, doc))
    monkeypatch.setattr(rm, "TAXONOMY_PATH", _write(tmp_path, tax, "t.json"))
    lines, _ = rm.report(date(2026, 11, 9), path=tmp_path / "r.json", taxonomy_path=tmp_path / "t.json")
    ncaa = _lane(doc, "ncaa")
    late = rm.overdue_steps(ncaa, date(2026, 11, 9))
    assert len(late) >= 3
    assert any(ln.startswith(f"  next: {ncaa['steps'][0]['what']}") and
               ln.endswith(f"(+{len(late) - 1} more steps overdue)") for ln in lines), lines


def test_a_cleared_earliest_live_has_its_moved_line_with_now_null():
    """#492 RULED: "Clearing one is a move ... its moved line has which earliest_live, was the date, now null, and
    why. In a moved line now may be null where which is earliest_live; was is always a real date." """
    def edit(d):
        ln = _lane(d, "unl")
        ln["moved"].append({"moved_on": "2026-11-12", "which": "earliest_live", "was": ln["earliest_live"],
                            "now": None, "why": "the confirmation failed", "ruling": "addendum 70 item 1"})
        ln["earliest_live"] = None
    assert rm.validate(_broken(edit)) == []


def test_a_moved_line_must_carry_now_even_when_it_is_null():
    doc = _broken(lambda d: _lane(d, "unl")["moved"].append(
        {"moved_on": "2026-11-12", "which": "earliest_live", "was": "2026-11-12", "why": "w", "ruling": "r"}))
    k = len(_lane(_real(), "unl")["moved"]) + 1                         # the appended line, after the real file's own
    assert any(e.startswith(f"lane 'unl' moved {k}: missing now") for e in rm.validate(doc))


def test_the_real_taxonomy_writes_every_due_on_key():
    """#494 (addendum 61 item 5): every milestone of the tracked taxonomy carries the key."""
    tax = json.loads(rm.TAXONOMY_PATH.read_text(encoding="utf-8"))
    assert all("due_on" in m for m in tax["milestones"])


# --- the base check (addendum 60 item 3; addendum 61 item 4), #490 ---

def _base_head(edit):
    base = _real()
    head = copy.deepcopy(base)
    edit(head)
    return base, head


def _mv(which, was, now, **kw):
    return {"moved_on": "2026-10-20", "which": which, "was": was, "now": now, "why": "the ruling's why",
            "ruling": "addendum 62 item 1", **kw}


def test_an_unchanged_file_passes():
    base, head = _base_head(lambda d: None)
    assert rm.check_moves(base, head) == []


def test_a_due_moved_with_no_moved_line_fails_naming_the_lane_and_the_date():
    base, head = _base_head(lambda d: _lane(d, "cups")["steps"][0].__setitem__("due", "2026-10-13"))
    what = _lane(base, "cups")["steps"][0]["what"]
    old = _lane(base, "cups")["steps"][0]["due"]
    assert rm.check_moves(base, head) == [
        f"lane 'cups' step 1: due {old} -> 2026-10-13 has no moved line on the head "
        f"(which {what!r}, was {old!r}, now '2026-10-13')"]


def test_a_due_moved_with_its_moved_line_passes():
    def edit(d):
        st = _lane(d, "cups")["steps"][0]
        _lane(d, "cups")["moved"].append(_mv(st["what"], st["due"], "2026-10-13"))
        st["due"] = "2026-10-13"
    base, head = _base_head(edit)
    assert rm.validate(head) == [] and rm.check_moves(base, head) == []


@pytest.mark.parametrize("bad", ["which", "was", "now"])
def test_a_moved_line_that_does_not_match_the_move_fails(bad):
    def edit(d):
        st = _lane(d, "cups")["steps"][0]
        line = _mv(st["what"], st["due"], "2026-10-13")
        line[bad] = {"which": st["what"] + " ", "was": "2026-10-01", "now": "2026-10-12"}[bad]
        _lane(d, "cups")["moved"].append(line)
        st["due"] = "2026-10-13"
    base, head = _base_head(edit)
    errs = rm.check_moves(base, head)
    assert len(errs) == 1 and errs[0].startswith("lane 'cups' step 1: due "), errs


def test_an_earliest_live_moved_needs_its_line_and_passes_with_it():
    lane = _lane(_real(), "unl")
    # one day after the file's own date, so the move stays after the last step's due (addendum 426 item 3(e))
    later = (date.fromisoformat(lane["earliest_live"]) + timedelta(days=1)).isoformat()
    base, head = _base_head(lambda d: _lane(d, "unl").__setitem__("earliest_live", later))
    assert rm.check_moves(base, head) == [
        f"lane 'unl': earliest_live {lane['earliest_live']} -> {later} has no moved line on the head "
        f"(which 'earliest_live', was {lane['earliest_live']!r}, now \"{later}\")"]

    def edit(d):
        ln = _lane(d, "unl")
        ln["moved"].append(_mv("earliest_live", ln["earliest_live"], later))
        ln["earliest_live"] = later
    base, head = _base_head(edit)
    assert rm.validate(head) == [] and rm.check_moves(base, head) == []


def test_an_earliest_live_cleared_needs_its_line_with_now_null():
    """Addendum 61 item 4: "An earliest_live cleared needs its moved line, with now null." """
    was = _lane(_real(), "unl")["earliest_live"]
    base, head = _base_head(lambda d: _lane(d, "unl").__setitem__("earliest_live", None))
    assert rm.check_moves(base, head) == [
        f"lane 'unl': earliest_live {was} -> null (cleared) has no moved line on the head "
        f"(which 'earliest_live', was {was!r}, now null)"]

    def edit(d):
        ln = _lane(d, "unl")
        ln["moved"].append(_mv("earliest_live", ln["earliest_live"], None))
        ln["earliest_live"] = None
    base, head = _base_head(edit)
    assert rm.validate(head) == [] and rm.check_moves(base, head) == []


def test_a_first_earliest_live_set_needs_no_moved_line():
    """"Setting a first earliest_live is not a move and needs no moved line." """
    assert _lane(_real(), "leagues")["earliest_live"] is None
    base, head = _base_head(lambda d: _lane(d, "leagues").__setitem__("earliest_live", "2027-03-01"))
    assert rm.check_moves(base, head) == []


def test_a_lane_or_a_step_only_one_side_holds_needs_nothing():
    def edit(d):
        d["lanes"].append({**copy.deepcopy(_lane(d, "cups")), "lane": "new-lane"})
        d["lanes"] = [ln for ln in d["lanes"] if ln["lane"] != "pd"]
        # a step the base does not hold, word for word (lane ncaa's last step since addendum 302 item 3 removed the
        # two on-PASS steps: the run step, its fifth)
        _lane(d, "ncaa")["steps"][4]["what"] += " (renamed)"
        _lane(d, "ncaa")["steps"][4]["due"] = "2026-12-31"
    base, head = _base_head(edit)
    assert rm.check_moves(base, head) == []


def test_several_moves_each_named():
    # lane pd, not nhl: nhl's earliest_live is null since addendum 375 item 3(a), and a date set where the base had
    # none needs no moved line
    def edit(d):
        _lane(d, "cups")["steps"][0]["due"] = "2026-10-13"
        _lane(d, "pd")["earliest_live"] = "2027-02-01"
    base, head = _base_head(edit)
    errs = rm.check_moves(base, head)
    assert [e.split(":")[0] for e in errs] == ["lane 'pd'", "lane 'cups' step 1"]     # in the file's order


def test_no_base_file_or_a_base_of_another_shape_needs_nothing():
    head = _real()
    assert rm.check_moves(None, head) == [] and rm.check_moves({"lanes": "x"}, head) == []


# --- the CI step: the working tree against a base commit, by git ---

@pytest.fixture(autouse=True)
def _plain_git(monkeypatch):
    """The test repositories never read the machine's git config (signing, hooks, templates)."""
    import os
    monkeypatch.setenv("GIT_CONFIG_GLOBAL", os.devnull)
    monkeypatch.setenv("GIT_CONFIG_SYSTEM", os.devnull)
    monkeypatch.setenv("GIT_CONFIG_NOSYSTEM", "1")


def _g(root):
    return ["git", "-C", str(root), "-c", "user.name=t", "-c", "user.email=t@t", "-c", "commit.gpgsign=false",
            "-c", "tag.gpgsign=false", "-c", "core.hooksPath=/dev/null"]


def _repo(tmp_path, base_doc):
    import subprocess
    root = tmp_path / "repo"
    (root / "docs").mkdir(parents=True)
    g = _g(root)
    subprocess.run(["git", "init", "-q", "-b", "main", str(root)], check=True)
    if base_doc is not None:
        (root / "docs" / "roadmap.json").write_text(base_doc if isinstance(base_doc, str) else json.dumps(base_doc))
    (root / "README").write_text("x")
    subprocess.run(g + ["add", "-A"], check=True)
    subprocess.run(g + ["commit", "-q", "-m", "base"], check=True)
    subprocess.run(g + ["tag", "base"], check=True)
    return root


def _head(root, doc):
    (root / "docs" / "roadmap.json").write_text(json.dumps(doc))


def _check(root, ref="base"):
    out = []
    return rm.check_base(ref, root, echo=out.append), out


def _point(root, ref="base"):
    import subprocess
    sha = subprocess.run(["git", "-C", str(root), "rev-parse", ref], capture_output=True, text=True).stdout.strip()
    return f"{ref} (merge-base {sha[:7]})"


def test_the_ci_step_passes_an_unchanged_file(tmp_path):
    root = _repo(tmp_path, _real())
    rc, out = _check(root)
    assert rc == 0 and out == [f"✓ ROADMAP: docs/roadmap.json is unchanged against {_point(root)}"]


def test_the_ci_step_fails_a_move_without_its_line_and_never_rewrites_the_file(tmp_path):
    root = _repo(tmp_path, _real())
    head = _real()
    _lane(head, "cups")["steps"][0]["due"] = "2026-10-13"
    _head(root, head)
    before = (root / "docs" / "roadmap.json").read_bytes()
    rc, out = _check(root)
    assert rc == 1 and out[0].startswith("✗ ROADMAP: lane 'cups' step 1: due ") and "2026-10-13" in out[0]
    assert (root / "docs" / "roadmap.json").read_bytes() == before


def test_the_ci_step_passes_a_move_with_its_line(tmp_path):
    root = _repo(tmp_path, _real())
    head = _real()
    st = _lane(head, "cups")["steps"][0]
    _lane(head, "cups")["moved"].append(_mv(st["what"], st["due"], "2026-10-13"))
    st["due"] = "2026-10-13"
    _head(root, head)
    rc, out = _check(root)
    assert rc == 0 and out == [f"✓ ROADMAP: every date docs/roadmap.json moves against {_point(root)} has its moved line, "
                               "and every moved line the base holds is kept"]


def test_the_ci_step_on_a_base_with_no_roadmap_compares_nothing(tmp_path):
    root = _repo(tmp_path, None)
    _head(root, _real())
    rc, out = _check(root)
    assert rc == 0 and out == [f"✓ ROADMAP: docs/roadmap.json is not on the base {_point(root)}: nothing to compare"]


def test_the_ci_step_fails_a_head_that_does_not_validate(tmp_path):
    root = _repo(tmp_path, _real())
    head = _real()
    _lane(head, "ncaa")["steps"][3]["what"] = _lane(head, "ncaa")["steps"][1]["what"]
    _head(root, head)
    rc, out = _check(root)
    assert rc == 1 and out[0].startswith("✗ ROADMAP: the head's docs/roadmap.json does not validate: lane 'ncaa' step 4")


def test_the_ci_step_refuses_a_base_it_cannot_read(tmp_path):
    root = _repo(tmp_path, "{not json")
    _head(root, _real())
    rc, out = _check(root)
    assert rc == 2 and "cannot be read as JSON" in out[0]
    rc, out = _check(root, ref="no-such-ref")
    assert rc == 2 and out[0] == "✗ ROADMAP: the base 'no-such-ref' is not a commit here: nothing can be compared"


def test_ledger_py_runs_the_check_with_its_base(monkeypatch):
    import importlib.util
    spec = importlib.util.spec_from_file_location("ledger_cli", rm.ROOT / "scripts" / "ledger.py")
    ledger = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(ledger)
    seen = []
    monkeypatch.setattr(rm, "check_base", lambda base, root: seen.append((base, root)) or 0)
    assert ledger.main(["check-roadmap", "--base", "origin/release-1"]) == 0     # not the fallback
    assert seen == [("origin/release-1", rm.ROOT)]
    assert ledger.main(["check-roadmap", "--base"]) == 2                          # a --base with no ref is refused
    assert ledger.main(["check-roadmap", "--base", "--pr"]) == 2
    assert seen == [("origin/release-1", rm.ROOT)]


def test_the_ci_job_that_reads_the_base_runs_the_check_beside_check_fragments():
    ci = (rm.ROOT / ".github" / "workflows" / "ci.yml").read_text(encoding="utf-8")
    job = ci.split("\n  fragments:\n", 1)[1]
    assert "fetch-depth: 0" in job
    i, j = job.index("ledger.py check-fragments --base"), job.index("ledger.py check-roadmap --base")
    assert i < j and 'check-roadmap --base "origin/${{ github.base_ref }}"' in job


# --- the review of the first build (each fails on it) ---

def test_a_line_already_on_the_base_is_never_the_line_of_a_new_move():
    """A second failed run is written again: a clear the base already recorded does not cover this clear."""
    def prior(d):
        ln = _lane(d, "unl")
        ln["moved"].append(_mv("earliest_live", ln["earliest_live"], None, why="run 1 failed"))
    base = _broken(prior)                          # earliest_live was set again after run 1 (a set needs no line)
    assert rm.validate(base) == []
    head = copy.deepcopy(base)
    _lane(head, "unl")["earliest_live"] = None
    errs = rm.check_moves(base, head)
    assert len(errs) == 1 and errs[0].startswith("lane 'unl': earliest_live ") and "null (cleared)" in errs[0]
    _lane(head, "unl")["moved"].append(_mv("earliest_live", _lane(base, "unl")["earliest_live"], None,
                                           moved_on="2026-12-01", why="run 2 failed"))
    assert rm.validate(head) == [] and rm.check_moves(base, head) == []


def test_a_step_moved_back_needs_its_own_line_each_time():
    def prior(d):
        st = _lane(d, "cups")["steps"][0]
        _lane(d, "cups")["moved"] += [_mv(st["what"], st["due"], "2026-10-13"), _mv(st["what"], "2026-10-13", st["due"])]
    base = _broken(prior)
    head = copy.deepcopy(base)
    _lane(head, "cups")["steps"][0]["due"] = "2026-10-13"
    assert len(rm.check_moves(base, head)) == 1
    st = _lane(head, "cups")["steps"][0]
    _lane(head, "cups")["moved"].append(_mv(st["what"], _lane(base, "cups")["steps"][0]["due"], "2026-10-13",
                                            moved_on="2026-10-21"))
    assert rm.check_moves(base, head) == []


def test_a_due_the_base_never_had_needs_no_moved_line():
    """"A date set where the base had none needs no moved line." (a base step with no real due)"""
    base = _real()
    _lane(base, "cups")["steps"][0]["due"] = None
    head = _real()
    assert rm.check_moves(base, head) == []


def test_the_ci_step_reads_the_base_where_the_head_branched(tmp_path):
    """A date the base moved after the branch point is never charged to a pull request that left the file alone."""
    import subprocess
    root = _repo(tmp_path, _real())
    g = _g(root)
    subprocess.run(g + ["checkout", "-q", "-b", "pr"], check=True)
    (root / "README").write_text("the pull request's own change")
    subprocess.run(g + ["commit", "-q", "-am", "pr"], check=True)
    subprocess.run(g + ["checkout", "-q", "main"], check=True)
    moved = _real()
    st = _lane(moved, "cups")["steps"][0]
    _lane(moved, "cups")["moved"].append(_mv(st["what"], st["due"], "2026-10-13"))
    st["due"] = "2026-10-13"
    _head(root, moved)
    subprocess.run(g + ["commit", "-q", "-am", "main moves a date"], check=True)
    subprocess.run(g + ["checkout", "-q", "pr"], check=True)
    rc, out = _check(root, ref="main")
    assert rc == 0 and out[0].startswith("✓ ROADMAP: docs/roadmap.json is unchanged against main (merge-base "), out


def test_a_file_that_is_not_utf8_is_refused_by_name(tmp_path):
    root = _repo(tmp_path, _real())
    (root / "docs" / "roadmap.json").write_bytes(b'{"lanes": ["\xff"]}')
    rc, out = _check(root)
    assert rc == 1 and out[0].startswith("✗ ROADMAP: the head's docs/roadmap.json is not UTF-8")
    root2 = _repo(tmp_path / "b", '{"lanes": []}')
    import subprocess
    (root2 / "docs" / "roadmap.json").write_bytes(b'{"lanes": ["\xff"]}')
    subprocess.run(_g(root2) + ["commit", "-q", "-am", "a base that is not UTF-8"], check=True)
    subprocess.run(_g(root2) + ["tag", "-f", "base2"], check=True, capture_output=True)
    _head(root2, _real())
    rc, out = _check(root2, ref="base2")
    assert rc == 2 and "is not UTF-8" in out[0], out



def test_one_moved_line_records_one_move():
    """Codex on #503: a step whose what is the word earliest_live, moved from the same date to the same date as the
    lane's earliest_live, needs two lines; one line covers one move."""
    def edit(d):
        ln = _lane(d, "unl")
        ln["steps"][-1]["what"] = "earliest_live"
    base = _broken(edit)
    assert rm.validate(base) == []
    ln = _lane(base, "unl")
    old = ln["earliest_live"]
    ln["steps"][-1]["due"] = old                       # both dates read the same day on the base
    assert rm.validate(base) == []
    head = copy.deepcopy(base)
    hl = _lane(head, "unl")
    # the new date lies after every step of the real lane, so the dues still run forward (addendum 480 item 3(c)
    # appended steps due in 2027 before the last one)
    new = (date.fromisoformat(old) + timedelta(days=30)).isoformat()
    hl["earliest_live"] = new
    hl["steps"][-1]["due"] = new
    hl["moved"].append(_mv("earliest_live", old, new))
    assert rm.validate(head) == []
    errs = rm.check_moves(base, head)
    assert len(errs) == 1 and errs[0].startswith("lane 'unl' step "), errs
    hl["moved"].append(_mv("earliest_live", old, new, why="the step's own line"))
    assert rm.check_moves(base, head) == []



# --- addendum 62 item 3 (#504): the base's moved lines stay on the head, word for word, in order ---

def _with_lines(lane_id, lines):
    """The real file with the lane's moved lines exactly `lines` (the lane is a vehicle: its own real lines, such as
    nhl's of 2026-10-31, are set aside so the numbering these tests name is the synthetic lines' own)."""
    def edit(d):
        _lane(d, lane_id)["moved"] = [dict(x) for x in lines]
    return _broken(edit)


def _efl_step_a(d):
    """cups' EFL Step A, found by its words (addendum 678 item 5 appended a step after it)."""
    return next(st for st in _lane(d, "cups")["steps"] if st["what"].startswith("Step A, EFL: "))


def test_a_base_line_rewritten_to_cover_a_later_move_fails_and_names_the_line():
    """The base moved cups' EFL Step A to 2026-12-01; the head moves it on to 2026-12-08 and rewrites that line to cover
    the new move instead of appending one. The date check is satisfied; the record is not. (EFL Step A was cups' last
    step until addendum 678 item 5 appended one after it; the test reads it by its words, not its place.)"""
    def prior(d):
        st = _efl_step_a(d)
        _lane(d, "cups")["moved"].append(_mv(st["what"], st["due"], "2026-12-01"))
        st["due"] = "2026-12-01"
    base = _broken(prior)
    assert rm.validate(base) == []
    head = copy.deepcopy(base)
    st, line = _efl_step_a(head), _lane(head, "cups")["moved"][-1]
    line.update(was="2026-12-01", now="2026-12-08", moved_on="2026-10-21")
    st["due"] = "2026-12-08"
    errs = rm.check_moves(base, head)
    old, n = _lane(base, "cups")["moved"][-1], len(_lane(base, "cups")["moved"])
    assert any(e == (f"lane 'cups' moved {n}: the base's line (moved_on {old['moved_on']!r}, which {old['which']!r}, "
                     f"was '{_efl_step_a(_real())['due']}', now \"2026-12-01\") is changed or "
                     "removed on the head (every moved line the base holds stays, word for word)") for e in errs), errs


def test_a_base_line_removed_with_no_date_changed_fails():
    base = _with_lines("nhl", [_mv("earliest_live", "2027-01-15", "2027-01-22")])
    head = copy.deepcopy(base)
    _lane(head, "nhl")["moved"] = []
    errs = rm.check_moves(base, head)
    assert len(errs) == 1 and errs[0].startswith("lane 'nhl' moved 1: the base's line (moved_on '2026-10-20', "
                                                 "which 'earliest_live', was '2027-01-15', now \"2027-01-22\")")
    assert errs[0].endswith("is changed or removed on the head (every moved line the base holds stays, word for word)")


def test_a_line_appended_passes():
    base = _with_lines("nhl", [_mv("earliest_live", "2027-01-15", "2027-01-22")])
    head = copy.deepcopy(base)
    _lane(head, "nhl")["moved"].append(_mv("a note", "2026-10-01", "2026-10-02"))
    assert rm.check_moves(base, head) == []


def test_the_base_order_kept_and_the_heads_lines_after_it_passes():
    first, second = _mv("earliest_live", "2027-01-15", "2027-01-18"), _mv("earliest_live", "2027-01-18", "2027-01-22")
    base = _with_lines("nhl", [first, second])
    head = copy.deepcopy(base)
    st = _lane(head, "nhl")["steps"][0]
    _lane(head, "nhl")["moved"].append(_mv(st["what"], st["due"], "2026-10-29"))
    st["due"] = "2026-10-29"                         # a day later, still before the lane's next step (no step goes back)
    assert rm.validate(head) == [] and rm.check_moves(base, head) == []


def test_the_base_lines_out_of_order_fail_naming_each():
    first, second = _mv("earliest_live", "2027-01-15", "2027-01-18"), _mv("earliest_live", "2027-01-18", "2027-01-22")
    base = _with_lines("nhl", [first, second])
    head = copy.deepcopy(base)
    _lane(head, "nhl")["moved"].reverse()
    errs = rm.check_moves(base, head)
    assert [e.split(":")[0] for e in errs] == ["lane 'nhl' moved 1", "lane 'nhl' moved 2"]
    assert all("is on the head out of the base's order (the head only appends)" in e for e in errs)


def test_a_line_inserted_before_the_bases_lines_fails():
    base = _with_lines("nhl", [_mv("earliest_live", "2027-01-15", "2027-01-22")])
    head = copy.deepcopy(base)
    _lane(head, "nhl")["moved"].insert(0, _mv("a note", "2026-10-01", "2026-10-02"))
    errs = rm.check_moves(base, head)
    assert len(errs) == 1 and "out of the base's order" in errs[0]


def test_a_lane_only_one_side_holds_needs_nothing_from_the_kept_lines_rule():
    base = _with_lines("nhl", [_mv("earliest_live", "2027-01-15", "2027-01-22")])
    head = copy.deepcopy(base)
    head["lanes"] = [ln for ln in head["lanes"] if ln["lane"] != "nhl"]         # the lane is gone: the ruling carries it
    assert rm.check_moves(base, head) == []


def test_the_ci_step_fails_a_rewritten_base_line(tmp_path):
    base = _with_lines("nhl", [_mv("earliest_live", "2027-01-15", "2027-01-22")])
    root = _repo(tmp_path, base)
    head = copy.deepcopy(base)
    _lane(head, "nhl")["moved"][0]["why"] = "a different reason"
    _head(root, head)
    rc, out = _check(root)
    assert rc == 1 and out[0].startswith("✗ ROADMAP: lane 'nhl' moved 1: the base's line ")
    assert "addendum 62 item 3" in out[-1]


def test_the_real_roadmap_records_the_quarterback_probe_done():
    """Addendum 62 item 4: lane nfl-qb, its first step, done on 2026-10-13, receipt "PR #489 merged at 7e6e88c".
    Addendum 157 item 10: the operator's run is done on 2026-10-23, its receipt the Summary lines on #427. No date
    moves; the print reads the lane's next step as the architect's ruling, due 2026-11-02. Addendum 209 marks that step done
    and appends the 11-13 and 11-16 steps. Addendum 415 item 4 marks the 11-16 step done and appends the 2026-12-15 and
    2027-02-16 steps."""
    lane = _lane(_real(), "nfl-qb")
    assert lane["steps"][0]["done"] == {"date": "2026-10-13", "receipt": "PR #489 merged at 7e6e88c"}
    assert lane["steps"][1]["done"]["date"] == "2026-10-23" and "#427" in lane["steps"][1]["done"]["receipt"]
    # ARCHITECT 2026-11-02 08:30 ET, addendum 209 item 4: the 11-02 step done with the written no ("addendum 209");
    # two steps appended, 11-13 (operator, the sourcing decision) and 11-16 (architect); no date moves.
    assert lane["steps"][2]["done"] == {"date": "2026-11-02", "receipt": "addendum 209"}
    # ARCHITECT 2026-11-16 12:55 ET, addendum 415 item 4: the 11-16 step done ("addendum 415"); two steps appended,
    # 2026-12-15 (code, the quarterback agreement receipt) and 2027-02-16 (architect, the ruling on it); no date moves.
    # ARCHITECT 2026-12-15 07:12 ET, addendum 718 item 4(a): the receipt's due moves 2026-12-15 to 2026-12-17, one line.
    assert [st["due"] for st in lane["steps"]] == ["2026-10-21", "2026-10-23", "2026-11-02", "2026-11-13",
                                                  "2026-11-16", "2026-12-17", "2027-02-16"]
    assert [(m["which"], m["was"], m["now"]) for m in lane["moved"]] == [
        (lane["steps"][5]["what"], "2026-12-15", "2026-12-17")]
    assert [st["owner"] for st in lane["steps"][3:]] == ["operator", "architect", "code", "architect"]
    # ARCHITECT 2026-11-13 16:40 ET, addendum 375 item 3(b): "lane nfl-qb: the 11-13 sourcing step done on item 1(vi);
    # the 11-16 step stands."
    assert lane["steps"][3]["done"]["date"] == "2026-11-13" and "addendum 375 item 1(vi)" in lane["steps"][3]["done"]["receipt"]
    assert lane["steps"][4]["done"] == {"date": "2026-11-16", "receipt": "addendum 415"}
    assert lane["steps"][5]["what"].startswith("the quarterback agreement receipt, read-only, on the availability record:")
    assert lane["steps"][5]["what"].endswith("It prints counts and judges nothing; no threshold exists and none is to "
                                             "be suggested")
    assert lane["steps"][6]["what"] == ("my ruling on that receipt: the quarterback term written into the 2027 "
                                        "candidate's declaration as a named input with its as-of rule, or a written no")
    # ARCHITECT 2026-12-17 10:34 ET, addendum 728 item 4(d): the 12-17 step done on (b), the agreement receipt's console
    # (its receipt's start, key parts and end pinned in test_the_real_roadmap_marks_the_two_thursday_steps_done); the
    # ruling of 2027-02-16 is still to do.
    assert lane["steps"][5]["done"]["date"] == "2026-12-17"
    assert lane["steps"][6]["done"] is None
    assert lane["earliest_live"] is None and lane["state"] == "to declare"
    # The next step is the architect's ruling on that receipt, 2027-02-16 (728 item 4(c): "as the roadmap has it").
    nx = rm.next_step(lane)
    assert nx[0] == 7 and nx[1]["owner"] == "architect" and nx[1]["due"] == "2027-02-16"
    lines, _ = rm.report(date(2026, 11, 16))
    assert f"  next: {lane['steps'][6]['what']} · architect · due 2027-02-16 · in 92 days" in lines


def test_a_done_milestone_prints_done_and_is_never_overdue(tmp_path, monkeypatch):
    """ARCHITECT 2026-10-22, addendum 154 item 3: "mark the milestone done on 2026-10-20 with that reference. A done
    flag only; no date moves." The due_on stays as written; the line says done, and the overdue count leaves it out."""
    monkeypatch.setattr(rm, "TAXONOMY_PATH", _write(tmp_path, {"milestones": [
        {"title": "M1", "due_on": "2026-10-20", "description": "",
         "done": {"date": "2026-10-20", "receipt": "addendum 146 item 1"}},
        {"title": "M2", "due_on": "2026-10-20", "description": "", "done": None}]}, "t.json"))
    lines, _ = rm.report(date(2026, 10, 22))
    assert "  M1 · 2026-10-20 · done 2026-10-20" in lines and "  M2 · 2026-10-20 · OVERDUE 2 days" in lines
    plain, _ = rm.report(date(2026, 10, 22), taxonomy_path=_write(tmp_path, {"milestones": [
        {"title": "M2", "due_on": "2026-10-20", "description": ""}]}, "t2.json"))
    assert int(lines[-1].split()[-1]) == int(plain[-1].split()[-1])      # M1 adds nothing to the count; M2 adds 1


def test_the_executable_edge_milestone_is_done_on_2026_10_20_and_its_date_did_not_move():
    """Addendum 154 item 3 on the tracked taxonomy: done 2026-10-20, with the addendum 146 reference; due_on unchanged."""
    ms = {m["title"]: m for m in json.loads(rm.TAXONOMY_PATH.read_text(encoding="utf-8"))["milestones"]}
    m = ms["Executable-edge ruling (2 wks of ladders)"]
    assert m["due_on"] == "2026-10-20" and m["done"]["date"] == "2026-10-20" and "addendum 146" in m["done"]["receipt"]
    assert all("done" not in x for t, x in ms.items()
               if t not in ("Executable-edge ruling (2 wks of ladders)", "Cutover ~Oct 8"))


def test_the_cutover_milestone_is_done_on_2026_10_26_and_its_date_did_not_move():
    """ARCHITECT 2026-10-26, addendum 168 item 5: "the Cutover milestone in ledger/taxonomy.json DONE 2026-10-26 with
    this receipt". The title (the milestone's key) and due_on 2026-10-30 are unchanged; the receipt names item 1."""
    ms = {m["title"]: m for m in json.loads(rm.TAXONOMY_PATH.read_text(encoding="utf-8"))["milestones"]}
    m = ms["Cutover ~Oct 8"]
    assert m["due_on"] == "2026-10-30" and m["done"]["date"] == "2026-10-26"
    assert "addendum 168 item 1" in m["done"]["receipt"] and "13:45:11Z" in m["done"]["receipt"]


def test_the_real_roadmap_closes_lane_nhl_on_the_ceiling_verdict():
    """Addendum 491 item 11: the 11-24 step DONE by 491; appended, the probe's PR head (code) 2026-11-30 and the run
    and its verdict (architect) 2026-12-03; no earliest_live. Addendum 495 item 2: the 11-30 step done by #1107's merge.
    Addendum 496 item 5: the run and its verdict done 2026-11-24, FALSE; the state as the file's rules name a lane whose
    route is closed ("A lane a ruling ends stays in the file, its state closed, with the ruling"). No date moves."""
    lane = _lane(_real(), "nhl")
    assert lane["earliest_live"] is None
    tail = lane["steps"][-5:-2]        # addendum 639 item 3 appends two steps after these three
    assert [st["due"] for st in tail] == ["2026-11-24", "2026-11-30", "2026-12-03"]
    assert [st["owner"] for st in tail] == ["architect", "code", "architect"]
    assert all(st["done"]["date"] == "2026-11-24" for st in tail)
    assert "addendum 491" in tail[0]["done"]["receipt"] and "#1107" in tail[1]["done"]["receipt"]
    assert "addendum 496" in tail[2]["done"]["receipt"] and "0.6912" in tail[2]["done"]["receipt"]
    assert lane["live_needs"].startswith("CLOSED 2026-11-24 (ARCHITECT 2026-11-24 09:48 ET, addendum 496)")
    # the bar's text after the closing is the base's, untouched (addendum 375 item 3(a): "The bar's text in live_needs is
    # not touched"): it opens "PASS at the frozen bar" and keeps the 600-game rule
    bar = lane["live_needs"].split("unchanged and not touched here: ", 1)[1]
    assert bar.startswith("PASS at the frozen bar on 600 or more regular-season games of 2026-27")
    assert "its number is read from the 600-game cohort at the run, never before" in bar
    assert len(lane["moved"]) == 3     # no date of lane nhl moved for 491 to 496


def test_the_real_roadmap_reopens_lane_nhl_to_declare_with_two_steps():
    """ARCHITECT 2026-12-03 11:23 ET, addendum 639 item 3: "lane nhl's state goes from "closed" to "to declare"; two
    steps appended, owner code due 2027-04-27 and owner architect due 2027-05-11, in item 2(a)'s and 2(b)'s words;
    earliest_live stays null; its live_needs gains item 1's quote and item 2(c)." Addendum 640 item 3: "lane nhl's two
    appended steps carry these dates, 2027-01-05 and 2027-01-19, not 639's. They were never on the roadmap, so no moved
    line is owed"."""
    lane = _lane(_real(), "nhl")
    assert lane["state"] == "to declare" and lane["earliest_live"] is None
    new = lane["steps"][-2:]
    assert [(st["owner"], st["due"], st["done"]) for st in new] == [("code", "2027-01-05", None),
                                                                   ("architect", "2027-01-19", None)]
    assert "ONE DESIGN PROPOSAL, DEV 4, on #105" in new[0]["what"] and "addendum 640 item 2(a)" in new[0]["what"]
    assert new[1]["what"].startswith("the ruling on that proposal: the builds dated and a declaration's draft")
    assert rm.next_step(lane) == (len(lane["steps"]) - 1, new[0])
    assert "Let's keep moving forward, even if it means we have to do more during the off season" in lane["live_needs"]
    assert "NOT GRANTED BY THIS: a build, a fit, a figure, a fetch, a declaration." in lane["live_needs"]
    assert len(lane["moved"]) == 3     # 640 item 3: no moved line is owed


def test_the_real_roadmap_moves_the_nba_probe_step_to_the_host_sitting():
    """Addendum 492 item 4: lane availability-record, the NBA injury-report probe's date moves 2026-11-24 to
    2026-11-25, its moved line in the ruled words; the owner corrected to the architect (the file's rules name no
    rule for an owner; the open half is the architect's block on the host)."""
    lane = _lane(_real(), "availability-record")
    st = [s for s in lane["steps"] if s["what"].startswith("the NBA injury-report probe")]
    assert len(st) == 1 and st[0]["due"] == "2026-11-25" and st[0]["owner"] == "architect"
    mv = lane["moved"][0]          # the lane's first line; 718 item 4(b) appends a second, for the direct-document probe
    assert len(lane["moved"]) == 2
    assert (mv["moved_on"], mv["which"], mv["was"], mv["now"]) == ("2026-11-24", st[0]["what"], "2026-11-24", "2026-11-25")
    assert mv["why"] == ("the report phase is the architect's block on the host (368 item 4); the host sitting is "
                         "Wednesday 2026-11-25 (addendum 492 item 4)")
    assert mv["ruling"].startswith("ARCHITECT 2026-11-24 08:31 ET, addendum 492 item 4, verbatim: \"4. THE NBA INJURY")


def test_the_real_roadmap_marks_the_nba_probe_step_done_and_orders_no_nba_feed():
    """ARCHITECT 2026-11-25 10:26 ET, addendum 531 item 2(d): "THE ROADMAP STEP OF 2026-11-25 IS DONE TODAY, on that
    console ... No feed PR follows. DEV 1: the done-mark with the outcome in the step's own words, and the lane's next
    line saying no NBA feed is ordered." The step is done on its own date, its due and its moved line unchanged.
    ARCHITECT 2026-11-25 13:42 ET, addendum 537 item 3 Q1: "LANE availability-record IS LIVE, NOT CLOSED. ... Build what
    the validator needs for live and invent no date". The state reads live, earliest_live stays null (the validator needs
    no date for live), and live_needs opens with 537 item 3 Q1 whole, then the line it asks for, ending "no NBA feed is
    ordered (531 item 2)", then 531 item 2(d) in part and 2(e) whole, verbatim. No date moves.
    ARCHITECT 2026-11-25 17:59 ET, addendum 553 item 4: the lane's line "no longer says that no NBA feed is ordered and
    nothing more; it says a probe of one document is ordered and no feed (553 item 2(f))", and one step is appended
    (pinned in the test after this one), so the lane's next step was that step.
    ARCHITECT 2026-12-17 10:34 ET, addendum 728 item 4(d): that step is done on 3(b) and the lane's line says "that the
    NBA's documents are closed by access for this season and no NBA feed is ordered"; every NBA step is done. The lane's
    next step is another source's, the soccer injuries feed (addendum 762 item 3(j))."""
    lane = _lane(_real(), "availability-record")
    (st,) = [s for s in lane["steps"] if s["what"].startswith("the NBA injury-report probe")]
    assert st["due"] == "2026-11-25" and st["done"]["date"] == "2026-11-25"
    r = st["done"]["receipt"]
    assert r.startswith("DONE on the architect's block's consoles on #839 (the step's own words: ")
    assert "addendum 531 item 2(a) to (d), verbatim in part" in r and "The answer was HTTP 403." in r
    assert "THE INDEX IS CLOSED BY ACCESS" in r and "No feed PR follows." in r
    assert [s for s in lane["steps"] if "NBA" in s["what"] and s["done"] is None] == []      # 728 item 3(b): the probe too
    assert lane["state"] == "live" and lane["earliest_live"] is None
    ln = lane["live_needs"]
    assert ln.startswith("ARCHITECT 2026-11-25 13:42 ET, addendum 537 item 3 Q1, verbatim: \"Q1. LANE "
                         "availability-record IS LIVE, NOT CLOSED. The record runs every day on the host with two feeds, "
                         "the depth charts and the NHL game pages; a lane whose product is running is not closed. Its "
                         "line says so and then \"no NBA feed is ordered (531 item 2)\". A third feed is a new step by "
                         "addendum. Build what the validator needs for live and invent no date: if it needs one, it is "
                         "the day the first feed first ran on the host, read from the receipts.\" The lane is live: the "
                         "record runs every day on the host with two feeds, the depth charts and the NHL game pages. The "
                         "NBA's documents are closed by access for this season, as the index is, and no NBA feed is "
                         "ordered (addendum 728 item 3(b); 553 item 2(f)). Ruled "
                         "(ARCHITECT 2026-11-25 10:26 ET, addendum 531 item 2(d) in part, and 2(e) whole, verbatim): "
                         "\"No feed PR follows.\"")
    assert ln.count("no NBA feed is ordered (531 item 2)") == 1      # in 537's quote; 553, then 728, replaced the line
    assert "Until he decides, nothing is built and nothing is read." in ln
    # 537 Q1: no closed state line. 728 item 4(d): the NBA's documents are closed by access; the lane is not closed.
    assert "closed" not in ln.replace("NOT CLOSED", "").replace("is not closed", "").replace("closed by access", "")
    assert "waits on the architect" not in ln
    assert lane["live_needs"].endswith("the lane is done when its steps are done. No model goes live from it; the first "
                                       "host reads and the timers' enablement are the architect's blocks.")
    assert len(lane["moved"]) == 2          # 492 item 4's line, kept; 531 moves no date; 718 item 4(b) appends one
    assert rm.validate(_real()) == []


def test_the_real_roadmap_appends_the_nba_direct_document_probe_step_and_moves_no_date():
    """ARCHITECT 2026-11-25 17:59 ET, addendum 553 item 4, verbatim: "DEV 1: one step is added to lane
    availability-record on the roadmap, appended, no date moved: "the NBA injury report's direct-document probe on the
    host (553)", owner architect, due Tuesday 2026-12-15. The lane's line no longer says that no NBA feed is ordered and
    nothing more; it says a probe of one document is ordered and no feed (553 item 2(f)). CLAUDE.md's basketball line
    takes the same sentence. In your next records PR." The step was the lane's last until 762 item 3(j); every earlier step
    and the one moved line stand; 553 items 1 and 2(f) are quoted. ARCHITECT 2026-12-17 10:34 ET, addendum 728 item 4(d): the step is
    done on 3(b) and the lane's line takes 728's words in place of 553's (pinned whole in
    test_the_real_roadmap_marks_the_two_thursday_steps_done). Item 4(e): CLAUDE.md's basketball paragraph takes its
    own sentence in place of 553's, in DEV 1's next records PR; until that PR it carries 553's."""
    lane = _lane(_real(), "availability-record")
    st = lane["steps"][9]
    assert {k: st[k] for k in ("what", "owner", "due")} == {
        "what": "the NBA injury report's direct-document probe on the host (553)", "owner": "architect",
        "due": "2026-12-17"}                              # moved from 2026-12-15 by 718 item 4(b)
    assert st["done"]["date"] == "2026-12-17"            # done on 728 item 3(b)
    assert [s["what"] for s in lane["steps"]].count(st["what"]) == 1
    assert all(s["done"] is not None for s in lane["steps"][:9])
    assert len(lane["moved"]) == 2 and lane["moved"][0]["now"] == "2026-11-25"     # 492 item 4's line, then 718's
    assert lane["state"] == "live" and lane["earliest_live"] is None
    line = ("A probe of one NBA injury-report document is ordered, and no NBA feed (553 item 2(f)).")
    ln = lane["live_needs"]
    assert ln.count(line) == 0                           # 728 item 4(d) replaced it
    assert ("Ruled (ARCHITECT 2026-11-25 17:59 ET, addendum 553 items 1 and 2(f), verbatim in part): \"1. THE OPERATOR "
            "HAS DECIDED (17:58 ET today), in his words: \"go route 3 for now\".\" \"(f) THIS IS A PROBE OF ONE "
            "DOCUMENT, NOT A FEED. Whether a feed follows, and how it would know a document's name without the index, "
            "is ruled on the probe's console and not before.\"") in ln
    claude = (rm.ROOT / "CLAUDE.md").read_text(encoding="utf-8")
    basketball = " ".join(claude[claude.index("- **Basketball (NBA, NCAAMB, WNBA)**"):
                                 claude.index("- Season strings:")].split())     # as CLAUDE.md wraps it
    after_728 = ("The one-document probe ran once from the host on 2026-12-17 and got HTTP 403: the documents are closed "
                 "by access as the index is, for this season, and there is no third door (553 item 2(d); addendum 728 "
                 "item 3(b)).")                          # 728 item 4(e), DEV 1's next records PR
    assert (line in basketball) != (after_728 in basketball)     # one of the two, never both
    assert rm.validate(_real()) == []


def test_the_real_roadmap_moves_two_steps_to_the_thursday_host_sitting():
    """ARCHITECT 2026-12-15 07:12 ET, addendum 718 item 4, verbatim in part: "4. TWO STEPS DUE TODAY MOVE TO THU
    2026-12-17, by me and for one reason: Tuesday's operator hours go to the one read and its record, and Thursday needs
    one host sitting that serves all of this." and "(c) DEV 4: one roadmap PR, today, head by 17:00 ET, and nothing else
    in it. Each of the two steps' due goes from 2026-12-15 to 2026-12-17 with its moved line, quoting this item. Neither
    step is marked done by it." Lane nfl-qb's agreement receipt (item 4(a)) and lane availability-record's direct-document
    probe (item 4(b)): each due 2026-12-17, its text and owner unchanged, not done by it (both done since, on the
    consoles that addendum 728 item 4(d) names); each moved line names its step word for word, was 2026-12-15, now
    2026-12-17, and quotes item 4's head, its own sub-item and (c)."""
    doc = _real()
    head = ("\"4. TWO STEPS DUE TODAY MOVE TO THU 2026-12-17, by me and for one reason: Tuesday's operator hours go to "
            "the one read and its record, and Thursday needs one host sitting that serves all of this.")
    c = ("(c) DEV 4: one roadmap PR, today, head by 17:00 ET, and nothing else in it. Each of the two steps' due goes "
         "from 2026-12-15 to 2026-12-17 with its moved line, quoting this item. Neither step is marked done by it.\"")
    for lane_id, owner, sub in (
            ("nfl-qb", "code", "(a) LANE nfl-qb, THE AGREEMENT RECEIPT. DEV 4's line on #427 is read and accepted as "
                               "written (534 item 1: my two blocks, in order, on one day)."),
            ("availability-record", "architect", "(b) LANE availability-record, THE NBA's DIRECT-DOCUMENT PROBE on the "
                                                 "host (553): the same host sitting on Thursday.")):
        lane = _lane(doc, lane_id)
        (st,) = [s for s in lane["steps"] if s["due"] == "2026-12-17"]
        assert st["owner"] == owner and st["done"]["date"] == "2026-12-17"      # done by 728 item 4(d), not by 718
        mv = lane["moved"][-1]
        assert (mv["moved_on"], mv["which"], mv["was"], mv["now"]) == ("2026-12-15", st["what"], "2026-12-15",
                                                                      "2026-12-17")
        assert mv["ruling"].startswith("ARCHITECT 2026-12-15 07:12 ET, addendum 718 item 4 (MOVED LINE; two steps, "
                                       "two lines; neither step is marked done by it), verbatim: " + head)
        assert sub in mv["ruling"] and mv["ruling"].endswith(c)
        assert "718 item 4(" in mv["why"]
    assert _lane(doc, "nfl-qb")["steps"][5]["what"].startswith("the quarterback agreement receipt, read-only,")
    assert _lane(doc, "availability-record")["steps"][9]["what"] == ("the NBA injury report's direct-document probe "
                                                                      "on the host (553)")
    assert rm.validate(doc) == []


def test_the_real_roadmap_marks_the_two_thursday_steps_done():
    """ARCHITECT 2026-12-17 10:34 ET, addendum 728 item 4(d), verbatim: "(d) DEV 4: ONE ROADMAP PR with nothing else in
    it. Lane nfl-qb's step of 12-17 done on (b), this item quoted. Lane availability-record's step of 12-17 done on
    3(b), that item quoted, and the lane's line saying that the NBA's documents are closed by access for this season and
    no NBA feed is ordered. No date moves. A reviewable head by Mon 2026-12-21 12:00 ET." Lane nfl-qb's agreement receipt
    is done 2026-12-17 on 4(b)'s console, with item 4 quoted whole; the ruling on it (2027-02-16) is the lane's next
    step. Lane availability-record's direct-document probe is done 2026-12-17 on 3(b)'s console, with 3(b) quoted whole;
    every step up to it is done and the lane stays live. The lane's line says the documents are closed by access for this
    season and no NBA feed is ordered. No due, no moved line and no earliest_live changes."""
    doc = _real()
    qb = _lane(doc, "nfl-qb")
    st = qb["steps"][5]
    assert st["what"].startswith("the quarterback agreement receipt, read-only,") and st["due"] == "2026-12-17"
    assert st["done"]["date"] == "2026-12-17"
    r = st["done"]["receipt"]
    assert r.startswith("DONE on the agreement receipt's console: the operator's block on the 2026-12-17 copy of the "
                        "host's backup (addendum 728 item 4(b)). ARCHITECT 2026-12-17 10:34 ET, addendum 728 item 4, "
                        "verbatim: \"4. THE QUARTERBACK READS (lane nfl-qb; 534 item 1). (a) THE PAYLOADS, ")
    for part in ("(b) THE AGREEMENT RECEIPT, the operator's block on today's copy of the host's backup: exit 0;",
                 "T-24h: agree 128 · differ 11, the starter second on the chart in every one · no pair 5 · no row 0.",
                 "(c) THE STEP OF 2026-12-17 IS DONE on that console. The receipt judges nothing and neither do I "
                 "today: my ruling on it is the lane's next step, 2027-02-16, as the roadmap has it.",
                 "(d) DEV 4: ONE ROADMAP PR with nothing else in it."):
        assert r.count(part) == 1
    assert r.endswith("there is no third door (553 item 2(d); addendum 728 item 3(b)).\"\" The addendum is #1092 "
                      "comment 7811157006. Its due 2026-12-17 stays as written; no date moves.")
    assert qb["steps"][6]["done"] is None and rm.next_step(qb) == (7, qb["steps"][6])
    assert qb["steps"][6]["owner"] == "architect" and qb["steps"][6]["due"] == "2027-02-16"
    assert [(m["was"], m["now"]) for m in qb["moved"]] == [("2026-12-15", "2026-12-17")]      # 718's line only
    assert qb["state"] == "to declare" and qb["earliest_live"] is None

    av = _lane(doc, "availability-record")
    st = av["steps"][9]
    assert st["what"] == "the NBA injury report's direct-document probe on the host (553)" and st["due"] == "2026-12-17"
    assert st["done"]["date"] == "2026-12-17"
    r = st["done"]["receipt"]
    assert r.startswith("DONE on the architect's block's console from the host, 2026-12-17 14:15Z (addendum 728 item "
                        "3(b)). ARCHITECT 2026-12-17 10:34 ET, addendum 728 item 3(b), verbatim: \"(b) THE NBA's ONE "
                        "DOCUMENT (553). One request at 14:15Z, ")
    for part in ("The answer was HTTP 403. No document was read;",
                 "\"A REFUSAL THERE ENDS IT. If that host refuses our client, the documents are closed by access as the "
                 "index is, for this season, and there is no third door.\" No feed follows (553 item 2(f)).",
                 "The NBA stays market-only, with no candidate, no declaration and no date (533 item 2(a))."):
        assert r.count(part) == 1
    assert r.endswith("THE ROADMAP's STEP of 2026-12-17 on lane availability-record IS DONE TODAY on that console: a "
                      "date commits to the step, never to its outcome (59 item 5(c)).\" The addendum is #1092 comment "
                      "7811157006. Its due 2026-12-17 stays as written; no date moves.")
    assert all(s["done"] is not None for s in av["steps"][:10])
    assert av["state"] == "live" and av["earliest_live"] is None
    assert [(m["was"], m["now"]) for m in av["moved"]] == [("2026-11-24", "2026-11-25"), ("2026-12-15", "2026-12-17")]
    line = ("The NBA's documents are closed by access for this season, as the index is, and no NBA feed is ordered "
            "(addendum 728 item 3(b); 553 item 2(f)).")
    assert av["live_needs"].count(line) == 1
    assert "A probe of one NBA injury-report document is ordered" not in av["live_needs"]
    assert rm.validate(doc) == []


def test_the_real_roadmap_appends_lane_nfl_2027_to_declare_with_one_step():
    """ARCHITECT 2026-12-18 09:09 ET, addendum 731 item 1(l), in part, verbatim: "Before it, one roadmap PR with nothing
    else in it: a lane for the 2027 candidate, state to declare, its Issue #780 until its own exists, its one step my
    declaration at 2027-04-30, earliest_live null; a reviewable head by Tue 2027-01-05 12:00 ET." The lane is appended
    after mlb-successor; a later lane may append after it. Its one step is item 1(j)'s declaration, owner architect.
    Its live_needs quotes items 1(a), 1(d) and 1(k) verbatim, and its vs_close cites 1(j) and 1(g). The order names no
    competitions, so the lane carries none (RULED_COMPETITIONS)."""
    doc = _real()
    names = [x["lane"] for x in doc["lanes"]]
    assert names.count("nfl-2027") == 1 and names.index("nfl-2027") > names.index("mlb-successor")   # appended
    lane = _lane(doc, "nfl-2027")
    assert (lane["title"], lane["issue"], lane["registry_id"], lane["state"]) == (
        "NFL: the 2027 candidate, tested on the 2027 season as it accrues", 780, None, "to declare")
    assert "competitions" not in lane and lane["earliest_live"] is None and lane["moved"] == []
    (st,) = lane["steps"]
    assert (st["owner"], st["due"], st["done"]) == ("architect", "2027-04-30", None)
    assert st["what"] == ("my declaration of the 2027 candidate, by its own gate-class addendum, with the lane's own "
                          "Issue (addendum 731 item 1(j); 465 item 3 Q1); its inputs v1's read of 02-09, the "
                          "quarterback ruling of 02-16 and the capture's NFL read")
    assert rm.next_step(lane) == (1, st)
    ln = lane["live_needs"]
    assert ln.startswith("ARCHITECT 2026-12-18 09:09 ET, addendum 731 item 1(a), verbatim: \"Q2. THE 2027 CANDIDATE's "
                         "TEST SEASON IS THE 2027 SEASON AS IT ACCRUES: regular season and postseason, preseason out, "
                         "every game that kicks off after the declaration's stamp. It is not 2026.\" ")
    for part in ("Item 1(d), verbatim: \"THE COST, SAID PLAINLY: the NFL has no certified model before the end of the "
                 "2027 season (465 item 4(a)). It stays market-only through it; the pages, the shadows and the record "
                 "go on. No date is a reason to rule otherwise (59 item 5(c)).\"",
                 "Item 1(k), verbatim: \"THE FENCE OF 465 ITEM 4(a) STANDS UNTIL THAT DECLARATION: no session and not "
                 "I compute a figure of any candidate on a 2026 game before it says how the warm-up is fitted.\""):
        assert ln.count(part) == 1
    assert ln.endswith("before it says how the warm-up is fitted.\"")
    assert lane["vs_close"] == ("not read: no candidate is declared and nothing is priced (addendum 731 item 1(j): "
                                "the declaration is the architect's by 2027-04-30). The gate reads no close: its bar "
                                "is the baseline's, and the close printed beside the run and kept in the candidate's "
                                "forward record is named in the declaration (addendum 731 item 1(g); 415 item 2)")
    lines, _ = rm.report(date(2026, 12, 18))
    assert f"  next: {st['what']} · architect · due 2027-04-30 · in 133 days" in lines
    assert ("NFL: the 2027 candidate, tested on the 2027 season as it accrues · #780 · to declare · earliest live not "
            "set · vs close: not read:") in "\n".join(lines)
    assert rm.validate(doc) == []


def test_the_real_roadmap_marks_the_mlb_feasibility_read_done_on_its_comment():
    """ARCHITECT 2026-12-19 20:39 ET, addendum 734 item 4, in part, verbatim: "ONE ROADMAP PR with nothing else in it:
    that step done on 2026-12-14 on that comment, this item quoted. No date moves. A reviewable head by Mon 2026-12-21
    12:00 ET." Lane mlb-successor's feasibility read (owner code, due 2026-12-22) is done 2026-12-14 on DEV 4's comment
    on #1231, 7708344424, with item 4 quoted whole. The architect's ruling of 2027-01-05 is the lane's next step. No due,
    no moved line, no state and no earliest_live changes."""
    doc = _real()
    ln = _lane(doc, "mlb-successor")
    st = ln["steps"][0]
    assert st["what"].startswith("the feasibility read of addendum 632 item 3: a data inventory, a coverage assessment,")
    assert st["owner"] == "code" and st["due"] == "2026-12-22"
    assert st["done"]["date"] == "2026-12-14"
    r = st["done"]["receipt"]
    assert r == ("DONE on the feasibility read's comment on #1231, 7708344424 (2026-12-14T17:44:42Z), which holds the "
                 "four parts of 632 item 3(b) in its order (addendum 734 item 4). ARCHITECT 2026-12-19 20:39 ET, addendum "
                 "734 item 4, verbatim: \"4. DEV 4 — THE FEASIBILITY READ's STEP (lane mlb-successor, due 2026-12-22) IS "
                 "DONE ON 2026-12-14. Your comment on #1231 (7708344424) holds the four parts that 632 item 3(b) orders, "
                 "in its order: the data inventory, the coverage assessment, the permitted-source register and the "
                 "written architectural proposal. I have received it and have not yet read it for what it proposes: my "
                 "ruling on it stays Tue 2027-01-05, and the read grants nothing before it (632 item 3). ONE ROADMAP PR "
                 "with nothing else in it: that step done on 2026-12-14 on that comment, this item quoted. No date moves. "
                 "A reviewable head by Mon 2026-12-21 12:00 ET.\" The addendum is #1092 comment 7878405592. Its due "
                 "2026-12-22 stays as written; no date moves.")   # item 4 whole, its wraps joined
    assert ln["steps"][1]["done"] is None and rm.next_step(ln) == (2, ln["steps"][1])
    assert ln["steps"][1]["owner"] == "architect" and ln["steps"][1]["due"] == "2027-01-05"
    assert len(ln["steps"]) == 2 and ln["moved"] == []
    assert ln["state"] == "to declare" and ln["earliest_live"] is None and ln["competitions"] == ["MLB"]
    assert rm.validate(doc) == []
    lines, _ = rm.report(date(2026, 12, 20))
    assert ("  next: the architect's ruling on the feasibility read of #1231 (addendum 695 item 2) · architect · due "
            "2027-01-05 · in 16 days") in lines


def test_the_real_roadmap_marks_the_mlb_settings_read_done_on_749_item_2():
    """ARCHITECT 2026-12-23 08:06 ET, addendum 758 item 4, in part, verbatim: "DEV 4: one roadmap-only PR today. That
    step is done, its date 2026-12-22, its receipt 749 item 2. No date moves and no moved line is written." Lane
    mlb-retire's read of the MLB production row's configuration (owner architect, due 2026-12-23) is done 2026-12-22.
    The registry entry mlb-v2 (801 item 2(c)) and the Desk's MLB market-only rule (812 item 4) are done since; the lane's
    next step is PR TWO, due 2027-01-15."""
    doc = _real()
    ln = _lane(doc, "mlb-retire")
    st = ln["steps"][2]
    assert st["what"] == ("the read-only read of the MLB production row's configuration, on the laptop and on the newest "
                          "host copy (addendum 744 item 5(c))")
    assert st["owner"] == "architect" and st["due"] == "2026-12-23"
    assert st["done"] == {"date": "2026-12-22", "receipt": (
        "addendum 749 item 2 (ARCHITECT 2026-12-22 07:51 ET, #1092 comment 7951562668): the architect's block read the "
        "MLB production row's configuration \"on the laptop's file and on the host's copy of 2026-12-21 09:30Z, each "
        "opened read-only\", and found it \"ONE AND THE SAME ON BOTH MACHINES\" (item 2(a)). Done-marked by ARCHITECT "
        "2026-12-23 08:06 ET, addendum 758 item 4 (#1092 comment 7993688111), verbatim: \"4. THE MLB SETTINGS READ's "
        "STEP (lane mlb-retire, due today) was done on 2026-12-22 (749 item 2), and the roadmap still prints it open. "
        "DEV 4: one roadmap-only PR today. That step is done, its date 2026-12-22, its receipt 749 item 2. No date moves "
        "and no moved line is written. I read it when its CI is in.\"")}   # item 4 whole, its wraps joined
    # The registry entry mlb-v2 (due 2026-12-29) was done 2026-12-25 on #1333's merge (ARCHITECT 2026-12-25 08:10 ET,
    # addendum 801 item 2(c)), and the Desk's MLB market-only rule (due 2027-01-08) on #1332's merge the same day
    # (ARCHITECT 2026-12-25 21:45 ET, addendum 812 item 4); the lane's next step is now PR TWO, due 2027-01-15
    assert ln["steps"][3]["what"].startswith("the registry entry mlb-v2,") and ln["steps"][3]["due"] == "2026-12-29"
    assert ln["steps"][3]["done"]["date"] == "2026-12-25"
    assert ln["steps"][4]["what"].startswith("the Desk's MLB market-only rule,") and ln["steps"][4]["due"] == "2027-01-08"
    assert ln["steps"][4]["done"]["date"] == "2026-12-25"
    assert rm.next_step(ln) == (6, ln["steps"][5]) and ln["steps"][5]["done"] is None
    assert ln["steps"][5]["what"].startswith("PR TWO: the read-only surfaces of addendum 601 item 4(f),")
    assert ln["steps"][5]["due"] == "2027-01-15"
    assert len(ln["steps"]) == 13 and ln["moved"] == []
    assert ln["state"] == "declared" and ln["earliest_live"] is None and ln["competitions"] == ["MLB"]
    assert rm.validate(doc) == []
    lines, _ = rm.report(date(2026, 12, 23))
    mine = [x for x in lines if "the MLB production row's configuration" in x]
    nxt = [x for x in lines if x.startswith("  next: PR TWO: the read-only surfaces of addendum 601 item 4(f),")]
    assert mine == [] and len(nxt) == 1 and nxt[0].endswith(" · code · due 2027-01-15 · in 23 days")
    assert not any(x.startswith("  next: the Desk's MLB market-only rule,") for x in lines)


def test_the_real_roadmap_appends_the_soccer_injuries_feed_and_its_read():
    """ARCHITECT 2026-12-23 09:38 ET, addendum 762 item 3(j), in part, verbatim: "DEV 4: the lane's two steps go on the
    roadmap in one roadmap-only PR this week: the feed's PR (code, due 2027-01-15) and my read (architect, due
    2027-01-22)." The two steps are lane availability-record's last, appended after ten done ones. No done step, no moved
    line, no state and no earliest_live changes, and live_needs stands: the record runs with two feeds until this one runs."""
    doc = _real()
    lane = _lane(doc, "availability-record")
    assert len(lane["steps"]) >= 12 and all(s["done"] is not None for s in lane["steps"][:10])
    feed, read = lane["steps"][10:12]
    assert (feed["what"], feed["owner"], feed["due"]) == (
        "the soccer injuries feed into the availability record, one PR on #1052 (addendum 762 item 3)", "code",
        "2027-01-15")
    assert (read["what"], read["owner"], read["due"]) == (
        "the architect's read of the soccer injuries feed's PR, whole (addendum 762 item 3(j))", "architect", "2027-01-22")
    # Both were done 2026-12-25: the feed on #1357's merge, the read on addendum 803, item 1 quoted (ARCHITECT
    # 2026-12-25 08:46 ET, addendum 803 item 6; 806 item 1(b)). No date moved; the lane has no open step.
    assert feed["done"]["date"] == "2026-12-25" and read["done"]["date"] == "2026-12-25"
    assert len(lane["steps"]) == 12 and rm.next_step(lane) is None
    assert lane["state"] == "live" and lane["earliest_live"] is None and len(lane["moved"]) == 2
    assert lane["live_needs"].count("the record runs every day on the host with two feeds, the depth charts and the NHL "
                                    "game pages. ") == 1
    assert rm.validate(doc) == []
    lines, _ = rm.report(date(2026, 12, 23))
    assert not any(x.startswith(f"  next: {feed['what']}") or x.startswith(f"  next: {read['what']}") for x in lines)


def _quote(n, a, b):
    """Lines a to b (1-based) of the quoted item n (8031: 803 item 1) as the records PR quotes them: each line stripped, wraps joined by one space."""
    return " ".join(x.strip() for x in _ADDENDA[n].split("\n")[a - 1:b])


_ADDENDA = {
    801: ("(c) DEV 1 — lane mlb-retire's step, the registry entry mlb-v2, due 2026-12-29, is done four days early:\n"
          "    mark it in the roadmap's file with its receipt, #1333's merge, in tonight's records PR."),
    803: ("6. DEV 1 — THE ROADMAP's TWO STEPS of lane availability-record, in the records PR that records this addendum,\n"
          "   after #1357's merge: the feed's PR (code, due 2027-01-15) done on its merge, and my read (architect, due\n"
          "   2027-01-22) done on this addendum, item 1 quoted. No date moves."),
    806: ("   (b) DEV 1 — #1357 merged before tonight's records PR, so 803 item 6's two marks ride tonight's (804 item\n"
          '       2).'),
    812: ("4. DEV 1's Q1 OF 01:26Z: YES, MARK IT. Lane mlb-retire's step \"the Desk's MLB market-only rule, its own small\n"
          "   PR (addendum 744 item 2(d))\", due 2027-01-08, is done on #1332's merge: 55434171, at 12:07:03Z on\n"
          "   2026-12-25, head 53fc10ab, recorded by 801 item 2. Mark it in Saturday night's records PR with that receipt\n"
          "   and this item quoted. No date moves."),
    8031: ('1. DEV 4 — #1357 IS READ WHOLE AT 8918f97e. IT IS SOUND, AND IT IS WHAT 762 ITEM 3 ORDERED, point by point.\n'
           '   (a) THE LIST (3(a), 3(c)): one injury_status assertion for each entry the injuries table was given, the\n'
           '       fixture under entry_fixture_id and entry_fixture_date, and the raw answer kept with its sha256 by the\n'
           '       hook in the fetch.\n'
           "   (b) THE LIST AT AN INSTANT (3(b)): list_at reads the team's latest complete or empty observation through\n"
           '       history(), a failed read is passed over, and the test pins the entry that dropped: absent from the\n'
           '       list, still open under as_of.\n'
           '   (c) THE HOOK (3(g)): after the commit, never fatal, no provider call. Its one line prints counts and bytes\n'
           '       and no name.\n'
           "   (d) THE GUARD STEP (3(f)): one transaction, the guard's SQL before and after, the other seven compared and\n"
           "       named. soccer-v23 is untouched and still refuses (3(e)). The coverage is the Premier League's sync\n"
           '       alone (3(i)).\n'
           "   (e) YOUR SIX THINGS TO KNOW are heard: the first four as built; the fifth, v23's own texts, stay; the sixth\n"
           "       is 769 item 4. DEV 3's read of 12-23 is on the PR, as 3(j) asks: the sync behaves as before."),
}


def test_the_real_roadmap_takes_801_803_and_808_on_12_25():
    """The records PR of addenda 799 to 811 (2026-12-25): three done marks and one new step, no date moved and no moved
    line. ARCHITECT 2026-12-25 08:10 ET, addendum 801 item 2(c): lane mlb-retire's registry step done on #1333's merge.
    ARCHITECT 2026-12-25 08:46 ET, addendum 803 item 6 (riding this PR by 806 item 1(b)): lane availability-record's
    feed step done on #1357's merge and the architect's read done on 803, item 1 quoted. ARCHITECT 2026-12-25 10:17 ET,
    addendum 808 item 2(b), with 10:52 ET, addendum 809 item 1: "#1379's step goes on lane ncaa (#79) in tonight's
    records PR: a new step, owner code, due 2027-01-08, placed in due order, no moved line". That step is done since
    (842 item 2(d), its own test below)."""
    doc = _real()
    reg = _lane(doc, "mlb-retire")["steps"][3]
    assert reg["due"] == "2026-12-29" and reg["done"]["date"] == "2026-12-25"
    assert reg["done"]["receipt"].startswith("#1333, merged at 5073c62a 2026-12-25T12:07:33Z, head 2842c59e")
    assert reg["done"]["receipt"].endswith('verbatim: "' + _quote(801, 1, 2) + '"')
    feed, read = _lane(doc, "availability-record")["steps"][10:12]
    assert (feed["due"], read["due"]) == ("2027-01-15", "2027-01-22")
    assert feed["done"]["date"] == read["done"]["date"] == "2026-12-25"
    assert feed["done"]["receipt"].startswith("#1357, merged at 7d503fd7 2026-12-25T14:39:57Z, head 348b33ce")
    assert ('addendum 803 item 6, verbatim: "' + _quote(803, 1, 3) + '"') in feed["done"]["receipt"]
    assert feed["done"]["receipt"].endswith('addendum 806 item 1(b), verbatim: "' + _quote(806, 1, 2) + '"')
    assert read["done"]["receipt"] == ('addendum 803 item 1 (ARCHITECT 2026-12-25 08:46 ET), verbatim: "'
                                       + _quote(8031, 1, 14) + '" Done-marked by the same addendum\'s item 6 (on this '
                                       'addendum, item 1 quoted)')
    ncaa = _lane(doc, "ncaa")
    new = [s for s in ncaa["steps"] if "#1379" in s["what"]]
    assert [(s["what"], s["owner"], s["due"]) for s in new] == [(
        "merge-teams' copy mode, one PR (addendum 500 item 3(c), re-dated by 808 item 2(a)); #1379", "code", "2027-01-08")]
    dues = [s["due"] for s in ncaa["steps"]]
    assert dues == sorted(dues) and ncaa["steps"][-1]["due"] == "2027-02-01"
    assert ncaa["steps"].index(new[0]) == len(ncaa["steps"]) - 2
    assert len(ncaa["moved"]) == 1 and ncaa["state"] == "to declare" and ncaa["earliest_live"] is None
    assert rm.validate(doc) == []


def test_the_real_roadmap_takes_812_item_4_on_12_26():
    """The records PR of addenda 812 and 813 (2026-12-26): one done mark, no date moved and no moved line. ARCHITECT
    2026-12-25 21:45 ET, addendum 812 item 4: lane mlb-retire's step, the Desk's MLB market-only rule, due 2027-01-08,
    is done on #1332's merge (55434171, 2026-12-25T12:07:03Z, head 53fc10ab, recorded by 801 item 2), item 4 quoted."""
    doc = _real()
    ln = _lane(doc, "mlb-retire")
    desk = ln["steps"][4]
    assert desk["what"] == "the Desk's MLB market-only rule, its own small PR (addendum 744 item 2(d))"
    assert desk["owner"] == "code" and desk["due"] == "2027-01-08"
    assert desk["done"] == {"date": "2026-12-25", "receipt": (
        "#1332, merged at 55434171 2026-12-25T12:07:03Z, head 53fc10ab (the block of addendum 800 item 3, recorded by "
        "addendum 801 item 2); done-marked by ARCHITECT 2026-12-25 21:45 ET, addendum 812 item 4, verbatim: \""
        + _quote(812, 1, 4) + '"')}
    assert [s["done"] is not None for s in ln["steps"]] == [True] * 5 + [False] * 8
    assert [s["due"] for s in ln["steps"]] == sorted(s["due"] for s in ln["steps"])
    assert len(ln["steps"]) == 13 and ln["moved"] == [] and ln["state"] == "declared" and ln["earliest_live"] is None
    assert rm.validate(doc) == []


def test_the_real_roadmap_takes_842_item_2d_on_12_31():
    """One done mark, no date moved and no moved line. ARCHITECT 2026-12-31 09:26 ET, addendum 842 item 2(d): lane ncaa's
    step for #1379, merge-teams' copy mode, due 2027-01-08, is done on #1398's merge."""
    doc = _real()
    ln = _lane(doc, "ncaa")
    step = ln["steps"][5]
    assert step["what"].endswith("; #1379") and (step["owner"], step["due"]) == ("code", "2027-01-08")
    assert step["done"] == {"date": "2026-12-31", "receipt": (
        "#1398, merged at 24fe356e 2026-12-31T14:34:50Z, head e513314f (read whole and ruled merge-ready, addendum 842 "
        "item 2); done-marked by ARCHITECT 2026-12-31 09:26 ET, addendum 842 item 2(d), verbatim: \"(d) DEV 1: the "
        "roadmap's step on lane ncaa for #1379 is marked by a roadmap PR after the merge.\"")}
    assert rm.next_step(ln) == (7, ln["steps"][6]) and ln["steps"][6]["due"] == "2027-02-01"
    assert ln["state"] == "to declare" and ln["earliest_live"] is None and len(ln["moved"]) == 1
    assert rm.validate(doc) == []


def test_the_real_roadmap_moves_the_first_tennis_paper_record_to_january():
    """ARCHITECT 2026-12-28 08:08 ET, addendum 821 item 3(e), verbatim in part: "MOVED LINE, lane tennis-market-only,
    the step "the first PAPER record": its due goes from 2026-12-28 to 2027-01-11. [...] Its text and its owner are
    unchanged, and it is not marked done." Item 3(f): the moved line quotes (e) and (c). The line names the step word
    for word, was and now as ruled; the check against a base that holds the old date passes with the line and fails
    without it."""
    doc = _real()
    lane = _lane(doc, "tennis-market-only")
    st, mv = lane["steps"][2], lane["moved"][0]
    assert st["what"].startswith("the first PAPER record: the first KXATPMATCH / KXWTAMATCH event the chain captures ")
    assert (mv["moved_on"], mv["which"], mv["was"], mv["now"]) == ("2026-12-28", st["what"], "2026-12-28", "2027-01-11")
    assert mv["ruling"].startswith("ARCHITECT 2026-12-28 08:08 ET, addendum 821 item 3(e) (MOVED LINE; the step is not "
                                   "marked done by it), verbatim: \"(c) NOTHING IS LOST BY IT. This morning's laptop "
                                   "console reads no open market in KXATPMATCH and none in KXWTAMATCH.")
    assert (" [...] (e) MOVED LINE, lane tennis-market-only, the step \"the first PAPER record\": its due goes from "
            "2026-12-28 to 2027-01-11.") in mv["ruling"]
    assert mv["ruling"].endswith("Its text and its owner are unchanged, and it is not marked done.\"")
    assert "821 item 3(e)" in mv["why"]
    assert rm.validate(doc) == []
    base, bare = copy.deepcopy(doc), copy.deepcopy(doc)
    _lane(base, "tennis-market-only")["steps"][2].update(due="2026-12-28", done=None)
    _lane(base, "tennis-market-only")["moved"] = []
    _lane(bare, "tennis-market-only")["steps"][2].update(due="2027-01-11", done=None)
    _lane(bare, "tennis-market-only")["moved"] = []
    assert rm.check_moves(base, doc) == []
    assert len(rm.check_moves(base, bare)) == 1


def test_the_real_roadmap_marks_the_first_tennis_paper_record_done_on_842_item_5():
    """ARCHITECT 2026-12-31 09:26 ET, addendum 842 item 5, in part, verbatim: "Both halves of the roadmap's step are met
    on 2026-12-31. DEV 4 — mark it by a roadmap PR." The step keeps its text, its owner and its due 2027-01-11, and the
    lane keeps its one moved line. The lane's next step is Form A's ruling, due 2027-01-19."""
    doc = _real()
    ln = _lane(doc, "tennis-market-only")
    st = ln["steps"][2]
    assert st["what"] == ln["moved"][0]["which"] and (st["owner"], st["due"]) == ("operator", "2027-01-11")
    assert st["done"] == {"date": "2026-12-31", "receipt": (
        "both halves on 2026-12-31, on the host at v1.6.16: the chain's first run captured its first events at 12:20Z, "
        "15 matches, 1 ATP and 14 WTA (addendum 838 items 1(c) and 4, #1092 comment 8253872720), and the 24-hour page "
        "exported at 13:06:29Z is the first host page that carries a tennis row. Done-marked by ARCHITECT 2026-12-31 "
        "09:26 ET, addendum 842 item 5 (#1092 comment 8256648968), verbatim: \"5. TENNIS (838 item 4): THE FIRST HOST "
        "PAGE WITH A TENNIS ROW is the 24-hour page exported at 13:06:29Z today: 13 WTA rows, each with the venue's "
        "price and no call. The page of 14:06Z holds one ATP row beside them. Both halves of the roadmap's step are met "
        "on 2026-12-31. DEV 4 — mark it by a roadmap PR.\"")}   # item 5 whole, its wraps joined
    assert rm.next_step(ln) == (4, ln["steps"][3]) and ln["steps"][3]["done"] is None
    assert len(ln["steps"]) == 4 and len(ln["moved"]) == 1
    assert ln["state"] == "to declare" and ln["earliest_live"] is None and ln["competitions"] == ["ATP", "WTA"]
    assert rm.validate(doc) == []
    lines, _ = rm.report(date(2026, 12, 31))
    assert [x for x in lines if "the first PAPER record: the first KXATPMATCH" in x and x.startswith("  next:")] == []
    nxt = [x for x in lines if x.startswith("  next: Form A (#838,")]
    assert len(nxt) == 1 and nxt[0].endswith(" · architect · due 2027-01-19 · in 19 days")


def test_the_real_roadmap_appends_lane_record_tools_with_its_three_dated_steps():
    """ARCHITECT 2026-12-31 13:50 ET, addendum 864 item 2, in part, verbatim: "One Issue for the three, a lane; and
    three dated steps on the roadmap, by a roadmap PR, since a dated order needs both." The register, the index and the
    glossary, in the order ruled, each with the date of its head. The lane stands after nfl-2027, below the model lanes;
    a later lane may append after it. It names no competition and carries no earliest_live."""
    doc = _real()
    names = [x["lane"] for x in doc["lanes"]]
    assert names.count("record-tools") == 1 and names.index("record-tools") > names.index("nfl-2027")
    ln = _lane(doc, "record-tools")
    assert (ln["issue"], ln["registry_id"], ln["earliest_live"]) == (1445, None, None)
    assert "competitions" not in ln
    assert [(s["what"].split(",")[0], s["owner"], s["due"]) for s in ln["steps"]] == [
        ("the register of the standing rules", "code", "2027-01-11"),
        ("the index of the addenda", "code", "2027-01-15"),
        ("the glossary", "code", "2027-01-22")]
    for part in ("in this order, begun once v1.6.17 is deployed and its records are in.",
                 "They are read-only code under the stop rule.\"",
                 "ITS SEED IS MINE: by Mon 2027-01-04 I post what I hold as in force",
                 "NOT BUILT: a summary of each addendum written by hand."):
        assert ln["live_needs"].count(part) == 1, part
    assert ln["vs_close"].startswith("n/a: no model; the lane prices nothing")
    assert rm.validate(doc) == []
    if not any(s["done"] for s in ln["steps"]):          # the first step open: the lane's next line
        lines, _ = rm.report(date(2026, 12, 31))
        nxt = [x for x in lines if x.startswith("  next: the register of the standing rules, one PR:")]
        assert len(nxt) == 1 and nxt[0].endswith(" · code · due 2027-01-11 · in 11 days")


def test_the_real_roadmap_appends_lane_cockpit_host_word_with_its_one_dated_step():
    """ARCHITECT 2027-01-01 18:21 ET, addendum 876 item 2(b), in part, verbatim: "ONE SMALL PR OF ITS OWN, above the
    history page (59 item 5): a reviewable head by Mon 2027-01-04 12:00 ET" and "the step goes onto the roadmap with
    #1448, in your next roadmap PR." A cure of the Cockpit's page: no model, no competition named, no earliest_live.
    The lane stands after record-tools; a later lane may append after it."""
    doc = _real()
    names = [x["lane"] for x in doc["lanes"]]
    assert names.count("cockpit-host-word") == 1 and names.index("cockpit-host-word") > names.index("record-tools")
    ln = _lane(doc, "cockpit-host-word")
    assert (ln["issue"], ln["registry_id"], ln["earliest_live"]) == (1448, None, None)
    assert "competitions" not in ln
    step = ln["steps"][0]
    assert step["what"].startswith("the cure, one small PR of its own: ")
    assert (step["owner"], step["due"]) == ("code", "2027-01-04")
    for part in ("holds on the same two teams, home and away, at any start, within the files that are loaded.",
                 "a reviewable head by Mon 2027-01-04 12:00 ET, merged after the tag is cut.",
                 "the step goes onto the roadmap with #1448, in your next roadmap PR."):
        assert ln["live_needs"].count(part) == 1, part
    assert ln["vs_close"].startswith("n/a: no model; the lane prices nothing")
    assert rm.validate(doc) == []
    if not step["done"]:                                 # the step open: the lane's next line
        lines, _ = rm.report(date(2027, 1, 2))
        nxt = [x for x in lines if x.startswith("  next: the cure, one small PR of its own: ")]
        assert len(nxt) == 1 and nxt[0].endswith(" · code · due 2027-01-04 · in 2 days")
