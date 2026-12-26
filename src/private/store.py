"""
THE PRIVATE STORE'S PATHS, LOCKS AND INIT (lane inferred-layer, PR 1; ARCHITECT 2026-12-03, addendum 634 items 2(a),
2(k), 2(l) and 5; docs/specs/inferred-layer.md sections 1, 1.4, 2 and 4; #1114 items 5 and 13; the PR 1 critique's
F4, F5, F6, F7 and F14).

- THE FOLDERS. SP_PRIVATE_DIR is a NAME in host.env (spec 1: "the code refuses when it is unset"); its ruled value is
  RULED_PRIVATE_DIR. The private backups live in PRIVATE_BACKUP_DIR, one folder per source (#1114 item 13, option 1).
  The architect's enabling block makes both folders (owner sp, mode 0700, spec 1); nothing here ever creates either.
  Both constants are read AT CALL TIME (callers write `store.PRIVATE_BACKUP_DIR`, never `from store import ...`), so a
  test points them at a tmp folder by monkeypatching this module's attribute.
- THE REFUSALS (private_dir, private_backup_dir): unset or empty, relative, overlapping a folder the store must never
  share (the sports backups, the backup pull's REMOTE_DIR, the checkout, data/, exports/, the live DB's folder, and each
  other), absent, or not owned by the running user with mode 0700. Containment is compared by path COMPONENTS on
  resolved paths, never by string prefix: "/var/backups/sports-predictor-private" starts with
  "/var/backups/sports-predictor" as a string and is still its sibling, not its child (critique F4).
- THE NAMES (#1114 item 5): ^[a-z0-9][a-z0-9_-]{0,63}$ (no dot, no slash, no leading dash, so ".locks" and an
  ".init-*" staging folder can never be a source); "sports" is reserved (spec 1); "inferred_calls" goes only with type
  ledger, and type ledger only with it (spec 1.1).
- THE LOCKS (spec 4): every writer under <source>/, and every private backup of it, holds <SP_PRIVATE_DIR>/.locks/
  <source>.lock (an exclusive flock, taken non-blocking: a held lock is a refusal, never a wait). The ledger's lock is
  taken per write with a bounded wait (ledger_lock). A process that holds locks for its children (run_migrations)
  names them in HELD_ENV, "<pid>:<source>,<source>"; a child trusts it only when the pid is not its own (the pattern
  of sp_common.HELD_ENV / lock_held_by_caller).
- INIT (spec 1.4; critique F6): a new store is built whole in <SP_PRIVATE_DIR>/.init-<source>-<pid>/ and renamed into
  <source>/ under the source's lock, so a crash leaves no half-made source that every writer and the destroy would
  refuse; the staging name is never a valid source, so nothing else reads it.
- engine_for() opens a store through its OWN engine, never src.db.database.get_engine() (whose connect hook makes
  data/'s folder); nothing here imports src.db.database or config.

Settings are read through deploy/hosting/sp_common.setting (the environment, else host.env, else the checkout's .env),
imported lazily, so the sp_* scripts and the CLI read SP_PRIVATE_DIR the one same way.
"""
from __future__ import annotations

import fcntl
import hashlib
import os
import re
import shutil
import sqlite3
import stat
import sys
import time
from contextlib import closing, contextmanager
from datetime import date, datetime, timezone
from pathlib import Path, PurePosixPath

from sqlalchemy import create_engine, event, inspect, text
from sqlalchemy.orm import Session
from sqlalchemy.pool import NullPool

from src.private import schema as ps

REPO = Path(__file__).resolve().parents[2]
HOSTING = REPO / "deploy" / "hosting"

# The ruled folders (spec 1 and 2). Read at call time; see the module docstring.
RULED_PRIVATE_DIR = "/var/lib/sports-predictor/private"
PRIVATE_BACKUP_DIR = "/var/backups/sports-predictor-private"
SETTING = "SP_PRIVATE_DIR"

# The two folders' required owner and mode (spec 1: "owner sp, mode 0700"; critique F14). The owner is the running
# user: the units and the block's by-hand runs are the sp user.
FOLDER_MODE = 0o700
STORE_MODE = 0o600

