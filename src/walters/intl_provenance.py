"""THE UNL PROVENANCE RECEIPT (#336; ARCHITECT 2026-10-23, addendum 159 item 2): what the confirmation read of
intl-elo-v2 stands on, beside what the shadow priced before each kickoff. `unl-provenance-receipt`, read-only.

159 item 2: "Confirmation replays the frozen method on the stored results and the stored neutral_v3 flags; shadow
grading reads the pre-kickoff files. Both stand as built. Code: a read-only receipt [...] — the input snapshot the
read uses (ids, results, neutral_v3 per cohort fixture, with each flag's ingest time), the fixtures whose stored flag
changed after their pre-kickoff shadow file was written, and the replayed vs saved probability on those; missing shadow
files listed as missing. Any material difference comes to me; nobody picks the better set."

429 item 1(c): "--export-dir is given more than once, each a flat directory or a tree of dated folders, never latest/
(232 item 2(c)'s reading). A missing file is listed as missing". The cohort's files are in two places: the laptop's own
exports/ up to the cutover, the host's after it.

HOW A CHANGE IS READ. The file's own flag against the one stored now, on the store that is read: the column as it
stands, never a flag computed again (857 item 1(i)). On a copy made before `intl-venue-override --apply` that is what
the ingest changed; on one made after it, what the ruled table changed too. A row's rule is printed where it names that
table, and its ingest time says when the flag was written. A row whose flag is the same and whose ingest time is later
is counted apart.

WHICH FILE. The last row before the kickoff is chosen as shadow grading chooses it (intl_shadow.calls_from_files): by
the kickoff the row was written with. One that names other teams than the fixture stored under its id is left out
before that: match ids are each machine's own. It may as well be this fixture, with a team renamed since, so it goes
to the architect with both pairs of names, and a fixture with no other row is not called missing.

THE REPLAY. The frozen method (intl_shadow.frozen: c_mult and k_mult are the registry's run record's; mu is the training
goals' mean) walked over the stored games that kicked off before the file was written, never the fixture itself, and the
fixture priced on the flag stored now. It is made for the fixtures whose flag changed, as ruled, and for no other: a
fixture with the same flag can still be priced differently now, through the flags of games before it. MATERIAL: further
from the saved price than the file's own rounding (four decimals) can put it."""
from __future__ import annotations

import json
import math
from datetime import datetime
from pathlib import Path

RULING = "ARCHITECT 2026-10-23, addendum 159 item 2 (#336)"
ROUNDING = 5e-5 + 1e-9                     # half a unit of the file's fourth decimal; the rest is floating point
PRICES = ("home_win_prob", "draw_prob", "away_win_prob")


def shadow_files(export_dirs) -> tuple[list[Path], list[str]]:
    """(the shadow files, the folders read): of each folder given and its dated folders <YYYY-MM-DD>/, a file once,
    whatever path leads to it. latest/ is refused, given itself or behind a dated name (early_arm's reading of 232 item
    2(c)), and so is a folder that is not there."""
    from src.walters import early_arm as ea
    from src.walters import intl_shadow as us
    files, folders = {}, []
    for d in export_dirs:
        if not Path(d).is_dir():
            raise us.ShadowRefused(f"--export-dir {d}: not a directory; nothing read")
        try:
            dirs = ea._dirs(d)
        except ea.LatestRefused as err:
            raise us.ShadowRefused(str(err).replace("--exports ", "--export-dir ", 1)) from None
        for folder in dirs:
            folders.append(str(folder))
            for f in sorted(folder.glob(f"{us.FILE_PREFIX}*.json")):
                files.setdefault(f.resolve(), f)
    return list(files.values()), folders


def _shadow(f: Path) -> bool:
    """The file is JSON of the shape intl_shadow.export writes, as far as it is read here."""
    from src.walters import intl_shadow as us
    try:
        doc = json.loads(f.read_text())
        _at(doc["exported_at"])
        return doc["engine"] == us.ENGINE and isinstance(doc["exported_at"], str) and all(
            isinstance(r["match_id"], int) and isinstance(r["utc_date"], str)
            and isinstance(r.get("prediction") or {}, dict) for r in doc["predictions"])
    except (OSError, ValueError, AttributeError, TypeError, KeyError):
        return False


