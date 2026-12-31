"""THE SCORE (inferred-layer PR 3; ARCHITECT 2026-12-03, addendum 634 items 2(c), 2(f) and 4; docs/specs/
inferred-layer.md sections 3.2, 7 and 8): src/private/score.py and summary.py over real stores that the lane's own
writers filled, their .backup copies, and a made-up truth; then the two commands over a copy of a sports database.
Every name, id and game is invented.

Pins: which claim of a slot is scored and in what order; that every stored claim is accounted for; the sample that is
read once; the game-sides offered and what became of each; the calls and tokens; the report's place, mode and one
writing; what is refused; and that neither the summary nor the console holds a name or an id."""
import json
import os
import shutil
import sqlite3
from datetime import datetime, timedelta, timezone

import pytest
from click.testing import CliRunner

from src.availability.inferred_nhl_truth import Answer, Offered
from src.private import ledger, register, score, summary, writer
from src.private import request as rq
from src.private import schema as ps
from src.private import store as st
from src.private.writer import ClaimIn, FactsIn, ObservationIn
from tests.test_inferred_nhl_truth import NAMES, ONE, THREE, TWO, backup, base, tonight, world  # noqa: F401  (fixtures)

UTC = timezone.utc
ELEMENT, SOURCE, OTHER, MODEL = "nhl_starting_goalie", "example_news", "second_news", "example-model-1"
PROMPT = rq.load_prompt("prompts/nhl_goalie/v1.md")
BUILDER = rq.builder_version("claude")
LINEAGE = writer.lineage(ELEMENT, SOURCE, MODEL, PROMPT.sha256, BUILDER)
SECOND = writer.lineage(ELEMENT, OTHER, MODEL, PROMPT.sha256, BUILDER)
DECLARED = datetime(2027, 2, 1, 12, 0, tzinfo=UTC)
FIRST = datetime(2027, 2, 3, 0, 0, tzinfo=UTC)         # the first game's start; game n starts n days later
NOW = datetime(2027, 3, 1, 15, 0, tzinfo=UTC)
GOALIE = "Q. Zebrowski"                                # what every claim says
RIGHT, WRONG = 8470001, 8470002
ENTRY = {**register.element(ELEMENT), "sample": 4, "baseline_claims": 3, "band_claims": 3}
PAGE = "Thistledown rink notes"


class Truth:
    """A made-up truth: {(game, side): Answer}; a claim it does not know is right and beats a baseline that is not."""
    rules = {"truth": 1}

    def __init__(self):
        self.answers, self.games, self.over = {}, [], None

    @staticmethod
    def key(ids):
        return f"api_hockey:{ids['api_hockey']}"

    def season_over(self, season):
        return self.over if season == "2026-27" else None

    def settle(self, ids, side, name, start, fetched_at):
        assert name == GOALIE and start.tzinfo and fetched_at.tzinfo
        return self.answers.get((ids["api_hockey"], side), Answer(True, None, RIGHT, RIGHT, {"last": WRONG}))

    def offered(self, first, last):
        return tuple(g for g in self.games if first <= g.start < last)


class Box:
    """A private folder with the ledger and the domains' stores, and what the reader would have left in them."""

    def __init__(self, tmp_path, *sources):
        self.root, self.backups, self.exports = tmp_path / "private", tmp_path / "backups", tmp_path / "exports"
        self.root.mkdir(mode=0o700)
        os.chmod(self.root, 0o700)
        for source, kind in ((ps.LEDGER_SOURCE, "ledger"), *((s, "inferred") for s in sources)):
            st.init_store(source, kind, root=self.root)
        self.sources, self.truth, self.said = (ps.LEDGER_SOURCE, *sources), Truth(), []
        self.register = tmp_path / "register.json"
        self.declare({LINEAGE: DECLARED})

    def declare(self, lineages, entry=ENTRY):
        self.register.write_text(json.dumps({"version": 1, "elements": {ELEMENT: entry}, "lineages": {
            k: {"declared_start": v.isoformat()} for k, v in lineages.items()}}))

    def ask(self, n, *sides, read="LATE", call_id=None, status="stated", confidence=0.8, settled=True, tokens=(1000, 200),
            outcome="answered", source=SOURCE, model=MODEL, builder=BUILDER, reserved=True, start=None, lead=None,
            called=None):
        """One call for game n, written as the reader writes it, with a claim for each of `sides`. `at`: its pages' fetch
        time; `called`: its reservation's, the same where none is given."""
        start = start or FIRST + timedelta(days=n)
        at = start - (lead or (timedelta(minutes=90) if read == "LATE" else timedelta(hours=8)))
        stamp, at = register.utc_stamp(at, "t"), called or at
        call_id = call_id or f"call-{source}-{n}-{read}"
        lineage = writer.lineage(ELEMENT, source, model, PROMPT.sha256, builder)
        with st.opened(source, self.root) as own:
            def manifest():
                writer.write_manifest(own, call_id, [ObservationIn(
                    PAGE, "https://www.example.test/p", "a" * 64, f"{source}/payloads/2027-02-01/{'a' * 64}.html", "1",
                    stamp, None, None)], FactsIn("1", "2", register.utc_stamp(start, "t"), 4096, "b" * 64, builder))
            if reserved:
                ledger.reserve(self.root, ledger.ReservationIn(
                    call_id=call_id, element=ELEMENT, domain=source, provider="claude", model=model,
                    prompt_sha256=PROMPT.sha256, game_key=f"api_hockey:{n}", sides=("home", "away"), bucket=read,
                    bound_tokens=5000), ledger.Caps(10**6, 10**9), now=at, before=manifest)
            else:
                manifest()
            if sides:
                r = writer.write_claims(own, call_id, [ClaimIn(
                    side, status, "Quillon Zebrowski", GOALIE, confidence, [{"position": 1, "shown_published_at": None}],
                    {"api_hockey": str(n)}, None) for side in sides], element=ELEMENT, provider="claude", model=model,
                    prompt_file="prompts/nhl_goalie/v1.md", prompt_sha256=PROMPT.sha256, lineage=lineage, fetched_at=stamp,
                    register_path=self.register)
                assert r.written == len(sides), r.refused
        if settled and reserved:
            ledger.settle(self.root, call_id, ended_at=at, outcome=outcome,
                          input_tokens=tokens and tokens[0], output_tokens=tokens and tokens[1])
        return call_id

    def receipt(self, n, source=SOURCE, at=None, games=(), left_out=()):
        doc = {"started_at": register.utc_stamp(at or FIRST, "t"),
               "games": [{"game": g, "start": register.utc_stamp(s, "t"), "bucket": b, "became": w} for g, s, b, w in games],
               "games_left_out": [{"game": g, "start": register.utc_stamp(s, "t"), "cause": w} for g, s, w in left_out]}
        (self.root / source / "receipts" / f"inferred-read_2027020{n}T000000Z_x.json").write_text(json.dumps(doc))

    def back_up(self, day="2027-03-01", sources=None, suffix=""):
        for source in sources or self.sources:
            (self.backups / source).mkdir(parents=True, exist_ok=True)
            src = sqlite3.connect(self.root / source / "store.db")
            out = sqlite3.connect(self.backups / source / f"{source}_{day}{suffix}.db")
            src.backup(out)
            src.close(), out.close()

    def run(self, now=NOW, back_up=True):
        if back_up:
            self.back_up(now.date().isoformat())
        self.said = []
        return score.run(ELEMENT, self.truth, {"path": "/copy.db", "sha256": "c" * 64}, self.backups, root=self.root,
                         now=now, register_path=self.register, exports=self.exports, say=self.said.append)

    def report(self, day="2027-03-01", lineage=LINEAGE, source=SOURCE):
        return json.loads((self.root / source / "reports" / ELEMENT / lineage / f"{day}.json").read_text())

    def stratum(self, word="stated", read="LATE", **which):
        return next(s for s in self.report(**which)["strata"] if (s["status_word"], s["read"]) == (word, read))


