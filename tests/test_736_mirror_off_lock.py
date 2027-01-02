"""ADDENDUM 736 ITEM 3 (ARCHITECT 2026-12-20): THE MIRROR's NETWORK CALLS LEAVE THE DATABASE LOCK.

"(b) ACCEPTANCE, the reviewer's criterion, adopted:
    1. ZERO NETWORK WAITS UNDER THE DATABASE LOCK, in a chain and in a closing run, proved by a test that fails if a
       network call is made while the lock is held;
    2. what is to be published is snapshotted consistently under the lock, the publication is persisted as pending,
       and the push runs after the lock is released, under a lock of its own;
    3. three tests: an outage (the remote hanging, and the remote failing fast), a restart with a publication pending,
       and a newer forecast written while an older publication is pending. In each, a closing due in the window starts
       on time, pending files survive, the next successful push carries them, and a stale retry never replaces a
       newer file;
    4. a timeout or a failed push is counted as a failure wherever exits are counted, never as a clean exit;
       generated, notified and mirrored are receipted as three outcomes."

Every remote here is LOCAL: a bare repo, a path that does not exist (fails fast), or a git remote helper on PATH that
never answers (hangs). Every value is synthetic. Nothing reads a database but the sandbox's own throwaway file.
"""
import contextlib
import fcntl
import json
import os
import socket
import subprocess
import sys
import threading
import time
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "deploy" / "hosting"))
import chains  # noqa: E402
import exports_mirror as em  # noqa: E402
import sp_common as c  # noqa: E402
import sp_receipts  # noqa: E402
import sp_run  # noqa: E402

TODAY = datetime.now(timezone.utc).date()


def _mt(d: date, h: int = 12) -> float:
    return datetime(d.year, d.month, d.day, h, tzinfo=timezone.utc).timestamp()


def _write(ex: Path, name: str, body: str, d: date = TODAY, h: int = 12, in_place: bool = False) -> Path:
    p = ex / name
    p.parent.mkdir(parents=True, exist_ok=True)
    if in_place and p.exists():                  # the in-place writers' form: the same inode, truncated
        with open(p, "r+") as f:
            f.seek(0)
            f.truncate()
            f.write(body)
    else:
        p.write_text(body)
    os.utime(p, (_mt(d, h), _mt(d, h)))
    return p


def _bare(tmp: Path, name: str = "remote.git") -> str:
    r = tmp / name
    subprocess.run(["git", "init", "-q", "--bare", "-b", "main", str(r)], check=True)
    return str(r)


def _tree(remote: str, tmp: Path) -> dict[str, bytes]:
    co = tmp / f"co{time.time_ns()}"
    subprocess.run(["git", "clone", "-q", remote, str(co)], check=True, capture_output=True)
    return {str(p.relative_to(co)): p.read_bytes() for p in co.rglob("*") if p.is_file() and ".git" not in p.parts}


def _log(remote: str) -> list[str]:
    r = subprocess.run(["git", "--git-dir", remote, "log", "--format=%s", "main"], capture_output=True, text=True)
    return r.stdout.splitlines()


@pytest.fixture
def box(tmp_path, monkeypatch):
    """A checkout in tmp (exports/, logs/), the lock, receipts and the mirror's clone in tmp, no host.env, no .env,
    no ntfy topic. The publisher child inherits this environment."""
    repo = tmp_path / "repo"
    (repo / "exports").mkdir(parents=True)
    monkeypatch.setattr(c, "REPO", repo)
    monkeypatch.setattr(c, "HOST_ENV", tmp_path / "no-host.env")
    monkeypatch.setattr(c, "_DOTENV_CACHE", {})
    for k in ("NTFY_TOPIC", "NTFY_SERVER", "NTFY_CARD_TOPIC", "SP_EXPORTS_MIRROR_KEY", c.HELD_ENV):
        monkeypatch.delenv(k, raising=False)
    monkeypatch.setenv("SP_RECEIPTS", str(tmp_path / "log" / "receipts.jsonl"))
    monkeypatch.setenv("SP_LOCK", str(tmp_path / "lib" / "db.lock"))
    monkeypatch.setenv("SP_BACKUP_DIR", str(tmp_path / "backups"))
    monkeypatch.setenv("SP_EXPORTS_MIRROR_DIR", str(tmp_path / "mirror" / "clone"))
    monkeypatch.setenv("SP_EXPORTS_MIRROR_ROLE", "host")
    monkeypatch.setenv("SP_EXPORTS_MIRROR_REMOTE", _bare(tmp_path))
    monkeypatch.setattr(sp_run, "_QUEUED", [])
    monkeypatch.setattr(sp_run, "_SNAP_FAILED", [])
    return tmp_path


def _receipts(tmp: Path) -> list[dict]:
    p = tmp / "log" / "receipts.jsonl"
    return [json.loads(x) for x in p.read_text().splitlines()] if p.exists() else []


def _hang_remote(tmp: Path, monkeypatch) -> str:
    """A remote that never answers: git starts the helper `git-remote-hang` (it writes its pid), which reads what git
    sends and never replies, ending only when git does (its input closed), as a real transport does."""
    bin_ = tmp / "bin"
    bin_.mkdir(exist_ok=True)
    h = bin_ / "git-remote-hang"
    h.write_text(f"#!/bin/sh\necho $$ >> {tmp / 'hang.pids'}\nexec cat > /dev/null\n")
    h.chmod(0o755)
    monkeypatch.setenv("PATH", f"{bin_}{os.pathsep}{os.environ['PATH']}")
    return "hang://nowhere"                     # a URL whose scheme names no ssh: no deploy key asked for


def _alive(pid: int) -> bool:
    try:
        state = Path(f"/proc/{pid}/status").read_text()
    except OSError:
        return False
    return "\nState:\tZ" not in state


def _db_lock_free() -> bool:
    """A closing could take the DB lock now: a fresh fd's non-blocking flock (the precedent of test_sync_cause_569)."""
    c.lock_path().parent.mkdir(parents=True, exist_ok=True)
    with open(c.lock_path(), "a+") as f:
        try:
            fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            return False
        fcntl.flock(f, fcntl.LOCK_UN)
        return True


# --------------------------------------------------------------------------------------------- the guard (b)1 --

NET_GIT = {"fetch", "push", "clone", "ls-remote", "pull"}


@pytest.fixture
def net_guard(monkeypatch):
    """THE TEST THAT FAILS IF A NETWORK CALL IS MADE WHILE THE LOCK IS HELD (736 item 3(b)1). Every process started
    (subprocess.Popen, so subprocess.run too) and every socket connect made in this process is checked: a mirror
    publisher or push (exports_mirror.py push/publish), a git fetch/push/clone/ls-remote, or any socket connect, while
    the DB lock is held (a fresh fd's flock refused, or this process's lock marker set), is a VIOLATION. The fixture
    yields the list; a test asserts it is empty, and the teardown asserts it again."""
    violations: list[str] = []
    real_popen = subprocess.Popen

    def held() -> bool:
        if c.lock_held_by_caller():
            return True
        try:
            return not _db_lock_free()
        except OSError:
            return False

    def is_net(argv) -> bool:
        a = [str(x) for x in (argv if isinstance(argv, (list, tuple)) else [argv])]
        if any(x.endswith("exports_mirror.py") for x in a):
            return any(x in ("push", "publish", "squash") for x in a)
        if a and Path(a[0]).name == "git":
            return bool(NET_GIT & set(a))
        return False

    live: list = []                                 # the network children started, to see none outlive a lock

    class GuardPopen(real_popen):
        def __init__(self, args, *a, **k):
            net = is_net(args)
            if net and held():
                violations.append(f"process under the DB lock: {' '.join(map(str, args))[:200]}")
            super().__init__(args, *a, **k)
            if net:
                live.append((self, " ".join(map(str, args))[:200]))

    real_lock = c.db_lock

    @contextlib.contextmanager
    def guarded_lock(*a, **k):                      # the other way round: the lock taken while a mirror child runs
        with real_lock(*a, **k):
            for p, what in live:
                if p.poll() is None:
                    violations.append(f"the DB lock taken while a network child runs: {what}")
            yield

    monkeypatch.setattr(c, "db_lock", guarded_lock)

    real_connect = socket.socket.connect
    real_create = socket.create_connection

    def connect(self, addr):
        if held():
            violations.append(f"socket connect under the DB lock: {addr!r}")
        return real_connect(self, addr)

    def create_connection(addr, *a, **k):
        if held():
            violations.append(f"create_connection under the DB lock: {addr!r}")
        return real_create(addr, *a, **k)

    monkeypatch.setattr(subprocess, "Popen", GuardPopen)
    monkeypatch.setattr(socket.socket, "connect", connect)
    monkeypatch.setattr(socket, "create_connection", create_connection)
    yield violations
    assert violations == [], violations


def test_the_guard_has_teeth(box, net_guard):
    """The guard's own receipt: the pre-736 form (a push started while the lock is held) IS caught. The violation is
    taken out of the list here so the teardown passes; a chain or a closing that did this would fail."""
    with c.db_lock(timeout_s=5):
        subprocess.run([sys.executable, str(Path(em.__file__)), "push", "--label", "t"], cwd=ROOT,
                       capture_output=True, text=True, timeout=60)
    caught = list(net_guard)
    net_guard.clear()
    assert len(caught) == 1 and "exports_mirror.py push" in caught[0]