NAME_RE = re.compile(r"[a-z0-9][a-z0-9_-]{0,63}")     # matched by fullmatch: "$" would let a trailing newline in
LOCKS = ".locks"
STORE_FILE = "store.db"
# What private-init makes inside a new <source>/ beside store.db (spec 1). bench/ is the bench's (PR 2), made by it.
SOURCE_SUBDIRS = ("payloads", "receipts")
STAGING_PREFIX = ".init-"
MIGRATE_RE = re.compile(r"migrate_private_[A-Za-z0-9_]+\.py")     # fullmatch

# A child process's inherited locks (spec 4; sp_common.HELD_ENV's pattern): "<pid>:<source>,<source>".
HELD_ENV = "SP_PRIVATE_LOCKS_HELD"
# The ledger's lock is per write, with a bounded wait of a few seconds, then that call is refused (spec 4).
LEDGER_WAIT_S = 5.0
LEDGER_POLL_S = 0.05


class Refused(Exception):
    """A refusal: the reason, said whole. Nothing was created, locked or removed past the point it names."""


class NotConfigured(Refused):
    """SP_PRIVATE_DIR is unset or empty: no private store exists on this machine (the daily backup's one line)."""


# ---------------------------------------------------------------------------
# Settings and the folders the store must never share
# ---------------------------------------------------------------------------

def _hosting(module: str):
    """Import one deploy/hosting module (stdlib-only) by name; the CLI's precedent (sys.path insert, then import)."""
    if str(HOSTING) not in sys.path:
        sys.path.insert(0, str(HOSTING))
    return __import__(module)


def setting_value() -> str | None:
    """SP_PRIVATE_DIR as set, stripped; None when unset or empty (both mean no private store)."""
    v = _hosting("sp_common").setting(SETTING)
    v = (v or "").strip()
    return v or None


def _resolved(p) -> Path:
    return Path(os.path.realpath(os.fspath(p)))


def inside(target, root) -> bool:
    """True when `target` is `root` or below it, by path components on resolved paths (critique F4): never a string
    prefix, so a sibling whose name only starts with root's name is NOT inside."""
    t, r = _resolved(target), _resolved(root)
    return t == r or r in t.parents


def _overlap(a, b) -> bool:
    """a and b are the same folder, or one is inside the other."""
    return inside(a, b) or inside(b, a)


def _never_shared() -> list:
    """(label, path) of every folder a private folder must neither equal, sit inside nor contain (critique F5): the
    sports backups (SP_BACKUP_DIR, as sp_backup reads it, and the backup pull's REMOTE_DIR, pull_backup.py), the
    checkout, its data/ and exports/, and the live DB's folder (law 5)."""
    c = _hosting("sp_common")
    out = [("the sports backups (SP_BACKUP_DIR)", _hosting("sp_backup").backup_dir()),
           ("the backup pull's REMOTE_DIR", Path(_hosting("pull_backup").REMOTE_DIR))]
    for label, repo in (("the checkout", REPO), ("the checkout", Path(c.REPO))):
        out += [(label, repo), (f"{label}'s data/", repo / "data"), (f"{label}'s exports/", repo / "exports")]
    try:
        out.append(("the live DB's folder", c.db_path().parent))
    except ValueError:                              # not a SQLite URL: no DB folder to keep apart from
        pass
    return out


def _refuse_overlap(name: str, p: Path, others) -> None:
    for label, other in others:
        if _overlap(p, other):
            if _resolved(p) == _resolved(other):
                how = "is"
            elif inside(p, other):
                how = "is inside"
            else:
                how = "contains"
            raise Refused(f"{name} {p} {how} {label} ({_resolved(other)}): the private folders share no folder "
                          "with anything that is carried, pulled, mirrored or backed up (spec 1; law 5)")


def _refuse_owner_mode(name: str, p: Path) -> None:
    """The running user owns it and its mode is exactly 0700 (spec 1; critique F14). A folder made by anything else
    (root's 0755 from a unit's mount, say) is refused, never used and never chmod-ed here: the block fixes it."""
    st = os.stat(p)
    mode = stat.S_IMODE(st.st_mode)
    if st.st_uid != os.getuid() or mode != FOLDER_MODE:
        raise Refused(f"{name} {p} is owned by uid {st.st_uid} with mode {mode:04o}; it must be the running user's "
                      f"(uid {os.getuid()}) with mode {FOLDER_MODE:04o} (spec 1: the enabling block makes it, owner "
                      "sp, mode 0700)")


