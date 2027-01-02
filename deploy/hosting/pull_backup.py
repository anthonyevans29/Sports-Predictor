#!/usr/bin/env python3
"""LAPTOP side, nightly (H0-14 second layer, ruled 2026-09-27): pull the host's
newest daily .backup over the tailnet into the laptop's own backed-up disk.
$0 and off-provider.

    python deploy/hosting/pull_backup.py [--host sp-vps-1] [--dest ~/sp-backups]

- Lists the host's backup dir over ssh and takes the newest DAILY
  (prerefresh copies are not pulled).
- Fetches the file to <dest>/<name>.partial with sftp, and goes on from where a
  broken copy stopped (THE NIGHT, below).
- Verifies the sha256 against the sidecar, and runs a read-only
  integrity_check on the copy, opened ?mode=ro&immutable=1 (a WAL copy with
  no -shm beside it; addendum 68 item 2, #517).
- Only then renames it into place (mode 0600) and appends a receipt
  (kind "pull") to this machine's receipts log.
- Already pulled with the same sha = a receipted no-op, which writes the sum's file
  beside the copy where that is missing (addendum 857 item 2(c)).
- Refuses a --dest under the checkout's data/ (law 5).
- The laptop copy is never pruned automatically.
Installed as a launchd job by scripts/setup_backup_pull.sh.

THE JOB TELLS (ARCHITECT 2026-11-25, addendum 552 item 3, DEV 3's plan as ruled; the
nine points on #1053 read by addendum 554 item 2):
- ssh and scp carry ConnectTimeout=15, below the 60-second kill, so a night the host
  does not answer ends with ssh's own message, not a silent timeout (3(f)).
- Every receipt names its STAGE (list, sidecar, copy, verify, place, done), the
  redacted last lines of ssh's or scp's message (the host and user replaced), and
  the error as its class, exit code and stage; the exception's text, which carries
  the command with the user and host, is not stored (3(f); 554 item 2(c)).
- Every receipt names the NEWEST VERIFIED COPY in --dest and its age: a daily name
  with its .sha256 beside it, never a partial, found by the names alone (no
  database opened, never re-hashed); the age from the name's own date (00:00Z of
  it, or its _HHMMSS), never from the file's time (3(c); 554 item 2(d)).
- ONE NOTICE when that copy is older than 3 days, one more for each further 3 days
  it stays so (the step: floor(age / 3 days)); no verified copy at all is a step of
  its own, told once in each spell without one; a folder that cannot be read is
  its own state, never "no copy". Told only when the card (NTFY_CARD_TOPIC) or,
  failing it, the operator's topic (NTFY_TOPIC) took it; never the screen alone
  (3(d)). A step no channel took is sent again on the next run. Its text names no
  host (3(f)). Every run that holds the lock tells by age, a good pull of an old
  copy included.
- THE ORDER (#1053 P7: "after the receipt, inside its own try"): the pull's receipt
  is appended first, whole; then the notice is sent in its own try, cut at a
  wall-clock bound (NOTICE_MAX_S), and recorded as a line of its own, kind
  "pull_notice" {copy, step, channel}, which later runs read. A run killed during
  the send has its receipt already.
- THE JOB (#1158, addendum 557 item 2(a)): every pull and pull_notice line carries
  "job", a short hash of the host and the resolved --dest (no host name), and a job
  reads only its own history; a line written before identities is the installed
  job's: the job on the default --dest, whatever its host (a legacy pull line must
  name that host).
- The exit stays 1 on a failed night; a notice never changes it (3(f)).
- The receipt's "from" and the printed line keep the host name: they are the
  laptop's own record of its own run, not a notice (554 item 2(c)).

THE NIGHT (ARCHITECT 2026-12-31, addendum 845 item 2, the plan on #1053 as accepted):
- TWO WAYS. THE DOOR: the pull's own user on the host, sftp alone, first, and only if
  the switch file (SWITCH, ssh settings the operator's block writes) is there. THE
  PRESENT WAY: the login used until now, whenever the door failed for a reason that
  is a fault of the way in. A full disk, a wrong sum on a copy fetched whole and a bad
  integrity read are none, and end the run on either way. "# fallback: off" in the
  switch file ends that.
- A run holds to the daily its first list chose, on both ways, and both ways share
  one part (845 item 2(c)(ii)).
- TRIES. The door: four, the list, the sum and the copy counted together, with waits
  of 1, 5 and 15 minutes; a refused login is not tried again. The present way: one,
  and more by the same waits only when its line breaks during the copy.
- Where sftp fails on the present way for a reason that is not the line, or brings
  nothing at all from a host that answers, the run makes the call it made until now,
  scp, once (845 item 2(c)(i)). With bytes of the copy already here the line is given
  its tries first, and where the login answers scp is called at the last of them: a
  transport can die like a line (857 item 2(a)). The last is the fourth, or the one
  after which the night has no time for the next. What scp brought before its line
  broke, sftp goes on from.
- The run's last line names a door that failed, and sftp where scp was called for,
  with what scp did (857 item 2(b)): neither hides behind the way that worked.
- THE SUM JUDGES. A continued copy with a wrong sum is thrown away and fetched once
  from nothing.
- LIMITS. With sftp a dead line is noticed after about 75 seconds of silence, and a
  transfer that brings no byte for IDLE_S is cut. The present call keeps its own limit
  of 30 minutes alone. The whole night ends NIGHT_S after its start by the wall clock.
- THE LOCK: a second run on the same folder touches nothing, writes a receipt whose
  stage is "lock", and leaves with exit 1. The lock is the system's own: it goes
  when the run ends, however it ends. A run that holds it first removes what a
  killed run left.
- The receipt adds: "way", "tries", "fetch_s", "fetched_bytes", "continued_at" (the
  byte each continued transfer began at), "door" (what the door said when it
  failed) and "sftp" (what sftp said when scp was called for), both scrubbed as the
  rest; "scp", what the one call did ("brought" the copy, or "broke");
  "refetched" when a continued copy was thrown away; "not_removed", the parts that
  would not go.
"""
from __future__ import annotations

