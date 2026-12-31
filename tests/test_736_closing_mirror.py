"""ADDENDUM 736 ITEM 3 IN THE CLOSING RUN AND THE SLATE, with the REAL queue and the REAL publisher (ARCHITECT
2026-12-20, addendum 739 item 2 Q1: "The test fails if the publisher's fetch or push, or any call to the mirror's
remote, runs while the database lock is held: in a chain with its freshens and its re-card, in a closing run and in the
slate."). The chain's is tests/test_736_mirror_off_lock.py; these are the closing's and the slate's, on the closing-run
test frame (tests/test_closing_runs.py: a SCRATCH schedule in a throwaway DB, every step, page and notification faked,
the network blocked), with the mirror's clone, queue and remote under tmp: a bare repo, a path that does not exist
(fails fast), or a git remote helper that never answers (hangs). Every value is synthetic.

Then 736 item 3(b)3 at the closing's level: "an outage (the remote hanging, and the remote failing fast), a restart
with a publication pending, and a newer forecast written while an older publication is pending. In each, a closing
due in the window starts on time, pending files survive, the next successful push carries them, and a stale retry
never replaces a newer file". And 739 item 2 Q3, the capture beside the publication."""
import os
import subprocess
import threading
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

from tests.test_736_mirror_off_lock import (  # noqa: F401  (net_guard is a fixture)
    _alive, _bare, _db_lock_free, _hang_remote, _log, _tree, net_guard)
from tests.test_closing_runs import (  # noqa: F401  (box is a fixture)
    NOW, REAL_PUBLISH, REAL_QUEUE, at, box, c, call_pages, lock_free, mc, receipts, runs)
from tests.test_slate_run import NFL_FILE, et, slate_pages, slates, the_day, tick

import exports_mirror as em  # noqa: E402  (deploy/hosting is on the path once the frame is imported)
import sp_receipts  # noqa: E402

REAL_PUBLISH_TICK = mc.publish_tick
REAL_GUARD = mc.publish_guard_s

pytestmark = pytest.mark.usefixtures("nfl_market_only_off")


def real_mirror(box, monkeypatch, remote: str | None = None) -> str:
    """The box's mirror made real: the clone, its queue and its lock under tmp, a local remote, the closing's own
    mirror_queue and mirror_publish (the install's push stays faked)."""
    monkeypatch.setenv("SP_EXPORTS_MIRROR_DIR", str(box.tmp / "mirror" / "clone"))
    remote = remote or _bare(box.tmp)
    monkeypatch.setenv("SP_EXPORTS_MIRROR_REMOTE", remote)
    monkeypatch.setattr(mc, "mirror_queue", REAL_QUEUE)
    monkeypatch.setattr(mc, "mirror_publish", REAL_PUBLISH)
    return remote


def mirror_lines():
    return [r for r in receipts() if r["kind"] == "mirror"]


def spy_publisher(monkeypatch, events: list):
    real = em.run_publisher

    def spy(*a, **k):
        events.append(("publisher", lock_free()))
        return real(*a, **k)
    monkeypatch.setattr(em, "run_publisher", spy)


def on_remote(remote: str, box, name: str) -> bytes | None:
    """The bytes of exports/<name> as the mirror holds them (its dated copy; the role is the box's, laptop)."""
    hits = [v for k, v in _tree(remote, box.tmp).items() if k.startswith("laptop/") and k.endswith("/" + name)
            and "/latest/" not in k]
    return hits[0] if hits else None


# ============================================================================ (b)1 in the closing and the slate ==

def test_q1_a_closing_run_by_hand_waits_on_no_network_under_the_lock(box, net_guard, monkeypatch):
    """The closing's page, closing file and snapshot under the lock; the publisher once the lock is released; the
    remote holds the closing file. The guard (net_guard) fails the test on any network process or socket under the
    lock, or the lock taken while a network child runs."""
    remote = real_mirror(box, monkeypatch)
    events: list = []
    spy_publisher(monkeypatch, events)
    assert mc.run("NFL", start=at(35), now=NOW) == 0
    r = runs()[-1]
    assert r["exit"] == 0 and r["outcomes"]["mirrored"] == "pending" and events == [("publisher", True)]
    (m,) = mirror_lines()
    assert m["unit"] == "closing" and m["exit"] == 0 and m["published"] == [r["mirror"]["queued"]]
    assert m["outcomes"] == {"generated": "1 queued", "mirrored": "pushed", "notified": "none needed"}
    name = r["closing_file"]["file"].split("/", 1)[1]
    assert on_remote(remote, box, name) == (box.repo / r["closing_file"]["file"]).read_bytes()
    assert net_guard == []


def test_q1_a_watch_tick_of_two_closings_publishes_once_after_the_last(box, net_guard, monkeypatch):
    """Two families due in one tick: both closings run first (each queuing under its own lock), then ONE publication
    for both, outside every lock; the second entry carries the first's file (the first left the queue, 739 1(a))."""
    remote = real_mirror(box, monkeypatch)
    events: list = []
    spy_publisher(monkeypatch, events)
    real_run = mc.run
    monkeypatch.setattr(mc, "run", lambda **k: events.append(("closing", k["family"])) or real_run(**k))
    assert mc.watch(now=NOW, families=("NFL", "SOCCER")) == 0
    assert events == [("closing", "NFL"), ("closing", "SOCCER"), ("publisher", True)]
    (m,) = mirror_lines()
    q = [r["mirror"]["queued"] for r in runs()]
    assert m["exit"] == 0 and m["queued"] == q and m["published"] == q[1:] and m["left_queue"] == q[:1]
    for r in runs():
        name = r["closing_file"]["file"].split("/", 1)[1]
        assert on_remote(remote, box, name) == (box.repo / r["closing_file"]["file"]).read_bytes()
    assert net_guard == []


