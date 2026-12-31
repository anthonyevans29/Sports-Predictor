"""
THE SECOND WAVE's READ (DEV 3, ARCHITECT addendum 565 item 3; extended by addendum 589 item 4), READ-ONLY, COUNTS
ONLY. Four modes: kalshi, status, copy (565 item 3) and pairing (589 item 4).

The ruling, verbatim (addendum 565 item 3, in part): "THE SECOND WAVE's READ IS AUTHORISED, counts only, two blocks of
mine. DEV 3, your questions:
 Q1 YES: Kalshi's current soccer series and their legs, for EL1 and CZE first, the nine in the pot and the ticker-only
 three beside them. From the laptop.
 Q2 YES: the football plan's daily limit as the provider's own status call serves it, and which plan the host's key
 holds (#554). At the host sitting. The plan's name and its limit are printed; no key value is.
 Q3 YES: whether the host stores EL1 and CZE 2026/27 rows, whether its whole-season list names them (yes or no, never
 the list), and CZE's remaining regular fixtures by round label. On the host's backup copy, read-only.
 Q4: with the declaration, not now. Q5: your default stands; the three are out of this wave.
 Q6: ruled from the read. If a league shows three legs and an odds share, market-only capture comes first and its
 close share is measured before any shadow date is written.
 ...
 DEV 3 — BUILD THE READ, read-only tooling of your own lane: one script with the three reads as three modes, each
 printing counts, tickers, round labels and a plan's name and limit, never a provider row, a price or a key. The
 laptop mode takes no database. The host modes read a copy opened mode=ro and immutable=1 and make one status call.
 Name the command and its arguments in the PR body; ship no block."

The extension, verbatim (ARCHITECT addendum 589 item 4): "NOTHING IS BUILT OR WIRED until the wave is ruled, and the
wave waits on three counts I do not have. So, ONE read-only PR on scripts/second_wave_read.py, counts only, no ticker
wired, no row written:
 (a) the copy mode takes the codes: the eleven pot codes, rows by season and status, the list yes or no;
 (b) a pairing mode: for each candidate series, its open events against the stored fixtures of a copy by the shared
 matcher: paired, refused and unpaired, as counts (568 item 1(c));
 (c) in the Kalshi mode, per series, the spread of each leg in cents as a distribution.
A reviewable head by Monday 2026-12-07 12:00 ET."
Addendum 568 item 1(c), verbatim: "For the nine in the pot and MYSL the ticker is a keyword match, a CANDIDATE: no
title was printed, and a ticker is a league's only when the matcher pairs its events with stored fixtures. A leg quoted
on both sides is a quote: not a spread, not a depth, not a close." Addendum 567 item 1(d): "A league's keyword can
match a neighbouring league's series ... I read every CANDIDATE by its ticker, never by the code it is printed under."

NOTHING HERE WAS CONFIRMED AGAINST A LIVE ANSWER, and nothing of 589 item 4's three reads either: the spread
distribution reads the served yes_bid_dollars / yes_ask_dollars strings the adapter's yes_quotes reads (a hypothesis
on what Kalshi serves for an open soccer leg), and the pairing mode's counts are the shared matcher's verdicts on a
copy this session never saw. The script was written where every provider host is refused by the
proxy. Every served field name below is a hypothesis taken from the shapes the repo already reads (each cited where
it is used); a required field the read cannot find REFUSES that read (law 1), never guessed. Every ticker and league
word typed here is a SEARCH KEYWORD (a hypothesis): the receipt prints what the listing SERVES, and marks a keyword
match CANDIDATE.

THE FOUR MODES

  kalshi  (Q1, the laptop). Takes NO database and imports nothing that opens one (src.adapters.kalshi: logging,
          datetime and requests; src.ingestion.kalshi_match and src.walters.k_receipt: stdlib only). Public data, no
          key. ONE series listing through the repo's own path (KalshiAdapter._get, find_series's params: GET /series
          with category=Sports, and unfiltered only when that serves no series; --listing all reads the unfiltered
          listing instead), every served cursor followed and a repeated cursor refused. It prints the listing's size,
          its category and tag vocabulary as served, and every series that looks like soccer (the word "soccer" in
          its title, category or tags, or a ticker the adapter maps or reserves for soccer; the rule is a hypothesis
          and says so), by TICKER only (no served title is printed). Then, in this order, EL1 and CZE, the nine in the pot (NED, POR, BEL, SCO, TUR, AUT, SUI,
          GRE, EL2) and the ticker-only three (2. Bundesliga, Brasileirao, MYSL): which served series match the
          reserved ticker (KalshiAdapter.SOCCER_SERIES_RESERVED; for EL1 and CZE alone, else SOCCER_GAME_SERIES,
          since addendum 731 item 4 mapped them; read from the adapter, never typed here), the
          ticker the 2026-10-07 receipt's comments name (an INFERENCE), or the league's search keywords (CANDIDATE;
          a candidate the soccer rule above does not pass is listed as NOT SOCCER and never read). For each matched
          series (exact, or a soccer CANDIDATE) whose ticker ends "GAME" (the game-winner shape every wired series has,
          kalshi.py resolve_soccer_series), its open events (GET /events) and open markets (GET /markets), both
          paged to the last cursor, as COUNTS: events listed, events with an open market, markets per event, events
          of exactly three legs with exactly one Tie leg (KalshiAdapter.is_tie_market, the repo's own Tie rule),
          and of those how many have every leg quoted on both sides (k_receipt.leg_two_sided over
          KalshiAdapter.yes_quotes: a COUNT, the quote never printed); and ONE event's legs as a count with its Tie
          legs counted (no leg label, no team name: the ruling's set is counts, tickers, round labels and a plan's
          name and limit). THE SPREAD DISTRIBUTION (589 item 4(c)): every open leg of the series, by leg position as
          the repo can tell it without a database (the Tie leg by KalshiAdapter.is_tie_market; the two other legs
          pooled as "team": home and away are known only after a pairing, so the kalshi mode never guesses them;
          the pairing mode counts its placed legs by side), counted into fixed whole-cent buckets, one per cent from
          0 to 29 and then 30+, so the soccer sync's spread guard (10 cents: kalshi_sync's max_spread 0.10, read
          from kalshi_replay.SOCCER_MAX_SPREAD) falls between two buckets; each bucketed leg is also counted within
          or over that guard as kalshi_match.place judges it (KalshiAdapter.spread_dollars, a float comparison: a
          leg at exactly 10 cents can fall either side). A leg's spread is its yes ask minus its
          yes bid, worked out exactly (Decimal) from the served strings, times 100, only for a leg k_receipt.
          leg_two_sided passes (0 < bid <= ask < 1); a spread that is not a whole number of cents is rounded UP
          (never shown narrower than served) and counted apart; a leg not quoted on both sides is counted apart as
          one-sided or none; a leg whose market does not carry both quote fields as keys is counted apart as NOT
          SERVED (law 4), and a series with open markets none of which carries both has its spread read REFUSED
          (law 1). Counts only: no quote, bid, ask or single spread leaves the function. The console shows the
          buckets with a count; the receipt holds every bucket. The category and tag vocabulary of the listing is printed with its counts so the soccer
          rule can be checked against what is served (served classification words, not a row; named in the PR body
          for the architect). Paced as the repo paces Kalshi: no sleep between calls, a
          429 asked again after 2 s and then 5 s (kalshi_history.Calls, addendum 104 item 2), every call and retry
          counted against --max-calls.
  status  (Q2, the host). EXACTLY ONE call: GET /status on the football provider (api_football.py's hosts and
          headers: v3.football.api-sports.io with x-apisports-key, or, when API_FOOTBALL_HOST names the RapidAPI
          host, its /v3 base with x-rapidapi-key and x-rapidapi-host). The key is read by its env NAME,
          API_FOOTBALL_KEY, from this process's environment ONLY: this script opens no .env, no host.env and no key
          file; how the environment reaches the run is the block's. It prints the NAME of the key used, never its
          value (every line passes a redaction of it), the subscription's plan and active flag and the requests'
          limit_day and current as served (basketball_source_probe.status_summary's fields), and every response
          header whose name holds "ratelimit". The account block is never read or printed. No retry: a 429 is a
          failed call. No redirect is followed (allow_redirects=False): a 3xx is a failed call, its status code
          printed and its Location never, so the one call stays one and the key header never reaches another host.
  copy    (Q3, the host's backup copy). --db COPY is required: refused under ANY directory named data (case ignored,
          as given or resolved, nhl_cohort_count's rule), by mlb_pitchers_gate.check_db (an existing file, never
          created, never the repo's data/ by path or by identity, never the app's configured database), and beside a
          -wal, -shm or -journal file (intl_shadow.copy_sidecars). Opened with sqlite3 on
          file:<copy>?mode=ro&immutable=1 (mlb_pitchers_gate.COPY_URI_QUERY; addendum 198 item 6(ii)); its sha256
          is taken before and after the read and a change refuses. It prints, for each code of --codes (default
          the eleven pot codes, 589 item 4(a): EL1, CZE, NED, POR, BEL, SCO, TUR, AUT, SUI, GRE, EL2, the LEAGUES
          table's "first" and "pot" groups; a code outside them is REFUSED, never read): the competition rows stored
          (count and stored sport), every stored season string with its match count, the rows by season and status
          (every stored season), and the 2026/27 matches by status (MatchStatus stored as the member NAME,
          schema.py:68-98). The whole-season list: --fullseason-list
          FILE, else SP_FULLSEASON_LIST as this process was started (the environment is snapshot in main() before
          any repo import can run load_dotenv, so a value only in the checkout's .env is never used; host.env is
          never opened); refused under any directory named data or the checkout's data/ (law 5, before any read),
          and refused when --out names the same file as --db or the list; parsed by sp_run.fullseason_entries
          (the list's ONE parser); prints only YES or NO per code of --codes (a line whose code is that code, and whether
          that line's season is written 2026/27) and the number of entries, NEVER a line of the list. The split
          (--split-code, default CZE, one of the eleven): CZE's NON-FINISHED
          2026/27 matches (status other than FINISHED, each status counted apart) by stored round label (matches.stage,
          api-football's league.round verbatim), each label placed by soccer_v23.placement_with_source (F3's
          soccer_expansion.placement first, then addendum 456's ruled table: "Championship Group - N" in CZE is
          PLAY-OFF, 456 item 4(a)) as regular, playoff or CANNOT PLACE. The REMAINING regular total counts only
          the statuses that are still fixtures to play, SCHEDULED, POSTPONED and LIVE (schema.py:68-98); every other
          non-FINISHED status (CANCELLED; STALE_ORPHAN, "never a fixture"; SETTLED_SCALAR; a word outside the enum)
          is printed apart as NOT REMAINING, never in the total. What this mode
          imports: the fence (mlb_pitchers_gate.check_db) imports config to compare the copy against the app's
          configured database, and config runs load_dotenv on the checkout's .env (nhl_cohort_count's precedent; this
          script reads nothing from what it loads: the list path comes from the snapshot taken before); the placement (soccer_v23) imports src.db.schema, SQLAlchemy's declarations
          with no engine. src.db.database, the module that builds the engine, is never imported.
  pairing (589 item 4(b); A NEW MODE: it runs ON THE LAPTOP, on a host copy the laptop holds). It reads Kalshi
          (public, no key; the kalshi mode's listing, open events and open markets, paged, paced and capped the same
          way, --max-calls) AND a copy (--db, the copy mode's fence: under no directory named data, check_db, no
          sidecar; opened file:<copy>?mode=ro&immutable=1 with sqlite3; sha256 before and after, a change refuses).
          The copy is read, re-hashed and closed BEFORE the first Kalshi call, so a refused copy makes no call. What
          it reads: for each code of --codes (default the eleven), the code's competition rows and every stored match
          with a kickoff, with its two teams' stored names (matches joined to teams, schema.py:133-193); held in
          memory, never printed. The series read are the kalshi mode's (the reserved ticker, EL1's and CZE's mapped one,
          the inferred one, and every keyword CANDIDATE the soccer rule passes, GAME shape only). For each series and
          each code, the series' open markets are placed by THE SHARED MATCHER, kalshi_match.place (one call per series
          and code, as the sync calls it per series; never a union of codes, so a cross-league fit cannot hide), on the
          code's stored games whose kickoff falls in kalshi_match.day_span of the markets (kalshi_sync.stored_games'
          rule, re-written over sqlite3 because kalshi_sync imports the engine module). The matcher's settings are the
          read-only replay's (kalshi_history.place_events): now 1970-01-01 and an unbounded window (in play and
          outside the window never decide a pairing), a constant price reader (no quote is read and NO_PRICE never
          fires), no spread guard, KalshiAdapter.is_tie_market for the Tie leg, and no name table (tables={}: no
          soccer series declares one; a declared series would be refused TABLE_UNREAD, the conservative outcome).
          Each event with an open market is then counted, by its legs' outcome: PAIRED (every leg placed), PAIRED
          IN PART (a leg placed, a leg refused; a fourth word, this script's, so a partial placement is never shown
          as paired), UNPAIRED (no leg placed, every leg refused NO_FIT: no stored game of THIS code fits the
          event's names) or REFUSED (no leg placed, any other reason). A REFUSED event is told apart: NAMES FITTED
          (a reason the matcher raises only after the names fitted this code's stored teams: PAIR_TIE, TWO_ROWS,
          DATE_TIE, TIME_GATE, NO_GAME_ON_DATE, TIME_TIE, OUTSIDE_WINDOW, SIDE_TIE, YES_UNKNOWN, IN_PLAY, BEHIND,
          TWO_CLAIMS), DECIDED BEFORE ANY STORED GAME (NO_PRICE, WIDE_SPREAD, TABLE_UNREAD, TABLE_UNREADABLE,
          NO_PAIR, TITLE_CONFLICT, NO_DATE: the same against every code, so nothing about this one) or ANOTHER;
          the sentinel's ambiguities (kalshi_match.legacy_counts' set) are counted beside them. That split is a
          HYPOTHESIS for the architect (568 item 1(c) does not define it); every reason is counted beside it, and a
          refusal is counted, never resolved. A code with more than one competition row is REFUSED for the pairing
          (the sync's scalar_one_or_none takes one), its matches never read; a code with none is NOT STORED,
          nothing placed and no outcome counted (never "unpaired"). The placed legs' spreads are counted
          by the side placed on (HOME, AWAY, DRAW), in the kalshi mode's buckets, counts only. Printed per series by
          TICKER first and the code it was found under second (567 item 1(d)), then one line per code: the counts,
          the events by the matcher's reason, the legs placed by side and their spreads.
          Never printed or written: a team name, a title, a leg label, a fixture id, a kickoff, a price, or the
          matcher's console lines (they name ids and kickoffs); a reason outside the matcher's own constants (a name
          table's reason names a team) is counted as "another reason" with its text withheld. Imports: the copy's
          fence (config, as in the copy mode) and the matcher's stdlib modules; src.db.database is never imported.

COMMANDS (named for the PR body; the architect writes the blocks):

    python3 scripts/second_wave_read.py kalshi [--listing sports|all] [--max-calls N] [--out FILE]
    python3 scripts/second_wave_read.py status [--out FILE]
    python3 scripts/second_wave_read.py copy --db COPY [--codes C1,C2,...] [--split-code CODE] [--fullseason-list FILE]
        [--out FILE]
    python3 scripts/second_wave_read.py pairing --db COPY [--codes C1,C2,...] [--listing sports|all] [--max-calls N]
        [--out FILE]

Every mode prints a header line naming addendum 565 item 3 (and 589 item 4) and the mode, and the number of requests
it made (copy: 0). --out FILE writes the same receipt as JSON (refused under any data/ directory, checked before any call). Never
printed or written: a price, a bid / ask / last / volume / open-interest field, a provider row as served, a key value,
the account block, a line of the whole-season list.

Exit (the repo's probe convention): 0 every read answered; 1 a call failed (network, HTTP, a redirect, a provider
error, an answer that is not JSON); 2 a read REFUSED (an option, the copy's fence, no key set, an answer of an
unexpected shape, a required field not served (the kalshi mode: no open market of a series carries both quote
fields), a listing left incomplete by the call cap, a code outside the eleven, a code with more than one competition
row (pairing), the shared matcher raising on a (series, code) (pairing; nothing counted for it), the whole-season list
not given, under data/, not UTF-8 or not parsed, --out under data/, the same file as --db or the list, or not writable,
before the run or when the receipt is written). No __pycache__ is written (sys.dont_write_bytecode). Python 3.10 is the floor (CONTRIBUTING.md).
"""
from __future__ import annotations