def test_the_publisher_refuses_under_the_db_lock(box):
    """The parent refuses to start it (no child at all), and the child refuses under an ancestor's marker: both
    leave the publication pending, and both are failures (not a clean exit)."""
    _write(c.REPO / "exports", "fixtures_PL_x.json", '{"v": 1}')
    with c.db_lock(timeout_s=5):
        sn = em.snapshot_here("t", "host")
        r = em.run_publisher("t", timeout_s=30)
    assert r["exit"] is None and r["refused"] and em.publication_failed(r)
    env = {**os.environ, c.HELD_ENV: f"1:{c.lock_path()}"}             # an ancestor (pid 1) holds it
    p = subprocess.run([sys.executable, str(Path(em.__file__)), "publish"], cwd=ROOT, env=env,
                       capture_output=True, text=True, timeout=60)
    assert p.returncode == 1 and "REFUSED: the DB lock is held" in p.stdout
    assert em.pending_ids() == [sn["id"]]


FAKE_CLI = '''import os, sys, time
a = sys.argv[1:]
print("ran", " ".join(a))
if a and a[0] == "write":
    name, body = a[1], a[2]
    p = os.path.join("exports", name)
    with open(p, "w") as f:
        f.write(body)
if "fail" in a:
    sys.exit(3)
'''


def _chain(monkeypatch, steps, name="t-mirror"):
    (c.REPO / "cli.py").write_text(FAKE_CLI)
    monkeypatch.setitem(chains.CHAINS, name, {"steps": steps})
    return name


def test_b1_a_chain_waits_on_no_network_under_its_lock(box, net_guard, monkeypatch):
    """(b)1 and (b)2 IN A CHAIN: every step queues a snapshot under the chain's lock (no network); the push runs once,
    after the lock is released, and carries every step's files, oldest first. The guard sees no network call under
    the lock (the teardown asserts it); the publisher started only after the release."""
    started: list[bool] = []
    real = em.run_publisher
    monkeypatch.setattr(em, "run_publisher", lambda *a, **k: started.append(_db_lock_free()) or real(*a, **k))
    name = _chain(monkeypatch, [["write", "fixtures_PL_t.json", "s1"], ["write", "window_24h.json", "w1"],
                                ["write", "fixtures_PL_t.json", "s2"]])
    assert sp_run.main([name]) == 0
    assert started == [True]                                            # once, with the DB lock free
    rs = _receipts(box)
    m = [r for r in rs if r["kind"] == "mirror"]
    assert len(m) == 1 and m[0]["exit"] == 0 and len(m[0]["queued"]) == 3 and m[0]["pending"] == []
    # 739 item 1(a): step 3's entry writes every path of steps 1 and 2, so they left the queue when it was taken (its
    # bytes are theirs or newer); the push carries step 3's, which is what pushing all three in order leaves
    assert m[0]["published"] == m[0]["queued"][-1:] and m[0]["left_queue"] == m[0]["queued"][:2]
    chain = [r for r in rs if r["kind"] == "chain"][-1]
    assert chain["exit"] == 0 and chain["mirror"] == {"exit": 0, "queued": 3, "published": 1, "pending": 0,
                                                      "left_queue": 2}
    tree = _tree(os.environ["SP_EXPORTS_MIRROR_REMOTE"], box)
    assert tree["host/latest/fixtures_PL_t.json"] == b"s2" and tree["host/latest/window_24h.json"] == b"w1"
    assert not sp_receipts.failed(m[0])


def test_739_q1_the_window_chain_with_its_freshens_and_its_re_card(box, net_guard, monkeypatch):
    """ARCHITECT 2026-12-20, addendum 739 item 2 Q1: "The test fails if the publisher's fetch or push, or any call to
    the mirror's remote, runs while the database lock is held: in a chain with its freshens and its re-card". The
    window chain's step, the freshen:NFL chain it triggers (under a lock of its own) and the re-card (under another)
    each queue under their lock; ONE publisher runs once every lock is released, and carries the newest of every file.
    The guard (net_guard) fails the test on a network process or socket under the lock, or on the lock taken while a
    network child runs."""
    import sp_window_page
    (c.REPO / "cli.py").write_text(FAKE_CLI)
    plan = {"steps": [["write", "window_24h.json", "w1"]], "tiers": {"far": [], "near": [], "imminent": ["NFL"]},
            "skipped_by_proximity": 0}
    monkeypatch.setattr(sp_run, "window_plan", lambda now: plan)
    monkeypatch.setattr(sp_window_page, "run", lambda p: {
        "deltas": {"t90_news": 1}, "paged": True, "digest": False, "suppressed": 0,
        "freshen_needed": [{"id": "9", "sport": "nfl", "competition": "NFL"}]})
    locks: list[str] = []
    real_lock = c.db_lock

    @contextlib.contextmanager
    def counted(*a, **k):
        with real_lock(*a, **k):
            locks.append("held")
            yield
    monkeypatch.setattr(c, "db_lock", counted)
    started: list[tuple[bool, int]] = []
    real = em.run_publisher
    monkeypatch.setattr(em, "run_publisher",
                        lambda *a, **k: started.append((_db_lock_free(), len(locks))) or real(*a, **k))
    assert sp_run.main(["window"]) == 0
    rs = _receipts(box)
    fr = [r for r in rs if r["kind"] == "freshen"]
    assert len(fr) == 1 and fr[0]["ran"] and any(r["kind"] == "step" and r["run_id"].endswith("-recard") for r in rs)
    assert len(locks) >= 3                                  # the chain's, the freshen's, the re-card's
    assert started == [(True, len(locks))]                  # once, after the last of them, with the lock free
    m = [r for r in rs if r["kind"] == "mirror"]
    steps = [r for r in rs if r["kind"] == "step"]
    assert len(m) == 1 and m[0]["exit"] == 0 and len(m[0]["queued"]) == len(steps) and m[0]["pending"] == []
    chain = [r for r in rs if r["kind"] == "chain"][-1]
    assert chain["exit"] == 0 and chain["mirror"]["exit"] == 0 and chain["mirror"]["queued"] == len(steps)
    assert _tree(os.environ["SP_EXPORTS_MIRROR_REMOTE"], box)["host/latest/window_24h.json"] == b"w1"
    assert net_guard == []


def test_b1_a_failed_step_still_queues_and_the_chain_exit_is_its_steps(box, net_guard, monkeypatch):
    name = _chain(monkeypatch, [["write", "fixtures_PL_t.json", "s1"], ["boom", "fail"], ["never"]])
    assert sp_run.main([name]) == 3
    m = [r for r in _receipts(box) if r["kind"] == "mirror"]
    assert len(m) == 1 and m[0]["exit"] == 0 and len(m[0]["queued"]) == 2           # the failed step queued too


# ------------------------------------------------------------------------------------- the snapshot (b)2 --

def test_b2_the_snapshot_is_the_bytes_under_the_lock_and_an_in_place_rewrite_never_reaches_it(box):
    ex = c.REPO / "exports"
    _write(ex, "fixtures_PL_x.json", '{"v": 1}', h=10)
    _write(ex, "bulletins/PL/2026-12-20/a.md", "# a", h=10)
    _write(ex, "old_x.json", "{}", d=TODAY - timedelta(days=30))            # outside the window: plan() never takes it
    with c.db_lock(timeout_s=5):
        sn = em.snapshot_here("t", "host")
    _write(ex, "fixtures_PL_x.json", '{"v": 2, "longer": true}', h=11, in_place=True)
    e = em.pending_root() / em.PENDING_Q / sn["id"]
    assert (e / em.ENTRY_FILES / "fixtures_PL_x.json").read_text() == '{"v": 1}'
    assert (e / em.ENTRY_FILES / "fixtures_PL_x.json").stat().st_mtime == _mt(TODAY, 10)
    assert (e / em.ENTRY_FILES / "bulletins/PL/2026-12-20/a.md").read_text() == "# a"
    assert not (e / em.ENTRY_FILES / "old_x.json").exists()
    man = json.loads((e / em.MANIFEST).read_text())
    assert set(man["top"]) == {"fixtures_PL_x.json"} and set(man["bulletins"]) == {"bulletins/PL/2026-12-20/a.md"}
    assert not any(p.name.startswith(".tmp-") for p in em.pending_root().iterdir())


def test_b2_an_unchanged_file_is_a_link_to_the_last_entry_and_a_changed_one_a_copy(box):
    """With a publisher holding the mirror's lock (so nothing is pruned meanwhile), the second entry links what did
    not change and copies what did; the older entry is untouched."""
    ex = c.REPO / "exports"
    _write(ex, "a_x.json", "1")
    _write(ex, "b_x.json", "1")
    with em.mirror_lock(em.clone_dir(), 5):
        s1 = em.snapshot_here("one", "host")
        _write(ex, "b_x.json", "2", h=13)
        s2 = em.snapshot_here("two", "host")
    assert (s2["linked"], s2["copied"]) == (1, 1) and s1["superseded"] == s2["superseded"] == []
    q = em.pending_root() / em.PENDING_Q
    ino = (q / s1["id"] / em.ENTRY_FILES / "a_x.json").stat().st_ino
    assert (q / s2["id"] / em.ENTRY_FILES / "a_x.json").stat().st_ino == ino
    assert (q / s2["id"] / em.ENTRY_FILES / "b_x.json").read_text() == "2"
    assert (q / s1["id"] / em.ENTRY_FILES / "b_x.json").read_text() == "1"         # the older entry is untouched


