"""THE PRIVATE STORE'S COMMANDS (inferred-layer PR 1; addendum 634 items 2(a), 2(l) and 5; docs/specs/inferred-layer.md
sections 1 and 1.4; #1114 items 5 and 12; plan section 5, tests/test_private_cli.py).

Synthetic only: SP_PRIVATE_DIR and the private backups folder are tmp folders (0700), the receipts log is a tmp file
(SP_RECEIPTS), no host.env and no checkout .env is read, and nothing under data/ is created. The machine's role is set
in the environment per test (conftest pins laptop; the host's commands need host).

private-init: every refusal exits 2 with one REFUSED line and makes nothing (not the host, SP_PRIVATE_DIR unset, absent
or not 0700, a bad or reserved name, the ledger name with another type, type api, an existing source, a held lock); a
made source is 0700 with payloads/ and receipts/ 0700 and store.db 0600, holds its type's tables only, records every
root migrate_private_*.py with how='init', and appends one private-init receipt whose sha256 is the file's.

private-destroy (spec section 4; 634 items 2(i) and 2(l); 642 item 3; #1114 items 2 and 13; critique F8, F18, F21):
every refusal exits 2 and removes nothing (not the host, an empty ruling, a bad name, no source or store, an unreadable
type, a symlinked source, the source's timer enabled or units running, any sp-inferred@ timer enabled or unit running
for the ledger, an unreadable systemctl answer or one that cannot run, the lock held); systemctl is read by the word,
so not-found (a non-zero exit) is "not enabled"; the inventory is printed before the first removal, bytes by lstat;
the folder and its backups go, `foo_bar`'s stay; a failed check exits 2 with no receipt; the receipt carries the
per-lineage counts and no graph field; there is no --also."""
import hashlib
import json
import os
import sqlite3
import stat
from pathlib import Path

import pytest
from click.testing import CliRunner

import cli
from src.private import destroy as pd
from src.private import schema as ps
from src.private import store as st
from src.walters import desk_policy as dp

C = st._hosting("sp_common")


def _folder(p, mode=0o700):
    p.mkdir(parents=True, exist_ok=True)
    os.chmod(p, mode)
    return p


def _mode(p):
    return stat.S_IMODE(os.stat(p).st_mode)


@pytest.fixture
def host(tmp_path, monkeypatch):
    """The host role in the environment; a private folder and a private backups folder (0700) under tmp_path;
    SP_PRIVATE_DIR set; the receipts log in tmp; no host.env, no .env; no inherited lock marker. Returns
    (the private folder, the receipts file)."""
    monkeypatch.setenv(dp.ROLE_ENV, "host")
    monkeypatch.setattr(C, "HOST_ENV", tmp_path / "no-host.env")
    monkeypatch.setattr(C, "_DOTENV_CACHE", {})
    monkeypatch.setenv("SP_BACKUP_DIR", str(tmp_path / "backups"))
    receipts = tmp_path / "logs" / "receipts.jsonl"
    monkeypatch.setenv("SP_RECEIPTS", str(receipts))
    monkeypatch.delenv(st.HELD_ENV, raising=False)
    root = _folder(tmp_path / "private")
    monkeypatch.setenv("SP_PRIVATE_DIR", str(root))
    monkeypatch.setattr(st, "PRIVATE_BACKUP_DIR", str(_folder(tmp_path / "private-backups")))
    return root, receipts


def _init(*args):
    return CliRunner().invoke(cli.cli, ["private-init", *args])


def _receipts(p):
    return [json.loads(ln) for ln in p.read_text().splitlines()] if p.exists() else []


def _refused(r, *needles):
    assert r.exit_code == 2, r.output
    assert r.output.startswith("REFUSED: private-init"), r.output
    for n in needles:
        assert n in r.output, r.output


# --- refusals: exit 2, one REFUSED line, nothing made, no receipt ---------------------------------------------------

@pytest.mark.parametrize("role", ["laptop", None, "elsewhere"])
def test_init_off_the_host_is_refused_before_anything_is_read(host, monkeypatch, role):
    root, receipts = host
    if role is None:
        monkeypatch.delenv(dp.ROLE_ENV, raising=False)
    else:
        monkeypatch.setenv(dp.ROLE_ENV, role)
    r = _init("--source", "example_news", "--type", "inferred")
    _refused(r, "runs on the host only", "Nothing was read or written")
    assert list(root.iterdir()) == [] and _receipts(receipts) == []


def test_init_refuses_when_sp_private_dir_is_unset_or_empty(host, monkeypatch):
    root, receipts = host
    for value in (None, ""):
        if value is None:
            monkeypatch.delenv("SP_PRIVATE_DIR")
        else:
            monkeypatch.setenv("SP_PRIVATE_DIR", value)
        _refused(_init("--source", "example_news", "--type", "inferred"), "SP_PRIVATE_DIR is unset")
    assert list(root.iterdir()) == [] and _receipts(receipts) == []


def test_init_refuses_an_absent_sp_private_dir_and_never_makes_it(host, monkeypatch, tmp_path):
    _, receipts = host
    monkeypatch.setenv("SP_PRIVATE_DIR", str(tmp_path / "not-made"))
    _refused(_init("--source", "example_news", "--type", "inferred"), "does not exist")
    assert not (tmp_path / "not-made").exists() and _receipts(receipts) == []


