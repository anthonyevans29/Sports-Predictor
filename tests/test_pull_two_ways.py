"""The backup pull's two ways and its continued copy (#1053; ARCHITECT 2026-12-31, addendum 845 items 1 and 2, on the
plan posted there). The host is answered here: ssh, sftp and scp never leave the test, the clock is the test's own, and
no address, host name, key or port of the real machines is in this file."""
import fcntl
import hashlib
import json
import os
import signal
import subprocess
import sys
import time
import types
from pathlib import Path

import pytest

from tests.test_hosting_pack import (PULL_HOST, PULL_NOW, PULL_USER, _files, _quiet_pages,  # noqa: F401
                                     receipts, sandbox)
from tests.test_hosting_pack import pull_backup as pb    # the module as the hosting suite loads it

D1, D2 = "sports_2026-11-24.db", "sports_2026-11-25.db"
GONE, HELD = "Connection closed", (0, "held", "")


class Host:
    """Both ways into one host. `plan[(way, step)]` holds what the next calls of that step answer, in order: None or
    nothing (it works), an exit code, (bytes that arrive first, exit code, the words), a short file with exit 0 among
    them, or HELD: no answer until the call's own limit. Steps: list, sidecar, asked, copy (sftp), scp. `calls` is every
    call as (way, step); `argv` the same calls' own words."""

    def __init__(self, copy: bytes):
        self.files, self.plan, self.calls, self.argv, self.kills = {D2: copy}, {}, [], [], []
        self.now, self.start, self.sleeps, self.modes, self.takes = 1_000_000.0, 1_000_000.0, [], [], 0
        self.sum_of = {}

    def sha(self, name):
        return self.sum_of.get(name) or hashlib.sha256(self.files[name]).hexdigest()

    def sleep(self, s):
        self.sleeps.append(s)
        self.now += s

    def _next(self, way, step):
        self.calls.append((way, step))
        queue = self.plan.get((way, step)) or [None]
        said = queue.pop(0)
        return said if isinstance(said, tuple) else (0 if said else None, said or 0, GONE if said else "")

    def _copy(self, way, step, name, part: Path, going_on: bool):
        self.modes.append(part.stat().st_mode & 0o777)
        n, code, words = self._next(way, step)
        have = part.stat().st_size if going_on else 0
        whole = self.files[name]
        with open(part, "r+b") as f:
            f.seek(have)
            f.truncate()
            f.write(whole[have:] if n is None else whole[have:have + n])
        self.now += self.takes
        return code, words

    def run(self, cmd, **kw):                                      # ssh and scp: the present way's calls
        self.argv.append(list(cmd))
        self.kills.append(kw.get("timeout"))
        assert f"{PULL_USER}@{PULL_HOST}" in cmd[-1 if cmd[0] == "scp" else -2] or cmd[0] == "scp"
        out = ""
        if cmd[0] == "scp":
            code, words = self._copy("present", "scp", cmd[-2].rsplit("/", 1)[1], Path(cmd[-1]), going_on=False)
        elif cmd[-1] == "true":
            _, code, words = self._next("present", "asked")
        elif cmd[-1] == f"ls -1 {pb.REMOTE_DIR}":
            _, code, words = self._next("present", "list")
            out = "".join(f"{x}\n{x}.sha256\n" for x in self.files)
        else:
            _, code, words = self._next("present", "sidecar")
            name = cmd[-1].rsplit("/", 1)[1][:-len(".sha256")]
            out = f"{len(self.files[name])}\n{self.sha(name)}  {name}\n"
        if code == "held":
            self.now += kw["timeout"]
            raise subprocess.TimeoutExpired(cmd, kw["timeout"])
        return types.SimpleNamespace(returncode=code, stdout="" if code else out, stderr=words)

    def sftp(self, argv, batch, cwd):
        self.argv.append([*argv, batch])
        way = "door" if argv[-1] == f"{pb.DOOR_USER}@{PULL_HOST}" else "present"
        assert argv[-1] in (f"{pb.DOOR_USER}@{PULL_HOST}", f"{PULL_USER}@{PULL_HOST}")
        out, words_in = "", batch.split()
        if batch == "ls -ln\n":
            _, code, words = self._next(way, "list")
            out = "sftp> ls -ln\n" + "".join(
                f"-rw-r-----    ? 995      995      {len(b):>9} Nov 25 12:01 {x}\n"
                f"-rw-r-----    ? 995      995             87 Nov 25 12:01 {x}.sha256\n" for x, b in self.files.items())
        elif words_in[0] == "get":
            _, code, words = self._next(way, "sidecar")
            if not code:
                (cwd / words_in[2]).write_text(f"{self.sha(words_in[1][:-7])}  {words_in[1][:-7]}\n")
        else:
            assert words_in[0] == "reget"
            code, words = self._copy(way, "copy", words_in[1].rsplit("/", 1)[-1], cwd / words_in[2], going_on=True)
        return code, "" if code else out, words


@pytest.fixture
def host(sandbox, monkeypatch):  # noqa: F811
    h = Host((sandbox / "live" / "sports.db").read_bytes())
    h.dest, h.sandbox, h.popen = sandbox / "pulled", sandbox, []
    real_run, real_popen = subprocess.run, subprocess.Popen

    class Sftp:
        pid, returncode = None, None            # never a number: _end would signal that group (0 is our own)

        def __init__(self, argv, **kw):
            self.argv, self.cwd = list(argv), Path(kw["cwd"])
            h.popen.append(kw)

        def communicate(self, batch=None, timeout=None):
            self.returncode, out, err = h.sftp(self.argv, batch, self.cwd)
            return out, err

        def poll(self):
            return self.returncode or 0                 # it has always ended: there is nothing to end

    monkeypatch.setattr(pb.subprocess, "run", lambda cmd, **k: (
        h.run(cmd, **k) if cmd[0] in ("ssh", "scp") else real_run(cmd, **k)))
    monkeypatch.setattr(pb.subprocess, "Popen", lambda cmd, *a, **k: (
        Sftp(cmd, **k) if cmd[0] == "sftp" else real_popen(cmd, *a, **k)))
    monkeypatch.setattr(pb, "_clock", lambda: h.now)
    monkeypatch.setattr(pb, "_sleep", h.sleep)
    h.sent = _quiet_pages(monkeypatch, card=True)
    return h


