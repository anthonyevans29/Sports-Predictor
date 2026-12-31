"""
EXPERIMENT REGISTRY + CONFIRMATION DOCTRINE (#212, ARCHITECT 2026-10-01,
external review): "experiment registry (candidate, training cutoff, scored
match ids, prior reads) + DOCTRINE: a gate pass is followed by a declared
future-confirmation window before production (NFL's two-week ratification
generalized). Existing verdicts unchanged." 2026-10-02: "the registry
records every candidate from here."

The ledger is docs/registry/experiments.json (git-tracked, reviewed in PRs;
never under data/). One entry per candidate:

  DECLARE   before any run: id, sport, lane, what it is, the declaration
            (the frozen pre-commitment doc), training cutoff, test set,
            gate, and — new doctrine — the confirmation window a pass
            must survive before production.
  RUN       once per id (a second run is REFUSED: the test set is
            evaluated once). Stores the scored match ids (a sidecar file
            under docs/registry/ids/, plus count + sha256) and the result,
            and computes PRIOR READS: every earlier run on the same test
            set or with overlapping scored ids, so a winner on a
            many-times-read test set says so.
  VERDICT   the architect's ruling, verbatim. A PASS enters the declared
            confirmation window; production follows only after it.
  CONFIRM   the window's READ, executed against the declaration's
            confirmation_plan: >= n_games future games (after the verdict,
            none from the test set), the plan's metric (and the reference's),
            the outcome COMPUTED, never stated (review on #222, 2026-10-02).

Pre-registry verdicts are seeded as recorded (ids "not recorded"); their
verdicts are unchanged and count as prior reads of their test sets.
"""
from __future__ import annotations

import hashlib
import json
import os
import re
from datetime import datetime, timezone

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
LEDGER = os.path.join(ROOT, "docs", "registry", "experiments.json")
IDS_DIR = os.path.join(ROOT, "docs", "registry", "ids")
DECLARE_FIELDS = ("id", "sport", "lane", "candidate", "declaration", "training_cutoff", "test_set",
                  "gate", "confirmation_window")


class RegistryError(RuntimeError):
    pass


def _now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def load(path: str = LEDGER) -> list[dict]:
    if not os.path.exists(path):
        return []
    with open(path) as f:
        return json.load(f)


def save(entries: list[dict], path: str = LEDGER) -> None:
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w") as f:
        json.dump(entries, f, indent=2, sort_keys=False)
        f.write("\n")


def get(eid: str, path: str = LEDGER) -> dict | None:
    return next((e for e in load(path) if e["id"] == eid), None)


PLAN_METRICS = ("log_loss",)

# RETIRED TEST SETS (DOCTRINE, ARCHITECT 2026-10-02, from the external review,
# binding): "the 2025 test season has been read 7 times. After v8 it is
# RETIRED as a test set; any later NHL candidate declares 2026-27 (as it
# accrues, >=600 games) as its test season." test_set -> (the LAST id allowed
# on it, what to declare instead). declare() and record_run() refuse anything
# else on a retired test set.
# ARCHITECT 2026-10-09, addendum 24 item 2(b) (ncaa-elo-v1r FAIL, item 1, verbatim): "The 2025 regular season is
# retired as a college test season with this run: its figures now show how to correct the candidate, and a second
# candidate scored on it would be fitted to it. A later college candidate may train on 2024 and 2025, and declares
# the 2026 regular season, as it accrues, as its test."
# ARCHITECT 2026-11-09 09:35 ET, addendum 302 (ncaa-elo-v2 FAIL), item 3, verbatim: "2026 is RETIRED as a college test
# season; NCAA is MARKET-ONLY; the 2027 candidate declares in the off-season." Put in code by addendum 309 item 6 (#901):
# "a small src PR of its own ... the entry with 302 item 3's sentence quoted, a test that a 2026 college candidate is
# refused". The key is ncaa-elo-v2's test_set exactly, as the 2025 set's is v1r's; what to declare instead is 302 item
# 3's undated step: "(2024–2026 training, the 2027 regular season the test, the same gate, the pre-check of item 2
# declared with it)".
# The 2025 set's "declare instead" pointed to 2026 (addendum 24's sentence above, kept as the history it is). ARCHITECT
# 2026-11-12 14:25 ET, addendum 358 item 6(1), verbatim: "YES — the 2025 set's "declare instead" points on to 2027: a
# refusal that sends a candidate to a retired season is wrong on its face. Change the tuple's text to the 2026 entry's
# own words for 2027". (2), verbatim: "The exact `test_set` string STANDS as the key: a declaration is my ruling, so a
# re-worded 2026 college set cannot be declared without passing me". No fuzzy key.
# ARCHITECT 2026-12-18 11:09 ET, addendum 732 item 4 Q2, verbatim: "YES, in this PR, for 2025 and for 2026: NFL_INSTEAD
# takes 731 item 1(a)'s season, "the NFL 2027 season as it accrues: regular season and postseason, preseason out, every
# game that kicks off after the declaration's stamp (addendum 731 item 1(a))"." Until then it read "the NFL test season
# that the gate-class addendum of 465 item 4(a) rules (by Friday 2026-12-18; no season is named here before it)": 731
# item 1 is that addendum (ARCHITECT 2026-12-18 09:09 ET, item 1(a), verbatim: "Q2. THE 2027 CANDIDATE's TEST SEASON IS
# THE 2027 SEASON AS IT ACCRUES: regular season and postseason, preseason out, every game that kicks off after the
# declaration's stamp. It is not 2026.").
NFL_INSTEAD = ("the NFL 2027 season as it accrues: regular season and postseason, preseason out, every game that kicks "
               "off after the declaration's stamp (addendum 731 item 1(a))")
