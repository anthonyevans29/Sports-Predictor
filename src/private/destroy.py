"""THE PRIVATE STORE'S DESTROY (lane inferred-layer, PR 1; ARCHITECT 2026-12-03, addendum 634 items 2(i), 2(l) and 5;
docs/specs/inferred-layer.md section 4; 368 item 3(d) and item 5(iii); #1114 items 2 and 13; the PR 1 plan's section 4
as amended by addendum 642 item 3 and the critique's F8, F18 and F21).

`cli.py private-destroy --source <name> --ruling "<addendum N item M>"` calls run(). HOST ONLY (the CLI's fence); the
architect's block alone runs it.

- REFUSALS (exit 2, nothing removed): an empty ruling; a bad name; SP_PRIVATE_DIR or PRIVATE_BACKUP_DIR refused by
  src/private/store.py (unset, relative, overlapping, absent, not 0700); `<source>/` absent or a symlink; its store.db
  absent or not a regular file; its type unreadable (law 4: a type is never guessed); the source's units (below); the
  source's lock held by another process.
- THE UNITS (spec 4). Type inferred: `sp-inferred@<source>.timer` enabled (`systemctl is-enabled`), or the timer or
  `sp-inferred@<source>.service` active (`systemctl is-active`). Type ledger: ANY sp-inferred@ timer enabled (a link
  in timers.target.wants, which is what `systemctl enable` makes for a timer with WantedBy=timers.target) or ANY
  sp-inferred@ timer or service active (`systemctl list-units --all`). The answers are read BY THE WORD systemd prints,
  never by the exit code (critique F8): PR 1 ships no sp-inferred@ unit, and systemctl answers `not-found` (or, on an
  older systemd, "Failed to get unit file state ... No such file or directory") with a non-zero exit for a unit that
  does not exist; that is a definite "not enabled". `is-active` exits non-zero for inactive too. Only a runner that
  cannot run (exit 127), a listing that exits non-zero, or a word not in the lists below refuses (law 4).
- NO GRAPH STEP (634 item 2(i)): no private row reaches the graph in the pilot, so there is no graph file to remove,
  no rebuild lock and no `graph` field. The refusal while sp-availability-graph.service is active (spec 4) STAYS, for
  both types: no ruling removes it (the conservative reading of spec 4), and it costs one read-only is-active call. No `--also` (634 item 2(l): no NBA source is built, so nothing moves from logs/availability/).
- THE ORDER (spec 4): the units are read, then the source's lock is taken NON-BLOCKING and held to the end. Under it:
  the store is checked again, then everything is PRINTED before anything is removed (rows by table and the store's
  sha256; the claims per lineage, #1114 item 2; the payloads, the bench files, the receipts and the score's reports,
  counts and bytes;
  every other entry under <source>/; the private backups, each named). Byte counts are lstat's, so a symlink inside
  a folder counts its own size, never its target's (critique F21). Then `<source>/` and PRIVATE_BACKUP_DIR/<source>/
  (#1114 item 13, option 1) are removed whole, with any file of the source's backup pattern lying loose at the top
  of PRIVATE_BACKUP_DIR. Then THE CHECK, still under the lock: the folder is gone, the backups folder is gone, and no
  file of the source's pattern (the backup, its .sha256, a .partial) is left anywhere under PRIVATE_BACKUP_DIR. A
  failed check exits 2 and writes NO receipt. A passed one appends one receipt:
  {"kind": "private-destroy", "source", "type", "rows", "lineages", "payloads", "bench", "receipts", "reports",
  "backups", "ruling"}. The lock file stays behind (it holds no row and no text).

The systemctl runner and the receipt writer are injected (the CLI passes sp_common.append_receipt); the module's
default runner is the read-only call sp_deploy uses (never a shell; a call that cannot run is exit 127).
"""
from __future__ import annotations

import json
import os
import shutil
import sqlite3
import subprocess
from pathlib import Path

from src.private import store as st