def _disk(root: Path) -> tuple[int, int]:
    """(distinct inodes, their bytes) under the queue: what the entries cost on disk, links counted once."""
    seen: dict[int, int] = {}
    for p in root.rglob("*"):
        if p.is_file():
            st = p.lstat()
            seen[st.st_ino] = st.st_size
    return len(seen), sum(seen.values())


def test_739_1a_the_queue_s_disk_is_bounded_however_long_the_remote_is_away(box, monkeypatch):
    """ARCHITECT 2026-12-20, addendum 739 item 1(a): "An entry holds what differs from the entry before it, or links
    to it, never a full copy of the exports a step." The remote is away for 40 steps, each rewriting one file of
    ten: the queue holds ONE entry (every older one superseded by the next, whose bytes are theirs or newer), and its
    disk is one copy of the ten files plus nothing; the next push carries the newest bytes of every file."""
    good = os.environ["SP_EXPORTS_MIRROR_REMOTE"]
    monkeypatch.setenv("SP_EXPORTS_MIRROR_REMOTE", str(box / "nowhere.git"))
    ex = c.REPO / "exports"
    for k in range(10):
        _write(ex, f"fixtures_C{k}_x.json", "x" * 1000)
    first = em.snapshot_here("s0", "host")
    for i in range(1, 41):
        _write(ex, f"fixtures_C{i % 10}_x.json", f"{i:04d}" + "y" * 996, h=13, in_place=True)
        sn = em.snapshot_here(f"s{i}", "host")
        assert (sn["linked"], sn["copied"]) == (9, 1)                     # what differs, or a link
        assert len(sn["superseded"]) == 1
    assert em.pending_ids() == [sn["id"]] and first["id"] not in em.pending_ids()
    files, size = _disk(em.pending_root())
    assert files == 11 and size < 10 * 1000 + 2000                       # ten files and one manifest
    assert em.publish_after_lock("u", "r", "back", [], timeout_s=60)["exit"] == 1
    monkeypatch.setenv("SP_EXPORTS_MIRROR_REMOTE", good)
    assert em.publish_after_lock("u", "r", "back", [], timeout_s=60)["exit"] == 0
    tree = _tree(good, box)
    assert tree["host/latest/fixtures_C0_x.json"][:4] == b"0040"
    assert tree["host/latest/fixtures_C9_x.json"][:4] == b"0039"


def test_739_1a_an_entry_with_a_path_no_later_one_writes_is_kept(box):
    """Pruning drops only what a LATER entry carries: an entry holding yesterday's dated copy (a path today's entry
    does not write) is kept and pushed first; with the mirror's lock held (a publisher pushing them), nothing is
    pruned and nothing waits."""
    ex = c.REPO / "exports"
    _write(ex, "fixtures_PL_t.json", "y", d=TODAY - timedelta(days=1))
    a = em.snapshot_here("older", "host")
    _write(ex, "fixtures_PL_t.json", "t", in_place=True)
    b = em.snapshot_here("newer", "host")
    assert b["superseded"] == [] and em.pending_ids() == [a["id"], b["id"]]
    _write(ex, "window_24h.json", "w")
    with open(em.mirror_lock_path(), "a+") as f:
        fcntl.flock(f, fcntl.LOCK_EX)
        t0 = time.monotonic()
        c_ = em.snapshot_here("held", "host")
        assert time.monotonic() - t0 < 5 and c_["superseded"] == []      # never waited on the mirror's lock
    assert em.pending_ids() == [a["id"], b["id"], c_["id"]]
    _write(ex, "window_24h.json", "w2", h=13, in_place=True)
    d = em.snapshot_here("free", "host")
    assert d["superseded"] == [b["id"], c_["id"]] and em.pending_ids() == [a["id"], d["id"]]


def test_b2_the_skips_found_in_exports_travel_with_the_entry_and_are_receipted_by_its_push(box, tmp_path):
    ex = c.REPO / "exports"
    _write(ex, "fixtures_PL_x.json", "{}")
    (tmp_path / "private.json").write_text("secret")
    os.symlink(tmp_path / "private.json", ex / "linked.json")
    _write(ex, "bulletins/PL/x.json", "{}")                                # a .json under the subtree: never copied
    em.snapshot_here("t", "host")
    with em.mirror_lock(em.clone_dir(), 5):
        out = em.publish("host", os.environ["SP_EXPORTS_MIRROR_REMOTE"], em.clone_dir())
    r = out["pushes"][-1]
    assert ("linked.json", "symlink: not followed") in [tuple(x) for x in r["top_level_skipped"]]
    assert ("bulletins/PL/x.json", "suffix: not .md or .png") in [tuple(x) for x in r["skipped"]]
    assert b"secret" not in b"".join(_tree(os.environ["SP_EXPORTS_MIRROR_REMOTE"], tmp_path).values())


def test_b2_the_mirror_lock_is_its_own(box):
    """Never db_lock: held by another process, the publisher's pass waits on it and gives up at its wait (exit 1,
    pending kept); the DB lock stays free all the while. The squash takes the same lock."""
    _write(c.REPO / "exports", "fixtures_PL_x.json", "{}")
    em.snapshot_here("t", "host")
    with open(em.mirror_lock_path(), "a+") as f:
        fcntl.flock(f, fcntl.LOCK_EX)
        assert _db_lock_free()
        t0 = time.monotonic()
        p = subprocess.run([sys.executable, str(Path(em.__file__)), "publish", "--within", "2"], cwd=ROOT,
                           capture_output=True, text=True, timeout=60)
        assert p.returncode == 1 and "was held past" in p.stdout and time.monotonic() - t0 < 30
        assert len(em.pending_ids()) == 1
        with pytest.raises(TimeoutError):
            with em.mirror_lock(em.clone_dir(), 0):
                pass
    assert subprocess.run([sys.executable, str(Path(em.__file__)), "publish"], cwd=ROOT, capture_output=True,
                          text=True, timeout=60).returncode == 0
    assert em.pending_ids() == []


# ------------------------------------------------------------------------------------ the three tests (b)3 --

def test_b3_outage_the_remote_hanging(box, monkeypatch, net_guard):
    """THE REMOTE HANGS. The chain's publisher is killed at its bound with its whole process group (no git helper left
    running); its line is exit null, timed_out, and counts as failing; a closing could take the DB lock the whole
    time (a closing due in the window starts on time); the entry survives; the next successful push carries it."""
    good = os.environ["SP_EXPORTS_MIRROR_REMOTE"]
    monkeypatch.setenv("SP_EXPORTS_MIRROR_REMOTE", _hang_remote(box, monkeypatch))
    monkeypatch.setattr(sp_run, "MIRROR_TIMEOUT_S", 4)
    name = _chain(monkeypatch, [["write", "fixtures_PL_t.json", "s1"]])
    free_during: list[bool] = []
    stop = threading.Event()

    def probe():
        while not stop.is_set():
            if (box / "hang.pids").exists():
                free_during.append(_db_lock_free())
            time.sleep(0.2)
    t = threading.Thread(target=probe)
    t.start()
    try:
        t0 = time.monotonic()
        assert sp_run.main([name]) == 0                                  # the chain's exit is its steps'
        took = time.monotonic() - t0
    finally:
        stop.set()
        t.join()
    assert took < 30 and free_during and all(free_during)
    m = [r for r in _receipts(box) if r["kind"] == "mirror"][-1]
    assert m["exit"] is None and m["timed_out"] and m["bound_s"] == 4 and sp_receipts.failed(m)
    assert "timed out after 4s" in sp_receipts.key_line(m)
    time.sleep(0.5)
    pids = [int(x) for x in (box / "hang.pids").read_text().split()]
    assert pids and not any(_alive(p) for p in pids)                    # the process group went with it
    assert em.pending_ids() == m["queued"]
    monkeypatch.setenv("SP_EXPORTS_MIRROR_REMOTE", good)
    _write(c.REPO / "exports", "window_24h.json", '{"w": 1}')
    em.snapshot_here("next", "host")
    r = em.publish_after_lock("u", "r2", "next", [], timeout_s=60)
    assert r["exit"] == 0 and em.pending_ids() == []
    tree = _tree(good, box)
    assert tree["host/latest/fixtures_PL_t.json"] == b"s1" and tree["host/latest/window_24h.json"] == b'{"w": 1}'


