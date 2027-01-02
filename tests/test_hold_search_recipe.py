"""The hold procedure's chain search (docs/specs/hosting-h1.md section O, "How to find every chain"), run as written
on this checkout's chains.py, systemd units and T11 lists. ARCHITECT 2026-11-10 19:35 ET, addendum 333 item 3(i),
verbatim: "the search reads MLB_LAPTOP_ONLY and prints "the laptop's morning routine (the architect's block)" for
mlb-morning and mlb-preslate, never a host timer that is not enabled"; item 3(iii): "a hold on UNL, WCQ or Euro names
sp-intl-daily.timer (intl-sync) beside whatever the search finds; the search prints it for those codes." Read-only:
the recipe imports chains and sp_common and reads unit files; it opens no database.

The set-check recipe of the same section (addendum 323 item 1) is run as written too, against a systemctl made here: its
HELD: line reads a held TEMPLATE (`sp-inferred@.timer`, addendum 634 item 5) by `systemctl is-enabled`."""
import json
import os
import re
import shutil
import subprocess
import sys
import textwrap
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
RUNBOOK = ROOT / "docs" / "specs" / "hosting-h1.md"
ROUTINE = "the laptop's morning routine (the architect's block)"


def recipe() -> str:
    s = RUNBOOK.read_text(encoding="utf-8")
    i = s.index("        C=NCAA\n")
    j = s.index("        PY\n", i) + len("        PY\n")
    return textwrap.dedent(s[i:j]).replace("C=NCAA\n", 'C="$1"\n', 1)


@pytest.fixture(scope="module")
def search():
    body = recipe().replace("python3 -", f"{sys.executable} -", 1)
    out = {}

    def run(code):
        if code not in out:
            r = subprocess.run(["bash", "-c", body, "search", code], cwd=ROOT, capture_output=True, text=True)
            assert r.returncode == 0, r.stderr
            out[code] = r.stdout.splitlines()
        return out[code]
    return run


def chain(lines, name):
    hit = [ln for ln in lines if ln.startswith(f"{name}: ")]
    assert len(hit) == 1, (name, lines)
    return hit[0]


def test_mlb_laptop_chains_print_the_routine_never_a_held_off_host_timer(search):
    lines = search("MLB")
    for name in ("mlb-morning", "mlb-preslate"):
        ln = chain(lines, name)
        assert ln.endswith(f" · {ROUTINE}"), ln
        assert "sp-mlb-morning.timer" not in ln and "sp-mlb-preslate.timer" not in ln
    assert chain(lines, "mlb-history").endswith(" · sp-mlb-history.timer")
    assert "launchd closing watch (MLB)" in chain(lines, "mlb-closing")
    assert not any("sp-clv-capture.timer" in ln or "NO TRIGGER FOUND" in ln for ln in lines)


def test_no_mlb_laptop_only_timer_is_ever_printed(search):
    lists = subprocess.run([sys.executable, "-c", "import sys; sys.path.insert(0, 'deploy/hosting'); "
                            "from sp_common import t11_lists; print(' '.join(t11_lists()['MLB_LAPTOP_ONLY']))"],
                           cwd=ROOT, capture_output=True, text=True, check=True).stdout.split()
    assert lists, "MLB_LAPTOP_ONLY is empty"
    for code in ("MLB", "NCAA", "PL", "NFL", "UNL"):
        assert not any(t in ln for ln in search(code) for t in lists), code


@pytest.mark.parametrize("code", ["UNL", "WCQ_EU", "UEFA_EURO", "UEFA_EURO_Q"])
def test_national_team_codes_name_the_intl_daily_timer(search, code):
    ln = chain(search(code), "intl-daily")
    assert ln == (f"intl-daily: intl-sync (no code on the step; it writes {code} through _upsert_match) · "
                  "sp-intl-daily.timer")


def test_wcq_as_the_ruling_words_it_names_the_seven_stored_codes(search):
    ln = chain(search("WCQ"), "intl-daily")
    assert ln == ("intl-daily: intl-sync (no code on the step; it writes WCQ_EU, WCQ_SA, WCQ_AF, WCQ_AS, WCQ_NA, "
                  "WCQ_OC and WCQ_IC (a WCQ hold names all seven) through _upsert_match) · sp-intl-daily.timer")


MARK = "(on THE HELD LIST: not enabled on the host)"