def test_q1_the_slate_links_and_snapshots_under_the_lock_then_pushes_then_pages(box, net_guard, monkeypatch):
    """739 item 2 Q2 with the real publisher: "the link, the hook and the snapshot are under the lock; the lock is
    released; the publisher runs; the page goes only once the slate's entry is pushed". The slate file is on the
    remote before the page."""
    the_day(box, monkeypatch)
    remote = real_mirror(box, monkeypatch)
    events: list = []
    spy_publisher(monkeypatch, events)
    fake_page = mc.page_phone

    def page(title, body, priority="default"):
        events.append(("page", title, on_remote(remote, box, Path(NFL_FILE).name) is not None, lock_free()))
        return fake_page(title, body, priority)
    monkeypatch.setattr(mc, "page_phone", page)
    assert tick(et(7, 0)) == 0
    (s,) = slates()
    assert s["exit"] == 0 and s["push"]["exit"] == 0 and s["push"]["mirrored"] == "pushed"
    assert events == [("publisher", True), ("page", "NFL slate 2026-10-18", True, True)]
    assert on_remote(remote, box, Path(NFL_FILE).name) == (box.repo / NFL_FILE).read_bytes()
    assert len(slate_pages(box)) == 1 and net_guard == []


def test_q1_a_slate_whose_remote_fails_fails_its_attempt_pages_run_by_hand_and_never_under_the_lock(
        box, net_guard, monkeypatch):
    the_day(box, monkeypatch)
    real_mirror(box, monkeypatch, remote=str(box.tmp / "nowhere.git"))
    assert tick(et(7, 0)) == mc.NOTIFIED
    (s,) = slates()
    assert s["failed"] == "push" and s["push"]["exit"] == 1 and slate_pages(box) == []
    assert s["push"]["mirrored"] == "failed (exit 1)" and sp_receipts.failed(s)
    assert len(box.notes) == 1 and box.notes[0].startswith("SLATE NFL FAILED: mirror push (exit 1) — RUN BY HAND")
    (m,) = mirror_lines()
    assert m["unit"] == "slate" and m["exit"] == 1 and m["pending"] == [s["push"]["queued"]]
    assert (box.repo / NFL_FILE).is_file() and net_guard == []                       # it stands; the next push


# ====================================================================== (b)3 at the closing's level ==

def test_b3_outage_the_remote_hangs_the_lock_stays_free_and_the_next_closing_starts_on_time(box, net_guard,
                                                                                         monkeypatch):
    """THE REMOTE HANGS. The tick's closing runs and pages; its publisher is killed at its bound (its process group
    with it); the DB lock is free the whole time; the mirror line is timed out and counts as failing; the closing's
    exit is 0. The next closing (T-35 fifteen minutes on) starts at its tick, and its publication, the remote back,
    carries both closing files."""
    good = _bare(box.tmp)
    real_mirror(box, monkeypatch, remote=_hang_remote(box.tmp, monkeypatch))
    monkeypatch.setattr(mc, "MIRROR_TIMEOUT_S", 3)
    free: list[bool] = []
    stop = threading.Event()

    def probe():
        while not stop.is_set():
            if (box.tmp / "hang.pids").exists():
                free.append(_db_lock_free())
            time.sleep(0.1)
    t = threading.Thread(target=probe)
    t.start()
    try:
        t0 = time.monotonic()
        assert mc.watch(now=NOW, families=("NFL",)) == 0
        took = time.monotonic() - t0
    finally:
        stop.set()
        t.join()
    assert took < 30 and free and all(free)
    first = runs()[-1]
    assert first["exit"] == 0 and len(call_pages(box)) == 1
    (m,) = mirror_lines()
    assert m["exit"] is None and m["timed_out"] and m["bound_s"] == 3 and sp_receipts.failed(m)
    assert m["outcomes"]["mirrored"] == "timed out after 3s" and m["pending"] == [first["mirror"]["queued"]]
    time.sleep(0.5)
    assert not any(_alive(int(p)) for p in (box.tmp / "hang.pids").read_text().split())
    monkeypatch.setenv("SP_EXPORTS_MIRROR_REMOTE", good)
    assert mc.watch(now=NOW + timedelta(minutes=15), families=("NFL",)) == 0
    second = runs()[-1]
    assert second["exit"] == 0 and second["run_start"] == (NOW + timedelta(minutes=15)).strftime("%Y-%m-%dT%H:%M:%SZ")
    assert mirror_lines()[-1]["exit"] == 0 and em.pending_ids() == []
    for r in (first, second):
        assert on_remote(good, box, r["closing_file"]["file"].split("/", 1)[1]) is not None
    assert net_guard == []


def test_b3_outage_the_remote_failing_fast_notified_once_per_publication_and_carried_when_back(box, monkeypatch):
    """THE REMOTE FAILS FAST. Each failed publication is receipted (failing) and notified ONCE through the closing's
    channels; a tick with nothing new to publish sends nothing; the closings run at their ticks; the first publication
    once the remote is back carries every closing file."""
    good = _bare(box.tmp)
    real_mirror(box, monkeypatch, remote=str(box.tmp / "nowhere.git"))
    assert mc.watch(now=NOW, families=("NFL",)) == 0
    assert mc.watch(now=NOW + timedelta(minutes=1), families=("NFL",)) == 0         # nothing queued: no publication
    assert mc.watch(now=NOW + timedelta(minutes=2), families=("SOCCER",)) == 0
    assert [r["exit"] for r in runs()] == [0, 0] and [m["exit"] for m in mirror_lines()] == [1, 1]
    notices = [p["body"] for p in box.pages if p["body"].startswith("Closing ")]
    assert len(notices) == 2 and all("exports mirror push FAILED (exit 1)" in n for n in notices)
    assert notices[0].startswith("Closing NFL") and notices[1].startswith("Closing SOCCER")
    assert [m["outcomes"]["notified"] for m in mirror_lines()] == ["taken (card+screen)"] * 2
    monkeypatch.setenv("SP_EXPORTS_MIRROR_REMOTE", good)
    assert mc.watch(now=NOW + timedelta(minutes=15), families=("NFL",)) == 0
    last = runs()[-1]
    assert last["exit"] == 0 and last["run_start"] == (NOW + timedelta(minutes=15)).strftime("%Y-%m-%dT%H:%M:%SZ")
    assert mirror_lines()[-1]["exit"] == 0 and em.pending_ids() == []
    assert len([p for p in box.pages if p["body"].startswith("Closing ")]) == 2         # no notice for a success
    for r in runs():
        assert on_remote(good, box, r["closing_file"]["file"].split("/", 1)[1]) is not None