@pytest.fixture
def box(tmp_path):
    return Box(tmp_path, SOURCE)


# ---- which claims, and in what order ------------------------------------------------------------------------------

def test_every_stored_claim_is_in_a_stratum_or_counted_by_its_cause(box):
    box.ask(0, "home", "away")
    box.ask(0, "home", read="MORNING", status="likely")
    box.ask(1, "home", settled=False)
    box.ask(2, "home", reserved=False)
    box.ask(3, "home", lead=timedelta(hours=3))                             # between the two reads
    box.ask(4, "home", start=DECLARED + timedelta(minutes=80))              # fetched ten minutes before the start
    box.ask(6, "away", start=DECLARED + timedelta(minutes=90))              # fetched at the start itself: it counts
    box.ask(30, "home")
    box.truth.over = FIRST + timedelta(days=30)
    assert box.run() == 0
    doc = box.report()
    assert doc["claims_stored"] == 9 and doc["in_no_stratum"] == {
        score.AFTER_SEASON: 1, score.NOT_IN_LEDGER: 1, score.OPEN_CALL: 1, score.NO_READ: 1, score.TOO_EARLY: 1}
    assert {(s["status_word"], s["read"]): s["claims"] for s in doc["strata"]} == {
        ("likely", "MORNING"): 1, ("likely", "LATE"): 0, ("stated", "MORNING"): 0, ("stated", "LATE"): 3}
    assert "9 claims are stored; in no stratum: its call is not in the ledger's copy 1, its call never settled 1, made " \
        "before the lineage's declared start 1, made in neither read 1, of a game after the regular season 1." in box.said[-1]
    assert len(doc["claims"]) == sum(doc["in_no_stratum"].values()) + sum(s["claims"] for s in doc["strata"])


def test_a_slot_keeps_its_first_claim_by_its_calls_start_and_counts_the_rest(box):
    """The ledger takes a slot once; a second call for one is only there if the ledger was written past that rule."""
    box.ask(0, "home", confidence=0.6)
    box.ask(5, "home", confidence=0.7)
    with st.opened(ps.LEDGER_SOURCE, box.root) as e, e.begin() as c:
        c.exec_driver_sql("INSERT INTO inferred_calls (call_id, row_kind, element, games, domain, provider, model, "
                          "prompt_sha256, started_at, bound_tokens) SELECT 'second', row_kind, element, games, domain, "
                          "provider, model, prompt_sha256, '2027-02-02T22:29:59Z', bound_tokens FROM inferred_calls "
                          f"WHERE call_id = 'call-{SOURCE}-0-LATE' AND row_kind = 'reservation'")
    box.ask(0, "home", confidence=0.9, call_id="second", reserved=False)
    ledger.settle(box.root, "second", ended_at=NOW, outcome="answered", input_tokens=1, output_tokens=1)
    box.run()
    assert box.report()["in_no_stratum"] == {score.REPEAT: 1}
    assert [c["confidence"] for c in box.report()["claims"] if not c["out"]] == [0.9, 0.7]      # the earlier call's


def test_a_game_asked_about_under_two_of_its_ids_is_one_claim(box):
    """It was listed again, under a new id, between two runs of one read: 634 item 4(d), "one per game, side and read
    slot"."""
    for n, minutes in ((0, 100), (9, 60)):
        box.ask(n, "home", "away", start=FIRST, lead=timedelta(minutes=minutes))
        for side in ("home", "away"):
            box.truth.answers[(str(n), side)] = Answer(True, None, RIGHT, RIGHT, {"last": WRONG}, game=2026020700)
    box.run()
    assert box.report()["in_no_stratum"] == {score.REPEAT: 2} and box.stratum()["all"]["scored"] == 2
    assert {r["game"][-1] for r in box.report()["claims"] if not r["out"]} == {"0"}


def test_the_sample_is_in_the_order_of_the_fetch_home_before_away(box):
    for n in (3, 0, 2, 1):
        box.ask(n, "away", "home")
    box.truth.answers[("2", "home")] = Answer(True, "ambiguous", None, RIGHT)
    box.run()
    rows = box.report()["claims"]
    assert [(r["game"][-1], r["side"]) for r in rows] == [(str(n), side) for n in range(4) for side in ("home", "away")]
    s = box.stratum()
    assert (s["claims"], s["all"]["scored"], s["sample"]["scored"], s["sample"]["unscored"]) == (8, 7, 4, {})