import sys

sys.dont_write_bytecode = True      # nothing is written anywhere but --out (nhl_cohort_count's rule)

import argparse  # noqa: E402
import json  # noqa: E402
import os  # noqa: E402
import re  # noqa: E402
import sqlite3  # noqa: E402
import time  # noqa: E402
from collections import Counter  # noqa: E402
from datetime import datetime, timezone  # noqa: E402
from decimal import ROUND_CEILING, Decimal, InvalidOperation  # noqa: E402
from pathlib import Path  # noqa: E402
from types import SimpleNamespace  # noqa: E402

import requests  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from src.adapters.kalshi import KalshiAdapter  # noqa: E402  (logging, datetime and requests only: no DB)
from src.ingestion import kalshi_match as km  # noqa: E402  (stdlib only: event_of)

OK, FAILED, REFUSED = 0, 1, 2
RULING = "ARCHITECT addendum 565 item 3; addendum 589 item 4"
HEADER = "SECOND WAVE READ ({}; DEV 3) · mode {} · read-only, counts only · {}"
UNCONFIRMED = "NOTHING HERE WAS CONFIRMED AGAINST A LIVE ANSWER: typed tickers and words are search keywords"

# ---- Q1: the leagues, in the ruling's order ---------------------------------------------------------------------
# reserved: the code whose reserved or mapped ticker the adapter holds: KalshiAdapter.SOCCER_SERIES_RESERVED, else
# SOCCER_GAME_SERIES (EL1 and CZE, mapped by addendum 731 item 4; read from the adapter at run time).
# inference: a ticker named only in kalshi.py's comments quoting the 2026-10-07 receipt (kalshi.py:217-218), a
# hypothesis. keywords: search words, each a hypothesis (law 1): a match by them is a CANDIDATE.
LEAGUES = (
    {"group": "first", "code": "EL1", "name": "EFL League One", "reserved": "EL1",
     "keywords": ("league one", "league 1", "efl l1")},
    {"group": "first", "code": "CZE", "name": "Czech first league", "reserved": "CZE",
     "keywords": ("czech", "chance liga", "fortuna liga")},
    {"group": "pot", "code": "NED", "name": "Eredivisie", "keywords": ("eredivisie", "netherlands", "dutch")},
    {"group": "pot", "code": "POR", "name": "Primeira Liga",
     "keywords": ("primeira", "liga portugal", "portugal", "portuguese")},
    {"group": "pot", "code": "BEL", "name": "Belgian Pro League",
     "keywords": ("belgian", "belgium", "jupiler", "pro league")},
    {"group": "pot", "code": "SCO", "name": "Scottish Premiership",
     "keywords": ("scottish", "scotland", "spfl", "premiership")},
    {"group": "pot", "code": "TUR", "name": "Super Lig",
     "keywords": ("super lig", "süper lig", "turkish", "turkey", "türkiye")},
    {"group": "pot", "code": "AUT", "name": "Austrian Bundesliga", "keywords": ("austrian", "austria")},
    {"group": "pot", "code": "SUI", "name": "Swiss Super League", "keywords": ("swiss", "switzerland")},
    {"group": "pot", "code": "GRE", "name": "Greek Super League", "keywords": ("greek", "greece")},
    {"group": "pot", "code": "EL2", "name": "EFL League Two", "keywords": ("league two", "league 2", "efl l2")},
    {"group": "ticker-only", "code": "BUNDESLIGA2", "name": "2. Bundesliga (INFERENCE)",
     "inference": "KXBUNDESLIGA2GAME", "keywords": ("2. bundesliga", "bundesliga 2")},
    {"group": "ticker-only", "code": "BRASILEIRO", "name": "Brasileirao (INFERENCE)",
     "inference": "KXBRASILEIROGAME", "keywords": ("brasileir", "brazil")},
    {"group": "ticker-only", "code": "MYSL", "name": "MYSL (a Tie leg seen on MYSL samples 2026-08-17, kalshi.py:266-267;"
     " no ticker in git)", "keywords": ("mysl", "malaysia")},
)
# 589 item 4(a): the eleven pot codes, the LEAGUES table's "first" and "pot" groups in the ruling's order (pinned
# against api_football._CODE_TO_LEAGUE_ID by the tests, never imported here: that module imports config and the schema)
POT_CODES = tuple(lg["code"] for lg in LEAGUES if lg["group"] in ("first", "pot"))
# 589 item 4(c): the spread distribution's fixed whole-cent buckets (labels only; a bucket's value is a count). One
# bucket per whole cent from 0 to 29, so the soccer sync's spread guard (10 cents: kalshi_sync.sync_kalshi_soccer's
# max_spread 0.10, kalshi_replay.SOCCER_MAX_SPREAD, read at run time) falls between two buckets, then one open bucket.
SPREAD_OPEN_FROM = 30
SPREAD_BUCKETS = tuple(str(c) for c in range(SPREAD_OPEN_FROM)) + ("{}+".format(SPREAD_OPEN_FROM),)
LEG_POSITIONS = ("tie", "team")               # the Tie leg (is_tie_market) and the two others, pooled: see leg_stats
PLACED_SIDES = ("HOME", "AWAY", "DRAW")       # the pairing mode's placed legs, by the side the matcher placed them on
QUOTE_FIELDS = ("yes_bid_dollars", "yes_ask_dollars")   # KalshiAdapter.yes_quotes' fields (a hypothesis, law 1)
SOCCER_WORD = "soccer"                        # the soccer filter's word (a hypothesis): title, category or tags
PAGE_LIMIT = 200                              # KalshiAdapter.open_markets_for_series's page size
MAX_PAGES = 50                                # per listing; reaching it with a cursor still served refuses
MAX_CALLS = 200                               # --max-calls default; every call and retry counts
RETRY_429_WAITS = (2, 5)                      # kalshi_history.RETRY_429_WAITS (addendum 104 item 2)
_wait = time.sleep                            # the tests replace it; the run waits for real