def _switch(host, text="Host *\n  Port 1\n") -> Path:
    """The switch file, as the operator's block would write it (invented settings)."""
    pb.SWITCH.parent.mkdir(parents=True, exist_ok=True)
    pb.SWITCH.write_text(text)
    return pb.SWITCH


def _pull(host, capsys=None):
    exit_ = pb.main(["--host", PULL_HOST, "--user", PULL_USER, "--dest", str(host.dest)], now=PULL_NOW)
    rec = [r for r in receipts(host.sandbox) if r["kind"] == "pull"][-1]
    assert rec["exit"] == exit_
    assert [x for x in _files(host.dest) if ".partial" in x] == []           # no run leaves a part behind
    return exit_, rec, capsys.readouterr().out if capsys else ""


def _placed(host, name=D2):
    assert (host.dest / name).read_bytes() == host.files[name]
    assert (host.dest / f"{name}.sha256").read_text() == f"{host.sha(name)}  {name}\n"


# ---------------------------------------------------------------- the ways and their order

def test_without_the_switch_file_the_run_goes_by_the_present_way_alone(host, capsys):
    exit_, r, out = _pull(host, capsys)
    assert exit_ == 0 and host.calls == [("present", "list"), ("present", "sidecar"), ("present", "copy")]
    _placed(host)
    assert r["way"] == "present" and r["tries"] == {"present": 1} and r["continued_at"] == []
    assert r["fetched_bytes"] == len(host.files[D2]) and "door" not in r and "sftp" not in r
    assert "by the present way, 1 try, " in out and "the door" not in out
    copy = host.argv[-1]
    assert copy[0] == "sftp" and "-F" not in copy                            # the login's own settings, as today
    assert ["-o", "BatchMode=yes", "-o", "ConnectTimeout=15", "-o", "ServerAliveInterval=15",
            "-o", "ServerAliveCountMax=4"] == copy[1:9]
    assert "-q" not in copy                                                  # with it ssh says nothing of why it failed
    assert copy[-1] == f"reget {pb.REMOTE_DIR}/{D2} {D2}.partial\n"
    # 552 item 3's fields stand beside the new ones
    assert {"exit", "from", "file", "stage", "job", "sha256", "integrity", "newest_copy"} <= set(r)


def test_with_the_switch_file_the_door_brings_the_copy_and_the_present_way_is_not_asked(host, capsys):
    switch = _switch(host)
    exit_, r, out = _pull(host, capsys)
    assert exit_ == 0 and host.calls == [("door", "list"), ("door", "sidecar"), ("door", "copy")]
    _placed(host)
    assert r["way"] == "door" and r["tries"] == {"door": 1} and "by the door, 1 try, " in out
    for argv in host.argv:
        assert argv[:3] == ["sftp", "-F", str(switch)] and "-q" not in argv
        assert argv[-2] == f"{pb.DOOR_USER}@{PULL_HOST}"
        for must in ("StrictHostKeyChecking=yes", "IdentitiesOnly=yes", "BatchMode=yes", "ConnectTimeout=15"):
            assert argv[argv.index(must) - 1] == "-o"                        # the job's own, not the file's
    # the batches name no folder: the session starts in the one it is held in
    assert [a[-1] for a in host.argv] == ["ls -ln\n", f"get {D2}.sha256 {D2}.sha256.partial\n",
                                          f"reget {D2} {D2}.partial\n"]


def test_a_door_that_does_not_answer_is_tried_four_times_then_the_present_way(host, capsys):
    """845 item 1, the plan's section 3: four tries, the list and the copy counted together, waits of 1, 5 and 15
    minutes; then the same run goes on by the present way."""
    _switch(host)
    host.plan["door", "list"] = [255] * 4
    exit_, r, out = _pull(host, capsys)
    assert exit_ == 0 and host.calls == [("door", "list")] * 4 + [
        ("present", "list"), ("present", "sidecar"), ("present", "copy")]
    assert host.now - host.start == 60 + 300 + 900 and max(host.sleeps) <= pb.POLL_S
    assert r["way"] == "present" and r["tries"] == {"door": 4, "present": 1}
    assert r["door"] == {"stage": "list", "error_class": "StepFailed", "exit": 255, "words": GONE}
    assert "try 2 of 4 in 60 s" in out and "try 4 of 4 in 900 s" in out
    assert "· the door failed at list (255)" in out.splitlines()[-1]        # a broken door is seen the same day


@pytest.mark.parametrize("words", [
    "sp-pull@x: Permission denied (publickey).", "Host key verification failed.",
    "@ WARNING: REMOTE HOST IDENTIFICATION HAS CHANGED! @", "Can't open user config file /x: Permission denied"])
def test_a_refusal_at_the_door_is_not_tried_again(host, words):
    """No wait cures a login, a host key or a setting that was refused."""
    _switch(host)
    host.plan["door", "list"] = [(0, 255, words)]
    exit_, r, _ = _pull(host)
    assert exit_ == 0 and host.now == host.start and r["tries"] == {"door": 1, "present": 1}


@pytest.mark.parametrize("line,ended", [
    ("# fallback: off", True), ("  #Fallback:  OFF  ", True), ("# fallback: on", False),
    ("# fallback: off until the sitting", False), ("", False)])
def test_one_word_in_the_switch_file_ends_the_fallback(host, line, ended):
    _switch(host, f"Host *\n{line}\n")
    host.plan["door", "list"] = [(0, 255, "Permission denied (publickey).")]
    exit_, r, _ = _pull(host)
    assert exit_ == (1 if ended else 0) and r["way"] == ("door" if ended else "present")
    assert any(w == "present" for w, _ in host.calls) is not ended


def test_a_switch_that_cannot_be_read_is_tried_as_a_door_and_the_present_way_follows(host):
    pb.SWITCH.mkdir(parents=True)
    host.plan["door", "list"] = [(0, 255, "Can't open user config file")]
    exit_, r, _ = _pull(host)
    assert exit_ == 0 and r["tries"] == {"door": 1, "present": 1} and r["way"] == "present"


