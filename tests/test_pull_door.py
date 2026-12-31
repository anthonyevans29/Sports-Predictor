"""The host's half of the backup pull's own login (#1053; ARCHITECT 2026-12-31, addendum 845 items 1 to 3): the offer
step on folders of the test's own, and the unit files, the door's settings, install.sh and the inferred layer's carriers
read as text. No unit is started here and no port is opened; the rehearsal on a stand-in host is in the PR's body."""
import fcntl
import hashlib
import os
import re
import subprocess
import sys
import threading
import time
import types
from pathlib import Path

import pytest

from src.private import store
from tests.test_hosting_pack import pull_backup

ROOT = Path(__file__).resolve().parent.parent
HOSTING = ROOT / "deploy" / "hosting"
SYSTEMD = HOSTING / "systemd"
UNITS = ("sp-pull-ssh.socket", "sp-pull-ssh@.service", "sp-pull-offer.service")
SETTINGS = HOSTING / "etc" / "sp-pull-sshd_config"
if str(HOSTING) not in sys.path:
    sys.path.insert(0, str(HOSTING))
import sp_pull_offer as offer  # noqa: E402

DAYS = [f"sports_2026-11-{d:02d}.db" for d in range(20, 26)]
LOGIN = 60_123                       # the login's group in these tests: a number, never looked up on this machine


@pytest.fixture
def host(tmp_path, monkeypatch):
    """A backup folder and an offer folder. The group a file is given is kept here by inode, since a test's user may
    give a file to no group but its own."""
    h = types.SimpleNamespace(source=tmp_path / "backups", offer=tmp_path / "daily", group={}, owner={})
    h.source.mkdir()
    h.offer.mkdir()
    own, real_lstat = os.getgid(), os.lstat
    monkeypatch.setattr(offer.os, "fchown", lambda fd, uid, gid: h.group.__setitem__(os.fstat(fd).st_ino, gid))

    def lstat(p, **k):
        st = real_lstat(p, **k)
        seen = list(st)
        seen[4], seen[5] = h.owner.get(st.st_ino, st.st_uid), h.group.get(st.st_ino, own)
        return os.stat_result(seen, {"st_mtime": st.st_mtime})
    monkeypatch.setattr(offer.os, "lstat", lstat)
    monkeypatch.setattr(offer, "SOURCE", h.source)
    monkeypatch.setattr(offer, "OFFER", h.offer)
    monkeypatch.setattr(offer.grp, "getgrnam", lambda name: types.SimpleNamespace(gr_gid=LOGIN))
    monkeypatch.setattr(offer.os, "getgroups", lambda: [own, LOGIN])           # the unit's SupplementaryGroups=

    def add(name, sum_=True, body=None):
        (h.source / name).write_bytes(body or name.encode())
        (h.source / name).chmod(0o600)
        if sum_:
            (h.source / f"{name}.sha256").write_text("0" * 64 + f"  {name}\n")
            (h.source / f"{name}.sha256").chmod(0o644)
    h.add = add
    h.names = lambda: sorted(x.name for x in h.offer.iterdir())
    h.of = lambda p: (h.group.get(real_lstat(p).st_ino, own), real_lstat(p).st_mode & 0o777)
    h.own = own
    return h


def _offer(*argv):
    return offer.main(list(argv))


def _pair(*names):
    return sorted(x for n in names for x in (n, f"{n}.sha256"))


# ---------------------------------------------------------------- the offer step

def test_the_newest_three_with_their_sums_are_second_names_of_the_same_files(host, capsys):
    for n in DAYS:
        host.add(n)
    assert _offer() == 0 and host.names() == _pair(*DAYS[-3:])
    for x in host.names():
        assert os.path.samefile(host.offer / x, host.source / x)               # a second name, no second copy
        assert host.of(host.offer / x) == (LOGIN, 0o640)
    assert host.of(host.source / DAYS[0]) == (host.own, 0o600)                 # what is not offered is not touched
    assert capsys.readouterr().out == "offered 3 · taken out 0 · put right after a broken run 0\n"
    assert _offer() == 0 and host.names() == _pair(*DAYS[-3:])                 # a second run changes nothing