def test_init_refuses_an_sp_private_dir_that_is_not_0700(host):
    root, receipts = host
    os.chmod(root, 0o755)
    _refused(_init("--source", "example_news", "--type", "inferred"), "mode 0755")
    assert list(root.iterdir()) == [] and _receipts(receipts) == []


@pytest.mark.parametrize("name, store_type, needle", [
    ("sports", "inferred", "reserved"),
    ("a.b", "inferred", "does not match"),
    ("../x", "inferred", "does not match"),
    ("Upper", "inferred", "does not match"),
    ("inferred_calls", "inferred", "the calls ledger"),
    ("other_news", "ledger", "the calls ledger"),
    ("example_api", "api", "no api source"),
])
def test_init_refuses_a_bad_name_or_type_and_type_api(host, name, store_type, needle):
    root, receipts = host
    _refused(_init("--source", name, "--type", store_type), needle)
    assert list(root.iterdir()) == [] and _receipts(receipts) == []


def test_the_type_choices_are_the_store_types():
    """--type offers the three store types (api only to refuse it with the ruling's reason); the CLI's literal list
    is the schema's own, so a new type cannot be added to one and not the other."""
    opt = next(p for p in cli.cli.commands["private-init"].params if p.name == "store_type_")
    assert tuple(opt.type.choices) == ps.STORE_TYPES


def test_init_refuses_an_existing_source_and_leaves_it_untouched(host):
    root, receipts = host
    assert _init("--source", "example_news", "--type", "inferred").exit_code == 0
    db = root / "example_news" / "store.db"
    before = hashlib.sha256(db.read_bytes()).hexdigest()
    _refused(_init("--source", "example_news", "--type", "inferred"), "already exists", "never again")
    assert hashlib.sha256(db.read_bytes()).hexdigest() == before
    assert [x["kind"] for x in _receipts(receipts)] == ["private-init"]


def test_init_refuses_while_the_source_lock_is_held(host):
    root, receipts = host
    with st.source_lock("example_news"):
        _refused(_init("--source", "example_news", "--type", "inferred"), "is held by another process")
    assert not (root / "example_news").exists() and _receipts(receipts) == []


# --- a made source ---------------------------------------------------------------------------------------------------

@pytest.mark.parametrize("name, store_type", [("example_news", "inferred"), ("inferred_calls", "ledger")])
def test_init_makes_the_source_at_its_type_only_with_modes_rows_and_receipt(host, name, store_type):
    root, receipts = host
    r = _init("--source", name, "--type", store_type)
    assert r.exit_code == 0, r.output
    folder = root / name
    db = folder / "store.db"
    assert _mode(folder) == 0o700 and _mode(db) == 0o600
    for sub in ("payloads", "receipts"):
        assert (folder / sub).is_dir() and _mode(folder / sub) == 0o700
    # The printed modes are the files' own
    assert f"{folder} (mode 0700)" in r.output and "store.db mode 0600" in r.output
    assert "payloads/ mode 0700" in r.output and "receipts/ mode 0700" in r.output

    con = sqlite3.connect(f"file:{db}?mode=ro", uri=True)
    try:
        tables = {t for (t,) in con.execute("SELECT name FROM sqlite_master WHERE type = 'table'")}
        assert tables == set(ps.TABLES_BY_TYPE[store_type])            # its type's tables only (#1114 item 12)
        assert con.execute("SELECT source, store_type FROM private_store").fetchall() == [(name, store_type)]
        migs = con.execute("SELECT file, how FROM private_migrations ORDER BY file").fetchall()
    finally:
        con.close()
    present = st.migrate_files()
    assert "migrate_private_0001.py" in present                      # the repo's own first migrate file
    assert migs == [(f, "init") for f in present]
    assert "migrate files recorded as applied (how=init): " + ", ".join(present) in r.output
    for t in sorted(tables):
        assert t in r.output

    sha = hashlib.sha256(db.read_bytes()).hexdigest()
    recs = _receipts(receipts)
    assert len(recs) == 1
    rec = recs[0]
    assert {k: rec[k] for k in ("kind", "source", "type", "store_sha256")} == {
        "kind": "private-init", "source": name, "type": store_type, "store_sha256": sha}
    assert f"sha256 {sha}" in r.output
    assert r.output.rstrip().splitlines()[-1] == "PRIVATE-INIT-RECEIPT " + json.dumps(
        {"kind": "private-init", "source": name, "store_sha256": sha, "type": store_type}, sort_keys=True)


def test_init_makes_nothing_outside_its_own_folder_and_the_locks(host, tmp_path):
    root, _ = host
    backups = Path(st.PRIVATE_BACKUP_DIR)
    assert _init("--source", "example_news", "--type", "inferred").exit_code == 0
    assert sorted(p.name for p in root.iterdir()) == [".locks", "example_news"]
    assert sorted(p.name for p in (root / ".locks").iterdir()) == ["example_news.lock"]
    assert list(backups.iterdir()) == []                              # a backup is the daily unit's, never init's


def test_a_failed_init_exits_1_and_leaves_no_source(host, monkeypatch):
    root, receipts = host

    def boom(bind, store_type):
        raise RuntimeError("disk full (synthetic)")
    monkeypatch.setattr(ps, "create_tables", boom)
    r = _init("--source", "example_news", "--type", "inferred")
    assert r.exit_code == 1 and "PRIVATE-INIT FAILED" in r.output and "synthetic" in r.output
    assert sorted(p.name for p in root.iterdir()) == [".locks"] and _receipts(receipts) == []