def test_the_door_takes_only_a_daily_whose_sum_is_offered_too(host):
    names = {n: b"x" for n in (D1, f"{D1}.sha256", D2, "sports_2026-11-26_prerefresh_0900.db", "junk")}
    ls = "sftp> ls -ln\n" + "".join(f"-rw-r-----    ? 995      995      {i + 1} Nov 25  2026 {n}\n"
                                    for i, n in enumerate(names))
    host.sftp = lambda argv, batch, cwd: (0, ls, "")
    door = pb.Door(PULL_HOST)
    host.dest.mkdir()
    assert door.choose(pb.Night(host.dest, host.now + 9, {}, PULL_USER)) == D1 and door.sizes[D1] == 1
    ls = "sftp> ls -ln\n"
    with pytest.raises(pb.PullError, match="the door offers no daily backup"):
        door.choose(pb.Night(host.dest, host.now + 9, {}, PULL_USER))


# ---------------------------------------------------------------- 845 item 2(c): the three conditions

@pytest.mark.parametrize("way", ["door", "present"])
@pytest.mark.parametrize("code,words", [(-signal.SIGKILL, ""), (-signal.SIGPIPE, ""), (255, GONE), (1, ""),
                                        (1, "Interrupt\n")])
def test_a_cut_transfer_goes_on_from_the_byte_where_it_stopped(host, capsys, way, code, words):
    """(iii): "my block cuts one transfer once, the transfer's own process and not the run, and prints the
    continuation". sftp killed outright (a negative exit), its ssh killed or its line lost (255), and sftp told to end
    by a plain kill (it ends its ssh and leaves with 1 and no word, tried on the real program) are one thing."""
    if way == "door":
        _switch(host)
    host.plan[way, "copy"] = [(3000, code, words)]
    exit_, r, out = _pull(host, capsys)
    assert exit_ == 0 and host.calls == [(way, "list"), (way, "sidecar"), (way, "copy"), (way, "copy")]
    _placed(host)
    whole = len(host.files[D2])
    assert r["continued_at"] == [3000] and r["fetched_bytes"] == whole and r["tries"] == {way: 2}
    assert host.now - host.start == 60 and "refetched" not in r
    assert f"· {D2}: going on from 0.0 MB of {whole / 1e6:,.1f} MB" in out and "try 2 of 4 in 60 s" in out


def test_both_ways_share_one_part_and_the_present_way_ends_what_the_door_began(host):
    _switch(host)
    host.plan["door", "copy"] = [(1000, 255, GONE), (2000, 255, GONE), 255, 255]
    exit_, r, _ = _pull(host)
    assert exit_ == 0 and r["way"] == "present" and r["continued_at"] == [1000, 3000, 3000, 3000]
    assert r["fetched_bytes"] == len(host.files[D2]) and r["door"]["stage"] == "copy"
    assert ("present", "list") not in host.calls and ("present", "sidecar") not in host.calls
    _placed(host)


def test_a_login_held_at_its_sign_in_costs_a_minute_and_no_transfer_s_limits(host):
    """The door gave the name and the sum, so the present way would begin with the copy: it asks the host first."""
    _switch(host)
    host.plan["door", "copy"], host.plan["present", "asked"] = [(0, 1, "File not found.")], [HELD]
    exit_, r, _ = _pull(host)
    assert exit_ == 1 and host.calls[-1] == ("present", "asked") and host.now - host.start == 60
    assert r["error"] == "TimeoutExpired at copy" and r["tries"] == {"door": 1, "present": 1}
    # with bytes of the copy already here a blip at that question is worth another try
    host.plan["door", "copy"], host.plan["present", "asked"], host.calls = [(1000, 1, "odd")], [255], []
    exit_, r, _ = _pull(host)
    assert exit_ == 0 and r["fetched_bytes"] == len(host.files[D2]) and r["tries"] == {"door": 1, "present": 2}
    assert [c for c in host.calls if c[0] == "present"] == [("present", s) for s in ("asked", "asked", "copy")]


@pytest.mark.parametrize("fails", [("door", "sidecar"), ("door", "copy")])
def test_a_run_holds_to_the_daily_its_first_list_chose(host, monkeypatch, fails):
    """(ii), on both ways: a newer daily that lands while the run waits is the next night's."""
    _switch(host)
    host.files = {D1: host.files[D2]}
    host.plan[fails] = [255] * 4

    def sleep(s):
        host.files.setdefault(D2, host.files[D1])
        host.sleep(s)
    monkeypatch.setattr(pb, "_sleep", sleep)
    exit_, r, _ = _pull(host)
    assert D2 in host.files and exit_ == 0 and r["file"] == D1 and r["way"] == "present"
    assert [c for c in host.calls if c[1] == "list"] == [("door", "list")]
    assert _files(host.dest) == [D1, f"{D1}.sha256"]


@pytest.mark.parametrize("answer", [(0, 1, "sftp: not known here"), (0, 255, "subsystem request failed"),
                                    (3000, 1, "Couldn't read from remote file")])
def test_where_sftp_fails_on_the_present_way_the_run_makes_the_present_call_once(host, capsys, answer):
    """(i): "the run falls back once to the present call, so that no night and no sitting is worse than today's". The
    call is the one the job made until now, word for word and with its own limit."""
    host.plan["present", "copy"] = [answer]
    exit_, r, out = _pull(host, capsys)
    assert exit_ == 0 and host.calls[-2:] == [("present", "copy"), ("present", "scp")]
    _placed(host)
    assert host.argv[-1] == ["scp", "-q", "-o", "BatchMode=yes", "-o", "ConnectTimeout=15",
                             f"{PULL_USER}@{PULL_HOST}:{pb.REMOTE_DIR}/{D2}", str(host.dest / f"{D2}.partial")]
    assert host.kills[-1] == 1800
    assert r["sftp"] == {"stage": "copy", "error_class": "StepFailed", "exit": answer[1], "words": answer[2]}
    assert "scp, once, as until now" in out and r["tries"] == {"present": 1}
    assert r["scp"] == "brought" and f" · sftp failed at copy ({answer[1]}), scp saved the night · " in _last(out)