def test_nothing_is_offered_but_a_whole_daily_that_has_its_sum(host):
    host.add(DAYS[0])
    host.add(DAYS[1], sum_=False)
    for other in ("sports_2026-11-29_prerefresh_0900.db", "sports_2026-11-29_closing.db", "inferred_2026-11-29.db",
                  "sports_2026-11-29.db.partial", "sports_2026-11-29.db\n", "x.db"):
        host.add(other)
    (host.source / "sports_2026-11-28.db").symlink_to("/etc/passwd")
    (host.source / "sports_2026-11-28.db.sha256").write_text("x")
    host.add("sports_2026-11-27.db", sum_=False)
    (host.source / "sports_2026-11-27.db.sha256").symlink_to("/etc/passwd")
    (host.source / "sports_2026-11-26.db").mkdir()
    (host.source / "sports_2026-11-26.db.sha256").write_text("x")
    assert _offer() == 0 and host.names() == _pair(DAYS[0])
    host.add("sports_2026-11-20_101500.db")                                    # a repeat of the day is newer than it
    host.add(DAYS[2]), host.add(DAYS[3])
    assert _offer() == 0 and host.names() == _pair("sports_2026-11-20_101500.db", DAYS[2], DAYS[3])


def test_a_new_daily_goes_in_once_its_sum_is_there_and_the_one_that_leaves_has_its_own_rights_back(host):
    for n in DAYS[:3]:
        host.add(n)
    _offer()
    host.add(DAYS[3], sum_=False)
    _offer()
    assert host.names() == _pair(*DAYS[:3])
    (host.source / f"{DAYS[3]}.sha256").write_text("0" * 64 + f"  {DAYS[3]}\n")
    _offer()
    assert host.names() == _pair(*DAYS[1:4])
    assert host.of(host.source / DAYS[0]) == (host.own, 0o600)
    assert host.of(host.source / f"{DAYS[0]}.sha256") == (host.own, 0o644)     # as sp_backup leaves it


def test_a_pruned_copy_and_one_made_again_under_its_name_leave_the_offer(host):
    for n in DAYS[:3]:
        host.add(n)
    _offer()
    for x in _pair(DAYS[0], DAYS[1]):
        (host.source / x).unlink()                                             # the prune, on the first name
    host.add(DAYS[1], body=b"made again")
    assert os.lstat(host.offer / DAYS[0]).st_nlink == 1                        # its disk is held by the offer alone
    _offer()
    assert host.names() == _pair(DAYS[1], DAYS[2]) and (host.offer / DAYS[1]).read_bytes() == b"made again"


def test_the_empty_form_offers_nothing_and_leaves_no_file_with_the_login_s_group(host, monkeypatch, capsys):
    """The undo. It needs no group: it runs as sp, without the unit and also after the group has gone. The plain form
    without the group is refused before it touches anything."""
    for n in DAYS:
        host.add(n)
    _offer()
    capsys.readouterr()
    assert _offer("--empty") == 0 and host.names() == []
    assert all(host.of(p) == (host.own, 0o644 if p.name.endswith(".sha256") else 0o600) for p in host.source.iterdir())
    assert capsys.readouterr().out == "offered 0 · taken out 6 · put right after a broken run 0\n"
    _offer()
    host.add("sports_2026-11-26.db")
    monkeypatch.setattr(offer.os, "getgroups", lambda: [host.own])
    with pytest.raises(SystemExit, match="not in the group sp-pull"):
        _offer()
    assert host.names() == _pair(*DAYS[-3:])
    assert _offer("--empty") == 0 and host.names() == []

    def none(name):
        raise KeyError(name)
    monkeypatch.setattr(offer.grp, "getgrnam", none)
    assert _offer("--empty") == 0
    with pytest.raises(SystemExit, match="not in the group sp-pull"):
        _offer()