import argparse
import fcntl
import json
import os
import re
import shutil
import signal
import subprocess
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import sp_common as c  # noqa: E402

REMOTE_DIR = "/var/backups/sports-predictor"
DAILY = re.compile(r"^sports_\d{4}-\d{2}-\d{2}(_\d{6})?\.db$")
# 552 item 3(f): ssh's connect timeout below the 60-second kill (pull_exports.py's precedent)
SSH_OPTS = ["-o", "BatchMode=yes", "-o", "ConnectTimeout=15"]
SSH_KILL_S, SCP_KILL_S = 60, 1800      # as they were: ssh's two calls and scp's one are the present calls
# a transfer's own: ssh asks the other side after 15 s of silence and gives up at the fifth unanswered turn, 75 s
ALIVE_OPTS = ["-o", "ServerAliveInterval=15", "-o", "ServerAliveCountMax=4"]
NIGHT_S = 7200                         # the whole night, both ways together, by the wall clock (845 item 1; 839 6(f))
IDLE_S = 180                           # a transfer that brings no byte for this long is cut (a held sign-in, a stall)
WAITS_S = (60, 300, 900)               # between the tries of one way: one more try than waits
POLL_S = 5                             # how often a wait and a transfer read the clock and the part's size
DOOR_USER = "sp-pull"
DOOR_DIR = Path.home() / ".ssh" / "sp-pull"
SWITCH = DOOR_DIR / "config"           # ssh settings (the port, the key, the pinned host key); it names no address
# the job's own, whatever the switch file says: a changed host key is refused, and this key alone is offered
DOOR_OPTS = ["-o", "StrictHostKeyChecking=yes", "-o", "UpdateHostKeys=no", "-o", "IdentitiesOnly=yes",
             "-o", "PreferredAuthentications=publickey"]
LOCK_NAME = ".pull.lock"
OVER = "the night's time is over"
TAIL_LINES, TAIL_CHARS = 2, 300
SCRUB_CHARS = 2000                     # the most of ssh's message the scrub reads (a bound before any pattern runs)
STEP_DAYS = 3                          # 552 item 3(c): one notice past 3 days, one more each further 3 days
NO_COPY = "none"                       # the step of a folder holding no verified copy at all
UNREAD = "unread"                      # the state of a folder that could not be read: never told as NO_COPY
NOTICE_TITLE = "Backup pull"
NOTICE_KIND = "pull_notice"
DEFAULT_HOST, DEFAULT_USER = "sp-vps-1", "sp"
DEFAULT_DEST = Path.home() / "sp-backups"
NOTICE_MAX_S = 45                      # the card's 20 s and the operator topic's 20 s, and a margin
_NAME_TIME = re.compile(r"^sports_(\d{4})-(\d{2})-(\d{2})(?:_(\d{2})(\d{2})(\d{2}))?\.db$")


class PullError(RuntimeError):
    """A failure this script names itself: its text is its own and carries no host, user or command. `ends`: no fault of
    the way in, so the other way would not cure it. `wrong_sum`: the copy's sha256 is not the sidecar's."""

    def __init__(self, text: str, ends: bool = False, wrong_sum: bool = False, stderr=None):
        super().__init__(text)
        self.ends, self.wrong_sum, self.stderr = ends, wrong_sum, stderr


class StepFailed(Exception):
    """ssh, sftp or scp answered with a non-zero exit: the code and its own message (stderr) are kept."""

    def __init__(self, returncode: int, stderr):
        super().__init__(f"exit {returncode}")
        self.returncode, self.stderr = returncode, stderr


def newest_daily(names: list[str]) -> str | None:
    """Lexical max over daily names: a same-day re-run's _HHMMSS suffix sorts
    after the plain name ('_' > '.'), so it is correctly the newer one."""
    daily = sorted(n.strip() for n in names if DAILY.match(n.strip()))
    return daily[-1] if daily else None


def verify_and_place(partial: Path, sidecar: Path, final: Path, rec: dict | None = None) -> dict:
    """`rec`, when given, has its stage moved to "place" once the copy is verified (552 item 3(f))."""
    want = sidecar.read_text().split()[0]
    got = c.sha256_file(partial)
    if got != want:
        raise PullError(f"sha256 mismatch: sidecar {want[:12]} vs pulled {got[:12]}", ends=True, wrong_sum=True)
    integ = c.copy_integrity(partial)     # the pulled COPY, immutable (addendum 68 item 2, #517); never the live DB
    if integ != "ok":
        raise PullError(f"integrity_check: {integ}", ends=True)
    if rec is not None:
        rec["stage"] = "place"
    os.chmod(partial, 0o600)
    partial.rename(final)
    sidecar.rename(final.with_name(final.name + ".sha256"))
    return {"sha256": got, "integrity": integ, "bytes": final.stat().st_size}


def copy_time(name: str) -> datetime | None:
    """The time a daily name stands for, UTC (the host names its dailies by the UTC date, sp_backup.py): 00:00Z of its
    date, or its _HHMMSS. None for a name that is not a daily or not a real date. 00:00Z makes a plain name's age the
    larger reading, so a notice comes sooner, never later (#1053 P6)."""
    m = _NAME_TIME.match(name)
    if not m:
        return None
    try:
        return datetime(*(int(g) for g in m.groups() if g is not None), tzinfo=timezone.utc)
    except ValueError:
        return None


def newest_verified(dest: Path) -> str | None:
    """552 item 3(c): "a daily name with its sha256 beside it, never a partial". By the names alone: no database is
    opened and nothing is hashed again (the sidecar is put in place only after the copy's sha256 and integrity check
    passed, verify_and_place, #1053 P5; or beside a copy found here without one, by its sha256 alone, 857 item 2(c)).
    A name whose date does not read is passed over. A folder that cannot be read raises (OSError): it is not a folder
    holding no copy."""
    if not dest.exists():
        return None
    names = [p.name for p in dest.iterdir()]
    have = set(names)
    ok = [n for n in names if DAILY.match(n) and f"{n}.sha256" in have and copy_time(n) is not None
          and (dest / n).is_file() and (dest / f"{n}.sha256").is_file()]
    return max(ok) if ok else None


