"""THE MASKING LINES (inferred-layer PR 1; addendum 634 items 2(l) and 5; ARCHITECT 2026-12-03, addendum 642 item 3 Q1,
which rules the line's form): "(b), InaccessiblePaths with the dash, so a unit starts whether or not the folders exist
yet, with the test that pins the line on each unit. This changes 634 item 2(l)'s form of that line and nothing else of
it."

Every sp unit that does not need the live private stores carries its own line
`InaccessiblePaths=-/var/lib/sports-predictor/private -/var/backups/sports-predictor-private`. Three exceptions, by what
each unit needs: sp-backup (it reads the stores, takes their locks and writes their backups) and sp-inferred@ (it writes
them) have no line, and sp-backup-prune (it reads the private backups for the private prune) masks the stores only.
The graph unit keeps its data/ TemporaryFileSystem line unchanged (tests/test_availability_graph.py pins it) and carries
the two-path line too. No TemporaryFileSystem names a private folder anywhere. Reads the unit files only; no unit is
started."""
import re
from pathlib import Path

from src.private import store
from src.private.ledger import CALLS_NAME, TOKENS_NAME

ROOT = Path(__file__).resolve().parent.parent
SYSTEMD = ROOT / "deploy" / "hosting" / "systemd"

STORES = "-" + store.RULED_PRIVATE_DIR
BACKUPS = "-" + store.PRIVATE_BACKUP_DIR
BOTH_LINE = f"InaccessiblePaths={STORES} {BACKUPS}"
STORES_LINE = f"InaccessiblePaths={STORES}"

# The units that see something private, by what each needs (642 item 3 Q1). Every other sp unit masks both folders.
# 634 item 2(l) rules the line for "every sp unit that does not need the live stores"; the reader is the unit that
# writes them (PR 2, 634 item 5).
NO_LINE = {"sp-backup.service",                    # reads the stores, takes .locks/, writes the private backups
           "sp-inferred@.service"}                 # writes its domain's store and the calls ledger, takes .locks/
STORES_ONLY = {"sp-backup-prune.service"}          # reads the private backups (the private prune)


def _units() -> list[Path]:
    units = sorted(SYSTEMD.glob("*.service"))
    assert len(units) >= 12, [u.name for u in units]          # enumerated from the folder, never a typed list
    return units


def _body(unit: Path) -> str:
    """The unit without its comment lines."""
    return "\n".join(x for x in unit.read_text().splitlines() if not x.startswith("#"))


def _private_lines(body: str) -> list[str]:
    """Every directive line that names either private folder."""
    return [x for x in body.splitlines()
            if store.RULED_PRIVATE_DIR in x or store.PRIVATE_BACKUP_DIR in x]


def test_the_ruled_literals_are_the_stores_ruled_folders():
    assert store.RULED_PRIVATE_DIR == "/var/lib/sports-predictor/private"
    assert store.PRIVATE_BACKUP_DIR == "/var/backups/sports-predictor-private"
    assert BOTH_LINE == ("InaccessiblePaths=-/var/lib/sports-predictor/private "
                         "-/var/backups/sports-predictor-private")


def test_each_unit_carries_the_line_its_reads_allow():
    names = {u.name for u in _units()}
    assert NO_LINE <= names and STORES_ONLY <= names           # the exceptions name real units
    masked_both = []
    for unit in _units():
        lines = _private_lines(_body(unit))
        if unit.name in NO_LINE:
            assert lines == [], (unit.name, lines)
        elif unit.name in STORES_ONLY:
            assert lines == [STORES_LINE], (unit.name, lines)  # the backups stay readable for the private prune
        else:
            assert lines == [BOTH_LINE], (unit.name, lines)    # exactly one line, its own, both folders
            masked_both.append(unit.name)
    # every other sp unit, the graph's, the web's and the chains' among them
    assert {"sp-availability-graph.service", "sp-web.service", "sp-chain@.service",
            "sp-soccer-refresh.service", "sp-notify@.service"} <= set(masked_both)
    assert set(masked_both) == names - NO_LINE - STORES_ONLY


def test_every_mask_is_inaccessible_with_the_dash_never_a_temporary_file_system():
    """642 Q1 (b): the dash lets a unit start whether or not the folders exist yet; no TemporaryFileSystem, no other
    directive (ReadWritePaths, BindPaths, ...) names a private folder."""
    for unit in _units():
        for line in _private_lines(_body(unit)):
            key, _, value = line.partition("=")
            assert key == "InaccessiblePaths", (unit.name, line)
            for v in value.split():
                assert v in (STORES, BACKUPS), (unit.name, v)  # the dash on each path; nothing below a folder
        tfs = " ".join(re.findall(r"^TemporaryFileSystem=(.+)$", _body(unit), re.M))
        assert "private" not in tfs, (unit.name, tfs)


def test_each_line_names_its_ruling():
    for unit in _units():
        if unit.name in NO_LINE:
            continue
        text = unit.read_text()
        assert "addendum 642 item 3 Q1" in text and "634 item 2(l)" in text, unit.name


def test_the_graph_unit_keeps_its_data_line():
    """The graph unit: its data/ TemporaryFileSystem line unchanged (addendum 378 item 3), the two-path line its own."""
    body = _body(SYSTEMD / "sp-availability-graph.service")
    assert re.findall(r"^TemporaryFileSystem=(.+)$", body, re.M) == [
        "/tmp:ro /var/tmp:ro /opt/sports-predictor/data:ro /dev/shm:ro"]
    assert re.findall(r"^InaccessiblePaths=(.+)$", body, re.M) == [
        "/etc/sports-predictor", f"{STORES} {BACKUPS}"]


def test_install_sh_makes_no_private_folder():
    """install.sh is untouched: the architect's enabling block makes the folders (642 item 3 Q1)."""
    sh = (ROOT / "deploy" / "hosting" / "install.sh").read_text()
    assert store.RULED_PRIVATE_DIR not in sh and store.PRIVATE_BACKUP_DIR not in sh


def test_host_env_example_carries_the_names_only():
    """deploy/hosting/etc/host.env.example (637 item 1(d): "the two NAMES of the cap and the private folder's NAME only;
    its header on keys stays as it is"): SP_PRIVATE_DIR with no value, the ruled path named in its comment as the
    enabling block's to set; the two caps commented out with no value (PR 2), so a host.env copied from this file
    leaves both unset and the timed reader refuses; no key and no other name of the lane; the header lines unchanged."""
    text = (ROOT / "deploy" / "hosting" / "etc" / "host.env.example").read_text()
    lines = text.splitlines()
    assert lines[:3] == ["# /etc/sports-predictor/host.env — host-side settings for the sp_* scripts.",
                         "# Install: root:sp 0640. API keys do NOT live here: they travel in the",
                         "# checkout's .env (H0-15 manifest) and are read by config.py as on the laptop."]
    assert [x for x in lines if x.startswith("SP_PRIVATE_DIR")] == ["SP_PRIVATE_DIR="]
    i = lines.index("SP_PRIVATE_DIR=")
    comment = " ".join(lines[i - 4:i])
    assert store.RULED_PRIVATE_DIR in comment and "set by the architect's enabling block" in comment
    assert [x for x in lines if "SP_INFERRED" in x] == [f"# {CALLS_NAME}=", f"# {TOKENS_NAME}="]
    assert "ANTHROPIC" not in text.upper()                    # the key's name never enters it (634 item 2(h))
    assert store.PRIVATE_BACKUP_DIR not in text               # a constant in code, never a setting
