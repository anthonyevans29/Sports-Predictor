"""F1c (#191) REGRESSION: the Python Desk (src/walters/desk_policy.py) against
the DELETED in-browser Desk's last known outputs, frozen in
tests/golden/desk_js_v1_1.json.gz (scripts/desk_golden_capture.py, pre-F1c
cockpit.html; clock and counts pinned, non-UTC browser). Row for row, every
field, floats exact. No browser.

One amendment by ruling (#181, ARCHITECT 2026-10-17, addendum 112 item 9: "a PASS row carries units 0 and class pass,
every sport; golden updated for exactly those rows"; addendum 117 item 2(a): "The stale "caution" text on the eight NHL
rows is replaced by the pass text (reason as the Desk gives it); nothing else on those rows changes."): the eight
pre-gate NHL PASS rows with edge >= 15pp read units 0 / cls "pass" where the JS wrote 0.5 / "caution", and carry neither
the big-edge caution reason nor its tag. No other field or row moved; the capture metadata is untouched (item 2(d)).
A second amendment by ruling (#1177, ARCHITECT 2026-11-28, addendum 590 item 6(a): "The golden's rows of that shape move
by this ruling and no others."): the 36 three-way HOME rows at the ladder edge (14 / 12 / 10 by seed) read the ruled
reason and tag in reasons[1] and tags[1]; no other field or row moved; the capture metadata is untouched."""
import os
import sys

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "scripts"))
import desk_battery as b  # noqa: E402

RESULTS = b.check_against_golden()


@pytest.mark.parametrize("label,n,bad", RESULTS, ids=[r[0] for r in RESULTS])
def test_python_desk_matches_the_frozen_js(label, n, bad):
    assert n > 0 and not bad, "; ".join(bad[:3])


def test_golden_is_the_pre_f1c_capture():
    g = b.load_golden()
    assert g["now"] == "2026-10-02T16:00:00Z" and g["browser_tz"] == "America/New_York"
    assert [s["seed"] for s in g["scenarios"]] == [151, 152, 153]
    assert sum(len(s["js"]["calls"]) for s in g["scenarios"]) == 810 and len(g["to_fixed"]) == 1508