def copy_age(dest: Path, now: datetime) -> dict | None:
    """The newest verified copy's name and age (#1053 P5-P6), or None when the folder holds none."""
    name = newest_verified(dest)
    if name is None:
        return None
    hours = (now - copy_time(name)).total_seconds() / 3600
    return {"name": name, "age_hours": round(hours, 1), "age_days": round(hours / 24, 2)}


def notice_step(newest: dict | None, now: datetime) -> int | str | None:
    """The notice step (#1053 P7): None while the newest verified copy is 3 days old or less; else floor(age / 3
    days), 1 from past 3 days, read from the exact age (the receipt's is rounded); NO_COPY when there is no verified
    copy at all."""
    if newest is None:
        return NO_COPY
    days = (now - copy_time(newest["name"])).total_seconds() / 86400
    return int(days // STEP_DAYS) if days > STEP_DAYS else None


def _scrub(text: str, host: str, user: str) -> str:
    """A message for the receipt: redacted (c.redact: the secrets), then the host and the user replaced (552 item
    3(f); #1053 P4), any IP address with them; the class name only if redact itself cannot run."""
    try:
        text = c.redact(text)
    except Exception as e:  # noqa: BLE001 - a .env that does not decode (laptop_routine._redacted's rule)
        return f"(the message could not be redacted: {type(e).__name__})"
    text = text[:SCRUB_CHARS]
    if host:
        # the name as given, in any case, and with any dotted suffix ssh may print after it (its FQDN)
        text = re.sub(rf"(?<![\w.-]){re.escape(host)}(?:\.[\w-]+)*(?![\w-])", "<host>", text, flags=re.I)
    for name in dict.fromkeys(u for u in (user, DOOR_USER) if u):
        text = re.sub(rf"(?<![\w.-]){re.escape(name)}(?=@)", "<user>", text, flags=re.I)
    # the key's folder, then this machine's home folder, which holds a person's name; a web address (the sign-in
    # check's); a key's fingerprint (845 item 2(b): the masking learns what the door's words can hold)
    for path, word in ((str(DOOR_DIR), "<key folder>"), (str(Path.home()), "~")):
        if len(path) > 1:
            text = text.replace(path, word)
    # another name of the host: ssh prints the one its own settings give it, and a tailnet's names end in .ts.net
    text = re.sub(r"\b(connect to host |resolve hostname )(?!<)[\w.-]*\w", r"\1<host>", text, flags=re.I)
    text = re.sub(r"(?<=<user>@)[\w.-]*\w(?=:)", "<host>", text)
    text = re.sub(r"(?<![\w.-])[\w-]+(?:\.[\w-]+)*\.ts\.net\b", "<host>", text, flags=re.I)
    text = re.sub(r"https?://\S+", "<url>", text, flags=re.I)
    text = re.sub(r"\bSHA256:[A-Za-z0-9+/=]{20,}", "SHA256:<key>", text)
    # any IP address (#1158): one linear pass over each maximal run of hex digits, colons and dots, then classified.
    # An IPv6 form (holding "::" or at least five colons, a mixed form's dotted tail and a port with it) is replaced
    # whole; otherwise any dotted quad inside the run is (an IPv4 address, after a word or a colon too). A clock's
    # "12:34:56" or "12:34:56.789" is neither; a sentence's last "." stays.
    text = re.sub(r"(?<![0-9A-Fa-f:.])[0-9A-Fa-f:.]{2,}", _addr, text)
    # the door's port, after the word or after a masked name; ssh's ordinary 22 says nothing and stays
    text = re.sub(r"\b(port[ =])(?!22\b)\d{1,5}\b", r"\1<port>", text, flags=re.I)
    return re.sub(r"(?<=[>\]]):(?!22\b)\d{1,5}\b", ":<port>", text)


_QUAD = re.compile(r"(?<!\d)\d{1,3}(?:\.\d{1,3}){3}(?!\d)")


def _glued(ch: str) -> bool:
    return ch.isalnum() or ch == "_"


def _addr(m) -> str:
    """One run of hex digits, colons and dots, classified (#1158). Where the run touches a word, the hex letters glued
    to that word are the word's ("std::string", "2001:db8::1.Connection"), not the address's; a run that is then only
    colons, or ends in a colon against a word ("Bad::Thing"), is not an address."""
    s, a, b = m.string, m.start(), m.end()
    t, lead, trail = m.group(0), "", ""
    # only LETTERS are given back to a glued word: a digit glued to a word stays the address's ("::ffff:1.2.3.4x",
    # "x2001:db8::1": Codex on #1159), so a glued run errs on the scrubbed side
    if a > 0 and _glued(s[a - 1]):
        k = re.match(r"[A-Fa-f]*", t).end()
        if k < len(t) and t[k] == ":":               # a word's letters, then the run's own colon ("std::")
            lead, t = t[:k], t[k:]
    right = b < len(s) and _glued(s[b])
    if right:
        g = re.search(r"\.([A-Fa-f]+)$", t)         # a dot, then a word's letters ("::1.Connection")
        if g:
            t, trail = t[:g.start(1)], g.group(1)
    dots = ""
    while t.endswith("."):
        t, dots = t[:-1], "." + dots
    six = ("::" in t or t.count(":") >= 5) and re.search(r"[0-9A-Fa-f]", t) is not None \
        and not (right and not trail and t.endswith(":"))
    # not an IPv6 form: any dotted quad in the whole run goes, glued to a word or not ("x10.0.0.1y")
    return lead + "<addr>" + dots + trail if six else _QUAD.sub("<addr>", m.group(0))


def _tail(stderr, host: str, user: str) -> str | None:
    """The last TAIL_LINES lines of ssh's, sftp's or scp's message, scrubbed, at most TAIL_CHARS."""
    if stderr is None:
        return None
    if isinstance(stderr, bytes):
        stderr = stderr.decode("utf-8", "replace")
    lines = [ln.rstrip()[:SCRUB_CHARS] for ln in str(stderr)[-4 * SCRUB_CHARS:].splitlines() if ln.strip()]
    return _scrub("\n".join(lines[-TAIL_LINES:]), host, user)[:TAIL_CHARS] if lines else None


def _run(cmd: list[str], kill_s: int):
    """One ssh or scp: its return code read here (no check=True), its message kept for the receipt."""
    r = subprocess.run(cmd, capture_output=True, text=True, timeout=kill_s)
    if r.returncode != 0:
        raise StepFailed(r.returncode, r.stderr)
    return r


def _ssh(remote: str, command: str):
    return _run(["ssh", *SSH_OPTS, remote, command], SSH_KILL_S)


def _clock() -> float:
    """The wall clock: it goes on while the machine sleeps, as the monotonic one of a Mac does not."""
    return time.time()


def _sleep(s: float) -> None:
    time.sleep(s)


def _size(p: Path | None) -> int:
    try:
        return p.stat().st_size if p is not None else 0
    except FileNotFoundError:
        return 0


def _end(p) -> str:
    """End a transfer with everything it started (sftp's ssh is a process of its own, and one left waiting at a
    sign-in would hold the message pipe open). Returns what it had said."""
    try:
        os.killpg(p.pid, signal.SIGKILL)
    except (ProcessLookupError, PermissionError):      # gone already; a Mac answers so for a group that has ended
        p.kill()
    try:
        return p.communicate(timeout=POLL_S)[1] or ""
    except (subprocess.TimeoutExpired, ValueError):
        return ""


def _sftp(opts: list[str], remote: str, batch: str, cwd: Path, until: float, limit_s: float | None = None,
          part: Path | None = None) -> str:
    """One sftp run of `batch`, in a process group of its own, files private from their first byte (umask 077).
    Returns its output. Raises StepFailed on a non-zero exit; TimeoutExpired when `limit_s` is over, or when `part`
    has not grown for IDLE_S; PullError at the night's end. The clock and the part are read every POLL_S."""
    # no "-q": sftp hands it to ssh, which then keeps its own words back ("Connection closed" is all that is left)
    cmd = ["sftp", *opts, *SSH_OPTS, *ALIVE_OPTS, "-b", "-", remote]
    try:
        p = subprocess.Popen(cmd, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
                             errors="replace", cwd=cwd, umask=0o077, start_new_session=True)
    except OSError as e:                               # the program is not here: the way's fault, not the disk's
        raise StepFailed(127, f"sftp did not start: {type(e).__name__}") from None
    start = moved = _clock()
    size, send = _size(part), batch
    try:
        while True:
            try:
                out, err = p.communicate(send, timeout=POLL_S)
                break
            except subprocess.TimeoutExpired:
                send = None                            # communicate goes on; its input is given once
            now = _clock()
            if part is not None and _size(part) != size:
                size, moved = _size(part), now
            if now >= until:
                raise PullError(OVER, ends=True)
            if (limit_s is not None and now - start >= limit_s) or (part is not None and now - moved >= IDLE_S):
                raise subprocess.TimeoutExpired("sftp", limit_s or IDLE_S)
    except BaseException as e:
        said = _end(p)                                 # its ssh too, also where sftp itself has gone before it
        if isinstance(e, (PullError, subprocess.TimeoutExpired)):
            e.stderr = said
        raise
    if p.returncode != 0:
        raise StepFailed(p.returncode, err)
    return out


def _words(e: BaseException) -> str:
    said = getattr(e, "stderr", None)
    return said.decode("utf-8", "replace") if isinstance(said, bytes) else said or ""


_BROKE = re.compile(r"lost connection|connection closed|closed by remote host|connection reset", re.I)


def _is_line(e: BaseException) -> bool:
    """The line or the login: ssh's own exit (255) unless it says that the host serves no sftp, a program ended by a
    signal, or one cut for its silence. sftp and scp answer a plain kill with 1 and no word, and scp a line that broke
    with 1 and "lost connection"; their own failures name another cause."""
    if not isinstance(e, StepFailed):
        return isinstance(e, subprocess.TimeoutExpired)
    said = _words(e)
    return e.returncode < 0 or e.returncode == 255 and "subsystem request failed" not in said \
        or e.returncode == 1 and (said.strip() in ("", "Interrupt") or _BROKE.search(said) is not None)


_REFUSED = re.compile(r"Permission denied \(|Host key verification failed|REMOTE HOST IDENTIFICATION HAS CHANGED|"
                      r"Too many authentication failures|Bad configuration option|Bad owner or permissions|"
                      r"Can't open user config file", re.I)


def _is_refused(e: BaseException) -> bool:
    """A login, a host key or a setting that was refused: no wait cures it."""
    return isinstance(e, StepFailed) and e.returncode == 255 and _REFUSED.search(_words(e)) is not None


class Night:
    """What one run knows and holds: the daily its first list chose, that daily's sum and size, the one part both ways
    write to, and the time it must end by."""

    def __init__(self, dest: Path, until: float, rec: dict, user: str):
        self.dest, self.until, self.rec, self.user = dest, until, rec, user
        self.name = self.sidecar_text = self.want = self.size = None
        self.looked = self.refetched = False
        self.in_one = False                            # the part came from nothing in one transfer that ended well
        rec.update(tries={}, fetch_s=0.0, fetched_bytes=0, continued_at=[])

    @property
    def part(self) -> Path:
        return self.dest / f"{self.name}.partial"

    def sum_read(self, text: str, size: int | None) -> None:
        words = text.split()
        if not words:
            raise PullError("the host's sidecar is empty")
        if not re.fullmatch(r"[0-9a-f]{64}", words[0]):
            raise PullError("the host's sidecar holds no sha256")
        self.sidecar_text, self.want, self.size = f"{words[0]}  {self.name}\n", words[0], size

    def last_try(self, way) -> bool:
        """No try of this way follows the one at hand: it is the fourth, or the night would be over before the next."""
        tried = self.rec["tries"][way.key]
        return tried > len(WAITS_S) or _clock() + WAITS_S[tried - 1] >= self.until

    def drop(self) -> None:
        self.part.unlink(missing_ok=True)
        self.in_one = False

    def make_ready(self) -> int:
        """The part, private from its first byte, and room for the rest of it. Returns the bytes it holds."""
        if self.size is not None and _size(self.part) > self.size:
            self.drop()                                # longer than the copy: it cannot be a part of it
        os.close(os.open(self.part, os.O_WRONLY | os.O_CREAT | os.O_NOFOLLOW, 0o600))
        have = _size(self.part)
        if self.size is not None:
            need, free = self.size - have, shutil.disk_usage(self.dest).free
            if free < need:
                raise PullError(f"the disk has {free / 1e6:,.0f} MB free and the copy needs {need / 1e6:,.0f} MB",
                                ends=True)
        return have

    def transfer(self, call) -> None:
        """One transfer into the part, timed and counted, also when it fails."""
        have, start, self.in_one = _size(self.part), _clock(), False
        try:
            call()
            self.in_one = have == 0
        finally:
            self.rec["fetch_s"] = round(self.rec["fetch_s"] + max(0.0, _clock() - start), 1)
            self.rec["fetched_bytes"] += max(0, _size(self.part) - have)

    def go_on(self, opts: list[str], remote: str, folder: str) -> None:
        """sftp's reget: the copy from the byte where the part ends."""
        have, whole = self.make_ready(), f"{self.size / 1e6:,.1f} MB" if self.size is not None else "a size not read"
        if have and have == self.size:
            return                                     # every byte is here already: the sum judges
        if have:
            self.rec["continued_at"].append(have)
        doing = f"going on from {have / 1e6:,.1f} MB of {whole}" if have else f"fetching {whole}"
        print(f"  · {self.name}: {doing}", flush=True)
        batch = f"reget {folder}{self.name} {self.part.name}\n"
        try:
            self.transfer(lambda: _sftp(opts, remote, batch, self.dest, self.until, part=self.part))
        except (StepFailed, subprocess.TimeoutExpired, PullError) as e:
            if self.size is not None and _size(self.part) == self.size:
                return                                 # it ended badly after the last byte: the sum judges
            if "No space left" in _words(e):
                raise PullError("this machine's disk is full", ends=True) from None
            raise


class Door:
    """The pull's own user on the host: sftp alone, held in the folder that offers the newest dailies."""
    key, word, scp = "door", "the door", False         # no call but sftp's

    def __init__(self, host: str):
        self.remote, self.opts = f"{DOOR_USER}@{host}", ["-F", str(SWITCH), *DOOR_OPTS]
        self.sizes: dict[str, int] = {}

    def choose(self, n: Night) -> str:
        out = _sftp(self.opts, self.remote, "ls -ln\n", n.dest, n.until, limit_s=SSH_KILL_S)
        found = (re.match(r"^-\S+\s+\S+\s+\S+\s+\S+\s+(\d+)\s.*\s(\S+)$", ln.rstrip()) for ln in out.splitlines())
        self.sizes = {m.group(2): int(m.group(1)) for m in found if m}
        name = newest_daily([x for x in self.sizes if f"{x}.sha256" in self.sizes])
        if name is None:
            raise PullError("the door offers no daily backup")
        return name

    def read_sum(self, n: Night) -> None:
        got = n.dest / f"{n.name}.sha256.partial"
        got.unlink(missing_ok=True)
        _sftp(self.opts, self.remote, f"get {n.name}.sha256 {got.name}\n", n.dest, n.until, limit_s=SSH_KILL_S)
        if not got.is_file():
            raise PullError("the door brought no sum file")
        n.sum_read(got.read_text(errors="replace"), self.sizes.get(n.name))

    def copy(self, n: Night) -> None:
        n.go_on(self.opts, self.remote, "")

    def again(self, e: BaseException, stage: str) -> bool:
        return _is_line(e) and not _is_refused(e)


class Present:
    """The login used until now."""
    key, word = "present", "the present way"

    def __init__(self, host: str, user: str):
        self.remote, self.scp, self.answered = f"{user}@{host}", False, False
        self.got, self.begun = 0, False                # the bytes sftp brought here; a try left bytes to go on from

    def ask(self, command: str) -> str:
        out = _ssh(self.remote, command).stdout
        self.answered = True
        return out

    def choose(self, n: Night) -> str:
        name = newest_daily(self.ask(f"ls -1 {REMOTE_DIR}").splitlines())
        if name is None:
            raise PullError("no daily backup on the host")
        return name

    def read_sum(self, n: Night) -> None:
        """The sidecar, as until now, and the copy's size before it (its own failure is not the sum's: the exit is
        cat's)."""
        lines = self.ask(f"stat -c %s {REMOTE_DIR}/{n.name}; cat {REMOTE_DIR}/{n.name}.sha256").splitlines()
        size = int(lines[0]) if lines and re.fullmatch(r"\d{1,15}", lines[0]) else None
        n.sum_read("\n".join(lines if size is None else lines[1:]), size)

    def copy(self, n: Night) -> None:
        before = n.rec["fetched_bytes"]
        self.begun = _size(n.part) > 0
        if not self.answered:                          # the door gave the name and the sum: a login held at its
            self.ask("true")                           # sign-in check costs a minute here, not a transfer's limits
        try:
            n.go_on([], self.remote, f"{REMOTE_DIR}/")
        except (StepFailed, subprocess.TimeoutExpired) as e:
            self.got += n.rec["fetched_bytes"] - before
            self.begun = _size(n.part) > 0
            if self.scp or _is_line(e) and (self.got or self.begun) and not n.last_try(self):
                raise                                  # scp had its one call; or the line broke, and a try follows
            n.rec["sftp"] = _said(e, n)
            self.by_scp(n)

    def by_scp(self, n: Night) -> None:
        """845 item 2(c)(i): "the run falls back once to the present call, so that no night and no sitting is worse
        than today's". The call as it was, from nothing, inside what is left of the night; at the last try also where
        every try ended like a broken line (857 item 2(a))."""
        left = n.until - _clock()
        if left <= 0:
            raise PullError(OVER, ends=True)
        self.scp = True
        n.drop()
        n.make_ready()
        print("  · sftp did not bring the copy on the present way: scp, once, as until now", flush=True)
        n.rec["scp"] = "broke"                         # until it has ended well
        cmd = ["scp", "-q", *SSH_OPTS, f"{self.remote}:{REMOTE_DIR}/{n.name}", str(n.part)]
        try:
            n.transfer(lambda: _run(cmd, min(SCP_KILL_S, left)))
            n.rec["scp"] = "brought"
        finally:
            self.begun = _size(n.part) > 0             # what it brought before it broke, sftp can go on from

    def again(self, e: BaseException, stage: str) -> bool:
        return stage == "copy" and (self.got > 0 or self.begun) and _is_line(e)


def _said(e: BaseException, n: Night) -> dict:
    """What a way or a transport said when it failed, for the receipt: 552 item 3(f)'s form (the stage, the class, the
    exit code, the last words scrubbed)."""
    out = {"stage": n.rec["stage"], "error_class": type(e).__name__}
    if getattr(e, "returncode", None) is not None:
        out["exit"] = e.returncode
    if isinstance(e, PullError):
        out["reason"] = str(e)[:TAIL_CHARS]
    words = _tail(getattr(e, "stderr", None), n.rec["from"], n.user)
    if words:
        out["words"] = words
    return out


def _wait(s: float, until: float) -> bool:
    """Wait `s` seconds by the wall clock. False, and no wait, when the night would be over by then."""
    end = _clock() + s
    if end >= until:
        return False
    while (left := end - _clock()) > 0:
        _sleep(min(POLL_S, left))
    return True


def _steps(way, n: Night) -> None:
    """One try of what is still to do: the list and the sum if they are not known yet, the copy, the checks."""
    rec = n.rec
    if n.name is None:
        rec["stage"] = "list"
        n.name = way.choose(n)
        rec["file"] = n.name
    if n.want is None:
        rec["stage"] = "sidecar"
        way.read_sum(n)
    final, sidecar = n.dest / n.name, n.dest / f"{n.name}.sha256.partial"
    if not n.looked:
        rec["stage"] = "verify"                      # hashing a copy already here is a verify (Codex on #1154)
        if final.exists() and c.sha256_file(final) == n.want:
            beside = final.with_name(final.name + ".sha256")
            if not beside.exists():                  # a run killed between its last two renames left it so
                rec.update(stage="place", sha256=n.want)
                sidecar.write_text(n.sidecar_text)
                sidecar.rename(beside)
                print(f"  · {n.name}: here and right, and its sum's file was missing: written", flush=True)
            rec.update(exit=0, sha256=n.want, note="already present", stage="done")
            return
        n.looked = True
    fetch = way.copy
    while True:
        rec["stage"] = "copy"
        fetch(n)
        rec["stage"] = "verify"
        sidecar.write_text(n.sidecar_text)           # from the text already read: no new connection after a long copy
        try:
            rec.update(verify_and_place(n.part, sidecar, final, rec), exit=0, stage="done")
            return
        except PullError as e:
            if not e.wrong_sum:
                raise
            have = _size(n.part)
            if (n.size is None or have < n.size) and not way.scp:
                # sftp left with 0 and, by what is known, not with the whole copy: the transport's fault, not the sum's
                short = PullError(f"the copy came short: {have:,} of {n.size:,} bytes" if n.size is not None else
                                  f"the copy's sum is wrong and its size was not read: {have:,} bytes")
                if way.key == "door":
                    raise short from None              # the present way goes on from it
                rec["sftp"] = _said(short, n)
                fetch = way.by_scp
            elif not n.in_one and not n.refetched:
                n.refetched = rec["refetched"] = True
                print("  · the continued copy has a wrong sum: thrown away, fetched once from nothing", flush=True)
                n.drop()
            else:
                raise


def _by(way, n: Night) -> None:
    """One way, with its tries."""
    rec, tried = n.rec, 0
    rec["way"] = way.key
    while True:
        tried += 1
        rec["tries"][way.key] = tried
        try:
            return _steps(way, n)
        except (StepFailed, subprocess.TimeoutExpired) as e:
            if tried > len(WAITS_S) or not way.again(e, rec["stage"]):
                raise
            wait = WAITS_S[tried - 1]
            print(f"  · {way.word}, {rec['stage']}: the line broke ({_how(e)}); try {tried + 1} of "
                  f"{len(WAITS_S) + 1} in {wait} s", flush=True)
            if not _wait(wait, n.until):
                print("  · the night has no time left for that try", flush=True)
                raise                                  # the present way, if it is still to come, gets what is left


def _how(e: BaseException) -> str:
    code = getattr(e, "returncode", None)
    return f"exit {code}" if code is not None else "no answer in time" if isinstance(e, subprocess.TimeoutExpired) \
        else type(e).__name__


def _ways(a) -> list:
    """The door first where the switch file is, then the present way unless that file ends it."""
    try:
        switch = SWITCH.read_text(errors="replace")
    except (FileNotFoundError, NotADirectoryError):
        return [Present(a.host, a.user)]
    except OSError:                                  # there, but not readable: the door says so when ssh reads it
        switch = ""
    ended = re.search(r"^\s*#\s*fallback:\s*off\s*$", switch, re.I | re.M)
    return [Door(a.host)] + ([] if ended else [Present(a.host, a.user)])


def _fetch(ways: list, n: Night) -> None:
    """The order of a night: each way in turn; only a fault of the way in leads to the next one."""
    for i, way in enumerate(ways):
        try:
            return _by(way, n)
        except (StepFailed, subprocess.TimeoutExpired, PullError) as e:
            if i == len(ways) - 1 or getattr(e, "ends", False):
                raise
            n.rec[way.key] = _said(e, n)
            print(f"  · {way.word} failed at {n.rec['stage']} ({_how(e)}): going on by {ways[i + 1].word}", flush=True)


def _sweep(dest: Path) -> int:
    """Remove the parts in the folder. Returns how many would not go (a folder under such a name, a locked file): one of
    them never costs a night, nor its receipt."""
    left = 0
    for p in dest.glob("*.partial*"):
        try:
            p.unlink(missing_ok=True)
        except OSError:
            left += 1
    return left


def _lock(dest: Path) -> int:
    """The folder's lock, the system's own (flock): it goes with the process, however that ends. Held by another run:
    PullError, which names since when."""
    fd = os.open(dest / LOCK_NAME, os.O_RDWR | os.O_CREAT | os.O_NOFOLLOW, 0o600)
    try:
        fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except BlockingIOError:
        since = os.pread(fd, 20, 0).decode("ascii", "replace")
        os.close(fd)
        since = f", since {since}" if re.fullmatch(r"[0-9T:-]{19}Z", since) else ""
        raise PullError(f"another pull into this folder is running{since}", ends=True) from None
    try:
        os.ftruncate(fd, 0)
        os.pwrite(fd, time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(_clock())).encode("ascii"), 0)
    except OSError:                                    # a full disk: the lock is held all the same, and the sweep after
        pass                                           # it makes the room
    return fd