def test_the_order_is_the_fetch_time_and_only_a_tie_goes_by_the_call(box):
    """634 item 4(d): "by fetch time". A run asks its soonest game first, whichever of its pages came last."""
    at = [FIRST - timedelta(minutes=m) for m in (100, 90, 80, 70)]
    ends = [FIRST + timedelta(minutes=m) for m in (0, 1, 2, 3, 4)]
    for n, (fetched, called) in enumerate(((at[0], at[3]), (at[1], at[2]), (at[1], at[1]), (at[2], at[2]),
                                           (at[3], at[3]))):
        box.ask(n, "home", start=ends[n], lead=ends[n] - fetched, called=called)
    box.truth.answers[("4", "home")] = Answer(True, None, WRONG, RIGHT, {"last": WRONG})
    box.run()
    assert [r["game"][-1] for r in box.report()["claims"]] == ["0", "2", "1", "3", "4"]
    s = box.stratum()["sample"]
    assert (s["scored"], s["matches"], s["reached"]) == (4, 4, True)       # the fifth, a wrong one, is not of the four


def test_a_claim_that_waits_stops_the_sample_and_not_the_count(box):
    for n in range(4):
        box.ask(n, "home", "away")
    box.truth.answers[("0", "away")] = Answer(settled=False)
    box.run()
    s = box.stratum()
    assert (s["not_settled"], s["sample"]["scored"], s["sample"]["reached"], s["all"]["scored"]) == (1, 1, False, 7)


# ---- a sample is read once -----------------------------------------------------------------------------------------

def test_a_finished_sample_is_carried_as_it_stood(box):
    """634 item 4(d): "The verdict is read ONCE [...] Later claims are reported and never re-judged." The truth that
    changes afterwards changes the count of all claims, and neither the sample nor its verdict."""
    for n in range(4):
        box.ask(n, "home", confidence=0.95)
    box.run()
    first = box.stratum()["sample"]
    assert first["reached"] and first["ended_on"] == "2027-03-01" and "| stated, LATE | PASS |" in box.said[-1]
    for n in range(4):
        box.truth.answers[(str(n), "home")] = Answer(True, None, WRONG, RIGHT, {"last": RIGHT})
    box.ask(5, "home", confidence=0.95)
    box.run(NOW + timedelta(days=1))
    s = box.stratum(day="2027-03-02")
    assert s["sample"] == first and (s["all"]["scored"], s["all"]["matches"]) == (5, 1)
    assert "| stated, LATE | PASS |" in box.said[-1] and "complete on 2027-03-01, and is judged once" in box.said[-1]


def test_a_stratum_closed_not_reached_stays_closed(box):
    """634 item 4(d): "A stratum under 300 when the 2026-27 regular season ends is closed NOT REACHED." The goalies of
    its one unscored game come in afterwards, and would have made the sample whole."""
    for n in range(4):
        box.ask(n, "home", confidence=0.95)
    box.truth.answers[("1", "home")] = Answer(True, "no truth", None, None)
    box.truth.over = datetime(2027, 3, 1, 23, 0, tzinfo=UTC)
    box.run()
    assert "| stated, LATE | NOT YET | 3 of 4 |" in box.said[-1]           # the backup is older than the season's end
    box.truth.answers[("1", "home")] = Answer(settled=False)
    box.run(NOW + timedelta(days=1))
    assert box.report(day="2027-03-02")["backups_of"] == "2027-03-02"
    assert "| stated, LATE | NOT YET | 1 of 4 |" in box.said[-1]           # it is not now, and a claim waits
    assert "| likely, LATE | NOT REACHED | 0 of 4 |" in box.said[-1]       # in this stratum none does
    box.truth.answers[("1", "home")] = Answer(True, "no truth", None, None)
    box.run(NOW + timedelta(days=2))
    closed = box.stratum(day="2027-03-03")["sample"]
    assert (closed["reached"], closed["ended_on"], closed["scored"]) == (False, "2027-03-03", 3)
    assert "| stated, LATE | NOT REACHED | 3 of 4 |" in box.said[-1]
    assert "- stated, LATE: the sample was closed, the regular season over, on 2027-03-03" in box.said[-1]
    box.truth.answers.clear()
    box.run(NOW + timedelta(days=3))
    assert box.stratum(day="2027-03-04")["sample"] == closed and box.stratum(day="2027-03-04")["all"]["scored"] == 4
    assert "| stated, LATE | NOT REACHED | 3 of 4 |" in box.said[-1]


def test_an_unfinished_sample_is_read_again(box):
    box.ask(0, "home")
    box.truth.answers[("0", "home")] = Answer(settled=False)
    box.run()
    assert box.stratum()["sample"]["scored"] == 0 and "is judged once" not in box.said[-1]
    box.truth.answers.clear()
    box.run(NOW + timedelta(days=1))
    assert box.stratum(day="2027-03-02")["sample"]["scored"] == 1


def test_a_written_gate_that_moved_stops_the_run(box):
    box.ask(0, "home")
    box.run()
    for moved in ({"margin": 0.05}, {"sample": 5}, {"reads": {"MORNING": [720, 240], "LATE": [120, 40]}},
                  {"season": "2027-28"}, {"status_words": ["stated"]}):
        box.declare({LINEAGE: DECLARED}, {**ENTRY, **moved})
        with pytest.raises(st.Refused, match="does not move"):
            box.run(NOW + timedelta(days=1))
    assert not (box.root / SOURCE / "reports" / ELEMENT / LINEAGE / "2027-03-02.json").exists()
    box.declare({LINEAGE: DECLARED}, {**ENTRY, "ruling": "another addendum explains a word of it"})
    assert box.run(NOW + timedelta(days=1)) == 0


def test_a_written_gate_that_moved_stops_a_second_run_of_the_day_too(tmp_path):
    """Or the domain whose report was left out would have its first one by the moved numbers."""
    box = Box(tmp_path, SOURCE, OTHER)
    box.declare({LINEAGE: DECLARED, SECOND: DECLARED})
    box.ask(0, "home", source=OTHER)
    with st.source_lock(OTHER, box.root), pytest.raises(st.Refused, match="held by another process"):
        box.run()
    box.declare({LINEAGE: DECLARED, SECOND: DECLARED}, {**ENTRY, "sample": 3})
    with pytest.raises(st.Refused, match="does not move"):
        box.run(NOW + timedelta(hours=1))
    assert not (box.root / OTHER / "reports").exists()