def test_a_copy_is_never_offered_without_its_sum(host, monkeypatch):
    alone = []
    for f in ("link", "unlink"):
        def step(*a, _real=getattr(os, f), **k):
            _real(*a, **k)
            alone.extend(n for n in host.names() if n.endswith(".db") and f"{n}.sha256" not in host.names())
        monkeypatch.setattr(offer.os, f, step)
    for n in DAYS:
        host.add(n)
        _offer()
    _offer("--empty")
    assert alone == []


def test_a_foreign_name_leaves_the_offer_and_one_that_cannot_refuses_the_connection(host):
    host.add(DAYS[0]), host.add(DAYS[1])
    host.owner[os.stat(host.source / DAYS[1]).st_ino] = 4_242                  # a copy root made: sp cannot give it
    (host.offer / "a").symlink_to("/etc/passwd")
    (host.offer / "b").write_text("x")
    (host.offer / DAYS[0]).symlink_to(host.source / DAYS[0])                    # the right name, but not the file
    assert _offer() == 0 and host.names() == _pair(DAYS[0]) and not (host.offer / DAYS[0]).is_symlink()
    os.chmod(host.source / DAYS[0], 0o600)                                     # its own rights set again by another
    assert _offer() == 0 and host.of(host.offer / DAYS[0]) == (LOGIN, 0o640)
    (host.offer / "c").mkdir()
    with pytest.raises(OSError):
        _offer()


@pytest.mark.parametrize("stops_at", ["link", "unlink"])
def test_a_run_cut_short_is_put_right_by_the_next_one(host, monkeypatch, capsys, stops_at):
    for n in DAYS[:3]:
        host.add(n)
    if stops_at == "unlink":
        _offer()
    host.add(DAYS[3])
    real = getattr(os, stops_at)

    def dies(*a, **k):
        raise KeyboardInterrupt
    monkeypatch.setattr(offer.os, stops_at, dies)
    with pytest.raises(KeyboardInterrupt):
        _offer()
    monkeypatch.setattr(offer.os, stops_at, real)
    for n in DAYS[4:]:
        host.add(n)                                                            # what it had begun is no longer newest
    host.add("sports_2026-11-26.db")
    capsys.readouterr()
    assert _offer() == 0 and host.names() == _pair(*DAYS[4:], "sports_2026-11-26.db")
    for p in host.source.iterdir():
        assert (host.of(p)[0] == LOGIN) is (p.name in host.names()), p.name
    assert ("broken run 0" in capsys.readouterr().out) is (stops_at == "unlink")


def test_one_run_at_a_time_by_a_lock_that_shows_no_file(host):
    for n in DAYS[:3]:
        host.add(n)
    fd = os.open(host.offer, os.O_RDONLY)
    fcntl.flock(fd, fcntl.LOCK_SH)
    done = threading.Thread(target=_offer)
    done.start()
    time.sleep(0.2)
    assert done.is_alive() and host.names() == []                              # it waits for the first run's end
    os.close(fd)
    done.join(10)
    assert not done.is_alive() and host.names() == _pair(*DAYS[:3])


def test_a_run_as_another_user_is_refused_and_touches_nothing(host, monkeypatch):
    host.add(DAYS[0])
    monkeypatch.setattr(offer.os, "getuid", lambda: 4_242)
    with pytest.raises(SystemExit, match="not this user's"):
        _offer()
    with pytest.raises(SystemExit, match="usage"):
        _offer("--all")
    assert host.names() == [] and host.of(host.source / DAYS[0]) == (host.own, 0o600)