def _state(r: dict) -> str:
    """A pull receipt's state for the no-copy spells: UNREAD, NO_COPY, or "copy"."""
    return UNREAD if r.get("newest_copy_error") else "copy" if r.get("newest_copy") else NO_COPY


def job_id(host: str, dest: Path) -> str:
    """The pull job's identity (#1158): a short hash of the host and the resolved --dest, so a line can say which job
    it is without naming the host."""
    import hashlib
    key = f"{host.strip().lower()}\n{Path(dest).expanduser().resolve()}"
    return hashlib.sha256(key.encode("utf-8")).hexdigest()[:12]


def _of_job(r: dict, job: str | None, legacy_host: str | None = None) -> bool:
    """A line of this job: its own identity, or, a line written before identities (#1158), the installed job's. The
    installed job is the one on the default --dest, whatever host scripts/setup_backup_pull.sh was given (Codex on
    #1159): `legacy_host` is this run's host when its --dest is the default, else None. A legacy pull line names its
    host ("from"), so it must be that host; a legacy notice line names none."""
    if job is None:
        return True
    have = r.get("job")
    if have is not None:
        return have == job
    if legacy_host is None:
        return False
    frm = r.get("from")
    return frm is None or str(frm).strip().lower() == legacy_host.strip().lower()


def _past_notices(copy: str | None, step, job: str | None = None, legacy_host: str | None = None) -> list[dict]:
    """The notices this machine's receipts log records for this job, copy and step (kind "pull_notice"). With no copy
    (no verified copy, or an unread folder) only those since the job's last pull receipt in another state count: a
    spell ends when a run sees a copy or the other no-copy state, and the next spell is told again (the pre-PR pass;
    Codex on #1154). Another job's lines are not this job's history (#1158)."""
    p = c.receipts_path()
    if not p.exists():
        return []
    out = []
    for line in p.read_text(encoding="utf-8", errors="replace").splitlines():
        try:
            r = json.loads(line)
        except json.JSONDecodeError:
            continue
        if not isinstance(r, dict) or not _of_job(r, job, legacy_host):
            continue
        if copy is None and r.get("kind") == "pull" and "newest_copy" in r and _state(r) != step:
            out = []                                 # that run was in another state: the spell asked about ended
        elif r.get("kind") == NOTICE_KIND and r.get("copy") == copy and r.get("step") == step:
            out.append(r)
    return out


