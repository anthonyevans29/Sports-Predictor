"""scripts/README.md's count line and its ONE-OFF list line hold to the index's sections (ARCHITECT 2026-12-24
17:36 ET, addendum 791 item 1(d): "THE SECTIONS ARE THE TRUTH THERE TOO. One small docs PR of yours sets the list
line to its sections, and with it one test that holds the count line and the list line to the sections, so that
neither drifts again"; 784 item 1(d) for the count line).

The sections are the truth: LIVE, TOOL, ONE-OFF and UNDETERMINED, each a list of "- `scripts/<name>`" lines. The
count line says how many each holds and how many scripts are indexed; the list line says how many ONE-OFF files it
names, names them, and says how many UNDETERMINED files it leaves out. An entry the sections would not count (one
written another way inside a section, or one for a script outside the four) is a drift too, so that no new line
escapes the counts. The test reads the one file and nothing else: no git, no database, no network."""
import re
from pathlib import Path

INDEX = Path(__file__).resolve().parents[1] / "scripts" / "README.md"
KINDS = ("LIVE", "TOOL", "ONE-OFF", "UNDETERMINED")
COUNT_LINE = re.compile(r"^Counts: (\d+) scripts indexed; LIVE (\d+), TOOL (\d+), ONE-OFF (\d+), UNDETERMINED (\d+) ")
LIST_LINE = re.compile(r"^(\d+) files: (.*?)\. The (\d+) UNDETERMINED files above are not in it\.")


ENTRY = re.compile(r"^- `(scripts/[^`]+)`")
ENTRY_LIKE = re.compile(r"^\s*(?:[-*+]|\d+[.)])\s+\S*\.py")  # any list entry that names a .py file


def sections(text: str) -> tuple:
    """({kind: [script path, ...]}, [stray line, ...]) from each kind's own section; the ONE-OFF list's section
    is not a kind. A stray line is one the counts would miss: inside a kind's section, a line that is neither
    blank nor an entry written "- `scripts/<name>`"; outside them, an entry for a script (the index's own line
    above the sections apart)."""
    out, stray, kind = {k: [] for k in KINDS}, [], None
    for line in text.split("\n"):
        if line.startswith("## "):
            head = line[3:]
            kind = next((k for k in KINDS if head.startswith(k + " (")), None)
            continue
        entry = ENTRY.match(line)
        if kind and entry:
            out[kind].append(entry.group(1))
        elif kind and line.strip():
            stray.append(line)
        elif not kind and (entry or ENTRY_LIKE.match(line)) and not line.startswith("- `scripts/README.md`"):
            stray.append(line)
    return out, stray


def index_drift(text: str) -> list:
    """Every way the count line or the list line differs from the sections; empty when both hold."""
    (secs, stray), drift = sections(text), []
    for line in stray:
        drift.append(f"an entry the sections do not count: {line[:80]!r}")
    names = [n for k in KINDS for n in secs[k]]
    if len(set(names)) != len(names):
        drift.append(f"a script is indexed twice: {sorted(n for n in set(names) if names.count(n) > 1)}")
    counts = [m for m in map(COUNT_LINE.match, text.split("\n")) if m]
    lists = [m for m in map(LIST_LINE.match, text.split("\n")) if m]
    if len(counts) != 1 or len(lists) != 1:
        return drift + [f"count lines {len(counts)}, list lines {len(lists)}: one of each is wanted"]
    total, *per_kind = (int(g) for g in counts[0].groups())
    for kind, said in zip(KINDS, per_kind):
        if said != len(secs[kind]):
            drift.append(f"count line: {kind} {said}, its section holds {len(secs[kind])}")
    if total != len(set(names)):
        drift.append(f"count line: {total} scripts indexed, the sections hold {len(set(names))}")
    said_files, body, said_undetermined = lists[0].groups()
    listed = re.findall(r"`([^`]+)`", body)
    one_off = [n[len("scripts/"):] for n in secs["ONE-OFF"]]
    if int(said_files) != len(listed):
        drift.append(f"list line: {said_files} files, it names {len(listed)}")
    if sorted(listed) != sorted(one_off):
        drift.append(f"list line: not in its section {sorted(set(listed) - set(one_off))}, "
                     f"not in the list {sorted(set(one_off) - set(listed))}")
    if int(said_undetermined) != len(secs["UNDETERMINED"]):
        drift.append(f"list line: {said_undetermined} UNDETERMINED files, the section holds {len(secs['UNDETERMINED'])}")
    return drift


def test_count_line_and_one_off_list_line_hold_to_the_sections():
    text = INDEX.read_text(encoding="utf-8")
    secs = sections(text)[0]
    assert all(secs[k] for k in KINDS), {k: len(v) for k, v in secs.items()}
    # the check bites: each breakage of a copy is named among the drifts it finds
    bump = lambda m: f"{m.group(1)} {int(m.group(2)) + 1}"  # noqa: E731
    breakages = {
        "TOOL": re.sub(r"(TOOL) (\d+)", bump, text, count=1),
        "scripts indexed": re.sub(r"^(Counts:) (\d+)", bump, text, count=1, flags=re.M),
        "files, it names": re.sub(r"^(\d+) files: ", lambda m: f"{int(m.group(1)) + 1} files: ", text, count=1, flags=re.M),
        "not in the list": text.replace(f"`{secs['ONE-OFF'][0][len('scripts/'):]}`, ", "", 1),
        "UNDETERMINED files, the section": re.sub(r"The (\d+) UNDETERMINED", lambda m: f"The {int(m.group(1)) + 1} UNDETERMINED",
                                                   text, count=1),
        "indexed twice": text.replace(f"- `{secs['TOOL'][0]}`", f"- `{secs['TOOL'][0]}` (once)\n- `{secs['TOOL'][0]}`", 1),
        # a new script written another way inside a kind's section, and one written after the last section
        "do not count: '* `scripts/": text.replace(f"- `{secs['TOOL'][0]}`", f"* `scripts/new_probe.py` — x\n- `{secs['TOOL'][0]}`", 1),
        "do not count: '- `scripts/zz": text.rstrip("\n") + "\n- `scripts/zz_new_receipt.py` — x\n",
    }
    for word, broken in breakages.items():
        assert broken != text, word
        found = index_drift(broken)
        assert any(word in d for d in found), (word, found)
    # the index as it stands
    assert index_drift(text) == []
