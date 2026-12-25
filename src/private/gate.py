"""
THE GATE OF ONE ELEMENT (lane inferred-layer, PR 3; ARCHITECT 2026-12-03, addendum 634 item 4; docs/specs/
inferred-layer.md sections 7.3 and 7.4): its written numbers, what a stratum's claims come to in counts, and the
verdict on them. It reads no store and no database.

- THE NUMBERS ARE THE REGISTER'S. "These do not move." (634 item 4). docs/inferred/register.json holds each one, a
  test holds that file to the ruling's words, and none has a default here: an entry that lacks one is Refused.
- COUNTS, EXACT (634 item 4(e): "Counts, exact; no rounding"). A share is compared as a fraction of two counts, and a
  confidence as the decimal it was written as. Nothing here is a rounded number but what is printed for a reader.
- THE SAMPLE is "the stratum's FIRST 300 scored claims by fetch time" (4(d)). The order is the claim's fetch time, then
  its call's reservation, then the call's id, then home before away, because one run's claims share a fetch time. The
  sample is not read past a claim that is not settled yet: its answer may still come, and would belong before the rest.
- THE VERDICT IS READ ONCE (4(d)). score.py ends a sample on the day it is reached, or on the day the stratum is closed
  without one, writes its counts into that day's report and carries them, unchanged, into every later one; so this reads
  the same counts whatever is stored afterwards.
- WHAT EACH WORD MEANS (4(h)). PASS: the margin, the calibration and the guard together. FAIL: any one of them missed,
  each cause said. NOT YET: the sample is not reached. NOT REACHED: the stratum was closed without it.
"""
from __future__ import annotations

from collections import Counter
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from decimal import Decimal
from fractions import Fraction

from src.private import store

PASS, FAIL, NOT_YET, NOT_REACHED = "PASS", "FAIL", "NOT YET", "NOT REACHED"


def exact(number) -> Fraction:
    """A written number as the fraction it was written as: 0.1 is one tenth."""
    return Fraction(repr(number))


@dataclass(frozen=True)
class Numbers:
    """One element's written gate, 634 item 4. The names are the register's."""
    season: str                                        # the one whose regular season closes a stratum: "2026-27"
    status_words: tuple[str, ...]                      # 4(a)
    reads: dict                                        # 4(b): {name: (first, last) minutes before the start}
    sample: int                                        # 4(d)
    margin: Fraction                                   # 4(e)
    baseline_claims: int                               # 4(e): on so many of the sample a baseline must have a value
    band_edges: tuple[Fraction, ...]                   # 4(f): under the first, between each two, from the last to 1
    band_claims: int                                   # 4(f)
    band_tolerance: Fraction                           # 4(f)
    unscored_limit: Fraction                           # 4(g)
    written: dict = field(repr=False, compare=False)   # the entry itself, its words too, which a report carries

    @classmethod
    def of(cls, entry: dict) -> "Numbers":
        """The register's entry, or a report's copy of it. Refused where a number is missing or is not one."""
        def share(name):
            v = entry.get(name)
            if type(v) not in (int, float) or not 0 < v < 1:
                raise store.Refused(f"the written gate's {name!r} is not a number between 0 and 1")
            return exact(v)

        def count(name):
            v = entry.get(name)
            if type(v) is not int or v < 1:
                raise store.Refused(f"the written gate's {name!r} is not a whole number of 1 or more")
            return v

        season, words, reads, edges = (entry.get(k) for k in ("season", "status_words", "reads", "band_edges"))
        if not isinstance(season, str) or not season.strip():
            raise store.Refused("the written gate names no season")
        if not isinstance(words, list) or not words or not all(isinstance(w, str) and w for w in words):
            raise store.Refused("the written gate names no status word")
        if not isinstance(reads, dict) or not reads or not all(
                isinstance(r, list) and [type(m) for m in r] == [int, int] and r[0] > r[1] >= 0
                for r in reads.values()):
            raise store.Refused("the written gate's reads are not each two whole numbers of minutes, the first larger")
        if not isinstance(edges, list) or not edges or any(type(e) is not float for e in edges) \
                or not 0 < edges[0] or sorted(set(edges)) != edges or not edges[-1] < 1:
            raise store.Refused("the written gate's band edges are not rising numbers between 0 and 1")
        return cls(season=season, status_words=tuple(words), reads={k: tuple(v) for k, v in reads.items()},
                   sample=count("sample"), margin=share("margin"), baseline_claims=count("baseline_claims"),
                   band_edges=tuple(exact(e) for e in edges), band_claims=count("band_claims"),
                   band_tolerance=share("band_tolerance"), unscored_limit=share("unscored_limit"), written=dict(entry))

    def read(self, fetched_at: datetime, start: datetime) -> str | None:
        """The read a claim fetched then falls in, both ends counted, or None: it is in no stratum (4(b))."""
        lead = start - fetched_at
        return next((name for name, (first, last) in self.reads.items()
                     if timedelta(minutes=last) <= lead <= timedelta(minutes=first)), None)

    def band(self, confidence) -> int:
        """Which band a confidence is in, from 0; an edge belongs to the band above it."""
        return sum(exact(confidence) >= edge for edge in self.band_edges)

    def bands(self) -> list[str]:
        """Each band as it is printed."""
        edges = [f"{float(e):g}" for e in self.band_edges]
        return [f"under {edges[0]}"] + [f"{a} to {b}" for a, b in zip(edges, edges[1:])] + [f"{edges[-1]} to 1"]