def test_b3_outage_the_remote_failing_fast_notified_once_per_publication(box, monkeypatch):
    good = os.environ["SP_EXPORTS_MIRROR_REMOTE"]
    monkeypatch.setenv("SP_EXPORTS_MIRROR_REMOTE", str(box / "nowhere.git"))
    sent: list[tuple[str, str]] = []
    note = lambda text, what=None: sent.append((text, what)) or {"took": "card"}     # noqa: E731
    ex = c.REPO / "exports"
    _write(ex, "fixtures_PL_x.json", '{"v": 1}')
    a = em.snapshot_here("one", "host")
    r1 = em.publish_after_lock("u", "r1", "one", [a["id"]], notify=note, timeout_s=60)
    assert r1["exit"] == 1 and sp_receipts.failed(r1) and r1["pending"] == [a["id"]] and len(sent) == 1
    assert sent[0][1] == "exit 1" and r1["outcomes"] == {"generated": "1 queued", "mirrored": "failed (exit 1)",
                                                         "notified": "taken (card)"}
    r2 = em.publish_after_lock("u", "r2", "again", [a["id"]], notify=note, timeout_s=60)
    assert r2["exit"] == 1 and len(sent) == 1 and r2["notified"]["already"]          # once per publication
    assert r2["outcomes"]["notified"] == "notified before"
    _write(ex, "window_24h.json", '{"w": 1}')
    b = em.snapshot_here("two", "host")
    assert b["superseded"] == [a["id"]]             # 739 1(a): b carries a's file (linked) and one more
    q = em.pending_root() / em.PENDING_Q
    assert (q / b["id"] / em.ENTRY_FILES / "fixtures_PL_x.json").read_text() == '{"v": 1}'
    r3 = em.publish_after_lock("u", "r3", "two", [b["id"]], notify=note, timeout_s=60)
    assert r3["exit"] == 1 and len(sent) == 2 and r3["pending"] == [b["id"]]        # the new one, once
    assert "1 publication(s) pending" in sent[-1][0]
    with c.db_lock(timeout_s=0):                                         # a closing due now takes it at once
        pass
    monkeypatch.setenv("SP_EXPORTS_MIRROR_REMOTE", good)
    r4 = em.publish_after_lock("u", "r4", "back", [], notify=note, timeout_s=60)
    assert r4["exit"] == 0 and r4["pending"] == [] and len(sent) == 2
    tree = _tree(good, box)
    assert tree["host/latest/fixtures_PL_x.json"] == b'{"v": 1}' and tree["host/latest/window_24h.json"] == b'{"w": 1}'
    assert not list((em.pending_root() / em.PENDING_NOTIFIED).iterdir())  # the marks go with their entries


def test_b3_a_restart_with_a_publication_pending(box):
    """The process that queued the entry dies before its push (a reboot, a kill): the entry is on disk, outside
    /tmp, and a publisher in another process carries it."""
    _write(c.REPO / "exports", "fixtures_PL_x.json", '{"v": 1}')
    code = ("import sys; sys.path.insert(0, %r); import sp_common as c; from pathlib import Path; "
            "c.REPO = Path(%r); import exports_mirror as em; "
            "print(em.snapshot_here('before the restart', 'host')['id'], flush=True); import os; os._exit(9)"
            % (str(ROOT / "deploy" / "hosting"), str(c.REPO)))
    p = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, timeout=60)
    assert p.returncode == 9
    eid = p.stdout.strip()
    assert em.pending_ids() == [eid] and "/tmp/" not in str(em.pending_root()).replace(str(box), "")
    q = subprocess.run([sys.executable, str(Path(em.__file__)), "publish"], cwd=ROOT, capture_output=True,
                       text=True, timeout=60)
    assert q.returncode == 0, q.stdout
    res = json.loads(next(x for x in q.stdout.splitlines() if x.startswith(em.RESULT_PREFIX))[len(em.RESULT_PREFIX):])
    assert res["published"] == [eid] and res["pending"] == []
    assert _tree(os.environ["SP_EXPORTS_MIRROR_REMOTE"], box)["host/latest/fixtures_PL_x.json"] == b'{"v": 1}'
    assert _log(os.environ["SP_EXPORTS_MIRROR_REMOTE"])[0].startswith("host: before the restart")


def test_b3_a_newer_forecast_written_while_an_older_publication_is_pending(box, monkeypatch):
    """The older entry's push failed; the file is rewritten (the same day) and queued again. The next push carries
    the newer bytes, dated and latest. The older entry is not pushed again on its own (the newer entry writes every
    one of its paths); its failed attempt's local commit reaches the remote only BEFORE the newer one, never after;
    both entries leave the queue."""
    good = os.environ["SP_EXPORTS_MIRROR_REMOTE"]
    monkeypatch.setenv("SP_EXPORTS_MIRROR_REMOTE", str(box / "nowhere.git"))
    ex = c.REPO / "exports"
    _write(ex, "fixtures_PL_2026-12-20.json", '{"forecast": "older"}', h=10)
    a = em.snapshot_here("older", "host")
    assert em.publish_after_lock("u", "r1", "older", [a["id"]], timeout_s=60)["exit"] == 1
    _write(ex, "fixtures_PL_2026-12-20.json", '{"forecast": "newer"}', h=11, in_place=True)
    b = em.snapshot_here("newer", "host")
    assert b["superseded"] == [a["id"]] and em.pending_ids() == [b["id"]]    # 739 1(a): the stale one leaves at once
    monkeypatch.setenv("SP_EXPORTS_MIRROR_REMOTE", good)
    r = em.publish_after_lock("u", "r2", "newer", [b["id"]], timeout_s=60)
    assert r["exit"] == 0 and r["published"] == [b["id"]] and r["pending"] == []
    tree = _tree(good, box)
    assert tree[f"host/{TODAY.isoformat()}/fixtures_PL_2026-12-20.json"] == b'{"forecast": "newer"}'
    assert tree["host/latest/fixtures_PL.json"] == b'{"forecast": "newer"}'
    log = _log(good)                    # newest first: the failed attempt's local commit went before, never after
    assert log[0].startswith("host: newer") and all("older" not in s for s in log[:1])


def test_b3_a_newer_forecast_queued_while_a_publisher_holds_the_older_one(box, monkeypatch):
    """The same, with the newer entry taken while a publisher holds the mirror's lock (so the older is not pruned):
    the next pass pushes the newer alone (coalesce), retires both, and the remote never gets the older after it."""
    good = os.environ["SP_EXPORTS_MIRROR_REMOTE"]
    monkeypatch.setenv("SP_EXPORTS_MIRROR_REMOTE", str(box / "nowhere.git"))
    ex = c.REPO / "exports"
    _write(ex, "fixtures_PL_2026-12-20.json", '{"forecast": "older"}', h=10)
    a = em.snapshot_here("older", "host")
    assert em.publish_after_lock("u", "r1", "older", [a["id"]], timeout_s=60)["exit"] == 1
    _write(ex, "fixtures_PL_2026-12-20.json", '{"forecast": "newer"}', h=11, in_place=True)
    with em.mirror_lock(em.clone_dir(), 5):
        b = em.snapshot_here("newer", "host")
    assert em.pending_ids() == [a["id"], b["id"]]
    monkeypatch.setenv("SP_EXPORTS_MIRROR_REMOTE", good)
    r = em.publish_after_lock("u", "r2", "newer", [b["id"]], timeout_s=60)
    assert r["exit"] == 0 and sorted(r["published"]) == sorted([a["id"], b["id"]]) and r["pending"] == []
    assert _tree(good, box)["host/latest/fixtures_PL.json"] == b'{"forecast": "newer"}'
    assert all("older" not in s for s in _log(good)[:1])


def test_b3_a_stale_entry_that_must_be_pushed_goes_first_and_never_over_the_newer(box, monkeypatch):
    """The older entry holds a path the newer does not (yesterday's dated copy): it IS pushed, and oldest first, so
    latest/ and today's copy are the newer entry's."""
    good = os.environ["SP_EXPORTS_MIRROR_REMOTE"]
    monkeypatch.setenv("SP_EXPORTS_MIRROR_REMOTE", str(box / "nowhere.git"))
    ex = c.REPO / "exports"
    y = TODAY - timedelta(days=1)
    _write(ex, "fixtures_PL_t.json", '{"day": "yesterday"}', d=y)
    a = em.snapshot_here("older", "host")
    em.publish_after_lock("u", "r1", "older", [a["id"]], timeout_s=60)
    _write(ex, "fixtures_PL_t.json", '{"day": "today"}', in_place=True)
    b = em.snapshot_here("newer", "host")
    monkeypatch.setenv("SP_EXPORTS_MIRROR_REMOTE", good)
    r = em.publish_after_lock("u", "r2", "newer", [b["id"]], timeout_s=60)
    assert r["exit"] == 0 and r["pending"] == []
    tree = _tree(good, box)
    assert tree[f"host/{y.isoformat()}/fixtures_PL_t.json"] == b'{"day": "yesterday"}'
    assert tree[f"host/{TODAY.isoformat()}/fixtures_PL_t.json"] == b'{"day": "today"}'
    assert tree["host/latest/fixtures_PL_t.json"] == b'{"day": "today"}'
    log = _log(good)                                                     # newest first
    assert log[0].startswith("host: newer") and log[1].startswith("host: older")


