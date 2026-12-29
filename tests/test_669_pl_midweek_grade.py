"""FORM C, the Premier League's midweek grading run (ARCHITECT 2026-12-07, addendum 669 item 3, of 650 item 3; H0-10
as amended by #1263). Verbatim in part: "Q1 THE NAME: outside the sp-soccer glob ... chain pl-midweek-grade, timer
sp-pl-midweek-grade.timer. 185 D2's pin is not edited." "Q2 backup 'daily': YES." "Q3 THE TALLY's LINE: reworded to
name both chains [...] No figure moves." "Q4 ... The held list's row and its HELD line are written by the build PR, in
the commit that adds the timer file, so the list and the unit never disagree." "Nothing runs on the host until a tag
carries it and my OPERATOR block enables it."

Pinned here: the chain's four steps (morning-after's PL steps alone, in its order, the host's tally LAST); no shadow
export, no expansion league, no `go_on`; backup daily; one metered step; the timer file's lines; the two calendars
disjoint (Sun to Fri graded mornings, Saturday none); off SYNC_CHAIN_TIMERS (so the shadow export's window is
unchanged); on T11's TIMERS_BY_BLOCK, never TIMERS; off THE HELD LIST since the architect's block enabled it on
2026-12-28 (addendum 824 item 2), so the hold search prints it plain. Read-only: no database is opened."""
from __future__ import annotations

import re
import sys
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "deploy" / "hosting"))
import chains  # noqa: E402
from sp_common import shipped_timers, t11_lists  # noqa: E402

from src.walters import soccer_expansion as sx  # noqa: E402

NAME = "pl-midweek-grade"
TIMER = "sp-pl-midweek-grade.timer"
UNIT = ROOT / "deploy" / "hosting" / "systemd" / TIMER
RUNBOOK = ROOT / "docs" / "specs" / "hosting-h1.md"
DAYS = ("Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun")


def _timer_lines(path: Path) -> list[str]:
    return [ln for ln in path.read_text(encoding="utf-8").splitlines() if ln and not ln.startswith("#")]


def _calendar_days(path: Path) -> set[str]:
    cal = [ln.split("=", 1)[1] for ln in _timer_lines(path) if ln.startswith("OnCalendar=")]
    assert len(cal) == 1, cal
    m = re.fullmatch(r"([A-Za-z,]+) \*-\*-\* (\d\d:\d\d:\d\d) UTC", cal[0])
    assert m, cal
    return set(m.group(1).split(","))


def test_the_chain_is_morning_afters_pl_steps_alone_in_its_order():
    ch = chains.CHAINS[NAME]
    assert ch["steps"] == [
        ["sync-matches", "--competition", "PL", "--season", "2026/27"],
        ["evaluate", "--sport", "soccer"],
        chains.PL_RESULTS_STEP,
        chains.HOST_TALLY_STEP,
    ]
    ma = chains.CHAINS["soccer-morning-after"]["steps"]
    assert [s for s in ma if s in ch["steps"]] == ch["steps"]        # every step is morning-after's, same order
    assert set(ch) == {"backup", "steps"}                             # no go_on, no go_on_why, no operator_only
    assert ch["backup"] == "daily"                                    # Q2: evaluate writes
    assert chains.SHADOW_EXPORT_STEP not in ch["steps"]               # Q1: no shadow export
    flat = [a for s in ch["steps"] for a in s]
    assert not set(chains.EXPANSION_CODES) & set(flat)                # no expansion league
    assert flat.count("--competition") == 2 and flat.count("PL") == 2  # the PL sync and the PL results export


def test_exactly_one_step_is_metered_the_pl_sync():
    metered = [s for s in chains.CHAINS[NAME]["steps"] if s[0] not in chains.UNMETERED]
    assert metered == [["sync-matches", "--competition", "PL", "--season", "2026/27"]]