def _at(text) -> datetime:
    """A file's exported_at, naive UTC as the store's times are."""
    d = datetime.fromisoformat(str(text).replace("Z", "+00:00"))
    return d.replace(tzinfo=None)


def receipt(s, export_dirs) -> dict:
    """Read through the session `s`; nothing is written and nothing is fetched."""
    from sqlalchemy import select

    from src.db.schema import Competition, IntlMatchVenue, Match
    from src.ingestion.intl_venues import RULED_TAG
    from src.walters import intl_elo as ie
    from src.walters import intl_shadow as us

    files, folders = shadow_files(export_dirs)
    e, c_mult, k_mult = us.frozen()
    co = us.cohort(e, s)
    games, _ = ie.load(s, rule="v3")
    train = [g for g in games if ie.TRAIN_FROM <= g.kickoff < ie.TRAIN_TO]
    if not train:
        raise us.ShadowRefused("no training-stream games stored: run intl-sync first")
    mu = sum(g.hg + g.ag for g in train) / (2 * len(train))
    held = {m.id: (m, code) for m, code in s.execute(
        select(Match, Competition.code).join(Competition, Competition.id == Match.competition_id)
        .where(Match.id.in_(co["ids"])))}
    venue = {v.match_id: v for v in s.execute(select(IntlMatchVenue).where(IntlMatchVenue.match_id.in_(co["ids"])))
             .scalars()}

    readable = [f for f in files if _shadow(f)]
    names = {i: (m.home_team.name, m.away_team.name) for i, (m, _) in held.items()}

    def theirs(r) -> tuple:
        return r.get("home_team"), r.get("away_team")

    calls = us.calls_from_files(readable, label=str, keep=lambda r: theirs(r) == names.get(r["match_id"], theirs(r)))
    left_out = us.calls_from_files(readable, label=str,
                                   keep=lambda r: theirs(r) != names.get(r["match_id"], theirs(r)))
    played = {g.id: g for g in games}

    def replay(row, at) -> tuple:
        m = ie.IntlElo(mu=mu, c_mult=c_mult, k_mult=k_mult)
        for g in games:
            if g.kickoff < at and g.id != row["id"]:       # never the fixture's own result
                m.update(g)
        return m.probs(ie.Game(row["id"], row["code"], "", row["kickoff"], row["home"], row["away"], 0, 0,
                               row["flag"]))

    rows = []
    for mid in co["ids"]:
        m, code = held.get(mid, (None, None))
        v, call = venue.get(mid), calls.get(mid)
        rule = (v.rule or "") if v else ""
        row = {"id": mid, "stored": m is not None, "code": code, "replayed": None, "saved": None, "off": None,
               "venue_row": v is not None, "flag": v.neutral_v3 if v else None, "flag_at": v.derived_at if v else None,
               "rule": rule[rule.index(RULED_TAG):] if RULED_TAG in rule else None,
               "file": call and call["source_file"],
               "file_at": call and _at(call["exported_at"])}
        if m is not None:
            g = played.get(mid)                             # as the read takes it: none where it takes none
            row.update(kickoff=m.utc_date, home=m.home_team_id, away=m.away_team_id,
                       status=m.status_raw or m.status.value, result=g and f"{g.outcome} ({g.hg}-{g.ag})")
        saved = (call or {}).get("prediction") or {}
        row["file_flag"] = saved.get("neutral_v3")
        if call is None:
            row["state"] = "other names" if mid in left_out else "missing"
        elif m is None or "neutral_v3" not in saved:
            row["state"] = "not compared"
        elif row["file_flag"] != row["flag"]:
            row["state"] = "changed"
            row["replayed"] = replay(row, row["file_at"])
            row["saved"] = tuple(saved.get(k) for k in PRICES)
            if all(isinstance(p, (int, float)) and math.isfinite(p) for p in row["saved"]):
                row["off"] = max(abs(a - b) for a, b in zip(row["replayed"], row["saved"]))
        else:
            row["state"] = "same, ingested later" if row["flag_at"] and row["flag_at"] > row["file_at"] else "same"
        rows.append(row)
    return {"cohort_state": co["state"], "n_games": co["n_games"], "rows": rows, "files": len(files),
            "folders": folders, "unread": [str(f) for f in files if f not in readable], "others": [
                {"id": i, "file": c["source_file"], "theirs": theirs(c), "ours": names[i]}
                for i, c in sorted(left_out.items())],
            "mu": mu, "c_mult": c_mult, "k_mult": k_mult}


