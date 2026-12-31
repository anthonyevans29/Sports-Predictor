"""
intl-neutral-v3 INGEST (ARCHITECT 2026-10-02, intl-elo-v2 (b)): "neutral rule
v3 (venue country != home team's country) replaces v2 — route B, 218 calls,
run on the laptop as an ingest step before v2's run; derived, labelled."

  1. Venue ids per fixture come from the SAVED /fixtures responses of the
     intl-sync --save directory (0 calls), joined to OUR stored matches by
     external_ids["api_football"].
  2. Home-team country = teams.area (the /teams team.country intl-sync
     stored). The DISTINCT home countries are route B's call list.
  3. /venues?country=<home country>, one call each (route B). The response
     maps venue id -> country, as served. Its field names are DISCOVERED and
     printed (law 1); a response without "id" and "country" refuses the run.
  4. neutral_v3 = norm(venue country) != norm(home country); either unknown
     -> NULL. Stored in intl_match_venue with NEUTRAL_V3_RULE. A venue in a
     country no home team belongs to stays unknown (counted).

--plan prints the call count and stops. --max-calls refuses an over-budget
plan; neither counts the by-id calls below (--max-by-id-calls caps those).
--venues-dir saves (and on a re-run replays) the /venues responses.
Never touches data/. Upsert; never deletes.

THE RULED VENUE TABLE (ARCHITECT 2026-11-23, addendum 480 item 1; 160 item 2's keyed override), verbatim in part: "(a)
THE CORRECTED FLAGS COME FROM A RULED TABLE IN THE REPOSITORY, KEYED BY THE PROVIDER'S VENUE ID. [...] its lines are
rulings, not a provider's answer. [...] (b) WHERE NO LINE EXISTS the stored country stands, on one condition: the by-id
answer names the same country. [...] (d) An id that names different grounds under different countries (433 item 1(e)) is
UNKNOWN unless a line of mine rules it; venue 0, and any stored id that is not a provider id, is UNKNOWN. [...] (e) No
line is ever written from a score, a market price or a model's figure. The table changes only by an addendum that names
the line."

  - THE TABLE is a file of data beside this module, intl_venue_lines.json: one line per venue id, with its country (or
    UNKNOWN), its basis, its addendum and its date. load_lines() refuses a file that is not that.
  - derive() is the one derivation, for sync() (the host's daily ingest, chain intl-daily) and rederive()
    (`intl-venue-override`). It reads a line first; then (d); then (b), from the by-id answers KEPT ON THIS MACHINE
    (<venues-dir>/by_id/venue_id_<id>.json, the file `intl-venue-by-id` keeps). A failed condition is unknown, its cause
    named in the row's `rule`. An id whose answer is not kept here is "not asked": it is never read as a failure, nor
    as unknown for a row that holds a flag at that ground (ARCHITECT 2026-12-31, addendum 857 item 1(a), (c)).
  - The stored venue_country stays the provider's, as served, whatever a line says. A STORED COUNTRY NEVER CHANGES WITH
    THE DAY: a ground is listed under more than one country, and a run reads the answers of its own home countries (433
    item 2(a)). A row keeps the country it was stored with while its venue id stands. A new one takes a country already
    stored for that id, else one that the country answers saved so far name: where they name several, the one the by-id
    answer names too, else the first by name, a ground with a line included, and none is stored until that answer is
    there. An id of different grounds that no line rules is never asked and is unknown: the first by name, at once.
  - A PLAYED fixture's flag moves only by the receipted, guarded `intl-venue-override --apply` (160 item 2: "the
    re-derivation is receipted per row changed"; 160 item 3's stop; confirmed by 431 item 2(a)): the daily run keeps
    the stored flag and rule and counts the row as pending. THE ONE EXCEPTION to 431 item 2(a) (857 item 1(b)): the
    first flag at a ground is the daily run's, also after the kickoff. It reaches a new row, and a row stored as "not
    asked" (new, unknown, or moved to another ground, while its game was to come). None of them holds a flag derived at
    that ground, and the console names each such row.
  - A fixture STILL TO COME (its stored kickoff after the run's clock) and a row the ingest creates are derived at once
    (431 item 2(c): "A flag set before the kickoff is an input, not a correction of history"). sync() asks the by-id
    answer for the grounds of those and of the rows an earlier run stored as "not asked", the soonest kickoff first;
    last, for a ruled ground listed under several countries whose rows hold none yet, a played game's too.
    --max-by-id-calls a run at most, and each answer is kept. NOT ASKED IS NO NEWS (857 item 1(a)): until its ground is
    asked, a row that holds a flag keeps it and its rule at the ground it was stored with, to come or played, and the
    console counts it on a line of its own, with the played rows that hold none and are left as stored too. A new row,
    a row to come whose ground has changed, and one to come that holds no flag are stored as "not asked". The ground of
    a played row that is kept so is asked by `intl-venue-by-id` alone. A row with no stored kickoff counts as played.
resolve() and intl_venue_resolved are not touched (429 item 1(d)): resolve() reads the files of <venues-dir> itself,
never those of its by_id folder. It reads every row whose neutral_v3 is NULL, so also the ones the table makes unknown,
into a table no price and no record reads.
"""
from __future__ import annotations

import glob
import json
import os
import re
from collections import Counter, defaultdict
from dataclasses import dataclass, field
from datetime import date, datetime
from pathlib import Path

from src.ingestion import intl_venue_by_id as vb

NEUTRAL_V3_RULE = ("intl-neutral-v3 (ARCHITECT 2026-10-02; intl-elo-v2): neutral_v3 = norm(venue country, "
                   "API-Football /venues as served) != norm(home team's country, /teams team.country); norm = "
                   "NFKD, combining marks dropped, casefold, whitespace collapsed; either unknown -> NULL. "
                   "Derived by us — never a provider fact.")


class VenueError(RuntimeError):
    pass


TABLE_RULING = "ARCHITECT 2026-11-23, addendum 480 item 1"
RULED_TAG = "RULED VENUE TABLE"                    # in the rule of a row a line decides, or the condition makes unknown
LINES_PATH = Path(__file__).with_name("intl_venue_lines.json")
LINE_KEYS = {"venue_id", "country", "addendum", "ruled", "basis"}
UNKNOWN = "UNKNOWN"                                 # a line's own word where name and city do not settle it (480 1(c))