# ---- the game-sides offered, and the cost --------------------------------------------------------------------------

def test_one_read_says_nothing_of_the_other(box):
    for n in range(4):
        box.truth.games.append(Offered((f"api_hockey:{n}",), FIRST + timedelta(days=n)))
    box.ask(0, "home", "away", read="MORNING")
    at = FIRST + timedelta(days=2)
    box.receipt(1, games=[("api_hockey:1", FIRST + timedelta(days=1), "MORNING", "no page read")])
    box.receipt(2, at=at - timedelta(hours=8), left_out=[("api_hockey:2", at, "sides unconfirmed")])
    box.ask(3, outcome="no_evidence", read="MORNING")
    box.run()
    assert summary._sides(box.report()) == {"LATE": {score.NO_RUN: 8}, "MORNING": {
        summary.CLAIMED: 2, "not asked: no page read": 2, "not asked: sides unconfirmed": 2, "asked: no_evidence": 2}}


def test_every_game_side_offered_is_counted_once_with_what_became_of_it(box):
    def offer(n, start=None):
        box.truth.games.append(Offered((f"api_hockey:{n}",), start or FIRST + timedelta(days=n)))
    for n in range(8):
        offer(n)
    box.ask(0, "home", "away")
    box.ask(1, "home")
    box.ask(2, outcome="no_evidence")
    box.ask(3, settled=False)
    at = FIRST + timedelta(days=4)
    box.receipt(1, games=[("api_hockey:4", at, "LATE", "no page read"), ("api_hockey:4", at, "MORNING", "answered")])
    box.receipt(2, games=[("api_hockey:4", at, "LATE", "not asked: the provider was not answering")])
    box.receipt(3, at=FIRST + timedelta(days=5, minutes=-60), left_out=[("api_hockey:5", FIRST + timedelta(days=5),
                                                                       "sides unconfirmed"), (None, FIRST, "no id")])
    offer(20, datetime(2027, 3, 1, 0, 0, tzinfo=UTC))                      # the backup's own day: its reads may be to come
    offer(21, DECLARED + timedelta(minutes=44))                            # its late read had shut by the declared start
    offer(22, DECLARED + timedelta(minutes=45))
    box.run()
    late = summary._sides(box.report())["LATE"]
    assert late == {"with a claim": 3, "asked: answered": 1, "asked: no_evidence": 2, "asked: open": 2,
                    "not asked: the provider was not answering": 2, "not asked: sides unconfirmed": 2,
                    score.NO_RUN: 6}
    assert late.total() == 2 * 9
    assert box.report()["game_sides"]["LATE"]["2027-02-02"] == {"with a claim": 2}         # the evening's own date
    assert "| LATE | 18 | 3 of 18 (0.167) |" in box.said[-1]
    assert "- LATE, the game-sides: asked: answered 1, asked: no_evidence 2, asked: open 2, not asked: sides " \
        "unconfirmed 2, not asked: the provider was not answering 2, reached by no run 6, with a claim 3." in box.said[-1]


def test_a_game_asked_by_a_call_that_is_not_this_lineages_is_said_to_be(box):
    """No game-side that the ledger or a receipt says was asked about is "reached by no run"."""
    for n in range(4):
        box.truth.games.append(Offered((f"api_hockey:{n}",), FIRST + timedelta(days=n)))
    box.ask(0, "home", "away", model="example-model-2")
    box.ask(1, reserved=False)                                              # the ledger was destroyed and made again
    at = FIRST + timedelta(days=1)
    box.receipt(1, games=[("api_hockey:1", at, "LATE", "no_evidence"), ("api_hockey:1", at, "MORNING", "open")])
    box.ask(2, "home", reserved=False)
    box.receipt(2, games=[("api_hockey:1", at, "LATE", "already asked"), ("api_hockey:3", at, "LATE", "already asked")])
    box.run()
    assert summary._sides(box.report())["LATE"] == {score.ELSEWHERE: 2, "asked: no_evidence": 2, summary.CLAIMED: 1,
                                                    score.NO_RUN: 1, "asked: already asked": 2}
    assert summary._sides(box.report())["MORNING"] == {"asked: open": 2, score.NO_RUN: 6}


def test_a_playoff_games_calls_are_counted_beside_the_cost_and_not_in_it(box):
    """The reader goes on asking after the regular season; those claims can never be scored."""
    for n in range(6):
        box.ask(n, "home")
    box.truth.over = FIRST + timedelta(days=4)
    box.run()
    assert box.report()["cost"]["LATE"]["calls"] == 4 and box.report()["calls_after_the_season"] == 2
    assert "| LATE | 0 | 0 of 0 | 4 | 4800 | 1.00 | 1200 |" in box.said[-1]
    assert "2 calls were made for games after the regular season." in box.said[-1]


def test_another_domains_calls_and_start_are_not_this_ones(tmp_path):
    box = Box(tmp_path, SOURCE, OTHER)
    box.declare({LINEAGE: DECLARED, SECOND: FIRST + timedelta(days=2, minutes=-60)})
    for n in range(5):
        box.truth.games.append(Offered((f"api_hockey:{n}",), FIRST + timedelta(days=n)))
    box.ask(3, "home")
    box.ask(3, "home", source=OTHER)
    box.run()
    assert [box.report(lineage=k, source=s)["calls_of_a_destroyed_store"] for k, s in ((LINEAGE, SOURCE), (SECOND, OTHER))
            ] == [0, 0]
    assert summary._sides(box.report())["LATE"] == {summary.CLAIMED: 1, "asked: answered": 1, score.NO_RUN: 8}