KIND = "private-destroy"
# The bench is PR 2's; its folder name is spec 1's ("<source>/: the store, the payloads, the bench and the receipts").
BENCH = "bench"
PAYLOADS = "payloads"
RECEIPTS = "receipts"
REPORTS = "reports"

# The templated unit PR 2 ships (spec 3); its instance name is the source's name.
UNIT_PREFIX = "sp-inferred@"
# Where `systemctl enable` (and `enable --runtime`) puts a timer whose [Install] says WantedBy=timers.target, as every
# shipped sp timer does. Read for the ledger's "ANY sp-inferred@ timer enabled"; a folder that does not exist holds
# no link. Tests point it at tmp folders.
WANTS_DIRS = ("/etc/systemd/system/timers.target.wants", "/run/systemd/system/timers.target.wants")

# `systemctl is-enabled`'s words (systemctl(1)). These four say the unit will not start by itself; every other word
# it prints (enabled, enabled-runtime, linked, linked-runtime, alias, static, indirect, generated, transient) may
# start it, so it refuses; a word in neither list is unreadable and refuses too (law 4).
NOT_ENABLED_WORDS = ("disabled", "not-found", "masked", "masked-runtime")
ENABLED_WORDS = ("enabled", "enabled-runtime", "linked", "linked-runtime", "alias", "static", "indirect",
                 "generated", "transient")
# An older systemd prints this for a unit file that does not exist, instead of the word not-found.
NO_UNIT_FILE = ("Failed to get unit file state for", "No such file or directory")
# `systemctl is-active`'s words, and the ACTIVE column of list-units. "unknown" is a unit systemd has not loaded.
NOT_ACTIVE_WORDS = ("inactive", "failed", "unknown")
ACTIVE_WORDS = ("active", "activating", "deactivating", "reloading", "refreshing")
LIST_ARGV = ("systemctl", "list-units", "--all", "--no-legend", "--plain", f"{UNIT_PREFIX}*")


class Refused(st.Refused):
    """The destroy refused before removing anything (exit 2)."""


def systemctl_read(argv: list) -> tuple:
    """One read-only systemctl call, output captured, never a shell (sp_deploy._systemctl_read's form; that module
    is not imported here). A call that cannot run is exit 127."""
    try:
        r = subprocess.run(list(argv), capture_output=True, text=True, timeout=60, check=False)
    except (OSError, subprocess.SubprocessError) as e:
        return 127, f"{type(e).__name__}: {e}"
    return r.returncode, (r.stdout or "") + (r.stderr or "")


# ---------------------------------------------------------------------------
# The units (spec 4; critique F8: by the word, never the exit code)
# ---------------------------------------------------------------------------

def _first_line(out: str) -> str:
    return next((ln.strip() for ln in (out or "").splitlines() if ln.strip()), "")


def _call(runner, argv: list) -> str:
    rc, out = runner(list(argv))
    if rc == 127:
        raise Refused(f"`{' '.join(argv)}` could not run ({_first_line(out)[:200]}): the units cannot be read, so "
                      "the destroy refuses (law 4)")
    return out


def unit_enabled(unit: str, runner) -> str:
    """`systemctl is-enabled <unit>`'s word. Refused when the word says the unit may start by itself, or is not a
    word systemd documents (law 4); returned when it says it will not ("not-found" included: PR 1 ships no unit)."""
    out = _call(runner, ["systemctl", "is-enabled", unit])
    line = _first_line(out)
    if all(s in line for s in NO_UNIT_FILE):
        return "not-found"
    word = line.split()[0] if line.split() else ""
    if word in NOT_ENABLED_WORDS:
        return word
    if word in ENABLED_WORDS:
        raise Refused(f"{unit} is {word} (systemctl is-enabled): disable it first (spec 4: the destroy refuses while "
                      "the source's timer is enabled)")
    raise Refused(f"systemctl is-enabled {unit} answered {line[:200]!r}, not a word it documents: the destroy "
                  "refuses (law 4)")