# the bases derive() gives, in the order it reads them
LINE = "a ruled line"
NO_COUNTRY = "no stored country"
NOT_ID = "the stored id is not a provider id"
TWO_GROUNDS = "different grounds under different countries"
NOT_ASKED = "no by-id answer kept here"
AGREES = "both answers name one country"
OTHER = "the by-id answer names another country"
FAILS = (NOT_ID, TWO_GROUNDS, OTHER, "not served by id", "refused by id", "served by id without a country",
         "served by id under more than one country")        # unknown; a line settles it, venue 0 apart (no line may)


def load_lines(path=None) -> dict[int, dict]:
    """The ruled table: venue id -> its line, `country` None where the line says UNKNOWN. A file that cannot be read,
    a line without exactly LINE_KEYS, an id that is not a provider id or stands twice, or an empty value is refused:
    a table read in part would be another table."""
    path = Path(path or LINES_PATH)
    try:
        lines = json.loads(path.read_text(encoding="utf-8"))["lines"]
    except (OSError, ValueError, KeyError, TypeError) as err:
        raise VenueError(f"REFUSED: the ruled venue table {path.name} cannot be read ({type(err).__name__}: {err})"
                         ) from None
    out: dict[int, dict] = {}
    for n, o in enumerate(lines if isinstance(lines, list) else [lines], 1):
        why = None
        if not isinstance(o, dict) or set(o) != LINE_KEYS:
            why = "its keys are not " + ", ".join(sorted(LINE_KEYS))
        elif not vb.provider_id(o["venue_id"]):
            why = f"venue_id {o['venue_id']!r} is not a provider id (480 item 1(d))"
        elif o["venue_id"] in out:
            why = f"venue {o['venue_id']} has a line already"
        elif not (isinstance(o["addendum"], int) and not isinstance(o["addendum"], bool) and o["addendum"] > 0):
            why = f"addendum {o['addendum']!r} is not an addendum's number"
        elif any(not isinstance(o[k], str) or not o[k].strip() or "\n" in o[k] for k in ("country", "basis", "ruled")):
            why = "country, basis and ruled are one line of text each"
        elif o["country"] != UNKNOWN and _norm(o["country"]) == _norm(UNKNOWN):
            why = f"country {o['country']!r}: an unknown ground is written {UNKNOWN}"      # else it reads as a country
        else:
            try:
                date.fromisoformat(o["ruled"])
            except ValueError:
                why = f"ruled {o['ruled']!r} is not a date"
        if why:
            raise VenueError(f"REFUSED: the ruled venue table {path.name}, line {n}: {why}")
        out[o["venue_id"]] = {**o, "country": None if o["country"] == UNKNOWN else o["country"]}
    return out


@dataclass(frozen=True)
class Sources:
    """What derive() reads beside the row: the ruled lines, the by-id answers kept on this machine, and the ids the
    saved country answers name as different grounds (None: no saved country answer was read)."""
    lines: dict[int, dict] = field(default_factory=dict)
    answers: dict[int, dict] = field(default_factory=dict)
    two_grounds: dict[int, list[str]] | None = None


def _norm(x):
    from src.ingestion.intl_history import norm_city
    return norm_city(x)


def provider_flag(venue_country, home_country) -> bool | None:
    """neutral_v3 from one venue country, the table not read."""
    a, b = _norm(venue_country), _norm(home_country)
    return None if a is None or b is None else a != b


def _by_id(payload, vid) -> tuple[str | None, str]:
    """(the one country the by-id answer names, "") or (None, why it names none): the classes `intl-venue-by-id`
    counts."""
    if vb.refused_id(payload) is not None:
        return None, "refused by id"
    served = vb._served(payload, vid)
    if not served:
        return None, "not served by id"
    named = {_norm(x.get("country")): x["country"] for x in served if _norm(x.get("country")) is not None}
    if not named:
        return None, "served by id without a country"
    if len(named) > 1:
        return None, "served by id under more than one country"
    return next(iter(named.values())), ""


def basis(vid, venue_country, src: Sources) -> str:
    """Why a venue's country is what derive() takes it for: 480 item 1, read in its order."""
    if vid is not None and vid in src.lines:
        return LINE
    if vid is None or _norm(venue_country) is None:
        return NO_COUNTRY
    if not vb.provider_id(vid):
        return NOT_ID
    if vid in (src.two_grounds or ()):
        return TWO_GROUNDS
    if vid not in src.answers:
        return NOT_ASKED
    country, why = _by_id(src.answers[vid], vid)
    if country is None:
        return why
    return AGREES if _norm(country) == _norm(venue_country) else OTHER


def row_basis(vid, venue_country, src: Sources, known: bool) -> str:
    """basis() for a stored row. With no country there is nothing to compare; and yet where the row holds a flag
    (`known`) a ground that was never asked by id is NOT_ASKED, not an unknown (857 item 1(c))."""
    why = basis(vid, venue_country, src)
    return NOT_ASKED if why == NO_COUNTRY and known and basis(vid, UNKNOWN, src) == NOT_ASKED else why


def choose(countries, vid, src: Sources) -> str | None:
    """The country a row without one is read with, of those the provider lists its ground under: the one the by-id
    answer names too, else the first by name (at an id of different grounds that no line rules, always that); never the
    day's order."""
    countries = sorted(c for c in countries if c)
    if len(countries) > 1 and vid in src.answers and (vid in src.lines or vid not in (src.two_grounds or ())):
        by_id = _norm(_by_id(src.answers[vid], vid)[0])
        for c in countries:
            if by_id is not None and _norm(c) == by_id:
                return c
    return countries[0] if countries else None


def derive(vid, venue_country, home_country, src: Sources) -> tuple[bool | None, str, str]:
    """(neutral_v3, rule, basis) for one row. A line's country decides, UNKNOWN being unknown. With no line the stored
    country stands where the by-id answer names the same one, under NEUTRAL_V3_RULE as it always was; anything else is
    unknown, the cause in the rule, or that plain rule where there is no country to compare."""
    why = basis(vid, venue_country, src)
    if why == NO_COUNTRY:                                # a null venue id too, whatever country stands beside it
        return None, NEUTRAL_V3_RULE, why
    if why == LINE:
        o = src.lines[vid]
        return (provider_flag(o["country"], home_country), f"{NEUTRAL_V3_RULE} · {RULED_TAG}: venue {vid} -> "
                f"{o['country'] or UNKNOWN} (addendum {o['addendum']}, ruled {o['ruled']})", why)
    if why == AGREES:
        return provider_flag(venue_country, home_country), NEUTRAL_V3_RULE, why
    return None, f"{NEUTRAL_V3_RULE} · {RULED_TAG}: venue {vid} unknown, no line ({why}; 480 item 1)", why