def test_b3_a_restart_between_the_lock_s_release_and_the_push_leaves_it_to_the_next_tick(box, monkeypatch):
    """The watch stops after its closing released the lock and before its publication (a restart, a kill): the
    publication was written down beside its entry, under the lock, so the next tick publishes it although no closing
    of its own queues anything; the remote gets the file; the mark is struck off."""
    remote = real_mirror(box, monkeypatch)

    def killed(tick, fams=(), now=None, feed_probe=None):
        raise SystemExit("the watch stopped here")
    monkeypatch.setattr(mc, "publish_tick", killed)
    with pytest.raises(SystemExit):
        mc.watch(now=NOW, families=("NFL",))
    r = runs()[-1]
    assert r["exit"] == 0 and em.pending_ids() == [r["mirror"]["queued"]] and mirror_lines() == []
    assert [j["entry"] for j in mc._mark_jobs()] == [r["mirror"]["queued"]]
    # the watch starts again: a new tick holds nothing of the old one in memory (the publication is on disk alone)
    monkeypatch.setattr(mc, "publish_tick", REAL_PUBLISH_TICK)
    steps = len(box.steps)
    assert mc.watch(now=NOW + timedelta(minutes=1), families=("NFL",)) == 0          # no closing due: none runs
    assert len(box.steps) == steps and len(runs()) == 1
    (m,) = mirror_lines()
    assert m["exit"] == 0 and m["published"] == [r["mirror"]["queued"]] and em.pending_ids() == []
    assert mc._mark_jobs() == []
    assert on_remote(remote, box, r["closing_file"]["file"].split("/", 1)[1]) == \
        (box.repo / r["closing_file"]["file"]).read_bytes()


def test_b3_a_deferred_publication_waits_for_the_guard_and_a_later_tick_carries_it(box, monkeypatch):
    """Another closing's T-35 inside publish_guard_s(): the tick does not publish (the push never holds the watch into
    that closing's tick); the entry stays pending and written down; that closing runs at its tick; the tick after it
    publishes both."""
    remote = real_mirror(box, monkeypatch)
    monkeypatch.setattr(mc, "publish_guard_s", lambda: 20 * 60)          # NFL 305's T-35 (NOW+15m) is inside it
    assert mc.watch(now=NOW, families=("NFL",)) == 0
    first = runs()[-1]
    assert mirror_lines() == [] and em.pending_ids() == [first["mirror"]["queued"]]
    assert [j["entry"] for j in mc._mark_jobs()] == [first["mirror"]["queued"]]
    monkeypatch.setattr(mc, "publish_guard_s", lambda: 160)
    assert mc.watch(now=NOW + timedelta(minutes=15), families=("NFL",)) == 0
    second = runs()[-1]
    assert second["run_start"] == (NOW + timedelta(minutes=15)).strftime("%Y-%m-%dT%H:%M:%SZ")
    (m,) = mirror_lines()
    assert m["exit"] == 0 and m["queued"] == [first["mirror"]["queued"], second["mirror"]["queued"]]
    assert em.pending_ids() == [] and mc._mark_jobs() == []
    for r in (first, second):
        assert on_remote(remote, box, r["closing_file"]["file"].split("/", 1)[1]) is not None


def test_b3_a_newer_forecast_written_while_an_older_publication_is_pending(box, monkeypatch):
    """A file the closings do not own (the window's, rewritten by a chain between them) is queued with the first
    closing, whose push fails; it is rewritten; the next closing queues the newer bytes. The next successful push
    carries the first closing's file and the newer window file, and no commit after it carries the older bytes."""
    good = _bare(box.tmp)
    real_mirror(box, monkeypatch, remote=str(box.tmp / "nowhere.git"))
    w = box.repo / "exports" / "window_24h.json"
    w.write_text('{"forecast": "older"}')
    assert mc.watch(now=NOW, families=("NFL",)) == 0
    first = runs()[-1]
    assert mirror_lines()[-1]["exit"] == 1 and em.pending_ids() == [first["mirror"]["queued"]]
    w.write_text('{"forecast": "newer"}')
    os.utime(w, (time.time() + 5, time.time() + 5))
    monkeypatch.setenv("SP_EXPORTS_MIRROR_REMOTE", good)
    assert mc.watch(now=NOW + timedelta(minutes=15), families=("NFL",)) == 0
    second = runs()[-1]
    m = mirror_lines()[-1]
    assert m["exit"] == 0 and em.pending_ids() == []
    tree = _tree(good, box.tmp)
    assert tree["laptop/latest/window_24h.json"] == b'{"forecast": "newer"}'
    assert [v for k, v in tree.items() if k.endswith("/window_24h.json")] == [b'{"forecast": "newer"}'] * 2
    for r in (first, second):
        assert on_remote(good, box, r["closing_file"]["file"].split("/", 1)[1]) is not None
    log = _log(good)            # newest first: the failed attempt's local commit went BEFORE the newer one, never after
    def show(rev):
        return subprocess.run(["git", "--git-dir", good, "show", f"{rev}:laptop/latest/window_24h.json"],
                              capture_output=True, check=True).stdout
    assert len(log) == 2 and show("main~1") == b'{"forecast": "older"}' and show("main") == b'{"forecast": "newer"}'
    assert em.publish_after_lock("u", "r", "again", [], timeout_s=60)["exit"] == 0    # a later pass: nothing older
    assert _tree(good, box.tmp)["laptop/latest/window_24h.json"] == b'{"forecast": "newer"}' and _log(good) == log