def unit_active(unit: str, runner) -> str:
    """`systemctl is-active <unit>`'s word. Refused when it is running or starting or stopping, or the word is not
    one systemd documents; returned when it is not running ("inactive", "failed", "unknown")."""
    out = _call(runner, ["systemctl", "is-active", unit])
    line = _first_line(out)
    word = line.split()[0] if line.split() else ""
    if word in NOT_ACTIVE_WORDS:
        return word
    if word in ACTIVE_WORDS:
        raise Refused(f"{unit} is {word} (systemctl is-active): it may be writing; stop it first (spec 4)")
    raise Refused(f"systemctl is-active {unit} answered {line[:200]!r}, not a word it documents: the destroy "
                  "refuses (law 4)")


def parse_instances(out: str) -> list:
    """(unit, active word) per row of LIST_ARGV's listing: UNIT LOAD ACTIVE SUB DESCRIPTION, a leading bullet (a
    not-found or failed unit) dropped. An empty listing is zero rows. Refused on a row that is not of that shape,
    names a unit outside sp-inferred@, or carries an ACTIVE word systemd does not document (law 4)."""
    rows = []
    for ln in (out or "").splitlines():
        parts = ln.split()
        if not parts:
            continue
        if parts[0] in ("●", "*", "×"):
            parts = parts[1:]
        if len(parts) < 4 or not parts[0].startswith(UNIT_PREFIX) or not parts[0].endswith((".timer", ".service")):
            raise Refused(f"`{' '.join(LIST_ARGV)}` gave a row that cannot be read: {ln.strip()[:200]!r} (law 4)")
        unit, active = parts[0], parts[2]
        if active not in ACTIVE_WORDS + NOT_ACTIVE_WORDS:
            raise Refused(f"`{' '.join(LIST_ARGV)}` gave {unit} the state {active!r}, not a word it documents (law 4)")
        rows.append((unit, active))
    return rows


def enabled_instances(wants_dirs=None) -> list:
    """Every sp-inferred@*.timer linked in a timers.target.wants folder: enabled. A folder that does not exist links
    nothing; one that cannot be read refuses (law 4)."""
    found = []
    for d in (WANTS_DIRS if wants_dirs is None else wants_dirs):
        try:
            names = os.listdir(d)
        except FileNotFoundError:
            continue
        except OSError as e:
            raise Refused(f"{d} cannot be read ({type(e).__name__}: {e}): which timers are enabled is unknown, so "
                          "the destroy refuses (law 4)") from None
        found += [f"{d}/{n}" for n in sorted(names) if n.startswith(UNIT_PREFIX) and n.endswith(".timer")]
    return found


def check_units(source: str, store_type: str, runner=None, wants_dirs=None) -> list:
    """The units' answers, as printed lines; Refused on any unit that may write (spec 4, as amended above)."""
    runner = systemctl_read if runner is None else runner
    if store_type == "ledger":
        linked = enabled_instances(wants_dirs)
        if linked:
            raise Refused(f"an sp-inferred@ timer is enabled ({', '.join(linked)}): the ledger is destroyed only while "
                          "no domain's timer is enabled (spec 4)")
        rc, out = runner(list(LIST_ARGV))
        if rc != 0:
            raise Refused(f"`{' '.join(LIST_ARGV)}` exit {rc} ({_first_line(out)[:200]}): the units cannot be read, "
                          "so the destroy refuses (law 4)")
        rows = parse_instances(out)
        running = [f"{u} {a}" for u, a in rows if a in ACTIVE_WORDS]
        if running:
            raise Refused(f"sp-inferred@ units are running ({', '.join(running)}): the ledger is destroyed only while "
                          "no domain's timer or service is active (spec 4)")
        return [(f"sp-inferred@ timers enabled: none (timers.target.wants); sp-inferred@ units listed: {len(rows)}, "
                 "none active"), graph_line(runner)]
    timer, service = f"{UNIT_PREFIX}{source}.timer", f"{UNIT_PREFIX}{source}.service"
    enabled = unit_enabled(timer, runner)
    t_active = unit_active(timer, runner)
    s_active = unit_active(service, runner)
    return [f"{timer}: {enabled}, {t_active}; {service}: {s_active}", graph_line(runner)]


