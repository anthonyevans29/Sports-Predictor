"""intl-elo-v2's CONFIRMATION READ, BOTH WAYS (#336, #220): what `intl-elo-confirm --before COPY` adds to the read.

THE RULINGS. 160 item 3: the read "is reported BOTH ways (stored flags; corrected flags); the verdict is taken on the
corrected inputs; the frozen method is untouched". 161 item 2: "the verdict and --record stand on the corrected flags".
429 item 1(a): "Each line uses its own flags throughout, the naive rates included [...] The read prints each line
whole: log-loss, naive, reference (naive − 0.010), the bar, and its naive rates." 427 item 3(d): "how many cohort
fixtures are priced differently under the two and the largest single difference in a probability". 857 item 1(i): "The
stored side of the read both ways is the flag column of a copy made before --apply, never a flag computed again from
the stored country."

THE TWO SIDES. The corrected side is neutral_v3 as it stands on the store that is read, after `intl-venue-override
--apply`. The stored side is neutral_v3 as it stands on the --before copy. The games, their results and their order are
the read store's for both lines, so the flag is the only thing that differs between them; c_mult and k_mult are the
registry's run record's and mu is the training goals' mean, the same for both. Nothing is fitted here.

THE GUARD (429 item 1(d)). The corrected side is only what it says when every flag the read uses is the ruled table's.
So the re-derivation's own dry run (intl_venues.rederive) reads the same store, and while it would change a flag of one
of those games, or cannot read one of their grounds, --record is refused."""
from __future__ import annotations

from collections import Counter
from dataclasses import replace

RULING = "160 item 3; 429 item 1(a); 857 item 1(i)"
NEEDS_BEFORE = ("the ruled venue table holds {n} line(s), so the verdict and --record stand on the corrected flags, "
                "with the read reported both ways (161 item 2; 160 item 3): give --before, the copy made before "
                "`intl-venue-override --apply`")


def flag_text(v) -> str:
    return "unknown" if v is None else "neutral" if v else "home"


def _some(ids, most: int = 12) -> str:
    ids = sorted(ids)
    return ", ".join(map(str, ids[:most])) + (f" and {len(ids) - most} more" if len(ids) > most else "")


def _content(g) -> tuple:
    """Everything the read takes from a game but its flag."""
    return g.code, g.kickoff, g.home, g.away, g.hg, g.ag


def line(w: dict) -> dict:
    """One line whole (429 item 1(a)) from one walk (intl_shadow._walk)."""
    from src.walters import intl_elo as ie
    n, b = len(w["scored"]), w["base"]
    out = {"n": n, "naive_home": b["home"], "naive_neutral": b["neutral"], "train_home": b["n_train_nonneutral"],
           "train_neutral": b["n_train_neutral"]}
    if n:
        out.update(log_loss=w["ll"] / n, naive_log_loss=w["ll_naive"] / n,
                   reference_log_loss=w["ll_naive"] / n - ie.LL_MARGIN)
    return out


def both(games: list, train: list, corrected: dict, before: list, walk, ruled: dict, cohort_ids) -> dict:
    """`games` and `train`: the read store's, in walk order; `corrected`: their walk; `before`: the --before copy's
    games (intl_elo.load), of which only the flags are used; `walk(games, train)`: the same walk on other flags;
    `ruled`: intl_venues.rederive's dry run on the read store."""
    held = {g.id: g for g in before}

    def stored(gs):                       # a game the --before copy does not hold has no flag there: unknown (law 4)
        return [replace(g, neutral=held[g.id].neutral if g.id in held else None) for g in gs]

    other = walk(stored(games), stored(train))
    scored = set(corrected["scored"])
    last = max((i for i, g in enumerate(games) if g.id in scored), default=len(games) - 1)
    used = games[:last + 1]               # what the scored fixtures were priced from, themselves included
    ids, everywhere, cohort_ids = {g.id for g in used}, {g.id for g in games}, set(cohort_ids)
    moved = [(g.id, held[g.id].neutral if g.id in held else None, g.neutral) for g in used]
    moved = [m for m in moved if m[1] != m[2]]
    apart = {g.id for g in used if g.id not in held or _content(held[g.id]) != _content(g)}
    if used:
        apart |= {g.id for g in before if g.kickoff <= used[-1].kickoff and g.id not in everywhere}
    diffs = {i: max(abs(a - b) for a, b in zip(p, other["probs"][i])) for i, p in corrected["probs"].items()}
    priced = {i: d for i, d in diffs.items() if d > 0}
    return {"corrected": line(corrected), "stored": line(other), "used": len(used),
            "moved": Counter((flag_text(a), flag_text(b)) for _, a, b in moved),
            "moved_cohort": sorted(i for i, *_ in moved if i in cohort_ids), "apart": sorted(apart),
            "priced_differently": len(priced), "priced_of": len(diffs),
            "largest": max(((d, -i) for i, d in priced.items()), default=None),
            "table_lines": len(ruled["lines"]), "no_country_answers": ruled["two_grounds"] is None,
            "not_applied": sorted(x["match_id"] for x in ruled["flag_changed"] if x["match_id"] in ids),
            "not_asked": sorted(i for i in ruled["left"] if i in ids)}