class Capped(RuntimeError):
    """The call cap was reached before a call: the listing is incomplete (REFUSED, never a partial count)."""


class ReadRefused(RuntimeError):
    """A read this script will not complete: exit 2, the reason printed."""


class Out:
    """Every printed line and the receipt pass through here: a secret value is replaced before it is shown
    (basketball_source_probe.Out's rule)."""

    def __init__(self):
        self.secrets: set = set()
        self.lines: list = []

    def redact(self, text: str) -> str:
        for s in sorted(self.secrets, key=len, reverse=True):
            if s:
                text = text.replace(s, "<redacted>")
        return text

    def __call__(self, line: str = "") -> None:
        line = self.redact(str(line))
        self.lines.append(line)
        print(line)


def _now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _shown(v) -> str:
    """A stored or served string for a line: quoted, non-printable characters escaped."""
    return repr(v)


# ---- Q1: Kalshi -------------------------------------------------------------------------------------------------

class CountedKalshi(KalshiAdapter):
    """KalshiAdapter whose every call is counted against a cap and recorded (path, params, outcome, never the body).
    A 429 alone is asked again after RETRY_429_WAITS, each retry a counted call (kalshi_history.Calls' rule)."""

    def __init__(self, *args, cap: int = MAX_CALLS, **kw):
        super().__init__(*args, **kw)
        self.cap = cap
        self.made = 0
        self.retries_429 = 0
        self.calls: list = []

    def _get(self, path: str, params: dict | None = None) -> dict:
        waits = list(RETRY_429_WAITS)
        while True:
            if self.made >= self.cap:
                raise Capped("the call cap ({}) was reached".format(self.cap))
            self.made += 1
            try:
                data = super()._get(path, params)
            except requests.HTTPError as e:
                status = getattr(getattr(e, "response", None), "status_code", None)
                if status == 429 and waits and self.made < self.cap:
                    self.retries_429 += 1
                    self.calls.append({"path": path, "params": params, "error": "HTTP 429, asked again"})
                    _wait(waits.pop(0))
                    continue
                self.calls.append({"path": path, "params": params, "error": "HTTP {}".format(status)})
                raise
            except Exception as e:
                self.calls.append({"path": path, "params": params, "error": type(e).__name__})
                raise
            self.calls.append({"path": path, "params": params, "error": None})
            return data


def read_pages(ad: CountedKalshi, path: str, key: str, params: dict | None) -> tuple:
    """(every item of `key` across the pages, pages read, cursor served at all). Paged by `cursor` to the page that
    serves none (kalshi_tennis.read_all's rule): a repeated cursor, MAX_PAGES reached with a cursor left, an answer
    that is not {key: [...]}, or an entry that is not an object REFUSES (ReadRefused), never a partial list. A failed
    call raises as it was raised (exit 1); the cap raises Capped (exit 2)."""
    out: list = []
    seen: set = set()
    cursor = None
    served_cursor = False
    for page in range(1, MAX_PAGES + 1):
        p = dict(params or {})
        if cursor:
            p["cursor"] = cursor
        data = ad._get(path, params=p or None)
        if not isinstance(data, dict) or not isinstance(data.get(key), list):
            shape = "keys {}".format(sorted(data)) if isinstance(data, dict) else type(data).__name__
            raise ReadRefused("/{} {}: page {} is not {{'{}': [...]}} ({})".format(
                path, json.dumps(params or {}, sort_keys=True), page, key, shape))
        bad = sum(1 for x in data[key] if not isinstance(x, dict))
        if bad:
            raise ReadRefused("/{} page {}: {} entries are not objects".format(path, page, bad))
        out.extend(data[key])
        cursor = data.get("cursor")
        if not cursor:
            return out, page, served_cursor
        served_cursor = True
        cursor = str(cursor)
        if cursor in seen:
            raise ReadRefused("/{} page {} served a cursor already read (the listing would loop)".format(path, page))
        seen.add(cursor)
    raise ReadRefused("/{}: {} pages read and a cursor is still served: incomplete".format(path, MAX_PAGES))


def read_listing(ad: CountedKalshi, which: str) -> tuple:
    """(the served series, a receipt line on how it was read). find_series's params: category=Sports first and the
    unfiltered listing only when that serves no series (kalshi.py:84-90); --listing all reads the unfiltered one."""
    tries = ({"category": "Sports"}, None) if which == "sports" else (None,)
    series: list = []
    how = ""
    for params in tries:
        series, pages, cur = read_pages(ad, "series", "series", params)
        how = "GET /series {} · {} page(s){}".format(json.dumps(params or {}), pages,
                                                   " (a cursor was served and followed)" if cur else "")
        if series:
            break
    return series, how


def _hay(s: dict) -> str:
    tags = s.get("tags")
    tags = " ".join(str(t) for t in tags) if isinstance(tags, list) else str(tags or "")
    return " ".join([str(s.get("title") or ""), str(s.get("category") or ""), tags, str(s.get("ticker") or "")]).lower()


def soccer_tickers() -> set:
    """Every ticker the adapter maps or reserves for soccer, upper case (read from the adapter)."""
    return {str(t).upper() for t in list(KalshiAdapter.SOCCER_GAME_SERIES.values())
            + list(KalshiAdapter.SOCCER_SERIES_RESERVED.values())}


def is_soccer(s: dict) -> bool:
    return SOCCER_WORD in _hay(s) or str(s.get("ticker") or "").upper() in soccer_tickers()


def is_game(ticker) -> bool:
    return str(ticker or "").upper().endswith("GAME")        # kalshi.py resolve_soccer_series's game-series rule


def league_matches(lg: dict, series: list) -> dict:
    """{'exact': [(served ticker, how)], 'candidates': [(served ticker, the keyword that matched, soccer?)]}. Exact:
    the served ticker equals (case ignored) the adapter's reserved or mapped ticker or the comment's inferred one.
    Candidates: a keyword found in title, category, tags or ticker (find_series's haystack), the exact ones excluded,
    each flagged by is_soccer: only a soccer candidate is read (a rugby "premiership" or a basketball "turkish" is never
    read)."""
    want = {}
    if lg.get("reserved"):
        t = KalshiAdapter.SOCCER_SERIES_RESERVED.get(lg["reserved"])
        mapped = KalshiAdapter.SOCCER_GAME_SERIES.get(lg["reserved"])
        if t:
            want[str(t).upper()] = "RESERVED in the adapter ({})".format(
                KalshiAdapter.SOCCER_SERIES_RESERVED_RULING.get(lg["reserved"], "ruling not named"))
        elif mapped:                                  # reserved until addendum 731 item 4 mapped it (EL1, CZE)
            want[str(mapped).upper()] = "MAPPED in the adapter (731 item 4)"
    if lg.get("inference"):
        want[lg["inference"].upper()] = "INFERENCE (kalshi.py comments quoting the 2026-10-07 receipt)"
    exact, cands = [], []
    for s in series:
        t = str(s.get("ticker") or "")
        if t.upper() in want:
            exact.append((t, want[t.upper()]))
            continue
        hay = _hay(s)
        kw = next((k for k in lg["keywords"] if k.lower() in hay), None)
        if kw:
            cands.append((t, kw, is_soccer(s)))
    return {"exact": exact, "candidates": cands, "wanted": sorted(want)}


def spread_bucket(cents: int) -> str:
    """The fixed bucket (SPREAD_BUCKETS) of a whole-cent spread: a label, never the value."""
    if cents >= SPREAD_OPEN_FROM:
        return SPREAD_BUCKETS[-1]
    return str(max(cents, 0))


def soccer_guard() -> float:
    """The soccer sync's spread guard in dollars, read from the repo (kalshi_replay.SOCCER_MAX_SPREAD, "the soccer
    sync's default guard"; kalshi_replay imports only the stdlib at module level), never typed here."""
    from src.ingestion.kalshi_replay import SOCCER_MAX_SPREAD
    return SOCCER_MAX_SPREAD


def _served_cents(market: dict) -> tuple:
    """(the leg's spread in whole cents, rounded UP, or None; whether it was not a whole number of cents). Worked out
    exactly from the served strings the adapter's yes_quotes reads (yes_bid_dollars, yes_ask_dollars): Decimal, never
    a float difference (0.4291 - 0.4137 is 1.5399... cents as floats). Called only for a leg leg_two_sided passes; the
    value never leaves leg_stats."""
    try:
        bid = Decimal(str(market.get("yes_bid_dollars")).strip())
        ask = Decimal(str(market.get("yes_ask_dollars")).strip())
        cents = (ask - bid) * 100
        whole = cents.to_integral_value(rounding=ROUND_CEILING)
    except (InvalidOperation, ValueError, ArithmeticError):
        return None, False
    if not whole.is_finite():
        return None, False
    return int(whole), whole != cents


def spread_counts(legs: list, positions: tuple) -> dict:
    """Counts only, from (position, market) pairs. A leg whose market does not carry BOTH quote fields (QUOTE_FIELDS
    absent as keys) is counted apart as NOT SERVED, never as one-sided (law 4: missing stays labelled). A leg that
    carries both is bucketed only when k_receipt.leg_two_sided passes over KalshiAdapter.yes_quotes (0 < bid <= ask
    < 1); every other such leg is counted under one_sided_or_none. A spread that is not a whole number of cents is
    rounded UP and counted apart. Each bucketed leg is also judged by the soccer sync's own guard, as kalshi_match.place
    judges it ((KalshiAdapter.spread_dollars(m) or 0) > the guard, a float comparison: a leg at exactly the guard can
    fall either side of it), and counted over or not. No quote, bid, ask or single spread is returned."""
    from src.walters.k_receipt import leg_two_sided
    guard = soccer_guard()
    dist = {pos: Counter() for pos in positions}
    one_sided, not_served, not_whole, unreadable = Counter(), Counter(), Counter(), Counter()
    within, over = Counter(), Counter()
    for pos, m in legs:
        if not all(f in m for f in QUOTE_FIELDS):
            not_served[pos] += 1
            continue
        if not leg_two_sided(*KalshiAdapter.yes_quotes(m)):
            one_sided[pos] += 1
            continue
        cents, frac = _served_cents(m)
        if cents is None:
            unreadable[pos] += 1
            continue
        dist[pos][spread_bucket(cents)] += 1
        if frac:
            not_whole[pos] += 1
        if (KalshiAdapter.spread_dollars(m) or 0) > guard:
            over[pos] += 1
        else:
            within[pos] += 1
    return {"spread_cents": {pos: {b: int(dist[pos][b]) for b in SPREAD_BUCKETS} for pos in positions},
            "legs_quote_fields_not_served": {pos: int(not_served[pos]) for pos in positions},
            "legs_one_sided_or_none": {pos: int(one_sided[pos]) for pos in positions},
            "spread_not_whole_cents_rounded_up": {pos: int(not_whole[pos]) for pos in positions},
            "spread_unreadable": {pos: int(unreadable[pos]) for pos in positions},
            "legs_within_the_soccer_guard": {pos: int(within[pos]) for pos in positions},
            "legs_over_the_soccer_guard": {pos: int(over[pos]) for pos in positions}}