def ruled_country(rule) -> str | None:
    """The country of the ruled line that a stored flag was derived from, read back from the row's own rule; None where
    no line decided it, or the line said UNKNOWN. Not from the table as it is now: a played row keeps its flag and its
    rule until --apply, whatever happens to its line before then."""
    m = re.search(re.escape(RULED_TAG) + r": venue -?\d+ -> (.+) \(addendum \d+, ruled [^)]+\)$", rule or "")
    return m.group(1) if m and m.group(1) != UNKNOWN else None


def _one_ground(a: dict, b: dict) -> bool:
    """Two rows of one id name one ground: every one of city and name that both serve is the same. Nothing to compare
    is not the same ground (law 4)."""
    both = [(_norm(a.get(k)), _norm(b.get(k))) for k in ("city", "name")]
    same = [x == y for x, y in both if x is not None and y is not None]
    return bool(same) and all(same)


def saved_grounds(venues_dir, unread: list | None = None) -> dict[int, list[dict]] | None:
    """venue id -> its rows in the saved country answers (venues_<country>.json); None when the folder holds none. An
    answer that cannot be read is refused, or named in `unread` where the caller goes on without it."""
    files = sorted(glob.glob(os.path.join(str(venues_dir), "venues_*.json"))) if venues_dir else []
    if not files:
        return None
    rows = defaultdict(list)
    for f in files:
        try:
            with open(f) as fh:
                for v in vb.rows_of(json.load(fh)):
                    if v.get("id") is not None:
                        rows[v["id"]].append(v)
        except (OSError, ValueError) as err:
            if unread is None:
                raise VenueError(f"REFUSED: the saved answer {f} cannot be read ({type(err).__name__}: {err})"
                                 ) from None
            unread.append(os.path.basename(f))
    return rows


def two_grounds(rows: dict[int, list[dict]] | None) -> dict[int, list[str]] | None:
    """The ids saved_grounds() names as different grounds under different countries (433 item 1(e)), each with what the
    answers name it; None where no answer was read."""
    if rows is None:
        return None
    return {i: [f"{v.get('country')}: {v.get('name')}, {v.get('city')}" for v in vs] for i, vs in rows.items()
            if any(_norm(a.get("country")) != _norm(b.get("country")) and not _one_ground(a, b)
                   for n, a in enumerate(vs) for b in vs[n + 1:])}


def by_id_folder(venues_dir, by_id_dir=None) -> str | None:
    """Where the by-id answers are kept: --by-id-dir, else the folder by_id under --venues-dir."""
    return str(by_id_dir) if by_id_dir else os.path.join(str(venues_dir), "by_id") if venues_dir else None


def _to_come(kickoff, clock) -> bool:
    """The fixture has not kicked off: its stored kickoff is after the run's clock. A row with no stored kickoff is
    treated as played (ARCHITECT 2026-11-19, addendum 431 item 2(c))."""
    return kickoff is not None and kickoff > clock


def _slug(country: str) -> str:
    return re.sub(r"[^a-z0-9]+", "_", country.casefold()).strip("_")


def fixture_venues(save_dir: str) -> dict[str, int | None]:
    """provider fixture id -> venue id, from the saved /fixtures responses."""
    out = {}
    files = sorted(glob.glob(os.path.join(save_dir, "fixtures_*.json")))
    if not files:
        raise VenueError(f"REFUSED: no fixtures_*.json under {save_dir} (the intl-sync --save directory)")
    for f in files:
        with open(f) as fh:
            for it in json.load(fh).get("response") or []:
                fx = it.get("fixture") or {}
                if fx.get("id") is not None:
                    out[str(fx["id"])] = (fx.get("venue") or {}).get("id")
    return out