def notice_text(newest: dict | None, rec: dict, machine: str) -> str:
    """The notice's words: the copy's name and age, the run's stage and its error's class, the machine by its role.
    No host name (552 item 3(f))."""
    if rec.get("newest_copy_error"):
        head = (f"The backup folder on this machine could not be read ({rec['newest_copy_error']}): the age of its "
                "newest verified copy is not known.")
    elif newest:
        head = (f"The newest verified copy of the host's backup on this machine is {newest['age_days']:.1f} days old "
                f"({newest['name']}).")
    else:
        head = "This machine holds no verified copy of the host's backup."
    last = "pulled" if rec.get("exit") == 0 else f"failed at {rec.get('stage')} ({rec.get('error_class')})"
    return f"{head}\nTonight's pull: {last}.\n{machine}"


def due(newest: dict | None, rec: dict, now: datetime, legacy_host: str | None = None
        ) -> tuple[str | None, int | str] | None:
    """(copy, step) of the notice this run owes, or None (the copy is fresh, or this step was already taken)."""
    step = UNREAD if rec.get("newest_copy_error") else notice_step(newest, now)
    if step is None:
        return None
    copy = newest["name"] if newest and step != UNREAD else None
    if any(n.get("channel") for n in _past_notices(copy, step, rec.get("job"), legacy_host)):
        return None
    return copy, step