RETIRED_TEST_SETS = {
    "NHL 2025 (2025-26 regular season; nhl_backtest TEST_SEASON, train 2024)":
        ("nhl-v8", "NHL 2026-27 regular season as it accrues (>= 600 games)"),
    "NCAA FBS 2025 regular season (CFBD both-FBS labels; warm-up 2024)":
        ("ncaa-elo-v1r", "the NCAA FBS 2027 regular season as it accrues (2024-2026 training; declared in the off-season "
                         "with its spread pre-check)"),                          # 358 item 6(1): on to 2027
    "NCAA FBS 2026 regular season as it accrues (CFBD both-FBS labels; training and warm-up 2024 and 2025)":
        ("ncaa-elo-v2", "the NCAA FBS 2027 regular season as it accrues (2024-2026 training; declared in the off-season "
                        "with its spread pre-check)"),
    # ARCHITECT 2026-11-23 13:55 ET, addendum 465 item 4(b), verbatim: "NFL 2025 IS RETIRED AS A TEST SEASON: read by
    # v1's gate run and its re-runs, the four R-track variants and v2's run; 215 item 2 said it is read once. DEV 2: it
    # is keyed into registry.RETIRED_TEST_SETS under BOTH stored test_set strings, v1's and v2's, as #901 did for
    # college 2026, with a test that a declaration naming either refuses." What to declare instead: 465 item 4(a)
    # left the candidate's test season (2026 or 2027 as it accrues) to its own gate-class addendum, which ruled 2027
    # (731 item 1(a)); the text is NFL_INSTEAD's, by 732 item 4 Q2.
    "NFL 2025 regular season + postseason (nfl-backtest's scored window; warm-up 2024, preseason excluded)":
        ("nfl-elo-v1", NFL_INSTEAD),
    "NFL 2025 regular season + postseason (285 games on the corrected stream, #775; warm-up 2024 complete, 285; "
    "preseason excluded)":
        ("nfl-elo-v2", NFL_INSTEAD),
    # ARCHITECT 2026-12-18 09:09 ET, addendum 731 item 1(c), verbatim: "Q5. 2026 IS SPENT AS A TEST SEASON, for every
    # candidate. It stays what v1's forward window reads once on 2027-02-09 (215 item 1), and it is data when the season
    # is complete." Item 1(l), verbatim: "DEV 2: one small gate-class PR: NFL 2026 keyed into RETIRED_TEST_SETS as 465
    # item 4(b) did for 2025, with a test that a declaration naming it refuses, and with v1's forward window and its one
    # read untouched." No entry stores a test_set for NFL 2026, so the key is the string the architect ruled, ARCHITECT
    # 2026-12-18 11:09 ET, addendum 732 item 4 Q1, verbatim: "YOUR STRING, EXACTLY AS YOU WROTE IT, is the key, and
    # nfl-elo-v1 is its last candidate. No entry stores a string for 2026, so no stored string exists to key; v1's
    # forward window and its one read of 2027-02-09 are untouched. A 2026 NFL test set in other words still cannot be
    # declared: a declaration is my ruling (358 item 6(2))."
    "NFL 2026 regular season + postseason (spent as a test season for every candidate, addendum 731 item 1(c))":
        ("nfl-elo-v1", NFL_INSTEAD),
    # ARCHITECT 2026-11-24 10:06 ET, addendum 499 Q4, verbatim: "MLB 2026 IS RETIRED AS A TEST SEASON, WHOLE: no 2026
    # game is a test for any MLB candidate. DEV 2: key mlb-pitchers-v1's stored test_set string into
    # registry.RETIRED_TEST_SETS, exactly, as #1095 did for the NFL, with a test that a declaration naming it refuses;
    # what to declare instead is "the MLB 2027 regular season as it accrues"." Carried by the pitcher layer's
    # retirement PR (ARCHITECT 2026-11-30, addendum 601 item 4(j): "499 Q4's key rides it or is its own").
    "MLB 2026 regular season: the games with both sides reconstructed on a live path, 1553 on the 10-31 console, "
    "frozen by id before the run (ids/mlb-pitchers-v1.cohort.txt); 2025 excluded (190 item 6)":
        ("mlb-pitchers-v1", "the MLB 2027 regular season as it accrues"),
}
# The ruling that retired each set, named in the refusal (the NHL set's is the 2026-10-02 doctrine).
RETIRED_BY = {
    "NCAA FBS 2025 regular season (CFBD both-FBS labels; warm-up 2024)": "ARCHITECT 2026-10-09, addendum 24",
    "NCAA FBS 2026 regular season as it accrues (CFBD both-FBS labels; training and warm-up 2024 and 2025)":
        "ARCHITECT 2026-11-09, addendum 302",
    "NFL 2025 regular season + postseason (nfl-backtest's scored window; warm-up 2024, preseason excluded)":
        "ARCHITECT 2026-11-23, addendum 465 item 4(b)",
    "NFL 2025 regular season + postseason (285 games on the corrected stream, #775; warm-up 2024 complete, 285; "
    "preseason excluded)":
        "ARCHITECT 2026-11-23, addendum 465 item 4(b)",
    "NFL 2026 regular season + postseason (spent as a test season for every candidate, addendum 731 item 1(c))":
        "ARCHITECT 2026-12-18, addendum 731 item 1(c)",
    "MLB 2026 regular season: the games with both sides reconstructed on a live path, 1553 on the 10-31 console, "
    "frozen by id before the run (ids/mlb-pitchers-v1.cohort.txt); 2025 excluded (190 item 6)":
        "ARCHITECT 2026-11-24, addendum 499 Q4",
}


def _retired_refusal(test_set: str, eid: str) -> str | None:
    last = RETIRED_TEST_SETS.get(test_set)
    if last and eid != last[0]:
        return (f"{test_set!r} is RETIRED as a test set ({RETIRED_BY.get(test_set, 'doctrine 2026-10-02')}; "
                f"{last[0]} was its last candidate): declare {last[1]} instead")
    return None


def check_plan(plan) -> dict:
    """The EXECUTABLE confirmation plan (review on #222, 2026-10-02): the window
    is not prose. Required: n_games (> 0) future games scored after the
    verdict, the metric (lower is better), the bar the metric must meet, and
    whether it must also beat a named reference scored on the SAME games.
    THE REFERENCE-ONLY BAR (ARCHITECT 2026-11-23, addendum 449 item 6(b); 447 item 3 C3, (c1)): `bar` may be null
    ONLY with must_beat_reference true and a named reference; the outcome is then metric < reference alone, strict
    (record_confirmation). Every other plan keeps the rule above: bar a number."""
    if not isinstance(plan, dict):
        raise RegistryError("confirmation_plan must be a dict {n_games, metric, bar, must_beat_reference, reference}")
    n, metric, bar = plan.get("n_games"), plan.get("metric"), plan.get("bar")
    if not isinstance(n, int) or isinstance(n, bool) or n <= 0:
        raise RegistryError("confirmation_plan.n_games must be a positive integer")
    if metric not in PLAN_METRICS:
        raise RegistryError(f"confirmation_plan.metric must be one of {PLAN_METRICS}")
    beat = plan.get("must_beat_reference")
    if "bar" not in plan:            # a missing bar is never a null one: today's refusal (449 admits null, not absent)
        raise RegistryError("confirmation_plan.bar must be a number (or null with must_beat_reference true and a "
                            "named reference); the plan has no bar")
    if bar is None:
        if beat is not True or not isinstance(plan.get("reference"), str) or not plan["reference"].strip():
            raise RegistryError("confirmation_plan.bar may be null only with must_beat_reference true and a named "
                                "reference (addendum 449 item 6(b): the reference is the bar)")
    elif not isinstance(bar, (int, float)) or isinstance(bar, bool):
        raise RegistryError("confirmation_plan.bar must be a number (or null with must_beat_reference true and a "
                            "named reference)")
    if not isinstance(beat, bool):
        raise RegistryError("confirmation_plan.must_beat_reference must be true or false")
    if beat and not plan.get("reference"):
        raise RegistryError("confirmation_plan.reference must name the reference model")
    return {"n_games": n, "metric": metric, "bar": None if bar is None else float(bar), "must_beat_reference": beat,
            "reference": plan.get("reference")}


