"""
WHAT IS SAID OF A SCORE (lane inferred-layer, PR 3; ARCHITECT 2026-12-03, addendum 634 item 4(h); docs/specs/
inferred-layer.md sections 7.3 and 8): one text of the reports, which inferred-score and inferred-gate print and which
leaves the host as exports/inferred/<element>.md, labelled "inferred, shadow, not a fact". It is made from the reports
alone and holds counts and shares: no row, no name, no page's text and no id of a game or a goalie (section 8).
"""
from __future__ import annotations

import os
from collections import Counter
from decimal import Decimal
from pathlib import Path

from src.private import gate, store

LABEL = "inferred, shadow, not a fact"
FOLDER = "inferred"                                    # under exports/: exports_mirror.py's second kept subtree
CLAIMED = "with a claim"                               # what score.py's report calls a game-side that has one
WEAK = ("The landing page's projected starter is a weak baseline: addendum 428 item 5(b) read it as \"not a pregame "
        "starter signal\". It is polled from two hours before the start, so no MORNING claim has it.")


def _share(part: int, whole: int) -> str:
    return f"{part} of {whole}" + (f" ({part / whole:.3f})" if whole else "")


def _table(head, rows) -> list[str]:
    return ["| " + " | ".join(str(c) for c in row) + " |" for row in (head, ["---"] * len(head), *rows)]


def _counts(counts: dict) -> str:
    return ", ".join(f"{what} {n}" for what, n in counts.items()) or "none"


def _strata(doc: dict, numbers: gate.Numbers) -> list[str]:
    names = sorted({name for s in doc["strata"] for name in s["sample"]["baselines"]})
    rows, notes = [], []
    for s in doc["strata"]:
        sample, what = s["sample"], f"{s['status_word']}, {s['read']}"
        v = gate.verdict(s, numbers)
        against = [sample["baselines"].get(name, {"scored": 0}) for name in names]
        rows.append([
            what, v.word, f"{sample['scored']} of {numbers.sample}", _share(sample["matches"], sample["scored"]),
            *(f"{_share(b['baseline_matches'], b['scored'])}, the claims {_share(b['matches'], b['scored'])}"
              if b["scored"] else "no value" for b in against),
            sum(sample["unscored"].values()), _share(s["all"]["matches"], s["all"]["scored"]), s["not_settled"]])
        notes += [f"- {what}: {cause}." for cause in v.causes]
        if sample["ended_on"]:
            how = "complete" if sample["reached"] else "closed, the regular season over,"
            notes.append(f"- {what}: the sample was {how} on {sample['ended_on']}, and is judged once.")
        if sample["unscored"]:
            notes.append(f"- {what}, not scored: {_counts(sample['unscored'])}.")
        bands = [f"{b['band']}: {_share(b['matches'], b['scored'])} right, "
                 f"{Decimal(b['confidence']) / b['scored']:.3f} stated" for b in sample["bands"] if b["scored"]]
        if bands:
            notes.append(f"- {what}, by the confidence stated: {'; '.join(bands)}.")
    return [*_table(["claims that say", "verdict", "scored", "right", *names, "not scored", "right, later claims too",
                     "waiting for their game"], rows), "", *notes]


def _reads(doc: dict) -> list[str]:
    """The element's reads in the register's order, which the strata keep and a JSON object does not."""
    return list(dict.fromkeys(s["read"] for s in doc["strata"]))


def _sides(doc: dict) -> dict:
    """{read: {what became of a game-side: how many}}, its days summed."""
    return {read: sum((Counter(day) for day in days.values()), Counter()) for read, days in doc["game_sides"].items()}


def _scored(doc: dict, read: str) -> tuple[int, int]:
    these = [s["all"] for s in doc["strata"] if s["read"] == read]
    return sum(t["scored"] for t in these), sum(t["matches"] for t in these)


def _per_claim(tokens: int, scored: int) -> str:
    return f"{tokens / scored:.0f}" if scored else "none is scored"