def test_an_unwritten_receipt_exits_1_and_says_the_store_was_made(host, monkeypatch):
    root, _ = host

    def no_receipt(rec):
        raise OSError("read-only file system (synthetic)")
    monkeypatch.setattr(C, "append_receipt", no_receipt)
    r = _init("--source", "example_news", "--type", "inferred")
    assert r.exit_code == 1, r.output
    assert "the receipt line was not written" in r.output and "the store above was made" in r.output
    assert (root / "example_news" / "store.db").is_file()
    assert "PRIVATE-INIT-RECEIPT" not in r.output


# =====================================================================================================================
# private-destroy (spec section 4; addendum 634 items 2(i), 2(l); addendum 642 item 3; #1114 items 2 and 13; critique
# F8, F18, F21). The systemctl runner is a fake (no unit exists in PR 1 and no systemctl runs in a test); the
# timers.target.wants folders are tmp folders.
# =====================================================================================================================


DAY = "2026-12-01"


class FakeSystemctl:
    """systemctl as the destroy reads it. `enabled`: what is-enabled prints for the source's timer; `active`: unit ->
    is-active's word (default inactive); `listing`/`list_rc`: list-units' output and exit; `cannot_run`: exit 127."""

    def __init__(self, enabled="not-found", active=None, listing="", list_rc=0, cannot_run=False):
        self.enabled, self.active = enabled, dict(active or {})
        self.listing, self.list_rc, self.cannot_run = listing, list_rc, cannot_run
        self.calls = []

    def __call__(self, argv):
        self.calls.append(list(argv))
        if self.cannot_run:
            return 127, "FileNotFoundError: [Errno 2] No such file or directory: 'systemctl'"
        verb = argv[1]
        if verb == "is-enabled":                    # non-zero for anything but enabled: the word is what counts
            return (0 if self.enabled.startswith("enabled") else 1), self.enabled + "\n"
        if verb == "is-active":
            word = self.active.get(argv[2], "inactive")
            return (0 if word == "active" else 3), word + "\n"
        if verb == "list-units":
            return self.list_rc, self.listing
        raise AssertionError(f"unexpected systemctl call {argv}")


@pytest.fixture
def dhost(host, monkeypatch, tmp_path):
    """The host fixture plus a fake systemctl (no unit, nothing listed) and empty tmp wants folders. Returns
    (root, receipts, the fake, the wants folder)."""
    root, receipts = host
    fake = FakeSystemctl()
    monkeypatch.setattr(pd, "systemctl_read", fake)
    wants = tmp_path / "timers.target.wants"
    monkeypatch.setattr(pd, "WANTS_DIRS", (str(wants), str(tmp_path / "run-wants-absent")))
    return root, receipts, fake, wants


def _destroy(*args):
    return CliRunner().invoke(cli.cli, ["private-destroy", *args])


def _ruling():
    return ("--ruling", "addendum 700 item 1")


def _broot():
    return Path(st.PRIVATE_BACKUP_DIR)


def _make(name, store_type="inferred"):
    r = _init("--source", name, "--type", store_type)
    assert r.exit_code == 0, r.output


def _claims(root, name, lineages):
    """Seed an inferred store: one observation and one claim per lineage entry (raw sqlite3, as a writer would)."""
    con = sqlite3.connect(root / name / "store.db", isolation_level=None)
    try:
        con.execute("INSERT INTO inferred_observations (tier, text, text_sha256, page_url, page_sha256, payload_path,"
                    " trim_version, fetched_at) VALUES ('inferred', 'x', ?, 'https://example.test/a', ?, ?, 't1', ?)",
                    ("t" * 64, "g" * 64, f"{name}/payloads/{DAY}/a.html", "2026-12-01T00:00:00Z"))
        for i, lin in enumerate(lineages):
            con.execute("INSERT INTO inferred_assertions (tier, call_id, kind, status_word, element, side, "
                        "provider_ids, claim, evidence, fetched_at, provider, model, prompt_file, prompt_sha256, "
                        "lineage, confidence) VALUES ('inferred', ?, 'inferred_starter', 'likely', "
                        "'nhl_starting_goalie', 'home', '{}', '{}', '[]', '2026-12-01T00:00:00Z', 'p', 'm', "
                        "'prompts/g.md', ?, ?, 0.6)", (f"c{i}", "s" * 64, lin))
    finally:
        con.close()


def _backups(name, days=(DAY,), loose=False):
    """A source's private backups (with sidecars) in its own folder, or loose at the top of the backups folder."""
    d = _broot() if loose else _folder(_broot() / name)
    made = []
    for day in days:
        f = d / f"{name}_{day}.db"
        f.write_bytes(b"x" * 50)
        (d / f"{name}_{day}.db.sha256").write_text("h  f\n")
        made += [f, d / f"{name}_{day}.db.sha256"]
    return made