def spread_distribution(markets: list) -> dict:
    """589 item 4(c): every open leg's spread as COUNTS in fixed whole-cent buckets, by leg position. The positions
    are what the repo tells without a database: "tie" (KalshiAdapter.is_tie_market) and "team" (the other legs,
    pooled: which is home and which away is the pairing's to say, never this mode's; the pairing mode counts its
    placed legs by side). spread_counts says what is bucketed and what is counted apart. Counts only."""
    return spread_counts([("tie" if KalshiAdapter.is_tie_market(m) else "team", m) for m in markets], LEG_POSITIONS)


def quote_fields_served(markets: list) -> bool:
    """Whether any market carries both quote fields as keys (a series with open markets and none that does has its
    spread read REFUSED: a required field not served, law 1)."""
    return any(all(f in m for f in QUOTE_FIELDS) for m in markets)


def bucket_text(buckets: dict) -> str:
    """The console form of one position's buckets: the buckets with a count only (every other bucket is 0; the
    receipt holds them all). Counts, never a quote."""
    got = {b: n for b, n in buckets.items() if n}
    return str(got) if got else "{} (every bucket 0)"


def spread_lines(st: dict, positions: tuple, indent: str = "      ") -> list:
    """The console lines of one spread distribution (spread_counts' keys): counts per bucket and the counts apart."""
    guard = soccer_guard()
    pos_text = lambda key: " · ".join("{} {}".format(p.lower(), st[key][p]) for p in positions)  # noqa: E731
    return [
        "{}SPREAD PER LEG, whole cents (yes ask minus yes bid, exact, rounded up; legs quoted both sides only; one "
        "bucket per cent 0 to {}, then {}; the buckets with a count shown, the receipt holds every bucket; no quote "
        "printed): {}".format(indent, SPREAD_OPEN_FROM - 1, SPREAD_BUCKETS[-1], " · ".join(
            "{} {}".format(p.lower(), bucket_text(st["spread_cents"][p])) for p in positions)),
        "{}  the soccer sync's spread guard ({} cents: kalshi_sync max_spread, kalshi_replay.SOCCER_MAX_SPREAD; "
        "judged as kalshi_match.place judges it): within {} · over it (WIDE_SPREAD live) {}".format(
            indent, int(round(guard * 100)), pos_text("legs_within_the_soccer_guard"),
            pos_text("legs_over_the_soccer_guard")),
        "{}  quote fields not served: {} · legs not quoted both sides: {} · spreads not a whole cent (rounded up): "
        "{} · unreadable: {}".format(indent, pos_text("legs_quote_fields_not_served"),
                                     pos_text("legs_one_sided_or_none"),
                                     pos_text("spread_not_whole_cents_rounded_up"), pos_text("spread_unreadable"))]


def leg_stats(events: list, markets: list) -> dict:
    """Counts only, from the open events and markets of one series. Markets are grouped by km.event_of; the Tie leg
    is KalshiAdapter.is_tie_market; a two-sided leg is k_receipt.leg_two_sided over KalshiAdapter.yes_quotes. Never a
    price: the quotes are read to count, and no value leaves this function (spread_distribution's buckets are
    counts)."""
    from src.walters.k_receipt import leg_two_sided
    by_event: dict = {}
    for m in markets:
        by_event.setdefault(km.event_of(m), []).append(m)
    listed = {str(e.get("event_ticker")) for e in events if e.get("event_ticker")}
    legs = Counter()
    three_tie = []
    tie_not_three = 0
    for ev, mks in by_event.items():
        ties = sum(1 for m in mks if KalshiAdapter.is_tie_market(m))
        legs[len(mks)] += 1
        if len(mks) == 3 and ties == 1:
            three_tie.append(ev)
        elif ties:
            tie_not_three += 1
    quoted = 0
    for ev in three_tie:
        if all(leg_two_sided(*KalshiAdapter.yes_quotes(m)) for m in by_event[ev]):
            quoted += 1
    sample_ev = sorted(three_tie)[0] if three_tie else (sorted(by_event)[0] if by_event else None)
    sample = {}
    if sample_ev is not None:              # counts only: no leg label (a team name) leaves this function
        sample = {"legs": len(by_event[sample_ev]),
                  "tie_legs": sum(1 for m in by_event[sample_ev] if KalshiAdapter.is_tie_market(m))}
    return {"events_listed": len(events), "events_listed_distinct": len(listed), "markets": len(markets),
            "events_with_open_markets": len(by_event),
            "listed_without_open_market": len(listed - set(by_event)) if listed else None,
            "legs_per_event": {str(k): v for k, v in sorted(legs.items())},
            "three_legs_one_tie": len(three_tie), "three_legs_one_tie_all_two_sided": quoted,
            "events_with_tie_not_three_legs": tie_not_three,
            "sample_event": sample_ev, "sample_legs": sample, **spread_distribution(markets),
            "quote_fields_served": quote_fields_served(markets)}


def read_open(ad: CountedKalshi, ticker: str) -> tuple:
    """(open events, open markets, events pages, markets pages) of one series, each paged to its last cursor."""
    events, ep, _ = read_pages(ad, "events", "events",
                               {"series_ticker": ticker, "status": "open", "limit": PAGE_LIMIT})
    markets, mp_, _ = read_pages(ad, "markets", "markets",
                                 {"series_ticker": ticker, "status": "open", "limit": PAGE_LIMIT})
    return events, markets, ep, mp_


def read_series(ad: CountedKalshi, ticker: str) -> dict:
    events, markets, ep, mp_ = read_open(ad, ticker)
    st = leg_stats(events, markets)
    st.update(events_pages=ep, markets_pages=mp_)
    return st


def read_targets(ad: CountedKalshi, a, say: Out, rec: dict) -> tuple:
    """The kalshi mode's listing half, shared with the pairing mode: (exit code or None when the listing was read,
    the GAME series to read in the ruling's order, {ticker: [the codes it was found under]}). Prints the listing's
    vocabulary, the soccer series by ticker and every league's SERVED / CANDIDATE / NOT SOCCER / NOT SERVED lines."""
    rec.setdefault("leagues", [])
    try:
        series, how = read_listing(ad, a.listing)
    except Capped as e:
        say("  REFUSED: the series listing: {}; nothing read".format(e))
        return REFUSED, [], {}
    except ReadRefused as e:
        say("  REFUSED: the series listing: {}".format(e))
        return REFUSED, [], {}
    except Exception as e:
        say("  FAILED: the series listing did not answer ({})".format(
            ad.calls[-1]["error"] if ad.calls and ad.calls[-1]["error"] else type(e).__name__))
        return FAILED, [], {}
    cats = Counter(str(s.get("category")) for s in series)
    tags = Counter(str(t) for s in series for t in (s.get("tags") if isinstance(s.get("tags"), list) else []))
    say("  LISTING: {} · {} series served".format(how, len(series)))
    say("  categories as served: {}".format(dict(sorted(cats.items()))))
    say("  tags as served ({} distinct): {}".format(len(tags), dict(sorted(tags.items()))))
    soccer = sorted((s for s in series if is_soccer(s)), key=lambda s: str(s.get("ticker") or ""))
    rec.update(listing_how=how, series_served=len(series), categories=dict(cats), tags=dict(tags),
               soccer=[{"ticker": s.get("ticker"), "game": is_game(s.get("ticker"))} for s in soccer])
    say("  SOCCER SERIES SERVED ({}; the rule, a hypothesis: the word {!r} in title, category or tags, or a ticker "
        "the adapter maps or reserves for soccer; GAME = a ticker ending GAME; tickers only):".format(
            len(soccer), SOCCER_WORD))
    for s in soccer:
        say("    {}{}".format(s.get("ticker"), " · GAME" if is_game(s.get("ticker")) else ""))
    to_read: list = []
    found: dict = {}
    for lg in LEAGUES:
        m = league_matches(lg, series)
        rec["leagues"].append({"group": lg["group"], "code": lg["code"], "name": lg["name"],
                               "keywords": list(lg["keywords"]), "wanted_tickers": m["wanted"],
                               "exact": [{"ticker": t, "how": h} for t, h in m["exact"]],
                               "candidates": [{"ticker": t, "keyword": k, "soccer": sc}
                                              for t, k, sc in m["candidates"]]})
        say("\n  [{}] {} · {} · tickers looked for: {} · search keywords (hypotheses): {}".format(
            lg["group"], lg["code"], lg["name"], ", ".join(m["wanted"]) or "none", ", ".join(lg["keywords"])))
        if not m["exact"] and not m["candidates"]:
            say("    no served series matches")
        for t, h in m["exact"]:
            say("    SERVED {} · {}{}".format(t, h, " · GAME" if is_game(t) else ""))
        for t, k, sc in m["candidates"]:
            say("    CANDIDATE {} · matched keyword {!r} (a hypothesis){}{}".format(
                t, k, " · GAME" if is_game(t) else "",
                "" if sc else " · NOT SOCCER by the rule above: listed, never read"))
        for w in m["wanted"]:
            if w not in {t.upper() for t, _ in m["exact"]}:
                say("    NOT SERVED: {} is not in this listing".format(w))
        for t in [t for t, _ in m["exact"]] + [t for t, _, sc in m["candidates"] if sc]:
            if is_game(t) and t not in to_read:
                to_read.append(t)
            if is_game(t) and lg["code"] not in found.setdefault(t, []):
                found[t].append(lg["code"])
    return None, to_read, found