def declare(entry: dict, path: str = LEDGER) -> dict:
    """Record a candidate BEFORE its run. Every DECLARE_FIELDS key is
    required; the confirmation window is required by doctrine, as prose AND
    as an executable confirmation_plan (check_plan)."""
    missing = [k for k in DECLARE_FIELDS if not entry.get(k)]
    if missing:
        raise RegistryError(f"declaration incomplete: {', '.join(missing)}")
    plan = check_plan(entry.get("confirmation_plan"))
    why = _retired_refusal(entry["test_set"], entry["id"])
    if why:
        raise RegistryError(why)
    entries = load(path)
    if any(e["id"] == entry["id"] for e in entries):
        raise RegistryError(f"{entry['id']} is already declared")
    e = {**{k: entry[k] for k in DECLARE_FIELDS}, "confirmation_plan": plan,
         "declared_at": entry.get("declared_at") or _now(),
         "status": "declared", "run": None, "verdict": None}
    entries.append(e)
    save(entries, path)
    return e


def _ids_sha(ids: list[int]) -> str:
    return hashlib.sha256(",".join(str(i) for i in sorted(ids)).encode()).hexdigest()


def _ids_of(e: dict, ids_dir: str) -> set[int] | None:
    run = e.get("run") or {}
    f = run.get("ids_file")
    if not f:
        return None
    p = os.path.join(ids_dir, os.path.basename(f))
    if not os.path.exists(p):
        return None
    with open(p) as fh:
        return {int(x) for x in fh.read().split()}


def prior_reads(test_set: str, scored_ids: list[int] | None, before_id: str | None = None,
                path: str = LEDGER, ids_dir: str = IDS_DIR) -> list[dict]:
    """Earlier RUN entries that read the same test set, or whose recorded
    scored ids overlap these. Each: id, candidate, run date, why, overlap."""
    want = set(scored_ids or ())
    out = []
    for e in load(path):
        if e["id"] == before_id:
            break
        if not e.get("run"):
            continue
        same = e.get("test_set") == test_set
        theirs = _ids_of(e, ids_dir)
        overlap = len(want & theirs) if (want and theirs) else None
        if same or overlap:
            out.append({"id": e["id"], "candidate": e["candidate"], "run_at": e["run"].get("run_at"),
                        "why": "same test set" if same else "overlapping scored ids",
                        "overlap": overlap})
    return out


def record_run(eid: str, scored_ids: list[int], result: dict, path: str = LEDGER,
               ids_dir: str = IDS_DIR) -> dict:
    """The ONE run of a declared candidate: scored ids + result + prior reads.
    A second run of the same id is refused (the test set is read once)."""
    entries = load(path)
    e = next((x for x in entries if x["id"] == eid), None)
    if e is None:
        raise RegistryError(f"{eid} was never declared: declare it (frozen) before any run")
    if e.get("run"):
        raise RegistryError(f"{eid} already ran at {e['run'].get('run_at')}: the test set is evaluated once")
    why = _retired_refusal(e["test_set"], eid)
    if why:
        raise RegistryError(why)
    ids = sorted(set(int(i) for i in scored_ids))
    os.makedirs(ids_dir, exist_ok=True)
    fname = f"{eid}.txt"
    with open(os.path.join(ids_dir, fname), "w") as f:
        f.write("\n".join(str(i) for i in ids) + "\n")
    reads = prior_reads(e["test_set"], ids, before_id=eid, path=path, ids_dir=ids_dir)
    e["run"] = {"run_at": _now(), "n_scored": len(ids), "ids_sha256": _ids_sha(ids),
                "ids_file": f"docs/registry/ids/{fname}", "result": result,
                "prior_reads": reads, "prior_read_count": len(reads)}
    e["status"] = "run"
    save(entries, path)
    return e


def record_verdict(eid: str, verdict: str, ruling: str, path: str = LEDGER) -> dict:
    """The architect's verdict, verbatim. PASS -> status "confirming": the
    declared confirmation window runs before production (doctrine)."""
    v = verdict.upper()
    if v not in ("PASS", "FAIL", "REJECT", "WITHDRAWN"):
        raise RegistryError(f"unknown verdict {verdict!r}")
    entries = load(path)
    e = next((x for x in entries if x["id"] == eid), None)
    if e is None or not e.get("run"):
        raise RegistryError(f"{eid}: no run recorded — a verdict needs a run")
    e["verdict"] = {"verdict": v, "ruling": ruling, "at": _now()}
    e["status"] = "confirming" if v == "PASS" else "closed"
    save(entries, path)
    return e


# A LIVE MODEL'S CERTIFICATION (ARCHITECT 2026-11-02 10:15 ET, addendum 214 item 4(b), verbatim in part: "nfl_elo_v1's
# entry gets the regression line verbatim (stream 676, the 70–80% band 7.7pp, #775 issuecomment-6580087145) and the
# state "UNCERTIFIED — shadow, confirmation window (addendum 214 item 3)", with the window's definition and bar written
# in."). An entry naming the model a predict path writes (`model_version`, the code's own id for it) whose
# `certification` starts with UNCERTIFIED withholds that model: it is no model of record, and no production. Addendum 217
# item 5: "the tile reads the registry" (deploy/hosting/coverage_map.model_status reads uncertified_live, with the
# closing family since addendum 746 item 2(b)).
UNCERTIFIED = "UNCERTIFIED"


def uncertified(e: dict) -> bool:
    """True when the entry's certification withholds its model (the state starts with UNCERTIFIED)."""
    return isinstance(e, dict) and str(e.get("certification") or "").startswith(UNCERTIFIED)


def uncertified_live(model_version: str, entries, family: str | None = None) -> dict | None:
    """The registry entry that withholds `model_version` (the id a predict path writes, e.g. nfl_predict.MODEL_VERSION),
    or None: the first entry whose `model_version` is that id and whose certification is UNCERTIFIED. `family` (a closing
    family: SOCCER, MLB, NFL) also requires the entry's `family` to be it, OR the entry to carry no `family` at all: an
    UNCERTIFIED entry naming the version whose family is not recorded still withholds (law 4: an unknown never reads
    certified; registry.declare writes no `family`). None or empty keeps the bare match on the version alone, which no
    caller reads now: coverage_map.model_status passes the closing family (ARCHITECT 2026-12-21 14:44 ET, addendum 746
    item 2(b), verbatim in part: "THE COVERAGE TILE's MATCH ON A BARE VERSION: pass the family [...] A version string is
    not unique across families"), as certification_of does. Either way the conservative direction: an entry with no
    family recorded withholds under every family."""
    return next((e for e in entries if isinstance(e, dict) and model_version
                 and e.get("model_version") == model_version
                 and (not family or e.get("family") in (family, None)) and uncertified(e)), None)


# THE LOOKUP IS KEYED BY FAMILY AND VERSION (ARCHITECT 2026-11-08 16:25 ET, addendum 299 item 3(a), verbatim in part:
# "the registry lookup is keyed by FAMILY and version, never by the bare version string: the closing file's family
# (SOCCER, MLB, NFL) is in hand at render time; [...] `certification_of(family, model_version)` resolves them; a lookup
# without the family stays "unread"."). A bare version names no model: soccer's v22 and an MLB v22 are different models.
NO_FAMILY_WHY = "no family given: a bare version string is not a lookup (addendum 299 item 3(a))"