def tell(newest: dict | None, rec: dict, copy: str | None, step) -> dict:
    """552 item 3(c)-(d): the notice. The card first; the operator's topic when the card did not take it; never the
    screen. The senders are closing's own (they never record the URL or the message)."""
    import closing
    text = notice_text(newest, rec, closing.machine_line())
    n = {"copy": copy, "step": step, "text": text}
    try:
        n["card"] = closing.page_phone(NOTICE_TITLE, text, "high")
    except Exception as e:  # noqa: BLE001
        n["card"] = {"accepted": False, "error": type(e).__name__}
    took = "card" if n["card"].get("accepted") is True else None
    if took is None:
        try:
            n["operator"] = closing.page_operator(NOTICE_TITLE, text)
        except Exception as e:  # noqa: BLE001
            n["operator"] = {"accepted": False, "error": type(e).__name__}
        took = "operator" if n["operator"].get("accepted") is True else None
    n["channel"] = took
    return n


def bounded_tell(newest: dict | None, rec: dict, copy: str | None, step) -> dict:
    """tell() cut at NOTICE_MAX_S of wall clock (closing._bounded_notify's pattern): a daemon thread, so a send that
    hangs (a DNS lookup the sockets' timeouts do not bound) never holds the job; cut, no channel is known to have
    taken it, so it is sent again on the next run."""
    import threading
    box: dict = {}

    def run():
        try:
            box["n"] = tell(newest, rec, copy, step)
        except BaseException as e:  # noqa: BLE001 - recorded, never raised into the job
            box["n"] = {"copy": copy, "step": step, "channel": None, "error": type(e).__name__}
    t = threading.Thread(target=run, name="pull-notice", daemon=True)
    t.start()
    t.join(NOTICE_MAX_S)
    return box.get("n") or {"copy": copy, "step": step, "channel": None, "cut_at_bound_s": NOTICE_MAX_S}