def kalshi_mode(a, say: Out, env=None, adapter: CountedKalshi | None = None) -> tuple:
    ad = adapter or CountedKalshi(cap=a.max_calls)
    rec: dict = {"mode": "kalshi", "base": ad.base, "listing": a.listing, "leagues": [], "series_read": {}}
    say("  " + UNCONFIRMED + ". Public data, no key; no database is opened or imported.")
    rc, to_read, _ = read_targets(ad, a, say, rec)
    if rc is not None:
        return rc, rec, ad.made
    rc = OK
    say("\n  GAME SERIES READ ({}; open events and open markets, counts only, no price):".format(len(to_read)))
    for t in to_read:
        try:
            st = read_series(ad, t)
        except Capped as e:
            say("    {}: REFUSED: {}; this and every later series NOT READ".format(t, e))
            rec["series_read"][t] = {"refused": str(e)}
            rc = max(rc, REFUSED)
            break
        except ReadRefused as e:
            say("    {}: REFUSED: {}".format(t, e))
            rec["series_read"][t] = {"refused": str(e)}
            rc = max(rc, REFUSED)
            continue
        except Exception as e:
            why = ad.calls[-1]["error"] if ad.calls and ad.calls[-1]["error"] else type(e).__name__
            say("    {}: FAILED ({})".format(t, why))
            rec["series_read"][t] = {"failed": why}
            rc = max(rc, FAILED)
            continue
        rec["series_read"][t] = st
        say("    {}: events listed {} · events with an open market {} · open markets {} · legs per event {}".format(
            t, st["events_listed"], st["events_with_open_markets"], st["markets"], st["legs_per_event"]))
        say("      three legs with one Tie leg: {} · of those, every leg quoted both sides: {} · events with a Tie "
            "leg but not three legs: {}".format(st["three_legs_one_tie"], st["three_legs_one_tie_all_two_sided"],
                                               st["events_with_tie_not_three_legs"]))
        if st["sample_event"] is not None:
            say("      one event ({}): {} legs, of which Tie legs {} (labels not printed)".format(
                st["sample_event"], st["sample_legs"]["legs"], st["sample_legs"]["tie_legs"]))
        for ln in spread_lines(st, LEG_POSITIONS):
            say(ln)
        if st["markets"] and not st["quote_fields_served"]:
            say("      REFUSED: the spread read: no open market of {} carries both {} (law 1: not served, never read "
                "as one-sided)".format(t, " and ".join(QUOTE_FIELDS)))
            rc = max(rc, REFUSED)
    rec["retries_429"] = ad.retries_429
    rec["calls"] = [{"path": c["path"], "params": c["params"], "error": c["error"]} for c in ad.calls]
    return rc, rec, ad.made


# ---- Q2: the football plan --------------------------------------------------------------------------------------

KEY_NAME = "API_FOOTBALL_KEY"                 # config.py:48 (Settings.load); BACKLOG #554: both machines read it
HOST_NAME = "API_FOOTBALL_HOST"               # config.py:49
HOST_DIRECT = "v3.football.api-sports.io"     # api_football.py _HOST_DIRECT
HOST_RAPID = "api-football-v1.p.rapidapi.com"  # api_football.py _HOST_RAPID


def status_target(env) -> tuple:
    """(url, headers, host) as APIFootballAdapter.__init__ builds them (api_football.py:211-222)."""
    host = (env.get(HOST_NAME) or "").strip() or HOST_DIRECT
    key = (env.get(KEY_NAME) or "").strip()
    if host == HOST_RAPID:
        return "https://{}/v3/status".format(host), {"x-rapidapi-key": key, "x-rapidapi-host": host}, host
    return "https://{}/status".format(host), {"x-apisports-key": key}, host


def status_mode(a, say: Out, env=None) -> tuple:
    env = os.environ if env is None else env
    raw = env.get(KEY_NAME) or ""
    say.secrets.update(x for x in (raw, raw.strip()) if x.strip())
    rec: dict = {"mode": "status", "key_name": KEY_NAME}
    if not raw.strip():
        say("  REFUSED: {} is not set in this process's environment (this script opens no env file); no call "
            "made".format(KEY_NAME))
        return REFUSED, rec, 0
    url, headers, host = status_target(env)
    rec["host"] = host
    say("  key used: {} (the value is never printed) · host {} ({})".format(
        KEY_NAME, host, "{} set".format(HOST_NAME) if (env.get(HOST_NAME) or "").strip() else "the adapter's default"))
    try:
        r = requests.get(url, headers=headers, timeout=30, allow_redirects=False)   # one call, the key stays here
    except Exception as e:
        say("  FAILED: GET /status did not answer ({})".format(type(e).__name__))
        return FAILED, rec, 1
    hdr = {k: v for k, v in dict(r.headers or {}).items() if "ratelimit" in str(k).lower()}
    rec["http"] = r.status_code
    rec["rate_limit_headers"] = hdr
    say("  GET /status · HTTP {} · rate-limit headers as served {}".format(r.status_code, hdr))
    if 300 <= int(r.status_code or 0) < 400:
        say("  FAILED: HTTP {} (a redirect, not followed; its target is not printed)".format(r.status_code))
        return FAILED, rec, 1
    if r.status_code != 200:
        say("  FAILED: HTTP {}".format(r.status_code))
        return FAILED, rec, 1
    try:
        body = r.json()
    except ValueError:
        say("  FAILED: the answer is not JSON")
        return FAILED, rec, 1
    errs = body.get("errors") if isinstance(body, dict) else None
    if errs and (errs if isinstance(errs, list) else list(errs.values()) if isinstance(errs, dict) else [errs]):
        say("  FAILED: the provider answered with errors (keys: {})".format(
            sorted(errs) if isinstance(errs, dict) else "a list of {}".format(len(errs))))
        return FAILED, rec, 1
    resp = body.get("response") if isinstance(body, dict) else None
    if not isinstance(resp, dict):
        say("  REFUSED: /status 'response' is {}, not an object".format(type(resp).__name__))
        return REFUSED, rec, 1
    sub = resp.get("subscription") if isinstance(resp.get("subscription"), dict) else {}
    req = resp.get("requests") if isinstance(resp.get("requests"), dict) else {}
    plan = {k: sub.get(k) for k in ("plan", "active")}
    reqs = {k: req.get(k) for k in ("limit_day", "current")}
    rec.update(subscription=plan, requests=reqs)
    say("  PLAN: {} · active {}".format(_shown(plan["plan"]), plan["active"]))
    say("  DAILY LIMIT: limit_day {} · current {} (requests today, as served)".format(
        reqs["limit_day"], reqs["current"]))
    missing = [n for n, v in (("response.subscription.plan", plan["plan"]),
                              ("response.requests.limit_day", reqs["limit_day"])) if v is None]
    if missing:
        say("  REFUSED: not served: {} (law 1: never guessed)".format(", ".join(missing)))
        return REFUSED, rec, 1
    return OK, rec, 1


# ---- Q3: the host's backup copy ---------------------------------------------------------------------------------

SEASON = "2026/27"                            # api_football.py:818: a two-year league season, stored "2026/27"
COPY_CODES = POT_CODES                        # 589 item 4(a): --codes' default, the eleven
SPLIT_CODE = "CZE"                            # --split-code's default (565 item 3's Q3)
COPY_TABLES = ("competitions", "matches")
FINISHED = "FINISHED"                         # MatchStatus member NAME, as stored (schema.py:68-98)
# The statuses that are still fixtures to play (schema.py:68-98): CANCELLED is not one; STALE_ORPHAN is "never a
# fixture, never an odds target"; SETTLED_SCALAR did not occur. Anything outside this set is NOT REMAINING (law 4).
REMAINING = ("SCHEDULED", "POSTPONED", "LIVE")
LIST_ENV = "SP_FULLSEASON_LIST"


def _named_data(p) -> str | None:
    try:
        q = Path(str(p)).expanduser()
        parts = list(q.parts) + list(q.resolve().parts)
    except (RuntimeError, OSError) as e:
        return "{} cannot be resolved ({})".format(p, type(e).__name__)
    if any(x.casefold() == "data" for x in parts):
        return "{} is under a directory named data (law 5); name a path outside it".format(p)
    return None


def copy_uri(path: Path) -> str:
    from src.walters import mlb_pitchers_gate as mp
    return path.as_uri() + mp.COPY_URI_QUERY


def check_copy(db) -> Path:
    from src.walters import intl_shadow as us
    from src.walters import mlb_pitchers_gate as mp
    if db is None or not str(db).strip():
        raise ReadRefused("--db COPY is required (a .backup copy outside data/)")
    why = _named_data(db)
    if why:
        raise ReadRefused("--db " + why + "; nothing read")
    try:
        path = mp.check_db(db)
    except mp.GateRefused as e:
        raise ReadRefused("{}; nothing read".format(e))
    try:
        sides = us.copy_sidecars(path)
    except OSError as e:
        raise ReadRefused("--db {}: a sidecar beside it cannot be checked ({}); nothing read".format(
            db, type(e).__name__))
    if sides:
        raise ReadRefused("--db {} has a sidecar ({}): not a fresh .backup copy; immutable=1 would ignore it; "
                          "nothing read".format(db, ", ".join(sides)))
    return path


def parse_codes(text) -> tuple:
    """--codes: comma-separated, each one of the eleven pot codes exactly as written (589 item 4(a)); a code outside
    them, or none at all, REFUSES (ReadRefused): never read, never folded to another code."""
    if text is None:
        return COPY_CODES
    got = [c.strip() for c in str(text).split(",") if c.strip()]
    bad = [c for c in got if c not in POT_CODES]
    if not got:
        raise ReadRefused("--codes names no code; the eleven are {}".format(",".join(POT_CODES)))
    if bad:
        raise ReadRefused("--codes {}: not among the eleven pot codes ({}); nothing read".format(
            ", ".join(_shown(c) for c in bad), ",".join(POT_CODES)))
    return tuple(dict.fromkeys(got))


def read_copy(con, codes=COPY_CODES, split_code=SPLIT_CODE) -> dict:
    """Counts only. Competitions by code alone (soccer_expansion._comp's filter); matches joined on competition_id."""
    from src.walters import soccer_v23 as v23
    out: dict = {"codes": {}}
    for code in codes:
        comps = con.execute("SELECT id, sport FROM competitions WHERE code = ?", (code,)).fetchall()
        ids = [r[0] for r in comps]
        qs = ",".join("?" * len(ids))
        seasons, by_status, season_status = {}, {}, {}
        if ids:
            seasons = dict(con.execute(
                "SELECT season, COUNT(*) FROM matches WHERE competition_id IN ({}) GROUP BY season "
                "ORDER BY season".format(qs), ids).fetchall())
            for season, status, n in con.execute(
                    "SELECT season, status, COUNT(*) FROM matches WHERE competition_id IN ({}) GROUP BY season, "
                    "status ORDER BY season, status".format(qs), ids).fetchall():
                season_status.setdefault(season, {})[status] = n
            by_status = dict(con.execute(
                "SELECT status, COUNT(*) FROM matches WHERE competition_id IN ({}) AND season = ? GROUP BY status "
                "ORDER BY status".format(qs), ids + [SEASON]).fetchall())
        out["codes"][code] = {"competitions": len(comps), "sport": sorted({str(r[1]) for r in comps}),
                              "seasons": seasons, "rows_by_season_and_status": season_status,
                              "season_by_status": by_status}
    ids = [r[0] for r in con.execute("SELECT id FROM competitions WHERE code = ?", (split_code,)).fetchall()]
    labels: dict = {}
    if ids:
        rows = con.execute(
            "SELECT stage, status, COUNT(*) FROM matches WHERE competition_id IN ({}) AND season = ? AND status != ? "
            "GROUP BY stage, status".format(",".join("?" * len(ids))), ids + [SEASON, FINISHED]).fetchall()
        for stage, status, n in rows:
            labels.setdefault(stage, Counter())[str(status)] += n
    placed = []
    regular, regular_not = Counter(), Counter()
    for stage in sorted(labels, key=lambda x: (x is None, str(x))):
        pl, by_ruling = v23.placement_with_source(split_code, stage)
        st = labels[stage]
        rem = Counter({k: v for k, v in st.items() if k in REMAINING})
        rest = Counter({k: v for k, v in st.items() if k not in REMAINING})
        placed.append({"label": stage, "placement": pl or "CANNOT PLACE",
                       "source": ("addendum 456 (ruled table)" if by_ruling else
                                  "soccer_expansion.placement (F3)" if pl else "none"),
                       "by_status": dict(sorted(st.items())), "n": sum(rem.values()),
                       "not_remaining": sum(rest.values())})
        if pl == "regular":
            regular.update(rem)
            regular_not.update(rest)
    out["split"] = {"code": split_code, "season": SEASON, "remaining_statuses": list(REMAINING), "labels": placed,
                    "regular_total": sum(regular.values()), "regular_by_status": dict(sorted(regular.items())),
                    "regular_not_remaining_total": sum(regular_not.values()),
                    "regular_not_remaining_by_status": dict(sorted(regular_not.items()))}
    return out