def certification_of(family: str, model_version: str, *, path: str | None = None) -> tuple[str, str]:
    """A live model's certification as the registry reads it now, keyed by its closing FAMILY (SOCCER, MLB, NFL: an
    entry's `family`) AND its `model_version` (the bare id the rows carry), never by the version alone (addendum 299
    item 3(a)): ("uncertified", the withholding entry's id) when uncertified_live finds it for that family;
    ("certified", the entry's id) only when an entry of that family naming `model_version` is there and none withholds
    it; ("unread", why) when no family is given (NO_FAMILY_WHY), when the file is not there or cannot be read, is not a
    list, or holds no entry for that family and version (law 4: a certification that was not read is never judged
    certified, and a missing entry is not a certification, as production_allowed refuses an id the registry lacks).
    `path` (keyword only: a path passed by position can never land in a version) None reads LEDGER at call time.
    Read-only. First used by addendum 217 item 4 (#446's "would-be PLAY (uncertified, unstaked)" line)."""
    state, ident, _entry = _certification_read(family, model_version, path=path)
    return state, ident


def _certification_read(family: str, model_version: str, *, path: str | None = None) -> tuple[str, str, dict | None]:
    """certification_of's one read of the registry and its judgment, with the entry it judged by: (state, id or why,
    entry). The entry is the withholding one for "uncertified", the named one for "certified", None for "unread". The
    file is read ONCE, so a caller that also needs the entry's own text takes it from the same list the state came from
    (addendum 610 item 2 Q8: a registry replaced between two reads must never pair one copy's state with another's
    text). Read-only; `path` None reads LEDGER at call time."""
    if not (isinstance(family, str) and family):
        return "unread", NO_FAMILY_WHY, None
    p = path or LEDGER
    try:
        if not os.path.exists(p):
            return "unread", f"no registry file at {p}", None
        entries = load(p)
    except (OSError, ValueError) as e:
        return "unread", f"the registry cannot be read: {type(e).__name__}", None
    if not isinstance(entries, list):
        return "unread", "the registry is not a list of entries", None
    held = uncertified_live(model_version, entries, family=family)
    if held:
        return "uncertified", str(held.get("id") or "?"), held
    named = next((e for e in entries if isinstance(e, dict) and model_version and e.get("family") == family
                  and e.get("model_version") == model_version), None)
    if named is None:
        return "unread", f"no registry entry for {family} {model_version}", None
    return "certified", str(named.get("id") or "?"), named


# THE GRADED RECORDS' HEADER (ARCHITECT 2026-11-23 18:36 ET, addendum 483 item 5(a), verbatim in part: "as a header
# line and not per game, the three graded records (the nfl-grade console, the export-nfl-results file with one
# top-level field, the results-tally NFL section). The header says since when, from the entry's own certification text,
# so a game called while v1 stood certified is not relabelled."). The certification field names its addendum and no
# date; the entry's certification_note opens with the architect's stamp. The stamp is read only when its addendum is the
# one the certification field cites, so a note about some other ruling is never taken for the date (law 4: a since that
# was not read is said so, never guessed).
# NO RECORD SAYS IT "STOOD CERTIFIED" (ARCHITECT 2026-12-21 09:52 ET, addendum 744 item 3(c), verbatim in part: "For an
# uncertified entry with a date, certification_header ends "a game called before then was called while it stood
# certified". That is true of nfl_elo_v1 and false of v2. The entry carries one more key, never_certified, value true,
# and for such an entry the header ends "no certification of it is on record before then". A test pins both endings.").
# The key is read strictly (`is True`): anything else, absent, false or a string, keeps the first ending as before, so
# every header written today stays byte for byte (law 4's direction: a claim of "never certified" is made only by the
# entry that says so in the form the ruling gave).
_NOTE_STAMP = re.compile(r"^ARCHITECT (\d{4}-\d{2}-\d{2} \d{2}:\d{2} ET), addendum (\d+)\b")
_CITED = re.compile(r"\baddendum (\d+)\b")
SINCE_NOT_READ = "since: not read"
STOOD_CERTIFIED = "a game called before then was called while it stood certified"
NEVER_CERTIFIED = "no certification of it is on record before then"


def certification_since(entry: dict) -> str | None:
    """The date the entry's certification took effect, from its own certification text: the opening stamp of
    `certification_note` ("ARCHITECT 2026-11-02 10:15 ET, addendum 214 ...") when that addendum is the one the
    `certification` field cites. None when either is absent, unparsed, or the two name different addenda (law 4)."""
    if not isinstance(entry, dict):
        return None
    cert, note = entry.get("certification"), entry.get("certification_note")
    if not (isinstance(cert, str) and isinstance(note, str)):
        return None
    stamp, cited = _NOTE_STAMP.match(note), _CITED.search(cert)
    if not (stamp and cited and stamp.group(2) == cited.group(1)):
        return None
    return stamp.group(1)


def certification_header(family: str, model_version: str, *, path: str | None = None) -> dict:
    """The one header line of a graded record (addendum 483 item 5(a)), and its parts, as the registry reads them now:
    {"state", "registry_id", "text", "since", "header"}. `state` is certification_of's (certified, uncertified,
    unread). An uncertified header carries the entry's own certification text, its id and since when, so a game called
    before that date reads as called while the model stood certified (STOOD_CERTIFIED); when the entry's
    `never_certified` is True (strictly; addendum 744 item 3(c)) the ending is NEVER_CERTIFIED instead, "no
    certification of it is on record before then", and the "since" part stays. The dict keeps its five keys either way.
    A certified one says certified and its id; an unread one says "certification not read" and why (law 4: never
    judged certified). Never raises: a failed read is unread. Read-only; `path` None reads LEDGER at call time."""
    mv = model_version or "model version not stored"
    try:
        # ONE read (addendum 610 item 2 Q8): the state, the entry, its text and its date all come from the same list.
        state, ident, entry = _certification_read(family, model_version, path=path)
    except Exception as e:                                       # noqa: BLE001  (a header, never the record's failure)
        state, ident, entry = "unread", type(e).__name__, None
    out = {"state": state, "registry_id": None, "text": None, "since": None, "header": ""}
    if state == "unread":
        out["header"] = f"{mv} — certification not read ({ident})"
        return out
    out["registry_id"] = ident
    if state == "certified":
        out["header"] = f"{mv} — certified (registry {ident})"
        return out
    text = entry.get("certification") if isinstance(entry, dict) else None
    out["text"] = text if isinstance(text, str) and text else None
    out["since"] = certification_since(entry) if entry else None
    head = f"{mv} — {out['text'] or 'UNCERTIFIED'} (registry {ident})"
    ending = NEVER_CERTIFIED if isinstance(entry, dict) and entry.get("never_certified") is True else STOOD_CERTIFIED
    out["header"] = f"{head}, since {out['since']}; {ending}" if out["since"] else f"{head}, {SINCE_NOT_READ}"
    return out