GRAPH_UNIT = "sp-availability-graph.service"


def graph_line(runner) -> str:
    """Spec 4: "It also refuses while `sp-availability-graph.service` is active." Kept for both types (no ruling
    removes it); read by the word, as every unit here."""
    return f"{GRAPH_UNIT}: {unit_active(GRAPH_UNIT, runner)}"


# ---------------------------------------------------------------------------
# The inventory, printed before anything is removed
# ---------------------------------------------------------------------------

def _tally(folder: Path) -> dict:
    """{"files", "bytes", "names"} of every entry under `folder` that is not a folder: regular files, links (to
    anything) and the rest. Sizes are lstat's (critique F21); a link to a folder is counted, never entered. A
    folder that does not exist tallies zero."""
    out = {"files": 0, "bytes": 0, "names": []}
    if not folder.is_dir() or folder.is_symlink():
        return out

    def walk(d: Path, rel: str):
        for e in sorted(os.scandir(d), key=lambda e: e.name):
            name = f"{rel}{e.name}"
            if e.is_dir(follow_symlinks=False):
                walk(Path(e.path), name + "/")
            else:
                out["files"] += 1
                out["bytes"] += e.stat(follow_symlinks=False).st_size
                out["names"].append(name)
    walk(folder, "")
    return out


def _entry_tally(p: Path) -> dict:
    """One top-level entry: a real folder is tallied whole; anything else (a file, a link) is one entry, lstat."""
    if p.is_dir() and not p.is_symlink():
        t = _tally(p)
        t["names"] = [f"{p.name}/{n}" for n in t["names"]] or [f"{p.name}/"]
        return t
    return {"files": 1, "bytes": os.lstat(p).st_size, "names": [p.name]}


def is_backup_name(source: str, name: str) -> bool:
    """True for a name of the source's private backup pattern (store.backup_re: the source's exact name, so `foo`
    never matches `foo_bar`'s), its `.sha256` sidecar, or a `.partial*` beside it."""
    rx = st.backup_re(source)
    base = name[:-len(".sha256")] if name.endswith(".sha256") else name.split(".partial", 1)[0]
    return bool(rx.match(base))


def _rows(db: Path, store_type: str) -> tuple:
    """(rows by table, claims per lineage or None) from the store opened read-only. Lineages are the inferred type's
    (#1114 item 2: inferred_assertions GROUP BY lineage); a ledger holds no claim, so None."""
    con = sqlite3.connect(db.resolve().as_uri() + "?mode=ro", uri=True)
    try:
        tables = [r[0] for r in con.execute(
            "SELECT name FROM sqlite_master WHERE type = 'table' AND name NOT LIKE 'sqlite_%' ORDER BY name")]
        rows = {t: con.execute('SELECT COUNT(*) FROM "{}"'.format(t.replace('"', '""'))).fetchone()[0]
                for t in tables}
        lineages = None
        if store_type == "inferred":
            lineages = {lin: n for lin, n in con.execute(
                "SELECT lineage, COUNT(*) FROM inferred_assertions GROUP BY lineage ORDER BY lineage")}
    finally:
        con.close()
    return rows, lineages