def test_b3_coalescing_leaves_the_tree_exactly_as_pushing_every_entry_in_order(box, tmp_path):
    """The contents do not move (3(c)): one remote gets every entry pushed in order by push(), the other the
    publisher's pass; their trees are byte for byte the same."""
    ex = c.REPO / "exports"
    y = TODAY - timedelta(days=1)
    steps = [
        lambda: (_write(ex, "fixtures_PL_t.json", "1", d=y), _write(ex, "bulletins/PL/a.md", "a")),
        lambda: _write(ex, "fixtures_PL_t.json", "2"),
        lambda: (_write(ex, "window_24h.json", "w"), _write(ex, "bulletins/PL/b.md", "b")),
        lambda: (ex / "window_24h.json").unlink(),
        lambda: _write(ex, "fixtures_PL_t.json", "3", h=13),
    ]
    ids = []
    with em.mirror_lock(em.clone_dir(), 5):            # a publisher holds it: every entry stays, none pruned
        for i, s in enumerate(steps):
            s()
            ids.append(em.snapshot_here(f"e{i}", "host")["id"])
    seq = _bare(tmp_path, "seq.git")
    q = em.pending_root() / em.PENDING_Q
    for i, eid in enumerate(ids):
        man = json.loads((q / eid / em.MANIFEST).read_text())
        em.push("host", q / eid / em.ENTRY_FILES, f"e{i}", seq, tmp_path / "seq-clone", carried=man)
    dropped = em.prune_superseded(em.pending_root(), "host", TODAY)     # 739 1(a)'s pruning, the same rule
    assert dropped and len(em.pending_ids()) == len(ids) - len(dropped)
    with em.mirror_lock(em.clone_dir(), 5):
        out = em.publish("host", os.environ["SP_EXPORTS_MIRROR_REMOTE"], em.clone_dir())
    assert out["ok"] and out["pending"] == [] and len(out["pushes"]) < len(ids)
    assert _tree(seq, tmp_path) == _tree(os.environ["SP_EXPORTS_MIRROR_REMOTE"], tmp_path)


def _reject_push_of(label: str | None) -> None:
    """The bare remote's pre-receive hook refuses a push whose commit subject starts with `host: <label>` (the remote
    failing that entry's push) and takes every other; None takes everything."""
    remote = Path(os.environ["SP_EXPORTS_MIRROR_REMOTE"])
    hook = remote / "hooks" / "pre-receive"
    hook.write_text("#!/bin/sh\nwhile read old new ref; do\n  case \"$(git log -1 --format=%s \"$new\")\" in\n"
                    + (f"    \"host: {label}\"*) echo refused >&2; exit 1;;\n" if label else "")
                    + "  esac\ndone\nexit 0\n")
    hook.chmod(0o755)


@pytest.mark.parametrize("held, refused", [(True, "entry-C"), (False, "entry-C"), (True, "entry-B")],
                         ids=["lock-held-C-refused", "lock-free-C-refused", "lock-held-B-refused"])
def test_review_an_entry_is_retired_or_read_published_only_by_a_push_that_carried_it(box, held, refused):
    """The review's finding on #1327: x at A; x leaves exports/ and y is written at B; y leaves and x comes back the
    same UTC day at C. C writes A's one path and B does not. A was left out for C (any LATER entry), so B's push
    retired A as published (or, the mirror's lock free, C's snapshot pruned A and entry_states read it published from
    `base`) while no x was on the remote; and B's push failing read A as failed, though B never carried x. An entry
    is left out only for the NEXT entry kept after it: A is pushed itself, oldest first, and each state is true."""
    good = os.environ["SP_EXPORTS_MIRROR_REMOTE"]
    _reject_push_of(refused)
    ex = c.REPO / "exports"
    ids = []
    with em.mirror_lock(em.clone_dir(), 5) if held else contextlib.nullcontext():
        for label, name, gone, body, h in (("entry-A", "fixtures_PL_x.json", None, "x1", 10),
                                           ("entry-B", "fixtures_NFL_y.json", "fixtures_PL_x.json", "y1", 11),
                                           ("entry-C", "fixtures_PL_x.json", "fixtures_NFL_y.json", "x2", 12)):
            if gone:
                (ex / gone).unlink()
            _write(ex, name, body, h=h)
            ids.append(em.snapshot_here(label, "host")["id"])
    a, b, c_ = ids
    assert em.pending_ids() == ids                       # A is never pruned for C while B, between, lacks its path
    m = em.publish_after_lock("closing", "r", "abc", ids, timeout_s=60)
    tree = _tree(good, box)
    dated = f"host/{TODAY.isoformat()}"
    assert tree[f"{dated}/fixtures_PL_x.json"] == b"x1"                     # A's own publication reached the remote
    if refused == "entry-C":
        assert m["states"] == {a: "published", b: "published", c_: "failed"} and m["pending"] == [c_]
        assert tree[f"{dated}/fixtures_NFL_y.json"] == b"y1"
    else:                                                # C rides on nothing that failed: pending, never PUSH_FAILED
        assert m["states"] == {a: "published", b: "failed", c_: "pending"} and m["pending"] == [b, c_]
    _reject_push_of(None)                                # the remote back: the tree is every entry pushed in order
    assert em.publish_after_lock("closing", "r2", "back", [], timeout_s=60)["exit"] == 0 and em.pending_ids() == []
    tree = _tree(good, box)
    assert (tree[f"{dated}/fixtures_PL_x.json"], tree[f"{dated}/fixtures_NFL_y.json"]) == (b"x2", b"y1")
    assert tree["host/latest/fixtures_PL_x.json"] == b"x2" and "host/latest/fixtures_NFL_y.json" not in tree


def test_b3_an_entry_the_publisher_cannot_read_is_set_aside_and_counted(box):
    _write(c.REPO / "exports", "fixtures_PL_x.json", "{}")
    sn = em.snapshot_here("t", "host")
    (em.pending_root() / em.PENDING_Q / sn["id"] / em.MANIFEST).write_text("not json")
    r = em.publish_after_lock("u", "r", "t", [sn["id"]], timeout_s=60)
    assert r["exit"] == 1 and sp_receipts.failed(r) and r["aside"][0][0] == sn["id"]
    assert (em.pending_root() / em.PENDING_ASIDE / sn["id"]).is_dir() and em.pending_ids() == []


# ------------------------------------------------------------------------------------------ the counting (b)4 --

def test_b4_a_mirror_line_counts_as_failing_unless_it_exited_0():
    base = {"kind": "mirror", "unit": "u", "run_id": "r", "queued": ["1"], "published": [], "pending": ["1"]}
    assert sp_receipts.failed({**base, "exit": None, "timed_out": True, "bound_s": 90})
    assert sp_receipts.failed({**base, "exit": None, "refused": "the DB lock is held"})
    assert sp_receipts.failed({**base, "exit": 1})
    assert sp_receipts.failed({"kind": "mirror", "exit": None, "tail": ["timed out after 90s"]})   # a pre-736 line
    assert not sp_receipts.failed({**base, "exit": 0, "published": ["1"], "pending": []})
    assert sp_receipts.key_line({**base, "exit": None, "timed_out": True, "bound_s": 90}).startswith(
        "timed out after 90s; queued 1, published 0, pending 1")
    assert sp_receipts.failed({"kind": "mirror", "exit": 1, "snapshot_failed": "OSError: x"})


def test_b4_a_snapshot_that_cannot_be_taken_is_receipted_failing_and_the_chain_goes_on(box, monkeypatch):
    def boom(*a, **k):
        raise OSError("disk full")
    monkeypatch.setattr(em, "snapshot_here", boom)
    sent: list[str] = []
    monkeypatch.setattr(sp_run, "_mirror_notice", lambda text, what=None: sent.append(text) or {"took": "ntfy"})
    name = _chain(monkeypatch, [["write", "fixtures_PL_t.json", "x"], ["write", "window_24h.json", "w"]])
    assert sp_run.main([name]) == 0
    m = [r for r in _receipts(box) if r["kind"] == "mirror"]
    assert len(m) == 2 and all(x["snapshot_failed"].startswith("OSError") and sp_receipts.failed(x) for x in m)
    assert m[0]["outcomes"]["generated"] == "snapshot NOT taken"
    # the item 3 PR's review: a snapshot not taken is a publication that never reaches the mirror, so it is NOTIFIED,
    # once for the run, after its lock (736 item 3(c)); nothing was queued, so no publisher runs
    assert len(sent) == 1 and "2 snapshot(s) of exports/ NOT taken (step 1: OSError" in sent[0]
    chain = [r for r in _receipts(box) if r["kind"] == "chain"][-1]
    assert chain["mirror"] == {"exit": 1, "queued": 0, "published": 0, "pending": 0, "snapshot_failed": 2,
                               "snapshot_notified": {"took": "ntfy"}}


def test_mirror_off_queues_nothing(box, monkeypatch):
    monkeypatch.delenv("SP_EXPORTS_MIRROR_REMOTE")
    name = _chain(monkeypatch, [["write", "fixtures_PL_t.json", "x"]])
    assert sp_run.main([name]) == 0
    assert [r for r in _receipts(box) if r["kind"] == "mirror"] == [] and em.pending_ids() == []


def test_a_stale_git_lock_left_by_a_killed_writer_never_jams_the_next_push(box):
    """A writer killed at its bound inside git can leave .git/index.lock; under the mirror's lock (every writer of the
    clone takes it) the publisher removes it and names it, and the push goes."""
    _write(c.REPO / "exports", "fixtures_PL_x.json", "1")
    assert em.publish_after_lock("u", "r1", "one", [em.snapshot_here("one", "host")["id"]], timeout_s=60)["exit"] == 0
    (em.clone_dir() / ".git" / "index.lock").write_text("")
    _write(c.REPO / "exports", "fixtures_PL_x.json", "2", h=13)
    em.snapshot_here("two", "host")
    with em.mirror_lock(em.clone_dir(), 5):
        out = em.publish("host", os.environ["SP_EXPORTS_MIRROR_REMOTE"], em.clone_dir())
    assert out["ok"] and out["stale_git_locks"] == [".git/index.lock"] and out["pending"] == []
    assert _tree(os.environ["SP_EXPORTS_MIRROR_REMOTE"], box)["host/latest/fixtures_PL_x.json"] == b"2"