def test_the_step_runs_on_the_system_s_own_python_with_nothing_else(tmp_path):
    """The unit's own line: python3 -I and the file. It imports nothing of the pack, and a failure leaves a non-zero
    exit, which refuses the connection. Its argument is one it refuses before it opens anything: the suite is run on the
    host too (hosting-h1.md P6), where the real folders are."""
    r = subprocess.run([sys.executable, "-I", "-S", str(HOSTING / "sp_pull_offer.py"), "--no"], cwd=tmp_path,
                       capture_output=True, text=True)
    assert r.returncode != 0 and r.stderr.startswith("usage:")


def test_it_offers_what_the_pull_takes_from_the_folder_the_pull_lists():
    assert str(offer.SOURCE) == pull_backup.REMOTE_DIR and offer.DAILY.pattern == pull_backup.DAILY.pattern


# ---------------------------------------------------------------- the units and the door's settings

@pytest.mark.parametrize("name, digest", [
    ("systemd/sp-pull-ssh.socket", "7807cdb2ed3e4eed"), ("systemd/sp-pull-ssh@.service", "3dbdc408c86c4c39"),
    ("systemd/sp-pull-offer.service", "51eef5c8c5c13e04"), ("etc/sp-pull-sshd_config", "22f5353cdc0478df")])
def test_every_line_of_the_door_is_as_it_was_read(name, digest):
    """Each wall and each limit counts, and so does its section: a directive under the wrong one is ignored. A change to
    any line but a comment fails here: read the file whole, then put the new digest in the same PR."""
    lines = [x for x in (HOSTING / name).read_text().splitlines() if x.strip() and x[0] != "#"]
    assert hashlib.sha256("\n".join(lines).encode()).hexdigest()[:16] == digest


def _unit(name: str) -> dict[str, list[str]]:
    """The unit's directives, each with its values in order; comment lines are not directives."""
    out: dict[str, list[str]] = {}
    for line in (SYSTEMD / name).read_text().splitlines():
        if line and line[0] not in "#[":
            key, _, value = line.partition("=")
            out.setdefault(key, []).append(value)
    return out


def _settings() -> dict[str, str]:
    lines = [x.split(None, 1) for x in SETTINGS.read_text().splitlines() if x.strip() and not x.startswith("#")]
    assert len({k.lower() for k, _ in lines}) == len(lines)                    # ssh takes the first of two: none twice
    return dict(lines)


def test_the_door_is_shut_as_shipped():
    """845 item 3(b): "THE SHIPPED UNIT FAILS SHUT. It carries the tie to the interface and denies every address, so
    that my block's small file adds the port and the one allowed address and nothing else." """
    d = _unit("sp-pull-ssh.socket")
    assert not [k for k in d if k.startswith("Listen")] and "IPAddressAllow" not in d
    assert d["IPAddressDeny"] == ["any"] and d["BindToDevice"] == ["tailscale0"] and d["Accept"] == ["yes"]
    assert d["WantedBy"] == ["sys-subsystem-net-devices-tailscale0.device"]    # opens again when the interface returns


def test_a_failed_offer_refuses_the_connection_and_ends_before_the_laptop_stops_waiting():
    con, off = _unit("sp-pull-ssh@.service"), _unit("sp-pull-offer.service")
    assert con["Requires"] == con["After"] == ["sp-pull-offer.service"] and "Wants" not in con
    waits = int(re.search(r"ConnectTimeout=(\d+)", " ".join(pull_backup.SSH_OPTS)).group(1))
    assert int(off["TimeoutStartSec"][0]) < waits and off["StartLimitIntervalSec"] == ["0"]
    assert off["User"] == off["Group"] == ["sp"] and off["SupplementaryGroups"] == [offer.GROUP]
    assert off["ExecStart"] == ["/usr/bin/python3 -I /opt/sports-predictor/deploy/hosting/sp_pull_offer.py"]
    assert off["ProtectSystem"] == ["full"]                                    # strict would part the two folders


def test_one_connection_is_shown_the_offer_and_no_folder_of_ours():
    (shown,) = _unit("sp-pull-ssh@.service")["BindReadOnlyPaths"]
    assert str(offer.OFFER.parent) in shown.split() and "backups" not in shown and "sports-predictor" not in shown