def _last(out) -> str:
    return out.splitlines()[-1]


def test_a_line_that_breaks_during_the_copy_gets_its_tries_before_the_present_call(host, capsys):
    host.plan["present", "copy"] = [(1000, 255, GONE)] * 3
    exit_, r, out = _pull(host, capsys)
    assert exit_ == 0 and ("present", "scp") not in host.calls and r["tries"] == {"present": 4}
    assert r["continued_at"] == [1000, 2000, 3000] and "sftp" not in r and "scp" not in out


@pytest.mark.parametrize("cut", [(1000, 255, GONE), (1000, -9, ""), (1000, 1, "")])
def test_a_transfer_that_ends_like_a_broken_line_at_every_try_gets_the_present_call_at_the_last(host, capsys, cut):
    """857 item 2(a): "The program cannot tell a line from a transport that dies like one ... At the last try, where scp
    has not had its call, the run makes it, once, inside what is left of the night"."""
    host.plan["present", "copy"] = [cut] * 4
    exit_, r, out = _pull(host, capsys)
    assert exit_ == 0 and [s for _, s in host.calls] == ["list", "sidecar"] + ["copy"] * 4 + ["scp"]
    _placed(host)
    assert r["tries"] == {"present": 4} and r["sftp"]["exit"] == cut[1] and host.kills[-1] == 1800
    assert host.now - host.start == 60 + 300 + 900 and "ssh_tail" not in r
    assert r["scp"] == "brought" and f" · sftp failed at copy ({cut[1]}), scp saved the night · " in _last(out)


@pytest.mark.parametrize("answer", [(0, 255, GONE), HELD])
def test_the_present_call_at_the_last_try_is_the_last_word(host, capsys, answer):
    host.plan["present", "copy"], host.plan["present", "scp"] = [(1000, 255, GONE)] * 4, [answer]
    exit_, r, out = _pull(host, capsys)
    assert exit_ == 1 and [s for _, s in host.calls].count("scp") == 1 and host.calls[-1] == ("present", "scp")
    assert r["stage"] == "copy" and r["tries"] == {"present": 4} and _files(host.dest) == []
    assert r["scp"] == "broke" and " · sftp failed at copy (255), scp broke too · " in _last(out)


def test_a_transfer_that_ends_after_the_night_calls_no_scp_and_says_so(host, capsys):
    """A laptop that slept through its night: nothing is left to make the call in."""
    host.takes, host.plan["present", "copy"] = pb.NIGHT_S + 1, [(1000, 255, GONE)]
    exit_, r, out = _pull(host, capsys)
    assert exit_ == 1 and ("present", "scp") not in host.calls and "scp, once" not in out and "scp" not in r
    assert r["reason"] == pb.OVER and " · sftp failed at copy (255), scp was not called · " in _last(out)


def test_a_copy_of_scp_s_that_does_not_pass_is_not_said_to_be_missing(host, monkeypatch, capsys):
    monkeypatch.setattr(pb.c, "copy_integrity", lambda p: "*** in database main ***")
    host.plan["present", "copy"] = [1]
    exit_, r, out = _pull(host, capsys)
    assert exit_ == 1 and r["scp"] == "brought" and "PullError at verify" in _last(out)
    assert " · sftp failed at copy (1), scp's copy was not placed · " in _last(out)


def test_a_present_call_made_before_the_last_try_is_not_made_again_at_it(host):
    host.plan["present", "copy"] = [(0, 1, "failed")] + [(1000, 255, GONE)] * 4
    host.plan["present", "scp"] = [(1000, 255, GONE)] * 2
    exit_, r, _ = _pull(host)
    assert exit_ == 1 and [s for _, s in host.calls].count("scp") == 1 and r["tries"] == {"present": 4}


@pytest.mark.parametrize("left,calls", [(301, ["copy", "copy", "copy"]), (300, ["copy", "copy", "scp"])])
def test_the_last_try_is_also_the_one_after_which_the_night_has_no_time_for_the_next(host, left, calls):
    """The second try ends with `left` seconds of the night to come and the next wait is 300: with no third try to come
    the present call is made now, and it may take what is left."""
    real, took = host._copy, [pb.NIGHT_S - 60 - left]

    def copy(*a, **k):
        if len([s for _, s in host.calls if s == "copy"]) == 1:
            host.now += took.pop() if took else 0
        return real(*a, **k)
    host._copy = copy
    host.plan["present", "copy"] = [(1000, 255, GONE)] * 2
    exit_, r, _ = _pull(host)
    assert exit_ == 0 and [s for _, s in host.calls] == ["list", "sidecar"] + calls
    if calls[-1] == "scp":
        assert host.kills[-1] == left and host.now - host.start == pb.NIGHT_S - left
    _placed(host)


def test_the_present_call_is_made_once_and_the_present_way_waits_for_nothing_else(host):
    host.plan["present", "copy"], host.plan["present", "scp"] = [1], [255]
    exit_, r, _ = _pull(host)
    assert exit_ == 1 and [s for _, s in host.calls].count("scp") == 1 and host.now == host.start
    host.plan, host.calls = {("present", "list"): [255]}, []
    assert _pull(host)[0] == 1 and host.calls == [("present", "list")] and host.now == host.start


def test_a_line_that_breaks_the_present_call_is_gone_on_by_sftp_and_never_by_a_second_present_call(host):
    host.plan["present", "copy"], host.plan["present", "scp"] = [(3000, 1, "failed"), (0, 1, "failed")], [255]
    exit_, r, _ = _pull(host)
    assert exit_ == 1 and [s for _, s in host.calls] == ["list", "sidecar", "copy", "scp", "copy"]
    assert r["tries"] == {"present": 2}