def refusal(b: dict) -> str | None:
    """Why the corrected line is not the ruled table's, None when it is: --record refuses on it (429 item 1(d))."""
    why = []
    if b["not_applied"]:
        why.append(f"{len(b['not_applied'])} of the games the read uses hold a flag that the ruled table does not "
                   f"give ({_some(b['not_applied'])}): `intl-venue-override --apply` has not run on this store, or a "
                   "line has changed since")
    if b["not_asked"]:
        why.append(f"{len(b['not_asked'])} stand at a ground with no line and no by-id answer kept here "
                   f"({_some(b['not_asked'])})")
    if b["no_country_answers"]:
        why.append("no saved country answer (venues_*.json) under --venues-dir: which ids name different grounds "
                   "cannot be read")
    return "; ".join(why) or None


def _line_text(x: dict, n_games: int, bar: float) -> str:
    rates = (f"naive rates: home H/D/A {'/'.join(f'{p:.4f}' for p in x['naive_home'])} from {x['train_home']} "
             f"training games, neutral H/D/A {'/'.join(f'{p:.4f}' for p in x['naive_neutral'])} from "
             f"{x['train_neutral']}")
    if not x["n"]:
        return f"0/{n_games} labelled · {rates}"
    return (f"{x['n']}/{n_games} labelled · log-loss {x['log_loss']:.4f} · naive {x['naive_log_loss']:.4f} · reference "
            f"(naive − 0.010) {x['reference_log_loss']:.4f} · bar {bar:.4f} · {rates}")


def lines(b: dict, n_games: int, bar: float) -> list[str]:
    n_moved = sum(b["moved"].values())
    out = [f"  BOTH WAYS ({RULING}): each line on its own flags throughout, its naive rates included; the verdict and "
           "--record stand on the corrected flags",
           "    corrected flags (neutral_v3 as stored where the read runs): "
           + _line_text(b["corrected"], n_games, bar),
           "    stored flags (neutral_v3 as stored on the --before copy): " + _line_text(b["stored"], n_games, bar),
           f"    cohort fixtures priced differently: {b['priced_differently']} of {b['priced_of']} · largest single "
           "difference in a probability: "
           + (f"{b['largest'][0]:.6f} (fixture {-b['largest'][1]})" if b["largest"] else "none"),
           f"    flags that differ between the two, over the {b['used']} games the read uses: {n_moved}"
           + (" (" + ", ".join(f"{a} -> {c} {n}" for (a, c), n in sorted(b["moved"].items())) + ")" if n_moved else
              ": the two lines are one; was the --before copy made before `intl-venue-override --apply`?")
           + (f" · cohort fixtures among them {len(b['moved_cohort'])}"
              + (f" ({_some(b['moved_cohort'], 60)})" if b["moved_cohort"] else "") if n_moved else "")]
    if b["apart"]:
        out.append(f"    TO THE ARCHITECT: the two copies differ in more than the flags at {len(b['apart'])} of those "
                   f"games (a kickoff, a side or a score, or a game that one of them lacks): {_some(b['apart'])}. Both "
                   "lines use the games of the store that is read")
    why = refusal(b)
    out.append(f"    the ruled venue table ({b['table_lines']} line(s)): " + (
        f"NOT ITS FLAGS, --record refuses: {why}" if why else "every flag the read uses is the one it gives"))
    return out