def list_answer(path, codes=COPY_CODES) -> dict:
    """YES or NO per code, the entries counted; never a line. A list that does not parse is REFUSED by its line
    number only (fullseason_entries' message quotes the line, so it is never shown)."""
    import importlib.util
    spec = importlib.util.spec_from_file_location("_sp_run_for_second_wave", ROOT / "deploy" / "hosting" / "sp_run.py")
    sp_run = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(sp_run)
    try:
        entries = sp_run.fullseason_entries(path)
    except UnicodeDecodeError:                 # a ValueError too: named for what it is, its bytes never printed
        raise ReadRefused("the whole-season list is not UTF-8 text (its bytes are not printed)")
    except ValueError as e:
        m = re.search(r" line (\d+): ", str(e))
        raise ReadRefused("the whole-season list does not parse (line {}: not CODE|SEASON; its text is not "
                          "printed)".format(m.group(1) if m else "?"))
    except OSError as e:
        raise ReadRefused("the whole-season list cannot be read ({})".format(type(e).__name__))
    ans = {"entries": len(entries)}
    for code in codes:
        mine = [e for e in entries if e[2] == code]
        ans[code] = {"named": bool(mine), "with_season_{}".format(SEASON): any(e[3] == SEASON for e in mine)}
    return ans


def list_path(a, env) -> tuple:
    """(the whole-season list's path or None, where it came from). `env` is the snapshot main() took before any
    repo import, so a value config's load_dotenv put in os.environ later is never read."""
    if getattr(a, "fullseason_list", None):
        return a.fullseason_list, "--fullseason-list"
    v = (env.get(LIST_ENV) or "").strip()
    return (v, "{} as this process was started".format(LIST_ENV)) if v else (None, "not given")


def copy_mode(a, say: Out, env=None) -> tuple:
    from src.walters import intl_shadow as us
    env = dict(os.environ) if env is None else env
    lp, lp_from = list_path(a, env)            # read BEFORE check_copy imports config (load_dotenv)
    codes = tuple(getattr(a, "codes", None) or COPY_CODES)
    split_code = getattr(a, "split_code", None) or SPLIT_CODE
    rec: dict = {"mode": "copy", "season": SEASON, "codes_asked": list(codes)}
    say("  no network: this mode makes no call. Codes ({}): {}".format(len(codes), ", ".join(codes)))
    try:
        path = check_copy(a.db)
    except ReadRefused as e:
        say("  REFUSED: {}".format(e))
        return REFUSED, rec, 0
    try:
        sha_before = us.copy_sha256(path)
    except OSError as e:
        say("  REFUSED: the copy could not be hashed ({}); nothing read".format(type(e).__name__))
        return REFUSED, rec, 0
    say("  copy {} · sha256 {} (before) · opened {}".format(path, sha_before, "mode=ro&immutable=1"))
    try:
        con = sqlite3.connect(copy_uri(path), uri=True)
        try:
            for t in COPY_TABLES:
                con.execute("SELECT 1 FROM {} LIMIT 1".format(t))
            got = read_copy(con, codes, split_code)
        finally:
            con.close()
    except sqlite3.Error as e:
        say("  REFUSED: the copy cannot be read ({}); nothing reported".format(type(e).__name__))
        return REFUSED, rec, 0
    try:
        sha_after = us.copy_sha256(path)
        sides_after = us.copy_sidecars(path)
    except OSError as e:
        say("  REFUSED: the copy could not be re-read after the read ({}); nothing reported".format(type(e).__name__))
        return REFUSED, rec, 0
    if sha_after != sha_before or sides_after:
        say("  REFUSED: the copy changed during the read (sha256 or a sidecar); nothing reported")
        return REFUSED, rec, 0
    say("  sha256 after the read: unchanged, no sidecar")
    rec.update(copy=str(path), sha256=sha_before, **got)
    rc = OK
    for code in codes:
        c = got["codes"][code]
        say("\n  {}: competition rows stored {} (sport {}) · stored seasons {}".format(
            code, c["competitions"], c["sport"] or "none",
            {k: v for k, v in c["seasons"].items()} or "none"))
        say("    rows by season and status: {}".format(c["rows_by_season_and_status"] or "none"))
        say("    {} matches by status: {}{}".format(SEASON, c["season_by_status"] or "none",
                                                  " (total {})".format(sum(c["season_by_status"].values()))
                                                  if c["season_by_status"] else ""))
    say("\n  WHOLE-SEASON LIST ({}; yes or no only, never a line):".format(lp_from))
    if lp is None:
        say("    REFUSED: no --fullseason-list and {} was not set when this process started (host.env is never "
            "opened; a value only in the checkout's .env, which config loads for the fence, is not used); NOT "
            "READ".format(LIST_ENV))
        rec["fullseason_list"] = None
        rc = REFUSED
    else:
        try:
            ans = list_answer(lp, codes)
        except ReadRefused as e:
            say("    REFUSED: {}".format(e))
            rec["fullseason_list"] = {"refused": str(e)}
            rc = REFUSED
        else:
            rec["fullseason_list"] = ans
            say("    entries: {}".format(ans["entries"]))
            for code in codes:
                x = ans[code]
                say("    {}: named {} · with season {} as written: {}".format(
                    code, "YES" if x["named"] else "NO", SEASON,
                    "YES" if x["with_season_{}".format(SEASON)] else "NO"))
    sp = got["split"]
    say("\n  {} {} NOT FINISHED, by stored round label (placement: soccer_v23.placement_with_source):".format(
        sp["code"], SEASON))
    if not sp["labels"]:
        say("    none stored")
    for x in sp["labels"]:
        say("    {} · {} remaining · {} · {}".format(_shown(x["label"]), x["n"], x["placement"].upper()
                                         if x["placement"] != "CANNOT PLACE" else "CANNOT PLACE",
                                         "by {}".format(x["source"]) if x["source"] != "none" else "unplaced"))
        say("      by status {}".format(x["by_status"]))
    say("    REGULAR REMAINING ({}): {} · by status {}".format(
        ", ".join(REMAINING), sp["regular_total"], sp["regular_by_status"]))
    say("    REGULAR NOT REMAINING (other non-FINISHED statuses, not counted above): {} · by status {}".format(
        sp["regular_not_remaining_total"], sp["regular_not_remaining_by_status"]))
    return rc, rec, 0


# ---- 589 item 4(b): the pairing (the laptop, on a host copy it holds) --------------------------------------------

PAIR_TABLES = ("competitions", "matches", "teams")
EPOCH = datetime(1970, 1, 1)                  # kalshi_history.EPOCH (place_events): no stored game is in play
# The outcome split (a HYPOTHESIS for the architect: 568 item 1(c) names paired, refused and unpaired, not the line
# between the last two). UNPAIRED: every leg refused NO_FIT, the one reason that means no stored game of THIS code
# fits the event's names (kalshi_match.place: _best_fits found nothing). REFUSED: anything else unplaced; a refusal is
# counted, never resolved. REFUSED is told apart three ways (exclusive, in this order):
#   names fitted: a reason place() raises only AFTER _best_fits found the names in this code's stored games (the pair
#     tie, two rows, the date and time gates, the side, the yes team, the out-of-step and two-claims refusals): the
#     names are this code's teams, and a gate or an ambiguity refused the event;
#   decided before any stored game: a reason place() raises before it reads a stored game (no price, the spread
#     guard, a declared table, the markets' two names or the title, no date in the ticker): it says NOTHING about this
#     code and comes out the same against every code;
#   another: any other reason (a name table's, OTHER_REASON, NO_REASON).
# The sentinel's ambiguities (kalshi_match.legacy_counts' set) are counted beside them, not exclusive of them.
UNPAIRED_REASONS = (km.NO_FIT,)
NAMES_FITTED_REASONS = (km.PAIR_TIE, km.TWO_ROWS, km.DATE_TIE, km.TIME_GATE, km.NO_GAME_ON_DATE, km.TIME_TIE,
                        km.OUTSIDE_WINDOW, km.SIDE_TIE, km.YES_UNKNOWN, km.IN_PLAY, km.BEHIND, km.TWO_CLAIMS)
BEFORE_FIXTURE_REASONS = (km.NO_PRICE, km.WIDE_SPREAD, km.TABLE_UNREAD, km.TABLE_UNREADABLE, km.NO_PAIR,
                          km.TITLE_CONFLICT, km.NO_DATE)
AMBIGUOUS_REASONS = (km.PAIR_TIE, km.TWO_ROWS, km.DATE_TIE, km.TIME_TIE, km.SIDE_TIE, km.TWO_CLAIMS,
                     km.TITLE_CONFLICT)
REFUSED_KINDS = ("names_fitted", "before_any_stored_game", "another")
# The matcher's own reason constants (kalshi_match.py's sentinels): the only reason texts ever printed. A reason
# outside them (not_in_table's names a team) is counted under OTHER_REASON, its text withheld.
MATCHER_REASONS = tuple(getattr(km, n) for n in (
    "NO_PRICE", "NO_DATE", "NO_PAIR", "TITLE_CONFLICT", "NO_FIT", "PAIR_TIE", "TWO_ROWS", "DATE_TIE", "TIME_GATE",
    "NO_GAME_ON_DATE", "TIME_TIE", "OUTSIDE_WINDOW", "SIDE_TIE", "YES_UNKNOWN", "IN_PLAY", "WIDE_SPREAD",
    "TWO_CLAIMS", "BEHIND", "TABLE_UNREAD", "TABLE_UNREADABLE", "TABLE_LINE_UNRESOLVED"))
OTHER_REASON = "another reason (its text withheld: it may name a team)"
NO_REASON = "no reason recorded"
OUTCOMES = ("PAIRED", "PAIRED IN PART", "REFUSED", "UNPAIRED")
MATCHER_SETTINGS = {
    "call": "kalshi_match.place, once per series and code, on that code's stored games in kalshi_match.day_span",
    "now": "1970-01-01 (kalshi_history.EPOCH): in play never decides a pairing",
    "window": "unbounded (datetime.min to datetime.max): outside the window never decides a pairing",
    "implied_prob": "a constant (kalshi_history._settled_price's rule): no quote is read, NO_PRICE never fires",
    "spread_guard": "none (max_spread None): WIDE_SPREAD never fires",
    "is_tie": "KalshiAdapter.is_tie_market",
    "tables": "{} (no soccer series declares a name table; a declared series would be refused TABLE_UNREAD)",
}
_GAMES_SQL = ("SELECT m.id, m.utc_date, m.status, m.home_team_id, m.away_team_id, h.name, w.name FROM matches m "
              "LEFT JOIN teams h ON h.id = m.home_team_id LEFT JOIN teams w ON w.id = m.away_team_id "
              "WHERE m.competition_id IN ({})")