def _files(root, name, tmp_path):
    """Payloads (one file and one link to a big file outside), a bench file, a receipt, a report and a stray entry."""
    src = root / name
    (src / "payloads" / DAY).mkdir(parents=True)
    (src / "payloads" / DAY / "a.html").write_bytes(b"p" * 100)
    big = tmp_path / "outside-big.bin"
    big.write_bytes(b"b" * 10_000)
    (src / "payloads" / DAY / "link.html").symlink_to(big)
    (src / "bench").mkdir()
    (src / "bench" / "run1.json").write_bytes(b"{}" * 10)
    (src / "receipts" / "r.jsonl").write_bytes(b"r" * 7)
    (src / "reports" / "an_element" / "a_lineage").mkdir(parents=True)
    (src / "reports" / "an_element" / "a_lineage" / f"{DAY}.json").write_bytes(b"d" * 11)
    (src / "notes.txt").write_bytes(b"n" * 3)
    return big


def _refused_destroy(r, *needles):
    assert r.exit_code == 2, r.output
    assert r.output.startswith("REFUSED: private-destroy"), r.output
    assert "Nothing was removed" in r.output or "Nothing was read or removed" in r.output, r.output
    for n in needles:
        assert n in r.output, r.output


def _kinds(receipts, kind="private-destroy"):
    return [x for x in _receipts(receipts) if x["kind"] == kind]


# --- the command's own shape ------------------------------------------------------------------------------------------

def test_destroy_takes_source_and_ruling_only_no_also_no_graph():
    """634 item 2(l): the --also list is not built; 2(i): no graph step. The options are exactly these two."""
    names = sorted(p.name for p in cli.cli.commands["private-destroy"].params)
    assert names == ["ruling", "source"]
    r = _destroy("--source", "x", "--ruling", "addendum 700 item 1", "--also", "logs/availability/x")
    assert r.exit_code == 2 and "No such option" in r.output and "--also" in r.output


# --- refusals: exit 2, nothing removed, no receipt ---------------------------------------------------------------------

@pytest.mark.parametrize("role", ["laptop", None])
def test_destroy_off_the_host_is_refused(dhost, monkeypatch, role):
    root, receipts, fake, _ = dhost
    _make("example_news")
    if role is None:
        monkeypatch.delenv(dp.ROLE_ENV, raising=False)
    else:
        monkeypatch.setenv(dp.ROLE_ENV, role)
    _refused_destroy(_destroy("--source", "example_news", *_ruling()), "runs on the host only")
    assert (root / "example_news" / "store.db").is_file() and _kinds(receipts) == [] and fake.calls == []


@pytest.mark.parametrize("ruling", ["", "   "])
def test_destroy_refuses_an_empty_ruling(dhost, ruling):
    root, receipts, fake, _ = dhost
    _make("example_news")
    _refused_destroy(_destroy("--source", "example_news", "--ruling", ruling), "--ruling is empty")
    assert (root / "example_news").is_dir() and _kinds(receipts) == [] and fake.calls == []


@pytest.mark.parametrize("name, needle", [("sports", "reserved"), ("a.b", "does not match"),
                                          ("../x", "does not match"), ("-x", "does not match")])
def test_destroy_refuses_a_bad_name(dhost, name, needle):
    _, receipts, _, _ = dhost
    _refused_destroy(_destroy("--source", name, *_ruling()), needle)
    assert _kinds(receipts) == []


def test_destroy_refuses_when_sp_private_dir_is_unset(dhost, monkeypatch):
    _, receipts, _, _ = dhost
    monkeypatch.delenv("SP_PRIVATE_DIR")
    _refused_destroy(_destroy("--source", "example_news", *_ruling()), "SP_PRIVATE_DIR is unset")
    assert _kinds(receipts) == []


def test_destroy_refuses_an_absent_source_or_store(dhost):
    root, receipts, _, _ = dhost
    _refused_destroy(_destroy("--source", "example_news", *_ruling()), "does not exist")
    _folder(root / "half_made")
    _refused_destroy(_destroy("--source", "half_made", *_ruling()), "is not a store file")
    assert (root / "half_made").is_dir() and _kinds(receipts) == []


def test_destroy_refuses_a_symlinked_source(dhost, tmp_path):
    root, receipts, _, _ = dhost
    target = _folder(tmp_path / "elsewhere")
    (target / "store.db").write_bytes(b"")
    (root / "example_news").symlink_to(target)
    _refused_destroy(_destroy("--source", "example_news", *_ruling()), "is a symlink")
    assert (target / "store.db").exists() and _kinds(receipts) == []


def test_destroy_refuses_an_unreadable_type(dhost):
    root, receipts, _, _ = dhost
    _folder(root / "example_news")
    (root / "example_news" / "store.db").write_bytes(b"not a database")
    _refused_destroy(_destroy("--source", "example_news", *_ruling()), "no readable type")
    assert (root / "example_news" / "store.db").exists() and _kinds(receipts) == []


def test_destroy_runs_on_a_store_left_by_a_crash_inside_a_commit(dhost, crash_inside_a_commit):
    """375 item 2(i): "on an objection the source is unplugged and its rows destroyed". A crash's journal, which no
    read-only opening can roll back, is no unreadable type."""
    root = dhost[0]
    _make("example_news")
    crash_inside_a_commit(root / "example_news" / "store.db")
    r = _destroy("--source", "example_news", *_ruling())
    assert r.exit_code == 0, r.output
    assert not (root / "example_news").exists()