def _reach(doc: dict) -> list[str]:
    offered, rows = _sides(doc), []
    for read in _reads(doc):
        cost, n, (scored, _right) = doc["cost"][read], offered[read], _scored(doc, read)
        tokens = cost["input_tokens"] + cost["output_tokens"] + cost["bound_tokens"]
        rows.append([read, n.total(), _share(n[CLAIMED], n.total()), cost["calls"], tokens,
                     f"{cost['calls'] / scored:.2f}" if scored else "none is scored", _per_claim(tokens, scored)])
    out = _table(["read", "game-sides offered", "with a claim", "calls", "tokens", "calls per scored claim",
                  "tokens per scored claim"], rows)
    for read in _reads(doc):
        cost = doc["cost"][read]
        out.append(f"- {read}, the game-sides: {_counts(dict(sorted(offered[read].items())))}.")
        if cost["at_their_bound"]:
            out.append(f"- {read}: {cost['at_their_bound']} calls have no counts of the provider's and stand at their "
                       f"bound, {cost['bound_tokens']} tokens together.")
    return [*out[:len(rows) + 2], "", *out[len(rows) + 2:]]


def _total(reports: list[dict]) -> list[str]:
    """The domains side by side. Nothing here is judged: "Domains are never pooled." (634 item 4(c))"""
    rows = []
    for doc in reports:
        scored, right = (sum(n) for n in zip(*(_scored(doc, read) for read in doc["cost"])))
        rows.append([doc["domain"], doc["claims_stored"], scored, right, sum(c["calls"] for c in doc["cost"].values())])
    rows.append(["all of them", *(sum(column) for column in list(zip(*rows))[1:])])
    return ["## The domains together", "", "No verdict is read on this table: domains are never pooled.", "",
            *_table(["domain", "claims stored", "scored", "right", "calls"], rows)]


def text(element: str, reports: list[dict], absent: dict | None = None) -> str:
    """The reports as one Markdown text, the verdicts first. `absent`: {a declared domain that has no store: how many
    calls the ledger holds for it}."""
    out = [f"# {element}: {LABEL}", ""]
    for doc in reports:
        numbers = gate.Numbers.of(doc["gate"])
        out += [f"## {doc['domain']}, the report of {doc['date']}", "",
                f"Lineage `{doc['lineage']}`, declared from {doc['declared_start']}, read from the backups of "
                f"{doc['backups_of']}. {doc['claims_stored']} claims are stored; in no stratum: "
                f"{_counts(doc['in_no_stratum'])}.", ""]
        if doc["calls_of_a_destroyed_store"]:
            out += [f"{doc['calls_of_a_destroyed_store']} calls of the ledger have no row in this domain's store: they "
                    "were made for one that was destroyed, and nothing of them is scored.", ""]
        if doc["calls_after_the_season"]:
            out += [f"{doc['calls_after_the_season']} calls were made for games after the regular season. No verdict, "
                    "share or cost below holds them or their claims.", ""]
        out += [*_strata(doc, numbers), "", *_reach(doc), ""]
    if len(reports) > 1:
        out += [*_total(reports), ""]
    for domain, calls in sorted((absent or {}).items()):
        out += [f"{domain} is declared and has no store: it was destroyed or never made, and is not scored. The ledger "
                f"holds {calls} calls for it.", ""]
    return "\n".join([*out, WEAK, "A PASS allows a declaration and nothing more (634 item 4(i))."]) + "\n"


def write(element: str, body: str, exports: Path | None = None) -> Path:
    """exports/inferred/<element>.md, whole or not at all; the last one is replaced."""
    folder = (store.REPO / "exports" if exports is None else exports) / FOLDER
    folder.mkdir(parents=True, exist_ok=True)
    target = folder / f"{element}.md"
    partial = folder / f".{element}.md.partial"
    partial.write_text(body, encoding="utf-8")
    os.replace(partial, target)
    return target