def inventory(source: str, store_type: str, folder: Path, broot: Path) -> dict:
    """Everything the destroy will remove, read before it removes anything."""
    db = folder / st.STORE_FILE
    rows, lineages = _rows(db, store_type)
    known = {st.STORE_FILE, PAYLOADS, BENCH, RECEIPTS, REPORTS}
    parts = {}
    for name in (PAYLOADS, BENCH, RECEIPTS, REPORTS):
        p = folder / name
        parts[name] = _tally(p) if p.is_dir() and not p.is_symlink() else {"files": 0, "bytes": 0, "names": []}
    other = {"files": 0, "bytes": 0, "names": []}
    for e in sorted(os.scandir(folder), key=lambda e: e.name):
        p = Path(e.path)
        # a payloads/, bench/, receipts/ or reports/ that is not a real folder is printed with the rest, never skipped
        if e.name in known and (e.name == st.STORE_FILE or (p.is_dir() and not p.is_symlink())):
            continue
        t = _entry_tally(p)
        other["files"] += t["files"]
        other["bytes"] += t["bytes"]
        other["names"] += t["names"]
    bdir = broot / source
    backups = _tally(bdir) if bdir.is_dir() and not bdir.is_symlink() else {"files": 0, "bytes": 0, "names": []}
    backups["names"] = [f"{source}/{n}" for n in backups["names"]]
    loose = [n for n in sorted(os.listdir(broot))
             if is_backup_name(source, n) and not (broot / n).is_dir()]
    for n in loose:                                 # a backup of this source lying loose at the top of the folder
        backups["files"] += 1
        backups["bytes"] += os.lstat(broot / n).st_size
        backups["names"].append(n)
    return {"store_sha256": st._sha256(db), "store_bytes": os.lstat(db).st_size, "rows": rows,
            "lineages": lineages, "payloads": parts[PAYLOADS], "bench": parts[BENCH], "receipts": parts[RECEIPTS],
            "reports": parts[REPORTS], "other": other, "backups": backups, "loose": loose}


def _counts(t: dict) -> dict:
    return {"files": t["files"], "bytes": t["bytes"]}


def _lines(source: str, store_type: str, ruling: str, folder: Path, bdir: Path, inv: dict) -> list:
    out = [f"PRIVATE-DESTROY · {source} · type {store_type} · ruling {ruling!r}",
           f"  {folder / st.STORE_FILE}: {inv['store_bytes']} bytes · sha256 {inv['store_sha256']}",
           "  rows by table: " + ", ".join(f"{t} {n}" for t, n in inv["rows"].items())]
    if inv["lineages"] is None:
        out.append(f"  claims per lineage: n/a (type {store_type} holds no claim)")
    else:
        out.append("  claims per lineage: "
                   + (", ".join(f"{lin} {n}" for lin, n in inv["lineages"].items()) or "none (no claim stored)"))
    t = inv["payloads"]
    out.append(f"  payloads/: {t['files']} files, {t['bytes']} bytes")
    for name in (BENCH, RECEIPTS, REPORTS):
        t = inv[name]
        out.append(f"  {name}/: {t['files']} files, {t['bytes']} bytes" + (": " + ", ".join(t["names"])
                                                                           if t["names"] else ""))
    t = inv["other"]
    out.append(f"  other entries under {source}/: {t['files']}, {t['bytes']} bytes"
               + (": " + ", ".join(t["names"]) if t["names"] else ""))
    t = inv["backups"]
    out.append(f"  private backups ({bdir}): {t['files']} files, {t['bytes']} bytes"
               + (": " + ", ".join(t["names"]) if t["names"] else ""))
    return out


# ---------------------------------------------------------------------------
# Remove and check
# ---------------------------------------------------------------------------

def _remove_tree(p: Path) -> None:
    """Remove a real folder whole (rmtree never follows a link inside it). Absent is nothing to do."""
    if p.is_dir() and not p.is_symlink():
        shutil.rmtree(p)


def leftovers(source: str, folder: Path, bdir: Path, broot: Path) -> list:
    """What the check finds still there (spec 4): the folder, the backups folder, and any entry of the source's
    backup pattern anywhere under PRIVATE_BACKUP_DIR (links are named, never followed). A folder the walk cannot
    read is listed too, as not read: the check claims only what it read (law 4), so it fails rather than pass it."""
    left = [str(p) for p in (folder, bdir) if os.path.lexists(p)]

    def unread(e: OSError) -> None:                # os.walk drops a scandir error silently without this
        left.append(f"{e.filename} (not read: {type(e).__name__}: {e.strerror or e})")

    for d, dirs, files in os.walk(broot, onerror=unread, followlinks=False):
        left += [os.path.join(d, n) for n in sorted(dirs + files) if is_backup_name(source, n)]
    return left