def test_destroy_refuses_while_the_source_lock_is_held(dhost):
    root, receipts, _, _ = dhost
    _make("example_news")
    _backups("example_news")
    with st.source_lock("example_news"):
        _refused_destroy(_destroy("--source", "example_news", *_ruling()), "is held by another process")
    assert (root / "example_news" / "store.db").is_file() and (_broot() / "example_news").is_dir()
    assert _kinds(receipts) == []



def test_destroy_refuses_a_lock_file_that_cannot_be_opened_and_removes_nothing(dhost, tmp_path):
    """A linked lock file (ELOOP under O_NOFOLLOW) is a refusal, exit 2: never an OSError's exit 1, the code that says
    "destroyed, receipt not written" (review finding)."""
    root, receipts, _, _ = dhost
    _make("example_news")
    _backups("example_news")
    lock = root / ".locks" / "example_news.lock"
    if lock.exists():
        lock.unlink()
    (tmp_path / "lock-target").write_text("")
    lock.symlink_to(tmp_path / "lock-target")
    _refused_destroy(_destroy("--source", "example_news", *_ruling()), "cannot be opened")
    assert (root / "example_news" / "store.db").is_file() and (_broot() / "example_news").is_dir()
    assert _kinds(receipts) == []


def test_an_oserror_before_the_removal_is_a_refusal(dhost, monkeypatch):
    root, receipts, _, _ = dhost
    _make("example_news")

    def boom(*a, **k):
        raise PermissionError("synthetic: before the removal")
    monkeypatch.setattr(pd, "check_units", boom)
    r = _destroy("--source", "example_news", *_ruling())
    _refused_destroy(r, "PermissionError", "synthetic: before the removal")
    assert (root / "example_news" / "store.db").is_file() and _kinds(receipts) == []


def test_destroy_refuses_a_symlinked_backups_folder_and_leaves_the_store(dhost, tmp_path):
    """PRIVATE_BACKUP_DIR/<source> as a link (backup_source_dir): refused before anything is removed; the store and
    the link's target are untouched (review finding: plan section 4, each refusal has a test)."""
    root, receipts, _, _ = dhost
    _make("example_news")
    target = _folder(tmp_path / "backups-elsewhere")
    (target / f"example_news_{DAY}.db").write_bytes(b"x")
    (_broot() / "example_news").symlink_to(target, target_is_directory=True)
    _refused_destroy(_destroy("--source", "example_news", *_ruling()), "is a symlink")
    assert (root / "example_news" / "store.db").is_file() and (target / f"example_news_{DAY}.db").is_file()
    assert (_broot() / "example_news").is_symlink() and _kinds(receipts) == []

# --- the units, by the word (critique F8) ------------------------------------------------------------------------------

@pytest.mark.parametrize("word", ["enabled", "enabled-runtime", "linked", "static", "indirect", "alias"])
def test_destroy_refuses_while_the_source_timer_may_start(dhost, word):
    root, receipts, fake, _ = dhost
    _make("example_news")
    fake.enabled = word
    _refused_destroy(_destroy("--source", "example_news", *_ruling()),
                     f"sp-inferred@example_news.timer is {word}")
    assert (root / "example_news").is_dir() and _kinds(receipts) == []


@pytest.mark.parametrize("unit", ["sp-inferred@example_news.service", "sp-inferred@example_news.timer"])
@pytest.mark.parametrize("word", ["active", "activating", "deactivating", "reloading"])
def test_destroy_refuses_while_the_source_unit_is_running(dhost, unit, word):
    root, receipts, fake, _ = dhost
    _make("example_news")
    fake.active[unit] = word
    _refused_destroy(_destroy("--source", "example_news", *_ruling()), f"{unit} is {word}")
    assert (root / "example_news").is_dir() and _kinds(receipts) == []


@pytest.mark.parametrize("enabled_out", [
    "not-found",                                   # systemd's word for a unit that does not exist (PR 1 ships none)
    "disabled",
    "masked",
    # an older systemd: no word, the error line, exit 1
    "Failed to get unit file state for sp-inferred@example_news.timer: No such file or directory",
])
@pytest.mark.parametrize("active_word", ["inactive", "failed", "unknown"])
def test_not_found_or_disabled_and_not_running_lets_the_destroy_run(dhost, enabled_out, active_word):
    """A non-zero exit with a not-found answer is a definite 'not enabled' (critique F8): before PR 2 ships the unit,
    every destroy would otherwise refuse."""
    root, receipts, fake, _ = dhost
    _make("example_news")
    fake.enabled = enabled_out
    fake.active = {"sp-inferred@example_news.service": active_word, "sp-inferred@example_news.timer": active_word}
    r = _destroy("--source", "example_news", *_ruling())
    assert r.exit_code == 0, r.output
    assert not (root / "example_news").exists() and len(_kinds(receipts)) == 1
    assert ["systemctl", "is-enabled", "sp-inferred@example_news.timer"] in fake.calls


@pytest.mark.parametrize("enabled, active, needle", [
    ("", "inactive", "not a word it documents"),
    ("bad", "inactive", "not a word it documents"),
    ("Failed to connect to bus: No such file or directory", "inactive", "not a word it documents"),
    ("not-found", "", "not a word it documents"),
    ("not-found", "maybe", "not a word it documents"),
])
def test_an_unreadable_systemctl_answer_refuses(dhost, enabled, active, needle):
    root, receipts, fake, _ = dhost
    _make("example_news")
    fake.enabled = enabled
    fake.active = {"sp-inferred@example_news.service": active}
    _refused_destroy(_destroy("--source", "example_news", *_ruling()), needle, "law 4")
    assert (root / "example_news").is_dir() and _kinds(receipts) == []