# ------------------------------------------------------------------------- the silent fetch, 739 item 1(c) --

def test_739_1c_a_fetch_that_fails_is_a_failed_publish_never_nothing_changed(box):
    """ARCHITECT 2026-12-20, addendum 739 item 1(c): ""changed nothing" counts only when the fetch reached the remote;
    a fetch that fails is a failed publish and the entry stays pending." The remote moves away after a push; exports/
    is unchanged, so the clone has nothing to stage and nothing unpushed against the LAST tip it fetched. Before 739
    that read as "nothing changed" and retired the entry unseen by the remote; now it is a failed publish, receipted
    as failing, the entry pending, and the next pass that reaches the remote retires it."""
    ex = c.REPO / "exports"
    good = os.environ["SP_EXPORTS_MIRROR_REMOTE"]
    _write(ex, "fixtures_PL_x.json", "1")
    assert em.publish_after_lock("u", "r1", "one", [em.snapshot_here("one", "host")["id"]], timeout_s=60)["exit"] == 0
    away = good + ".away"
    os.rename(good, away)
    sn = em.snapshot_here("two", "host")
    with em.mirror_lock(em.clone_dir(), 5):
        out = em.publish("host", good, em.clone_dir(), attempts=2)
    assert not out["ok"] and out["published"] == [] and out["pending"] == [sn["id"]]
    assert out["why"].startswith('fetch failed 2x, so "nothing changed" was not read from the remote (exit ')
    assert out["pushes"][-1]["pushed"] is False and out["pushes"][-1]["why"] != "nothing changed"
    r = em.publish_after_lock("u", "r2", "two", [sn["id"]], timeout_s=60)
    assert r["exit"] == 1 and sp_receipts.failed(r) and r["pending"] == [sn["id"]]
    assert any("fetch failed" in x for x in r["tail"])
    os.rename(away, good)
    r = em.publish_after_lock("u", "r3", "back", [], timeout_s=60)
    assert r["exit"] == 0 and r["published"] == [sn["id"]] and r["pending"] == []   # reached: "nothing changed"


def test_739_1c_a_fetch_that_fails_does_not_block_a_push_that_goes_through(box, monkeypatch):
    """A fetch that fails while the push itself is taken (a transient read failure): the entry IS published, judged
    by the remote taking the push, never by the fetch."""
    ex = c.REPO / "exports"
    _write(ex, "fixtures_PL_x.json", "1")
    real = em._sync_to_remote
    monkeypatch.setattr(em, "_sync_to_remote", lambda clone: real(clone) or "fetch failed (exit 128): synthetic")
    sn = em.snapshot_here("one", "host")
    with em.mirror_lock(em.clone_dir(), 5):
        out = em.publish("host", os.environ["SP_EXPORTS_MIRROR_REMOTE"], em.clone_dir())
    assert out["ok"] and out["published"] == [sn["id"]] and out["pushes"][-1]["pushed"]


# ------------------------------------------------------------- the item 3 PR's review, each finding as a test --

def test_review_a_stop_inside_the_retire_never_leaves_an_older_entry_to_push_over_the_newer(box, monkeypatch):
    """Two reviewers' finding: _retire made the pushed entry the base BEFORE dropping the older entries it carried,
    so a stop between (the parent's kill at its bound, a unit stop) left an older entry alone in the queue, and the
    next pass pushed it over the newer bytes already on the mirror (against 736 item 3(b)3). Now the older ones go
    first: a stop at the base's swap leaves only the newest queued, and the mirror never gets the older bytes."""
    ex = c.REPO / "exports"
    y = TODAY - timedelta(days=1)
    good = os.environ["SP_EXPORTS_MIRROR_REMOTE"]
    _write(ex, "window_24h.json", "a", d=y, h=10)
    with em.mirror_lock(em.clone_dir(), 5):                 # a publisher holds the mirror's lock: nothing is pruned
        a = em.snapshot_here("a", "host")
        _write(ex, "window_24h.json", "b", d=y, h=11, in_place=True)
        b = em.snapshot_here("b", "host")
    assert em.pending_ids() == [a["id"], b["id"]]          # b writes every path a writes: one push carries both
    real = os.rename

    def stop_at_the_swap(src, dst):
        if Path(dst).name == em.PENDING_BASE:
            raise SystemExit("stopped at the base's swap")
        return real(src, dst)
    monkeypatch.setattr(os, "rename", stop_at_the_swap)
    with pytest.raises(SystemExit):
        with em.mirror_lock(em.clone_dir(), 5):
            em.publish("host", good, em.clone_dir())
    monkeypatch.setattr(os, "rename", real)
    assert em.pending_ids() == [b["id"]]                   # never a alone: b, already on the mirror, stays queued
    assert _tree(good, box)[f"host/{y.isoformat()}/window_24h.json"] == b"b"
    _write(ex, "window_24h.json", "c", h=9, in_place=True)  # rewritten on a new day: today's entry no longer writes
    s = em.snapshot_here("s", "host")                       # yesterday's dated path, so b is kept, not superseded
    assert em.pending_ids() == [b["id"], s["id"]]
    r = em.publish_after_lock("u", "r", "s", [s["id"]], timeout_s=60)
    assert r["exit"] == 0 and r["pending"] == [] and r["states"] == {s["id"]: "published"}
    tree = _tree(good, box)
    assert tree[f"host/{y.isoformat()}/window_24h.json"] == b"b"     # never the older "a" again
    assert tree[f"host/{TODAY.isoformat()}/window_24h.json"] == b"c" and tree["host/latest/window_24h.json"] == b"c"


def test_review_each_run_reads_its_own_entry_s_state_never_the_pass_s_exit(box, monkeypatch):
    """The review's finding on the capture and the slate: a pass's exit counts every entry it listed, other runs'
    with them. entry_states gives a run its OWN entry's outcome: published (in this pass, or retired at or below the
    last published entry), failed (known: at or below the entry whose push failed, or set aside), else pending (the
    mirror's lock held, the bound, a refusal, an earlier entry's push failing first, or carried by a later entry not
    yet pushed). The notice is the queuing run's alone."""
    root = em.pending_root()
    (root / em.PENDING_BASE).mkdir(parents=True)
    (root / em.PENDING_BASE / em.MANIFEST).write_text(json.dumps({"seq": 50, "top": {}, "bulletins": {}}))
    (root / em.PENDING_ASIDE / f"{70:020d}-1").mkdir(parents=True)
    e = {n: f"{n:020d}-1" for n in (40, 60, 70, 80, 90, 95)}
    st = em.entry_states(root, list(e.values()), published=[e[60]], pending=[e[80], e[90], e[95]],
                         failed_entry=e[90])
    assert st == {e[40]: "published", e[60]: "published", e[70]: "failed", e[80]: "failed", e[90]: "failed",
                  e[95]: "pending"}
    st = em.entry_states(root, [e[40], e[80]], published=[], pending=[e[80]], failed_entry=None)
    assert st == {e[40]: "published", e[80]: "pending"}                  # the lock held, the bound: not reached
    gone = f"{55:020d}-1"                                                 # out of the queue above base: carried
    assert em.entry_states(root, [gone], [], [], None) == {gone: "pending"}
    # publish_after_lock: this run's entry published, another run's entry failing in the same pass. The line counts
    # as failing (the pass failed), the run's own state is published, and this run sends NO notice.
    sent: list[str] = []
    mine, theirs = f"{60:020d}-7", f"{61:020d}-8"
    monkeypatch.setattr(em, "run_publisher", lambda label, timeout_s=90: {
        "exit": 1, "tail": ["push rejected"], "seconds": 1.0,
        "result": {"published": [mine], "pending": [theirs], "failed_entry": theirs, "ok": False}})
    r = em.publish_after_lock("closing", "c1", "x", [mine], notify=lambda t, w=None: sent.append(t) or {"took": "x"})
    assert r["exit"] == 1 and sp_receipts.failed(r) and r["states"] == {mine: "published"} and sent == []
    assert r["notified"] == {"took": None, "own_pushed": True}
    assert r["outcomes"]["notified"] == "none needed (this run's publications were pushed)"
    r = em.publish_after_lock("chain", "w1", "y", [theirs], notify=lambda t, w=None: sent.append(t) or {"took": "x"})
    assert r["states"] == {theirs: "failed"} and len(sent) == 1           # the owner of the failed entry: once


