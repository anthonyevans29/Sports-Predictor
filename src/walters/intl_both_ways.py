"""intl-elo-v2's CONFIRMATION READ, BOTH WAYS (#336, #220): what `intl-elo-confirm --before COPY` adds to the read.

THE RULINGS. 160 item 3: the read "is reported BOTH ways (stored flags; corrected flags); the verdict is taken on the
corrected inputs; the frozen method is untouched". 161 item 2: "the verdict and --record stand on the corrected flags".
429 item 1(a): "Each line uses its own flags throughout, the naive rates included [...] The read prints each line
whole: log-loss, naive, reference (naive − 0.010), the bar, and its naive rates." 427 item 3(d): "how many cohort
fixtures are priced differently under the two and the largest single difference in a probability". 857 item 1(i): "The
stored side of the read both ways is the flag column of a copy made before --apply, never a flag computed again from
the stored country."

THE TWO SIDES. The corrected side is neutral_v3 as it stands on the store that is read, after `intl-venue-override
--apply`. The stored side is the neutral_v3 column of the --before copy, of every row it holds, whatever else that copy
knows of the game; no row, or no flag in it, is unknown, as the read itself takes it. The games, their results and their
order are the read store's for both lines, so the flag is the only thing that differs between them; c_mult and k_mult
are the registry's run record's and mu is the training goals' mean, the same for both. Nothing is fitted here.

THE GUARD (429 item 1(d)). The corrected side is only what it says when every flag the read uses is the ruled table's.
So the re-derivation's own dry run (intl_venues.rederive) reads the same store, and --record is refused while it would
change a flag of one of those games, while one of them stands at a ground it cannot read, and while one has no row in
intl_match_venue at all (the ingest has never read its ground). It is refused too while any home country of the store
has no saved answer: which ids name different grounds (480 item 1(d)) is read across all of them.

THE COPY. The stored side is only what it says on a copy made before --apply. Where the same dry run finds nothing left
to write there for the games the read uses, --record is refused. A copy made between two --apply runs passes that, so
the games there whose rule the table wrote after their kickoff are counted and named to the architect; they refuse
nothing, since the daily ingest writes such a row too, the first flag at a ground (857 item 1(b))."""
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


def side(s, cohort_ids, venues_dir, by_id_dir) -> dict:
    """What the read both ways takes from one store, through its session: the neutral_v3 column by match id, a row a
    game; `late`, the games whose rule the ruled table wrote after their kickoff; the home countries that have no saved
    answer; and the re-derivation's dry run."""
    from sqlalchemy import select

    from src.db.schema import IntlMatchVenue, Match
    from src.ingestion import intl_venues as iv
    from src.walters import intl_shadow as us
    rows = s.execute(select(IntlMatchVenue, Match.utc_date).join(Match, Match.id == IntlMatchVenue.match_id)).all()
    try:
        return {"flags": {v.match_id: v.neutral_v3 for v, _ in rows},
                "late": {v.match_id for v, kickoff in rows
                         if iv.RULED_TAG in (v.rule or "") and iv.NOT_ASKED not in v.rule and v.derived_at
                         and v.derived_at > kickoff},
                "unsaved": sorted(c for c in {v.home_country for v, _ in rows if v.home_country}
                                  if iv._saved_answer(venues_dir, c) is None),
                "ruled": iv.rederive(s=s, cohort_ids=set(cohort_ids), venues_dir=venues_dir, by_id_dir=by_id_dir)}
    except iv.OverrideRefused as err:
        raise us.ShadowRefused(str(err)) from None


def before_side(s, venues_dir, by_id_dir) -> dict:
    """The --before copy's side, and its games: they are compared with the read store's, and nothing is read on them."""
    from src.walters import intl_elo as ie
    games, _ = ie.load(s, rule="v3")
    return {"games": games, **side(s, (), venues_dir, by_id_dir)}


