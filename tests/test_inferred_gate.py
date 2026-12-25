"""THE PILOT'S GATE (inferred-layer PR 3; ARCHITECT 2026-12-03, addendum 634 item 4; docs/specs/inferred-layer.md
sections 7.3 and 7.4): src/private/gate.py on made-up counts, and docs/inferred/register.json against the ruling's words.

Pins: every number of the register; the two reads the reader makes; what the sample is and where it stops; the margin,
the calibration and the guard at their very edges, in counts; the four verdicts; and that no number has a default."""
import json
import re
from datetime import datetime, timedelta, timezone
from fractions import Fraction

import pytest

from src.private import call, domains, gate, register, summary, writer
from src.private import store as st

ELEMENT = "nhl_starting_goalie"
ENTRY = register.element(ELEMENT)
NUMBERS = gate.Numbers.of(ENTRY)
SPEC = (st.REPO / "docs" / "specs" / "inferred-layer.md").read_text(encoding="utf-8")
A, B = "baseline one", "baseline two"


def claims(right=0, wrong=0, unscored=0, confidence=0.75, cause="ambiguous", baselines=None):
    """So many settled claims, right ones first; `baselines` is what each scored one carries."""
    baselines = {A: False} if baselines is None else baselines
    return [gate.Settled(None, n < right, confidence, baselines) for n in range(right + wrong)] \
        + [gate.Settled(cause, None, confidence, {}) for _ in range(unscored)]


def stratum(settled, closed=False, numbers=NUMBERS):
    taken, reached = gate.first(settled, numbers)
    return {"sample": {"reached": reached, "ended_on": "2027-03-01" if reached or closed else None,
                       **gate.tally(taken, numbers)}}


def judged(settled, closed=False):
    return gate.verdict(stratum(settled, closed), NUMBERS)


# ---- the register ------------------------------------------------------------------------------------------------

def test_the_register_holds_item_4s_numbers_and_they_do_not_move():
    """634 item 4: "These do not move." Every number, and the words it stands in in the ruling as the spec quotes it."""
    assert ENTRY == {
        "ruling": "ARCHITECT 2026-12-03, addendum 634 item 4", "season": "2026-27",
        "status_words": ["likely", "stated"], "reads": {"MORNING": [720, 240], "LATE": [120, 45]}, "sample": 300,
        "margin": 0.1, "baseline_claims": 200, "band_edges": [0.5, 0.6, 0.7, 0.8, 0.9], "band_claims": 40,
        "band_tolerance": 0.1, "unscored_limit": 0.15}
    ruled = " ".join(re.sub(r"(?m)^> ?", "", SPEC).split())
    for words in ("THE STATUS WORDS OF THE PILOT: likely and stated", "MORNING, from 12 hours to 4 hours before; LATE, "
                  "from 120 minutes to 45 minutes before", "the stratum's FIRST 300 scored claims by fetch time",
                  "has a value on 200 or more of the 300", "is 0.100 or more", "under 0.5, then 0.5, 0.6, 0.7 and 0.8 "
                  "each a tenth wide, then 0.9 to 1.0", "In every band holding 40 or more of the 300",
                  "within 0.100 of the band's mean confidence", "more than 15 in 100",
                  "when the 2026-27 regular season ends"):
        assert words in ruled, words


def test_the_registers_words_and_reads_are_the_ones_the_reader_writes():
    assert NUMBERS.status_words == writer.PILOT_STATUS_WORDS
    assert {name: tuple(timedelta(minutes=m) for m in ends) for name, ends in NUMBERS.reads.items()} == call.BUCKETS
    start = datetime(2027, 2, 3, 0, 0, tzinfo=timezone.utc)
    for minutes in range(0, 13 * 60):
        at = start - timedelta(minutes=minutes)
        assert NUMBERS.read(at, start) == call.bucket(at, start), minutes


def test_no_lineage_is_declared_and_no_domain_is_listed():
    """634 item 4(i) and 753 item 6: a start is written by the architect's addendum, and the list ships empty."""
    assert json.loads(register.PATH.read_text(encoding="utf-8"))["lineages"] == {}
    assert register.lineages(ELEMENT) == ()
    assert json.loads(domains.PATH.read_text(encoding="utf-8"))["domains"] == []


def test_the_declared_lineages_are_the_elements_own_with_a_start(tmp_path):
    theirs = f"another_element|example_news|m|{'a' * 64}|1"
    key = f"{ELEMENT}|example_news|m|{'a' * 64}|1"
    path = tmp_path / "register.json"
    path.write_text(json.dumps({"version": 1, "elements": {ELEMENT: ENTRY}, "lineages": {
        theirs: {"declared_start": "2027-02-01T12:00:00+00:00"},
        key.replace("|m|", "|n|"): {"declared_start": None}, key: {"declared_start": "2027-02-01T12:00:00+00:00"}}}))
    assert register.lineages(ELEMENT, path) == ((key, "example_news", "2027-02-01T12:00:00Z"),)