@pytest.mark.parametrize("carrier_fails", [True, False], ids=["its-carrier-failed", "its-carrier-not-reached"])
def test_review_r2_an_entry_pruned_into_a_later_one_takes_the_outcome_of_the_push_that_carries_it(
        box, monkeypatch, carrier_fails):
    """Round two's finding on #1327: two closings queue before the tick publishes; the second's snapshot holds the
    first's files, so 739 1(a) prunes the first at once. When the push carrying it fails, the pruned entry rode on that
    push: KNOWN TO HAVE FAILED (739 item 2 Q3), never pending. When the push that failed came before its carrier (an
    older entry holding yesterday's dated copy), its carrier was not reached: pending, as before."""
    monkeypatch.setenv("SP_EXPORTS_MIRROR_REMOTE", str(box / "nowhere.git"))
    ex = c.REPO / "exports"
    first = None
    if not carrier_fails:                       # an older entry no later one supersedes; its push fails first
        _write(ex, "fixtures_PL_t.json", "y", d=TODAY - timedelta(days=1))
        first = em.snapshot_here("older", "host")["id"]
        _write(ex, "fixtures_PL_t.json", "t", in_place=True)
    _write(ex, "closing_NFL_x.json", '{"nfl": 1}')
    a = em.snapshot_here("closing A", "host")["id"]
    _write(ex, "closing_SOCCER_y.json", '{"soccer": 1}')
    b = em.snapshot_here("closing B", "host")
    assert b["superseded"] == [a] and em.pending_ids() == [x for x in (first, b["id"]) if x]
    m = em.publish_after_lock("closing", "ra,rb", "tick", [a, b["id"]], timeout_s=60)
    assert m["exit"] == 1 and m["left_queue"] == [a] and m["failed_entry"] == (b["id"] if carrier_fails else first)
    assert m["states"] == ({a: "failed", b["id"]: "failed"} if carrier_fails else
                           {a: "pending", b["id"]: "pending"})


def test_review_a_call_to_the_remote_that_never_ends_is_killed_at_its_bound(box, monkeypatch):
    """The review's finding: the squash and a push by hand hold the mirror's lock across git calls to the remote,
    which had no bound, so one stalled connection starved every bounded publisher behind it. Each call to the remote
    is now bounded (GIT_NET_TIMEOUT_S), git and its transport killed together, read as a failed call (exit 124), and
    the mirror's lock is released."""
    monkeypatch.setattr(em, "GIT_NET_TIMEOUT_S", 2)
    remote = _hang_remote(box, monkeypatch)
    clone = em.clone_dir()
    em._ensure_clone(clone, remote)
    t0 = time.monotonic()
    why = em._sync_to_remote(clone)
    assert time.monotonic() - t0 < 15
    assert why.startswith("fetch failed (exit 124): fatal: git fetch timed out after 2s")
    _write(c.REPO / "exports", "fixtures_PL_x.json", "1")
    em.snapshot_here("one", "host")
    t0 = time.monotonic()
    with em.mirror_lock(clone, 5):
        out = em.publish("host", remote, clone, attempts=2)
    assert time.monotonic() - t0 < 30 and not out["ok"] and len(em.pending_ids()) == 1
    with em.mirror_lock(clone, 0):                                       # free again at once
        pass
    time.sleep(0.5)
    pids = [int(x) for x in (box / "hang.pids").read_text().split()]
    assert pids and not any(_alive(p) for p in pids)                    # the transport ended with git
    assert "ConnectTimeout=" in em.SSH_BOUNDS and "ServerAliveInterval=" in em.SSH_BOUNDS


def test_review_an_interrupted_parent_never_leaves_its_publisher_running(box, monkeypatch):
    """The review's finding: run_publisher killed its child's process group only at the bound; an interrupt or a stop
    of the parent left the publisher (in a session of its own, so no signal reaches it) running and holding the
    mirror's lock. Any exception now kills the group, as run_capture does."""
    monkeypatch.setenv("SP_EXPORTS_MIRROR_REMOTE", _hang_remote(box, monkeypatch))
    _write(c.REPO / "exports", "fixtures_PL_x.json", "1")
    em.snapshot_here("one", "host")
    real_popen = subprocess.Popen
    started: list = []

    class Interrupted(real_popen):
        def communicate(self, *a, **k):
            if started and self is started[0] and k.get("timeout") == 60:
                deadline = time.monotonic() + 30
                while not (box / "hang.pids").exists() and time.monotonic() < deadline:
                    time.sleep(0.1)
                raise KeyboardInterrupt
            return super().communicate(*a, **k)

        def __init__(self, args, *a, **k):
            super().__init__(args, *a, **k)
            if any(str(x).endswith("exports_mirror.py") for x in args):
                started.append(self)
    monkeypatch.setattr(subprocess, "Popen", Interrupted)
    with pytest.raises(KeyboardInterrupt):
        em.run_publisher("x", timeout_s=60)
    started[0].wait(timeout=10)                                          # the publisher is gone
    time.sleep(0.5)
    pids = [int(x) for x in (box / "hang.pids").read_text().split()]
    assert pids and not any(_alive(p) for p in pids)
    with em.mirror_lock(em.clone_dir(), 0):                              # and its lock with it
        pass


def test_review_739_1a_the_bound_across_utc_days_one_entry_per_rewritten_name_per_day(box, monkeypatch):
    """The review's finding: the stated bound ("one surviving entry per UTC day") was false across days. An entry
    survives while it holds a dated path no later entry writes: the last one taken before a file kept under a FIXED
    name is first rewritten on a later UTC day (or leaves exports/). The bound as stated in the PR body: at most one
    entry per such file per UTC day of the outage, plus the newest, each a copy only of what changed since the entry
    before it. Two fixed names (the window card hourly, the results tally daily) away three days, four steps a day:
    six entries, not twelve; a file named by its date adds none. When the remote is back, each day's last dated copy
    reaches the mirror, as it would have with no outage."""
    good = os.environ["SP_EXPORTS_MIRROR_REMOTE"]
    monkeypatch.setenv("SP_EXPORTS_MIRROR_REMOTE", str(box / "nowhere.git"))
    ex = c.REPO / "exports"
    days = [TODAY - timedelta(days=k) for k in (2, 1, 0)]
    _write(ex, "window_24h.json", "w-start", d=TODAY - timedelta(days=3))
    _write(ex, "results_tally.json", "r-start", d=TODAY - timedelta(days=3))
    for d in days:
        _write(ex, f"fixtures_PL_{d.isoformat()}.json", f"f-{d}", d=d, h=1)    # named by its date: adds none
        for h in (2, 8, 14, 20):
            _write(ex, "window_24h.json", f"w-{d}-{h}", d=d, h=h, in_place=True)
            if h == 14:
                _write(ex, "results_tally.json", f"r-{d}", d=d, h=h, in_place=True)
            em.snapshot_here(f"{d} {h}", "host")
    assert len(em.pending_ids()) == 6                                    # 2 fixed names x 3 days, not 12 steps
    files, _ = _disk(em.pending_root())
    assert files <= 6 * 3 + 6                                            # 3 files an entry at most, 6 manifests
    monkeypatch.setenv("SP_EXPORTS_MIRROR_REMOTE", good)
    assert em.publish_after_lock("u", "r", "back", [], timeout_s=60)["exit"] == 0
    tree = _tree(good, box)
    for d in days:
        assert tree[f"host/{d.isoformat()}/window_24h.json"] == f"w-{d}-20".encode()
        assert tree[f"host/{d.isoformat()}/results_tally.json"] == f"r-{d}".encode()
        assert tree[f"host/{d.isoformat()}/fixtures_PL_{d.isoformat()}.json"] == f"f-{d}".encode()


def test_review_the_squash_takes_the_mirror_s_lock_and_waits_no_longer_than_its_bound(box, monkeypatch):
    """test_b2's last clause, run: the weekly squash is the clone's other writer, so it takes the mirror's own lock
    (never the DB lock). Held by a publisher, the squash does not run and says so (exit 1) once its wait ends;
    released, it runs once. Its git calls are bounded (GIT_NET_TIMEOUT_S, test_review_a_call_to_the_remote...)."""
    ran: list[bool] = []

    def squash(remote, clone):
        ran.append(_db_lock_free())
        return {"squashed": True}
    monkeypatch.setattr(em, "squash", squash)
    monkeypatch.setattr(em, "SQUASH_LOCK_WAIT_S", 1)
    em.clone_dir().parent.mkdir(parents=True, exist_ok=True)
    with open(em.mirror_lock_path(), "a+") as f:
        fcntl.flock(f, fcntl.LOCK_EX)
        assert em.main(["squash"]) == 1 and ran == []
    assert em.main(["squash"]) == 0 and ran == [True]