# ================================================================ 739 item 2 Q3: the capture beside it ==

def _host(monkeypatch):
    monkeypatch.setenv("SP_EXPORTS_MIRROR_ROLE", "host")


def test_q3_a_closing_by_hand_captures_after_its_publisher_taking_the_lock_again(box, monkeypatch):
    """739 item 2 Q3: "A closing run by hand takes its capture after its publisher, taking the lock again as the
    watch's captures do"."""
    _host(monkeypatch)
    real_mirror(box, monkeypatch)
    events: list = []
    spy_publisher(monkeypatch, events)
    monkeypatch.setattr(mc, "run_capture", lambda argv: events.append(("capture", lock_free())) or 0)
    assert mc.run("NFL", start=at(35), now=NOW) == 0
    assert events == [("publisher", True), ("capture", False)]
    assert mirror_lines()[-1]["exit"] == 0


def test_q3_a_capture_whose_publication_is_pending_runs_at_its_time_and_says_so(box, monkeypatch):
    """ADDED by 739 Q3: "A publication still pending then [...] is not a failure. The capture runs at its time [...]
    and its line says the publication was pending." Deferred by the guard: the capture runs, asked with
    --publication pending."""
    _host(monkeypatch)
    real_mirror(box, monkeypatch)
    monkeypatch.setattr(mc, "publish_guard_s", lambda: 20 * 60)
    assert mc.watch(now=NOW, families=("NFL",)) == 0
    assert mirror_lines() == [] and len(box.captures) == 1
    argv = box.captures[0]
    assert argv[:2] == ["--family", "NFL"] and argv[-2:] == ["--publication", "pending"]


def test_q3_a_capture_for_a_push_known_to_have_failed_is_skipped_coded_push_failed(box, monkeypatch):
    _host(monkeypatch)
    real_mirror(box, monkeypatch, remote=str(box.tmp / "nowhere.git"))
    assert mc.watch(now=NOW, families=("NFL",)) == 0
    assert box.captures == []
    caps = [r for r in receipts() if r.get("kind") == "odds_capture"]
    assert [(x["family"], x["code"], x["asked"]) for x in caps] == [("NFL", "PUSH_FAILED", False)]


def test_review_r2_a_capture_whose_publication_was_pruned_into_a_failed_push_is_skipped_push_failed(
        box, monkeypatch):
    """Round two's finding on #1327: NFL and SOCCER close in one tick; SOCCER's snapshot holds NFL's closing file, so
    NFL's entry is pruned into it (739 1(a)); the one push of the tick fails. NFL's publication rode on that push, so
    its capture is skipped and coded PUSH_FAILED as SOCCER's is, never run as pending; one notice for the tick."""
    _host(monkeypatch)
    real_mirror(box, monkeypatch, remote=str(box.tmp / "nowhere.git"))
    assert mc.watch(now=NOW, families=("NFL", "SOCCER")) == 0
    (m,) = mirror_lines()
    q = [r["mirror"]["queued"] for r in runs()]
    assert m["exit"] == 1 and m["left_queue"] == q[:1] and m["states"] == {e: "failed" for e in q}
    assert box.captures == []
    caps = [r for r in receipts() if r.get("kind") == "odds_capture"]
    assert sorted((x["family"], x["code"], x["asked"]) for x in caps) == [("NFL", "PUSH_FAILED", False),
                                                                          ("SOCCER", "PUSH_FAILED", False)]
    assert m["outcomes"]["notified"].startswith("taken")


# ========================================================================= #1251, riding (736 item 3(d)) ==

def test_1251_a_raise_after_the_page_never_crashes_the_print_and_the_tick_goes_on(box, monkeypatch, capsys):
    """#1251: a raise after the page and before the push left rec["push"] None and the success print raised
    TypeError, so the rest of the watch tick was lost. The print now reads the mirror's entry safely and says the run
    FAILED after its page (it is receipted `failed: error`, exit 0, and is not run again); the tick's later closing
    runs. Here the raise is the snapshot's (a raise of any kind from the code between the page and the queue)."""
    calls = []

    def boom(label="closing"):
        calls.append(label)
        if len(calls) == 1:
            raise RuntimeError("synthetic raise after the page")
        return {"queued": f"{len(calls):020d}-{label}", "files": 1, "bulletins": 0, "skipped": 0}
    monkeypatch.setattr(mc, "mirror_queue", boom)
    assert mc.watch(now=NOW, families=("NFL", "SOCCER")) == 0
    nfl, soc = runs("NFL")[-1], runs("SOCCER")[-1]
    assert nfl["exit"] == 0 and nfl["failed"] == "error" and "RuntimeError" in nfl["error"]
    assert soc["exit"] == 0 and "failed" not in soc                            # the tick went on
    out = capsys.readouterr().out
    assert ("✗ closing-run NFL: page accepted, then FAILED (error: RuntimeError: synthetic raise after the page)"
            in out)
    assert "✓ closing-run NFL" not in out and "✓ closing-run SOCCER" in out
    assert mc.watch(now=NOW + timedelta(minutes=1), families=("NFL",)) == 0                 # not run again
    assert len(runs("NFL")) == 1


# ============================================================ the item 3 PR's review, at the closing's level ==

def _another_entry_fails(monkeypatch) -> str:
    """The real publisher, then ANOTHER run's later entry failing in the same pass (a chain step queued while the
    publication ran): the pass exits 1 and counts as failing, the closing's or the slate's own entry published."""
    real = em.run_publisher
    other = "9" * 20 + "-1"                                   # after every real entry id

    def run(label, timeout_s=em.PUBLISH_TIMEOUT_S):
        r = real(label, timeout_s)
        res = dict(r.get("result") or {})
        res.update(pending=list(res.get("pending") or []) + [other], failed_entry=other, ok=False)
        return {**r, "exit": 1, "result": res, "tail": ["push rejected (synthetic: another run's entry)"]}
    monkeypatch.setattr(em, "run_publisher", run)
    return other