@pytest.mark.parametrize("code", ["ATP", "WTA"])
def test_a_held_timer_is_marked_never_printed_as_running(search, code, tmp_path):
    """The list may name no timer (ARCHITECT 2026-12-30 13:21 ET, addendum 834 item 5(e)): "DEV 1 records the timer off
    THE HELD LIST, with 25 enabled. The list then names no timer until #1342 brings the lane's sp-inferred template". The
    lift is ARCHITECT 2026-12-31 07:23 ET, addendum 838 item 2. So the runbook prints sp-tennis-daily plain, as the next
    test has it for sp-ncaamb-daily, and the marking is read on a copy of the runbook whose HELD= line names it, so it
    is tested whatever the list names today."""
    assert chain(search(code), "tennis-daily").endswith(" · sp-tennis-daily.timer")
    copy = tmp_path / "hosting-h1.md"
    held, n = re.subn(r'^( *HELD=)"[^"]*"', r'\1"sp-tennis-daily.timer"', RUNBOOK.read_text(encoding="utf-8"), flags=re.M)
    assert n == 1, n
    copy.write_text(held, encoding="utf-8")
    body = recipe().replace("python3 -", f"{sys.executable} -", 1)
    assert body.count('"docs/specs/hosting-h1.md"') == 1
    body = body.replace('"docs/specs/hosting-h1.md"', f'"{copy}"')
    r = subprocess.run(["bash", "-c", body, "search", code], cwd=ROOT, capture_output=True, text=True)
    assert r.returncode == 0, r.stderr
    ln = chain(r.stdout.splitlines(), "tennis-daily")
    assert ln.endswith(f" · sp-tennis-daily.timer {MARK}"), ln


def test_ncaamb_prints_its_timer_plain_once_the_enabling_block_took_it_off(search):
    """#956, ruled (b) by ARCHITECT 2026-11-12 12:25 ET, addendum 356 item 2: "a `TIMERS_BY_BLOCK` timer is on THE HELD
    LIST from the merge that ships it until my block enables it; the enabling block's addendum takes it off."
    sp-ncaamb-daily entered when #957 merged and left by ARCHITECT 2026-12-04 08:50 ET, addendum 648 item 1(f):
    "sp-ncaamb-daily.timer COMES OFF THE HELD LIST in your record of this item". So a hold on NCAAMB names it plain."""
    ln = chain(search("NCAAMB"), "ncaamb-daily")
    assert ln.startswith("ncaamb-daily: sync-matches --competition NCAAMB "), ln
    assert ln.endswith(" · sp-ncaamb-daily.timer"), ln


def test_the_held_line_and_the_held_table_name_the_same_timers():
    """The recipe's HELD= line copies THE HELD LIST's table by name (addendum 323 item 1), so neither drifts. Both may
    name none (addendum 834 item 5(e): "The list then names no timer until #1342 brings the lane's sp-inferred
    template"); the table then says so in its one row, and that row leaves when a timer enters."""
    rb = RUNBOOK.read_text(encoding="utf-8")
    held = re.search(r'^ *HELD="([^"]*)"', rb, re.M).group(1).split()
    sec = rb[rb.index("  - **THE HELD LIST (addendum 323 item 1).**"):]
    sec = sec[:sec.index("    - **Lifted:")]
    rows = re.findall(r"^    \| `(sp-[a-z0-9-]+@?\.timer)` \|", sec, re.M)              # "sp-x@.timer": a template
    assert sorted(held) == sorted(rows), (held, rows)
    assert ("\n    | *(none)* |" in sec) == (not held), held


def test_every_held_timer_printed_is_marked(search):
    """And no other timer is, so the test reads something when the list names none (addendum 834 item 5(e): "The list
    then names no timer until #1342 brings the lane's sp-inferred template")."""
    rb = RUNBOOK.read_text(encoding="utf-8")
    held = re.search(r'^ *HELD="([^"]*)"', rb, re.M).group(1).split()
    for code in ("ATP", "WTA", "NCAAMB", "MLB", "NCAA", "PL", "NFL", "UNL"):
        for ln in search(code):
            printed = re.findall(rf"(sp-[a-z0-9-]+\.timer)( {re.escape(MARK)})?", ln)
            assert [t for t, mark in printed if mark] == [t for t, _ in printed if t in held], ln
            assert ln.count("THE HELD LIST") == sum(bool(mark) for _, mark in printed), ln


@pytest.mark.parametrize("code", ["NCAA", "PL", "NFL", "MLB", "EFL"])
def test_club_codes_print_no_intl_sync_line(search, code):
    assert not any("intl-sync" in ln for ln in search(code))