def _no_price_read(_m) -> float:
    """The matcher's price reader for a pairing read: never None, so its no-price refusal is not read (the pairing is
    about names and dates; kalshi_history._settled_price's rule)."""
    return 0.0


def _kickoff(v):
    """A stored utc_date as the naive UTC datetime place() reads (schema.py: DateTime, stored naive), or None when it
    does not parse (that row is counted apart and left out, never guessed)."""
    if isinstance(v, datetime):
        d = v
    else:
        try:
            d = datetime.fromisoformat(str(v).strip())
        except ValueError:
            return None
    if d.tzinfo is not None:
        d = d.astimezone(timezone.utc).replace(tzinfo=None)
    return d


def load_games(con, codes) -> dict:
    """{code: counts and the stored games (in memory only, never printed)}: every stored match of the code's
    competition rows with a kickoff, with its two teams' stored names, as the objects place() reads (id, utc_date,
    status, home_team_id, away_team_id, home_team.name, away_team.name). Every status is kept: kalshi_match.is_game
    drops the rows that are not games (the stored member NAME, lower-cased). A code with more than one competition row
    (competitions are unique on sport and code, schema.py) is REFUSED, its matches never read: the soccer sync looks
    a code up with scalar_one_or_none, which raises on two rows, so pooling them would pair what the sync never
    could."""
    out: dict = {}
    for code in codes:
        comps = con.execute("SELECT id, sport FROM competitions WHERE code = ?", (code,)).fetchall()
        ids = [r[0] for r in comps]
        games, rows, no_kick, unreadable, no_name = [], 0, 0, 0, 0
        if len(ids) == 1:                      # the sync takes ONE row (scalar_one_or_none); two or more: refused
            for mid, utc, status, hid, aid, hname, aname in con.execute(
                    _GAMES_SQL.format(",".join("?" * len(ids))), ids).fetchall():
                rows += 1
                if utc is None or not str(utc).strip():
                    no_kick += 1
                    continue
                k = _kickoff(utc)
                if k is None:
                    unreadable += 1
                    continue
                if hname is None or aname is None:
                    no_name += 1               # kept: place()'s day rule leaves a row without both teams out
                games.append(SimpleNamespace(
                    id=mid, utc_date=k, status=status, home_team_id=hid, away_team_id=aid,
                    home_team=SimpleNamespace(id=hid, name=hname) if hname is not None else None,
                    away_team=SimpleNamespace(id=aid, name=aname) if aname is not None else None))
        out[code] = {"competitions": len(comps), "sport": sorted({str(r[1]) for r in comps}), "matches": rows,
                     "with_kickoff": len(games), "no_kickoff": no_kick, "kickoff_unreadable": unreadable,
                     "a_team_name_missing": no_name, "games": games}
        if len(ids) > 1:
            out[code]["refused"] = ("{} competition rows under the code (sports {}): the soccer sync takes one "
                                    "(kalshi_sync: scalar_one_or_none); nothing read or placed for it".format(
                                        len(ids), ", ".join(out[code]["sport"])))
    return out


def place_on(markets: list, games: list):
    """The shared matcher with the pairing read's settings (MATCHER_SETTINGS): one call, one series, one code."""
    return km.place(markets, games, now=EPOCH, lo=datetime.min, hi=datetime.max,
                    is_tie=KalshiAdapter.is_tie_market, implied_prob=_no_price_read, tables={})


def _reason_label(r) -> str:
    if r is None:
        return NO_REASON
    return r if r in MATCHER_REASONS else OTHER_REASON


def classify(res, markets: list) -> dict:
    """Counts only, from one place() result: each event with an open market is PAIRED (every leg placed), PAIRED IN
    PART (a leg placed, a leg refused), UNPAIRED (no leg placed, every leg's reason in UNPAIRED_REASONS: no fit) or
    REFUSED (no leg placed, any other reason), a REFUSED event told apart by REFUSED_KINDS (see UNPAIRED_REASONS'
    comment). Grouped by kalshi_match.event_of, as place() groups them. The placed legs' spreads by the side they were
    placed on (HOME, AWAY, DRAW), as counts (spread_counts). Nothing of res.lines (ids, kickoffs, names) is read; no
    market, quote, ticker of a leg or match id leaves this function."""
    placed_ids = {id(mk) for mk in res.placed.values()}
    by_event: dict = {}
    for mk in markets:
        by_event.setdefault(km.event_of(mk), []).append(mk)
    counts = Counter()
    by_reason = {o: Counter() for o in OUTCOMES[1:]}
    ambiguous = 0
    kinds = Counter()
    for ev, mks in by_event.items():
        n_placed = sum(1 for mk in mks if id(mk) in placed_ids)
        reasons = sorted({_reason_label(res.why.get(mk.get("ticker"))) for mk in mks if id(mk) not in placed_ids})
        if n_placed == len(mks):
            counts["PAIRED"] += 1
            continue
        if n_placed:
            outcome = "PAIRED IN PART"
        elif all(r in UNPAIRED_REASONS for r in reasons):
            outcome = "UNPAIRED"
        else:
            outcome = "REFUSED"
            if any(r in AMBIGUOUS_REASONS for r in reasons):
                ambiguous += 1
            if any(r in NAMES_FITTED_REASONS for r in reasons):
                kinds["names_fitted"] += 1
            elif reasons and all(r in BEFORE_FIXTURE_REASONS for r in reasons):
                kinds["before_any_stored_game"] += 1
            else:
                kinds["another"] += 1
        counts[outcome] += 1
        by_reason[outcome][" + ".join(reasons)] += 1
    legs_by_reason = Counter()
    for r, n in res.refused.items():
        legs_by_reason[_reason_label(r)] += int(n)
    return {"events": len(by_event), **{o.lower().replace(" ", "_"): int(counts[o]) for o in OUTCOMES},
            "refused_for_an_ambiguity": ambiguous,
            "refused_by_kind": {k: int(kinds[k]) for k in REFUSED_KINDS},
            "events_by_reason": {o: dict(sorted(c.items())) for o, c in by_reason.items() if c},
            "legs_placed": len(res.placed),
            "legs_placed_by_side": dict(sorted(Counter(side for _, side in res.placed).items())),
            "legs_refused_by_reason": dict(sorted(legs_by_reason.items())),
            "stored_games_paired": len({mid for mid, _ in res.placed}),
            "placed_legs_spread": spread_counts([(side, mk) for (_, side), mk in res.placed.items()], PLACED_SIDES)}


