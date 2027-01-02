"""THE INFERRED READER'S UNIT, TIMER AND RUNBOOK ROWS (lane inferred-layer, PR 2; ARCHITECT 2026-12-03, addendum 634
items 2(b), 2(h), 2(l), 4(b) and 5; 637 item 1; 642 item 3 Q3; 691 item 3), with the two caps' names, the receipts' key
lines and the secret lists that ship beside them. Reads the shipped files only: no unit is started, no key is read."""
import json
import re
import sys
from datetime import datetime, timezone
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
HOSTING = ROOT / "deploy" / "hosting"
SYSTEMD = HOSTING / "systemd"
RUNBOOK = ROOT / "docs" / "specs" / "hosting-h1.md"
sys.path.insert(0, str(HOSTING))

import chains  # noqa: E402
import sp_common as c  # noqa: E402
import sp_cutover  # noqa: E402
import sp_deploy  # noqa: E402
import sp_private  # noqa: E402
import sp_receipts  # noqa: E402

if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
from src.availability import record  # noqa: E402
from src.private import destroy, ledger, provider_claude, reader, store  # noqa: E402

SERVICE, TIMER = "sp-inferred@.service", "sp-inferred@.timer"
KEY_FILE = "/etc/sports-predictor/anthropic-api-key"


def _lines(name: str) -> list:
    """The unit's directive lines: no comment, no section head, no blank."""
    return [x for x in (SYSTEMD / name).read_text().splitlines() if x and x[0] not in "#["]


def _value(name: str, key: str) -> list:
    return [x.partition("=")[2] for x in _lines(name) if x.startswith(f"{key}=")]


def _comment(name: str) -> str:
    """The unit's comment lines as one text, so a sentence is found wherever its line breaks."""
    return " ".join(x.lstrip("# ") for x in (SYSTEMD / name).read_text().splitlines() if x.startswith("#"))


# ---- the clock: every number below is worked out from the timer's own OnCalendar line --------------------------------

DAY = 24 * 60


def _runs() -> list:
    """The timer's starts, as minutes of the UTC day."""
    out = []
    for cal in _value(TIMER, "OnCalendar"):
        m = re.fullmatch(r"\*-\*-\* ([\d.,]+):(\d\d):00 UTC", cal)
        assert m, cal
        for part in m.group(1).split(","):
            lo, _, hi = part.partition("..")
            out += [h * 60 + int(m.group(2)) for h in range(int(lo), int(hi or lo) + 1)]
    return sorted(out)


def _minutes(text: str) -> int:
    m = re.fullmatch(r"(\d+)min", text)
    assert m, text
    return int(m.group(1))