def _way_words(rec: dict) -> str:
    """The way in the printed line: which one ended the run, its tries, what was fetched, a door that failed, and sftp
    where scp was called for, with what scp did (857 item 2(b))."""
    if rec["stage"] == "lock":
        return f" · {rec.get('reason') or 'no lock'}"
    way, door, sftp = rec.get("way"), rec.get("door"), rec.get("sftp")
    tries = rec["tries"].get(way, 0)
    out = f" · by {'the door' if way == 'door' else 'the present way'}, {tries} {'try' if tries == 1 else 'tries'}"
    if rec["fetched_bytes"]:
        out += f", {rec['fetched_bytes'] / 1e6:,.1f} MB in {rec['fetch_s']:,.0f} s"
    if door:
        out += f" · the door failed at {door['stage']} ({door.get('exit', door['error_class'])})"
    if sftp:
        did = {("brought", 0): "scp saved the night", ("broke", 0): "scp broke too, a further try ended it",
               ("brought", 1): "scp's copy was not placed", ("broke", 1): "scp broke too"}
        out += (f" · sftp failed at {sftp['stage']} ({sftp.get('exit', sftp['error_class'])}), "
                + did.get((rec.get("scp"), rec["exit"]), "scp was not called"))
    return out


def main(argv=None, now: datetime | None = None) -> int:
    ap = argparse.ArgumentParser(description="Pull the host's newest daily .backup.")
    ap.add_argument("--host", default=DEFAULT_HOST)
    ap.add_argument("--user", default=DEFAULT_USER)
    ap.add_argument("--dest", type=Path, default=DEFAULT_DEST)
    a = ap.parse_args(argv)
    dest = a.dest.expanduser()
    c.refuse_under_data(dest)
    dest.mkdir(parents=True, exist_ok=True)
    rec = {"kind": "pull", "exit": 1, "from": a.host, "file": None, "stage": "lock", "job": job_id(a.host, dest)}
    n, lock, held = Night(dest, _clock() + NIGHT_S, rec, a.user), None, False
    try:
        lock = _lock(dest)
        _sweep(dest)                                 # what a killed run left
        rec["stage"] = "list"
        _fetch(_ways(a), n)
    except Exception as e:  # receipt first, then fail loudly
        # 552 item 3(f): the class, the exit code and the stage; the exception's own text carries the command with
        # the user and the host, so it is not stored; ssh's message, scrubbed, is
        held = rec["stage"] == "lock" and isinstance(e, PullError)
        rec["error_class"] = type(e).__name__
        code = getattr(e, "returncode", None)
        rec["error"] = f"{type(e).__name__} at {rec['stage']}" + (f", exit {code}" if code is not None else "")
        if isinstance(e, PullError):                 # the script's own words (no host, user or command), apart
            rec["reason"] = _scrub(str(e), a.host, a.user)[:TAIL_CHARS]
        tail = _tail(getattr(e, "stderr", None), a.host, a.user)
        if tail:
            rec["ssh_tail"] = tail
    finally:
        if lock is not None:                         # another run's part is not this run's to remove
            left = _sweep(dest)                      # the .partial and anything beside it (addendum 72 item 4)
            if left:
                rec["not_removed"] = left
            os.close(lock)
    now = now or c.utc_now()
    newest = None
    try:
        newest = copy_age(dest, now)
    except Exception as e:  # noqa: BLE001 - the age is read best effort; the receipt is still written
        rec["newest_copy_error"] = type(e).__name__
    rec["newest_copy"] = newest
    owed = None
    try:
        legacy_host = a.host if dest.resolve() == Path(DEFAULT_DEST).expanduser().resolve() else None
        owed = None if held else due(newest, rec, now, legacy_host)     # the run that holds the lock tells
    except Exception as e:  # noqa: BLE001 - the log could not be read: the notice is owed, and said so
        rec["notice_history_error"] = type(e).__name__
        step = UNREAD if rec.get("newest_copy_error") else notice_step(newest, now)
        owed = None if step is None else (newest["name"] if newest and step != UNREAD else None, step)
    c.append_receipt(rec)                            # the pull's receipt first, whole (#1053 P7)
    age = (f" · the backup folder could not be read ({rec['newest_copy_error']})" if rec.get("newest_copy_error")
           else f" · newest verified copy {newest['name']} {newest['age_days']:.1f}d" if newest
           else " · no verified copy held")
    told = ""
    if owed is not None:                             # then the notice, in its own try: it never changes the exit
        try:
            n = bounded_tell(newest, rec, *owed)
            c.append_receipt({"kind": NOTICE_KIND, "job": rec["job"], **n})
            told = f" · notice {n.get('channel') or 'NOT TAKEN'}"
        except Exception as e:  # noqa: BLE001
            told = f" · notice not recorded ({type(e).__name__})"
    print(f"{'✓' if rec['exit'] == 0 else '✗'} pull {rec['file']} from {a.host}: "
          f"sha256={(rec.get('sha256') or '-')[:16]} {rec.get('note') or rec.get('error') or ''}{_way_words(rec)}"
          f"{age}{told}")
    return rec["exit"]


if __name__ == "__main__":
    # a transfer runs in a process group of its own, so a run that is told to end (the job unloaded, the terminal's
    # window closed) must end it: unwind, don't just stop
    for s in (signal.SIGTERM, signal.SIGHUP):
        if signal.getsignal(s) is not signal.SIG_IGN:  # nohup's word stands
            signal.signal(s, lambda which, _: sys.exit(128 + which))
    sys.exit(main())