def test_a_machine_without_sftp_still_makes_the_present_call(host, monkeypatch):
    answered = pb.subprocess.Popen

    def popen(cmd, *a, **k):
        if cmd[0] == "sftp":
            raise FileNotFoundError(2, "No such file or directory", "sftp")
        return answered(cmd, *a, **k)
    monkeypatch.setattr(pb.subprocess, "Popen", popen)
    exit_, r, _ = _pull(host)
    assert exit_ == 0 and r["sftp"]["exit"] == 127 and host.calls[-1] == ("present", "scp")


@pytest.mark.parametrize("words", ["This service has no such thing: subsystem request failed on channel 0", "odd"])
def test_the_door_s_part_is_kept_through_a_blip_and_the_present_call_is_still_owed(host, words):
    """What the door fetched, the present way ends, also when its own first call meets the line. A host that serves no
    sftp on the present way still gets scp: at once when it says so, at the last try when it does not."""
    _switch(host)
    cut = [(1000, 255, GONE)] * 4
    host.plan["door", "copy"], host.plan["present", "copy"] = list(cut), [(0, 255, GONE)]
    exit_, r, _ = _pull(host)
    assert exit_ == 0 and r["fetched_bytes"] == len(host.files[D2]) and r["continued_at"][-2:] == [4000, 4000]
    assert r["tries"] == {"door": 4, "present": 2} and ("present", "scp") not in host.calls
    (host.dest / D2).unlink(), (host.dest / f"{D2}.sha256").unlink()
    host.plan["door", "copy"], host.plan["present", "copy"], host.calls = list(cut), [(0, 255, words)] * 4, []
    exit_, r, _ = _pull(host)
    assert exit_ == 0 and host.calls[-1] == ("present", "scp") and r["sftp"]["exit"] == 255
    assert r["tries"]["present"] == (1 if "subsystem" in words else 4)
    _placed(host)


@pytest.mark.parametrize("brought", [4000, 10 ** 9])
@pytest.mark.parametrize("ends", [(255, GONE), (1, "Connection to a-host closed by remote host.\nlost connection"),
                                  (1, "")])
def test_what_the_present_call_brought_before_it_broke_sftp_goes_on_from(host, capsys, brought, ends):
    """scp says a broken line in more than one way (tried on the real program). The night is not scp's then."""
    host.plan["present", "copy"], host.plan["present", "scp"] = [255], [(brought, *ends)]
    exit_, r, out = _pull(host, capsys)
    assert r["scp"] == "broke" and "sftp failed at copy (255), scp broke too, a further try ended it" in _last(out)
    whole = len(host.files[D2])
    assert exit_ == 0 and r["fetched_bytes"] == whole and r["tries"] == {"present": 2}
    assert r["continued_at"] == ([4000] if brought < whole else [])          # with every byte here nothing is asked
    assert [s for _, s in host.calls] == ["list", "sidecar", "copy", "scp"] + (["copy"] if brought < whole else [])
    _placed(host)


@pytest.mark.parametrize("way", ["door", "present"])
@pytest.mark.parametrize("ends", [(255, GONE), (1, "an odd word"), (-9, "")])
def test_a_transfer_that_ends_badly_after_the_last_byte_leaves_the_word_to_the_sum(host, way, ends):
    if way == "door":
        _switch(host, "Host *\n# fallback: off\n")
    host.plan[way, "copy"] = [(10 ** 9, *ends)]
    exit_, r, _ = _pull(host)
    assert exit_ == 0 and host.calls == [(way, s) for s in ("list", "sidecar", "copy")] and r["tries"] == {way: 1}
    _placed(host)


def test_a_whole_part_with_a_hole_is_thrown_away_and_fetched_once(host):
    """sftp writes each answer at its own place, so a cut transfer can leave the full length with a hole in it."""
    _switch(host)
    _bad_first(host, "door")
    host.plan["door", "copy"] = [(10 ** 9, 255, GONE)]
    exit_, r, _ = _pull(host)
    assert exit_ == 0 and r["refetched"] is True and r["way"] == "door"
    _placed(host)


def test_a_door_that_brings_a_short_file_is_no_wrong_sum_and_the_present_way_ends_it(host):
    _switch(host)
    host.plan["door", "copy"] = [(3000, 0, "")]
    exit_, r, _ = _pull(host)
    assert exit_ == 0 and r["way"] == "present" and r["continued_at"] == [3000] and ("present", "scp") not in host.calls
    assert r["door"] == {"stage": "verify", "error_class": "PullError",
                         "reason": f"the copy came short: 3,000 of {len(host.files[D2]):,} bytes"}
    _placed(host)


def test_a_door_that_brings_no_sum_file_leads_to_the_present_way(host, monkeypatch):
    _switch(host)
    real = host.sftp
    host.sftp = lambda argv, batch, cwd: (0, "", "") if batch.startswith("get ") else real(argv, batch, cwd)
    exit_, r, _ = _pull(host)
    assert exit_ == 0 and r["way"] == "present" and r["door"]["reason"] == "the door brought no sum file"


def test_a_part_longer_than_the_copy_is_begun_again(tmp_path):
    n = pb.Night(tmp_path, 9.0, {}, PULL_USER)
    n.name, n.size, n.in_one = D2, 5, True
    n.part.write_bytes(b"123456")
    assert n.make_ready() == 0 and n.part.read_bytes() == b"" and n.in_one is False
    n.part.write_bytes(b"123")
    assert n.make_ready() == 3 and n.part.read_bytes() == b"123"


# ---------------------------------------------------------------- the sum, the disk, the clock

def _bad_first(host, way):
    """The first transfer's bytes are not the copy's; the rest, and every later transfer from nothing, are."""
    real, seen = host._copy, []

    def copy(w, step, name, part, going_on):
        out = real(w, step, name, part, going_on)
        if not seen:
            seen.append(1)
            with open(part, "r+b") as f:
                f.write(b"not the copy's")
        return out
    host._copy = copy


@pytest.mark.parametrize("way", ["door", "present"])
def test_a_continued_copy_with_a_wrong_sum_is_fetched_once_from_nothing(host, capsys, way):
    if way == "door":
        _switch(host)
    _bad_first(host, way)
    host.plan[way, "copy"] = [(3000, 255, GONE)]
    exit_, r, out = _pull(host, capsys)
    assert exit_ == 0 and host.calls[-3:] == [(way, "copy")] * 3 and r["refetched"] is True
    assert r["fetched_bytes"] == 2 * len(host.files[D2]) and "thrown away, fetched once from nothing" in out
    _placed(host)