def pair_mode(a, say: Out, env=None, adapter: CountedKalshi | None = None) -> tuple:
    from src.walters import intl_shadow as us
    codes = tuple(getattr(a, "codes", None) or COPY_CODES)
    rec: dict = {"mode": "pairing", "codes_asked": list(codes), "matcher": MATCHER_SETTINGS,
                 "outcomes": {"unpaired_reasons": list(UNPAIRED_REASONS),
                              "refused_names_fitted_reasons": list(NAMES_FITTED_REASONS),
                              "refused_before_any_stored_game_reasons": list(BEFORE_FIXTURE_REASONS),
                              "ambiguous_reasons": list(AMBIGUOUS_REASONS)},
                 "stored": {}, "leagues": [], "series_paired": {}}
    say("  " + UNCONFIRMED + ". Runs on the laptop, on a host copy it holds. Kalshi: public data, no key. The copy "
        "is read, re-hashed and closed BEFORE any Kalshi call. Codes ({}): {}".format(len(codes), ", ".join(codes)))
    try:
        path = check_copy(a.db)
    except ReadRefused as e:
        say("  REFUSED: {}".format(e))
        return REFUSED, rec, 0
    try:
        sha_before = us.copy_sha256(path)
    except OSError as e:
        say("  REFUSED: the copy could not be hashed ({}); nothing read".format(type(e).__name__))
        return REFUSED, rec, 0
    say("  copy {} · sha256 {} (before) · opened {}".format(path, sha_before, "mode=ro&immutable=1"))
    try:
        con = sqlite3.connect(copy_uri(path), uri=True)
        try:
            for t in PAIR_TABLES:
                con.execute("SELECT 1 FROM {} LIMIT 1".format(t))
            stored = load_games(con, codes)
        finally:
            con.close()
    except sqlite3.Error as e:
        say("  REFUSED: the copy cannot be read ({}); nothing reported, no call made".format(type(e).__name__))
        return REFUSED, rec, 0
    try:
        sha_after = us.copy_sha256(path)
        sides_after = us.copy_sidecars(path)
    except OSError as e:
        say("  REFUSED: the copy could not be re-read after the read ({}); nothing reported, no call made".format(
            type(e).__name__))
        return REFUSED, rec, 0
    if sha_after != sha_before or sides_after:
        say("  REFUSED: the copy changed during the read (sha256 or a sidecar); nothing reported, no call made")
        return REFUSED, rec, 0
    say("  sha256 after the read: unchanged, no sidecar; the copy is closed")
    rec.update(copy=str(path), sha256=sha_before)
    say("\n  STORED FIXTURES (counts; no name, id or kickoff printed):")
    for code in codes:
        st = {k: v for k, v in stored[code].items() if k != "games"}
        rec["stored"][code] = st
        say("    {}: competition rows {} (sport {}) · matches {} · with a kickoff {} · no kickoff {} · kickoff "
            "unreadable {} · a team name missing {}".format(
                code, st["competitions"], st["sport"] or "none", st["matches"], st["with_kickoff"],
                st["no_kickoff"], st["kickoff_unreadable"], st["a_team_name_missing"]))
        if st.get("refused"):
            say("      REFUSED: {}".format(st["refused"]))
    say("\n  THE SHARED MATCHER'S SETTINGS (the read-only replay's; a design choice named for the architect):")
    for k, v in MATCHER_SETTINGS.items():
        say("    {}: {}".format(k, v))
    say("  OUTCOMES (a HYPOTHESIS for the architect; 568 item 1(c) names paired, refused and unpaired, and PAIRED IN "
        "PART is this script's): PAIRED every leg placed · PAIRED IN PART a leg placed, a leg refused · UNPAIRED no "
        "leg placed, every reason {!r} (no stored game of the code fits the names) · REFUSED no leg placed, any other "
        "reason, told apart: names fitted (the names fit this code's stored teams, then a gate or an ambiguity "
        "refused: {}) · decided before any stored game (says nothing about the code: {}) · another; the ambiguities "
        "({}) counted beside them; a refusal is counted, never resolved".format(
            km.NO_FIT, "; ".join(NAMES_FITTED_REASONS), "; ".join(BEFORE_FIXTURE_REASONS),
            "; ".join(AMBIGUOUS_REASONS)))
    ad = adapter or CountedKalshi(cap=a.max_calls)
    rec.update(base=ad.base, listing=a.listing)
    say("")
    rc, to_read, found = read_targets(ad, a, say, rec)
    if rc is not None:
        rec["retries_429"] = ad.retries_429
        rec["calls"] = [{"path": c["path"], "params": c["params"], "error": c["error"]} for c in ad.calls]
        return rc, rec, ad.made
    # a code refused on its stored rows (two competition rows) refuses the run whether or not any series is read
    rc = REFUSED if any(stored[c].get("refused") for c in codes) else OK
    say("\n  PAIRING ({} series, each against {} code(s); by TICKER first, the code it was found under second; "
        "counts only):".format(len(to_read), len(codes)))
    for t in to_read:
        under = found.get(t, [])
        try:
            events, markets, ep, mp_ = read_open(ad, t)
        except Capped as e:
            say("    {}: REFUSED: {}; this and every later series NOT READ".format(t, e))
            rec["series_paired"][t] = {"found_under": under, "refused": str(e)}
            rc = max(rc, REFUSED)
            break
        except ReadRefused as e:
            say("    {}: REFUSED: {}".format(t, e))
            rec["series_paired"][t] = {"found_under": under, "refused": str(e)}
            rc = max(rc, REFUSED)
            continue
        except Exception as e:
            why = ad.calls[-1]["error"] if ad.calls and ad.calls[-1]["error"] else type(e).__name__
            say("    {}: FAILED ({})".format(t, why))
            rec["series_paired"][t] = {"found_under": under, "failed": why}
            rc = max(rc, FAILED)
            continue
        listed = {str(e.get("event_ticker")) for e in events if e.get("event_ticker")}
        with_markets = {km.event_of(m) for m in markets}
        span = km.day_span(markets)
        entry = {"found_under": under, "events_listed": len(events), "events_with_open_markets": len(with_markets),
                 "markets": len(markets), "events_pages": ep, "markets_pages": mp_,
                 "listed_without_open_market": len(listed - with_markets),
                 "markets_without_a_ticker_date": sum(1 for m in markets if km.ticker_stamp(m)[0] is None),
                 "by_code": {}}
        say("\n    {} · found under {} · events listed {} · events with an open market {} · open markets {} · "
            "listed with no open market {} (not placed: the matcher reads markets)".format(
                t, ", ".join(under) or "none", entry["events_listed"], entry["events_with_open_markets"],
                entry["markets"], entry["listed_without_open_market"]))
        for code in codes:
            if stored[code].get("refused"):
                say("      against {}: REFUSED: {}".format(code, stored[code]["refused"]))
                entry["by_code"][code] = {"refused": stored[code]["refused"]}
                rc = max(rc, REFUSED)
                continue
            if not stored[code]["competitions"]:   # no competition row: nothing to pair against, never "unpaired"
                say("      against {}: NOT STORED (no competition row under the code; nothing placed, no outcome "
                    "counted)".format(code))
                entry["by_code"][code] = {"not_stored": True}
                continue
            games = [g for g in stored[code]["games"] if span and span[0] <= g.utc_date <= span[1]]
            try:
                res = place_on(markets, games)
            except Exception as e:                # never a partial count: this (series, code) is refused
                say("      against {}: REFUSED: the matcher raised {} (nothing counted)".format(
                    code, type(e).__name__))
                entry["by_code"][code] = {"refused": type(e).__name__}
                rc = max(rc, REFUSED)
                continue
            c = classify(res, markets)
            c["stored_games_in_span"] = len(games)
            entry["by_code"][code] = c
            k = c["refused_by_kind"]
            say("      against {}{}: stored games in the events' span {} · PAIRED {} · PAIRED IN PART {} · "
                "REFUSED {} (names fitted {} · decided before any stored game {} · another {}; an ambiguity {}) · "
                "UNPAIRED {}".format(
                    code, " (found under)" if code in under else "", len(games), c["paired"], c["paired_in_part"],
                    c["refused"], k["names_fitted"], k["before_any_stored_game"], k["another"],
                    c["refused_for_an_ambiguity"], c["unpaired"]))
            if c["events_by_reason"]:
                say("        events by the matcher's reason: {}".format(c["events_by_reason"]))
            if c["legs_placed"]:
                say("        legs placed by side: {} · stored games paired {}".format(
                    c["legs_placed_by_side"], c["stored_games_paired"]))
                for ln in spread_lines(c["placed_legs_spread"], PLACED_SIDES, indent="        "):
                    say(ln.replace("SPREAD PER LEG", "SPREAD PER PLACED LEG, by the side placed on", 1))
        rec["series_paired"][t] = entry
    rec["retries_429"] = ad.retries_429
    rec["calls"] = [{"path": c["path"], "params": c["params"], "error": c["error"]} for c in ad.calls]
    return rc, rec, ad.made


# ---- main -------------------------------------------------------------------------------------------------------

def refuse_data(path, what: str) -> str | None:
    """Law 5: never under a directory named data (case ignored), nor under the checkout's data/ by resolved path.
    Path arithmetic only: nothing is opened."""
    p = Path(path).expanduser()
    why = _named_data(p)
    if why:
        return "REFUSED: {} {}".format(what, why)
    data = (ROOT / "data").resolve()
    try:
        r = p.resolve()
    except (RuntimeError, OSError) as e:
        return "REFUSED: {} {} cannot be resolved ({})".format(what, path, type(e).__name__)
    if r == data or data in r.parents:
        return "REFUSED: {} {} resolves under the checkout's data/ (law 5)".format(what, path)
    return None


def _same(x, y) -> bool:
    try:
        px, py = Path(x).expanduser(), Path(y).expanduser()
        if px.resolve() == py.resolve():
            return True
        return px.exists() and py.exists() and os.path.samefile(px, py)
    except (RuntimeError, OSError):
        return True                                   # cannot tell them apart: treated as the same (refused)


def refuse_out(path, keep=()) -> str | None:
    """--out: the law-5 fence, never a directory, a folder that exists and is writable, and never the same file as
    one this run reads (`keep`: --db and the whole-season list, each (option name, path))."""
    if path is None:
        return None
    p = Path(path).expanduser()
    why = refuse_data(path, "--out")
    if why:
        return why
    for name, other in keep:
        if other and _same(p, other):
            return "REFUSED: --out {} is the same file as {}; it would be overwritten".format(path, name)
    if p.is_dir():
        return "REFUSED: --out {} is a directory; name a file".format(path)
    if not p.resolve().parent.is_dir():
        return "REFUSED: --out {}: its folder does not exist".format(path)
    if not os.access(p.resolve().parent, os.W_OK) or (p.exists() and not os.access(p, os.W_OK)):
        return "REFUSED: --out {} is not writable".format(path)
    return None


def build_parser() -> argparse.ArgumentParser:
    ap = argparse.ArgumentParser(description="The second wave's read ({}; read-only, counts only)".format(RULING))
    sub = ap.add_subparsers(dest="mode", required=True)
    k = sub.add_parser("kalshi", help="Q1, the laptop: Kalshi's soccer series and their legs (no database)")
    k.add_argument("--listing", choices=("sports", "all"), default="sports",
                   help="sports: GET /series category=Sports, unfiltered only if it serves none (find_series's "
                        "rule; default); all: the unfiltered listing")
    k.add_argument("--max-calls", type=int, default=MAX_CALLS, help="the call cap, every call and retry counted")
    s = sub.add_parser("status", help="Q2, the host: ONE status call, the plan's name and daily limit")
    c = sub.add_parser("copy", help="Q3, the host's backup copy (mode=ro, immutable=1)")
    c.add_argument("--db", required=True, help="a .backup copy outside any data/ directory")
    c.add_argument("--fullseason-list", default=None,
                   help="the whole-season list (default: SP_FULLSEASON_LIST from this process)")
    c.add_argument("--split-code", default=SPLIT_CODE,
                   help="the code whose unfinished 2026/27 fixtures are counted by round label (default CZE; one "
                        "of the eleven)")
    pr = sub.add_parser("pairing", help="589 item 4(b), the laptop on a host copy it holds: Kalshi's candidate "
                                        "series' open events against the copy's stored fixtures, by the shared "
                                        "matcher, as counts")
    pr.add_argument("--db", required=True, help="a .backup copy outside any data/ directory")
    pr.add_argument("--listing", choices=("sports", "all"), default="sports",
                    help="the kalshi mode's listing rule (default sports)")
    pr.add_argument("--max-calls", type=int, default=MAX_CALLS, help="the call cap, every call and retry counted")
    for p in (c, pr):
        p.add_argument("--codes", default=None,
                       help="comma-separated, each one of the eleven pot codes (default: all eleven, {})".format(
                           ",".join(POT_CODES)))
    for p in (k, s, c, pr):
        p.add_argument("--out", default=None, help="write the receipt as JSON here (never under data/)")
    return ap


def main(argv=None) -> int:
    env = dict(os.environ)          # the environment as started, before any repo import can run load_dotenv
    a = build_parser().parse_args(argv)
    say = Out()
    if a.mode in ("kalshi", "pairing") and a.max_calls < 1:
        say("REFUSED: --max-calls must be 1 or more")
        return REFUSED
    if a.mode in ("copy", "pairing"):
        try:
            a.codes = parse_codes(a.codes)
        except ReadRefused as e:
            say("REFUSED: {}".format(e))
            return REFUSED
    if a.mode == "copy" and a.split_code not in POT_CODES:
        say("REFUSED: --split-code {}: not among the eleven pot codes ({}); nothing read".format(
            _shown(a.split_code), ",".join(POT_CODES)))
        return REFUSED
    keep = ()
    if a.mode == "pairing":
        keep = (("--db", a.db),)
    if a.mode == "copy":
        lp, lp_from = list_path(a, env)
        keep = (("--db", a.db), (lp_from, lp))
        if lp is not None:
            why = refuse_data(lp, "the whole-season list ({})".format(lp_from))
            if why:
                say(why + "; nothing read")
                return REFUSED
    refused = refuse_out(a.out, keep)
    if refused:
        say(refused)
        return REFUSED
    say(HEADER.format(RULING, a.mode, _now()))
    run = {"kalshi": kalshi_mode, "status": status_mode, "copy": copy_mode, "pairing": pair_mode}[a.mode]
    rc, rec, made = run(a, say, env=env)
    say("\n  requests made this run: {}{}".format(
        made, " (each 429 retry counted)" if a.mode in ("kalshi", "pairing") else ""))
    say("  EXIT {} ({})".format(rc, {OK: "answered", FAILED: "a call failed", REFUSED: "refused"}[rc]))
    if a.out:
        receipt = {"read": "second_wave_read", "ruling": RULING, "mode": a.mode, "run_at": _now(),
                   "requests": made, "exit": rc, "record": rec, "lines": say.lines}
        try:
            Path(a.out).expanduser().write_text(say.redact(json.dumps(receipt, indent=1, default=str)) + "\n",
                                                encoding="utf-8")
        except OSError as e:
            say("REFUSED: --out {} could not be written ({}); the lines above are the run's only record".format(
                a.out, type(e).__name__))
            return REFUSED
    return rc


if __name__ == "__main__":
    sys.exit(main())
