"""THE PRIVATE STORE'S COMMANDS (inferred-layer PR 1; addendum 634 items 2(a), 2(l) and 5; docs/specs/inferred-layer.md
sections 1 and 1.4; #1114 items 5 and 12; plan section 5, tests/test_private_cli.py).

Synthetic only: SP_PRIVATE_DIR and the private backups folder are tmp folders (0700), the receipts log is a tmp file
(SP_RECEIPTS), no host.env and no checkout .env is read, and nothing under data/ is created. The machine's role is set
in the environment per test (conftest pins laptop; the host's commands need host).

private-init: every refusal exits 2 with one REFUSED line and makes nothing (not the host, SP_PRIVATE_DIR unset, absent
or not 0700, a bad or reserved name, the ledger name with another type, type api, an existing source, a held lock); a
made source is 0700 with payloads/ and receipts/ 0700 and store.db 0600, holds its type's tables only, records every
root migrate_private_*.py with how='init', and appends one private-init receipt whose sha256 is the file's."""
import hashlib
import json
import os
import sqlite3
import stat
from pathlib import Path

import pytest
from click.testing import CliRunner

import cli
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