def sync(save_dir: str, venues_dir: str | None = None, plan_only: bool = False, max_calls: int = 230,
         root: str | None = None, client=None, now=None, by_id_dir: str | None = None,
         max_by_id_calls: int = 60) -> dict:
    """`now`: the run's clock (default utc_now_naive()), read once: a fixture whose stored kickoff is after it has not
    kicked off (ARCHITECT 2026-11-19, addendum 431 item 2(c))."""
    from sqlalchemy import select

    from src.db.database import session_scope
    from src.db.schema import Competition, IntlMatchVenue, Match, Team
    from src.ingestion.intl_history import CODE_BY_NAME
    from src.timeutil import utc_now_naive

    root = root or os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    kept_in = by_id_folder(venues_dir, by_id_dir)
    for d in (save_dir, venues_dir, kept_in):
        if d and os.path.abspath(d).startswith(os.path.join(root, "data")):
            raise VenueError("REFUSED: never write or read venue files under data/ (law 5)")
    lines = load_lines()
    clock = now or utc_now_naive()
    fv = fixture_venues(save_dir)
    codes = tuple(code for _, code in CODE_BY_NAME)
    with session_scope() as s:
        comps = [c.id for c in s.execute(select(Competition).where(Competition.code.in_(codes))).scalars()]
        area = {t.id: t.area for t in s.execute(select(Team)).scalars()}
        stored = {mid: (vid, vc, rule or "", flag) for mid, vid, vc, rule, flag in s.execute(
            select(IntlMatchVenue.match_id, IntlMatchVenue.venue_id, IntlMatchVenue.venue_country,
                   IntlMatchVenue.rule, IntlMatchVenue.neutral_v3)).all()}
        rows = []
        for m in s.execute(select(Match).where(Match.competition_id.in_(comps))).scalars():
            sid = (m.external_ids or {}).get("api_football")
            if sid in fv:
                rows.append((m.id, fv[sid], area.get(m.home_team_id), m.utc_date))
        s.rollback()
    countries = sorted({c for _, _, c, _ in rows if c})
    plan = {"matches": len(rows), "with_venue_id": sum(1 for _, v, _, _ in rows if v is not None),
            "home_country_known": sum(1 for _, _, c, _ in rows if c), "calls": len(countries), "countries": countries}
    if plan_only:
        return {"plan": plan}
    if venues_dir:
        os.makedirs(venues_dir, exist_ok=True)
    saved = {c: _saved_answer(venues_dir, c) for c in countries}      # None: none there, or one that cannot be read
    need = [c for c in countries if saved[c] is None]
    if len(need) > max_calls:
        raise VenueError(f"REFUSED: {len(need)} /venues calls > --max-calls {max_calls}")
    if need and client is None:
        from src.adapters.api_football import APIFootballAdapter
        try:
            client = APIFootballAdapter()
        except ValueError as e:
            raise VenueError(f"REFUSED: {e}") from None
    named, served, keys, calls = defaultdict(set), defaultdict(list), Counter(), 0
    for c in countries:
        payload = saved[c]
        if payload is None:
            payload = client._get("venues", {"country": c})
            calls += 1
            if venues_dir:
                _save_answer(venues_dir, c, payload)
        for v in payload.get("response") or []:
            keys.update(v.keys())          # count KEYS (law-1 receipt); update(dict) would add values
            if v.get("id") is not None:
                named[v["id"]].add(v.get("country"))
                served[v["id"]].append(v)
    if named and not {"id", "country"} <= set(keys):
        raise VenueError("REFUSED (law 1): /venues response lacks id/country; keys served: " + ", ".join(sorted(keys)))
    unread: list[str] = []
    lists = saved_grounds(venues_dir, unread) or served      # no folder: this run's own answers, for (d) too
    held = defaultdict(set)                          # venue id -> the countries its stored rows hold
    for vid, vc, *_ in stored.values():
        if vid is not None and vc:
            held[vid].add(vc)
    grounds = []
    for mid, vid, hc, kickoff in rows:
        was, vc, rule, flag = stored.get(mid, (None, None, "", None))
        to_come = _to_come(kickoff, clock)
        if vid is None and not to_come:                              # a ground no longer served is no news of a game
            vid = was                                                # already played: the row keeps the one it has
        if vid is None or was != vid or vc is None:                  # else the country the row was stored with
            of = held.get(vid) or {v.get("country") for v in lists.get(vid, ())} | named.get(vid, set())
            choice = sorted(c for c in of if c)
        else:
            choice = [vc]
        grounds.append(Ground(mid, vid, hc, choice, kickoff, to_come, mid not in stored, NOT_ASKED in rule,
                              flag is not None and (was == vid or not to_come)))
    src, asked = _by_id_answers(grounds, Sources(lines, {}, two_grounds(lists)), kept_in, max_by_id_calls, client)
    asked["unread"] = unread + asked["unread"]
    out, table, finished = Counter(), Counter(), []
    with session_scope() as s:
        for g in grounds:
            vid, hc, vc, why = g.vid, g.home, g.country(src), g.basis(src)
            flag, rule, _ = derive(vid, vc, hc, src)
            r = s.get(IntlMatchVenue, g.mid)
            existing = r is not None
            if not existing:
                r = IntlMatchVenue(match_id=g.mid, rule=rule)        # a new row: no stored flag to move
                if why != NOT_ASKED and not g.to_come:
                    finished.append((g.mid, "no row", _flag(flag)))  # the first flag at this ground (857 item 1(b))
            elif why == NOT_ASKED and not g.unfinished and (g.known or not g.to_come):
                table["to_come_not_asked" if g.to_come else "played_not_asked"] += 1      # no news of it: as stored
                flag, rule = r.neutral_v3, r.rule
            elif (flag, rule) != (r.neutral_v3, r.rule):
                if g.to_come:
                    table["to_come"] += 1                            # derived at once (431 item 2(c))
                elif g.unfinished:
                    if why != NOT_ASKED:                             # else another ground, not asked either
                        finished.append((g.mid, _flag(r.neutral_v3), _flag(flag)))                       # 1(b) too
                else:
                    # A PLAYED row (or one with no stored kickoff): its flag and rule stay as stored until
                    # `intl-venue-override --apply` moves and receipts them; the venue it is served is stored below.
                    table["played_pending"] += 1
                    flag, rule = r.neutral_v3, r.rule
            if NOT_ASKED in rule:
                table["unasked"] += 1
                table["unasked_was_known"] += existing and r.neutral_v3 is not None
            if len(g.choice) > 1 and why in (NOT_ASKED, LINE) and vid not in src.answers:
                vc = None                                            # the answer that chooses between them is to come
            if existing and (r.venue_id, r.venue_country, r.home_country, r.neutral_v3, r.rule) != (
                    vid, vc, hc, flag, rule):
                r.derived_at = utc_now_naive()               # the flag's ingest time moves only when the row does
            r.venue_id, r.venue_country, r.home_country, r.neutral_v3, r.rule = vid, vc, hc, flag, rule
            s.add(r)
            out["unknown" if flag is None else "neutral" if flag else "home"] += 1
            if vid is not None and vid not in named:
                out["venue_not_in_any_queried_country"] += 1
    table["finished"] = len(finished)
    return {"plan": plan, "calls": calls, "venue_keys": dict(keys), "venues_resolved": len(named),
            "neutral_v3": dict(out), "lines": len(lines), "by_id": asked, "table": {k: table[k] for k in TABLE_COUNTS},
            "finished": finished}


TABLE_COUNTS = ("to_come", "finished", "played_pending", "to_come_not_asked", "played_not_asked", "unasked",
                "unasked_was_known")


@dataclass(frozen=True)
class Ground:
    """One row of an ingest, before its flag is derived: `choice` holds the countries the provider's answers give its
    ground, one where the row or another row of that ground already holds one."""
    mid: int
    vid: int | None
    home: str | None
    choice: list[str]
    kickoff: datetime | None
    to_come: bool
    new: bool
    unfinished: bool                                 # stored by an earlier run as NOT_ASKED
    known: bool                                      # holds a flag; not one to come whose ground this run changes

    @property
    def at_once(self) -> bool:
        return self.to_come or self.new or self.unfinished

    def country(self, src: Sources) -> str | None:
        return choose(self.choice, self.vid, src)

    def basis(self, src: Sources) -> str:
        return row_basis(self.vid, self.country(src), src, self.known)


def _saved_answer(venues_dir, country: str) -> dict | None:
    """One saved /venues?country answer, or None where there is none or it cannot be read: it is asked again."""
    if not venues_dir:
        return None
    try:
        with open(os.path.join(venues_dir, f"venues_{_slug(country)}.json")) as fh:
            payload = json.load(fh)
        vb.rows_of(payload)
    except (OSError, ValueError):
        return None
    return payload


def unsaved_countries(s, venues_dir) -> list[str]:
    """The home countries stored in intl_match_venue, whatever their row names, that have no saved answer: without one
    of them, which ids name different grounds (480 item 1(d)) is not read whole."""
    from sqlalchemy import select

    from src.db.schema import IntlMatchVenue
    stored = s.execute(select(IntlMatchVenue.home_country).distinct()).scalars()
    return sorted(c for c in stored if c and _saved_answer(venues_dir, c) is None)


