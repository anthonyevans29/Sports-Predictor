#!/usr/bin/env python3
"""The one sanctioned move (H0 section 5), as three receipted steps.

Manifest (H0-15, ruled 2026-09-27): the .backup DB, .env, the current exports/,
and the receipts log. Nothing else — the repo travels via git.

  LAPTOP  sp_migrate.py pack    --out /tmp/sp_pack_<stamp>
          .backup of the live DB (never cp), integrity_check, sha256 of every
          file, row counts for EVERY table (enumerated from sqlite_master —
          law 1), git sha -> MANIFEST.json. Refuses an --out under data/.
          The inferred layer's private files never travel (docs/specs/
          inferred-layer.md section 1; ARCHITECT 2026-12-03, addendum 634
          item 5): exports/inferred/** is left out, and an --out, or an
          export whose resolved path is, inside a private folder is refused
          before anything is made (private_dirs(), refuse_private()).
  (transfer the pack directory over the tailnet only: scp -r)
  HOST    sp_migrate.py verify  --pack <dir>
          every sha256 re-computed = manifest; integrity ok; every table
          count = manifest. PASS/FAIL receipt. Ties/partials are FAIL.
  HOST    sp_migrate.py install --pack <dir> [--replace]
          verify again, then place: sports.db -> data/sports.db (refused if
          one exists, unless --replace moves it aside as data/rehearsal_<ts>.db),
          env -> .env (0600), exports/* -> exports/, receipts -> a separate
          receipts.<source-host>.jsonl beside the host log (logs never merge).
          Re-verifies the installed DB (sha + counts) and receipts the result.
"""
from __future__ import annotations

import argparse
import json
import os
import shutil
import sqlite3
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import sp_common as c  # noqa: E402

DB, ENV, EXPORTS, RECEIPTS, MANIFEST = "sports.db", "env", "exports", "receipts.jsonl", "MANIFEST.json"

# The inferred layer (spec section 1 and section 8): exports/inferred/ holds what the private layer renders, and the
# pack leaves it out whole. The two private folders are src/private/store.py's RULED_PRIVATE_DIR and
# PRIVATE_BACKUP_DIR (a test pins them equal), copied here so this module stays stdlib-only (sp_cutover imports it).
# Read at call time, so a test can point them at a tmp folder.
INFERRED = "inferred"
PRIVATE_DIR_RULED = "/var/lib/sports-predictor/private"
PRIVATE_BACKUP_DIR = "/var/backups/sports-predictor-private"


def private_dirs() -> list[Path]:
    """The folders a pack never writes into or reads from, resolved: SP_PRIVATE_DIR as set (environment, host.env or
    the checkout's .env), the ruled folder whether or not it is set (the constant fallback when unset), and the
    private backups folder."""
    out = [PRIVATE_DIR_RULED, PRIVATE_BACKUP_DIR]
    v = (c.setting("SP_PRIVATE_DIR") or "").strip()
    if v:
        out.insert(0, v)
    return [Path(os.path.realpath(p)) for p in out]


def refuse_private(target: Path, what: str) -> None:
    """SystemExit when `target`, resolved (so a symlink is judged by where it points), is a private folder or inside
    one. By path components, never a string prefix (PR 1 critique F4)."""
    t = Path(os.path.realpath(target))
    for d in private_dirs():
        if t == d or d in t.parents:
            raise SystemExit(f"✗ REFUSED: {what} {target} resolves to {t}, inside the private folder {d} "
                             "(inferred layer, spec section 1: a pack never carries a private file).")


def export_files(exp: Path) -> tuple[list[Path], list[Path]]:
    """(the export files the pack copies, the files left out under exports/inferred/). Every kept file's resolved path
    is checked first: one that lands in a private folder (a symlink there, or a linked folder above it) refuses the
    whole pack before anything is written."""
    keep, left = [], []
    for p in sorted(exp.rglob("*")):
        rel = p.relative_to(exp)
        if rel.parts[0] == INFERRED:
            if p.is_file():
                left.append(p)
            continue
        if p.is_file():
            refuse_private(p, "the export")
            keep.append(p)
    return keep, left