def test_a_systemctl_that_cannot_run_refuses(dhost):
    root, receipts, fake, _ = dhost
    _make("example_news")
    fake.cannot_run = True
    _refused_destroy(_destroy("--source", "example_news", *_ruling()), "could not run", "law 4")
    assert (root / "example_news").is_dir() and _kinds(receipts) == []


def test_the_ledger_refuses_while_any_domain_timer_is_enabled(dhost):
    root, receipts, _fake, wants = dhost
    _make("inferred_calls", "ledger")
    _folder(wants)
    (wants / "sp-inferred@other_news.timer").symlink_to("/etc/systemd/system/sp-inferred@.timer")
    _refused_destroy(_destroy("--source", "inferred_calls", *_ruling()), "an sp-inferred@ timer is enabled",
                     "sp-inferred@other_news.timer")
    assert (root / "inferred_calls").is_dir() and _kinds(receipts) == []


@pytest.mark.parametrize("row", [
    "sp-inferred@other_news.service loaded active running Inferred reader other_news",
    "sp-inferred@other_news.service loaded activating start Inferred reader other_news",
    "sp-inferred@other_news.timer loaded active waiting Inferred reader timer other_news",
])
def test_the_ledger_refuses_while_any_domain_unit_is_running(dhost, row):
    root, receipts, fake, _ = dhost
    _make("inferred_calls", "ledger")
    fake.listing = row + "\n"
    _refused_destroy(_destroy("--source", "inferred_calls", *_ruling()), "sp-inferred@ units are running")
    assert (root / "inferred_calls").is_dir() and _kinds(receipts) == []


@pytest.mark.parametrize("listing, list_rc, needle", [
    ("garbage\n", 0, "cannot be read"),
    ("sp-chain@x.service loaded active running x\n", 0, "cannot be read"),
    ("sp-inferred@a.service loaded weird dead a\n", 0, "not a word it documents"),
    ("", 1, "exit 1"),
])
def test_the_ledger_refuses_an_unreadable_listing(dhost, listing, list_rc, needle):
    root, receipts, fake, _ = dhost
    _make("inferred_calls", "ledger")
    fake.listing, fake.list_rc = listing, list_rc
    _refused_destroy(_destroy("--source", "inferred_calls", *_ruling()), needle)
    assert (root / "inferred_calls").is_dir() and _kinds(receipts) == []


@pytest.mark.parametrize("listing", [
    "",                                            # the zero-row listing: no sp-inferred@ unit loaded
    ("● sp-inferred@old.service not-found inactive dead sp-inferred@old.service\n"
    "sp-inferred@x.timer loaded inactive dead Inferred reader timer x\n"
    "sp-inferred@x.service loaded failed failed Inferred reader x\n"),
])
def test_the_ledger_destroy_runs_with_no_unit_running_or_enabled(dhost, listing):
    root, receipts, fake, wants = dhost
    _make("inferred_calls", "ledger")
    _folder(wants)
    (wants / "sp-backup.timer").symlink_to("/etc/systemd/system/sp-backup.timer")   # not an sp-inferred@ timer
    fake.listing = listing
    _backups("inferred_calls")
    r = _destroy("--source", "inferred_calls", *_ruling())
    assert r.exit_code == 0, r.output
    assert not (root / "inferred_calls").exists() and not (_broot() / "inferred_calls").exists()
    rec = _kinds(receipts)[-1]
    assert rec["type"] == "ledger" and rec["lineages"] is None
    assert rec["rows"] == {"inferred_calls": 0, "private_migrations": len(st.migrate_files()), "private_store": 1}
    assert "claims per lineage: n/a (type ledger holds no claim)" in r.output
    assert ["systemctl", "is-enabled"] not in [c[:2] for c in fake.calls]       # the ledger reads the listing


def test_a_wants_folder_that_cannot_be_read_refuses(dhost, monkeypatch, tmp_path):
    root, receipts, _fake, _ = dhost
    _make("inferred_calls", "ledger")
    not_a_folder = tmp_path / "wants-is-a-file"
    not_a_folder.write_text("x")
    monkeypatch.setattr(pd, "WANTS_DIRS", (str(not_a_folder),))
    _refused_destroy(_destroy("--source", "inferred_calls", *_ruling()), "cannot be read", "law 4")
    assert (root / "inferred_calls").is_dir() and _kinds(receipts) == []


def test_no_graph_step_and_no_rebuild_lock():
    """634 item 2(i): no graph step, no rebuild lock and no graph file check in the pilot."""
    import inspect
    src = inspect.getsource(pd)
    code = "\n".join(ln for ln in src.splitlines() if not ln.lstrip().startswith("#"))
    body = code.split('"""', 2)[2]                 # past the module docstring, which says why
    assert "rebuild" not in body and ".rebuild.lock" not in body and "graph/" not in body


