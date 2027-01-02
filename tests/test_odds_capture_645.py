"""THE BACKUP SOURCE's CAPTURE (ARCHITECT 2026-12-03, addendum 645 item 3; the plan #1244 as ruled by addendum 654 item
2, Q1 to Q16; addendum 655 closes Q7): deploy/hosting/odds_capture.py and closing.py's capture_hook.

Groups, as the plan's test list reads: the closing is never cost; the gates (host only, the families, Q1, Q14's
SAME_TICK); the cap (CAP_DAY, CAP_CREDITS, the first request); pairing (both names either way round, the kickoff
window, two fits refused, a game outside the closing, the draw, an absent table); the key (none, not in the address,
the exact-value mask, the NAME on both lists); the console and the receipt (our own states only, Q13); the fence and
the carriers (645 item 3(g), Q16); the file (append-only, no lock refused).

Every table here is SYNTHETIC (Q11/Q12 reading B: no served name enters the repo): invented clubs, invented provider
ids. No network: the request is built and handed to a fake fetch.
"""
from __future__ import annotations

import ast
import json
import os
import sqlite3
import subprocess
import sys
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

from tests.test_closing_runs import (  # noqa: F401  (box is a fixture)
    HOSTING, NOW, ROOT, at, box, c, mc, receipts, runs)

import odds_capture as oc  # noqa: E402  (deploy/hosting is on sys.path: tests.test_closing_runs puts it there)
import sp_receipts  # noqa: E402

KEY = "zq7-scratch-odds-key-41xv"           # a scratch value: never a real key
ENV_KEY = "other-scratch-env-value-88m"      # a different value in the environment (Q15: ignored, still masked)
T0 = datetime(2026, 12, 5, 14, 25, tzinfo=timezone.utc)
KO = T0 + timedelta(minutes=35)
RUN_ID = "20261205T142500Z-closing-soccer"


# ============================================================================================ the child's box ==

def _ts(dt):
    return dt.strftime("%Y-%m-%d %H:%M:%S.000000")


SOCCER_TEAMS = {1: ("Ashford Rovers", "9001"), 2: ("Bramley Town", "9002"), 3: ("Cobham United", "9003"),
                4: ("Dunmore City", "9004"), 5: ("Elmstead FC", "9005"), 6: ("Farley Athletic", "9006")}
NFL_TEAMS = {11: ("Harbor Gulls", "51"), 12: ("Iron Bison", "52")}
# served names: invented, and deliberately not our stored names (pairing is by the table, never by our names)
SERVED = {"9001": "Ashford R.", "9002": "Bramley", "9003": "Cobham Utd", "9004": "Dunmore", "9005": "Elmstead",
          "9006": "Farley Ath", "51": "Harbor G.", "52": "Iron B."}


def make_capture_db(path: Path, games) -> None:
    """The schema's own names (src/db/schema.py): competitions.code, teams.external_ids (JSON text), matches.season,
    utc_date naive UTC text."""
    con = sqlite3.connect(path)
    con.executescript(
        "CREATE TABLE competitions(id INTEGER PRIMARY KEY, code TEXT);"
        "CREATE TABLE teams(id INTEGER PRIMARY KEY, name TEXT, external_ids JSON);"
        "CREATE TABLE matches(id INTEGER PRIMARY KEY, competition_id INT, season TEXT, utc_date DATETIME,"
        " status TEXT, home_team_id INT, away_team_id INT);"
        "INSERT INTO competitions VALUES (2, 'NFL'), (3, 'PL');")
    for tid, (name, pid) in SOCCER_TEAMS.items():
        con.execute("INSERT INTO teams VALUES (?, ?, ?)", (tid, name, json.dumps({"api_football": int(pid)})))
    for tid, (name, pid) in NFL_TEAMS.items():
        con.execute("INSERT INTO teams VALUES (?, ?, ?)", (tid, name, json.dumps({"api_american_football": int(pid)})))
    for mid, comp, season, ko, h, a in games:
        con.execute("INSERT INTO matches VALUES (?, ?, ?, ?, 'SCHEDULED', ?, ?)", (mid, comp, season, _ts(ko), h, a))
    con.commit()
    con.close()


GAMES = [(501, 3, "2026/27", KO, 1, 2), (502, 3, "2026/27", KO, 3, 4), (503, 3, "2026/27", KO + timedelta(minutes=5),
                                                                        5, 6),
         (601, 2, "2026", KO, 11, 12)]


def table(family="SOCCER", **over) -> dict:
    if family == "SOCCER":
        lines = [{"name": SERVED[pid], "key": "api_football", "id": pid} for _, pid in SOCCER_TEAMS.values()]
        doc = {"service": "the_odds_api", "competition": "PL", "season": "2026/27", "ruled": "synthetic, tests only",
               "lines": lines}
    else:
        lines = [{"name": SERVED[pid], "key": "api_american_football", "id": pid} for _, pid in NFL_TEAMS.values()]
        doc = {"service": "the_odds_api", "competition": "NFL", "season": "2026", "ruled": "synthetic, tests only",
               "lines": lines}
    doc.update(over)
    return doc


def event(eid, home_pid, away_pid, ko=KO, books=2, draw=True, extra=None):
    h, a = SERVED[home_pid], SERVED[away_pid]
    outs = [{"name": h, "price": 2.1}, {"name": a, "price": 3.4}] + ([{"name": "Draw", "price": 3.2}] if draw else [])
    ev = {"id": eid, "sport_key": "x", "commence_time": ko.strftime("%Y-%m-%dT%H:%M:%SZ"), "home_team": h,
          "away_team": a,
          "bookmakers": [{"key": f"bk{i}", "title": f"Book {i}", "last_update": "2026-12-05T14:20:00Z",
                          "markets": [{"key": "h2h", "last_update": "2026-12-05T14:19:00Z", "outcomes": outs}]}
                         for i in range(books)]}
    ev.update(extra or {})
    return ev