def test_the_door_takes_one_user_by_key_alone_and_gives_file_transfer_read_only_in_one_folder():
    s = _settings()
    assert s["AllowUsers"] == offer.GROUP and s["AuthenticationMethods"] == "publickey" and s["UsePAM"] == "no"
    assert s["ChrootDirectory"] == str(offer.OFFER.parent)
    assert s["ForceCommand"] == f"internal-sftp -R -d /{offer.OFFER.name}" and s["Subsystem"] == "sftp internal-sftp"
    assert s["DisableForwarding"] == "yes"
    assert s["HostKey"].startswith("/etc/sp-pull/") and s["AuthorizedKeysFile"].startswith("/etc/sp-pull/")


def test_install_sh_puts_the_door_s_settings_in_place_and_makes_no_key_no_folder_to_offer_and_enables_nothing():
    """What is there, and not what is absent: the lines that name the door or call the service manager, whole."""
    sh = [x for x in (HOSTING / "install.sh").read_text().splitlines() if not x.startswith("#")]
    assert "install -m 0644 systemd/*.service systemd/*.timer systemd/*.socket /etc/systemd/system/" in sh
    assert [x for x in sh if "sp-pull" in x or "/srv" in x] == [
        "install -d -m 0755 /etc/sp-pull", "install -m 0644 etc/sp-pull-sshd_config /etc/sp-pull/sshd_config"]
    assert [x for x in sh if "systemctl" in x] == ["systemctl daemon-reload",
                                                   "systemctl list-unit-files 'sp-*' --no-pager"]
    assert "install -d -o sp -g sp -m 0700 /var/backups/sports-predictor" in sh    # shut to the login's user


def test_no_address_no_port_and_no_key_stands_in_the_files_of_the_door():
    """845 item 3(f): "no address, no host or device name, no key material, and no port number"."""
    runbook = (ROOT / "docs" / "specs" / "hosting-h1.md").read_text()
    section = runbook[runbook.index("**T12a."):runbook.index("**T12b.")]
    texts = {n: (SYSTEMD / n).read_text() for n in UNITS} | {
        "settings": SETTINGS.read_text(), "offer": (HOSTING / "sp_pull_offer.py").read_text(), "runbook": section,
        "install.sh": (HOSTING / "install.sh").read_text()}
    for name, text in texts.items():
        assert not re.search(r"\b\d{1,3}(\.\d{1,3}){3}\b", text), name
        assert not re.search(r"\b(ssh-(ed25519|rsa)|ecdsa-\S+)\s+AAAA|PRIVATE KEY|SHA256:", text), name
        assert not re.search(r"(?i)(port\s*[=:]?\s*:?|ListenStream=)\d", text), name
        assert not re.search(r"(?i)\b[0-9a-f]{2,4}:[0-9a-f]{0,4}:", text), name    # an address of the longer family
        assert not re.search(r"^\s*(Port|ListenAddress|ListenStream)\b", text, re.M), name
        assert "sp-vps" not in text, name


# ---------------------------------------------------------------- what carries files off the host

def test_the_offer_is_named_among_the_carriers_and_can_reach_no_private_file():
    """docs/specs/inferred-layer.md section 1, "Outside every carrier": each is pinned by its own test."""
    spec = (ROOT / "docs" / "specs" / "inferred-layer.md").read_text()
    carriers = spec[spec.index("- **Outside every carrier.**"):spec.index("### 1.1 ")]
    assert "`deploy/hosting/sp_pull_offer.py`" in carriers
    for private in (store.RULED_PRIVATE_DIR, store.PRIVATE_BACKUP_DIR):
        for ours in (offer.SOURCE, offer.OFFER, offer.OFFER.parent):
            assert not store.inside(private, str(ours)) and not store.inside(str(ours), private)
    assert not offer.DAILY.match("inferred_2026-12-03.db") and not offer.DAILY.match("nhl_2026-12-03.db")