@pytest.mark.parametrize("source,stype", [("example_news", "inferred"), ("inferred_calls", "ledger")])
@pytest.mark.parametrize("word", ["active", "activating", "deactivating", "reloading"])
def test_destroy_refuses_while_the_graph_unit_is_active(dhost, source, stype, word):
    """Spec 4: "It also refuses while `sp-availability-graph.service` is active." Kept for both types."""
    root, receipts, fake, _ = dhost
    _make(source, stype)
    fake.active["sp-availability-graph.service"] = word
    _refused_destroy(_destroy("--source", source, *_ruling()), "sp-availability-graph.service")
    assert (root / source).is_dir() and _kinds(receipts) == []
    assert ["systemctl", "is-active", "sp-availability-graph.service"] in fake.calls


@pytest.mark.parametrize("source,stype", [("example_news", "inferred"), ("inferred_calls", "ledger")])
def test_destroy_reads_the_graph_unit_and_runs_when_it_is_inactive(dhost, source, stype):
    root, receipts, fake, _ = dhost
    _make(source, stype)
    r = _destroy("--source", source, *_ruling())
    assert r.exit_code == 0, r.output
    assert "sp-availability-graph.service: inactive" in r.output
    assert not (root / source).exists() and len(_kinds(receipts)) == 1


# --- a destroy that runs -----------------------------------------------------------------------------------------------

def test_destroy_prints_then_removes_checks_and_receipts(dhost, tmp_path):
    root, receipts, _fake, _ = dhost
    _make("example_news")
    _make("example_news_bar")
    _claims(root, "example_news", ["L1", "L1", "L2"])
    big = _files(root, "example_news", tmp_path)
    mine = _backups("example_news", days=("2026-11-30", DAY))
    theirs = _backups("example_news_bar")
    db = root / "example_news" / "store.db"
    sha = hashlib.sha256(db.read_bytes()).hexdigest()
    link_bytes = os.lstat(root / "example_news" / "payloads" / DAY / "link.html").st_size
    backup_bytes = sum(os.lstat(p).st_size for p in mine)

    r = _destroy("--source", "example_news", *_ruling())
    assert r.exit_code == 0, r.output
    out = r.output
    # printed first, the console only
    assert f"sha256 {sha}" in out
    assert "inferred_assertions 3" in out and "inferred_observations 1" in out and "private_store 1" in out
    assert "claims per lineage: L1 2, L2 1" in out
    assert f"payloads/: 2 files, {100 + link_bytes} bytes" in out           # lstat: the link's own size (F21)
    assert "bench/: 1 files, 20 bytes: run1.json" in out
    assert "receipts/: 1 files, 7 bytes: r.jsonl" in out
    assert f"reports/: 1 files, 11 bytes: an_element/a_lineage/{DAY}.json" in out
    assert "other entries under example_news/: 1, 3 bytes: notes.txt" in out
    assert "example_news/example_news_2026-11-30.db" in out and f"example_news/example_news_{DAY}.db.sha256" in out
    assert out.index("claims per lineage") < out.index("REMOVING")
    assert out.index("private backups") < out.index("REMOVING") < out.index("✓ check")

    # removed: the folder and its backups; kept: the other source, the link's target, the lock file
    assert not (root / "example_news").exists() and not (_broot() / "example_news").exists()
    assert not any(p.exists() for p in mine)
    assert all(p.exists() for p in theirs) and (root / "example_news_bar" / "store.db").is_file()
    assert big.read_bytes() == b"b" * 10_000
    assert (root / ".locks" / "example_news.lock").exists()

    recs = _kinds(receipts)
    assert len(recs) == 1
    rec = recs[0]
    body = {
        "kind": "private-destroy", "source": "example_news", "type": "inferred",
        "rows": {"inferred_assertions": 3, "inferred_call_inputs": 0, "inferred_observations": 1,
                 "private_migrations": len(st.migrate_files()), "private_store": 1},
        "lineages": {"L1": 2, "L2": 1},
        "payloads": {"files": 2, "bytes": 100 + link_bytes},
        "bench": {"files": 1, "bytes": 20},
        "receipts": {"files": 1, "bytes": 7},
        "reports": {"files": 1, "bytes": 11},
        "backups": {"files": 4, "bytes": backup_bytes},
        "ruling": "addendum 700 item 1",
    }
    assert {k: rec[k] for k in body} == body       # beside what append_receipt adds (ts, host, release, ...)
    assert "graph" not in rec and "also" not in rec
    assert out.rstrip().splitlines()[-1] == "PRIVATE-DESTROY-RECEIPT " + json.dumps(body, sort_keys=True)


def test_a_store_with_no_claim_prints_none(dhost):
    _, receipts, _, _ = dhost
    _make("example_news")
    r = _destroy("--source", "example_news", *_ruling())
    assert r.exit_code == 0, r.output
    assert "claims per lineage: none (no claim stored)" in r.output
    rec = _kinds(receipts)[-1]
    assert rec["lineages"] == {} and rec["backups"] == {"files": 0, "bytes": 0}
    assert rec["bench"] == {"files": 0, "bytes": 0} and rec["payloads"] == {"files": 0, "bytes": 0}