class Cap:
    """The child's sandbox: a scratch checkout (its .env holding the scratch key), the host's capture folder and
    tables folder, a scratch database, the closing file, the receipts log, role host, the lock held by a parent."""

    def __init__(self, tmp: Path, monkeypatch):
        self.tmp, self.mp = tmp, monkeypatch
        self.repo = tmp / "repo"
        (self.repo / "exports").mkdir(parents=True)
        (self.repo / ".env").write_text(f"ODDS_API_KEY={KEY}\n")
        monkeypatch.setattr(c, "REPO", self.repo)
        monkeypatch.setattr(c, "HOST_ENV", tmp / "no-host.env")
        monkeypatch.setattr(c, "_DOTENV_CACHE", None)
        for k in ("SP_ODDS_CAPTURE_FILE", "SP_ODDS_CAPTURE_TABLES", "ODDS_API_KEY", "SP_BACKUP_DIR"):
            monkeypatch.delenv(k, raising=False)
        monkeypatch.setenv("SP_EXPORTS_MIRROR_ROLE", "host")
        monkeypatch.setenv(c.HELD_ENV, f"{os.getpid() + 1}:{tmp / 'db.lock'}")    # a parent's pid: held by the caller
        monkeypatch.setenv("SP_RECEIPTS", str(tmp / "logs" / "receipts.jsonl"))
        monkeypatch.setenv("SP_BACKUP_DIR", str(tmp / "backups"))
        self.folder = tmp / "odds-capture"
        self.folder.mkdir()
        self.file = self.folder / "capture.jsonl"
        monkeypatch.setenv("SP_ODDS_CAPTURE_FILE", str(self.file))
        self.tables = tmp / "odds-tables"
        self.tables.mkdir()
        monkeypatch.setenv("SP_ODDS_CAPTURE_TABLES", str(self.tables))
        (self.tables / "PL.json").write_text(json.dumps(table("SOCCER")))
        (self.tables / "NFL.json").write_text(json.dumps(table("NFL")))
        db = tmp / "scratch" / "sports.db"
        db.parent.mkdir()
        make_capture_db(db, GAMES)
        monkeypatch.setenv("DATABASE_URL", f"sqlite:///{db}")
        self.db = db
        self.closing("SOCCER", RUN_ID, [501, 502, 503])
        self.asked: list = []
        self.answer = (200, {"x-requests-remaining": "480", "x-requests-used": "20", "x-requests-last": "2"},
                       [event("ev1", "9001", "9002"), event("ev2", "9004", "9003"),    # ev2: served the other way round
                        event("ev3", "9005", "9006"), event("evX", "9003", "9001", ko=KO + timedelta(days=7))], None)

        def fake_fetch(req):
            self.asked.append(req)
            st, hdr, body, err = self.answer
            return st, hdr, (json.dumps(body).encode() if body is not None and not isinstance(body, bytes)
                             else body), err
        monkeypatch.setattr(oc, "fetch", fake_fetch)

    def closing(self, fam, run_id, ids, name=None):
        name = name or f"closing_{fam}_2026-12-05T1500Z.json"
        (self.repo / "exports" / name).write_text(json.dumps(
            {"predictions": [], "closing": {"family": fam, "start": "2026-12-05T15:00:00Z", "run_id": run_id,
                                            "match_ids": ids, "called_off": []}}))
        self.rel = f"exports/{name}"
        return self.rel

    def run(self, fam="SOCCER", run_id=RUN_ID, now=T0):
        return oc.capture(fam, run_id, self.rel, now=now)

    def lines(self):
        return [json.loads(x) for x in self.file.read_text().splitlines()] if self.file.exists() else []

    def receipts(self):
        p = c.receipts_path()
        return [json.loads(x) for x in p.read_text().splitlines()] if p.exists() else []


@pytest.fixture
def cap(tmp_path, monkeypatch):
    return Cap(tmp_path, monkeypatch)


# ===================================================================================== the clean capture ==

def test_a_clean_capture_asks_once_pairs_both_ways_round_and_stores_the_q6_fields(cap):
    rec = cap.run()
    assert rec["code"] == "OK" and rec["asked"] is True and rec["exit"] == 0
    assert (rec["games"], rec["paired"], rec["unpaired"]) == (3, 3, 0)
    assert len(cap.asked) == 1
    kinds = [x["type"] for x in cap.lines()]
    assert kinds == ["ask", "answer", "game", "game", "game", "pairing"]
    ask, ans = cap.lines()[0], cap.lines()[1]
    assert (ask["family"], ask["run_id"], ask["closing_file"], ask["regions"], ask["markets"], ask["credits"]) == (
        "SOCCER", RUN_ID, cap.rel, "uk,eu", "h2h", "unknown")                        # Q3: the first request goes
    assert ans["status"] == 200 and ans["headers"]["x-requests-remaining"] == "480" and ans["served"] == 4
    games = {x["match_id"]: x for x in cap.lines() if x["type"] == "game"}
    g = games[502]                                                                 # served the other way round
    assert (g["event_id"], g["orientation"], g["run_id"], g["closing_file"]) == ("ev2", "swapped", RUN_ID, cap.rel)
    assert g["kickoff"] == KO.strftime("%Y-%m-%dT%H:%M:%SZ") and g["served_kickoff"] == g["kickoff"]
    assert g["asked_at"] == T0.strftime("%Y-%m-%dT%H:%M:%SZ")
    b = g["books"][0]
    assert (b["key"], b["last_update"], b["market_last_update"]) == ("bk0", "2026-12-05T14:20:00Z",
                                                                    "2026-12-05T14:19:00Z")
    sides = {p["name"]: p["side"] for p in b["prices"]}
    assert sides == {SERVED["9004"]: "away", SERVED["9003"]: "home", "Draw": "draw"}   # our side beside each (Q6)
    assert {p["name"]: p["side"] for p in games[501]["books"][0]["prices"]} == {
        SERVED["9001"]: "home", SERVED["9002"]: "away", "Draw": "draw"}
    pr = cap.lines()[-1]
    assert (pr["paired"], pr["unpaired"], pr["served_not_ours"], pr["ambiguous"]) == ([501, 502, 503], [], 1, 0)


def test_the_request_names_the_family_s_sport_regions_and_market_with_the_key_in_the_header_never_the_address(cap):
    cap.run()
    req = cap.asked[0]
    assert KEY not in req.full_url and "apiKey" not in req.full_url                 # 645 item 3(f), Q4
    assert req.get_header("X-api-key") == KEY and req.get_method() == "GET"
    assert req.full_url.startswith("https://api.the-odds-api.com/v4/sports/soccer_epl/odds/?")   # 700 item 1(c)
    assert "regions=uk%2Ceu" in req.full_url and "markets=h2h" in req.full_url
    nfl = oc.build_request("NFL", KEY)
    assert nfl.full_url.startswith("https://api.the-odds-api.com/v4/sports/americanfootball_nfl/odds/?")
    assert "/americanfootball_nfl/odds/?" in nfl.full_url and "regions=us&" in nfl.full_url and KEY not in nfl.full_url


def test_the_nfl_arm_pairs_with_no_draw_side(cap):
    cap.closing("NFL", "r-nfl", [601])
    cap.answer = (200, {"x-requests-remaining": "400"}, [event("n1", "52", "51", draw=False)], None)
    rec = cap.run("NFL", "r-nfl")
    assert (rec["code"], rec["paired"]) == ("OK", 1)
    g = [x for x in cap.lines() if x["type"] == "game"][0]
    assert {p["side"] for p in g["books"][0]["prices"]} == {"home", "away"} and g["orientation"] == "swapped"
    assert "regions=us&" in cap.asked[0].full_url


# ================================================================================================ pairing ==

def test_the_kickoff_window_is_two_hours_either_side(cap):
    cap.answer = (200, {}, [event("e1", "9001", "9002", ko=KO + timedelta(hours=2)),
                            event("e2", "9003", "9004", ko=KO - timedelta(hours=2, minutes=1))], None)
    rec = cap.run()
    pr = cap.lines()[-1]
    assert pr["paired"] == [501] and pr["unpaired"] == [502, 503] and rec["paired"] == 1


def test_two_served_games_fitting_one_of_ours_are_both_refused_never_a_guess(cap):
    cap.answer = (200, {}, [event("e1", "9001", "9002"), event("e2", "9002", "9001", ko=KO + timedelta(minutes=30))],
                  None)
    cap.run()
    pr = cap.lines()[-1]
    assert 501 in pr["unpaired"] and pr["ambiguous"] == 2
    assert not [x for x in cap.lines() if x["type"] == "game"]


def test_a_served_game_fitting_two_of_ours_is_refused(cap, tmp_path):
    con = sqlite3.connect(cap.db)
    con.execute("INSERT INTO matches VALUES (504, 3, '2026/27', ?, 'SCHEDULED', 1, 2)", (_ts(KO + timedelta(hours=1)),))
    con.commit()
    con.close()
    cap.closing("SOCCER", RUN_ID, [501, 504])
    cap.answer = (200, {}, [event("e1", "9001", "9002", ko=KO + timedelta(minutes=30))], None)
    cap.run()
    pr = cap.lines()[-1]
    assert pr["paired"] == [] and pr["ambiguous"] == 1