def both(games: list, train: list, corrected: dict, here: dict, before: dict, walk, cohort_ids) -> dict:
    """`games` and `train`: the read store's, in walk order; `corrected`: their walk; `here` and `before`: side() of the
    read store and before_side() of the --before copy; `walk(games, train)`: the same walk on other flags."""
    from src.walters import intl_shadow as us
    flags, ruled = before["flags"], here["ruled"]

    def stored(gs):
        return [replace(g, neutral=flags.get(g.id)) for g in gs]

    try:
        other = walk(stored(games), stored(train))
    except ValueError as err:             # intl_elo.naive: no neutral, or no other, training game on that copy's flags
        raise us.ShadowRefused(f"--before: its flags give no naive rates ({err}): it is not a copy made just before "
                               "`intl-venue-override --apply`; nothing recorded") from None
    scored = set(corrected["scored"])
    last = max((i for i, g in enumerate(games) if g.id in scored), default=len(games) - 1)
    used = games[:last + 1]               # what the scored fixtures were priced from, themselves included
    ids, cohort_ids = {g.id for g in used}, set(cohort_ids)
    moved = [(g.id, flags.get(g.id), g.neutral) for g in used if flags.get(g.id) != g.neutral]
    held = {g.id: g for g in before["games"]}
    apart = {g.id for g in used if g.id not in held or _content(held[g.id]) != _content(g)}
    if used:                              # and what that copy would have walked by then, and the read did not
        end = used[-1].kickoff, used[-1].id
        apart |= {g.id for g in before["games"] if (g.kickoff, g.id) <= end and g.id not in ids}
    diffs = {i: max(abs(a - b) for a, b in zip(p, other["probs"][i])) for i, p in corrected["probs"].items()}
    priced = {i: d for i, d in diffs.items() if d > 0}
    return {"corrected": line(corrected), "stored": line(other), "used": len(used),
            "moved": Counter((flag_text(a), flag_text(b)) for _, a, b in moved),
            "moved_cohort": sorted(i for i, *_ in moved if i in cohort_ids), "apart": sorted(apart),
            "priced_differently": len(priced), "priced_of": len(diffs),
            "largest": max(((d, -i) for i, d in priced.items()), default=None),
            "table_lines": len(ruled["lines"]), "no_row": sorted(ids - set(here["flags"])),
            "not_applied": sorted(x["match_id"] for x in ruled["flag_changed"] if x["match_id"] in ids),
            "not_asked": sorted(i for i in ruled["left"] if i in ids),
            "unsaved": here["unsaved"], "late": sorted(ids & before["late"]),
            "was_pending": sum(i in ids for i in before["ruled"]["pending"])}


def refusal(b: dict) -> str | None:
    """Why the read is not the one --record may take, None when it is: a flag of the corrected line is not known to be
    the ruled table's (429 item 1(d)), or the stored line is not from before --apply (857 item 1(i))."""
    why = []
    if b["not_applied"]:
        why.append(f"{len(b['not_applied'])} of the games the read uses hold a flag that the ruled table does not "
                   f"give ({_some(b['not_applied'])}): `intl-venue-override --apply` has not run on this store, or a "
                   "line has changed since")
    if b["not_asked"]:
        why.append(f"{len(b['not_asked'])} of the games the read uses stand at a ground with no line and no by-id "
                   f"answer kept here ({_some(b['not_asked'])})")
    if b["no_row"]:
        why.append(f"{len(b['no_row'])} of the games the read uses have no venue row on this store "
                   f"({_some(b['no_row'])}): `intl-venue-sync` has never read their ground")
    if b["unsaved"]:
        why.append(f"no saved country answer (venues_<country>.json) under --venues-dir for {_some(b['unsaved'])}: "
                   "which ids name different grounds cannot be read whole")
    if not b["was_pending"]:
        why.append("on the --before copy the ruled table has nothing left to write for the games the read uses: it was "
                   "made after `intl-venue-override --apply`, or --apply changes none of those games (then to the "
                   "architect)")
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
              ": the two lines are one")
           + (f" · cohort fixtures among them {len(b['moved_cohort'])}"
              + (f" ({_some(b['moved_cohort'], 60)})" if b["moved_cohort"] else "") if n_moved else "")]
    if b["apart"]:
        out.append(f"    TO THE ARCHITECT: the two stores differ in more than the flags at {len(b['apart'])} of the "
                   "games up to the last cohort fixture (a kickoff, a side or a score, or a game that is not there or "
                   f"not finished on one of them): {_some(b['apart'])}. Both lines use the games of the store that is "
                   "read")
    if b["late"]:
        out.append("    TO THE ARCHITECT: on the --before copy the ruled table had already written "
                   f"{len(b['late'])} of the games the read uses after their kickoff ({_some(b['late'])}): was that "
                   "copy made after an `intl-venue-override --apply`?")
    why = refusal(b)
    out.append(f"    the ruled venue table ({b['table_lines']} line(s)): " + (
        f"--record REFUSES: {why}" if why else "every flag the read uses is the one it gives"))
    return out