def _absolute(name: str, value: str) -> Path:
    if not os.path.isabs(value):
        raise Refused(f"{name} {value!r} is not an absolute path")
    return Path(os.path.normpath(value))


def _refuse_absent(name: str, p: Path) -> None:
    if not p.is_dir():
        raise Refused(f"{name} {p} does not exist (the architect's enabling block makes it, spec 1; nothing here "
                      "creates it)")


def private_dir(*, must_exist: bool = True, check_owner: bool = True) -> Path:
    """SP_PRIVATE_DIR, checked, resolved. Refuses (NotConfigured) when unset or empty; refuses (Refused) when relative,
    when it overlaps PRIVATE_BACKUP_DIR or any folder of _never_shared(), when absent (must_exist), and when not the
    running user's with mode 0700 (check_owner). `check_owner=False` is for tests only: no setting turns it off."""
    v = setting_value()
    if v is None:
        raise NotConfigured(f"{SETTING} is unset (spec 1: the code refuses when it is unset; its value, set by the "
                            f"architect's enabling block, is {RULED_PRIVATE_DIR})")
    p = _absolute(SETTING, v)
    _refuse_overlap(SETTING, p, [("the private backups folder (PRIVATE_BACKUP_DIR)", Path(PRIVATE_BACKUP_DIR))]
                    + _never_shared())
    if must_exist:
        _refuse_absent(SETTING, p)
        if check_owner:
            _refuse_owner_mode(SETTING, p)
    return _resolved(p)


def private_backup_dir(*, must_exist: bool = True, check_owner: bool = True) -> Path:
    """PRIVATE_BACKUP_DIR (this module's attribute, read now), checked, resolved: absolute, apart from every folder of
    _never_shared() (component-wise, so the ruled sibling of /var/backups/sports-predictor is accepted and a real child
    of it refused), present (must_exist) and the running user's with mode 0700 (check_owner; tests only turn it off).
    Its overlap with SP_PRIVATE_DIR is private_dir()'s refusal."""
    p = _absolute("PRIVATE_BACKUP_DIR", str(PRIVATE_BACKUP_DIR))
    _refuse_overlap("PRIVATE_BACKUP_DIR", p, _never_shared())
    if must_exist:
        _refuse_absent("PRIVATE_BACKUP_DIR", p)
        if check_owner:
            _refuse_owner_mode("PRIVATE_BACKUP_DIR", p)
    return _resolved(p)


# ---------------------------------------------------------------------------
# Names and the paths under the folders (#1114 item 5)
# ---------------------------------------------------------------------------

def check_source(name, store_type: str | None = None) -> str:
    """The name rule, and with `store_type` the type rule. Returns the name; Refused otherwise."""
    if not isinstance(name, str) or not NAME_RE.fullmatch(name):
        raise Refused(f"source name {name!r} does not match ^{NAME_RE.pattern}$ (lowercase letters, digits, '_' and "
                      "'-'; no dot, no slash, no leading '-'; 64 characters at most)")
    if name == ps.RESERVED_SOURCE:
        raise Refused(f"source name {name!r} is reserved (spec 1: no private file may ever match the backup pull's "
                      "sports_* pattern)")
    if store_type is not None:
        if store_type not in ps.STORE_TYPES:
            raise Refused(f"store type {store_type!r} is not one of {', '.join(ps.STORE_TYPES)}")
        if (store_type == "ledger") != (name == ps.LEDGER_SOURCE):
            raise Refused(f"the calls ledger is the one source named {ps.LEDGER_SOURCE!r}, and that name is type "
                          f"ledger only (spec 1.1): {name!r} with type {store_type!r} is refused")
    return name


def _contained(target: Path, root: Path, what: str) -> Path:
    if not inside(target, root):
        raise Refused(f"{what} {target} resolves to {_resolved(target)}, outside {root}")
    return target


def source_dir(source: str, root: Path | None = None) -> Path:
    """<SP_PRIVATE_DIR>/<source>: the name checked, never a symlink, and inside the private folder once resolved."""
    check_source(source)
    root = private_dir() if root is None else root
    p = root / source
    if p.is_symlink():
        raise Refused(f"{p} is a symlink: a source's folder is a real folder inside {root}, never a link")
    return _contained(p, root, "the source's folder")