@pytest.mark.parametrize("name", [k for k in ENTRY if k != "ruling"])
def test_a_missing_number_is_refused_and_has_no_default(name):
    with pytest.raises(st.Refused):
        gate.Numbers.of({k: v for k, v in ENTRY.items() if k != name})


@pytest.mark.parametrize("over", [
    {"sample": 0}, {"sample": 300.0}, {"sample": True}, {"margin": 0}, {"margin": 1}, {"margin": float("nan")},
    {"margin": "0.1"}, {"band_claims": -1}, {"unscored_limit": 15}, {"band_edges": [0.6, 0.5]},
    {"band_edges": [0.5, 0.5]}, {"band_edges": []}, {"band_edges": [0, 0.5]}, {"band_edges": [0.5, 1.0]},
    {"reads": {"LATE": [45, 120]}}, {"reads": {"LATE": [120]}}, {"reads": {"LATE": [60, 60]}},
    {"reads": {"LATE": [120, -5]}}, {"reads": {"LATE": [120.0, 20]}}, {"band_edges": [0.0, 0.5]}, {"reads": {}}, {"status_words": []}, {"season": ""}])
def test_a_number_that_is_not_one_is_refused(over):
    with pytest.raises(st.Refused):
        gate.Numbers.of({**ENTRY, **over})


# ---- the bands -----------------------------------------------------------------------------------------------------

def test_the_six_bands_and_which_one_an_edge_is_in():
    assert NUMBERS.bands() == ["under 0.5", "0.5 to 0.6", "0.6 to 0.7", "0.7 to 0.8", "0.8 to 0.9", "0.9 to 1"]
    for confidence, band in ((0, 0), (0.49999, 0), (0.5, 1), (0.6, 2), (0.7, 3), (0.8, 4), (0.8999, 4), (0.9, 5), (1, 5),
                             (1.0, 5)):
        assert NUMBERS.band(confidence) == band, confidence


def test_a_bands_confidence_is_summed_as_it_was_written():
    """0.1 ten times is 1.0, which binary floats do not add up to."""
    bands = gate.tally(claims(right=10, confidence=0.1), NUMBERS)["bands"]
    assert bands[0] == {"band": "under 0.5", "scored": 10, "matches": 10, "confidence": "1.0"}


# ---- the sample ----------------------------------------------------------------------------------------------------

def test_the_sample_is_the_first_300_scored_and_what_was_unscored_before_them():
    settled = claims(unscored=5) + claims(right=200, wrong=99) + claims(unscored=7) + claims(right=1) \
        + claims(unscored=50) + claims(wrong=80)
    taken, reached = gate.first(settled, NUMBERS)
    assert reached and len(taken) == 5 + 299 + 7 + 1
    counts = gate.tally(taken, NUMBERS)
    assert (counts["scored"], counts["matches"], counts["unscored"]) == (300, 201, {"ambiguous": 12})


def test_the_sample_is_not_read_past_a_claim_that_waits_for_its_game():
    """The one that waits was made first, so its answer belongs before the rest."""
    settled = claims(right=100) + [None] + claims(right=400)
    assert gate.first(settled, NUMBERS) == (settled[:100], False)
    s = stratum(settled)
    assert s["sample"]["scored"] == 100 and gate.verdict(s, NUMBERS).word == "NOT YET"


# ---- the four verdicts ---------------------------------------------------------------------------------------------

GOOD = dict(right=225, wrong=75, confidence=0.75)      # a share of 0.750, and a confidence that says so


def test_a_stratum_that_holds_all_three_passes():
    assert judged(claims(**GOOD)) == gate.Verdict("PASS")


def test_under_300_it_is_not_yet_and_not_reached_once_it_is_closed():
    short = claims(right=224, wrong=75)
    assert judged(short).word == "NOT YET"
    assert judged(short, closed=True) == judged([], closed=True) == gate.Verdict("NOT REACHED")
    assert judged(claims(**GOOD), closed=True).word == "PASS"                      # a finished sample stays judged


@pytest.mark.parametrize("baseline_right, word", [(194, "PASS"), (195, "PASS"), (196, "FAIL"), (225, "FAIL")])
def test_the_margin_is_a_tenth_or_more_in_counts(baseline_right, word):
    """225 of 300 against 195 is 30 in 300, a tenth and no less: 634 item 4(e)'s "0.100 or more"."""
    settled = [gate.Settled(None, n < 225, 0.75, {A: n < baseline_right}) for n in range(300)]
    v = judged(settled)
    assert v.word == word and len(v.causes) == (word == "FAIL")