def test_the_intl_codes_match_the_intl_sync_competition_map():
    """The write path, not the step's name (333 item 3(iii)): the search's national-team codes are exactly the codes
    intl-sync writes, CODE_BY_NAME in intl_history.py (read from its source text, so no database is opened)."""
    src = (ROOT / "src" / "ingestion" / "intl_history.py").read_text(encoding="utf-8")
    block = src[src.index("CODE_BY_NAME = ("):]
    block = block[:block.index("\n)\n")]
    mapped = set(re.findall(r'\), "([A-Z][A-Z0-9_]*)"\),', block))
    assert {"UNL", "UEFA_EURO", "UEFA_EURO_Q", "WCQ_EU", "CNL", "FRIENDLIES_INT"} <= mapped, mapped
    rec = recipe()
    listed = set(re.findall(r'"([A-Z][A-Z0-9_]*)"', rec[rec.index("intl = "):rec.index("units = {}")]))
    assert listed - {"WCQ"} == mapped, (sorted(listed), sorted(mapped))


@pytest.mark.parametrize("code", ["CNL", "CNL_Q", "FRIENDLIES_INT", "WCQ_IC"])
def test_the_rest_of_the_write_path_names_intl_daily_too(search, code):
    assert chain(search(code), "intl-daily").endswith(" · sp-intl-daily.timer")


def test_the_existing_readouts_hold(search):
    lines = search("NCAA")
    assert chain(lines, "ncaa-market").endswith(" · sp-ncaa-market.timer")
    assert chain(lines, "ncaa-schedule").endswith(" · sp-ncaa-schedule.timer")
    assert chain(lines, "window").endswith(" · sp-window.timer")
    assert chain(lines, "weekly-fullseason").endswith(" · sp-weekly-fullseason.timer")
    assert "sp-closing-watch.timer (closing.py watch --family SOCCER)" in chain(search("PL"), "soccer-closing")
    assert "sp-closing-watch.timer (closing.py watch --family NFL)" in chain(search("NFL"), "nfl-closing")


# ---- the set-check recipe, run as written (addendum 323 item 1; the held template, 634 item 5) ----------------------

TEMPLATE = "sp-inferred@.timer"
# What the recipe asks of systemctl, answered from a JSON file: `units`, each unit file's word (absent: no such file),
# and `active`, the active timers. A template has no unit to show; is-enabled answers for its file.
FAKE_SYSTEMCTL = """
import fnmatch, json, os, sys
w = json.load(open(os.environ["FAKE_SYSTEMCTL"]))
verb, name = sys.argv[1], sys.argv[-1]
if verb == "list-units":
    assert sys.argv[2:-1] == ["--type=timer", "--state=active", "--no-legend", "--plain"], sys.argv
    if w["active"] is None:
        sys.exit(1)                                  # the manager does not answer
    for u in w["active"]:
        if fnmatch.fnmatchcase(u, name):
            print(u, "loaded active waiting a timer")
elif verb == "is-enabled":
    word = w["units"].get(name, "not-found")
    print(word)
    sys.exit(0 if word in ("enabled", "indirect") else 4 if word == "not-found" else 1)
elif "@." in name:
    sys.exit(f"Failed to get properties: Unit name {name} is missing the instance name.")
elif verb == "show":
    assert sys.argv[2:-1] == ["-p", "UnitFileState", "--value"], sys.argv
    print(w["units"].get(name, ""))
elif verb == "is-active":
    on = name in (w["active"] or ())
    print("active" if on else "inactive")
    sys.exit(0 if on else 3)
else:
    sys.exit(f"a verb the recipe does not use: {verb}")
"""


PLAIN, HELD_NAMES = "sp-example-daily.timer", "sp-example-daily.timer sp-inferred@.timer"


def set_check() -> str:
    """The recipe as the runbook holds it, on a timers.enabled given by the test, with one plain timer and the template
    held: which timers are held today is the runbook's line, not this test's."""
    s = RUNBOOK.read_text(encoding="utf-8")
    i = s.index("    f=/etc/sports-predictor/timers.enabled\n    HELD=")
    body = textwrap.dedent(s[i:s.index("    ```\n", i)])
    body = body.replace("f=/etc/sports-predictor/timers.enabled\n", 'f="$1"\n', 1)
    return re.sub(r'^HELD="[^"]*"', f'HELD="{HELD_NAMES}"', body, count=1, flags=re.M)