def test_review_a_capture_whose_own_publication_was_pushed_runs_though_another_entry_failed(box, monkeypatch):
    """The review's finding: PUSH_FAILED was read from the pass's exit, which counts other runs' entries too. 739
    item 2 Q3 skips a capture only for a push KNOWN TO HAVE FAILED: the closing's own entry was published, so its
    capture runs as any other, and the closing sends no notice for another run's failure (that run's to send)."""
    _host(monkeypatch)
    real_mirror(box, monkeypatch)
    _another_entry_fails(monkeypatch)
    assert mc.watch(now=NOW, families=("NFL",)) == 0
    (m,) = mirror_lines()
    r = runs()[-1]
    assert m["exit"] == 1 and sp_receipts.failed(m) and m["states"] == {r["mirror"]["queued"]: "published"}
    assert m["notified"] == {"took": None, "own_pushed": True}
    assert len(box.captures) == 1 and "--publication" not in box.captures[0]
    assert not [x for x in receipts() if x.get("kind") == "odds_capture" and x.get("code") == "PUSH_FAILED"]
    assert not [n for n in box.notes if "exports mirror push FAILED" in n]


def test_review_a_capture_whose_publication_waited_on_the_mirror_s_lock_is_pending_not_failed(box, monkeypatch):
    """The publisher gave up on the mirror's lock (another writer held it past its wait) and tried nothing: the
    closing's publication is PENDING, not known to have failed, so the capture runs at its time and says so."""
    _host(monkeypatch)
    real_mirror(box, monkeypatch)
    monkeypatch.setattr(em, "run_publisher", lambda label, timeout_s=90: {
        "exit": 1, "tail": ["EXPORTS-MIRROR host: not pushed — mirror lock held"], "seconds": 60.0,
        "result": {"published": [], "pending": em.pending_ids(), "why": "mirror lock held"}})
    assert mc.watch(now=NOW, families=("NFL",)) == 0
    (m,) = mirror_lines()
    assert m["exit"] == 1 and list(m["states"].values()) == ["pending"]
    assert len(box.captures) == 1 and box.captures[0][-2:] == ["--publication", "pending"]


@pytest.mark.parametrize("pending", [True, False])
def test_review_a_pending_publication_is_said_on_the_parent_s_console_line_and_the_table_s_key_line(
        box, monkeypatch, capsys, pending):
    """739 item 2 Q3: "its line says the publication was pending". The child's console is discarded (run_capture,
    #1244 (b)), so the operator reads the parent's console line and the receipts table's key line: both say it when
    the publication was pending (deferred here), and neither changes when it was pushed."""
    _host(monkeypatch)
    real_mirror(box, monkeypatch)
    if pending:
        monkeypatch.setattr(mc, "publish_guard_s", lambda: 20 * 60)

    def child(argv):                  # the line the real child writes: its receipt, `publication` when asked so
        pub = argv[argv.index("--publication") + 1] if "--publication" in argv else None
        c.append_receipt({"kind": "odds_capture", "family": argv[1], "run_id": argv[3], "code": "OK", "asked": True,
                          "games": 3, "paired": 3, "unpaired": 0, "exit": 0, **({"publication": pub} if pub else {})})
        return 0
    monkeypatch.setattr(mc, "run_capture", child)
    assert mc.watch(now=NOW, families=("NFL",)) == 0
    assert (mirror_lines() == []) is pending
    (cap,) = [r for r in receipts() if r.get("kind") == "odds_capture"]
    said = [ln.strip().rsplit(" · ", 1)[0] for ln in capsys.readouterr().out.splitlines()
            if ln.strip().startswith("· odds capture NFL: OK")]
    if pending:
        assert cap["publication"] == "pending"
        assert said == ["· odds capture NFL: OK · 3 of 3 paired · the closing's publication pending"]
        assert sp_receipts.key_line(cap) == ("NFL odds capture OK asked; 3 of 3 paired; the closing's publication "
                                             "pending")
    else:                             # the published case, as it was
        assert "publication" not in cap
        assert said == ["· odds capture NFL: OK · 3 of 3 paired"]
        assert sp_receipts.key_line(cap) == "NFL odds capture OK asked; 3 of 3 paired"
    assert not sp_receipts.failed(cap)


def test_review_a_slate_whose_own_entry_was_pushed_pages_though_another_entry_failed(box, monkeypatch):
    """739 item 2 Q2's order stands (link, push, page); the page waits on the slate's OWN entry, never on the
    pass's exit: published, the page goes, and no RUN BY HAND line is sent for another run's failure."""
    the_day(box, monkeypatch)
    real_mirror(box, monkeypatch)
    _another_entry_fails(monkeypatch)
    assert tick(et(7, 0)) == 0
    (s,) = slates()
    assert s["exit"] == 0 and s["push"]["state"] == "published" and "failed" not in s
    assert len(slate_pages(box)) == 1 and not [n for n in box.notes if "FAILED" in n or "RUN BY HAND" in n]
    (m,) = mirror_lines()
    assert m["exit"] == 1 and m["notified"] == {"took": None, "own_pushed": True}


def _second_watch_in_the_slate_s_publication(monkeypatch) -> list:
    """Another watch process that takes the chain lock once the first slate has released it, while that slate's
    publisher runs (before its receipt line): run here inside the first slate's publication, one UTC second on (its
    own run id, so #442's export-path refusal does not stop it). Returns [the lock free then, its tick's exit]."""
    inner, seen = mc.mirror_publish, []

    def publish(jobs, unit="closing", say=None):
        if unit == "slate" and not seen:
            seen.append(lock_free())
            seen.append(tick(et(7, 0) + timedelta(seconds=1)))
        return inner(jobs, unit=unit, say=say)
    monkeypatch.setattr(mc, "mirror_publish", publish)
    return seen