def test_the_timer_file_names_the_chain_on_wed_thu_fri_at_0950_utc():
    assert TIMER in shipped_timers(ROOT)
    assert _timer_lines(UNIT) == [
        "[Unit]",
        "Description=sports-predictor timer: sp-pl-midweek-grade",
        "[Timer]",
        "OnCalendar=Wed,Thu,Fri *-*-* 09:50:00 UTC",
        f"Unit=sp-chain@{NAME}.service",
        "Persistent=true",
        "AccuracySec=1min",
        "[Install]",
        "WantedBy=timers.target",
    ]
    assert not TIMER.startswith("sp-soccer-")                         # Q1: outside the sp-soccer glob


def test_the_two_calendars_are_disjoint_and_leave_only_saturday_out():
    ma = _calendar_days(ROOT / "deploy" / "hosting" / "systemd" / "sp-soccer-morning-after.timer")
    mid = _calendar_days(UNIT)
    assert ma == {"Sun", "Mon", "Tue"} and mid == {"Wed", "Thu", "Fri"}
    assert not ma & mid                                               # never two tallies on one morning
    assert set(DAYS) - (ma | mid) == {"Sat"}


def test_off_sync_chain_timers_so_the_shadow_window_is_unchanged():
    assert all(t != TIMER and c != NAME for t, c, _ in sx.SYNC_CHAIN_TIMERS)
    assert [t for t, _, _ in sx.SYNC_CHAIN_TIMERS] == ["sp-soccer-friday.timer", "sp-soccer-saturday.timer",
                                                     "sp-soccer-morning-after.timer"]
    got = sx.next_chain_run(datetime(2026, 11, 3, 10, 5))           # Tuesday's morning-after, then Friday 14:00Z
    assert (got["at"], got["timer"]) == (datetime(2026, 11, 6, 14, 0), "sp-soccer-friday.timer")


def test_on_timers_by_block_off_the_held_list_never_timers():
    """ARCHITECT 2026-12-28 08:41 ET, addendum 824 item 2(b): "the midweek row leaves the list with this item quoted".
    It keeps its class (356 item 2: "a timer keeps that class after it is enabled")."""
    lists = t11_lists(RUNBOOK)
    assert TIMER in lists["TIMERS_BY_BLOCK"]
    assert TIMER not in lists["TIMERS"]
    assert not any(TIMER in v for k, v in lists.items() if k != "TIMERS_BY_BLOCK")
    rb = RUNBOOK.read_text(encoding="utf-8")
    held = re.search(r'^ *HELD="([^"]*)"', rb, re.M).group(1).split()
    assert TIMER not in held
    sec = rb[rb.index("  - **THE HELD LIST (addendum 323 item 1).**"):]
    sec = sec[:sec.index("    - **Lifted:")]
    assert not re.search(rf"^    \| `{re.escape(TIMER)}` \|", sec, re.M)
    assert rb.count(f"    - **Lifted: `{TIMER}`**") == 1


def test_the_hold_search_prints_it_plain_on_a_pl_hold():
    from tests.test_hold_search_recipe import recipe
    import subprocess
    body = recipe().replace("python3 -", f"{sys.executable} -", 1)
    r = subprocess.run(["bash", "-c", body, "search", "PL"], cwd=ROOT, capture_output=True, text=True)
    assert r.returncode == 0, r.stderr
    hit = [ln for ln in r.stdout.splitlines() if ln.startswith(f"{NAME}: ")]
    assert hit == [f"{NAME}: sync-matches --competition PL --season 2026/27 (1 step(s)) · "
                   f"{TIMER}"], r.stdout


def test_the_host_tally_line_names_both_chains_on_one_line():
    from src.walters.export import HOST_TALLY_LINE
    assert HOST_TALLY_LINE.count("\n") == 1 and HOST_TALLY_LINE.endswith("\n")
    assert HOST_TALLY_LINE.startswith("_THE HOST'S TALLY (ARCHITECT 2026-11-08, addendum 289 item 3)")
    assert "(the last step of soccer-morning-after and of pl-midweek-grade)" in HOST_TALLY_LINE
    assert not re.search(r"\b(Wed|Thu|Fri)\b", HOST_TALLY_LINE)     # no schedule claimed before the enabling block