def test_a_line_that_breaks_at_the_first_byte_of_the_second_fetch_is_still_a_line(host):
    """sftp has brought the copy's bytes once, so the line gets its tries here too, and scp is not called for it."""
    _bad_first(host, "present")
    host.plan["present", "copy"] = [(3000, 255, GONE), None, (0, 255, GONE)]
    exit_, r, _ = _pull(host)
    assert exit_ == 0 and [s for _, s in host.calls] == ["list", "sidecar"] + ["copy"] * 4 and r["refetched"] is True
    assert r["tries"] == {"present": 3}
    _placed(host)


@pytest.mark.parametrize("way", ["door", "present"])
@pytest.mark.parametrize("cut", [False, True])
def test_a_wrong_sum_on_a_copy_fetched_whole_ends_the_run(host, way, cut):
    """The file is wrong, not the way in: no other call and no other way brings a better one. A continued copy is
    fetched once more, whole, and that is the word."""
    if way == "door":
        _switch(host)
    host.sum_of[D2] = "0" * 64
    host.plan[way, "copy"] = [(3000, 255, GONE)] if cut else []
    exit_, r, _ = _pull(host)
    assert exit_ == 1 and host.calls == [(way, s) for s in ["list", "sidecar", "copy"] + ["copy"] * 2 * cut]
    assert r["stage"] == "verify" and _files(host.dest) == []
    assert r["reason"].startswith("sha256 mismatch: sidecar 000000000000 vs pulled ")


@pytest.mark.parametrize("size_read", [True, False])
def test_a_short_copy_on_the_present_way_is_owed_the_present_call_once(host, size_read):
    host.plan["present", "copy"], host.plan["present", "scp"] = [(3000, 0, "")], [(2000, 0, "")]
    real = host.run
    if not size_read:                                              # stat failed on the host: only the sum is known
        def run(cmd, **kw):
            out = real(cmd, **kw)
            if out.stdout.endswith(f"{D2}\n") and cmd[0] == "ssh" and "cat " in cmd[-1]:
                out.stdout = out.stdout.split("\n", 1)[1]
            return out
        host.run = run
    exit_, r, _ = _pull(host)
    assert exit_ == 1 and [s for _, s in host.calls] == ["list", "sidecar", "copy", "scp"] and r["stage"] == "verify"
    assert r["sftp"]["reason"].startswith("the copy came short: 3,000 of " if size_read else
                                          "the copy's sum is wrong and its size was not read: 3,000 bytes")
    assert r["reason"].startswith("sha256 mismatch")
    host.plan = {("present", "copy"): [(3000, 0, "")]}
    assert _pull(host)[0] == 0
    _placed(host)


def test_a_bad_integrity_read_ends_the_run(host, monkeypatch):
    _switch(host)
    monkeypatch.setattr(pb.c, "copy_integrity", lambda p: "*** in database main ***")
    exit_, r, _ = _pull(host)
    assert exit_ == 1 and [w for w, _ in host.calls] == ["door"] * 3 and r["reason"].startswith("integrity_check: ")


def test_a_disk_without_room_ends_the_run_before_the_copy(host, monkeypatch):
    _switch(host)
    monkeypatch.setattr(pb.shutil, "disk_usage", lambda p: types.SimpleNamespace(free=10))
    exit_, r, _ = _pull(host)
    assert exit_ == 1 and host.calls == [("door", "list"), ("door", "sidecar")]
    assert r["stage"] == "copy" and r["reason"].startswith("the disk has 0 MB free and the copy needs ")


@pytest.mark.parametrize("way", ["door", "present"])
def test_a_disk_that_fills_during_the_copy_ends_the_run(host, way):
    if way == "door":
        _switch(host)
    host.plan[way, "copy"] = [(3000, 1, "write local: No space left on device")]
    exit_, r, _ = _pull(host)
    assert exit_ == 1 and {w for w, _ in host.calls} == {way} and ("present", "scp") not in host.calls
    assert r["reason"] == "this machine's disk is full"


def test_no_wait_begins_that_the_night_has_no_time_for(host, capsys):
    """One limit for the whole night, by the wall clock: two hours."""
    assert pb.NIGHT_S == 7200
    _switch(host)
    host.takes = pb.NIGHT_S - 30
    host.plan["door", "copy"] = [(3000, 255, GONE)]
    exit_, r, out = _pull(host, capsys)
    assert host.now - host.start < pb.NIGHT_S * 2 and host.sleeps == [] and "no time left for that try" in out
    assert r["tries"] == {"door": 1, "present": 1}


def test_the_part_is_private_from_its_first_byte(host):
    host.plan["present", "copy"] = [1]
    _pull(host)
    assert host.modes == [0o600, 0o600] and all(k["umask"] == 0o077 for k in host.popen)
    assert (host.dest / D2).stat().st_mode & 0o777 == 0o600


# ---------------------------------------------------------------- the lock and what a killed run left

def test_a_second_run_on_the_folder_touches_nothing_and_says_so(host, capsys):
    host.dest.mkdir()
    (host.dest / f"{D2}.partial").write_bytes(b"the first run's part")
    fd = pb._lock(host.dest)
    try:
        exit_ = pb.main(["--host", PULL_HOST, "--user", PULL_USER, "--dest", str(host.dest)], now=PULL_NOW)
    finally:
        os.close(fd)
    r = [x for x in receipts(host.sandbox) if x["kind"] == "pull"][-1]
    assert exit_ == 1 and r["stage"] == "lock" and r["exit"] == 1 and host.calls == [] and host.sent == []
    assert r["reason"].startswith("another pull into this folder is running, since 1970-01-12T13:46:40Z")
    assert (host.dest / f"{D2}.partial").read_bytes() == b"the first run's part"
    assert "another pull into this folder is running" in capsys.readouterr().out
    exit_, r, _ = _pull(host)                                      # the lock is gone with its holder; the part too
    assert exit_ == 0 and r["continued_at"] == [] and r["stage"] == "done"