@pytest.fixture
def check(tmp_path):
    """Run the recipe. `units`: the held timers' unit-file words; `active`: the active timers. One other timer is in
    timers.enabled and active throughout, so TIMERS: turns on the names given alone."""
    bin_ = tmp_path / "bin"
    bin_.mkdir()
    fake = bin_ / "systemctl"
    fake.write_text(f"#!{sys.executable}\n{FAKE_SYSTEMCTL}")
    fake.chmod(0o755)

    def run(units, active=()):
        state, listed = tmp_path / "state.json", tmp_path / "timers.enabled"
        state.write_text(json.dumps({"units": units, "active": None if active is None else
                                     ["sp-backup.timer", *active]}))
        listed.write_text("sp-backup.timer\n")
        env = {**os.environ, "PATH": f"{bin_}{os.pathsep}{os.environ['PATH']}", "FAKE_SYSTEMCTL": str(state)}
        r = subprocess.run(["bash", "-c", set_check(), "check", str(listed)], capture_output=True, text=True, env=env)
        assert r.returncode == 0 and r.stderr == "", (r.stdout, r.stderr)
        return r.stdout.splitlines()
    return run


@pytest.mark.parametrize("word, printed", [(None, "no unit file"), ("disabled", "disabled"), ("masked", "masked")])
def test_the_held_line_passes_a_template_with_no_instance_enabled(check, word, printed):
    """634 item 5: "Every sp-inferred timer is on THE HELD LIST until my enabling block." Not installed, installed and
    disabled, or masked: held, and the check says which. A plain held timer reads as before."""
    out = check({PLAIN: "disabled"} | ({TEMPLATE: word} if word else {}))
    assert [ln for ln in out if ln.startswith("held ")] == [
        f"held {PLAIN}: disabled / inactive", f"held {TEMPLATE}: {printed} / active instances: none"]
    assert out[-1] == "HELD: PASS (every held timer disabled)" and "TIMERS: PASS" in out


def test_the_held_line_fails_once_an_instance_of_the_template_is_enabled(check):
    """`indirect` is systemctl's word for a template with an instance enabled. The instance is named, and it is a stray
    while timers.enabled does not list it."""
    out = check({PLAIN: "disabled", TEMPLATE: "indirect"}, active=["sp-inferred@example_news.timer"])
    assert f"held {TEMPLATE}: indirect / active instances: sp-inferred@example_news.timer" in out
    assert out[-1] == f"HELD: FAIL (not disabled: {TEMPLATE})"
    assert "stray: sp-inferred@example_news.timer" in out and "TIMERS: FAIL" in out


@pytest.mark.parametrize("word", ["", "Failed to connect to bus: Host is down", "enabled", "a word nobody knows"])
def test_the_held_line_fails_on_a_template_it_cannot_read_as_held(check, word):
    """Law 4: only the words that say no instance can start pass."""
    out = check({PLAIN: "disabled", TEMPLATE: word})
    assert out[-1] == f"HELD: FAIL (not disabled: {TEMPLATE})", out


def test_a_template_whose_active_instances_cannot_be_listed_never_reads_none(check):
    """Law 4: an unread listing is not "none", and the set check fails on it."""
    out = check({PLAIN: "disabled", TEMPLATE: "disabled"}, active=None)
    assert f"held {TEMPLATE}: disabled / active instances: unreadable" in out and "TIMERS: FAIL" in out


@pytest.mark.parametrize("word, passes", [("disabled", True), ("", True), ("enabled", False), ("static", False)])
def test_the_held_line_reads_a_plain_timer_as_before(check, word, passes):
    out = check({PLAIN: word, TEMPLATE: "disabled"})
    assert f"held {PLAIN}: {word or 'no unit file'} / inactive" in out
    assert out[-1] == ("HELD: PASS (every held timer disabled)" if passes else f"HELD: FAIL (not disabled: {PLAIN})")


@pytest.mark.skipif(shutil.which("systemctl") is None, reason="no systemctl on this machine")
def test_the_words_for_a_template_are_systemctls_own(tmp_path):
    """The shipped template, installed under a throwaway root and read offline (`systemctl --root`; no unit starts):
    disabled until an instance is enabled, then indirect."""
    etc = tmp_path / "etc" / "systemd" / "system"
    etc.mkdir(parents=True)
    for suffix in ("timer", "service"):
        shutil.copy(ROOT / "deploy" / "hosting" / "systemd" / f"sp-inferred@.{suffix}", etc)

    def systemctl(*args):
        return subprocess.run(["systemctl", f"--root={tmp_path}", *args], capture_output=True, text=True)
    assert systemctl("is-enabled", TEMPLATE).stdout.strip() == "disabled"
    made = systemctl("enable", "sp-inferred@example-news.timer")
    assert made.returncode == 0, made.stderr
    assert (etc / "timers.target.wants" / "sp-inferred@example-news.timer").is_symlink()   # private-destroy reads it
    assert systemctl("is-enabled", TEMPLATE).stdout.strip() == "indirect"
    assert systemctl("is-enabled", "sp-inferred@example-news.timer").stdout.strip() == "enabled"