def test_one_name_alone_or_a_name_outside_the_table_never_pairs(cap):
    ev = event("e1", "9001", "9002")
    ev["away_team"] = "Nobody Wanderers"
    cap.answer = (200, {}, [ev], None)
    rec = cap.run()
    assert rec["paired"] == 0 and cap.lines()[-1]["served_not_ours"] == 1


def test_a_game_outside_the_closing_is_never_stored(cap):
    cap.closing("SOCCER", RUN_ID, [501])
    cap.run()
    assert [x["match_id"] for x in cap.lines() if x["type"] == "game"] == [501]


# ============================================================================================== the tables ==

def test_an_absent_table_refuses_no_table_and_asks_nothing(cap, monkeypatch):
    (cap.tables / "PL.json").unlink()
    rec = cap.run()
    assert (rec["code"], rec["asked"]) == ("NO_TABLE", False) and not cap.asked
    assert cap.lines()[-1]["type"] == "refusal" and cap.lines()[-1]["code"] == "NO_TABLE"
    monkeypatch.delenv("SP_ODDS_CAPTURE_TABLES")
    assert cap.run()["code"] == "NO_TABLE" and not cap.asked


@pytest.mark.parametrize("mutate", [
    lambda d: d.update(extra="x"),
    lambda d: d.pop("season"),
    lambda d: d.update(service="other"),
    lambda d: d["lines"].append({"name": d["lines"][0]["name"].upper(), "key": "api_football", "id": "77"}),
    lambda d: d["lines"].append({"name": "Zed", "key": "api_football", "id": d["lines"][0]["id"]}),
    lambda d: d["lines"].append({"name": "Zed", "key": "api_american_football", "id": "77"}),
    lambda d: d["lines"].append({"name": " Zed", "key": "api_football", "id": "77"}),
    lambda d: d["lines"].append({"name": "Zed", "key": "api_football", "id": 77}),
    lambda d: d["lines"].append({"name": "Zed", "key": "api_football", "id": "77", "note": "x"}),
    lambda d: d.update(lines=[]),
])
def test_the_strict_loader_refuses_a_table_out_of_shape(cap, mutate):
    d = table("SOCCER")
    mutate(d)
    (cap.tables / "PL.json").write_text(json.dumps(d))
    rec = cap.run()
    assert rec["code"] == "BAD_TABLE" and not cap.asked


def test_a_table_of_another_season_or_competition_is_refused(cap):
    (cap.tables / "PL.json").write_text(json.dumps(table("SOCCER", season="2027/28")))
    assert cap.run()["code"] == "BAD_TABLE" and not cap.asked
    (cap.tables / "PL.json").write_text(json.dumps(table("SOCCER", competition="PD")))
    assert cap.run()["code"] == "BAD_TABLE" and not cap.asked


def test_the_receipt_carries_each_table_file_s_sha256(cap):
    rec = cap.run()
    assert rec["tables"] == {"PL.json": c.sha256_file(cap.tables / "PL.json")}


# ================================================================================================= the cap ==

def _ask_lines(cap, n, day=T0):
    with open(cap.file, "a") as f:
        for i in range(n):
            f.write(json.dumps({"type": "ask", "ts": (day.replace(hour=0) + timedelta(minutes=i)).strftime(
                "%Y-%m-%dT%H:%M:%SZ")}) + "\n")


def test_cap_day_twelve_asks_in_the_utc_day_refuse_the_thirteenth(cap):
    _ask_lines(cap, 11)
    _ask_lines(cap, 5, day=T0 - timedelta(days=1))                     # yesterday's count nothing
    assert cap.run()["code"] == "OK" and len(cap.asked) == 1           # the twelfth goes
    rec = cap.run()
    assert (rec["code"], rec["asked"]) == ("CAP_DAY", False) and len(cap.asked) == 1
    assert cap.lines()[-1] == {**cap.lines()[-1], "type": "refusal", "code": "CAP_DAY"}


def test_cap_credits_under_fifty_at_the_last_answer_refuses(cap):
    with open(cap.file, "a") as f:
        f.write(json.dumps({"type": "answer", "headers": {"x-requests-remaining": "60"}}) + "\n")
        f.write(json.dumps({"type": "answer", "headers": {"x-requests-remaining": "49"}}) + "\n")
        f.write(json.dumps({"type": "answer", "headers": {}}) + "\n")          # no header: the one before counts
    rec = cap.run()
    assert (rec["code"], rec["asked"]) == ("CAP_CREDITS", False) and not cap.asked
    assert "49" not in json.dumps(rec)                                           # Q13: the credits stay in the file


def test_fifty_credits_go_and_the_ask_line_carries_them(cap):
    with open(cap.file, "a") as f:
        f.write(json.dumps({"type": "answer", "headers": {"x-requests-remaining": "50"}}) + "\n")
    assert cap.run()["code"] == "OK"
    assert [x for x in cap.lines() if x["type"] == "ask"][0]["credits"] == 50


# ============================================================================================== refusals ==

def test_not_host_no_lock_no_file_no_key_each_refuse_before_any_request(cap, monkeypatch):
    monkeypatch.setenv("SP_EXPORTS_MIRROR_ROLE", "laptop")
    assert cap.run()["code"] == "NOT_HOST"
    monkeypatch.setenv("SP_EXPORTS_MIRROR_ROLE", "host")
    monkeypatch.setenv(c.HELD_ENV, f"{os.getpid()}:x")                            # this process's own marker: not
    assert cap.run()["code"] == "NO_LOCK"                                         # held by a caller
    monkeypatch.delenv(c.HELD_ENV)
    assert cap.run()["code"] == "NO_LOCK"
    monkeypatch.setenv(c.HELD_ENV, "1:x")
    monkeypatch.delenv("SP_ODDS_CAPTURE_FILE")
    assert cap.run()["code"] == "NO_FILE"
    monkeypatch.setenv("SP_ODDS_CAPTURE_FILE", str(cap.file))
    (cap.repo / ".env").write_text("ODDS_API_KEY=\n")
    monkeypatch.setenv("ODDS_API_KEY", ENV_KEY)                                   # Q15: the environment is ignored
    monkeypatch.setattr(c, "_DOTENV_CACHE", None)
    assert cap.run()["code"] == "NO_KEY"
    assert not cap.asked and not cap.file.exists() or all(x["type"] == "refusal" for x in cap.lines())


@pytest.mark.parametrize("where", ["repo", "data", "exports", "backups", "dbdir", "receipts", "relative", "nofolder"])
def test_the_file_is_refused_where_645_forbids_it(cap, monkeypatch, where):
    p = {"repo": cap.repo / "capture.jsonl", "data": cap.repo / "data" / "capture.jsonl",
         "exports": cap.repo / "exports" / "capture.jsonl", "backups": cap.tmp / "backups" / "capture.jsonl",
         "dbdir": cap.db.parent / "capture.jsonl", "receipts": c.receipts_path(), "relative": Path("capture.jsonl"),
         "nofolder": cap.tmp / "absent" / "capture.jsonl"}[where]
    monkeypatch.setenv("SP_ODDS_CAPTURE_FILE", str(p))
    rec = cap.run()
    assert rec["code"] == "BAD_FILE" and not cap.asked


def test_a_closing_file_that_is_not_this_run_s_is_refused(cap):
    assert cap.run(run_id="another-run")["code"] == "BAD_CLOSING" and not cap.asked
    cap.closing("SOCCER", RUN_ID, [])
    assert cap.run()["code"] == "NO_GAMES" and not cap.asked


# ======================================================================================== the service fails ==