def production_allowed(eid: str, path: str = LEDGER) -> tuple[bool, str]:
    """Doctrine check: production only after a PASS AND a completed
    confirmation (recorded with record_confirmation). An UNCERTIFIED
    certification (addendum 214 item 4(b)) refuses whatever else the entry holds."""
    e = get(eid, path)
    if e is None:
        return False, "not in the registry"
    if uncertified(e):
        return False, f"certification {e['certification']}"
    if not e.get("verdict") or e["verdict"]["verdict"] != "PASS":
        return False, "no PASS verdict"
    c = e.get("confirmation")
    if not c:
        return False, f"PASS, confirmation window open ({e['confirmation_window']})"
    if c.get("outcome") == "CONFIRMED" and not (c.get("n_scored") and c.get("ids_sha256") and c.get("result")):
        return False, "confirmation record incomplete (no scored ids / result)"
    return (c["outcome"] == "CONFIRMED"), f"confirmation {c['outcome']}"


# ARCHITECT 2026-10-02: "unscoreable is the criterion, not the status label;
# record the raw code as reason." A release needs evidence that the fixture
# can NEVER be scored: stored as cancelled, or finished without a scoreable
# result. A postponed / scheduled / live fixture is never released.
# "stale_orphan": ARCHITECT 2026-10-08, addendum 16 item 1 (#373, 4223907740, verbatim): a cohort fixture that later
# becomes STALE_ORPHAN "will never have a result. It is released and replaced like a cancelled fixture, reason
# STALE_ORPHAN." Only soccer-expansion-confirm offers such a release; intl-elo-v2's rule never yields one.
RELEASABLE_STATUSES = ("cancelled", "finished", "stale_orphan")


def frozen_cohort(e: dict, ids_dir: str | None = None) -> list[int] | None:
    """The FROZEN confirmation cohort's EFFECTIVE ids: the frozen file
    (verified against its sha256) with every recorded substitution applied
    (released out, replacement in). None when no cohort was frozen. A
    tampered or missing file refuses."""
    c = e.get("confirmation_cohort")
    if not c:
        return None
    ids = set(_frozen_base(e, c, ids_dir))
    for sub in c.get("substitutions") or []:
        ids.discard(int(sub["released"]))
        ids.add(int(sub["replacement"]))
    return sorted(ids)


def _frozen_base(e: dict, c: dict, ids_dir: str | None) -> list[int]:
    ids_dir = ids_dir or IDS_DIR
    p = os.path.join(ids_dir, os.path.basename(c["ids_file"]))
    if not os.path.exists(p):
        raise RegistryError(f"{e['id']}: frozen cohort file {c['ids_file']} is missing")
    with open(p) as fh:
        ids = sorted(int(x) for x in fh.read().split())
    if _ids_sha(ids) != c["ids_sha256"] or len(ids) != c["n"]:
        raise RegistryError(f"{e['id']}: frozen cohort file does not match its sha256/count — refused")
    return ids


def substitute_cohort_fixture(eid: str, released: int, replacement: int, reason: str, evidence: dict,
                              path: str = LEDGER, ids_dir: str = IDS_DIR) -> dict:
    """ARCHITECT 2026-10-02: "CANCELLED/ABANDONED games in the frozen 60 are
    RELEASED and replaced by the next eligible fixture after the cohort (61st,
    62nd …), recorded as a substitution with reason; a merely postponed game
    stays in the cohort until it is played or cancelled; never a swap of a
    scheduled-but-unplayed game." And: "AWD/WO (forfeit, walkover) games are
    RELEASED and substituted exactly like cancelled/abandoned — unscoreable is
    the criterion, not the status label; record the raw code as reason." The
    registry checks the bookkeeping (the released id is in the effective
    cohort, the replacement is new, never released before and not from the
    test set; the reason is the provider's raw code; the evidence shows a
    cancelled or finished fixture marked unscoreable); the caller
    (intl-elo-confirm --substitute) checks the stored rows and picks the
    replacement in order."""
    entries = load(path)
    e = next((x for x in entries if x["id"] == eid), None)
    if e is None or e.get("status") != "confirming":
        raise RegistryError(f"{eid} is not in a confirmation window (needs a PASS verdict)")
    c = e.get("confirmation_cohort")
    if not c:
        raise RegistryError(f"{eid}: no frozen cohort to substitute in — freeze it first")
    if not evidence or not evidence.get("status"):
        raise RegistryError(f"{eid}: a substitution records its evidence (the stored status)")
    if evidence["status"] not in RELEASABLE_STATUSES or evidence.get("unscoreable") is not True:
        raise RegistryError(f"{eid}: a cohort fixture is released only when it can never be scored (cancelled, or "
                            f"finished without a scoreable result); got status {evidence['status']!r} — a postponed "
                            "or unplayed game stays")
    if not reason or not str(reason).strip():
        raise RegistryError(f"{eid}: the reason is the provider's raw status code")
    released, replacement = int(released), int(replacement)
    effective = set(frozen_cohort(e, ids_dir))
    ever_out = {int(s["released"]) for s in c.get("substitutions") or []}
    if released not in effective:
        raise RegistryError(f"{eid}: fixture {released} is not in the effective cohort")
    if replacement in effective or replacement in ever_out:
        raise RegistryError(f"{eid}: fixture {replacement} is already in the cohort or was released from it")
    if replacement in (_ids_of(e, ids_dir) or set()):
        raise RegistryError(f"{eid}: fixture {replacement} was in the scored test set — not a future game")
    c.setdefault("substitutions", []).append({"released": released, "replacement": replacement,
                                              "reason": reason, "evidence": evidence, "at": _now()})
    save(entries, path)
    return e


def freeze_confirmation_cohort(eid: str, cohort_ids: list[int], basis: dict,
                               path: str = LEDGER, ids_dir: str = IDS_DIR, no_fetch: bool = False,
                               echo=None) -> dict:
    """FREEZE the confirmation cohort (review on #248, 2026-10-02): the first
    n_games ELIGIBLE fixture ids, chosen independently of result availability,
    fixed once. A later confirmation must score exactly this set; a pending or
    missing label leaves it incomplete, never admits a replacement. Refused
    outside a window, when already frozen, unless exactly n_games distinct ids,
    or when any id was in the scored test set, and (#329 RULED 2026-10-08) when the cross-ref guard finds a
    cohort, run record or reservation for `eid` on any ref the clone knows that this tree does not hold."""
    entries = load(path)
    e = next((x for x in entries if x["id"] == eid), None)
    if e is None or e.get("status") != "confirming":
        raise RegistryError(f"{eid} is not in a confirmation window (needs a PASS verdict)")
    plan = e.get("confirmation_plan")
    if not plan:
        raise RegistryError(f"{eid} has no executable confirmation_plan")
    if e.get("confirmation_cohort"):
        raise RegistryError(f"{eid}: the confirmation cohort is already frozen ({e['confirmation_cohort']['ids_sha256'][:12]}…)"
                            " — a frozen cohort never changes")
    ids = sorted(set(int(i) for i in cohort_ids))
    if len(ids) != plan["n_games"] or len(ids) != len(cohort_ids):
        raise RegistryError(f"{eid}: a cohort is exactly {plan['n_games']} distinct fixtures (got {len(cohort_ids)}, "
                            f"{len(ids)} distinct)")
    overlap = len((_ids_of(e, ids_dir) or set()) & set(ids))
    if overlap:
        raise RegistryError(f"{eid}: {overlap} cohort fixture(s) were in the scored test set — not future games")
    receipt = cross_ref_guard(eid, no_fetch=no_fetch)       # #329 RULED 2026-10-08: before any write
    if echo:
        echo(receipt)
    os.makedirs(ids_dir, exist_ok=True)
    fname = f"{eid}.cohort.txt"
    with open(os.path.join(ids_dir, fname), "w") as f:
        f.write("\n".join(str(i) for i in ids) + "\n")
    e["confirmation_cohort"] = {"n": len(ids), "ids_sha256": _ids_sha(ids), "ids_file": f"docs/registry/ids/{fname}",
                                "frozen_at": _now(), "basis": basis}
    save(entries, path)
    return e