def _save_answer(venues_dir, country: str, payload) -> None:
    """Kept whole or not at all, as a by-id answer is: a run killed here leaves no half-written answer, and one served
    in a shape that the next run could not read is not kept."""
    path = Path(venues_dir) / f"venues_{_slug(country)}.json"
    try:
        vb.rows_of(payload)
    except ValueError:
        return
    try:
        vb._keep(path, payload)
    except OSError as err:
        raise VenueError(f"REFUSED: the answer for {country} could not be kept ({err}); nothing written") from None


BY_ID_FAILURES = 3                                   # by-id calls that may fail in one run before it asks no more


def _by_id_answers(grounds: list[Ground], src: Sources, kept_in, cap, client) -> tuple[Sources, dict]:
    """The by-id answers of one ingest: those kept on this machine for every ground that waits for one, and one call,
    kept before it is used, for each ground without one that a row derived at once stands on: the soonest kickoff first,
    cap calls a run. A ground with a line needs its answer only to choose the country it is stored with, where the
    provider lists it under several: asked after the others, for a played row too, and passed over with no folder. A
    call that fails is passed over, so one ground never keeps the others waiting, and BY_ID_FAILURES of them end the
    asking. What is left is asked by the next run; the ingest goes on."""
    r = {"calls": 0, "kept": 0, "not_asked": 0, "stopped": None, "unread": []}
    why = {g.mid: g.basis(src) for g in grounds}
    wait = [g for g in grounds if why[g.mid] == NOT_ASKED or (why[g.mid] == LINE and len(g.choice) > 1)]
    n = len({g.vid for g in wait if g.at_once and why[g.mid] == NOT_ASKED})
    if n and not kept_in:
        raise VenueError(f"REFUSED: {n} grounds need the provider's answer by id (480 item 1(b)) and there is "
                         "no folder to keep it in: name --venues-dir; nothing written")
    if not wait or not kept_in:
        return src, r
    answers = {}
    for vid in sorted({g.vid for g in wait}):
        try:
            answers.update(vb.fetch([vid], kept_in, plan_only=True)["answers"])          # what is kept; nothing asked
        except vb.ByIdRefused:
            r["unread"].append(vb.answer_path(kept_in, vid).name)
    r["kept"] = len(answers)
    soonest = sorted((g for g in wait if g.at_once or why[g.mid] == LINE),  # a played row too
                     key=lambda g: (why[g.mid] == LINE, not g.to_come, g.kickoff or datetime.max, g.mid))
    ask = [vid for vid in dict.fromkeys(g.vid for g in soonest) if vid not in answers]
    unread, failed = set(r["unread"]), []
    try:
        for vid in ask:
            if r["calls"] >= cap or len(failed) >= BY_ID_FAILURES:
                break
            if vb.answer_path(kept_in, vid).name in unread:
                continue                                            # its file is there: never asked over, named instead
            client = client or vb._client()                         # one adapter: its pace is its own
            new = vb.fetch([vid], kept_in, max_calls=1, client=client)
            r["calls"] += new["calls"]
            answers.update(new["answers"])
            if new["stopped"]:
                failed.append(new["stopped"])
    except (vb.ByIdRefused, ValueError) as e:                       # no key, or no folder: nothing could be asked
        raise VenueError(f"REFUSED: {e}") from None
    r["not_asked"] = sum(1 for vid in ask if vid not in answers)
    if len(failed) >= BY_ID_FAILURES:
        failed.append(f"{BY_ID_FAILURES} calls failed: no more asked in this run")
    elif r["not_asked"] > len(failed) + sum(vb.answer_path(kept_in, v).name in unread for v in ask):
        failed.append(f"the call cap ({cap}) reached")
    r["stopped"] = "; ".join(failed) or None
    return Sources(src.lines, answers, src.two_grounds), r


class OverrideRefused(VenueError):
    """intl-venue-override refuses; nothing is written. `result`: the receipt read before the refusal, if any (an
    --apply refused by the cohort count still prints every row it would have changed)."""

    def __init__(self, msg: str, result: dict | None = None):
        super().__init__(msg)
        self.result = result


def rederive(apply: bool = False, cohort_ids: set[int] | None = None, s=None, venues_dir=None, by_id_dir=None) -> dict:
    """THE RE-DERIVATION (addendum 160 item 2(a)(b), on 480 item 1's table): every intl_match_venue row with a venue id
    or a flag, or whose rule names the table, derived again by derive() from the countries the ingest stored, the ruled
    lines, and the answers kept on this machine (nothing is fetched). A row changes when its neutral_v3 or its rule
    does. The receipt (b): "every row whose neutral_v3 changes, by competition-season, with the cohort fixtures among
    them named", each with its flag before and after (ARCHITECT 2026-11-19, addendum 427 item 3(c)).

    A row whose ground has no by-id answer kept here is left as stored and counted, never read as unknown; also where
    the ingest moved a played game to that ground and stored no country with it (ARCHITECT 2026-12-31, addendum 857 item
    1(c)). A row with no stored country is read with the one the ingest would store, so that both read it alike; no
    country is written here.

    `apply` False (the default): a DRY RUN, nothing written. `s`: a session to read through (`--db COPY`: the copy's
    mode=ro + immutable=1 session, addendum 346's fence); None reads the app's database. `apply` with `s` is refused:
    a copy is never written. `apply` writes only after every row is read, and only when the cohort is known, at most
    two cohort fixtures move (160 item 3: "If the receipt shows more than two cohort fixtures moving for any reason,
    it comes to me before the read"), the saved country answers were read (480 item 1(d)), that of every stored
    home country among them (ARCHITECT 2026-12-31, addendum 867 item 2(a)), and no row reads as not asked (480 item
    1(b); 857 item 1(c)); otherwise OverrideRefused and nothing is written. `cohort_ids` None: the frozen ids from the
    registry's verified file, no match row read for them."""
    if apply and s is not None:
        raise OverrideRefused("--apply writes the app's database and never a copy: --apply with --db is refused; "
                              "nothing written")
    folders = (venues_dir, by_id_folder(venues_dir, by_id_dir))
    if s is not None:
        return _rederive(s, False, cohort_ids, *folders)
    from sqlalchemy.exc import DBAPIError

    from src.db import database as dbm
    try:
        if not apply:                                    # the dry run reads mode=ro: nothing created, nothing written
            with dbm.readonly_scope() as s2:
                return _rederive(s2, False, cohort_ids, *folders)
        dbm._readonly_engine().dispose()                 # --apply: the app's database file must exist (never created)
        with dbm.session_scope() as s2:
            try:
                return _rederive(s2, True, cohort_ids, *folders)
            except BaseException:
                s2.rollback()
                raise
    except dbm.ReadOnlyRefused as e:
        raise OverrideRefused(f"{str(e).removeprefix('REFUSED: ')}; nothing read, nothing written") from None
    except DBAPIError as e:
        raise OverrideRefused(f"the app's database could not be read ({e.orig!r}); nothing written") from None