def store_path(source: str, root: Path | None = None) -> Path:
    return source_dir(source, root) / STORE_FILE


def require_store(source: str, root: Path | None = None) -> Path:
    """For every writer but private-init, AFTER it holds the source's lock (spec 4): the folder and its store.db must
    exist, as a real folder and a regular file. Nothing here creates either."""
    d = source_dir(source, root)
    if not d.is_dir():
        raise Refused(f"{d} does not exist: no store {source!r} (private-init makes a source; no writer does)")
    s = d / STORE_FILE
    if s.is_symlink() or not s.is_file():
        raise Refused(f"{s} is not a store file (absent, or not a regular file)")
    return s


def backup_source_dir(source: str, root: Path | None = None) -> Path:
    """PRIVATE_BACKUP_DIR/<source> (#1114 item 13, option 1): never a symlink, inside the backups folder."""
    check_source(source)
    root = private_backup_dir() if root is None else root
    p = root / source
    if p.is_symlink():
        raise Refused(f"{p} is a symlink: a source's backups folder is a real folder inside {root}, never a link")
    return _contained(p, root, "the source's backups folder")


def backup_name(source: str, now: datetime, repeat: bool = False) -> str:
    """<source>_YYYY-MM-DD.db, with _HHMMSS on a same-day repeat (never an overwrite; sp_backup's rule, spec 2)."""
    check_source(source)
    return f"{source}_{now.strftime('%Y-%m-%d')}" + (f"_{now.strftime('%H%M%S')}" if repeat else "") + ".db"


def backup_re(source: str) -> re.Pattern:
    """The ONE pattern of a source's private backups, used by the backup, the prune and the destroy: the source's
    exact name, then the date and the optional repeat stamp. Group 1 is the day."""
    check_source(source)
    return re.compile(rf"^{re.escape(source)}_(\d{{4}}-\d{{2}}-\d{{2}})(_\d{{6}})?\.db\Z")


def _day(day) -> str:
    if isinstance(day, datetime):
        return day.strftime("%Y-%m-%d")
    if isinstance(day, date):
        return day.isoformat()
    try:
        return date.fromisoformat(str(day)).isoformat()
    except ValueError:
        raise Refused(f"{day!r} is not a date (YYYY-MM-DD)") from None


def payload_path_refusal(path, source: str) -> str | None:
    """Why `path` is not a payload path of `source`, or None (spec 1.2: the store's own payload-root rule, under
    <source>/payloads/ only; record.payload_path_refusal's pattern). A payload path is relative to SP_PRIVATE_DIR:
    <source>/payloads/<YYYY-MM-DD>/<file>, plain parts only (no '..', no '.', no backslash, no empty part)."""
    s = str(path)
    if not s or "\\" in s or "\x00" in s or s.startswith("/"):
        return f"payload_path {s!r} is not a plain relative path"
    raw = s.split("/")
    if any(part in ("", ".", "..") for part in raw):
        return f"payload_path {s!r} is not a plain relative path"
    if len(raw) != 4 or raw[0] != source or raw[1] != "payloads":
        return f"payload_path {s!r} is not <{source}>/payloads/<YYYY-MM-DD>/<file>"
    try:
        if date.fromisoformat(raw[2]).isoformat() != raw[2]:
            raise ValueError
    except ValueError:
        return f"payload_path {s!r}: {raw[2]!r} is not a date (YYYY-MM-DD)"
    return None


def payload_path(source: str, day, name: str) -> str:
    """The relative payload path <source>/payloads/<YYYY-MM-DD>/<name>, refused unless payload_path_refusal passes."""
    check_source(source)
    rel = f"{source}/payloads/{_day(day)}/{name}"
    why = payload_path_refusal(rel, source)
    if why:
        raise Refused(why)
    return rel


def payload_file(rel: str, source: str, root: Path | None = None) -> Path:
    """The absolute file of a relative payload path: the rule, then containment once resolved, so a symlinked
    payloads/ or date folder that leads out of <source>/payloads/ is refused. The payloads/ folder itself is checked
    first (never a symlink, and inside the real <source>/ once resolved): resolving both sides of the final check
    would otherwise accept a payloads/ link and everything beneath its target."""
    why = payload_path_refusal(rel, source)
    if why:
        raise Refused(why)
    sdir = source_dir(source, root)
    base = sdir / "payloads"
    if base.is_symlink():
        raise Refused(f"{base} is a symlink: a source's payloads folder is a real folder inside {sdir}, never a link")
    _contained(base, sdir, "the payloads folder")
    p = base.parent.parent / PurePosixPath(rel)
    return _contained(p, base, "the payload")