def lines(r: dict) -> list[str]:
    from src.walters.intl_both_ways import flag_text

    def at(d):
        return f"{d:%Y-%m-%d %H:%M}Z" if d else "unknown"

    def which(state):
        return [x for x in r["rows"] if x["state"] == state]

    def ids(xs):
        return f"{len(xs)}" + (" (" + ", ".join(str(x["id"]) for x in xs) + ")" if xs else "")

    rows, changed, missing = r["rows"], which("changed"), which("missing")
    L = [f"UNL PROVENANCE RECEIPT ({RULING}) · read-only · cohort {r['cohort_state'].upper()} "
         f"({len(rows)}/{r['n_games']} fixtures)",
         "  It holds results and provider flags: it goes to the architect and never on an Issue or a PR",
         f"  the frozen method: c_mult {r['c_mult']} · k_mult {r['k_mult']} (the registry's run record) · mu "
         f"{r['mu']:.4f} (the training goals' mean)",
         f"  shadow files: {r['files']} found in " + ", ".join(r["folders"])]
    if r["unread"]:
        L.append(f"  of them no shadow file, or one that cannot be read: {len(r['unread'])} ({', '.join(r['unread'])})")
    if r["others"]:
        L.append(f"  TO THE ARCHITECT: rows left out at {ids(r['others'])}: they name other teams than the fixture "
                 "stored under their id (another machine's game, or a team renamed since). The last at each:")
        L += [f"    {x['id']} · {x['file']} names {' - '.join(map(str, x['theirs']))} · stored "
              f"{' - '.join(map(str, x['ours']))}" for x in r["others"]]
    L.append("  the input snapshot (what the read uses, and the last file written before each kickoff):")
    for x in rows:
        if not x["stored"]:
            L.append(f"    {x['id']} · NOT STORED here")
            continue
        flag = (f"neutral_v3 {flag_text(x['flag'])}, ingested {at(x['flag_at'])}"
                + (f", {x['rule']}" if x["rule"] else "")) if x["venue_row"] else "no venue row (unknown)"
        file = (f"{x['file']} ({at(x['file_at'])}) priced it "
                + ("on no flag it names" if x["state"] == "not compared" else flag_text(x["file_flag"]))
                + (", written after the kickoff stored now (its own row said a later one)"
                   if x["file_at"] >= x["kickoff"] else "") if x["file"] else
                "MISSING" if x["state"] == "missing" else "left out, by its teams' names")
        L.append(f"    {x['id']} · {x['code']} · {at(x['kickoff'])} · {x['status']} · 90-minute result "
                 f"{x['result'] or 'none'} · {flag} · file {file}")
    L.append(f"  missing shadow files: {ids(missing)}")
    if which("not compared"):
        L.append(f"  not compared (no flag in the file, or the fixture is not stored): {ids(which('not compared'))}")
    L.append(f"  same flag, ingested after the file: {ids(which('same, ingested later'))}")
    L.append(f"  stored flag not the pre-kickoff file's: {ids(changed)}")
    for x in changed:
        L.append(f"    {x['id']} · priced {flag_text(x['file_flag'])}, stored now {flag_text(x['flag'])} · replayed "
                 + "/".join(f"{p:.4f}" for p in x["replayed"]) + " · saved "
                 + ("/".join(f"{p:.4f}" for p in x["saved"]) + f" · largest difference {x['off']:.6f}"
                    if x["off"] is not None else "price not in the file")
                 + ("" if x["flag_at"] and x["flag_at"] > x["file_at"] else
                    " · no later ingest on this store: it did not change here after the file"))
    bad = [x for x in changed if x["off"] is None or x["off"] > ROUNDING]
    L.append(f"  TO THE ARCHITECT: a material difference on {ids(bad)}; nobody picks the better set (159 item 2)" if bad
             else f"  no material difference on the {len(changed)} fixture(s) whose flag is not the file's")
    same = len(which("same")) + len(which("same, ingested later"))
    L.append(f"  not judged: {len(rows) - len(changed) - same} with nothing to compare, and {same} with the same flag "
             "(never replayed: other games' flags can still move their price)")
    return L