def pack(out: Path) -> int:
    c.refuse_under_data(out)
    refuse_private(out, "--out")
    exp = c.REPO / "exports"
    exp_files, left_out = export_files(exp) if exp.is_dir() else ([], [])     # refuses before anything is made
    if out.exists() and any(out.iterdir()):
        raise SystemExit(f"✗ {out} exists and is not empty.")
    out.mkdir(parents=True, exist_ok=True)
    os.chmod(out, 0o700)
    src = c.db_path()
    with c.db_lock():
        s, d = c.ro_connect(src), sqlite3.connect(out / DB)
        try:
            s.backup(d)
        finally:
            d.close()
            s.close()
    os.chmod(out / DB, 0o600)
    integ = c.copy_integrity(out / DB)          # the pack's copy, immutable: nothing beside it (addendum 73 item 4)
    if integ != "ok":
        raise SystemExit(f"✗ integrity_check on the copy: {integ}")
    files = {DB: c.sha256_file(out / DB)}
    envp = c.REPO / ".env"
    if envp.exists():
        shutil.copyfile(envp, out / ENV)
        os.chmod(out / ENV, 0o600)
        files[ENV] = c.sha256_file(out / ENV)
    for p in exp_files:
        rel = Path(EXPORTS) / p.relative_to(exp)
        (out / rel).parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(p, out / rel)
        files[str(rel)] = c.sha256_file(out / rel)
    rp = c.receipts_path()
    if rp.exists():
        shutil.copyfile(rp, out / RECEIPTS)
        files[RECEIPTS] = c.sha256_file(out / RECEIPTS)
    man = {"created": c.iso(), "source_host": c.host_name(), "git_sha": c.git_sha(),
           "integrity": integ, "files": files, "counts": c.table_counts(out / DB, copy=True),
           "absent": [n for n in (ENV, EXPORTS, RECEIPTS)
                      if not any(k == n or k.startswith(n + "/") for k in files)]}
    (out / MANIFEST).write_text(json.dumps(man, indent=1, sort_keys=True))
    rec = c.append_receipt({"kind": "migrate", "step": "pack", "exit": 0, "pack": str(out),
                            "db_sha256": files[DB], "n_files": len(files),
                            "n_tables": len(man["counts"]), "absent": man["absent"]})
    print(f"✓ PACK {out}: S1(db sha256)={files[DB]}\n  integrity={integ}  files={len(files)}  "
          f"tables={len(man['counts'])}  absent={man['absent'] or 'none'}  git={man['git_sha']}")
    if left_out:
        print(f"  left out: {len(left_out)} file(s) under {EXPORTS}/{INFERRED}/ (the inferred layer, never packed)")
    for t, n in man["counts"].items():
        print(f"  R1 {t:32s} {n}")
    return 0 if rec else 1


def _verify(pk: Path, db_override: Path | None = None) -> tuple[bool, list[str], dict]:
    man = json.loads((pk / MANIFEST).read_text())
    problems = []
    for rel, sha in man["files"].items():
        p = db_override if (rel == DB and db_override) else pk / rel
        if not p.exists():
            problems.append(f"missing {rel}")
        elif c.sha256_file(p) != sha:
            problems.append(f"sha256 mismatch {rel}")
    dbp = db_override or pk / DB
    # addendum 73 item 4: the pack's own copy is opened immutable; an override is the installed DB, the live one from
    # then on, and stays mode=ro (#340)
    copy = db_override is None
    integ = (c.copy_integrity(dbp) if copy else c.integrity(dbp)) if dbp.exists() else "missing"
    if integ != "ok":
        problems.append(f"integrity {integ}")
    counts = c.table_counts(dbp, copy=copy) if dbp.exists() else {}
    for t in sorted(set(man["counts"]) | set(counts)):
        if man["counts"].get(t) != counts.get(t) or counts.get(t) is None:
            problems.append(f"count {t}: R1={man['counts'].get(t)} R2={counts.get(t)}")
    return not problems, problems, {"man": man, "counts": counts, "integrity": integ}