@pytest.mark.parametrize("answer,code", [
    ((401, {"x-requests-remaining": "0"}, None, "HTTP_ERROR"), "HTTP_ERROR"),
    ((None, {}, None, "TIMEOUT"), "TIMEOUT"),
    ((200, {}, b"<html>not json</html>", None), "BAD_ANSWER"),
    ((200, {}, {"message": "an object, not a list"}, None), "BAD_ANSWER"),
])
def test_a_failed_answer_is_receipted_by_code_and_its_status_stays_in_the_file(cap, answer, code):
    cap.answer = answer
    rec = cap.run()
    assert (rec["code"], rec["asked"], rec["exit"]) == (code, True, 0)
    assert [x["type"] for x in cap.lines()] == ["ask", "answer"]
    assert cap.lines()[1]["error"] == code and cap.lines()[1]["status"] == answer[0]
    assert "status" not in rec and "headers" not in rec


def test_the_real_fetch_reads_an_http_error_and_a_refused_connection_without_raising(monkeypatch):
    import urllib.error

    class Opener:
        def __init__(self, exc):
            self.exc = exc

        def open(self, req, timeout):
            assert timeout == oc.SOCKET_TIMEOUT_S
            raise self.exc
    monkeypatch.setattr(oc, "OPENER", Opener(urllib.error.URLError(ConnectionRefusedError("refused"))))
    assert oc.fetch(oc.build_request("NFL", KEY))[3] == "HTTP_ERROR"
    monkeypatch.setattr(oc, "OPENER", Opener(urllib.error.URLError(TimeoutError("timed out"))))
    assert oc.fetch(oc.build_request("NFL", KEY))[3] == "TIMEOUT"


# ============================================================================== the key, the mask, Q13 ==

def test_the_exact_key_value_is_masked_everywhere_with_another_value_in_the_environment(cap, monkeypatch, capsys):
    monkeypatch.setenv("ODDS_API_KEY", ENV_KEY)            # sp_common.redact would mask this one, not the .env's
    ev = event("ev1", "9001", "9002", extra={"id": f"echo-{KEY}"})
    cap.answer = (200, {"x-requests-remaining": f"{KEY}"}, [ev], None)
    rec = cap.run()
    oc.main(["--family", "SOCCER", "--run-id", RUN_ID, "--closing-file", cap.rel])
    out = capsys.readouterr()
    text = cap.file.read_text() + c.receipts_path().read_text() + out.out + out.err
    assert KEY not in text and "[REDACTED]" in cap.file.read_text()
    assert rec["code"] == "OK"


def test_the_receipt_holds_our_own_states_only(cap):
    rec = cap.run()
    assert set(rec) <= {"kind", "family", "run_id", "closing_file", "code", "asked", "exit", "games", "paired",
                        "unpaired", "tables", "seconds", "detail"}
    line = cap.receipts()[-1]
    blob = json.dumps(line)
    for served in list(SERVED.values()) + ["ev1", "bk0", "480", "x-requests"]:
        assert served not in blob


def test_the_name_is_on_both_redaction_lists():
    from src.availability import record
    assert "ODDS_API_KEY" in c.SECRET_ENV and "ODDS_API_KEY" in record._SECRET_ENV
    assert oc.KEY_NAME == "ODDS_API_KEY"


def test_main_exits_0_always_and_prints_one_line_of_our_own(cap, capsys, monkeypatch):
    monkeypatch.setenv("SP_EXPORTS_MIRROR_ROLE", "laptop")
    assert oc.main(["--family", "NFL", "--run-id", "x", "--closing-file", "exports/x.json"]) == 0
    out = capsys.readouterr().out.strip().splitlines()
    assert out == ["odds capture NFL: NOT_HOST · SP_EXPORTS_MIRROR_ROLE is not host"]


def test_an_unexpected_error_in_the_child_is_a_line_never_a_raise(cap, monkeypatch):
    monkeypatch.setattr(oc, "pair", lambda *a, **k: 1 / 0)
    rec = cap.run()
    assert (rec["code"], rec["detail"], rec["exit"]) == ("ERROR", "ZeroDivisionError", 0)


# ================================================================================================ the file ==

def test_the_file_is_append_only(cap):
    cap.file.write_text('{"type": "note", "kept": 1}\nnot json at all\n')
    before = cap.file.read_bytes()
    cap.run()
    cap.run()
    after = cap.file.read_bytes()
    assert after.startswith(before) and after.count(b'"type": "ask"') == 2


# ============================================================================== the closing's hook (box) ==

def _host(monkeypatch):
    monkeypatch.setenv("SP_EXPORTS_MIRROR_ROLE", "host")


def caps():
    return [r for r in receipts() if r.get("kind") == "odds_capture"]


def test_q14_a_tick_s_captures_run_after_its_last_due_closing_each_family_its_own(box, monkeypatch):
    """Q14 (654), the first form: no closing of the tick waits on a capture; each clean closing's capture runs after
    the tick's last due closing, with its own closing's run id and closing file."""
    _host(monkeypatch)
    order = []
    real_run = mc.run

    def spy_run(**k):
        order.append(("closing", k["family"]))
        return real_run(**k)
    monkeypatch.setattr(mc, "run", spy_run)
    monkeypatch.setattr(mc, "run_capture", lambda argv: order.append(("capture", argv[1])) or box.captures.append(
        argv) or 0)
    assert mc.watch(now=NOW, families=("NFL", "SOCCER")) == 0                     # the host's watch: NFL, SOCCER
    assert order == [("closing", "NFL"), ("closing", "SOCCER"), ("capture", "NFL"), ("capture", "SOCCER")]
    got = {r["family"]: r for r in runs()}
    assert all(r["exit"] == 0 for r in runs())
    for argv in box.captures:
        fam = argv[1]
        assert argv == ["--family", fam, "--run-id", got[fam]["run_id"], "--closing-file",
                        got[fam]["closing_file"]["file"]]


def test_q14_a_later_entry_that_is_refused_never_costs_the_earlier_closing_its_capture(box, monkeypatch):
    """The review's case: a later due start of a refused family (the host's SP_SKIP_FAMILIES=MLB) is only refused; the
    clean NFL closing before it is still captured."""
    _host(monkeypatch)
    monkeypatch.setenv("SP_SKIP_FAMILIES", "MLB")
    mc.watch(now=NOW + timedelta(minutes=10), families=("NFL", "MLB"))           # MLB's refusal: the tick exits 2
    seq = [(r["family"], r.get("start"), "refused" if r.get("refused") else r.get("exit")) for r in runs()]
    assert ("NFL", at(35), 0) in seq and [x for x in seq if x[0] == "MLB" and x[2] == "refused"]
    assert seq.index(("NFL", at(35), 0)) < max(i for i, x in enumerate(seq) if x[0] == "MLB")   # MLB due after it
    assert [a[1] for a in box.captures] == ["NFL"]
    assert [(x["family"], x["code"]) for x in caps()] == [("NFL", "CHILD_ERROR")]    # the box's fake writes no line


def test_q14_a_queued_capture_that_cannot_take_the_lock_is_one_no_lock_line_and_asks_nothing(box, monkeypatch):
    _host(monkeypatch)

    @__import__("contextlib").contextmanager
    def busy(timeout_s):
        assert timeout_s == mc.CAPTURE_LOCK_WAIT_S
        raise TimeoutError("held")
        yield
    tick = {"captures": [{"family": "NFL", "run_id": "r1", "closing_file": "exports/x.json"}]}
    monkeypatch.setattr(mc, "acquire_lock", busy)
    mc.run_tick_captures(tick)
    assert box.captures == [] and "captures" not in tick
    assert [(x["code"], x["asked"], x["exit"]) for x in caps()] == [("NO_LOCK", False, 0)]


def test_a_run_by_hand_has_no_tick_and_captures(box, monkeypatch):
    _host(monkeypatch)
    assert mc.run("NFL", start=at(35), now=NOW) == 0
    assert [a[1] for a in box.captures] == ["NFL"]