def test_review_a_second_watch_during_a_slate_s_publication_is_superseded_and_pages_nothing(box, monkeypatch):
    """The #1327 review: 739 item 2 Q2 writes the slate's receipt line after the lock's release, so a second watch
    process that took the lock while the first slate published read no attempt in the receipts (380.4), ran the slate
    again and paged it twice. The slate in flight (_slate_flight), taken under the lock and held to the receipt line,
    supersedes it: one attempt, one push, one page, the one receipt line per attempt kept."""
    the_day(box, monkeypatch)
    seen = _second_watch_in_the_slate_s_publication(monkeypatch)
    assert tick(et(7, 0)) == 0
    assert seen == [True, 0]
    s2, s1 = slates()                 # the second's line is written first, inside the first's publication
    assert s2["superseded"] is True and s2["why"] == "a slate in flight in another process" and "attempt" not in s2
    assert s2["run_id"] != s1["run_id"] and (s1["attempt"], s1["exit"]) == (1, 0)
    assert box.pushes == ["slate"] and len(slate_pages(box)) == 1
    assert mc.slate_state("NFL", "2026-10-18") == {"success": True, "attempts": 1}


def test_review_a_second_watch_during_a_third_attempt_s_publication_never_makes_a_fourth(box, monkeypatch):
    """The same with two failed attempts on file: the third's publication fails; the second watch is superseded, so
    the day holds three attempts, never four. The slate in flight ends with the third's line: nothing is left held,
    and a later tick runs nothing."""
    the_day(box, monkeypatch)
    for n in (1, 2):
        c.append_receipt({"kind": "slate", "family": "NFL", "date": "2026-10-18", "run_id": f"r{n}", "attempt": n,
                          "exit": mc.NOTIFIED, "failed": "push", "queued_at": "2026-10-18T11:00:00Z"})
    box.publish_rc = 1
    seen = _second_watch_in_the_slate_s_publication(monkeypatch)
    assert tick(et(7, 0)) == mc.NOTIFIED and seen == [True, 0]
    assert [(s.get("attempt"), s.get("why")) for s in slates()] == [
        (1, None), (2, None), (None, "a slate in flight in another process"), (3, None)]
    assert mc.slate_state("NFL", "2026-10-18") == {"success": False, "attempts": 3} and box.pushes == ["slate"]
    flight = mc._slate_flight("NFL")
    assert flight is not None         # released with the third's receipt line
    flight.close()
    assert tick(et(7, 5)) == 0 and len(slates()) == 4 and box.pushes == ["slate"]


def test_review_a_closing_that_cannot_start_while_the_feed_is_down_defers_no_publication(box, monkeypatch):
    """The review's note: a tick's publication deferred for an MLB closing that cannot start (the feed does not
    answer: a miss on every tick) protected nothing and could wait for as long as starts overlapped. With the tick's
    own answer that the feed is down, a feed family's closing defers nothing (slate_ahead's rule; no probe here)."""
    real_mirror(box, monkeypatch)
    done: list = []
    monkeypatch.setattr(mc, "mirror_publish", lambda jobs, unit="closing", say=None: done.append(jobs) or
                        {"exit": 0, "states": {j["entry"]: "published" for j in jobs}})
    monkeypatch.setattr(mc, "closing_ahead", lambda fams, at, skip=frozenset():
                        {"family": "MLB", "start": NOW + timedelta(minutes=36), "run_at": NOW + timedelta(minutes=1)}
                        if "MLB" in fams else None)
    job = {"family": "NFL", "run_id": "r1", "entry": "0" * 19 + "1-1", "label": "Closing NFL"}
    t1 = {"mirror": [dict(job)]}
    mc.publish_tick(t1, ("NFL", "MLB"), lambda: NOW, {"ok": True, "detail": "answered"})
    assert t1["mirror_result"]["deferred"].startswith("MLB ") and done == []
    t2 = {"mirror": [dict(job)]}
    mc.publish_tick(t2, ("NFL", "MLB"), lambda: NOW, {"ok": False, "detail": "no answer"})
    assert "rec" in t2["mirror_result"] and [j["entry"] for j in done[0]] == [job["entry"]]
    mc.publish_tick({}, ("NFL", "MLB"), lambda: NOW)                    # struck off: nothing written down remains
    assert len(done) == 1


def test_850_a_closing_the_tick_has_recorded_as_refused_defers_no_publication(box, monkeypatch):
    """ARCHITECT 2026-12-31, addendum 850 item 2: "the hold leaves out the starts of closings that the tick has recorded as
    refused". A machine's setting breaks while a publication waits: the refused closing starts no chain, on this tick or the
    next, yet its start stayed open to T-5 and held the publication for half an hour."""
    remote = real_mirror(box, monkeypatch)
    monkeypatch.setattr(mc, "publish_guard_s", lambda: 20 * 60)          # NFL 305's T-35 (NOW+15m) is inside it
    assert mc.watch(now=NOW, families=("NFL",)) == 0
    first = runs()[-1]
    entry = first["mirror"]["queued"]
    monkeypatch.setattr(mc, "publish_guard_s", REAL_GUARD)
    topic = os.environ["NTFY_CARD_TOPIC"]
    monkeypatch.delenv("NTFY_CARD_TOPIC")
    assert mc.watch(now=NOW + timedelta(minutes=13), families=("NFL",)) == 0          # not due yet: nothing is refused, it holds
    assert mirror_lines() == [] and em.pending_ids() == [entry]
    assert mc.watch(now=NOW + timedelta(minutes=15), families=("NFL",)) == 2          # due, and refused: the hold leaves it out
    (m,) = mirror_lines()
    assert m["exit"] == 0 and m["published"] == [entry] and em.pending_ids() == [] and mc._mark_jobs() == []
    assert on_remote(remote, box, first["closing_file"]["file"].split("/", 1)[1]) is not None
    monkeypatch.setenv("NTFY_CARD_TOPIC", topic)                                       # mended: the closing runs as ever
    assert mc.watch(now=NOW + timedelta(minutes=16), families=("NFL",)) == 0
    assert runs()[-1]["exit"] == 0 and runs()[-1]["start"] == mc.iso_z(NOW + timedelta(minutes=50))
    assert len(mirror_lines()) == 2