def test_a_loose_backup_of_the_source_is_printed_and_removed_and_foo_bar_is_left(dhost):
    """#1114 item 13: `foo`'s pattern never reaches `foo_bar`'s files, wherever they lie."""
    _, receipts, _, _ = dhost
    _make("foo")
    loose = _backups("foo", loose=True)
    partial = _broot() / f"foo_{DAY}.db.partial"
    partial.write_bytes(b"p")
    bar_loose = _backups("foo_bar", loose=True)
    r = _destroy("--source", "foo", *_ruling())
    assert r.exit_code == 0, r.output
    assert f"foo_{DAY}.db.partial" in r.output and "loose file(s)" in r.output
    assert not any(p.exists() for p in loose) and not partial.exists()
    assert all(p.exists() for p in bar_loose)
    assert _kinds(receipts)[-1]["backups"]["files"] == 3


def test_destroy_prints_everything_before_the_first_removal(dhost, monkeypatch, tmp_path):
    root, _, _, _ = dhost
    _make("example_news")
    _claims(root, "example_news", ["L1"])
    _files(root, "example_news", tmp_path)
    _backups("example_news")
    lines, seen = [], []
    real = pd._remove_tree

    def spy(p):
        seen.append((str(p), list(lines)))
        real(p)
    monkeypatch.setattr(pd, "_remove_tree", spy)
    rc = pd.run("example_news", "addendum 700 item 1", write_receipt=C.append_receipt, echo=lines.append)
    assert rc == 0, lines
    first_path, printed = seen[0]
    assert first_path == str(root / "example_news")
    text_ = "\n".join(printed)
    for needle in ("rows by table", "claims per lineage: L1 1", "payloads/", "bench/", "receipts/",
                   "other entries", "private backups", "REMOVING"):
        assert needle in text_, text_
    assert not any(ln.startswith("PRIVATE-DESTROY-RECEIPT") for ln in printed)


def test_a_failed_check_exits_2_and_writes_no_receipt(dhost, monkeypatch):
    root, receipts, _, _ = dhost
    _make("example_news")
    _backups("example_news")
    monkeypatch.setattr(pd, "_remove_tree", lambda p: None)          # the removal silently does nothing
    r = _destroy("--source", "example_news", *_ruling())
    assert r.exit_code == 2, r.output
    assert "PRIVATE-DESTROY CHECK FAILED" in r.output and "No receipt was written" in r.output
    assert str(root / "example_news") in r.output
    assert _kinds(receipts) == [] and "PRIVATE-DESTROY-RECEIPT" not in r.output


def test_a_backup_of_the_source_in_another_folder_fails_the_check(dhost):
    """The check reads the whole backups folder: a file of the source's pattern left anywhere fails it."""
    _root, receipts, _, _ = dhost
    _make("foo")
    stray = _folder(_broot() / "foo_bar") / f"foo_{DAY}.db"
    stray.write_bytes(b"s")
    r = _destroy("--source", "foo", *_ruling())
    assert r.exit_code == 2 and "PRIVATE-DESTROY CHECK FAILED" in r.output and str(stray) in r.output
    assert stray.exists() and _kinds(receipts) == []


def test_a_folder_the_check_cannot_read_fails_it(dhost, monkeypatch):
    """The check claims only what it read (law 4): a folder under the backups folder that the walk cannot read fails
    the check, exit 2, no receipt, named as not read (os.walk drops the error without onerror; review nit). Root
    ignores modes, so the read error is made by a patched scandir."""
    _root, receipts, _, _ = dhost
    _make("foo")
    other = _folder(_broot() / "other")
    (other / f"foo_{DAY}.db").write_bytes(b"s")
    real = os.scandir

    def scandir(path="."):                       # rmtree passes a descriptor: only a path is compared
        if not isinstance(path, int) and os.fspath(path) == str(other):
            raise PermissionError(13, "Permission denied", str(other))
        return real(path)
    monkeypatch.setattr(os, "scandir", scandir)
    r = _destroy("--source", "foo", *_ruling())
    assert r.exit_code == 2 and "PRIVATE-DESTROY CHECK FAILED" in r.output, r.output
    assert f"{other} (not read: PermissionError" in r.output and "No receipt was written" in r.output
    assert _kinds(receipts) == []

def test_a_removal_error_fails_the_check(dhost, monkeypatch):
    _root, receipts, _, _ = dhost
    _make("example_news")

    def boom(p):
        raise PermissionError("synthetic")
    monkeypatch.setattr(pd, "_remove_tree", boom)
    r = _destroy("--source", "example_news", *_ruling())
    assert r.exit_code == 2 and "removal failed" in r.output and "synthetic" in r.output
    assert _kinds(receipts) == []


def test_an_unwritten_destroy_receipt_exits_1_and_says_it_was_destroyed(dhost, monkeypatch):
    root, _, _, _ = dhost
    _make("example_news")

    def no_receipt(rec):
        raise OSError("read-only file system (synthetic)")
    monkeypatch.setattr(C, "append_receipt", no_receipt)
    r = _destroy("--source", "example_news", *_ruling())
    assert r.exit_code == 1, r.output
    assert "the receipt line was not written" in r.output and "WAS destroyed" in r.output
    assert not (root / "example_news").exists() and "PRIVATE-DESTROY-RECEIPT" not in r.output


def test_a_destroyed_source_can_be_made_again(dhost):
    """The lock file stays behind and holds nothing: a new private-init of the name works."""
    root, _, _, _ = dhost
    _make("example_news")
    assert _destroy("--source", "example_news", *_ruling()).exit_code == 0
    _make("example_news")
    assert (root / "example_news" / "store.db").is_file()