def test_the_laptop_and_mlb_never_capture_and_write_no_line(box, monkeypatch):
    assert mc.run("NFL", start=at(35), now=NOW) == 0                           # role laptop (the box's)
    _host(monkeypatch)
    assert mc.run("MLB", start=at(30), now=NOW) == 0
    assert box.captures == [] and caps() == []


@pytest.mark.parametrize("how,code", [("push", "PUSH_FAILED"), ("file", "CLOSING_FILE_FAILED"),
                                      ("raise", "CLOSING_FAILED")])
def test_q1_a_closing_whose_push_or_file_failed_or_that_failed_after_its_page_is_not_captured(box, monkeypatch, how,
                                                                                               code):
    _host(monkeypatch)
    if how == "push":           # 736 item 3: the push runs after the lock; the capture reads that it failed
        box.publish_rc = 1
    elif how == "file":
        monkeypatch.setattr(mc, "write_closing_file", lambda *a, **k: (_ for _ in ()).throw(OSError("disk")))
    else:                       # a raise after the page (exit 0 with failed: error): the snapshot's notice raises
        monkeypatch.setattr(mc, "mirror_queue", lambda label="closing": {"queued": None, "failed": "snapshot",
                                                                         "tail": ["no"]})

        def boom(*a, **k):
            raise RuntimeError("after the page")
        monkeypatch.setattr(mc, "notify_failure", boom)
    mc.run("NFL", start=at(35), now=NOW)
    assert box.captures == []
    assert [(r["family"], r["code"], r["asked"]) for r in caps()] == [("NFL", code, False)]
    if how == "push":
        assert [len(p["jobs"]) for p in box.publishes] == [1] and box.publishes[0]["lock_free"] is True


@pytest.mark.parametrize("child", ["raise", "timeout", "nonzero", "interrupt"])
def test_the_closing_is_never_cost_whatever_the_child_does(box, monkeypatch, child, capsys):
    _host(monkeypatch)

    def run_capture(argv):
        box.captures.append(argv)
        if child == "raise":
            raise OSError("cannot start")
        if child == "timeout":
            raise subprocess.TimeoutExpired(argv, mc.CAPTURE_TIMEOUT_S)
        if child == "interrupt":
            raise KeyboardInterrupt
        return 3
    monkeypatch.setattr(mc, "run_capture", run_capture)
    assert mc.run("NFL", start=at(35), now=NOW) == 0
    closing = runs()[-1]
    assert closing["exit"] == 0 and "seconds" in closing and not closing.get("failed")
    assert not any(k.startswith(("capture", "odds")) for k in closing)              # nothing on the closing's line
    line = caps()[-1]
    assert line["code"] == ("TIMEOUT" if child == "timeout" else "CHILD_ERROR") and line["exit"] == 0
    assert line["asked"] is None                     # the parent cannot tell whether the request went (Q16)
    if child == "timeout":
        assert (line["bound_s"], line["killed"]) == (mc.CAPTURE_TIMEOUT_S, True)
    if child == "nonzero":
        assert line["child_exit"] == 3


def test_the_child_s_own_line_is_the_record_and_the_parent_writes_none_beside_it(box, monkeypatch, capsys):
    _host(monkeypatch)

    def run_capture(argv):
        c.append_receipt({"kind": "odds_capture", "family": "NFL", "run_id": argv[3], "code": "NO_TABLE",
                          "asked": False, "exit": 0})
        return 0
    monkeypatch.setattr(mc, "run_capture", run_capture)
    assert mc.run("NFL", start=at(35), now=NOW) == 0
    assert [x["code"] for x in caps()] == ["NO_TABLE"]
    assert "· odds capture NFL: NO_TABLE" in capsys.readouterr().out


def test_run_capture_kills_the_child_s_group_at_the_bound(tmp_path, monkeypatch):
    script = tmp_path / "hang.py"
    marker = tmp_path / "grandchild.pid"
    script.write_text("import subprocess, sys, time\n"
                      f"p = subprocess.Popen([sys.executable, '-c', 'import time; time.sleep(60)'])\n"
                      f"open({str(marker)!r}, 'w').write(str(p.pid))\n"
                      "time.sleep(60)\n")
    monkeypatch.setattr(mc, "CAPTURE_SCRIPT", str(script))
    monkeypatch.setattr(mc, "CAPTURE_TIMEOUT_S", 2)
    monkeypatch.setattr(c, "REPO", tmp_path)
    t = time.time()
    with pytest.raises(subprocess.TimeoutExpired):
        mc.run_capture([])
    assert time.time() - t < 10
    pid = int(marker.read_text())
    for _ in range(50):
        try:
            os.kill(pid, 0)
        except ProcessLookupError:
            break
        time.sleep(0.1)
    else:
        pytest.fail("the capture's own child outlived the bound")


def test_run_capture_discards_the_child_s_console(tmp_path, monkeypatch, capfd):
    script = tmp_path / "loud.py"
    script.write_text("import sys\nprint('SERVED-TEXT-ON-STDOUT')\nprint('SERVED-TEXT-ON-STDERR', file=sys.stderr)\n"
                      "sys.exit(4)\n")
    monkeypatch.setattr(mc, "CAPTURE_SCRIPT", str(script))
    monkeypatch.setattr(c, "REPO", tmp_path)
    assert mc.run_capture([]) == 4
    out = capfd.readouterr()
    assert "SERVED-TEXT" not in out.out + out.err


# ===================================================================================== receipts and gates ==

def test_the_receipts_table_reads_the_line_and_it_never_fails():
    r = {"kind": "odds_capture", "family": "SOCCER", "code": "OK", "asked": True, "games": 3, "paired": 2, "exit": 0}
    assert sp_receipts.key_line(r) == "SOCCER odds capture OK asked; 2 of 3 paired"
    for code in ("TIMEOUT", "CHILD_ERROR", "CAP_DAY", "HTTP_ERROR", "NO_LOCK", "CLOSING_FAILED"):
        assert sp_receipts.failed({**r, "code": code}) is False                  # Q2 (i): exit 0 always
    assert sp_receipts.key_line({**r, "code": "TIMEOUT", "asked": None, "paired": None}) == \
        "SOCCER odds capture TIMEOUT asked unknown"
    assert sp_receipts.key_line({**r, "code": "NO_KEY", "asked": False, "paired": None}) == \
        "SOCCER odds capture NO_KEY not asked"


def test_the_role_setting_and_the_kind_are_closing_s_own():
    assert oc.ROLE_SETTING == mc.ROLE_SETTING and oc.KIND == mc.CAPTURE_KIND
    assert set(oc.FAMILY) == set(mc.CAPTURE_FAMILIES) <= set(mc.FAMILIES)
    assert mc.FAMILIES["SOCCER"]["comps"] == ("PL",) and mc.FAMILIES["NFL"]["comps"] == ("NFL",)


# ======================================================================================= the fence (645 (g)) ==

ROOTS = ["src/walters/desk_policy.py", "src/walters/desk_unit.py", "src/walters/export.py", "src/walters/window.py",
         "src/walters/graded_export.py", "src/walters/nfl_predict.py", "cli.py",
         "deploy/hosting/closing.py", "deploy/hosting/sp_window_page.py", "deploy/hosting/coverage_map.py",
         "deploy/hosting/bulletin.py", "deploy/hosting/exports_mirror.py", "deploy/hosting/pull_exports.py",
         "deploy/hosting/pull_backup.py", "deploy/hosting/sp_backup.py", "deploy/hosting/sp_migrate.py",
         "deploy/hosting/sp_receipts.py", "deploy/hosting/compare_exports.py",
         "deploy/hosting/cutover_readiness.py", "deploy/hosting/sp_cutover.py", "deploy/hosting/laptop_routine.py"] \
    + sorted(str(p.relative_to(ROOT)) for p in (ROOT / "src" / "web").rglob("*.py"))