# ---------------------------------------------------------------------------
# The locks (spec 4)
# ---------------------------------------------------------------------------

def locks_dir(root: Path | None = None) -> Path:
    """<SP_PRIVATE_DIR>/.locks, made here if absent (critique F7: the lock's folder must exist before any lock can be
    taken), mode 0700. It sits outside every <source>/, so "no writer creates the source's folder" still holds."""
    root = private_dir() if root is None else root
    d = root / LOCKS
    if d.is_symlink():
        raise Refused(f"{d} is a symlink: the lock folder is a real folder inside {root}")
    d.mkdir(mode=FOLDER_MODE, exist_ok=True)
    os.chmod(d, FOLDER_MODE)                        # mkdir's mode is cut by the umask; the folder is 0700 whatever it was
    return _contained(d, root, "the lock folder")


def lock_file(source: str, root: Path | None = None) -> Path:
    check_source(source)
    return locks_dir(root) / f"{source}.lock"


def _open_lock(p: Path) -> int:
    return os.open(p, os.O_RDWR | os.O_CREAT | os.O_NOFOLLOW | getattr(os, "O_CLOEXEC", 0), STORE_MODE)


def held_by_caller(source: str) -> bool:
    """True when an ANCESTOR process holds `source`'s lock and said so in HELD_ENV (its pid is not this one)."""
    v = os.environ.get(HELD_ENV) or ""
    pid, _, names = v.partition(":")
    return bool(v) and pid != str(os.getpid()) and source in names.split(",")


def held_value(sources) -> str:
    """HELD_ENV's value for this process holding `sources`."""
    return f"{os.getpid()}:{','.join(sorted(sources))}"


@contextmanager
def held_marker(sources):
    """HELD_ENV names `sources` as held by this process while inside; restored after. For a holder that runs children
    (run_migrations): the children inherit os.environ."""
    prev = os.environ.get(HELD_ENV)
    os.environ[HELD_ENV] = held_value(sources)
    try:
        yield
    finally:
        if prev is None:
            os.environ.pop(HELD_ENV, None)
        else:
            os.environ[HELD_ENV] = prev


def _lock_path(source: str, root: Path | None) -> Path:
    """lock_file, with an OSError (the .locks folder cannot be made or set 0700) turned into Refused: a lock that
    cannot be taken is a refusal before anything is done, never an uncaught error (an exit code a caller reads)."""
    try:
        return lock_file(source, root)
    except OSError as e:
        raise Refused(f"the lock of {source!r} cannot be taken: its folder cannot be made ({type(e).__name__}: {e}); "
                      "nothing done") from None


@contextmanager
def _flock(p: Path, wait_s: float, held_msg: str):
    try:
        fd = _open_lock(p)
    except OSError as e:                             # O_NOFOLLOW on a link (ELOOP), a file it cannot open (EACCES)
        raise Refused(f"the lock file {p} cannot be opened ({type(e).__name__}: {e}): a lock is a regular file this "
                      "user can open, never a link; nothing done") from None
    try:
        deadline = time.monotonic() + wait_s
        while True:
            try:
                fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
                break
            except BlockingIOError:
                if time.monotonic() >= deadline:
                    raise Refused(held_msg) from None
                time.sleep(LEDGER_POLL_S)
        yield p
    finally:
        os.close(fd)                                 # closing the descriptor releases the flock


@contextmanager
def source_lock(source: str, root: Path | None = None, *, inherited_ok: bool = False):
    """The source's exclusive lock, taken NON-BLOCKING (spec 4: a writer that waited could recreate a destroyed
    source); held means Refused. `inherited_ok=True` (the migrate file run as run_migrations' child) yields without
    locking when HELD_ENV names the source from an ancestor. Yields the lock file's path, or None when inherited."""
    if inherited_ok and held_by_caller(check_source(source)):
        yield None
        return
    p = _lock_path(source, root)
    with _flock(p, 0.0, f"the lock of {source!r} ({p}) is held by another process; nothing done"):
        yield p