def test_the_season_and_the_next_lineage_end_what_was_offered(box):
    for n in range(6):
        box.truth.games.append(Offered((f"api_hockey:{n}",), FIRST + timedelta(days=n)))
    after = writer.lineage(ELEMENT, SOURCE, "example-model-2", PROMPT.sha256, BUILDER)
    third = writer.lineage(ELEMENT, SOURCE, "example-model-3", PROMPT.sha256, BUILDER)
    box.declare({LINEAGE: DECLARED, after: FIRST + timedelta(days=2, minutes=-60), third: FIRST + timedelta(days=4)})
    box.truth.over = FIRST + timedelta(days=5)
    box.run()
    sides = {k: summary._sides(box.report(lineage=k)) for k in (LINEAGE, after, third)}
    assert [sides[k]["LATE"].total() for k in (LINEAGE, after, third)] == [2 * 2, 2 * 3, 0]       # game 5: the playoffs'
    # game 2's morning read had shut before the second lineage started; its late one had not
    assert [sides[k]["MORNING"].total() for k in (LINEAGE, after)] == [2 * 3, 2 * 2]


def test_the_calls_and_tokens_are_this_lineages_by_read(box):
    box.ask(0, "home", "away")
    box.ask(1, tokens=None, outcome="failed")
    box.ask(2, settled=False)
    box.ask(3, "home", read="MORNING", tokens=(7, 3))
    box.ask(4, "home", model="example-model-2")                             # another lineage's
    box.ask(5, "home", builder=BUILDER + "x")
    other_prompt = writer.lineage(ELEMENT, SOURCE, MODEL, "f" * 64, BUILDER)
    box.declare({LINEAGE: DECLARED, other_prompt: NOW - timedelta(days=1)})
    with st.opened(ps.LEDGER_SOURCE, box.root) as e, e.begin() as c:        # a store that was destroyed and made again
        c.exec_driver_sql("INSERT INTO inferred_calls (call_id, row_kind, element, games, domain, provider, model, "
                          "prompt_sha256, started_at, bound_tokens) SELECT 'of a store that is gone', row_kind, element, "
                          "games, domain, provider, model, prompt_sha256, started_at, bound_tokens FROM inferred_calls "
                          f"WHERE call_id = 'call-{SOURCE}-0-LATE' AND row_kind = 'reservation'")
    box.run()
    doc = box.report()
    assert doc["cost"] == {
        "LATE": {"calls": 3, "input_tokens": 1000, "output_tokens": 200, "at_their_bound": 2, "bound_tokens": 10000},
        "MORNING": {"calls": 1, "input_tokens": 7, "output_tokens": 3, "at_their_bound": 0, "bound_tokens": 0}}
    assert doc["calls_of_a_destroyed_store"] == 1 and doc["claims_stored"] == 3
    assert box.report(lineage=other_prompt)["cost"]["LATE"]["calls"] == 0
    text = box.said[-1]
    assert "| LATE | 0 | 0 of 0 | 3 | 11200 | 1.50 | 5600 |" in text
    assert "1 calls of the ledger have no row in this domain's store" in box.said[-1]


# ---- the report and the summary ------------------------------------------------------------------------------------

def test_the_reports_place_mode_copies_and_that_the_gate_reads_it_alone(box):
    box.ask(0, "home")
    box.run()
    folder = box.root / SOURCE / "reports" / ELEMENT / LINEAGE
    assert [p.name for p in folder.iterdir()] == ["2027-03-01.json"]
    assert (folder / "2027-03-01.json").stat().st_mode & 0o777 == 0o600
    assert {p.stat().st_mode & 0o777 for p in (folder, *folder.parents[:2])} == {0o700}
    doc = box.report()
    assert doc["copies"]["sports"] == {"path": "/copy.db", "sha256": "c" * 64} and doc["gate"] == ENTRY
    for key, source in (("calls", ps.LEDGER_SOURCE), ("domain", SOURCE)):
        path = box.backups / source / f"{source}_2027-03-01.db"
        assert doc["copies"][key] == {"path": str(path), "sha256": st._sha256(path)}
    box.register.unlink()
    said = []
    before = sorted(p for p in box.root.rglob("*"))
    assert score.judge(ELEMENT, LINEAGE, root=box.root, say=said.append) == 0
    assert said == [box.said[-1]] and sorted(p for p in box.root.rglob("*")) == before


def test_the_summary_says_every_count_and_every_cause_of_a_fail(box):
    """634 item 4(g): "with that cause printed"."""
    for n in range(4):
        box.ask(n, "home", confidence=0.95)
        box.truth.answers[(str(n), "home")] = Answer(True, None, RIGHT if n < 3 else WRONG, RIGHT, {"last": RIGHT})
    box.ask(0, "home", read="MORNING")
    for n in (1, 2, 3):
        box.ask(n, "home", "away", read="MORNING", confidence=0.7)
        box.truth.answers[(str(n), "away")] = Answer(True, None, WRONG, RIGHT, {"last": None})
    box.ask(4, "home", read="MORNING")
    box.ask(5, "home", read="MORNING")
    box.truth.answers[("4", "home")] = Answer(True, "ambiguous", None, RIGHT)
    box.truth.answers[("5", "home")] = Answer(settled=False)
    box.run()
    said = box.said[-1]
    assert "| stated, LATE | FAIL | 4 of 4 | 3 of 4 (0.750) | 4 of 4 (1.000), the claims 3 of 4 (0.750) | 0 | " \
        "3 of 4 (0.750) | 0 |" in said
    assert "- stated, LATE: not 0.1 better than last: 3 of 4 against its 4." in said
    assert "- stated, LATE, by the confidence stated: 0.9 to 1: 3 of 4 (0.750) right, 0.950 stated." in said
    assert box.stratum(read="MORNING")["days"]["2027-02-03"] == {"scored": 2, "matches": 1}
    box.declare({LINEAGE: DECLARED}, {**ENTRY, "sample": 9})
    shutil.rmtree(box.root / SOURCE / "reports")
    box.run()
    assert "| stated, MORNING | NOT YET | 7 of 9 | 3 of 7 (0.429) | 4 of 4 (1.000), the claims 3 of 4 (0.750) | 1 | " \
        "3 of 7 (0.429) | 1 |" in box.said[-1]
    assert "- stated, MORNING, not scored: ambiguous 1." in box.said[-1]