def _resolve(name: str, here: Path) -> list[Path]:
    """A module name to its file(s) in this repo: dotted under the root, or a bare sibling of deploy/hosting (the
    pack's sys.path), else nothing (stdlib, a package)."""
    out = []
    parts = name.split(".")
    for i in range(len(parts), 0, -1):
        base = ROOT.joinpath(*parts[:i])
        for cand in (base.with_suffix(".py"), base / "__init__.py"):
            if cand.is_file():
                out.append(cand)
        if out:
            break
    if not out and len(parts) == 1:
        for d in (here.parent, HOSTING):
            if (d / f"{name}.py").is_file():
                out.append(d / f"{name}.py")
                break
    return out


def import_closure(roots: list[str]) -> set[Path]:
    seen: set[Path] = set()
    todo = [ROOT / r for r in roots]
    while todo:
        p = todo.pop()
        if p in seen or not p.is_file():
            continue
        seen.add(p)
        tree = ast.parse(p.read_text(encoding="utf-8"))
        for n in ast.walk(tree):
            names = []
            if isinstance(n, ast.Import):
                names = [a.name for a in n.names]
            elif isinstance(n, ast.ImportFrom):
                if n.level:
                    pkg = p.parent
                    for _ in range(n.level - 1):
                        pkg = pkg.parent
                    mod = ".".join(pkg.relative_to(ROOT).parts + ((n.module,) if n.module else ()))
                else:
                    mod = n.module or ""
                names = [mod] + [f"{mod}.{a.name}" for a in n.names]
            elif isinstance(n, ast.Call) and isinstance(n.func, (ast.Name, ast.Attribute)) and \
                    (getattr(n.func, "id", None) or getattr(n.func, "attr", None)) in ("import_module", "__import__") \
                    and n.args and isinstance(n.args[0], ast.Constant) and isinstance(n.args[0].value, str):
                names = [n.args[0].value]
            for nm in names:
                todo.extend(_resolve(nm, p))
    return seen


def test_the_fence_no_root_imports_the_capture():
    closure = import_closure(ROOTS)
    assert len(closure) > 60                                                    # the walk reaches the code
    assert HOSTING / "closing.py" in closure and ROOT / "src" / "walters" / "desk_policy.py" in closure
    assert HOSTING / "odds_capture.py" not in closure


def test_the_fence_no_module_but_the_capture_names_its_file_or_its_tables():
    named = []
    for p in [*(ROOT / "src").rglob("*.py"), *(ROOT / "deploy").rglob("*.py"), *(ROOT / "scripts").rglob("*"),
              *(ROOT / "tools").rglob("*"), ROOT / "cli.py"]:
        if not p.is_file():
            continue
        t = p.read_text(encoding="utf-8", errors="replace")
        if "SP_ODDS_CAPTURE_FILE" in t or "SP_ODDS_CAPTURE_TABLES" in t or "odds_capture_tables" in t:
            named.append(p.relative_to(ROOT).as_posix())
    assert named == ["deploy/hosting/odds_capture.py"]


def test_q16_closing_names_the_script_once_as_a_child_argv_never_an_import_or_an_open():
    src = (HOSTING / "closing.py").read_text()
    tree = ast.parse(src)
    imported = {a.name for n in ast.walk(tree) if isinstance(n, ast.Import) for a in n.names} | {
        n.module for n in ast.walk(tree) if isinstance(n, ast.ImportFrom)}
    assert "odds_capture" not in imported
    consts = [n.value for n in ast.walk(tree) if isinstance(n, ast.Constant) and isinstance(n.value, str)
              and "odds_capture" in n.value and not any(ch.isspace() for ch in n.value)]   # not prose
    assert consts == ["odds_capture.py", "odds_capture"]                          # CAPTURE_SCRIPT, CAPTURE_KIND
    assert src.count("CAPTURE_SCRIPT") == 2                                       # defined once, used once (argv)
    run_cap = [n for n in ast.walk(tree) if isinstance(n, ast.FunctionDef) and n.name == "run_capture"][0]
    assert "Popen" in ast.unparse(run_cap) and "open(" not in ast.unparse(run_cap).replace("Popen(", "")


def test_the_capture_imports_nothing_of_src_in_a_fresh_interpreter():
    code = ("import sys; sys.path.insert(0, %r); import odds_capture; "
            "bad = sorted(m for m in sys.modules if m == 'src' or m.startswith(('src.', 'closing', 'config')));"
            "print(bad)") % str(HOSTING)
    r = subprocess.run([sys.executable, "-I", "-c", code], capture_output=True, text=True, cwd=ROOT, timeout=60)
    assert r.returncode == 0, r.stderr
    assert r.stdout.strip() == "[]"


def test_host_env_example_names_both_settings_commented_and_no_value():
    ex = (HOSTING / "etc" / "host.env.example").read_text().splitlines()
    assert "# SP_ODDS_CAPTURE_FILE=" in ex and "# SP_ODDS_CAPTURE_TABLES=" in ex
    assert oc.FILE_SETTING == "SP_ODDS_CAPTURE_FILE" and oc.TABLES_SETTING == "SP_ODDS_CAPTURE_TABLES"


def test_no_table_ships_in_the_repo():
    """Q11/Q12 reading B: the tables live on the host; the repo holds the machinery alone. Every tracked JSON file is
    read: none is named as a table, and none carries a table's top level or the service's name."""
    files = subprocess.run(["git", "ls-files", "-z"], cwd=ROOT, capture_output=True, check=True).stdout.split(b"\0")
    tracked = [ROOT / f.decode() for f in files if f]
    assert len(tracked) > 500
    for p in tracked:
        assert p.name not in ("PL.json", "NFL.json"), p
        if p.suffix == ".json" and p.is_file():
            t = p.read_text(encoding="utf-8", errors="replace")
            assert oc.SERVICE not in t, p


def test_the_carriers_never_reach_the_file_its_location_guards_are_what_keep_them_off():
    """645 item 2 / plan (g): the carriers read the checkout's exports/ alone (pull_exports, the mirror), the database
    (sp_backup) and the migration pack (sp_migrate). The capture's file is refused anywhere under the checkout, so no
    carrier filter can meet it; their sources name neither setting."""
    for name in ("pull_exports.py", "exports_mirror.py", "sp_backup.py", "pull_backup.py", "sp_migrate.py"):
        t = (HOSTING / name).read_text()
        assert "SP_ODDS_CAPTURE" not in t and "odds_capture" not in t, name


# ============================================================================== the review's cases (round 1) ==

def test_a_torn_last_line_never_absorbs_the_next_ask_so_cap_day_still_counts_it(cap):
    _ask_lines(cap, 11)
    with open(cap.file, "ab") as f:
        f.write(b'{"type": "game", "books": [')                     # a child killed mid-line: no newline
    assert cap.run()["code"] == "OK"                                  # the twelfth goes, on a line of its own
    assert len([x for x in oc.file_lines(cap.file) if x.get("type") == "ask"]) == 12
    assert cap.run()["code"] == "CAP_DAY" and len(cap.asked) == 1


def test_a_torn_multibyte_character_never_stops_a_later_capture(cap):
    with open(cap.file, "ab") as f:
        f.write("{\"type\": \"game\", \"name\": \"München".encode()[:-6] + b"\n")
        f.write(b"\xc3")                                              # a cut lead byte at the tail
    assert cap.run()["code"] == "OK" and len(cap.asked) == 1