def test_equal_shares_are_a_rejection():
    settled = [gate.Settled(None, n < 225, 0.75, {A: n < 225}) for n in range(300)]
    assert judged(settled).causes == (f"not 0.1 better than {A}: 225 of 300 against its 225",)


def test_each_baseline_is_met_on_the_claims_where_it_has_a_value():
    """One with 200 values is judged on those 200; one with 199 is not judged at all, however good it was."""
    def settled(values):
        return [gate.Settled(None, n < 225, 0.75, {A: False, B: True if n >= 300 - values else None})
                for n in range(300)]
    assert judged(settled(199)).word == "PASS"
    v = judged(settled(200))                           # of its 200 claims 125 are right, and it named all 200
    assert v.causes == (f"not 0.1 better than {B}: 125 of 200 against its 200",)


@pytest.mark.parametrize("ahead, word", [(20, "PASS"), (19, "FAIL")])
def test_the_margin_is_a_share_of_the_claims_the_baseline_has(ahead, word):
    """20 better on 200 is the tenth, though it is less than a tenth of the 300."""
    assert judged([gate.Settled(None, n < 225, 0.75, {A: n < 200 - ahead if n < 200 else None})
                   for n in range(300)]).word == word


def test_no_baseline_with_200_values_is_no_pass():
    v = judged(claims(**GOOD, baselines={A: None}))
    assert (v.word, v.causes) == ("FAIL", ("no baseline has a value on 200 of the 300",))
    assert judged(claims(**GOOD, baselines={})).word == "FAIL"


@pytest.mark.parametrize("confidence, word", [(0.75, "PASS"), (0.65, "PASS"), (0.85, "PASS"), (0.64, "FAIL"),
                                              (0.86, "FAIL"), (0.8500001, "FAIL")])
def test_a_band_of_40_or_more_is_within_a_tenth_of_what_it_stated(confidence, word):
    v = judged(claims(right=225, wrong=75, confidence=confidence))
    assert v.word == word
    if word == "FAIL":
        assert len(v.causes) == 1 and "225 of 300 right" in v.causes[0]


@pytest.mark.parametrize("n, word", [(39, "PASS"), (40, "FAIL")])
def test_a_band_under_40_is_not_judged(n, word):
    settled = claims(wrong=n, confidence=0.95) + claims(right=200, wrong=100 - n, confidence=0.75)
    assert judged(settled).word == word


@pytest.mark.parametrize("unscored, word", [(52, "PASS"), (53, "FAIL")])
def test_the_guard_is_more_than_15_in_100_up_to_the_300th(unscored, word):
    """52 of 352 is under 15 in 100, 53 of 353 over it. What comes after the 300th scored claim is not in it."""
    v = judged(claims(unscored=unscored) + claims(**GOOD) + claims(unscored=400))
    assert v.word == word
    if word == "FAIL":
        assert v.causes == ("too many claims nobody could score: 53 of 353 (ambiguous 53)",)


def test_the_guard_adds_its_causes_up():
    v = judged(claims(unscored=27, cause="ambiguous") + claims(unscored=26, cause="not in the pool") + claims(**GOOD))
    assert v.causes == ("too many claims nobody could score: 53 of 353 (ambiguous 27, not in the pool 26)",)


def test_the_guard_at_exactly_15_in_100_holds():
    numbers = gate.Numbers.of({**ENTRY, "sample": 17, "baseline_claims": 10})
    s = stratum(claims(unscored=3) + claims(right=13, wrong=4), numbers=numbers)
    assert Fraction(3, 20) == numbers.unscored_limit and gate.verdict(s, numbers).word == "PASS"


def test_every_cause_of_a_fail_is_said():
    settled = claims(unscored=60) + claims(right=100, wrong=200, confidence=0.95, baselines={A: True, B: True})
    v = judged(settled)
    assert v.word == "FAIL" and [c.split(":")[0] for c in v.causes] == [
        "too many claims nobody could score", f"not 0.1 better than {A}", f"not 0.1 better than {B}",
        "the confidence 0.9 to 1 is off by more than 0.1"]


def test_the_verdict_is_the_same_from_the_reports_json():
    s = stratum(claims(unscored=3) + claims(**GOOD))
    assert gate.verdict(json.loads(json.dumps(s)), NUMBERS) == gate.verdict(s, NUMBERS)
    assert summary.LABEL == "inferred, shadow, not a fact"                         # spec 8's own label