def test_the_summary_of_two_domains_a_miss_with_its_sign_and_a_call_at_its_bound(tmp_path):
    box = Box(tmp_path, SOURCE, OTHER)
    box.declare({LINEAGE: DECLARED, SECOND: DECLARED}, {**ENTRY, "sample": 5})
    for n in range(8):
        box.ask(n, "home", confidence=0.95)
    for n, answer in ((0, Answer(True, "ambiguous", None, RIGHT)), (1, Answer(True, "ambiguous", None, RIGHT)),
                      (2, Answer(True, None, WRONG, RIGHT, {"last": RIGHT}))):
        box.truth.answers[(str(n), "home")] = answer
    box.ask(8, outcome="failed", tokens=None)
    box.ask(3, "home", source=OTHER)
    box.back_up("2027-02-28")
    box.run(back_up=False)
    said = box.said[-1]
    assert "| stated, LATE | FAIL | 5 of 5 | 4 of 5 (0.800) | 1 of 5 (0.200), the claims 4 of 5 (0.800) | 2 | " \
        "5 of 6 (0.833) | 0 |" in said
    assert "- stated, LATE: the confidence 0.9 to 1 is off by more than 0.1: 4 of 5 right, -0.150 from what it stated." \
        in said
    assert "| LATE | 0 | 0 of 0 | 9 | 14600 | 1.50 | 2433 |" in said and "- LATE: 1 calls have no counts of the provider's and stand at their bound, " \
        "5000 tokens" in said
    assert "| all of them | 9 | 7 | 6 | 10 |" in said
    assert "read from the backups of 2027-02-28." in said


def test_a_game_of_two_ids_is_looked_up_under_both(box):
    """What was asked of the one, claimed of it, or said of it by a receipt: none is "reached by no run"."""
    at = FIRST + timedelta(days=1)
    box.truth.games = [Offered(("api_hockey:0", "api_hockey:9"), FIRST), Offered(("api_hockey:1", "api_hockey:8"), at),
                       Offered(("api_hockey:2", "api_hockey:7"), at)]
    box.ask(9, outcome="failed", start=FIRST)
    box.ask(7, "home", "away", start=at)
    box.receipt(3, games=[("api_hockey:8", at, "LATE", "no page read")])
    box.run()
    assert summary._sides(box.report())["LATE"] == {"asked: failed": 2, "not asked: no page read": 2, "with a claim": 2}


def test_another_elements_calls_of_the_same_domain_are_not_this_ones(box, monkeypatch):
    box.truth.games = [Offered(("api_hockey:0",), FIRST)]
    monkeypatch.setitem(globals(), "ELEMENT", "another_element")
    box.ask(0, outcome="failed")
    monkeypatch.undo()
    box.run()
    assert summary._sides(box.report())["LATE"] == {score.NO_RUN: 2} and box.report()["cost"]["LATE"]["calls"] == 0


def test_a_call_left_open_after_the_season_is_counted_with_the_others(box):
    box.ask(30, "home", settled=False)
    box.ask(31, "home")
    box.truth.over = FIRST + timedelta(days=30)
    box.run()
    assert box.report()["calls_after_the_season"] == 2 and box.report()["rules"] == {"truth": 1}


def test_a_baseline_with_no_value_is_not_a_wrong_one(box):
    for n in range(4):
        box.ask(n, "home", confidence=0.95)
        box.truth.answers[(str(n), "home")] = Answer(True, None, RIGHT, RIGHT, {"last": None})
    box.run()
    assert "| stated, LATE | FAIL | 4 of 4 | 4 of 4 (1.000) | no value |" in box.said[-1]
    assert "- stated, LATE: no baseline has a value on 3 of the 4." in box.said[-1]


def test_the_summary_is_labelled_and_holds_no_row_no_name_and_no_id(box):
    box.ask(987654, "home", "away")
    box.run(datetime.fromisoformat("4731-06-01T15:00:00+00:00"))
    path = box.exports / "inferred" / f"{ELEMENT}.md"
    text = path.read_text(encoding="utf-8")
    assert text == box.said[-1] and text.startswith(f"# {ELEMENT}: inferred, shadow, not a fact\n")
    for private in (GOALIE, "Zebrowski", "Quillon", PAGE, "987654", str(RIGHT), str(WRONG), "example.test", "call-"):
        assert private not in text, private
    assert summary.WEAK in text and [p.name for p in path.parent.iterdir()] == [path.name]
    assert text.endswith("A PASS allows a declaration and nothing more (634 item 4(i)).\n")
    assert "The domains together" not in text                               # there is one


def test_a_summary_that_cannot_be_put_in_place_leaves_the_last_one_whole(box, monkeypatch):
    box.ask(0, "home")
    box.run()
    def broken(*a):
        raise OSError(5, "Input/output error")
    monkeypatch.setattr(summary.os, "replace", broken)
    with pytest.raises(OSError):
        summary.write(ELEMENT, "another", box.exports)
    assert (box.exports / "inferred" / f"{ELEMENT}.md").read_text(encoding="utf-8") == box.said[-1]


def test_a_day_has_one_report_and_the_first_one_stays(box):
    box.ask(0, "home")
    box.run()
    before, text = box.report(), box.said[-1]
    box.ask(1, "home")
    (box.exports / "inferred" / f"{ELEMENT}.md").unlink()
    assert box.run() == 0 and box.said[0].startswith("kept the report of 2027-03-01")
    assert box.report() == before and box.said[-1] == text
    assert (box.exports / "inferred" / f"{ELEMENT}.md").read_text(encoding="utf-8") == text
    with pytest.raises(st.Refused, match="has a report of 2027-03-01, and it is 2027-02-28"):
        box.run(NOW - timedelta(days=1))
    box.run(NOW + timedelta(days=1))
    said = []
    score.judge(ELEMENT, LINEAGE, root=box.root, say=said.append)          # and the gate reads the newest
    assert "the report of 2027-03-02" in said[0] and "2 claims are stored" in said[0]


def test_a_report_that_is_there_was_said_to_be(box, monkeypatch):
    """The command's words: "no report was written unless its line was printed"."""
    box.ask(0, "home")
    def broken(folder):
        raise OSError(5, "Input/output error")
    monkeypatch.setattr(writer, "_fsync_folder", broken)
    with pytest.raises(OSError):
        box.run()
    assert box.report()["claims_stored"] == 1 and [s[:5] for s in box.said] == ["wrote"]