def _rederive(s, apply: bool, cohort_ids: set[int] | None, venues_dir, kept_in) -> dict:
    from sqlalchemy import or_, select

    from src.db.schema import Competition, IntlMatchVenue, Match, Team
    from src.timeutil import utc_now_naive

    q = (select(IntlMatchVenue, Match.id, Match.season, Match.utc_date, Match.home_team_id, Match.away_team_id,
                Competition.code)                    # no column of a score is read (480 item 1(e))
         .join(Match, Match.id == IntlMatchVenue.match_id)
         .join(Competition, Competition.id == Match.competition_id)
         .where(or_(IntlMatchVenue.venue_id.isnot(None), IntlMatchVenue.neutral_v3.isnot(None),
                    IntlMatchVenue.rule.contains(RULED_TAG)))
         .order_by(Match.utc_date, Match.id))
    try:
        lines, rows = load_lines(), s.execute(q).all()
        ids = {row[0].venue_id for row in rows if row[0].venue_id is not None}
        answers = vb.fetch(ids, kept_in, plan_only=True)["answers"] if kept_in else {}
        unsaved = unsaved_countries(s, venues_dir)       # first: an answer kept meanwhile is not taken for read
        lists = saved_grounds(venues_dir)
        src = Sources(lines, answers, two_grounds(lists))
    except (VenueError, vb.ByIdRefused) as e:
        raise OverrideRefused(f"{str(e).removeprefix('REFUSED: ')}; nothing written") from None
    out = {"rows_read": len(rows), "flag_changed": [], "rule_only": 0, "unchanged": 0, "applied": False,
           "lines": lines, "bases": Counter(), "ids": defaultdict(set), "fails": defaultdict(Counter),
           "kept_in": kept_in, "venues_dir": venues_dir, "two_grounds": src.two_grounds,
           "unsaved": unsaved,
           "left": [], "pending": []}         # match ids, for the read both ways (#336): left as stored, to be written
    if cohort_ids is None:
        cohort_ids, out["cohort"] = vb.cohort_ids()
    else:
        out["cohort"] = f"given ({len(cohort_ids)})"
    names, writes, held = {}, [], defaultdict(set)
    for v, *_ in rows:
        if v.venue_id is not None and v.venue_country:
            held[v.venue_id].add(v.venue_country)
    for v, mid, season, kickoff, home, away, code in rows:
        vc = v.venue_country
        if vc is None:                                            # as sync() would, so that both read the row alike
            vc = choose(held.get(v.venue_id) or {x.get("country") for x in (lists or {}).get(v.venue_id, ())},
                        v.venue_id, src)
        why = row_basis(v.venue_id, vc, src, v.neutral_v3 is not None)
        flag, rule, _ = derive(v.venue_id, vc, v.home_country, src)
        out["bases"][why] += 1
        if v.venue_id is not None:
            out["ids"][why].add(v.venue_id)
        if why in FAILS:
            out["fails"][v.venue_id][why] += 1
        if why == NOT_ASKED:
            out["left"].append(mid)                    # nothing is known of the condition yet: the row stays as stored
            continue
        if flag == v.neutral_v3 and rule == v.rule:
            out["unchanged"] += 1
            continue
        writes.append((v, flag, rule))
        out["pending"].append(mid)
        if flag == v.neutral_v3:
            out["rule_only"] += 1
            continue
        for tid in (home, away):
            if tid not in names:
                t = s.get(Team, tid)
                names[tid] = t.name if t else str(tid)
        out["flag_changed"].append({
            "match_id": mid, "code": code, "season": season, "kickoff": kickoff,
            "home": names[home], "away": names[away], "venue_id": v.venue_id,
            "venue_country": v.venue_country if why == LINE else vc, "home_country": v.home_country,
            "before": v.neutral_v3,
            "after": flag, "basis": why, "cohort": cohort_ids is not None and mid in cohort_ids})
    out["lines_unused"] = sorted(set(lines) - ids)
    spelled = {_norm(c) for row in rows for c in (row[0].venue_country, row[0].home_country)}
    out["lines_unmatched"] = sorted(i for i, o in lines.items() if o["country"] and _norm(o["country"]) not in spelled)
    out["cohort_known"] = cohort_ids is not None
    out["cohort_moving"] = sum(1 for x in out["flag_changed"] if x["cohort"])
    if not apply:
        s.rollback()
        return out
    refused = None
    if not out["cohort_known"]:
        refused = (f"the confirmation cohort could not be read ({out['cohort']}): --apply needs it to count the cohort "
                   "fixtures that move (160 item 3)")
    elif src.two_grounds is None or unsaved:             # before the count of what moves, which stands on the folder
        refused = (f"no saved country answer (venues_*.json) under {venues_dir} for stored home countries: "
                   f"{_ids(unsaved)}; which ids name different grounds is not read whole (480 item 1(d))")
    elif out["cohort_moving"] > 2:
        refused = (f"{out['cohort_moving']} cohort fixtures move (more than two): to the architect before the read "
                   "(addendum 160 item 3)")
    elif out["ids"][NOT_ASKED]:
        refused = (f"{len(out['ids'][NOT_ASKED])} venue ids have no line and no by-id answer kept under {kept_in} "
                   f"(480 item 1(b)): `intl-venue-by-id --db COPY --out-dir {kept_in}` asks and keeps them")
    if refused:
        s.rollback()
        raise OverrideRefused(f"{refused}; nothing written", result=out)
    now = utc_now_naive()
    for v, flag, rule in writes:
        v.neutral_v3, v.rule, v.derived_at = flag, rule, now        # the flag's ingest time moves with the row
    out["applied"] = True
    return out


def _flag(v) -> str:
    return "unknown" if v is None else "neutral" if v else "home"


def _ids(xs) -> str:
    return f"{len(xs)}" + (" (" + ", ".join(map(str, xs)) + ")" if xs else "")


PROVIDER_ROWS = ("THIS RECEIPT HOLDS THE PROVIDER'S ROWS: it goes to the architect and never on an Issue or a PR; only "
                 "the ruled table's own lines do (480 item 2)")