@contextmanager
def ledger_lock(root: Path | None = None, wait_s: float | None = None):
    """The calls ledger's lock, per write (spec 4): waits a bounded few seconds (LEDGER_WAIT_S), then Refused (that
    call is refused and counted by its caller, never dropped silently). A reader holding both takes its domain's
    lock first. Its callers are PR 2's."""
    wait_s = LEDGER_WAIT_S if wait_s is None else wait_s
    p = _lock_path(ps.LEDGER_SOURCE, root)
    with _flock(p, wait_s, f"the ledger's lock ({p}) is still held after {wait_s:g}s; this write is refused"):
        yield p


# ---------------------------------------------------------------------------
# The store's own engine, its type and its readiness
# ---------------------------------------------------------------------------

_MODES = ("ro", "rw", "rwc")


def engine_for(path, mode: str = "rw"):
    """An engine on ONE store file, never get_engine(): its own pool (NullPool: nothing stays open after use, so a
    rename or a destroy finds no handle), SQLite's URI mode ("ro"; "rw", which never creates a file; "rwc", init's
    only), and foreign keys on. The caller disposes it."""
    if mode not in _MODES:
        raise ValueError(f"mode {mode!r} is not one of {_MODES}")
    uri = Path(path).resolve().as_uri() + f"?mode={mode}"
    engine = create_engine("sqlite://", creator=lambda: sqlite3.connect(uri, uri=True), poolclass=NullPool)

    @event.listens_for(engine, "connect")
    def _fk(dbapi_conn, _rec):
        dbapi_conn.execute("PRAGMA foreign_keys = ON")
    return engine


def store_type(target) -> str | None:
    """The store's type from its private_store row: a path (opened read-only) or a Session / Connection. None when
    the row is absent or unreadable (callers refuse; a type is never guessed)."""
    try:
        if isinstance(target, (str, os.PathLike)):
            uri = Path(target).resolve().as_uri() + "?mode=ro"
            con = sqlite3.connect(uri, uri=True)
            try:
                row = con.execute("SELECT store_type FROM private_store WHERE id = 1").fetchone()
            finally:
                con.close()
        else:
            row = target.execute(text("SELECT store_type FROM private_store WHERE id = 1")).fetchone()
    except Exception:  # noqa: BLE001 - an unreadable store has no type (law 4)
        return None
    st = row[0] if row else None
    return st if st in ps.STORE_TYPES else None


def migrated(session, file: str) -> bool:
    """The readiness predicate (spec 1.4; record.migrated's pattern): the private_store row names a type, every table
    of that type exists, and private_migrations records `file`. Any exception is False."""
    try:
        st = store_type(session)
        if st is None:
            return False
        ins = inspect(session.get_bind())
        if not all(ins.has_table(t) for t in ps.TABLES_BY_TYPE[st]):
            return False
        return session.execute(text("SELECT COUNT(*) FROM private_migrations WHERE file = :f"),
                               {"f": file}).scalar() == 1
    except Exception:  # noqa: BLE001 - an unreadable marker is not a migration
        return False


# ---------------------------------------------------------------------------
# Init (spec 1.4; critique F6)
# ---------------------------------------------------------------------------

def migrate_files(repo: Path | None = None) -> list:
    """The root migrate_private_*.py files present, sorted: private-init records each as applied (how='init')."""
    repo = REPO if repo is None else Path(repo)
    return sorted(p.name for p in repo.iterdir() if p.is_file() and MIGRATE_RE.fullmatch(p.name))


@contextmanager
def opened(source: str, root: Path | None = None):
    """The engine of a source's store, for every writer but private-init. Spec 4: it "refuses if `<source>/` or a
    migrated `store.db` is absent". "rw", for a caller that only reads too: a crash inside a commit leaves a journal
    that SQLite must roll back before anything is read, which it cannot do "ro"."""
    engine = engine_for(require_store(source, root), "rw")
    try:
        with Session(engine) as session:
            if not all(migrated(session, file) for file in migrate_files()):
                raise Refused(f"the store {source!r} is not migrated: it lacks a table of its type, or does not "
                              "record one of the migrate_private_*.py files (spec 4)")
        yield engine
    finally:
        engine.dispose()