# ARCHITECT 2026-11-22, addendum 448 item 1(d): the opening's kickoff is written as the callers write theirs, to the
# second with the Z, and the backstop compares the two as strings; a value in any other form refuses (never parsed).
INSTANT_Z = re.compile(r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z")


# ARCHITECT 2026-11-23, addendum 464 item 2(d): an opening at the minimum datetime is refused, as the window reads it
# as no opening (leagues_window.opening); a cut one microsecond before it does not exist.
OPENING_MIN = "0001-01-01T00:00:00Z"


def _instant_z(v) -> bool:
    """INSTANT_Z's form AND a real calendar instant (2026-99-40T25:00:00Z has the form and is no instant)."""
    if not isinstance(v, str) or not INSTANT_Z.fullmatch(v):
        return False
    try:
        datetime.strptime(v, "%Y-%m-%dT%H:%M:%SZ")
    except ValueError:
        return False
    return True


def _confirmation_checked(entries: list[dict], eid: str, scored_ids: list[int], first_game_at, first_game_id,
                          ids_dir: str) -> tuple[dict, dict, list[int]]:
    """record_confirmation's checks before the metric, on `entries` as loaded: (the entry, its checked plan, the ids
    sorted), or RegistryError. No metric is read and nothing is written."""
    e = next((x for x in entries if x["id"] == eid), None)
    if e is None or e.get("status") != "confirming":
        raise RegistryError(f"{eid} is not in a confirmation window (needs a PASS verdict)")
    plan = e.get("confirmation_plan")
    if not plan:
        raise RegistryError(f"{eid} has no executable confirmation_plan: it cannot be confirmed")
    plan = check_plan(plan)          # ARCHITECT 2026-11-22, addendum 448 item 2: the STORED plan is checked here too
    ids = sorted(set(int(i) for i in scored_ids))
    cohort = frozen_cohort(e, ids_dir)
    if cohort is not None and ids != cohort:
        missing, extra = len(set(cohort) - set(ids)), len(set(ids) - set(cohort))
        raise RegistryError(f"{eid}: the read must score exactly the frozen cohort ({missing} cohort fixture(s) "
                            f"unscored, {extra} outside it) — incomplete, never a replacement")
    if len(ids) < plan["n_games"]:
        raise RegistryError(f"{eid}: confirmation scored {len(ids)} games < the plan's {plan['n_games']} — incomplete")
    first = first_game_at
    verdict_at = e["verdict"].get("at") if isinstance(e.get("verdict"), dict) else None
    res = (e.get("run") or {}).get("result") if isinstance(e.get("run"), dict) else None
    held = isinstance(res, dict) and "confirmation_opens_after" in res     # present, even as null: never a fall-back
    opening = res.get("confirmation_opens_after") if held else None
    if held:
        # ARCHITECT 2026-11-22, addendum 447 item 3 C1(b): an entry whose run record carries the opening (the 60th
        # member's kickoff and match id, written by the one read before any verdict) checks the first game against
        # the opening's kickoff, NOT EARLIER than it (a game tied at that kickoff with a higher id enters); the reader
        # holds the order, the registry is the backstop. No overlap with the run's ids, as before (below). 448 item
        # 1(d): both are written to the second with the Z and compared as strings; any other form refuses. An
        # opening the run record holds but that cannot be read (no such kickoff, no integer match id) refuses too:
        # it never falls back to verdict.at (law 4), and leagues_window.opening() reads it the same way.
        if not isinstance(e.get("verdict"), dict) or e["verdict"].get("verdict") != "PASS":
            raise RegistryError(f"{eid}: a confirmation needs a recorded PASS verdict; the entry holds "
                                f"{e.get('verdict')!r}")
        o_at = opening.get("kickoff") if isinstance(opening, dict) else None
        mid = opening.get("match_id") if isinstance(opening, dict) else None
        if (not _instant_z(first) or not _instant_z(o_at) or o_at == OPENING_MIN or isinstance(mid, bool)
                or not isinstance(mid, int) or first < o_at):
            raise RegistryError(f"{eid}: confirmation games must not start earlier than the opening (the 60th "
                                f"member's kickoff {o_at!r}, match {mid!r}; each written to the second with the Z, "
                                f"the match id an integer); first_game_at {first!r}")
        # ARCHITECT 2026-11-23, addendum 467 item 1(a): at the opening's kickoff the order is by match id, so a first
        # game AT that kickoff must carry an id above the opening's match (447 C1: "the same kickoff and a higher
        # id"); missing, not an integer or a bool, or not above, refuses (law 4). A later kickoff compares no id.
        if first == o_at:
            fid = first_game_id
            if isinstance(fid, bool) or not isinstance(fid, int) or fid <= mid:
                raise RegistryError(f"{eid}: the first game kicks off AT the opening's kickoff {o_at} and its id "
                                    f"{fid!r} is not above the opening's match {mid} (addendum 467 item 1(a)): it is "
                                    "not later than the opening in the window's order; first_game_id must name it")
        # ARCHITECT 2026-11-25, addendum 540 item 1 Q5, ruled IN (447's PR 3), each ONLY for an entry that holds a
        # readable opening (this branch, past the checks above); every other entry keeps today's rule. Guards on the
        # backstop, like 448 item 1(f) and 467 item 1(a), not policy. (a) "A missing ids file REFUSES the record. A
        # file that is not there is not an empty set (law 4), and the scored-set check must not pass on nothing."
        if _ids_of(e, ids_dir) is None:
            raise RegistryError(f"{eid}: the window run's ids file ({(e.get('run') or {}).get('ids_file')!r}) is "
                                "missing: a file that is not there is not an empty set, and the scored-set check "
                                "does not pass on nothing (addendum 540 item 1 Q5(a); law 4)")
        # (b) "n_games EQUALS the plan's 60. '60 more' is a number, not a floor." Counted on the list AS GIVEN, before
        # any set (Codex on #1153): 61 entries naming 60 ids, one twice, are not 60 scored games (a metric computed over
        # 61 rows would be recorded against 60 ids); each a plain integer, never a bool
        if (len(scored_ids) != len(ids) or any(isinstance(i, bool) or not isinstance(i, int) for i in scored_ids)):
            raise RegistryError(f"{eid}: the scored list holds {len(scored_ids)} entries for {len(ids)} distinct ids, "
                                "or an entry that is not a plain integer: each game is scored once (addendum 540 item 1 "
                                "Q5(b))")
        if len(ids) != plan["n_games"]:
            raise RegistryError(f"{eid}: confirmation scored {len(ids)} games, not the plan's {plan['n_games']}: "
                                "the number is exact, not a floor (addendum 540 item 1 Q5(b))")
        # (c) "first_game_id is one of the confirmation's ids."
        fid = first_game_id
        if isinstance(fid, bool) or not isinstance(fid, int) or fid not in set(ids):
            raise RegistryError(f"{eid}: first_game_id {fid!r} is not one of the confirmation's ids (addendum 540 "
                                "item 1 Q5(c))")
    elif not first or not verdict_at or str(first) <= str(verdict_at):
        raise RegistryError(f"{eid}: confirmation games must all start AFTER the verdict ({verdict_at}); "
                            f"first_game_at {first!r}")
    seen = _ids_of(e, ids_dir) or set()
    overlap = len(seen & set(ids))
    if overlap:
        raise RegistryError(f"{eid}: {overlap} confirmation game(s) were in the scored test set — not future games")
    return e, plan, ids


def confirmation_refusal(eid: str, scored_ids: list[int], first_game_at, first_game_id=None, path: str = LEDGER,
                         ids_dir: str = IDS_DIR) -> str | None:
    """THE BACKSTOP READ BEFORE A RESERVATION (447's PR 3): the text record_confirmation would refuse with before the
    metric (the entry, the plan, the frozen cohort, the count, the opening and 467 item 1(a)'s tie, 540 item 1 Q5's
    three guards for an entry holding the opening, the scored set), or None. Reads `path`, writes nothing, reads no
    metric. A caller passes path and ids_dir explicitly (the defaults are bound at import)."""
    try:
        _confirmation_checked(load(path), eid, scored_ids, first_game_at, first_game_id, ids_dir)
    except RegistryError as err:
        return str(err)
    return None


def record_confirmation(eid: str, scored_ids: list[int], result: dict, ruling: str,
                        path: str = LEDGER, ids_dir: str = IDS_DIR) -> dict:
    """The confirmation READ, executed against the declared plan (never a
    stated outcome). Refused unless the entry is `confirming` (a PASS), the
    read scores >= plan.n_games games, every game started AFTER the verdict
    (`result["first_game_at"]`, ISO UTC), none of them was in the scored test
    set, and the result carries the plan's metric (and the reference's when
    the plan requires beating it). The outcome is COMPUTED: CONFIRMED iff
    metric <= bar and, when required, metric < reference (a tie fails). A plan
    whose bar is null (addendum 449 item 6(b): admitted by check_plan only with
    must_beat_reference true and a named reference) is CONFIRMED iff
    metric < reference alone, strict; a null bar on any other plan refuses.
    Every refusal before the metric is _confirmation_checked's, which confirmation_refusal reads before a reservation
    (447's PR 3); for an entry holding the opening, a first game AT its kickoff needs `result["first_game_id"]` above
    the opening's match id (addendum 467 item 1(a)), and (addendum 540 item 1 Q5, that entry only) the window run's ids
    file must be there, the count must EQUAL plan.n_games, and first_game_id must be one of the scored ids."""
    entries = load(path)
    e, plan, ids = _confirmation_checked(entries, eid, scored_ids, result.get("first_game_at"),
                                         result.get("first_game_id"), ids_dir)
    metric = result.get(plan["metric"])
    if not isinstance(metric, (int, float)):
        raise RegistryError(f"{eid}: result lacks the plan's metric {plan['metric']!r}")
    ref = result.get("reference_" + plan["metric"])
    if plan["must_beat_reference"] and not isinstance(ref, (int, float)):
        raise RegistryError(f"{eid}: the plan requires beating {plan['reference']}; result lacks "
                            f"'reference_{plan['metric']}'")
    if plan["bar"] is None:          # 449 item 6(b): the reference is the bar
        if plan["must_beat_reference"] is not True:
            raise RegistryError(f"{eid}: the plan's bar is null without must_beat_reference true: no bar to read")
        ok = metric < ref
    else:
        ok = metric <= plan["bar"] and (not plan["must_beat_reference"] or metric < ref)
    outcome = "CONFIRMED" if ok else "NOT_CONFIRMED"
    os.makedirs(ids_dir, exist_ok=True)
    fname = f"{eid}.confirm.txt"
    with open(os.path.join(ids_dir, fname), "w") as f:
        f.write("\n".join(str(i) for i in ids) + "\n")
    e["confirmation"] = {"outcome": outcome, "ruling": ruling, "at": _now(), "n_scored": len(ids),
                         "ids_sha256": _ids_sha(ids), "ids_file": f"docs/registry/ids/{fname}",
                         "result": result, "plan": plan}
    e["status"] = "production" if ok else "closed"
    save(entries, path)
    return e


# ----------------------------------------------------------------- cross-ref guard --
# #329 RULED (ARCHITECT 2026-10-08, addendum 11, item 5): "build the guard as proposed, parts 1 and 2, as one shared
# function. Every cohort freeze and every one-run reservation calls it: a cohort, a run record or a reservation for
# the experiment on any ref the clone knows refuses, naming the ref and the commit. --no-fetch stays, and the receipt
# then prints that other clones were not checked." The finding (#329): a registry write that lives only on an
# unmerged laptop branch is invisible to the next freeze, which is how a second intl-elo-v2 cohort was accepted.
#   part 2: fetch origin's laptop/* branches first (a failed fetch refuses unless --no-fetch);
#   part 1: scan every ref the clone knows (git for-each-ref refs/heads refs/remotes) for a cohort, a run record or a
#           reservation of the experiment that this working tree does not hold identically, and refuse naming each
#           ref and commit. Never overwrites; part 1 needs no network.

REG_REL = "docs/registry"
GUARD_REMOTE = "origin"
GUARD_FETCH_REFSPEC = "+refs/heads/laptop/*:refs/remotes/origin/laptop/*"
NOT_CHECKED = "other clones not checked"
# ARCHITECT 2026-11-22, addendum 448 item 1(f): "PR 3 extends _guard_paths to the confirmation's ids file and its
# reservation. Named now, as you did; it is a guard, not a policy, and rides in PR 3." The confirmation record is the
# ledger's `confirmation` with ids/<eid>.confirm.txt (record_confirmation's file), as the run record pairs `run` with
# its file; the confirmation reservation is the file alone, as the one-run reservation is.
GUARD_KINDS = ("cohort", "run record", "reservation", "confirmation record", "confirmation reservation")
CONFIRM_RESERVATION_SUFFIX = ".confirm.started.json"     # leagues_confirm's reservation (447's PR 3): one name


class CrossRefRefused(RegistryError):
    pass


def _git(repo: str, *args: str, inp: bytes | None = None):
    import subprocess
    return subprocess.run(["git", "-C", repo, *args], input=inp, capture_output=True)


def _guard_paths(eid: str) -> dict:
    return {"ledger": f"{REG_REL}/experiments.json", "cohort": f"{REG_REL}/ids/{eid}.cohort.txt",
            "run": f"{REG_REL}/ids/{eid}.txt", "reservation": f"{REG_REL}/{eid}.started.json",
            "confirmation": f"{REG_REL}/ids/{eid}.confirm.txt",                       # 448 item 1(f)
            "confirmation reservation": f"{REG_REL}/{eid}{CONFIRM_RESERVATION_SUFFIX}"}


def _guard_state(eid: str, read) -> dict:
    """{kind: comparable value or None} for one tree; `read(relpath)` -> bytes | None. A kind is held when the
    ledger entry carries it (confirmation_cohort or test_cohort / run) or its file exists; the value is both, so a tree holds it
    "identically" only when the entry field and the file bytes both match."""
    p = _guard_paths(eid)
    entry = None
    raw = read(p["ledger"])
    if raw is not None:
        try:
            entry = next((e for e in json.loads(raw) if isinstance(e, dict) and e.get("id") == eid), None)
        except (ValueError, TypeError):
            entry = None
    entry = entry or {}

    def val(field, f):
        if isinstance(field, tuple):    # several ledger fields hold the kind: the first one present
            fld = next((entry[k] for k in field if entry.get(k)), None)
        else:
            fld = entry.get(field) if field else None
        blob = read(p[f])
        if not fld and blob is None:
            return None
        return (json.dumps(fld, sort_keys=True) if fld else None, blob)
    # Codex on #748 (P2): mlb-pitchers-v1 freezes its test cohort under test_cohort (its {eid}.cohort.txt is that
    # cohort, never a confirmation one), so a ref holding either field holds the cohort kind.
    return {"cohort": val(("confirmation_cohort", "test_cohort"), "cohort"), "run record": val("run", "run"),
            "reservation": val(None, "reservation"),
            "confirmation record": val("confirmation", "confirmation"),                  # 448 item 1(f)
            "confirmation reservation": val(None, "confirmation reservation")}


def _worktree_reader(repo: str):
    def read(rel):
        f = os.path.join(repo, rel)
        if not os.path.isfile(f):
            return None
        with open(f, "rb") as fh:
            return fh.read()
    return read


def _blobs_at(repo: str, specs: list[str]) -> dict:
    """`<commit>:<path>` -> bytes | None for every spec, read in one `git cat-file --batch`."""
    if not specs:
        return {}
    r = _git(repo, "cat-file", "--batch", inp=("\n".join(specs) + "\n").encode())
    if r.returncode != 0:
        raise CrossRefRefused(f"cross-ref guard: git cat-file failed ({r.stderr.decode().strip()}) — refused")
    out, buf, i = {}, r.stdout, 0
    for spec in specs:
        nl = buf.index(b"\n", i)
        head = buf[i:nl].split()
        i = nl + 1
        if len(head) == 3 and head[1] in (b"blob", b"tree", b"commit", b"tag"):
            size = int(head[2])
            out[spec] = buf[i:i + size] if head[1] == b"blob" else None
            i += size + 1
        else:                                    # "<spec> missing" / ambiguous
            out[spec] = None
    return out


def cross_ref_guard(eid: str, no_fetch: bool = False, repo: str | None = None) -> str:
    """THE shared guard (#329 RULED 2026-10-08): every cohort freeze and every one-run reservation calls it BEFORE
    it writes. Fetches origin's laptop/* branches (unless no_fetch; a failed fetch refuses), then scans every ref
    the clone knows (refs/heads, refs/remotes; symbolic refs skipped) for a cohort, a run record or a reservation
    of `eid` (and, from 447's PR 3, a confirmation record or a confirmation reservation: GUARD_KINDS, 448 item 1(f))
    that this working tree does not hold identically, and refuses (CrossRefRefused, a RegistryError: the
    CLI exits 2) naming every such ref and its commit. Returns the receipt line; with no_fetch it says that other
    clones were not checked. A clone git cannot read refuses (fails closed)."""
    repo = repo or ROOT
    if no_fetch:
        scope = f"--no-fetch: {NOT_CHECKED}"
    else:
        r = _git(repo, "fetch", "--quiet", GUARD_REMOTE, GUARD_FETCH_REFSPEC)
        if r.returncode != 0:
            raise CrossRefRefused(
                f"{eid}: the cross-ref guard could not fetch {GUARD_REMOTE} laptop/* "
                f"({' '.join(r.stderr.decode().split()) or f'exit {r.returncode}'}) — other clones cannot be checked; refused. "
                f"--no-fetch checks only the refs this clone knows (the receipt then says {NOT_CHECKED})")
        scope = f"fetched {GUARD_REMOTE} laptop/*"
    r = _git(repo, "for-each-ref", "--format=%(refname)%09%(objectname)%09%(symref)", "refs/heads", "refs/remotes")
    if r.returncode != 0:
        raise CrossRefRefused(f"{eid}: the cross-ref guard cannot list this clone's refs "
                              f"({r.stderr.decode().strip()}) — refused")
    refs = []
    for line in r.stdout.decode().splitlines():
        name, sha, sym = (line.split("\t") + ["", ""])[:3]
        if name and sha and not sym:
            refs.append((name, sha))
    here = _guard_state(eid, _worktree_reader(repo))
    paths = list(_guard_paths(eid).values())
    blobs = _blobs_at(repo, [f"{sha}:{p}" for _, sha in refs for p in paths])
    hits = []
    for name, sha in refs:
        theirs = _guard_state(eid, lambda rel, sha=sha: blobs.get(f"{sha}:{rel}"))
        for kind in GUARD_KINDS:
            if theirs[kind] is not None and theirs[kind] != here[kind]:
                fld = json.loads(theirs[kind][0]) if theirs[kind][0] else None
                detail = f", sha256 {fld['ids_sha256'][:16]}…" if isinstance(fld, dict) and fld.get("ids_sha256") else ""
                hits.append(f"a {kind} on ref {name.removeprefix('refs/')} at commit {sha}{detail}")
    if hits:
        raise CrossRefRefused(f"{eid}: the cross-ref guard (#329) found " + "; ".join(hits)
                              + " — not held identically by this tree. A cohort is frozen once, the one run is "
                              "reserved once and the confirmation is read and recorded once, never overwritten: "
                              "splice that ref or get a ruling first")
    return (f"cross-ref guard: {scope} · {len(refs)} ref(s) scanned · none holds a cohort, run record, reservation, "
            f"confirmation record or confirmation reservation for {eid} that this tree does not hold identically")