def test_review_the_guard_s_other_two_teeth(box, net_guard, monkeypatch):
    """The guard's socket clause and its other way round, each shown to fire: a connect made while the DB lock is
    held, and the DB lock taken while a network child still runs (a git call to a remote that never answers). Each
    violation is taken out of the list here so the teardown passes; a chain or a closing that did either would fail."""
    srv = socket.socket()
    srv.bind(("127.0.0.1", 0))
    srv.listen(1)
    try:
        with c.db_lock(timeout_s=5):
            with socket.create_connection(srv.getsockname(), timeout=5):
                pass
    finally:
        srv.close()
    caught = list(net_guard)
    net_guard.clear()
    assert caught and all("under the DB lock" in x for x in caught) and any("create_connection" in x for x in caught)
    p = subprocess.Popen(["git", "ls-remote", _hang_remote(box, monkeypatch)], stdin=subprocess.DEVNULL,
                         stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    try:
        assert net_guard == []                                   # started with the lock free: no violation yet
        with c.db_lock(timeout_s=5):
            pass
    finally:
        p.kill()
        p.wait(timeout=10)
    caught = list(net_guard)
    net_guard.clear()
    assert len(caught) == 1 and caught[0].startswith("the DB lock taken while a network child runs: git ls-remote")


def test_review_a_chain_s_every_snapshot_is_taken_under_its_lock(box, net_guard, monkeypatch):
    """736 item 3(b)2 and 739 item 1(b) ("snapshot per step"): each step's snapshot is taken while the chain holds the
    DB lock (this process's marker set and a fresh fd's flock refused), a failed step's too, never after the release;
    the push is after it (test_b1)."""
    took: list[tuple[bool, bool]] = []
    real = em.snapshot_here

    def spy(*a, **k):
        took.append((c.lock_held_by_caller(), _db_lock_free()))
        return real(*a, **k)
    monkeypatch.setattr(em, "snapshot_here", spy)
    name = _chain(monkeypatch, [["write", "fixtures_PL_t.json", "s1"], ["write", "window_24h.json", "w1"],
                                ["boom", "fail"], ["never"]])
    assert sp_run.main([name]) == 3
    assert took == [(True, False)] * 3
    m = [r for r in _receipts(box) if r["kind"] == "mirror"]
    assert len(m) == 1 and len(m[0]["queued"]) == 3


def test_review_a_chain_s_failed_publication_is_notified_once_through_its_own_notice(box, monkeypatch):
    """736 item 3(c) in a chain: a push that fails is receipted on the mirror line, counts as failing, and is NOTIFIED
    once (sp_run's own notice, the operator's topic); the chain's exit stays its steps'. The next run that publishes
    the same pending entry, and fails again, sends nothing and says it was notified before."""
    import sp_notify
    sent: list[tuple[str, str]] = []
    monkeypatch.setattr(sp_notify, "deliver", lambda kind=None, title="", body="", **k:
                        sent.append((title, body)) or True)
    monkeypatch.setenv("SP_EXPORTS_MIRROR_REMOTE", str(box / "nowhere.git"))
    name = _chain(monkeypatch, [["write", "fixtures_PL_t.json", "s1"]])
    assert sp_run.main([name]) == 0
    m = [r for r in _receipts(box) if r["kind"] == "mirror"]
    assert len(m) == 1 and m[0]["exit"] == 1 and sp_receipts.failed(m[0]) and m[0]["pending"] == m[0]["queued"]
    mine = [s for s in sent if "exports mirror" in s[0]]
    assert len(mine) == 1 and mine[0][0].endswith("exports mirror push FAILED")
    assert m[0]["outcomes"]["notified"] == "taken (ntfy)"
    chain = [r for r in _receipts(box) if r["kind"] == "chain"][-1]
    assert chain["exit"] == 0 and chain["mirror"]["exit"] == 1 and chain["mirror"]["pending"] == 1
    sp_run._QUEUED[:] = m[0]["queued"]                         # the same publication, the next run's to carry
    r2 = sp_run.mirror_publish(name, "r2")
    assert r2["exit"] == 1 and r2["outcomes"]["notified"] == "notified before"
    assert len([s for s in sent if "exports mirror" in s[0]]) == 1


@pytest.mark.parametrize("prune", [True, False], ids=["pruned", "not-pruned"])
@pytest.mark.parametrize("shape", ["AB-fail", "ABC-fail", "XAB-X-fails", "AB-ok"])
def test_review_r2_pruning_never_changes_an_entry_s_state(box, monkeypatch, prune, shape):
    """The #1327 review, round two: the same queue, once with 739 1(a)'s prune and once with the prune held off (the
    mirror's lock held while each snapshot is taken): every run's entry reads the same state either way, so a
    pruned entry takes the outcome of the push that carried its bytes (failed, published, or pending when that push
    was never reached)."""
    if shape != "AB-ok":
        monkeypatch.setenv("SP_EXPORTS_MIRROR_REMOTE", str(box / "nowhere.git"))
    ex = c.REPO / "exports"
    hold = contextlib.nullcontext() if prune else em.mirror_lock(em.clone_dir(), 0)
    ids = []
    with hold:
        if shape.startswith("XAB"):
            _write(ex, "fixtures_PL_t.json", "y", d=TODAY - timedelta(days=1))
            ids.append(em.snapshot_here("older", "host")["id"])
            _write(ex, "fixtures_PL_t.json", "t", in_place=True)
        _write(ex, "closing_NFL_x.json", '{"nfl": 1}')
        ids.append(em.snapshot_here("A", "host")["id"])
        _write(ex, "closing_SOCCER_y.json", '{"soccer": 1}')
        ids.append(em.snapshot_here("B", "host")["id"])
        if shape == "ABC-fail":
            _write(ex, "closing_NHL_z.json", '{"nhl": 1}')
            ids.append(em.snapshot_here("C", "host")["id"])
    m = em.publish_after_lock("closing", "r", "tick", ids, timeout_s=60)
    expect = {"AB-fail": ["failed", "failed"], "ABC-fail": ["failed", "failed", "failed"],
              "XAB-X-fails": ["failed", "pending", "pending"], "AB-ok": ["published", "published"]}[shape]
    assert [m["states"][e] for e in ids] == expect


def test_review_two_runs_failing_on_one_entry_notify_it_once_however_their_notices_overlap(box, monkeypatch):
    """The #1327 review: two runs whose jobs hold the SAME pending entry (a watch tick and a closing run by hand both
    read the closings' written-down publications; or two watch processes) each run the publisher once the DB lock is
    released. The mirror's lock serializes the two publishers but is released before the notice, so the second run
    read no marker while the first was still sending its notice, and both sent one a channel took: two pages for one
    publication (736 item 3(c): "notified once"). The first run's notice is held here until the second run's publisher
    has returned (a slow ntfy, inside NOTIFY_MAX_S): the entry is notified once, by one run; the other says another
    run is notifying it."""
    monkeypatch.setenv("SP_EXPORTS_MIRROR_REMOTE", str(box / "nowhere.git"))      # the remote failing fast
    _write(c.REPO / "exports", "fixtures_PL_x.json", '{"v": 1}')
    eid = em.snapshot_here("one", "host")["id"]
    real = em.run_publisher
    returned: list = []
    monkeypatch.setattr(em, "run_publisher", lambda *a, **k: returned.append(real(*a, **k)) or returned[-1])
    sent: list = []
    other = threading.Event()               # the other run has written its line, or sent a notice of its own

    def note(text, what=None):
        sent.append(threading.current_thread().name)
        if len(sent) > 1:
            other.set()
        else:
            other.wait(30)                  # the first notice is still out while the other run reads its entry
        return {"took": "card"}
    out: dict = {}

    def one(n):
        out[n] = em.publish_after_lock("closing", n, n, [eid], notify=note, timeout_s=60)
        other.set()
    runs = [threading.Thread(target=one, args=(n,), name=n) for n in ("watch", "by-hand")]
    for t in runs:
        t.start()
    for t in runs:
        t.join(90)
    assert [r["exit"] for r in returned] == [1, 1]           # both publishers ran and failed on the one entry
    assert len(sent) == 1, f"one entry notified {len(sent)} times: {sent}"
    lines = sorted(out.values(), key=lambda r: bool(r["notified"].get("took")))
    assert lines[1]["notified"] == {"took": "card"} and lines[1]["outcomes"]["notified"] == "taken (card)"
    assert lines[0]["notified"]["took"] is None and "in_flight" in lines[0]["notified"]
    assert lines[0]["outcomes"]["notified"] == "being notified by another run"
    assert all(sp_receipts.failed(r) for r in out.values()) and em.pending_ids() == [eid]
    # the claim is released with the notice: a later failing pass reads the marker and says notified before
    r3 = em.publish_after_lock("closing", "r3", "again", [eid], notify=note, timeout_s=60)
    assert len(sent) == 1 and r3["outcomes"]["notified"] == "notified before"


def test_review_a_notice_claim_is_released_when_no_channel_took_it_or_its_owner_died(box, monkeypatch):
    """The claim is never a stale reservation: a run whose notice no channel took leaves the entry unmarked and its
    claim released, so the next failing publication sends it again (504 item 4(b)); a run killed while it held the
    claim (a flock: the OS drops it with its process) never stops a later run's notice."""
    monkeypatch.setenv("SP_EXPORTS_MIRROR_REMOTE", str(box / "nowhere.git"))
    _write(c.REPO / "exports", "fixtures_PL_x.json", '{"v": 1}')
    eid = em.snapshot_here("one", "host")["id"]
    sent: list = []
    r1 = em.publish_after_lock("closing", "r1", "one", [eid], notify=lambda t, w=None: sent.append(t) or {"took": None},
                               timeout_s=60)
    assert len(sent) == 1 and r1["outcomes"]["notified"] == "NOT taken"
    code = ("import sys, os; sys.path.insert(0, %r); import sp_common as c; from pathlib import Path; "
            "c.REPO = Path(%r); import exports_mirror as em; "
            "h = em._claim_notice(em.pending_root(), %r); print('held' if h else 'busy', flush=True); os._exit(9)"
            % (str(ROOT / "deploy" / "hosting"), str(c.REPO), eid))
    p = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, timeout=60)
    assert (p.returncode, p.stdout.strip()) == (9, "held")       # it claimed, and died holding it
    r2 = em.publish_after_lock("closing", "r2", "two", [eid], notify=lambda t, w=None: sent.append(t) or {"took": "x"},
                               timeout_s=60)
    assert len(sent) == 2 and r2["outcomes"]["notified"] == "taken (x)"