def verify(pk: Path, step: str = "verify", db_override: Path | None = None) -> int:
    ok, problems, info = _verify(pk, db_override)
    c.append_receipt({"kind": "migrate", "step": step, "exit": 0 if ok else 1, "pack": str(pk),
                      "db_sha256": info["man"]["files"].get(DB), "problems": problems[:20]})
    print(f"{'✓ PASS' if ok else '✗ FAIL'} {step}: S2 {'=' if ok else '?'} S1 "
          f"({info['man']['files'].get(DB)}) integrity={info['integrity']} "
          f"tables={len(info['counts'])}")
    for t, n in info["counts"].items():
        print(f"  R2 {t:32s} {n}   (R1 {info['man']['counts'].get(t)})")
    for p in problems:
        print(f"  ✗ {p}")
    return 0 if ok else 1


def pack_env_problem(pk: Path) -> str | None:
    """The host resolves the DB through the pack's .env, so its DATABASE_URL
    must be checkout-relative. Returns the refusal text, or None when fine.
    (Shared with sp_cutover.py preflight, which must refuse BEFORE pausing.)"""
    if not (pk / ENV).exists():
        return None
    url = c.parse_env_file(pk / ENV).get("DATABASE_URL", "sqlite:///./data/sports.db")
    if not url.startswith("sqlite:///./"):
        return (f"the pack's .env DATABASE_URL is {url!r} — refusing; on the host it "
                f"must be sqlite:///./data/sports.db (edit the pack's env, re-run).")
    return None


def install(pk: Path, replace: bool) -> int:
    if verify(pk) != 0:
        return 1
    man = json.loads((pk / MANIFEST).read_text())
    if (pk / ENV).exists():  # the host resolves the DB through the pack's .env
        problem = pack_env_problem(pk)
        if problem:
            raise SystemExit(f"✗ {problem}")
        os.environ.pop("DATABASE_URL", None)
        c._DOTENV_CACHE = c.parse_env_file(pk / ENV)
    target = c.db_path()
    stamp = c.utc_now().strftime("%Y%m%dT%H%M%SZ")
    target.parent.mkdir(parents=True, exist_ok=True)
    os.chmod(target.parent, 0o700)
    if target.exists():
        if not replace:
            raise SystemExit(f"✗ {target} exists — refusing (cutover: pass --replace to move the "
                             f"rehearsal DB aside).")
        for suf in ("", "-wal", "-shm"):
            q = Path(str(target) + suf)
            if q.exists():
                q.rename(target.with_name(f"rehearsal_{stamp}.db{suf}"))
    shutil.copyfile(pk / DB, target)
    os.chmod(target, 0o600)
    if (pk / ENV).exists():
        envp = c.REPO / ".env"
        if envp.exists() and c.sha256_file(envp) != man["files"][ENV] and not replace:
            raise SystemExit("✗ .env exists and differs — pass --replace.")
        shutil.copyfile(pk / ENV, envp)
        os.chmod(envp, 0o600)
    for rel in man["files"]:
        if rel.startswith(EXPORTS + "/"):
            dst = c.REPO / rel
            dst.parent.mkdir(parents=True, exist_ok=True)
            if dst.exists() and c.sha256_file(dst) != man["files"][rel] and not replace:
                raise SystemExit(f"✗ {rel} exists and differs — pass --replace.")
            shutil.copy2(pk / rel, dst)
    if (pk / RECEIPTS).exists():
        dst = c.receipts_path().with_name(f"receipts.{man['source_host']}.{stamp}.jsonl")
        dst.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(pk / RECEIPTS, dst)
    return verify(pk, step="install", db_override=target)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="H0 sanctioned migration (pack / verify / install).")
    sub = ap.add_subparsers(dest="cmd", required=True)
    p1 = sub.add_parser("pack")
    p1.add_argument("--out", required=True, type=Path)
    for name in ("verify", "install"):
        p = sub.add_parser(name)
        p.add_argument("--pack", required=True, type=Path)
        if name == "install":
            p.add_argument("--replace", action="store_true")
    a = ap.parse_args(argv)
    c.load_host_env()
    if a.cmd == "pack":
        return pack(a.out)
    if a.cmd == "verify":
        return verify(a.pack)
    return install(a.pack, a.replace)


if __name__ == "__main__":
    sys.exit(main())