def test_the_lock_follows_no_link_and_a_disk_with_no_room_for_its_stamp_ends_nothing(host, monkeypatch):
    host.dest.mkdir()
    other = host.sandbox / "another file"
    other.write_text("kept")
    (host.dest / pb.LOCK_NAME).symlink_to(other)
    assert _pull(host)[1]["error"] == "OSError at lock" and other.read_text() == "kept" and host.calls == []
    (host.dest / pb.LOCK_NAME).unlink()
    (host.dest / f"{D1}.partial").write_bytes(b"left by a killed run")

    def full(*a):
        raise OSError(28, "No space left on device")
    monkeypatch.setattr(pb.os, "pwrite", full)
    assert _pull(host)[0] == 0                                    # and _pull has seen that the old part is gone


def test_a_folder_under_a_part_s_name_costs_no_night_and_no_receipt(host):
    (host.dest / "old.partial.d").mkdir(parents=True)
    exit_ = pb.main(["--host", PULL_HOST, "--user", PULL_USER, "--dest", str(host.dest)], now=PULL_NOW)
    r = [x for x in receipts(host.sandbox) if x["kind"] == "pull"][-1]
    assert exit_ == 0 and r["not_removed"] == 1 and (host.dest / "old.partial.d").is_dir()
    _placed(host)


def test_a_clock_set_back_during_a_transfer_gives_no_negative_time(host):
    host.takes = -3600
    assert _pull(host)[1]["fetch_s"] == 0.0


def test_the_lock_is_free_after_every_run(host):
    host.plan["present", "list"] = [255]
    for _ in range(2):
        _pull(host)
        with open(host.dest / pb.LOCK_NAME) as f:
            fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB)


def test_a_copy_already_here_is_not_fetched_again_and_nothing_is_left_beside_it(host):
    _switch(host)
    assert _pull(host)[0] == 0
    exit_, r, _ = _pull(host)
    assert exit_ == 0 and r["note"] == "already present" and r["fetched_bytes"] == 0 and host.calls[-1][1] == "sidecar"


def test_a_right_copy_without_its_sum_s_file_gets_it_and_counts_as_verified(host, monkeypatch, capsys):
    """857 item 2(c). A run killed between its last two renames leaves one; it never counted (552 item 3(c))."""
    assert _pull(host)[0] == 0
    beside = host.dest / f"{D2}.sha256"
    beside.unlink()
    assert pb.newest_verified(host.dest) is None
    capsys.readouterr()
    exit_, r, out = _pull(host, capsys)
    assert exit_ == 0 and r["note"] == "already present" and r["fetched_bytes"] == 0
    assert r["newest_copy"]["name"] == D2 and f"· {D2}: here and right, and its sum's file was missing" in out
    _placed(host)
    # written beside it first and then given its name, so that a kill leaves no half of it
    beside.unlink()
    with monkeypatch.context() as m:
        m.setattr(pb.Path, "rename", lambda *a: (_ for _ in ()).throw(OSError(28, "No space left on device")))
        exit_, r, _ = _pull(host)
    assert exit_ == 1 and not beside.exists() and r["error"] == "OSError at place" and r["sha256"] == host.sha(D2)
    assert _pull(host)[0] == 0
    # one that is there is left as it is, and a copy that is not right gets none
    beside.write_text("as it was\n")
    assert _pull(host, capsys)[0] == 0 and beside.read_text() == "as it was\n"
    beside.unlink()
    (host.dest / D2).write_bytes(b"not the copy")
    host.plan["present", "copy"], host.plan["present", "scp"] = [1], [1]
    assert _pull(host)[0] == 1 and not beside.exists()


# ---------------------------------------------------------------- the words

def test_the_door_s_words_keep_no_user_no_host_no_address_no_port_and_no_path(host, monkeypatch, capsys):
    """845 item 2(b): "Its words are kept in the form the present way's are (552 item 3(f); 554 item 2(c))."""
    home = host.sandbox / "home of a person"
    monkeypatch.setattr(pb.Path, "home", classmethod(lambda cls: home))
    monkeypatch.setattr(pb, "DOOR_DIR", home / ".ssh" / "door")
    monkeypatch.setattr(pb, "SWITCH", home / ".ssh" / "door" / "config")
    _switch(host)
    said = (f"ssh: connect to host {PULL_HOST} port 40123: Connection refused; "
            f"{pb.DOOR_USER}@192.0.2.7: Permission denied (publickey) for [192.0.2.7]:40123, visit "
            f"https://sign.example/a/b12\nkey SHA256:{'Ab1+' * 10}abc in {home}/.ssh/door/id and {home}/other")
    host.plan["door", "list"] = [(0, 255, said)]
    host.plan["present", "list"] = [(0, 255, said)]
    exit_, r, out = _pull(host, capsys)
    assert exit_ == 1
    kept = json.dumps([r["door"], r["ssh_tail"]]) + out.replace(PULL_HOST, "")      # the printed line names --host
    for never in (PULL_HOST, "192.0.2.7", "40123", "sign.example", "Ab1+", "home of a person", f"{pb.DOOR_USER}@"):
        assert never not in kept, never
    words = r["door"]["words"]
    assert "port <port>" in words and "<user>@" in words and "<url>" in words and "<key folder>/id" in words
    assert all(pb.DOOR_USER not in str(m) and "40123" not in str(m) for m in host.sent)


@pytest.mark.parametrize("said,kept", [
    ("ssh: connect to host box.some-net.ts.net port 40123: Connection refused",
     "ssh: connect to host <host> port <port>: Connection refused"),
    ("ssh: Could not resolve hostname other-name: nodename nor servname provided",
     "ssh: Could not resolve hostname <host>: nodename nor servname provided"),
    (f"{pb.DOOR_USER}@other-name: Permission denied (publickey).", "<user>@<host>: Permission denied (publickey)."),
    ("Received disconnect from box.some-net.ts.net", "Received disconnect from <host>"),
    ("kex_exchange_identification: Connection closed by remote host",
     "kex_exchange_identification: Connection closed by remote host")])