def run(source: str, ruling: str, *, write_receipt, echo=print, runner=None, wants_dirs=None) -> int:
    """The destroy. Exit 0 destroyed and receipted; 2 refused with nothing removed, or the check failed after the
    removal (no receipt); 1 destroyed and checked but the receipt line not written."""
    def refuse(why) -> int:
        echo(f"REFUSED: private-destroy {source!r}: {why}. Nothing was removed.")
        return 2

    ruling = (ruling or "").strip()
    if not ruling:
        return refuse("--ruling is empty: the destroy runs only on a ruling, named as \"addendum N item M\" "
                      "(368 item 5(iii))")
    removing = False
    try:
        st.check_source(source)
        root = st.private_dir()
        broot = st.private_backup_dir()
        folder = st.require_store(source, root).parent
        bdir = st.backup_source_dir(source, broot)
        st.roll_back(folder / st.STORE_FILE)       # what a crash inside a commit left would make its type unreadable
        store_type = st.store_type(folder / st.STORE_FILE)
        if store_type is None:
            raise Refused(f"{folder / st.STORE_FILE} has no readable type (its private_store row): a type is never "
                          "guessed (law 4)")
        unit_lines = check_units(source, store_type, runner, wants_dirs)
        with st.source_lock(source, root):
            st.require_store(source, root)          # again, under the lock: another destroy may have run
            try:
                inv = inventory(source, store_type, folder, broot)
            except (OSError, sqlite3.Error) as e:   # what cannot be printed is never removed
                raise Refused(f"the inventory could not be read ({type(e).__name__}: {e})") from None
            for line in _lines(source, store_type, ruling, folder, bdir, inv) + [f"  units: {u}" for u in unit_lines]:
                echo(line)
            removing = True
            echo(f"REMOVING {folder} and {bdir}"
                 + (f" and {len(inv['loose'])} loose file(s) in {broot}" if inv["loose"] else ""))
            errors = []
            for target in (folder, bdir):
                try:
                    _remove_tree(target)
                except OSError as e:
                    errors.append(f"{target}: {type(e).__name__}: {e}")
            for n in inv["loose"]:
                try:
                    os.unlink(broot / n)
                except FileNotFoundError:
                    pass
                except OSError as e:
                    errors.append(f"{broot / n}: {type(e).__name__}: {e}")
            left = leftovers(source, folder, bdir, broot)
            if errors or left:
                echo(f"PRIVATE-DESTROY CHECK FAILED: {source!r}: "
                     + "; ".join(([f"removal failed: {', '.join(errors)}"] if errors else [])
                                 + ([f"still present: {', '.join(left)}"] if left else []))
                     + ". No receipt was written (spec 4); what was printed above is what was there.")
                return 2
            echo(f"  ✓ check: {folder} gone; {bdir} gone; no {source}_* backup, .sha256 or .partial under {broot}")
            rec = {"kind": KIND, "source": source, "type": store_type, "rows": inv["rows"],
                   "lineages": inv["lineages"], "payloads": _counts(inv["payloads"]), "bench": _counts(inv["bench"]),
                   "receipts": _counts(inv["receipts"]), "reports": _counts(inv["reports"]),
                   "backups": _counts(inv["backups"]), "ruling": ruling}
            try:
                write_receipt(rec)
            except OSError as e:
                echo(f"  ! the receipt line was not written ({type(e).__name__}: {e}); the source above WAS destroyed "
                     "and checked")
                return 1
    except st.Refused as e:                         # Refused, NotConfigured and this module's Refused
        return refuse(e)
    except OSError as e:                            # before the removal, an error is a refusal: exit 1 means destroyed
        if removing:
            raise
        return refuse(f"{type(e).__name__}: {e}")
    echo("PRIVATE-DESTROY-RECEIPT " + json.dumps(rec, sort_keys=True))
    return 0