def roll_back(path) -> None:
    """For a caller that then opens the store "ro" (the private backup, the destroy): what opened() says of a crash's
    journal, done first. SQLite's own locks keep it off a commit under way. It raises nothing for a file that is no
    store: the opening that follows says what is wrong with it."""
    try:
        with closing(sqlite3.connect(Path(path).resolve().as_uri() + "?mode=rw", uri=True)) as con:
            con.execute("SELECT 1 FROM sqlite_master LIMIT 1").fetchone()
    except sqlite3.Error:
        pass


def _sha256(p: Path) -> str:
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def _staging_re(source: str) -> re.Pattern:
    return re.compile(rf"^{re.escape(STAGING_PREFIX + source)}-\d+\Z")


def _utc_iso(now: datetime | None) -> str:
    """isoformat, not strftime: "%Y" writes the year 1, which some sites print for no date, without its zeros."""
    at = (now or datetime.now(timezone.utc)).astimezone(timezone.utc)
    return at.replace(tzinfo=None).isoformat(timespec="seconds") + "Z"


def init_store(source: str, store_type_: str, *, root: Path | None = None, repo: Path | None = None,
               now: datetime | None = None, check_owner: bool = True) -> dict:
    """Make <SP_PRIVATE_DIR>/<source>/ (0700) with payloads/ and receipts/ (0700) and store.db (0600) at the current
    schema of its type ONLY (#1114 item 12), its private_store row, and a private_migrations row (how='init') for every
    root migrate_private_*.py present (spec 1.4). Built whole in .init-<source>-<pid>/ and renamed into place under the
    source's lock (critique F6). Refused: a bad name or type, type api (no api source in the pilot, 634 2(l)), an
    existing <source>/ (never a re-init), a held lock. `check_owner=False` is for tests only.

    Returns {"source", "type", "path", "store_sha256", "tables", "triggers", "migrations", "removed_stale"}."""
    check_source(source, store_type_)
    if store_type_ == "api":
        raise Refused("type api: no api source is built or initialised in the pilot (634 item 2(l))")
    root = private_dir(check_owner=check_owner) if root is None else root
    files = migrate_files(repo)
    target = root / source

    def _refuse_existing():
        if os.path.lexists(target):
            raise Refused(f"{target} already exists: a source is initialised once, never again (spec 1.4)")

    _refuse_existing()
    with source_lock(source, root):
        _refuse_existing()                          # again, under the lock
        # A staging folder of this source left by a crashed init is stale: the lock is ours, so no init is running.
        stale = sorted(p for p in root.iterdir()
                       if _staging_re(source).match(p.name) and p.is_dir() and not p.is_symlink())
        for p in stale:
            shutil.rmtree(p)
        staging = root / f"{STAGING_PREFIX}{source}-{os.getpid()}"
        try:
            staging.mkdir(mode=FOLDER_MODE)
            os.chmod(staging, FOLDER_MODE)
            for sub in SOURCE_SUBDIRS:
                (staging / sub).mkdir(mode=FOLDER_MODE)
                os.chmod(staging / sub, FOLDER_MODE)
            db = staging / STORE_FILE
            stamp = _utc_iso(now)
            engine = engine_for(db, "rwc")
            try:
                with engine.begin() as conn:
                    ps.create_tables(conn, store_type_)
                    conn.execute(ps.private_store.insert().values(
                        id=1, source=source, store_type=store_type_, created_at=stamp))
                    for f in files:
                        conn.execute(ps.private_migrations.insert().values(file=f, applied_at=stamp, how="init"))
                with engine.connect() as conn:
                    tables = sorted(r[0] for r in conn.exec_driver_sql(
                        "SELECT name FROM sqlite_master WHERE type = 'table'"))
                    triggers = sorted(r[0] for r in conn.exec_driver_sql(
                        "SELECT name FROM sqlite_master WHERE type = 'trigger'"))
            finally:
                engine.dispose()
            os.chmod(db, STORE_MODE)
            sha = _sha256(db)
            os.rename(staging, target)
        except BaseException:
            shutil.rmtree(staging, ignore_errors=True)
            raise
    return {"source": source, "type": store_type_, "path": str(target), "store_sha256": sha,
            "tables": tables, "triggers": triggers, "migrations": files,
            "removed_stale": [p.name for p in stale]}