def test_a_run_that_was_refused_half_way_is_finished_by_the_next(tmp_path):
    """The second domain's reader holds its lock: the first report is there, and the same day's next run does the rest."""
    box = Box(tmp_path, SOURCE, OTHER)
    box.declare({LINEAGE: DECLARED, SECOND: DECLARED})
    box.ask(0, "home")
    box.ask(0, "home", source=OTHER)
    with st.source_lock(OTHER, box.root), pytest.raises(st.Refused, match="held by another process"):
        box.run()
    first = box.report()
    assert not box.exports.exists()
    assert box.run(NOW + timedelta(hours=1)) == 0
    assert box.report() == first and box.report(lineage=SECOND, source=OTHER)["claims_stored"] == 1
    assert box.said[-1].count(", the report of 2027-03-01") == 2


def test_a_destroyed_domain_does_not_stop_the_others(tmp_path):
    """Its folder is gone and its lineage is still declared: the register changes only with a tag. A destroy that was cut
    off before it took the backups stops them no more than one that was not."""
    box = Box(tmp_path, SOURCE, OTHER)
    box.declare({LINEAGE: DECLARED, SECOND: DECLARED})
    for source in (SOURCE, OTHER):
        box.ask(0, "home", source=source)
    box.run()
    box.sources = (ps.LEDGER_SOURCE, SOURCE)
    gone = f"{OTHER} is declared and has no store: it was destroyed or never made, and is not scored. The ledger holds 1 " \
        "calls for it."
    (box.root / OTHER / "store.db").unlink()
    for day, rest in enumerate((lambda: shutil.rmtree(box.root / OTHER), lambda: shutil.rmtree(box.backups / OTHER),
                                lambda: None), 2):
        assert box.run(NOW + timedelta(days=day - 1)) == 0 and gone in box.said[-1]
        assert box.report(day=f"2027-03-0{day}")["claims_stored"] == 1
        rest()
    shutil.rmtree(box.root / SOURCE)
    box.sources = (ps.LEDGER_SOURCE,)
    assert box.run(NOW + timedelta(days=4)) == 0                            # none is left: its old verdict goes too
    text = (box.exports / "inferred" / f"{ELEMENT}.md").read_text(encoding="utf-8")
    assert gone in text and gone.replace(OTHER, SOURCE) in text and "verdict" not in text


def test_two_domains_are_reported_side_by_side_and_never_pooled(tmp_path):
    box = Box(tmp_path, SOURCE, OTHER)
    box.declare({LINEAGE: DECLARED, SECOND: DECLARED})
    for n in range(3):
        box.ask(n, "home")
        box.ask(n, "home", source=OTHER)
    box.run()
    assert [box.stratum(lineage=k, source=s)["sample"]["scored"] for k, s in ((LINEAGE, SOURCE), (SECOND, OTHER))] == [3, 3]
    assert "| all of them | 6 | 6 | 6 | 6 |" in box.said[-1] and "never pooled" in box.said[-1]
    assert box.said[-1].count("| stated, LATE | NOT YET | 3 of 4 |") == 2


# ---- what is refused -----------------------------------------------------------------------------------------------

def test_no_declared_lineage_scores_nothing_and_writes_nothing(box, tmp_path):
    for lineages in ({}, {LINEAGE: NOW + timedelta(days=1)}):
        box.declare(lineages)
        assert box.run() == 0 and "nothing to score" in box.said[-1]
    assert not box.exports.exists() and not (box.root / SOURCE / "reports").exists()


def test_the_copies_are_of_one_day_the_newest_they_share(box):
    box.ask(0, "home")
    box.back_up("2027-02-25")
    box.back_up("2027-02-26", [SOURCE])
    box.ask(1, "home")
    box.back_up("2027-02-25", suffix="_091500")                            # the later copy of that day
    box.run(back_up=False)
    assert box.report()["backups_of"] == "2027-02-25" and box.report()["claims_stored"] == 2
    assert box.report()["copies"]["domain"]["path"].endswith("_2027-02-25_091500.db")


def test_copies_that_are_none_are_refused_before_anything_is_written(box):
    box.ask(0, "home")
    with pytest.raises(st.Refused, match="cannot be read"):
        box.run(back_up=False)
    box.back_up("2027-02-25", [SOURCE])
    box.back_up("2027-02-26", [ps.LEDGER_SOURCE])
    with pytest.raises(st.Refused, match="no day on which each of"):
        box.run(back_up=False)
    box.back_up("2027-02-26")
    copy = box.backups / SOURCE / f"{SOURCE}_2027-02-26.db"
    for suffix in ("-journal", "-wal", "-shm"):
        beside = copy.with_name(copy.name + suffix)
        beside.write_bytes(b"")
        with pytest.raises(st.Refused, match=f"it has a {suffix} file"):
            box.run(back_up=False)
        beside.unlink()
    aside = copy.rename(copy.with_name("aside.db"))
    copy.symlink_to(aside)
    with pytest.raises(st.Refused, match="is no finished backup copy"):
        box.run(back_up=False)
    copy.unlink()
    copy.write_bytes((box.backups / ps.LEDGER_SOURCE / f"{ps.LEDGER_SOURCE}_2027-02-26.db").read_bytes())
    with pytest.raises(st.Refused, match="is not a copy of the store"):
        box.run(back_up=False)
    copy.write_bytes(b"no database at all, but long enough to be read as one" * 40)
    with pytest.raises(st.Refused, match="cannot be read"):
        box.run(back_up=False)
    assert not (box.root / SOURCE / "reports").exists() and not box.exports.exists()


def test_a_held_domain_lock_refuses_the_report(box):
    box.ask(0, "home")
    with st.source_lock(SOURCE, box.root), pytest.raises(st.Refused, match="held by another process"):
        box.run()
    assert not (box.root / SOURCE / "reports").exists()