def test_850_every_other_closing_still_holds_a_publication(box, monkeypatch):
    """The start recorded as refused is left out alone: another start of its family, and the same start of another family,
    hold as before; and a refusal that clears by itself is not so recorded, so its closing holds (send_resend's rule)."""
    real_mirror(box, monkeypatch)
    done: list = []
    monkeypatch.setattr(mc, "mirror_publish", lambda jobs, unit="closing", say=None: done.append(jobs) or
                        {"exit": 0, "states": {j["entry"]: "published" for j in jobs}})
    start, later = NOW + timedelta(minutes=36), NOW + timedelta(minutes=37)
    monkeypatch.setattr(mc, "due", lambda fam, at: {"groups": [{"start": s} for s in (start, later)], "due": [], "inside": []})
    monkeypatch.setattr(mc, "closing_open", lambda fam, s, at: True)
    job = {"family": "NFL", "run_id": "r1", "entry": "0" * 19 + "1-1", "label": "Closing NFL"}

    def held(refused, fams=("NFL",)):
        t = {"mirror": [dict(job)], **({"no_chain": refused} if refused is not None else {})}
        mc.publish_tick(t, fams, lambda: NOW)
        return t["mirror_result"].get("deferred")
    assert held(None) == held(set()) == f"NFL {mc.iso_z(start)} is open"
    assert held({("NFL", start)}) == f"NFL {mc.iso_z(later)} is open"
    assert held({("NFL", start), ("NFL", later)}, ("NFL", "SOCCER")) == f"SOCCER {mc.iso_z(start)} is open" and done == []
    assert held({("NFL", start), ("NFL", later)}) is None and len(done) == 1


def test_850_a_refusal_that_clears_by_itself_still_holds(box, monkeypatch):
    real_mirror(box, monkeypatch)
    monkeypatch.setattr(mc, "publish_guard_s", lambda: 20 * 60)
    assert mc.watch(now=NOW, families=("NFL",)) == 0
    entry = runs()[-1]["mirror"]["queued"]
    monkeypatch.setattr(mc, "_export_path_refusal", lambda *a: "the export of another run is there")      # #442: the next tick may run it
    assert mc.watch(now=NOW + timedelta(minutes=15), families=("NFL",)) == 2
    assert mirror_lines() == [] and em.pending_ids() == [entry] and [j["entry"] for j in mc._mark_jobs()] == [entry]


def test_review_the_publish_guard_covers_the_publisher_s_bound_its_drain_and_one_watch_tick(box, monkeypatch):
    """The guard is no number of its own: the bound the closing's publisher really runs with, the drain run_publisher
    waits after its kill there, and one watch tick, so a push never holds the watch into another closing's tick
    (736 item 3(b)3). The real guard, to the second: a T-35 at the guard defers the publication; one second beyond it,
    the tick publishes (the deferred entry with its own)."""
    real_mirror(box, monkeypatch)
    bounds: list = []
    real = em.run_publisher
    monkeypatch.setattr(em, "run_publisher", lambda label, timeout_s=em.PUBLISH_TIMEOUT_S:
                        bounds.append(timeout_s) or real(label, timeout_s))
    assert mc.PUBLISH_DRAIN_S == em.PUBLISH_DRAIN_S
    g = mc.publish_guard_s()
    queued = []
    for gap, publishes in ((g, False), (g + 1, True)):
        (c.REPO / "exports" / "fixtures_PL_x.json").write_text(f'{{"gap": {gap}}}')
        with c.db_lock(timeout_s=5):
            q = mc.mirror_queue("t")
        queued.append(q["queued"])
        monkeypatch.setattr(mc, "closing_ahead", lambda fams, at, skip=frozenset(), gap=gap: {
            "family": "NFL", "start": at + timedelta(seconds=gap, minutes=35), "run_at": at + timedelta(seconds=gap)})
        tick = {"mirror": [{"family": "NFL", "run_id": f"r{gap}", "entry": q["queued"], "label": "t"}]}
        REAL_PUBLISH_TICK(tick, ("NFL",), now=lambda: NOW)
        assert ("rec" in tick["mirror_result"]) is publishes and ("deferred" in tick["mirror_result"]) is not publishes
    assert bounds == [mc.MIRROR_TIMEOUT_S]                     # the one publisher ran with the closing's bound
    assert g >= bounds[0] + em.PUBLISH_DRAIN_S + mc.WATCH_CADENCE_S
    (m,) = mirror_lines()
    assert m["exit"] == 0 and m["queued"] == queued and em.pending_ids() == [] and mc._mark_jobs() == []