@pytest.mark.parametrize("v", ["inf", "1e400", "nan", "lots", ""])
def test_a_remaining_credits_header_that_is_not_a_finite_number_refuses_cap_credits(cap, v):
    with open(cap.file, "a") as f:
        f.write(json.dumps({"type": "answer", "headers": {"x-requests-remaining": v}}) + "\n")
    rec = cap.run()
    assert (rec["code"], rec["asked"]) == ("CAP_CREDITS", False) and not cap.asked


def test_a_served_game_fitting_two_of_ours_spoils_both_even_where_one_has_no_other_fit(cap):
    """Two of ours (501 and 504, the same clubs an hour apart); E1 fits both, E2 fits 504 alone. 501's only fit is
    E1, a many-fit served game: nothing pairs, no game line is written."""
    con = sqlite3.connect(cap.db)
    con.execute("INSERT INTO matches VALUES (504, 3, '2026/27', ?, 'SCHEDULED', 1, 2)", (_ts(KO + timedelta(hours=1)),))
    con.commit()
    con.close()
    cap.closing("SOCCER", RUN_ID, [501, 504])
    cap.answer = (200, {}, [event("e1", "9001", "9002", ko=KO + timedelta(minutes=30)),
                            event("e2", "9001", "9002", ko=KO + timedelta(hours=2, minutes=30))], None)
    cap.run()
    pr = cap.lines()[-1]
    assert pr["paired"] == [] and pr["ambiguous"] == 2
    assert not [x for x in cap.lines() if x["type"] == "game"]


def test_an_unexpected_error_also_leaves_a_refusal_line_in_the_file(cap, monkeypatch):
    monkeypatch.setattr(oc, "pair", lambda *a, **k: 1 / 0)
    cap.run()
    last = cap.lines()[-1]
    assert (last["type"], last["code"], last["asked"]) == ("refusal", "ERROR", True)


def test_a_redirect_is_never_followed_so_the_key_reaches_no_second_address(monkeypatch):
    import http.server
    import threading
    hits = {"second": 0}

    class Second(http.server.BaseHTTPRequestHandler):
        def do_GET(self):
            hits["second"] += 1
            self.send_response(200)
            self.end_headers()
            self.wfile.write(b"[]")

        def log_message(self, *a):
            pass
    s2 = http.server.HTTPServer(("127.0.0.1", 0), Second)

    class First(http.server.BaseHTTPRequestHandler):
        def do_GET(self):
            self.send_response(302)
            self.send_header("Location", f"http://127.0.0.1:{s2.server_port}/elsewhere")
            self.end_headers()

        def log_message(self, *a):
            pass
    s1 = http.server.HTTPServer(("127.0.0.1", 0), First)
    for srv in (s1, s2):
        threading.Thread(target=srv.serve_forever, daemon=True).start()
    try:
        for k in ("http_proxy", "HTTP_PROXY", "https_proxy", "HTTPS_PROXY", "all_proxy", "ALL_PROXY"):
            monkeypatch.delenv(k, raising=False)
        monkeypatch.setenv("no_proxy", "*")
        import urllib.request
        monkeypatch.setattr(oc, "OPENER", urllib.request.build_opener(urllib.request.ProxyHandler({}), oc._NoRedirect))
        req = urllib.request.Request(f"http://127.0.0.1:{s1.server_port}/x", headers={oc.KEY_HEADER: KEY})
        status, hdr, body, err = oc.fetch(req)
        assert (status, err) == (302, "HTTP_ERROR") and hits["second"] == 0
    finally:
        s1.shutdown()
        s2.shutdown()


# ============================================================================== the review's cases (round 2) ==

def test_q14_second_clause_a_queued_capture_is_skipped_coded_closing_due_while_another_closing_is_about_to_be_due(
        box, monkeypatch):
    """654 Q14's second clause: a capture never holds the watch into the tick in which another closing's attempt
    starts. Another closing whose T-35 falls inside the guard: CLOSING_DUE, asked nothing; one beyond it: captured."""
    _host(monkeypatch)
    job = {"family": "NFL", "run_id": "r1", "closing_file": "exports/x.json"}
    seen = []
    monkeypatch.setattr(mc, "closing_ahead", lambda fams, now: seen.append(fams) or {
        "family": "SOCCER", "start": NOW + timedelta(minutes=36), "run_at": NOW + timedelta(seconds=mc.capture_guard_s())})
    mc.run_tick_captures({"captures": [dict(job)]}, ("NFL", "SOCCER"), lambda: NOW)
    assert seen == [("NFL", "SOCCER")] and box.captures == []
    assert [(x["code"], x["asked"], x["exit"]) for x in caps()] == [("CLOSING_DUE", False, 0)]
    monkeypatch.setattr(mc, "closing_ahead", lambda fams, now: {
        "family": "SOCCER", "start": NOW + timedelta(hours=2),
        "run_at": NOW + timedelta(seconds=mc.capture_guard_s() + 1)})
    mc.run_tick_captures({"captures": [dict(job)]}, ("NFL", "SOCCER"), lambda: NOW)
    assert [a[1] for a in box.captures] == ["NFL"]


def test_the_guard_covers_the_capture_s_worst_case_and_one_tick():
    assert mc.capture_guard_s() >= mc.CAPTURE_LOCK_WAIT_S + mc.CAPTURE_TIMEOUT_S + mc.WATCH_CADENCE_S


def test_a_tick_that_raises_after_a_clean_closing_leaves_its_capture_one_tick_error_line_and_the_raise_goes_on(
        box, monkeypatch):
    _host(monkeypatch)
    real_run = mc.run

    def run(**k):
        if k["family"] == "SOCCER":
            raise RuntimeError("boom")
        return real_run(**k)
    monkeypatch.setattr(mc, "run", run)
    with pytest.raises(RuntimeError):
        mc.watch(now=NOW, families=("NFL", "SOCCER"))
    assert box.captures == []
    assert [(x["family"], x["code"], x["asked"]) for x in caps()] == [("NFL", "TICK_ERROR", False)]


def test_a_queued_capture_runs_under_the_chain_lock_the_child_inherits(box, monkeypatch):
    _host(monkeypatch)
    held = []
    monkeypatch.setattr(mc, "run_capture", lambda argv: held.append(os.environ.get(c.HELD_ENV)) or 0)
    mc.watch(now=NOW, families=("NFL", "SOCCER"))
    assert len(held) == 2 and all(h and h.startswith(f"{os.getpid()}:") for h in held)
    assert os.environ.get(c.HELD_ENV) is None                                     # released after


def test_a_capture_after_kickoff_refuses_started_and_asks_nothing(cap):
    rec = cap.run(now=KO)
    assert (rec["code"], rec["asked"], rec["exit"]) == ("STARTED", False, 0) and not cap.asked
    assert cap.lines()[-1]["type"] == "refusal" and cap.lines()[-1]["code"] == "STARTED"
    assert cap.run(now=KO - timedelta(seconds=1))["code"] == "OK"


def test_credits_unknown_goes_only_until_the_service_has_answered(cap):
    with open(cap.file, "a") as f:                       # a timeout before any answer: still unknown, the request goes
        f.write(json.dumps({"type": "answer", "status": None, "headers": {}}) + "\n")
    assert cap.run()["code"] == "OK"
    cap.file.unlink()
    with open(cap.file, "a") as f:                       # an answer with no remaining-credits header: refused
        f.write(json.dumps({"type": "answer", "status": 200, "headers": {}}) + "\n")
    rec = cap.run()
    assert (rec["code"], rec["asked"]) == ("CAP_CREDITS", False) and len(cap.asked) == 1