LATE_START = _minutes(_value(TIMER, "AccuracySec")[0])             # systemd may start a run this much after its minute
BOUND = _minutes(_value(SERVICE, "TimeoutStartSec")[0])             # and stops it after this long
STOP = 2                                                            # then gives it 90 seconds to end (its default)
# minutes before the start: 634 item 4(b)'s buckets, the first asked for from reader.MORNING_FROM on (spec 7.3, T-8h)
MORNING, LATE = (int(reader.MORNING_FROM.total_seconds()) // 60, 4 * 60), (120, 45)


def _served(start: int, bucket, spare: int = 0) -> bool:
    """Some run is due inside this start's bucket, with at least `spare` minutes of the bucket left."""
    first, last = bucket
    return any(last + spare <= (start - run) % DAY <= first for run in _runs())


def _hhmm(m: int) -> str:
    return f"{m % DAY // 60:02d}:{m % 60:02d}Z"


def test_the_two_reads_the_hours_give():
    """634 item 4(b): "MORNING, from 12 hours to 4 hours before; LATE, from 120 minutes to 45 minutes before"; spec 7.3:
    "a morning read at T-8h and a late read at T-90"."""
    assert MORNING == (510, 240)
    morning = {s for s in range(DAY) if _served(s, MORNING)}
    late = {s for s in range(DAY) if _served(s, LATE)}
    assert set(range(DAY)) - morning == set(range(10 * 60 + 51, 15 * 60 + 20))     # after 10:50Z and before 15:20Z
    assert late == {s % DAY for s in range(12 * 60 + 5, DAY + 4 * 60 + 20 + 1)}
    slate = {s % DAY for s in range(16 * 60, DAY + 3 * 60 + 30 + 1)}               # 16:00Z to 03:30Z
    assert slate <= morning and slate <= late
    # a page is fetched after its run starts: the slate keeps both reads with that allowed for
    assert all(_served(s, MORNING, LATE_START + BOUND) for s in slate)
    assert all(_served(s, LATE, 15) for s in slate)
    # and the times the timer's comment and the Schedule row state are these
    sure = next(s for s in range(15 * 60, DAY) if _served(s, MORNING, LATE_START + BOUND))
    spare = next(s for s in range(12 * 60, DAY) if _served(s, LATE, 15))
    text = _comment(TIMER)
    assert "MORNING: every start from 15:20Z on, through the night and up to 10:50Z the next day" in text
    assert "A start after 10:50Z and before 15:20Z gets NO MORNING read" in text
    assert _hhmm(sure) == "15:51Z" and "from 15:51Z none can" in text
    assert "LATE: every start from 12:05Z to 04:20Z" in text
    assert _hhmm(spare) == "12:20Z" and "From 12:20Z on, a run is due with at least 15 minutes" in text
    assert "every start from 16:00Z to 03:30Z gets both" in text and "Sixteen runs a day" in text
    assert len(_runs()) == 16
    row = _schedule_row()
    for words in ("asked for from eight and a half hours before",
                  "every start from 15:20Z on, through the night to 10:50Z, gets a MORNING read",
                  "a start after 10:50Z and before 15:20Z gets none",
                  "every start from 12:05Z to 04:20Z gets a LATE one",
                  "every start from 16:00Z to 03:30Z gets both", "hourly at :20, hours 00-02 and 11-23 UTC"):
        assert words in row, words


def test_no_run_can_hold_a_lock_at_the_backup_or_in_the_reboot_buffer():
    """691 item 3(a): "the daily backup runs at 09:30 UTC and takes each source's lock without waiting, so a reader that
    holds its lock at that minute makes a failing row. PR 2's plan says how the template's timers keep clear of it."
    From a run's first minute to the last it can live, none touches the backup (its own bound, an hour, included) nor
    H0-3's 04:15 to 05:15; and no run is alive when the next is due."""
    backup = re.fullmatch(r"\*-\*-\* 09:30:00 UTC", _value("sp-backup.timer", "OnCalendar")[0])
    assert backup and _value("sp-backup.service", "TimeoutStartSec") == ["1h"]
    alive = LATE_START + BOUND + STOP
    held = {(run + m) % DAY for run in _runs() for m in range(alive + 1)}
    assert not held & set(range(9 * 60 + 30, 10 * 60 + 30 + 1))
    assert not held & set(range(4 * 60 + 15, 5 * 60 + 15 + 1))
    runs = _runs()
    assert all((b - a) % DAY > alive for a, b in zip(runs, runs[1:] + runs[:1]))
    assert _value(TIMER, "Persistent") == ["false"]                 # a missed read is not made up at another minute


def test_a_reader_waits_for_a_backup_that_catches_up_and_never_starts_one():
    """The hours cannot cover a backup that runs late (sp-backup.timer is Persistent=true): the service is ordered after
    it, as sp-availability-graph.service is, and pulls nothing in."""
    assert _value(SERVICE, "After") == ["network-online.target sp-backup.service"]
    assert not any("sp-backup" in x for x in _lines(SERVICE) if not x.startswith("After="))


# ---- the unit --------------------------------------------------------------------------------------------------------

def test_the_service_runs_the_reader_for_its_instances_source():
    assert _value(SERVICE, "ExecStart") == [
        "/opt/sports-predictor/venv/bin/python cli.py inferred-read --source %i"]      # %i, never the unescaped %I
    for key, value in (("Type", "oneshot"), ("User", "sp"), ("Group", "sp"), ("NoNewPrivileges", "yes"),
                       ("WorkingDirectory", "/opt/sports-predictor"), ("PrivateTmp", "yes"), ("ProtectSystem", "full"),
                       ("EnvironmentFile", "-/etc/sports-predictor/host.env"), ("TimeoutStartSec", "30min")):
        assert _value(SERVICE, key) == [value], key
    assert _value(TIMER, "Unit") == ["sp-inferred@%i.service"] and _value(TIMER, "WantedBy") == ["timers.target"]


def test_the_destroy_reads_the_units_this_pr_ships():
    """private-destroy asks systemd for `sp-inferred@<source>` by name and reads timers.target.wants for the ledger, so
    the shipped names and the [Install] line are what it looks for; and any source name the store accepts is an instance
    name as it stands (systemd.unit's own characters)."""
    for suffix in ("timer", "service"):
        assert (SYSTEMD / f"{destroy.UNIT_PREFIX}.{suffix}").is_file()
    assert all(d.endswith("/timers.target.wants") for d in destroy.WANTS_DIRS)
    taken = [ch for ch in map(chr, range(128)) if store.NAME_RE.fullmatch("a" + ch)]
    assert taken and all(re.fullmatch(r"[A-Za-z0-9:_.\\-]", ch) for ch in taken)


def test_no_failure_page_and_the_reason_is_written():
    assert _value(SERVICE, "OnFailure") == [] and _value(TIMER, "OnFailure") == []
    assert "NO FAILURE PAGE, on purpose: sp_notify's page sends the last lines of the unit's journal off the host" \
        in _comment(SERVICE)


# ---- the key (634 item 2(h)) -----------------------------------------------------------------------------------------

def test_the_key_file_is_passed_to_the_reader_alone_and_once():
    """634 item 2(h): "passed by systemd's LoadCredential to the sp-inferred instances and to the bench's by-hand run
    alone. It is in no unit's environment". Absolute, so a missing file fails the unit (a relative one is looked for
    elsewhere and may be skipped); no SetCredential, which would give a missing file a value."""
    units = sorted(SYSTEMD.glob("*.service"))
    assert len(units) >= 13
    carriers = {u.name: _value(u.name, "LoadCredential") for u in units if _value(u.name, "LoadCredential")}
    assert carriers == {SERVICE: [f"{provider_claude.CREDENTIAL}:{KEY_FILE}"]}      # the name the reader opens
    for unit in [*units, *SYSTEMD.glob("*.timer")]:
        for line in _lines(unit.name):
            key = line.partition("=")[0]
            assert "Credential" not in key or (unit.name, key) == (SERVICE, "LoadCredential"), (unit.name, line)
            assert "ANTHROPIC" not in line.upper() or key == "LoadCredential", (unit.name, line)
    assert "systemd 247 or later" in _comment(SERVICE)


def test_the_runbook_names_the_same_file_and_ships_no_block():
    """642 item 3 Q3: T11's fresh-host paragraph, "beside its timer rows, naming the credential file". Steps in words:
    the architect writes every block the operator runs (198 item 6(i))."""
    rb = RUNBOOK.read_text(encoding="utf-8")
    i = rb.index("- **The inferred reader on a fresh host: `sp-inferred@.timer` and the private stores**")
    para = rb[i:rb.index("\n- **A CHANGED timer on a live host**", i)]
    assert rb.index("**T11. TERMINAL (host): enable.**") < i < rb.index("**T12. TERMINAL (laptop)")
    assert f"`{KEY_FILE}`" in para and "owner root:root, mode 0600" in para and "systemd 247 or later" in para
    for name in (store.SETTING, ledger.CALLS_NAME, ledger.TOKENS_NAME, store.RULED_PRIVATE_DIR,
                 store.PRIVATE_BACKUP_DIR):
        assert f"`{name}`" in para, name
    assert not re.search(r"```|\bsudo\b|systemctl (enable|start|disable|restart)|\btee\b", para)


# ---- the runbook's lists ---------------------------------------------------------------------------------------------

def _schedule_row() -> str:
    return re.search(r"^\| sp-inferred@ \|.*$", RUNBOOK.read_text(encoding="utf-8"), re.M).group(0)


def test_on_timers_by_block_and_the_held_list_never_timers():
    """634 item 5: "Every sp-inferred timer is on THE HELD LIST until my enabling block." The lift takes it off the list
    by its own addendum; its class stays (356 item 2)."""
    lists = c.t11_lists(RUNBOOK)
    assert [n for n, timers in lists.items() if TIMER in timers] == ["TIMERS_BY_BLOCK"]
    rb = RUNBOOK.read_text(encoding="utf-8")
    assert TIMER in re.search(r'^ *HELD="([^"]*)"', rb, re.M).group(1).split()
    row = re.search(rf"^    \| `{re.escape(TIMER)}` \|.*$", rb, re.M).group(0)
    assert '"Every sp-inferred timer is on THE HELD LIST until my enabling block."' in row


def test_nothing_that_starts_by_itself_names_the_bench():
    """634 item 2(l): THE BENCH's refusal under systemd is dropped, and "376 item 2(a) is held instead by a test that no
    unit file, timer or chain names the bench." No file under deploy/ names it, and no resolved chain step does."""
    files = [p for p in sorted((ROOT / "deploy").rglob("*")) if p.is_file() and "__pycache__" not in p.parts]
    assert len(files) > 60 and SYSTEMD / SERVICE in files
    assert [str(p.relative_to(ROOT)) for p in files if b"inferred-bench" in p.read_bytes()] == []
    steps = [s for ch in chains.CHAINS.values() for s in ch.get("steps", [])]
    assert steps and not any(word.startswith("inferred-") for s in steps for word in s)    # nor the reader's command


def test_what_step_5_says_of_the_deploy_and_the_cutover_is_so(tmp_path):
    """The runbook tells the operator to add an instance's name to timers.enabled (addendum 168 item 2). sp_deploy
    then reads it as listed and still counts the template; sp_cutover refuses the whole list, because its name pattern
    has no "@" and 637 item 1 does not open that file to the lane. When it does, the runbook's sentence goes."""
    listed, instance = tmp_path / "timers.enabled", "sp-inferred@example_news.timer"
    listed.write_text(f"sp-backup.timer\n{instance}\n")
    assert TIMER in sp_deploy.timers_state(ROOT, listed)["by_list"]["TIMERS_BY_BLOCK"]

    def systemctl(argv):
        return 0, f"sp-backup.timer loaded active waiting x\n{instance} loaded active waiting x\n"
    assert sp_deploy.active_timers_state(listed, systemctl) == {"active_not_listed": []}
    listed.write_text("sp-backup.timer\n")
    assert sp_deploy.active_timers_state(listed, systemctl) == {"active_not_listed": [instance]}
    assert not sp_cutover.TIMER_NAME.match(instance)
    rb = " ".join(RUNBOOK.read_text(encoding="utf-8").split())
    assert '`sp_cutover.py` cannot carry an instance: its name pattern has no "@"' in rb


def test_the_runbook_names_every_timer_that_makes_up_no_missed_run():
    """Section O's list of the Persistent=false timers, read from the shipped files."""
    off = {t for t in c.shipped_timers() if _value(t, "Persistent") != ["true"]}
    rb = RUNBOOK.read_text(encoding="utf-8")
    at = re.search(r"^        - Of the \d+ timers the pack ships", rb, re.M)
    assert at, "section O's line that counts the timers the pack ships was reworded: point this test at it"
    para = rb[at.start():rb.index("Read the unit under", at.start())]
    assert TIMER in off and not {t for t in off if f"`{t}`" not in para}


# ---- the two caps' names ---------------------------------------------------------------------------------------------

def test_a_host_env_made_from_the_example_leaves_both_caps_unset():
    """637 item 1(d), the NAMES only: the file install.sh copies to a new host sets neither, so the reader refuses."""
    got = c.parse_env_file(HOSTING / "etc" / "host.env.example")
    assert "SP_PRIVATE_DIR" in got and not {ledger.CALLS_NAME, ledger.TOKENS_NAME} & set(got)
    with pytest.raises(store.Refused, match=ledger.CALLS_NAME):
        ledger.read_caps(got.get)


# ---- the receipts' key lines (691 item 3(b)) -------------------------------------------------------------------------

BACKUP = sp_private._record("daily", "example_news") | {           # the shape sp_private writes
    "file": "example_news_2027-01-12.db", "exit": 0, "integrity": "ok", "sha256": "a" * 64, "bytes": 1}
PRUNE = {"kind": sp_private.PRUNE_KIND, "exit": 0, "applied": False,
         "files": {"inferred_calls": [], "example_news": ["example_news_2026-12-01.db", "example_news_2026-12-02.db"]}}


@pytest.mark.parametrize("rec, line", [
    (BACKUP, "example_news example_news_2027-01-12.db integrity=ok"),
    (sp_private._record("daily", "example_news") | {"error": "Refused: the lock\n  is held"},
     "example_news ? integrity=? ERROR Refused: the lock is held"),
    (sp_private._record("daily", None) | {"error": "Refused: SP_PRIVATE_DIR is not a folder"},
     "no source ? integrity=? ERROR Refused: SP_PRIVATE_DIR is not a folder"),
    (PRUNE, "would delete (report-only): example_news 2, inferred_calls 0"),
    (PRUNE | {"applied": True}, "deleted: example_news 2, inferred_calls 0"),
    (PRUNE | {"files": {}}, "would delete (report-only): 0"),
    (PRUNE | {"exit": 1, "files": None, "error": "Refused: the folder does not exist"},
     "would delete (report-only): ? ERROR Refused: the folder does not exist"),
    # SQLite's answer on a damaged copy runs over several lines: one receipt stays one row of the table
    (BACKUP | {"exit": 1, "integrity": "*** in database main ***\nPage 26: never used",
               "error": "RuntimeError: integrity_check: *** in database main ***\nPage 26: never used"},
     "example_news example_news_2027-01-12.db integrity=*** in database main *** Page 26: never used ERROR "
     "RuntimeError: integrity_check: *** in database main *** Page 26: never used"),
    # a malformed line never takes the whole table down (law 4: what is not a list of files has no count)
    (PRUNE | {"files": ["a.db"]}, "would delete (report-only): ?"),
    (PRUNE | {"files": {"example_news": None, "other": "a.db"}}, "would delete (report-only): example_news ?, other ?"),
    ({"kind": "private-backup"}, "no source ? integrity=?"),
])
def test_the_key_line_names_the_source_and_the_cause(rec, line):
    """691 item 3(b): "naming the source and the error". Counts only: a pruned file's name is not printed, and a count
    the receipt does not hold prints "?", never 0 (law 4)."""
    assert sp_receipts.key_line(rec) == line


def test_a_failing_private_backup_is_read_by_name_in_the_table(tmp_path, monkeypatch, capsys):
    """691 item 3: "I read it by name before a tag", and "failed() is not touched": the exit alone still decides."""
    ts = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    recs = [BACKUP, sp_private._record("daily", "inferred_calls") | {"error": "Refused: its lock is held"}, PRUNE]
    log = tmp_path / "receipts.jsonl"
    log.write_text("".join(json.dumps({"ts": ts, "host": "h", "release": "v9.9.9", **r}) + "\n" for r in recs))
    monkeypatch.setattr(c, "HOST_ENV", tmp_path / "absent.env")
    monkeypatch.setattr(c, "_DOTENV_CACHE", {})
    monkeypatch.setenv("SP_RECEIPTS", str(log))
    monkeypatch.setenv("SP_HOST_NAME", "testhost")
    assert sp_receipts.main(["--since", "24h"]) == 0
    out = capsys.readouterr().out
    assert "3 lines, 1 failing" in out
    rows = [ln for ln in out.splitlines() if ln.startswith("| ") and "time (UTC)" not in ln]
    assert "| private-backup | **1** |" in rows[0]
    assert "inferred_calls ? integrity=? ERROR Refused: its lock is held" in rows[0]


# ---- the two secret lists (634 item 2(h)) ----------------------------------------------------------------------------

def test_the_two_secret_lists_differ_by_the_one_name_the_fence_keeps_out():
    """634 item 2(h): "The name ANTHROPIC_API_KEY stands in the two secret lists, which the build makes agree."
    record.py's list is made whole here (API_BASKETBALL_KEY, which it lacked, and the new name). sp_common.py is not
    among the files 637 item 1 lifts for the lane, and a closing imports it, so its list waits on the architect. This
    test holds the difference at exactly that one name; when sp_common.py gains it, the first line reads set()."""
    assert set(record._SECRET_ENV) - set(c.SECRET_ENV) == {"ANTHROPIC_API_KEY"}
    assert set(c.SECRET_ENV) - set(record._SECRET_ENV) == set()
    assert len(set(record._SECRET_ENV)) == len(record._SECRET_ENV)


def test_the_record_redacts_both_new_names_values(monkeypatch):
    """A synthetic value set under each name is gone from a redacted line. This covers a value in the environment only:
    the reader's own key is never there (it comes from the credential file)."""
    for name in ("API_BASKETBALL_KEY", "ANTHROPIC_API_KEY"):
        monkeypatch.setenv(name, "synthetic-value-0001")
        assert "synthetic-value-0001" not in record.redact("the answer was synthetic-value-0001 there")
        monkeypatch.delenv(name)