def rederive_lines(r: dict) -> list[str]:
    lines, changed, n_cohort = r["lines"], r["flag_changed"], r["cohort_moving"]
    L = [PROVIDER_ROWS,
         f"INTL-VENUE-OVERRIDE ({TABLE_RULING}){'' if r['applied'] else ' · DRY RUN: nothing written'} · the ruled "
         f"table has {len(lines)} lines:"]
    for vid, o in sorted(lines.items()):
        L.append(f"  - venue {vid} -> {o['country'] or UNKNOWN} · addendum {o['addendum']}, ruled {o['ruled']} · "
                 f"{o['basis']}")
    L.append(f"  lines at an id no stored row has: {_ids(r['lines_unused'])} · lines whose country no stored row "
             f"spells so (every game there reads neutral; read the spelling): {_ids(r['lines_unmatched'])}")
    L.append(f"  by-id answers read from {r['kept_in']} · saved country answers "
             + (f"read from {r['venues_dir']}" if r["two_grounds"] is not None
                else f"NOT READ, none under {r['venues_dir']}: ids that name different grounds are not known here")
             + (f" · NO ANSWER THERE for stored home countries: {_ids(r['unsaved'])}; --apply is refused"
                if r["unsaved"] else ""))
    L.append(f"  rows read (a venue id, a flag, or a rule that names the table) {r['rows_read']}: "
             + " · ".join(f"{k} {r['bases'][k]} (ids {len(r['ids'][k])})"
                          for k in (LINE, AGREES, NO_COUNTRY, *FAILS, NOT_ASKED) if r["bases"][k]))
    L.append("  ids with no country to compare, neither stored nor in a saved country answer (unknown): "
             + _ids(sorted(r["ids"][NO_COUNTRY])))
    L.append(f"  THE CONDITION FAILS AND NO LINE RULES IT (unknown): {len(r['fails'])} ids")
    for vid, c in sorted(r["fails"].items()):
        L.append(f"    - venue {vid} · " + ", ".join(f"{k}: {n} games" for k, n in sorted(c.items()))
                 + (" · " + "; ".join(r["two_grounds"][vid]) if TWO_GROUNDS in c else ""))
    L.append(f"  neutral_v3 changes {len(changed)} · rule text only {r['rule_only']} · unchanged {r['unchanged']} · "
             f"left as stored, no by-id answer kept {r['bases'][NOT_ASKED]} · the confirmation cohort: {r['cohort']} "
             "· cohort fixtures among the changes "
             + (str(n_cohort) if r["cohort_known"] else "UNKNOWN (cohort not read)"))
    by: dict = {}
    for x in changed:
        by.setdefault((x["code"], x["season"]), []).append(x)
    for (code, season), xs in sorted(by.items(), key=lambda kv: (str(kv[0][0]), str(kv[0][1]))):
        L.append(f"  {code} {season}: {len(xs)}")
        for x in xs:
            why = x["basis"] if x["venue_id"] is not None else "no venue id"
            L.append(f"    - match {x['match_id']} · {x['kickoff']:%Y-%m-%d} · {x['home']} v {x['away']} · venue "
                     f"{x['venue_id']} (provider: {x['venue_country'] or 'none'}; {why}) · home country "
                     f"{x['home_country'] or 'unknown'} · neutral_v3 {_flag(x['before'])} -> {_flag(x['after'])}"
                     + (" · COHORT FIXTURE" if x["cohort"] else ""))
    if r["cohort_known"] and n_cohort > 2:
        L.append(f"  STOP: {n_cohort} cohort fixtures move (more than two): to the architect before the read "
                 "(addendum 160 item 3)")
    return L


# ---------------------------------------------------------------------------
# VENUE-COUNTRY NORMALIZATION (ARCHITECT build lane 5, 2026-10-04; data lane
# only — intl-elo-v2 stays frozen through its window and never reads this).
# For every match v3 left unknown (intl_match_venue.neutral_v3 NULL):
#   1. venue id served but not in the route-B catalog (a venue in a country no
#      home team belongs to — "unmatched venues"): route A, /venues?id=<id>,
#      one call per distinct id, budget-capped, saved as venue_id_<id>.json and
#      replayed on a re-run;
#   2. no venue id served: the fixture's venue city, then its name, against
#      the saved /venues catalog — a UNIQUE country only (several countries =
#      ambiguous, refused and counted; never guessed);
#   3. country spelling: norm (NFKD, marks dropped, casefold) on both sides,
#      plus an OPTIONAL pinned alias file (--aliases). No alias is built in:
#      the receipt lists every home-country spelling with no exact match in
#      the venue vocabulary, so a ruling can pin it (law 1).
#   A NEUTRAL reading whose home-country spelling never appears as a venue
#   country in the catalog stays unknown ("alias needed"): a spelling gap
#   ("Korea Republic" vs "South Korea") must not read as a neutral venue.
# Stored in intl_venue_resolved; intl_match_venue is never touched.
# ---------------------------------------------------------------------------

RESOLVE_RULE = ("intl-venue-resolve (ARCHITECT lane 5, 2026-10-04; data lane, not read by intl-elo-v2): for rows "
                "with neutral_v3 NULL, venue country = /venues?id (route A) for venue ids outside the route-B "
                "catalog, else a UNIQUE city or name match in the saved /venues catalog; neutral_resolved = "
                "norm(venue country) != norm(home country) after the pinned aliases (if any); either unknown -> "
                "NULL with a reason. Derived by us — never a provider fact.")


def venue_catalog(venues_dir: str) -> dict[int, dict]:
    """venue id -> {country, city, name} from every saved /venues response
    (route B venues_<country>.json and route A venue_id_<id>.json)."""
    cat: dict[int, dict] = {}
    for f in sorted(glob.glob(os.path.join(venues_dir, "venue*.json"))):
        with open(f) as fh:
            payload = json.load(fh)
        for v in payload.get("response") or []:
            if v.get("id") is not None:
                cat[v["id"]] = {"country": v.get("country"), "city": v.get("city"), "name": v.get("name")}
    return cat


def fixture_venue_fields(save_dir: str) -> dict[str, dict]:
    """provider fixture id -> the served fixture.venue object ({id, name, city})."""
    out = {}
    for f in sorted(glob.glob(os.path.join(save_dir, "fixtures_*.json"))):
        with open(f) as fh:
            for it in json.load(fh).get("response") or []:
                fx = it.get("fixture") or {}
                if fx.get("id") is not None:
                    out[str(fx["id"])] = fx.get("venue") or {}
    return out