def test_a_torn_answer_line_refuses_cap_credits(cap):
    with open(cap.file, "a") as f:
        f.write(json.dumps({"type": "answer", "headers": {"x-requests-remaining": "480"}}) + "\n")
    with open(cap.file, "ab") as f:
        f.write(b'{"type": "answer", "ts": "2026-12-05T14:20:00Z", "status": 200, "headers": {"x-requests-rem')
    rec = cap.run()
    assert (rec["code"], rec["asked"]) == ("CAP_CREDITS", False) and not cap.asked


def test_every_line_starts_with_its_type_and_ts_so_a_cut_line_still_says_what_it_was(cap):
    cap.run()
    raw = cap.file.read_text().splitlines()
    assert raw and all(x.startswith('{"type": ') for x in raw)
    for x in raw:
        keys = list(json.loads(x))
        assert keys[0] == "type" and ("ts" not in keys or keys[1] == "ts"), keys
    assert {json.loads(x)["type"] for x in raw} >= {"ask", "answer", "game", "pairing"}


def test_a_torn_ask_line_keeps_its_own_ts_and_the_next_line_is_its_own(cap):
    _ask_lines(cap, 11)
    with open(cap.file, "ab") as f:
        f.write(b'{"type": "ask", "ts": "2026-12-05T09:00:00Z", "fam')            # killed mid-ask: today, counted
    assert cap.run()["code"] == "CAP_DAY" and not cap.asked
    raw = cap.file.read_bytes().split(b"\n")
    assert raw[-3].endswith(b'"fam') and json.loads(raw[-2])["type"] == "refusal"


def test_a_body_cut_short_keeps_the_headers_and_a_malformed_status_line_never_raises(monkeypatch):
    import http.client

    class Resp:
        status = 200
        headers = {"x-requests-remaining": "470", "x-requests-used": "30", "x-requests-last": "1"}

        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

        def read(self):
            raise http.client.IncompleteRead(b"[{")

    class Opener:
        def __init__(self, how):
            self.how = how

        def open(self, req, timeout):
            if self.how == "bad":
                raise http.client.BadStatusLine("garbage")
            return Resp()
    monkeypatch.setattr(oc, "OPENER", Opener("cut"))
    status, hdr, body, err = oc.fetch(oc.build_request("NFL", KEY))
    assert (status, body, err) == (200, None, "BAD_ANSWER") and hdr["x-requests-remaining"] == "470"
    monkeypatch.setattr(oc, "OPENER", Opener("bad"))
    assert oc.fetch(oc.build_request("NFL", KEY)) == (None, {}, None, "HTTP_ERROR")


def test_the_module_s_own_opener_carries_the_no_redirect_handler():
    import urllib.request
    hs = oc.OPENER.handlers
    assert any(isinstance(h, oc._NoRedirect) for h in hs)
    assert not any(type(h) is urllib.request.HTTPRedirectHandler for h in hs)


# ============================================================================== the PR's first review (Codex) ==

def test_a_served_game_the_service_shows_as_started_never_pairs_and_spoils_ours(cap):
    """Our kickoff 15:00 and asked 14:25 (no STARTED), but the service's kickoff is 14:00, inside the window: in play
    by its schedule. Nothing of it is stored; the pairing line counts it."""
    cap.answer = (200, {"x-requests-remaining": "480"},
                  [event("ev1", "9001", "9002", ko=T0 - timedelta(minutes=25)), event("ev2", "9004", "9003"),
                   event("ev3", "9005", "9006")], None)
    rec = cap.run()
    pr = cap.lines()[-1]
    assert rec["code"] == "OK" and 501 in pr["unpaired"] and 501 not in pr["paired"]
    assert pr["served_started"] == 1 and pr["ambiguous"] == 0
    assert "ev1" not in [x.get("event_id") for x in cap.lines() if x["type"] == "game"]
    assert sorted(pr["paired"]) == [502, 503]


def test_a_served_kickoff_just_after_the_ask_still_pairs(cap):
    cap.answer = (200, {"x-requests-remaining": "480"},
                  [event("ev1", "9001", "9002", ko=T0 + timedelta(seconds=1))], None)
    cap.run()
    assert 501 in cap.lines()[-1]["paired"] and cap.lines()[-1]["served_started"] == 0


@pytest.mark.parametrize("torn", [b'{"type": "answer', b'{"type": "ans', b'{"type": "a', b'{"type": "', b'{"ty',
                                  b'{"type": "answer", "ts": "2026-12-05T14:2'])
def test_an_answer_line_cut_anywhere_in_or_before_its_type_refuses_cap_credits(cap, torn):
    with open(cap.file, "a") as f:
        f.write(json.dumps({"type": "answer", "status": 200, "headers": {"x-requests-remaining": "50"}}) + "\n")
    with open(cap.file, "ab") as f:
        f.write(torn)
    rec = cap.run()
    assert (rec["code"], rec["asked"]) == ("CAP_CREDITS", False) and not cap.asked


@pytest.mark.parametrize("torn,kinds", [
    ('{"type": "ask', {"ask"}), ('{"type": "as', {"ask"}), ('{"type": "a', {"ask", "answer"}),
    ('{"type": "an', {"answer"}), ('{"type": "ask", "ts', {"ask"}), ('{"type": "game", "run', set()),
    ('{"type": "g', set()), ('{"type": "pairing', set()), ('{"type": "refusal", "ts": "2026', set()),
    ('{', {"ask", "answer"}), ('', set()), ('garbage', set()), ('{"headers": {"x', {"answer"})])
def test_torn_types_reads_what_a_cut_line_may_have_been(torn, kinds):
    assert oc.torn_types(torn) == kinds


def test_a_torn_game_line_after_a_good_answer_never_blocks_the_next_capture(cap):
    with open(cap.file, "a") as f:
        f.write(json.dumps({"type": "answer", "status": 200, "headers": {"x-requests-remaining": "480"}}) + "\n")
    with open(cap.file, "ab") as f:
        f.write(b'{"type": "game", "run_id": "r", "books": [')
    assert cap.run()["code"] == "OK"


def test_739_q3_a_capture_asked_with_its_publication_pending_says_so_on_its_line_and_nothing_else_changes(
        cap, monkeypatch, capsys):
    """ARCHITECT 2026-12-20, addendum 739 item 2 Q3: "pending -> the capture runs and says pending". The watch passes
    --publication pending (test_736_closing_mirror); the capture's own argument puts it on its receipt line and its
    console line, and nothing else of the capture changes (the same ask, the same pairing, exit 0)."""
    monkeypatch.setattr(oc.c, "utc_now", lambda: T0)
    assert oc.main(["--family", "SOCCER", "--run-id", RUN_ID, "--closing-file", cap.rel,
                    "--publication", "pending"]) == 0
    (rec,) = [r for r in cap.receipts() if r.get("kind") == oc.KIND]
    assert rec["publication"] == "pending" and rec["code"] == "OK" and rec["asked"] is True and rec["exit"] == 0
    assert (rec["games"], rec["paired"], rec["unpaired"]) == (3, 3, 0) and len(cap.asked) == 1
    assert [x["type"] for x in cap.lines()] == ["ask", "answer", "game", "game", "game", "pairing"]
    assert "the closing's publication pending" in capsys.readouterr().out
    with pytest.raises(SystemExit):                                   # pending is the one value it takes
        oc.main(["--family", "SOCCER", "--run-id", RUN_ID, "--closing-file", cap.rel, "--publication", "failed"])
    plain = oc.capture("SOCCER", "r-plain", cap.closing("SOCCER", "r-plain", [501], name="closing_b.json"), now=T0)
    assert "publication" not in plain and "publication" not in oc.summary(plain)