def test_another_name_of_the_host_is_masked_too(said, kept):
    """ssh prints the name its own settings give the host, which need not be the one --host gave."""
    assert pb._scrub(said, PULL_HOST, PULL_USER) == kept


# ---------------------------------------------------------------- the program itself, with stand-ins on the PATH

def _program(folder: Path, name: str, text: str) -> None:
    folder.mkdir(exist_ok=True)
    (folder / name).write_text("#!/bin/bash\n" + text)
    (folder / name).chmod(0o755)


def _alive(pid: int) -> bool:
    try:
        return Path(f"/proc/{pid}/stat").read_text().rsplit(")", 1)[1].split()[0] != "Z"
    except FileNotFoundError:
        if Path("/proc/self").exists():
            return False
    try:                                                           # no /proc here (a Mac)
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    return True


def _gone(pids) -> bool:
    end = time.time() + 10
    while time.time() < end:
        if not any(_alive(p) for p in pids):
            return True
        time.sleep(0.02)
    return False


HANGS = 'echo $$ > "$PIDS"; sleep 300 & echo $! >> "$PIDS"; echo "said before the stall" >&2; {first}; wait\n'


@pytest.mark.parametrize("limit", ["idle", "limit", "night"])
def test_a_transfer_that_brings_nothing_is_cut_with_all_it_started(tmp_path, monkeypatch, limit):
    """sftp's ssh is a process of its own: one left at a sign-in holds the message pipe open, so the group is ended."""
    pids, part = tmp_path / "pids", tmp_path / "x.partial"
    part.write_bytes(b"")
    _program(tmp_path / "bin", "sftp", HANGS.format(first="echo abc >> x.partial"))
    monkeypatch.setenv("PATH", f"{tmp_path / 'bin'}:{os.environ['PATH']}")
    monkeypatch.setenv("PIDS", str(pids))
    monkeypatch.setattr(pb, "POLL_S", 0.1)
    monkeypatch.setattr(pb, "IDLE_S", 0.6 if limit == "idle" else 60)
    now = time.time()
    with pytest.raises(pb.PullError if limit == "night" else subprocess.TimeoutExpired) as e:
        pb._sftp([], "u@h", "reget x x.partial\n", tmp_path, now + (0.6 if limit == "night" else 60),
                 limit_s=0.6 if limit == "limit" else None, part=part)
    assert time.time() - now < 20 and "said before the stall" in e.value.stderr
    assert part.read_bytes() == b"abc\n" and _gone([int(x) for x in pids.read_text().split()])
    assert pb._is_line(e.value) is (limit != "night") and getattr(e.value, "ends", False) is (limit == "night")


@pytest.mark.parametrize("told", [signal.SIGTERM, signal.SIGHUP])
@pytest.mark.parametrize("sftp_gone", [False, True])
def test_a_run_that_is_told_to_end_ends_its_transfer_and_leaves_no_part(sandbox, told, sftp_gone):  # noqa: F811
    """The job as launchd runs it, and as a window's shell does, with stand-ins for the three programs on its PATH and a
    home folder of its own. The transfer goes with everything it started, also when sftp went before its ssh."""
    pids, dest, bin_ = sandbox / "pids", sandbox / "pulled", sandbox / "bin"
    _program(bin_, "ssh", f'case "${{@: -1}}" in ls*) echo {D2};; *) echo 9; echo {"0" * 64};; esac\n')
    _program(bin_, "scp", "exit 9\n")
    _program(bin_, "sftp", HANGS.format(first=f"echo abc >> {D2}.partial"))
    env = {**os.environ, "PATH": f"{bin_}:{os.environ['PATH']}", "PIDS": str(pids), "HOME": str(sandbox)}
    env["NTFY_SERVER"] = "http://127.0.0.1:9"                     # whatever topics this machine holds: it pages nobody
    p = subprocess.Popen([sys.executable, pb.__file__, "--host", PULL_HOST, "--user", PULL_USER, "--dest", str(dest)],
                         env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, start_new_session=True)
    ids = []
    try:
        end = time.time() + 30
        while time.time() < end and not (len(ids) == 2 and (dest / f"{D2}.partial").stat().st_size):
            time.sleep(0.05)
            ids = [int(x) for x in pids.read_text().split()] if pids.exists() else []
        if sftp_gone:
            os.kill(ids[0], signal.SIGKILL)                       # its child still holds the message pipe
            time.sleep(0.2)
            assert p.poll() is None and _alive(ids[1])
        p.send_signal(told)
        out, _ = p.communicate(timeout=30)
        assert p.returncode == 128 + told, out
        assert _gone(ids) and _files(dest) == []
    finally:
        p.kill()
        for x in ids:
            if _alive(x):
                os.kill(x, signal.SIGKILL)


def test_a_run_begun_with_nohup_outlives_its_window(sandbox):  # noqa: F811
    pids, bin_ = sandbox / "pids", sandbox / "bin"
    _program(bin_, "ssh", HANGS.format(first=":"))
    env = {**os.environ, "PATH": f"{bin_}:{os.environ['PATH']}", "PIDS": str(pids), "HOME": str(sandbox)}
    env["NTFY_SERVER"] = "http://127.0.0.1:9"
    p = subprocess.Popen(["/bin/sh", "-c", "trap '' HUP; exec \"$0\" \"$@\"", sys.executable, pb.__file__, "--host",
                          PULL_HOST, "--user", PULL_USER, "--dest", str(sandbox / "pulled")],
                         env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    ids = []
    try:
        end = time.time() + 30
        while time.time() < end and len(ids) < 2:
            time.sleep(0.05)
            ids = [int(x) for x in pids.read_text().split()] if pids.exists() else []
        p.send_signal(signal.SIGHUP)
        time.sleep(0.5)
        assert len(ids) == 2 and p.poll() is None
        p.send_signal(signal.SIGTERM)
        assert p.wait(timeout=30) == 128 + signal.SIGTERM
    finally:
        p.kill()
        for x in ids:
            if _alive(x):
                os.kill(x, signal.SIGKILL)