@pytest.mark.parametrize("part", ["reports", f"reports/{ELEMENT}", f"reports/{ELEMENT}/{LINEAGE}"])
def test_a_reports_folder_that_is_a_link_is_refused(box, tmp_path, part):
    box.ask(0, "home")
    link, elsewhere = box.root / SOURCE / part, box.root / SOURCE / "bench"
    link.parent.mkdir(parents=True, exist_ok=True)
    link.symlink_to(elsewhere, target_is_directory=True)
    elsewhere.mkdir()
    with pytest.raises(st.Refused, match="symlink"):
        box.run()
    assert not list(elsewhere.iterdir())


def test_a_receipt_that_cannot_be_read_is_refused(box):
    box.ask(0, "home")
    (box.root / SOURCE / "receipts" / "inferred-read_20270201T000000Z_x.json").write_text("{")
    with pytest.raises(st.Refused, match="the receipt inferred-read_20270201T000000Z_x.json .* cannot be read"):
        box.run()


def test_the_copies_are_never_written(box, monkeypatch):
    """198 item 6(ii): each is opened with mode=ro and immutable=1."""
    box.ask(0, "home")
    box.back_up()
    opened, real = [], sqlite3.connect
    monkeypatch.setattr(sqlite3, "connect", lambda path, *a, **kw: (opened.append(str(path)), real(path, *a, **kw))[1])
    def shas():
        return {p: st._sha256(p) for p in box.backups.rglob("*") if p.is_file()}
    before = shas()
    box.run(back_up=False)
    assert shas() == before
    copies = [p for p in opened if "/backups/" in p]
    assert len(copies) == 2 and all(p.startswith("file:") and p.endswith("?mode=ro&immutable=1") for p in copies)


def test_the_gate_refuses_a_lineage_with_no_report_and_a_report_that_is_none(box):
    with pytest.raises(st.Refused, match="no report of this lineage yet"):
        score.judge(ELEMENT, LINEAGE, root=box.root)
    for lineage in ("no lineage", LINEAGE.replace(ELEMENT, "another_element")):
        with pytest.raises(st.Refused, match="is no lineage of"):
            score.judge(ELEMENT, lineage, root=box.root)
    box.ask(0, "home")
    box.run()
    path = box.root / SOURCE / "reports" / ELEMENT / LINEAGE / "2027-03-01.json"
    doc = box.report()
    for body, why in (("{", "cannot be read"), *((json.dumps({**doc, **other}), "not one of this lineage")
                                                 for other in ({"kind": "x"}, {"version": 2}, {"lineage": SECOND}))):
        path.write_text(body)
        with pytest.raises(st.Refused, match=why):
            score.judge(ELEMENT, LINEAGE, root=box.root)


# ---- the commands --------------------------------------------------------------------------------------------------

def _commands(box, copy):
    return (["inferred-score", "--element", ELEMENT, "--sports-copy", str(copy), "--private-backup-dir",
             str(box.backups)], ["inferred-gate", "--element", ELEMENT, "--lineage", LINEAGE])


def test_both_commands_refuse_off_the_host(box, tmp_path):
    from cli import cli
    for argv in _commands(box, tmp_path / "copy.db"):
        r = CliRunner().invoke(cli, argv)
        assert r.exit_code == 2 and "runs on the host only" in r.output and r.output.count("REFUSED") == 1, r.output
    assert not (box.root / SOURCE / "reports").exists()


def test_the_two_commands_over_a_sports_copy(box, tonight, tmp_path, monkeypatch):     # noqa: F811
    """The whole way: a stored claim, its game's goalies in a copy of the sports database, the report, the gate."""
    from cli import cli
    from src.walters import desk_policy
    monkeypatch.setattr(desk_policy, "not_host_reason", lambda: None)
    monkeypatch.setenv("SP_PRIVATE_DIR", str(box.root))
    monkeypatch.setattr(register, "PATH", box.register)
    monkeypatch.setitem(globals(), "GOALIE", NAMES[ONE])
    box.ask(int(tonight.game_id), "home", start=FIRST)                      # the module's own START, in UTC
    monkeypatch.setitem(globals(), "GOALIE", NAMES[THREE])
    box.ask(int(tonight.game_id), "home", start=FIRST, read="MORNING", status="likely")
    box.back_up(datetime.now(UTC).date().isoformat())
    box.declare({LINEAGE: datetime(2026, 12, 1, tzinfo=UTC)})
    monkeypatch.setattr(st, "REPO", tmp_path / "checkout")                  # whose exports/ the summary is written under
    argv, judge = _commands(box, backup(tmp_path))
    r = CliRunner().invoke(cli, argv)
    assert r.exit_code == 0, r.output
    doc = box.report(day=datetime.now(UTC).date().isoformat())
    got = {c["read"]: (c["goalie_id"], c["truth_id"], c["cause"]) for c in doc["claims"]}
    assert got == {"LATE": (ONE, ONE, None), "MORNING": (THREE, ONE, None)}
    assert doc["claims"][0]["baselines"] == {"the starter of the club's last game": THREE,
                                             "the landing page's projected starter": None}
    assert not any(name.split(". ")[1] in r.output + json.dumps(doc) for name in NAMES.values())
    g = CliRunner().invoke(cli, judge)
    assert g.exit_code == 0 and g.output.strip() in r.output and "stated, LATE | NOT YET | 1 of 4" in g.output
    none = CliRunner().invoke(cli, [*judge[:-1], SECOND])
    assert none.exit_code == 2 and "REFUSED: inferred-gate: there is no report of this lineage yet" in none.output
    kept = tmp_path / "checkout" / "exports" / "inferred" / f"{ELEMENT}.md"
    assert kept.read_text(encoding="utf-8").strip() == g.output.strip()
    (kept.parent / kept.name).unlink()
    kept.mkdir()                                                            # the summary cannot be put there
    again = CliRunner().invoke(cli, argv)
    assert again.exit_code == 2 and "REFUSED: inferred-score: " in again.output and "kept the report of" in again.output


def test_no_unit_timer_or_chain_names_the_score_or_the_gate():
    """634 item 5 names no timer for it, and nothing starts it but a hand."""
    files = [p for p in sorted((st.REPO / "deploy").rglob("*")) if p.is_file() and "__pycache__" not in p.parts]
    assert len(files) > 60
    for name in (b"inferred-score", b"inferred-gate"):
        assert [str(p) for p in files if name in p.read_bytes()] == []
