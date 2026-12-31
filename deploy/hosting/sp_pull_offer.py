#!/usr/bin/env python3
"""
THE PULL'S OFFER (host only; #1053; ARCHITECT 2026-12-31, addendum 845 items 1 to 3): puts the newest KEEP daily backups
that have their sum, and those sums, into the one folder the backup pull's own login can see, and takes the others out.

    sudo systemctl start sp-pull-offer.service                     # as every connection at the pull's door does
    sudo -u sp python3 deploy/hosting/sp_pull_offer.py --empty     # offer nothing: the undo

- The offer is a second name (a hard link) of the same file, so it takes no disk while the backup folder still holds
  the copy. A name whose copy the prune has removed holds its disk until the next run of this step.
- WHILE A COPY IS OFFERED the login's group may read it: group GROUP, mode 0640. When it leaves the offer it gets fixed
  rights, whatever it had before: the running user's group, 0600 for a copy and 0644 for a sum, as sp_backup makes
  them. So does any file of the backup folder that carries the group and is not offered, which is what a run cut short
  would leave.
- BY WHAT AUTHORITY: the user sp owns the copies, and an owner may give a file to a group its process is in. The unit's
  SupplementaryGroups= line puts that one process in the group; the user sp itself is not a member. Taking the group
  away again needs no authority but the owner's, so the undo runs without the unit.
- ONE RUN AT A TIME: an exclusive lock on the offer folder itself, so that no file of the lock's shows in the offer.
  systemd joins the runs of two connections that arrive together; the lock is for a run by hand beside one.
- A sum goes in before its copy and out after it, so the login never sees a copy without its sum.
- A copy that goes between the list and the change of its rights (the prune, or a hand) is passed over: neither of its
  names is offered, and the step goes on (addendum 859 item 1(c)).
- It offers what the pull takes and nothing else (pull_backup.DAILY; a test holds the two together): no prerefresh
  or closing copy, no part, no link, no file of another owner.
- It exits non-zero on anything it did not expect, and the connection that asked for it is then refused, so an old list
  is never served as a new one. It prints counts, reads no setting, opens no database and writes no receipt.
Standard library only: the unit runs it with the system's own python3.
"""
from __future__ import annotations

import fcntl
import grp
import os
import re
import stat
import sys
from pathlib import Path

SOURCE = Path("/var/backups/sports-predictor")         # pull_backup.REMOTE_DIR
OFFER = Path("/srv/sp-pull/daily")                     # owner sp, group GROUP, 0750; everything above it is root's
GROUP = "sp-pull"
KEEP = 3
DAILY = re.compile(r"^sports_\d{4}-\d{2}-\d{2}(_\d{6})?\.db$")
SUM = ".sha256"


def _plain(p: Path) -> bool:
    """A regular file of the running user's, not a link to one."""
    try:
        st = os.lstat(p)
    except FileNotFoundError:
        return False
    return stat.S_ISREG(st.st_mode) and st.st_uid == os.getuid()


def _same(a: Path, b: Path) -> bool:
    try:
        return os.path.samestat(os.lstat(a), os.lstat(b))
    except FileNotFoundError:
        return False


def _rights(p: Path, gid: int, mode: int) -> None:
    """Group and mode of the file itself, never of what a link points to."""
    fd = os.open(p, os.O_RDONLY | os.O_NOFOLLOW)
    try:
        os.fchown(fd, -1, gid)
        os.fchmod(fd, mode)
    finally:
        os.close(fd)


def _give_back(p: Path) -> None:
    """Fixed rights, not the ones the file had before it was offered."""
    _rights(p, os.getgid(), 0o644 if p.name.endswith(SUM) else 0o600)


def _take_out(p: Path) -> None:
    if _plain(p):
        _give_back(p)
    os.unlink(p)


def newest(source: Path) -> list[str]:
    """The newest KEEP dailies that have their sum beside them. The names sort by day, then by the time of a repeat."""
    names = [n for n in os.listdir(source) if DAILY.fullmatch(n)]
    return sorted(n for n in names if _plain(source / n) and _plain(source / f"{n}{SUM}"))[-KEEP:]


def refresh(source: Path, offer: Path, gid: int | None, empty: bool = False) -> tuple[int, int, int]:
    """Bring the offer folder to the newest dailies, or to nothing. Returns how many copies are offered, how many names
    were taken out, and how many files a run cut short had left with the login's group."""
    dailies = [] if empty else newest(source)
    pairs = [(n, f"{n}{SUM}") for n in dailies]
    right = {x for p in pairs if all(_same(offer / x, source / x) for x in p) for x in p}      # both of them, or neither
    out = 0
    for name in sorted(os.listdir(offer)):                                 # a copy sorts before its sum
        if name in right:
            continue
        _take_out(offer / name)
        out += 1
    offered = 0
    for pair in pairs:
        try:
            for name in reversed(pair):                                    # the sum first
                _rights(source / name, gid, 0o640)
                if not os.path.lexists(offer / name):
                    os.link(source / name, offer / name, follow_symlinks=False)
            offered += 1
        except FileNotFoundError:                                          # it went since the list was made
            for name in pair:
                if os.path.lexists(offer / name):
                    _take_out(offer / name)
                    out += 1
    back = 0
    for name in sorted(os.listdir(source)):                                # what a run cut short left
        p = source / name
        try:
            if not os.path.lexists(offer / name) and _plain(p) and os.lstat(p).st_gid == gid:
                _give_back(p)
                back += 1
        except FileNotFoundError:
            continue
    return offered, out, back


def main(argv: list[str]) -> int:
    if argv not in ([], ["--empty"]):
        raise SystemExit("usage: sp_pull_offer.py [--empty]")
    if os.lstat(OFFER).st_uid != os.getuid():
        raise SystemExit("✗ the offer folder is not this user's: run it through sp-pull-offer.service "
                         "(--empty: as sp)")
    fd = os.open(OFFER, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
    try:
        fcntl.flock(fd, fcntl.LOCK_EX)                                     # goes with the process, however it ends
        try:
            gid = grp.getgrnam(GROUP).gr_gid
        except KeyError:
            gid = None
        if not argv and gid not in os.getgroups():
            raise SystemExit(f"✗ this run is not in the group {GROUP}: run it through sp-pull-offer.service")
        offered, out, back = refresh(SOURCE, OFFER, gid, empty=bool(argv))
    finally:
        os.close(fd)
    print(f"offered {offered} · taken out {out} · put right after a broken run {back}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