def _unique_index(cat: dict, field: str, norm) -> dict[str, set]:
    idx: dict[str, set] = {}
    for v in cat.values():
        k, c = norm(v.get(field)), v.get("country")
        if k and c:
            idx.setdefault(k, set()).add(c)
    return idx


def resolve(save_dir: str, venues_dir: str, aliases: dict | None = None, plan_only: bool = False,
            max_calls: int = 400, root: str | None = None, client=None) -> dict:
    from sqlalchemy import select

    from src.db.database import session_scope
    from src.db.schema import IntlMatchVenue, IntlVenueResolved, Match
    from src.ingestion.intl_history import norm_city

    root = root or os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    for d in (save_dir, venues_dir):
        if os.path.abspath(d).startswith(os.path.join(root, "data")):
            raise VenueError("REFUSED: never write or read venue files under data/ (law 5)")
    if not os.path.isdir(venues_dir):
        raise VenueError(f"REFUSED: --venues-dir {venues_dir} not found (the intl-venue-sync --venues-dir)")
    amap = {norm_city(k): norm_city(v) for k, v in (aliases or {}).items() if norm_city(k) and norm_city(v)}

    def ncountry(c):
        n = norm_city(c)
        return amap.get(n, n) if n else None

    fv = fixture_venue_fields(save_dir)
    cat = venue_catalog(venues_dir)
    with session_scope() as s:
        total = s.query(IntlMatchVenue).count()
        known_v3 = s.query(IntlMatchVenue).filter(IntlMatchVenue.neutral_v3.isnot(None)).count()
        rows = []
        for r, ext in s.execute(select(IntlMatchVenue, Match.external_ids)
                                .join(Match, Match.id == IntlMatchVenue.match_id)
                                .where(IntlMatchVenue.neutral_v3.is_(None))).all():
            rows.append({"match_id": r.match_id, "venue_id": r.venue_id, "venue_country": r.venue_country,
                         "home_country": r.home_country,
                         "fixture_venue": fv.get(str((ext or {}).get("api_football")), {})})
        s.rollback()
    reasons = Counter()
    for r in rows:
        if not r["home_country"]:
            reasons["home country unknown"] += 1
        elif r["venue_id"] is None:
            reasons["no venue id served"] += 1
        elif r["venue_id"] not in cat:
            reasons["venue id outside the route-B catalog"] += 1
        else:
            reasons["venue country not served"] += 1
    need = sorted({r["venue_id"] for r in rows if r["venue_id"] is not None and r["venue_id"] not in cat})
    to_fetch = [v for v in need if not os.path.exists(os.path.join(venues_dir, f"venue_id_{v}.json"))]
    plan = {"v3_rows": total, "v3_known": known_v3, "v3_unknown": len(rows), "reasons": dict(reasons),
            "route_a_ids": len(need), "route_a_calls": len(to_fetch)}
    if plan_only:
        return {"plan": plan}
    if len(to_fetch) > max_calls:
        raise VenueError(f"REFUSED: {len(to_fetch)} /venues?id calls > --max-calls {max_calls}")
    calls = 0
    if to_fetch and client is None:
        from src.adapters.api_football import APIFootballAdapter
        try:
            client = APIFootballAdapter()
        except ValueError as e:
            raise VenueError(f"REFUSED: {e}") from None
    for vid in to_fetch:
        payload = client._get("venues", {"id": vid})
        calls += 1
        with open(os.path.join(venues_dir, f"venue_id_{vid}.json"), "w") as fh:   # saved BEFORE use (replay)
            json.dump(payload, fh)
    if to_fetch:
        cat = venue_catalog(venues_dir)
    by_city = _unique_index(cat, "city", norm_city)
    by_name = _unique_index(cat, "name", norm_city)
    out, vocab_home, vocab_venue = Counter(), Counter(), set()
    vocab_venue.update(ncountry(v["country"]) for v in cat.values() if v.get("country"))
    with session_scope() as s:
        for r in rows:
            vc, src, why = None, None, None
            if r["venue_id"] is not None and r["venue_id"] in cat and cat[r["venue_id"]].get("country"):
                vc = cat[r["venue_id"]]["country"]
                src = "venues_by_id" if os.path.exists(os.path.join(venues_dir, f"venue_id_{r['venue_id']}.json")) \
                    else "venues_by_country"
            elif r["venue_id"] is not None:
                why = "venue id not served by /venues?id" if r["venue_id"] in need else "venue country not served"
            else:
                fvn = r["fixture_venue"] or {}
                for field, idx, tag in (("city", by_city, "city_match"), ("name", by_name, "name_match")):
                    hits = idx.get(norm_city(fvn.get(field)) or "", set())
                    if len(hits) == 1:
                        vc, src = next(iter(hits)), tag
                        break
                    if len(hits) > 1:
                        why = f"{field} {fvn.get(field)!r} in {len(hits)} countries (ambiguous, never guessed)"
                        break
                else:
                    why = "no venue id; city/name not in the /venues catalog" if (fvn.get("city") or fvn.get("name")) \
                        else "no venue id, city or name served"
            hc = r["home_country"]
            if hc:
                vocab_home[ncountry(hc)] += 1
            a, b = ncountry(vc), ncountry(hc)
            flag = None if a is None or b is None else a != b
            if flag and b not in vocab_venue:          # law 4: a spelling never served as a venue country
                flag, why = None, "home-country spelling not in the /venues vocabulary (alias needed)"
            if flag is None and why is None:
                why = "home country unknown" if b is None else "venue country unknown"
            row = s.get(IntlVenueResolved, r["match_id"]) or IntlVenueResolved(match_id=r["match_id"], rule=RESOLVE_RULE)
            row.venue_id, row.venue_country, row.home_country = r["venue_id"], vc, hc
            row.country_source, row.neutral_resolved, row.reason, row.rule = src, flag, (None if flag is not None else why), RESOLVE_RULE
            s.add(row)
            out[("resolved: " + ("neutral" if flag else "home") + f" via {src}") if flag is not None
                else ("unknown: city/name ambiguous across countries" if "ambiguous" in why else f"unknown: {why}")] += 1
    unmatched_spellings = sorted(k for k in vocab_home if k not in vocab_venue)
    resolved = sum(v for k, v in out.items() if k.startswith("resolved"))
    return {"plan": plan, "calls": calls, "catalog_venues": len(cat), "outcomes": dict(out), "resolved": resolved,
            "unflagged_before": len(rows), "unflagged_after": len(rows) - resolved,
            "home_spellings_not_in_venue_vocab": unmatched_spellings, "aliases": len(amap)}