@dataclass(frozen=True)
class Settled:
    """One claim whose game is over: right or wrong, or the cause it cannot be scored for."""
    cause: str | None                                  # None: it is scored
    match: bool | None
    confidence: float
    baselines: dict                                    # {name: whether that baseline named the starter; None: no value}


def tally(claims, numbers: Numbers) -> dict:
    """What these settled claims come to, in counts: the report's own form (spec 7.4)."""
    claims = list(claims)
    scored = [c for c in claims if c.cause is None]
    names = sorted({name for c in scored for name in c.baselines})
    bands = [{"band": name, "scored": 0, "matches": 0, "confidence": Decimal(0)} for name in numbers.bands()]
    for c in scored:
        b = bands[numbers.band(c.confidence)]
        b["scored"] += 1
        b["matches"] += c.match
        b["confidence"] += Decimal(repr(c.confidence))
    against = {}
    for name in names:
        both = [c for c in scored if c.baselines.get(name) is not None]
        against[name] = {"scored": len(both), "matches": sum(c.match for c in both),
                         "baseline_matches": sum(c.baselines[name] for c in both)}
    return {"scored": len(scored), "matches": sum(c.match for c in scored),
            "unscored": dict(sorted(Counter(c.cause for c in claims if c.cause is not None).items())),
            "baselines": against, "bands": [{**b, "confidence": str(b["confidence"])} for b in bands]}


def first(claims, numbers: Numbers) -> tuple[list, bool]:
    """(the claims up to the sample's last scored one, whether the sample is reached). `claims` are in the sample's
    order, and each is a Settled, or None where it is not settled yet: nothing behind that one is read."""
    taken, scored = [], 0
    for c in claims:
        if c is None:
            break
        taken.append(c)
        scored += c.cause is None
        if scored == numbers.sample:
            return taken, True
    return taken, False


@dataclass(frozen=True)
class Verdict:
    word: str
    causes: tuple[str, ...] = ()                       # why it is a FAIL, each one


def _share(part: int, whole: int) -> str:
    return f"{part} of {whole}"


def verdict(stratum: dict, numbers: Numbers) -> Verdict:
    """The verdict on one stratum of a report, from its sample's counts alone."""
    s = stratum["sample"]
    if s["ended_on"] is None:
        return Verdict(NOT_YET)
    if not s["reached"]:
        return Verdict(NOT_REACHED)
    causes = []
    unscored = sum(s["unscored"].values())
    if Fraction(unscored, unscored + s["scored"]) > numbers.unscored_limit:                        # 4(g)
        why = ", ".join(f"{cause} {n}" for cause, n in s["unscored"].items())
        causes.append(f"too many claims nobody could score: {_share(unscored, unscored + s['scored'])} ({why})")
    judged = 0
    for name, b in s["baselines"].items():                                                         # 4(e)
        if b["scored"] < numbers.baseline_claims:
            continue
        judged += 1
        if Fraction(b["matches"] - b["baseline_matches"], b["scored"]) < numbers.margin:
            causes.append(f"not {float(numbers.margin):g} better than {name}: {_share(b['matches'], b['scored'])} "
                          f"against its {b['baseline_matches']}")
    if not judged:
        causes.append(f"no baseline has a value on {numbers.baseline_claims} of the {numbers.sample}")
    for b in s["bands"]:                                                                           # 4(f)
        if b["scored"] >= numbers.band_claims:
            off = Fraction(b["matches"], b["scored"]) - Fraction(Decimal(b["confidence"])) / b["scored"]
            if abs(off) > numbers.band_tolerance:
                causes.append(f"the confidence {b['band']} is off by more than {float(numbers.band_tolerance):g}: "
                              f"{_share(b['matches'], b['scored'])} right, {float(off):+.3f} from what it stated")
    return Verdict(FAIL, tuple(causes)) if causes else Verdict(PASS)