def test_review_a_failed_publication_s_notice_is_cut_at_its_bound_and_the_guard_reserves_it(box, monkeypatch):
    """The review's P2: the tick's failure notice ran after the publisher's bound, unbounded (notify_failure: the
    channels' timeouts are per socket operation, #613 P1-2), and publish_guard_s() reserved nothing for it, so a mirror
    outage with a slow ntfy held the watch past the next closing's T-35. Scaled (bound 1 s, drain 0, tick 1 s, notice
    1 s): a T-35 one second beyond the guard, the remote hanging to the bound, an ntfy that answers in 10 s: the tick
    ends before that T-35, the notice cut at its bound (not taken: the next failing publication sends it again, 504
    item 4(b)). The real guard reserves the notice's bound (NOTIFY_MAX_S) beside the publisher's."""
    guard, *parts = mc.publish_guard_s(), mc.MIRROR_TIMEOUT_S, mc.PUBLISH_DRAIN_S, mc.NOTIFY_MAX_S, mc.WATCH_CADENCE_S
    real_mirror(box, monkeypatch)
    for k, v in (("MIRROR_TIMEOUT_S", 1), ("PUBLISH_DRAIN_S", 0), ("WATCH_CADENCE_S", 1), ("NOTIFY_MAX_S", 1)):
        monkeypatch.setattr(mc, k, v)

    def hung(label, timeout_s=em.PUBLISH_TIMEOUT_S):
        time.sleep(timeout_s)
        return {"exit": None, "tail": [f"timed out after {timeout_s:.0f}s: killed"], "seconds": float(timeout_s),
                "result": None, "timed_out": True, "bound_s": timeout_s}
    monkeypatch.setattr(em, "run_publisher", hung)
    release = threading.Event()
    sent: list = []

    def slow_ntfy(title, body, priority="default"):
        sent.append((title, body))
        release.wait(10)                      # an ntfy answering in pieces, each read inside its socket timeout
        return {"accepted": True, "http": 200}
    monkeypatch.setattr(mc, "page_phone", slow_ntfy)
    monkeypatch.setattr(mc, "notify", lambda body, title="Closing": {"posted": False, "skipped": "not macOS"})
    seen: dict = {}

    def ahead(fams, at, skip=frozenset()):
        seen["run_at"] = at + timedelta(seconds=mc.publish_guard_s() + 1)
        return {"family": "NFL", "start": seen["run_at"] + timedelta(minutes=35), "run_at": seen["run_at"]}
    monkeypatch.setattr(mc, "closing_ahead", ahead)
    (c.REPO / "exports" / "fixtures_PL_x.json").write_text('{"x": 1}')
    with c.db_lock(timeout_s=5):
        q = mc.mirror_queue("t")
    tick = {"mirror": [{"family": "NFL", "run_id": "r1", "entry": q["queued"], "label": "Closing NFL"}]}
    try:
        REAL_PUBLISH_TICK(tick, ("NFL",), now=lambda: datetime.now(timezone.utc))
        ended = datetime.now(timezone.utc)
    finally:
        release.set()
        time.sleep(0.2)
    assert "rec" in tick["mirror_result"]                                   # published, not deferred
    assert [t for t, _ in sent] == ["NFL closing"] and "exports mirror push FAILED (timed out after 1s)" in sent[0][1]
    assert ended < seen["run_at"]                                           # the next closing's tick is free
    (m,) = mirror_lines()
    assert m["timed_out"] and sp_receipts.failed(m) and m["pending"] == [q["queued"]]
    assert m["notified"] == {"took": None, "cut_at_bound_s": 1} and m["outcomes"]["notified"] == "NOT taken"
    assert not (em.pending_root() / em.PENDING_NOTIFIED / q["queued"]).exists()        # sent again by the next one
    assert guard >= sum(parts)               # the real guard: the bound, the drain, the notice's bound and one tick


def test_review_a_watch_tick_and_a_run_by_hand_publishing_one_written_down_entry_notify_it_once(box, monkeypatch):
    """The #1327 review, at the closing's level: a publication written down beside its entry (PUBLISH_MARK) is read by
    every publish_tick until it is struck off, which happens only once mirror_publish returns, its notice sent. A
    closing run by hand whose own closing was quick (superseded) publishes it too, its publisher waiting on the
    mirror's lock for the watch's; the remote fails fast, the watch's notice is still being sent (a slow ntfy) when
    the hand run's publisher returns, and both used to page the operator. One page; both mirror lines failing."""
    real_mirror(box, monkeypatch, remote=str(box.tmp / "nowhere.git"))
    monkeypatch.setattr(mc, "closing_ahead", lambda fams, at, skip=frozenset(): None)
    (c.REPO / "exports" / "fixtures_PL_x.json").write_text('{"x": 1}')
    with c.db_lock(timeout_s=5):
        q = mc.mirror_queue("t")
        job = {"family": "NFL", "run_id": "w1", "entry": q["queued"], "label": "Closing NFL 1:00 PM"}
        mc._mark_edit(add=[job])                                        # queue_publication's, under the lock
    real = em.run_publisher
    returned: list = []
    monkeypatch.setattr(em, "run_publisher", lambda *a, **k: returned.append(real(*a, **k)) or returned[-1])
    fake_page = mc.page_phone
    other = threading.Event()               # the other run's tick is done, or it paged too

    def slow_page(title, body, priority="default"):
        out = fake_page(title, body, priority)
        if len(box.pages) > 1:
            other.set()
        else:
            other.wait(30)                  # the first notice is still out (a slow ntfy) while the other run reads
        return out
    monkeypatch.setattr(mc, "page_phone", slow_page)
    ticks = {"watch": {"mirror": [dict(job)]}, "by-hand": {}}

    def one(n, fams):
        REAL_PUBLISH_TICK(ticks[n], fams, now=lambda: NOW)
        other.set()
    th = [threading.Thread(target=one, args=a, name=a[0]) for a in (("watch", ("NFL",)), ("by-hand", ()))]
    for t in th:
        t.start()
    for t in th:
        t.join(90)
    assert [r["exit"] for r in returned] == [1, 1]
    assert len(mirror_lines()) == 2 and all(sp_receipts.failed(m) for m in mirror_lines())
    notices = [p for p in box.pages if "exports mirror push FAILED" in p["body"]]
    assert len(notices) == 1, [p["body"].splitlines()[0] for p in notices]
    assert sorted(m["outcomes"]["notified"] for m in mirror_lines()) == [
        "being notified by another run", "taken (card+screen)"]
    assert mc._mark_jobs() == [] and em.pending_ids() == [q["queued"]]
