"""
Venue divergence (2026-09-26, architect): book consensus vs Kalshi.

Arrives first as a LIE DETECTOR on the NFL predictions export: the
provider's football moneylines were found stale AT SOURCE (favourite
disagreements between deep, same-minute markets survived the vetted
spread check), and the same 1X2 rows feed fair / divergence / quarantine.
A large book-vs-Kalshi gap flags the book reference as suspect.

DISPLAY AND WARNING ONLY: nothing here changes the quarantine contract,
which still keys on the book divergence exactly as ratified. The Cockpit
v0.4 venue-edge engine reuses this math.
"""
from __future__ import annotations

import math
from contextlib import contextmanager

STALE_BOOK_GAP_PP = 8.0     # frozen a-priori (architect 2026-09-26)
STALE_BOOK_FLAG = "STALE-BOOK?"

# ---------------------------------------------------------------------------
# K-track (K1, 2026-09-27): executable cost of buying a Kalshi YES contract.
# Kalshi's published trading-fee schedule: fees = roundup(0.07 x C x P x (1-P))
# to the next cent, for C contracts at price P (dollars). Per ONE contract that
# is ceil(0.07 x P x (1-P) x 100) / 100 dollars = probability points.
# VERIFY RECEIPT (2026-09-29, BACKLOG "KALSHI FEE SCHEDULE"): the published
# schedule ("Fee Schedule for July 2026 - 7.7.26 Update") gives taker =
# roundup(M x 0.07 x C x P x (1-P)), M default 1, so the 0.07 constant is
# CONFIRMED. Maker = roundup(M x 0.0175 x C x P x (1-P)), M default 0 unless
# the series is listed; the game series' M values were RULED on #93
# (2026-09-30, KALSHI_FEE_M below). ROUNDING
# DIFFERS: Kalshi rounds fee + position cost UP TO THE CENTICENT, with a
# per-order accumulator that rebates whole cents. The old per-contract ceil
# to the cent OVERSTATED the fee (by up to ~1c; +0.32pp at P = 0.60).
# #88 RULED (architect 2026-09-30): Kalshi rounds the fee per FILL, not per
# contract (the YTD CSV's multi-contract fills carry ONE rounding, not N).
# Model: order fee = round(N x rate x M x P(1-P) x 100) / 100 for an order of
# N contracts; the per-contract cost is P + order fee / N. The Desk assumes N
# = the unit's contract count at the row's price, PROVISIONAL 10 until the
# B-track sizes units (K_ORDER_CONTRACTS). K-TRACK: BINDING (ARCHITECT
# 2026-10-20, addendum 146 item 1(i)): desk.exec.edge_pp is the number the
# PLAY floor applies to.
# ---------------------------------------------------------------------------
KALSHI_FEE_RATE = 0.07      # taker rate: VERIFIED 2026-09-29 (rounding: see above)
KALSHI_MAKER_RATE = 0.0175  # maker rate: the same published schedule
K_ORDER_CONTRACTS = 10      # #88: N for the Desk's cost (PROVISIONAL until the B-track sizes units)
# #88 RE-FIT (architect 2026-09-30): the first receipt was NOT met (253/629
# to the cent under the ceiling; the misses sat exactly 1c BELOW it), so the
# per-fill rounding rule is re-fitted over the full CSV by
# scripts/kalshi_fee_fill_receipt.py and adopted only at >= 95%.
# ADOPTED (architect 2026-09-30, #134): NEAREST per fill, 542/548 = 98.9%
# (ceil 45.3%, floor 54.7%, the old per-contract ceiling 1.3%). Halves are
# UNDETERMINED (0 exact-half legs in the YTD CSV): revisit banker's only if
# one ever appears.
ROUNDING_MODES = ("ceil", "nearest", "floor", "bankers")
KALSHI_FEE_ROUNDING = "nearest"   # ADOPTED 2026-09-30: re-fit 542/548 = 98.9% (#134)
K_TRACK_NOTE = "K-track: binding (ARCHITECT 2026-10-20, addendum 146 item 1)"

# #93 RESOLVED (architect 2026-09-30, from Kalshi's fee schedule): the game
# series' multipliers M. Game series (NFL/NHL/EPL/UCL/NCAAF): M=1 for taker
# AND maker; MLB PRE-LIVE M=0.5 for both (taker $0.04-$0.88, maker
# $0.01-$0.22 per 100 contracts). The maker discount IS the 0.0175 rate
# (= 0.25 x 0.07); it is never applied twice. P0-1 (#206, external review
# 2026-10-01): the table carried maker M=0.25 ON TOP of 0.0175, a fee 4x too
# small (NFL maker 100 @ 50c: $0.11 vs the published $0.44). MLB live M=1 is never priced here, because
# MLB is never executed live (doctrine, ruling (4)). Combos: maker = 50% of
# taker (fills classification only). Our exports are pre-kickoff captures
# only (in-play never), so the pre-live M applies. UCL is in the ruling; its
# series KXUCLGAME is wired for reading since 2026-10-13 (addendum 58) and
# carries the ruled M for a fill since addendum 61 item 3(2); CL makes no call.
KALSHI_FEE_M = {                       # series -> (taker M, maker M), pre-live
    "KXNFLGAME": (1.0, 1.0), "KXNHLGAME": (1.0, 1.0), "KXNCAAFGAME": (1.0, 1.0),
    "KXEPLGAME": (1.0, 1.0), "KXMLBGAME": (0.5, 0.5),
    # ARCHITECT 2026-10-13, addendum 61 item 3(2), #498: "KXUCLGAME carries (1.0, 1.0) in KALSHI_FEE_M, as the fee
    # schedule ruling (#93) names UCL. It costs a fill. It prices no call." (CL is not in
    # KALSHI_SERIES_BY_COMPETITION, so no call is priced through it.)
    "KXUCLGAME": (1.0, 1.0),
    # KXNBAGAME (NBA, addendum 271 item 3(h)): ARCHITECT 2026-11-06 17:30 ET, addendum 274 item 1(a), RULED. The two
    # readings, both kept here:
    # - THE SCHEDULE (kalshi.com/docs/kalshi-fee-schedule.pdf, "Last updated and effective: July 7, 2026", read 11-06
    #   ~17:00 ET, the Non-Standard Fees table row by row): "KXNBAGAME: the schedule does not list it, so by the
    #   schedule's own words its taker M is 1 and its maker M is 0" (taker M "default is 1 unless otherwise
    #   indicated"; maker M "default is 0 unless otherwise indicated").
    # - THE API: "the venue's series listing on #839 serves fee_type 'quadratic_with_maker_fees', fee_multiplier 1 —
    #   the API saying maker fees apply". "The two disagree on the maker side only."
    # "RULED: KALSHI_FEE_M["KXNBAGAME"] = (1.0, 1.0) — the taker M the schedule's default (certain; the K-track's
    # binding number is the taker cost), the maker M the API listing's own figure, taken as the HIGHER of the two
    # readings (a cost assumed too high never overstates an edge; law 4)." "the first NBA maker fill, if ever (the
    # doctrine is take), is the receipt that settles it, as #88's fills settled rounding." NBA rows price both costs,
    # both sides (274 item 2(1)); the record is PAPER and no NBA call exists to price (no model, no Desk family).
    "KXNBAGAME": (1.0, 1.0),
    # KXNCAAMBGAME (NCAA men's basketball, NCAAMB): ARCHITECT 2026-11-12 10:45 ET, addendum 353 item 2, RULED on THIS
    # read (352 item 3(i): "READ FIRST, never by precedent"). The operator's console, 2026-11-12T15:36Z, the laptop at
    # 203373ad, read-only, by the architect's block, verbatim: "KXNCAAMBGAME · Men's College Basketball Game · category
    # Sports · tags ['Basketball'] · fee_type quadratic_with_maker_fees · fee_multiplier 1 · frequency custom". "the
    # listing serves exactly the two fee fields it served for KXNBAGAME (fee_type quadratic_with_maker_fees,
    # fee_multiplier 1), so 274 item 1(a)'s reading applies to what was read here".
    "KXNCAAMBGAME": (1.0, 1.0),
    # KXATPMATCH and KXWTAMATCH (lane tennis-market-only, #838): ARCHITECT 2026-11-06, addendum 274 item 1(b), "read
    # from the schedule" on 11-06 (the schedule above, "Last updated and effective: July 7, 2026"), as the repo records
    # the ruling: the roadmap's tennis lane, "the fee M for the two series READ from the schedule, KXATPMATCH and
    # KXWTAMATCH (1.0, 1.0) (274 item 1(b), not in #848)", and #838 issuecomment-6698343173, "269 item 3(e)'s fee M is
    # satisfied (addendum 274 item 1(b)): KXATPMATCH and KXWTAMATCH (1.0, 1.0), read from the schedule; the tennis
    # wiring PR carries it". Addendum 269 item 3(e): "the fee M for the two series from the published schedule, matched
    # by series". Tennis rows price both costs, both sides (two-way); the record is PAPER and no tennis call exists to
    # price (no model, no Desk family: 261 item 4).
    "KXATPMATCH": (1.0, 1.0),
    "KXWTAMATCH": (1.0, 1.0),
}
# Competition code -> the Kalshi game series its quotes come from (cli
# sync-kalshi-* and adapters/kalshi.py SOCCER_GAME_SERIES). A code missing
# here gets the schedule's default taker M=1 and NO maker cost: the maker M of
# an unlisted series is not assumed (conservative unknowns). A code mapped HERE
# whose series has no KALSHI_FEE_M entry gets NO M and NO executable cost at
# all: its M is the schedule's for that series, not read yet (261 item 0, "READ
# from the schedule, never assumed"). Every mapped series carries its M today;
# the rule STAYS for any future series (addendum 274 item 1(a): "no M read, no
# cost, no call").
KALSHI_SERIES_BY_COMPETITION = {
    "NFL": "KXNFLGAME", "NHL": "KXNHLGAME", "NCAA": "KXNCAAFGAME",
    "PL": "KXEPLGAME", "MLB": "KXMLBGAME",
    # ARCHITECT 2026-11-06, addendum 271 item 3(h): ""NBA": "KXNBAGAME" (fee type quadratic_with_maker_fees as
    # listed; the fee M from the published schedule matched by series)". The ticker is READ from Kalshi's own series
    # listing on #839 (the laptop's probe receipt, 2026-11-06 16:01Z: "KXNBAGAME · 'NBA Game' · 'Sports' · tags
    # ['Basketball'] · GAME", re-read at 17:18Z, addendum 268 item 1(iii)), never typed from memory (261 item 4). Its
    # fee M is KALSHI_FEE_M's entry above, (1.0, 1.0) as RULED in addendum 274 item 1(a). Two-way (the shared path,
    # kalshi_sync.sync_kalshi_mlb with series_override, cli `sync-kalshi-nba`); market-only, PAPER, no call.
    "NBA": "KXNBAGAME",
    # ARCHITECT 2026-11-12 10:45 ET, addendum 353 item 2: "KALSHI_SERIES_BY_COMPETITION["NCAAMB"] = "KXNCAAMBGAME"". READ
    # from Kalshi's own series listing (find_series) by the operator, 2026-11-12T15:36Z: KXNCAAMBGAME, "Men's College
    # Basketball Game", 350 open markets across 175 events at the read. The other candidate, KXNCAABGAME ("College
    # Basketball Game", fee_type quadratic, 0 open markets, 0 events), is a dormant series and is NOT mapped; nor are
    # KXNCAAMBD3GAME (Division III), KXNCAAWBGAME (women's; no lane) or KXNCAABBGAME (college BASEBALL: its prefix
    # collides with "NCAAB", so nothing reads a series by prefix; every sync fetches one exact ticker). Two-way (the
    # shared path, kalshi_sync.sync_kalshi_mlb with series_override, cli `sync-kalshi-ncaamb`); market-only, PAPER,
    # no call.
    "NCAAMB": "KXNCAAMBGAME",
    # ARCHITECT 2026-11-06, addendum 269 item 1 K1 (lane tennis-market-only, #838): "the two tour series READ as served:
    # KXATPMATCH 'ATP Tennis Match' and KXWTAMATCH 'WTA Tennis Match' (category Sports, tags Tennis, frequency custom)
    # [...] the market-only record is the two tour series and nothing else" (the stage-1 digest, #838
    # issuecomment-6690719842). Two-way, one market per player (269 item 1 K2); the fixtures are the series' own events
    # (adapters/kalshi_tennis.py), the capture the shared matcher's (ingestion/tennis_kalshi.py, cli
    # `sync-kalshi-atp` / `sync-kalshi-wta`). Their fee M is KALSHI_FEE_M's entries above (274 item 1(b)).
    # Market-only, PAPER, no call.
    "ATP": "KXATPMATCH",
    "WTA": "KXWTAMATCH",
}


def round_cents(cents: float, mode: str) -> int:
    """Round raw cents to whole cents: ceil / nearest (half up) / floor
    (truncate) / bankers (half to even). The 1e-9 epsilon keeps float noise
    from moving a value across an integer or a half."""
    eps = 1e-9
    if mode == "ceil":
        return math.ceil(cents - eps)
    if mode == "floor":
        return math.floor(cents + eps)
    fl = math.floor(cents + eps)
    frac = cents - fl
    if frac > 0.5 + eps:
        return fl + 1
    if frac < 0.5 - eps:
        return fl
    if mode == "nearest":
        return fl + 1
    if mode == "bankers":
        return fl if fl % 2 == 0 else fl + 1
    raise ValueError(f"unknown rounding mode {mode!r}")


def kalshi_order_fee(price: float | None, n: float, m: float = 1.0,
                     rate: float = KALSHI_FEE_RATE, rounding: str | None = None) -> float | None:
    """#88: the fee in dollars for ONE fill of n contracts at price P:
    n x rate x M x P x (1-P) x 100 cents, rounded ONCE per fill by
    KALSHI_FEE_ROUNDING (see the re-fit note above)."""
    if price is None or not (0.0 <= price <= 1.0) or not n or n <= 0:
        return None
    raw = n * rate * m * price * (1.0 - price) * 100.0
    return round_cents(raw, rounding or KALSHI_FEE_ROUNDING) / 100.0


def kalshi_fee(price: float | None, m: float = 1.0, rate: float = KALSHI_FEE_RATE,
               n: int = K_ORDER_CONTRACTS) -> float | None:
    """Per-contract fee in dollars (= probability points) when the order is
    n contracts: kalshi_order_fee / n (#88). n=1 is the old per-contract
    ceiling, which overstated the fee by up to ~1c; with nearest rounding a
    1-lot maker fee under 0.5c is 0."""
    fee = kalshi_order_fee(price, n, m, rate)
    return None if fee is None else round(fee / n, 6)


def kalshi_exec(bid: float | None, ask: float | None, competition: str | None = None,
                two_way: bool = False) -> dict:
    """The HOME contract's quotes + both executable costs (ruling 2026-09-30 on #93):
      exec_cost_taker = ask + fee(0.07, M_taker, P = ask)
      exec_cost_maker = (bid + 1c) + fee(0.0175, M_maker, P = bid + 1c)
    fee = round(N x rate x M x P(1-P) x 100) / 100 / N, N = K_ORDER_CONTRACTS,
    rounded by KALSHI_FEE_ROUNDING (nearest, #88 re-fit).
    exec_cost_maker is null when there is no bid, when bid + 1c reaches the
    ask (a 1c spread: joining = taking, so no maker price exists), or when the
    series' maker M is unknown. BOTH costs (both sides) are null when the
    competition's series is mapped but its M is not in KALSHI_FEE_M (261 item 0:
    the M "READ from the schedule, never assumed"; kept for any future series,
    addendum 274 item 1(a)), while the quotes are kept. The pre-split alias kalshi_exec_cost (= taker)
    was RETIRED after two Cockpit republishes (#130); the ledger's own
    kalshi_exec_cost field is a different thing and keeps its taker meaning.
    Fees are per FILL of K_ORDER_CONTRACTS contracts
    (#88), so the costs carry fractions of a cent.

    #89 (architect 2026-09-30): the AWAY side of a TWO-WAY market is the NO
    side of the HOME contract. Buying NO at q costs q, where
      away_ask (NO ask) = 1 - home YES bid,  away_bid (NO bid) = 1 - home YES ask
      exec_cost_taker_away = away_ask + fee(0.07, M_taker, P = away_ask)
      exec_cost_maker_away = (away_bid + 1c) + fee(0.0175, M_maker, P = away_bid + 1c)
    with exactly the home rules mirrored: same M, same per-fill fee, maker null
    when there is no NO bid (no home ask), when the join reaches the NO ask (a
    1c spread: joining = taking), or when the maker M is unknown.
    TWO-WAY ONLY (two_way=True: NFL / NHL / NCAA / MLB / NBA / NCAAMB / ATP / WTA). On a three-way 1X2
    market (soccer HOME/DRAW/AWAY) NO on HOME is DRAW-OR-AWAY, not an away bet,
    so every away field stays null. The caller states two_way from the row's
    own sport; the default False keeps the away fields null when the caller
    does not know (conservative unknowns, law 4)."""
    series = KALSHI_SERIES_BY_COMPETITION.get(competition or "")
    if series is not None and series not in KALSHI_FEE_M:
        # MAPPED BUT UNREAD (ARCHITECT 2026-11-05, addendum 261 item 0: the M "READ from the schedule, never assumed";
        # STAYS for any future series, addendum 274 item 1(a): "no M read, no cost, no call"): no M, so no fee is
        # priced and every executable cost stays null; the quotes are kept.
        m_taker, m_maker = None, None
    else:
        m_taker, m_maker = KALSHI_FEE_M.get(series, (1.0, None))
    fee_t = kalshi_fee(ask, m_taker) if m_taker is not None else None
    taker = round(ask + fee_t, 4) if ask is not None and fee_t is not None else None
    maker = None
    if bid is not None and m_maker is not None:
        join = round(bid + 0.01, 2)
        if (ask is None or join < ask - 1e-9) and join <= 1.0:
            fee_m = kalshi_fee(join, m_maker, KALSHI_MAKER_RATE)
            maker = round(join + fee_m, 4) if fee_m is not None else None
    # #89: the NO side of the HOME contract = the AWAY side, two-way only.
    away_ask = away_bid = taker_away = maker_away = None
    if two_way:
        away_ask = round(1.0 - bid, 4) if bid is not None else None     # NO ask = 1 - YES bid
        away_bid = round(1.0 - ask, 4) if ask is not None else None     # NO bid = 1 - YES ask
        fee_ta = kalshi_fee(away_ask, m_taker) if m_taker is not None else None
        taker_away = (round(away_ask + fee_ta, 4)
                      if away_ask is not None and fee_ta is not None else None)
        if away_bid is not None and m_maker is not None:
            join_a = round(away_bid + 0.01, 2)
            if (away_ask is None or join_a < away_ask - 1e-9) and join_a <= 1.0:
                fee_ma = kalshi_fee(join_a, m_maker, KALSHI_MAKER_RATE)
                maker_away = round(join_a + fee_ma, 4) if fee_ma is not None else None
    return {"kalshi_bid": bid, "kalshi_ask": ask,
            "exec_cost_taker": taker, "exec_cost_maker": maker,
            "away_bid": away_bid, "away_ask": away_ask,          # #89: NO side (two-way only)
            "exec_cost_taker_away": taker_away, "exec_cost_maker_away": maker_away,
            "fee_series": series, "fee_m_taker": m_taker, "fee_m_maker": m_maker,
            "fee_order_contracts": K_ORDER_CONTRACTS,
            "k_track": K_TRACK_NOTE}


# The null block for rows without a two-sided Kalshi set (same keys as kalshi_exec).
KALSHI_EXEC_NULL = {"kalshi_bid": None, "kalshi_ask": None, "exec_cost_taker": None,
                    "exec_cost_maker": None,
                    # #89: the away (NO-side) block
                    "away_bid": None, "away_ask": None,
                    "exec_cost_taker_away": None, "exec_cost_maker_away": None}


# ONE CAPTURE FOR THE VENUE's PRICE. ARCHITECT 2026-12-20, addendum 736 item 4(b), verbatim: "THE BOARD's CAPTURE is
# the newest pre-kickoff captured_at that holds any leg of the game. EVERY LEG IS READ FROM THAT CAPTURE ALONE: a leg it
# lacks is absent, never filled from an older capture, and no older complete capture is put in its place. THE BOARD's
# NORMALISED PRICE exists only when that one capture holds every leg with a price: two for a two-way board, three for a
# three-way. A leg that is in the capture keeps its own bid and ask." 4(c): every reader of the venue's price before
# kickoff; the grading close is not touched. 4(f): "Effective from the first slate after the tag that carries it."
# ARCHITECT 2026-12-20, addendum 737 item 2(c): "THE RULE GETS ITS OWN SWITCH, in the house's form, so the battery and
# the count read both arms." It sits here, beside the readers (kalshi_legs.GUARD's precedent): venue.py imports no
# project module, so the exports, nfl_predict, window, the cli and closing.py read the one switch. Receipted as
# desk_meta.one_capture_rule.
ONE_CAPTURE_RULE = {"on": True}


@contextmanager
def one_capture_rule_off():
    """737 item 2(c): the one-capture rule held off for the duration (the arm OFF of a comparison: the count, the
    tests); restored after, whatever happens inside. Never used by an export."""
    was = ONE_CAPTURE_RULE["on"]
    ONE_CAPTURE_RULE["on"] = False
    try:
        yield
    finally:
        ONE_CAPTURE_RULE["on"] = was


def one_capture(latest: dict | None) -> dict | None:
    """The board out of each leg's newest pre-kickoff row (736 item 4(b)), {selection: snapshot}: only the legs whose
    row is of the board's capture, the newest captured_at among them, compared as stored (a sync stores one `now` for
    every leg it writes, kalshi_sync._store, so a capture is an exact captured_at). A leg whose newest row is older is
    absent: never filled from an older capture. A row with no captured_at is older than any stamped row, as each
    reader already takes it. With the rule off (one_capture_rule_off), `latest` unchanged: each leg's newest row."""
    if not latest or not ONE_CAPTURE_RULE["on"]:
        return latest
    stamps = [getattr(x, "captured_at", None) for x in latest.values()]
    stamps = [t for t in stamps if t is not None]
    if not stamps:
        return latest
    cap = max(stamps)
    return {sel: x for sel, x in latest.items() if getattr(x, "captured_at", None) == cap}


def kalshi_home_prob(snapshots, kickoff, three_way: bool = False) -> dict | None:
    """The PRE-KICKOFF Kalshi board's price (the fixtures-export rule), read from one capture (736 item 4(b),
    one_capture: each leg's newest row, then only the legs of the newest capture among them); complete sets only. Returns {"home": P(home) normalized over the FULL
    outcome set, "captured_at": latest capture} or None when a leg is missing.
    Sum-to-1 rescaling is the only form comparable to the de-vigged book fair
    (ratified 2026-09-26). NOTE: the fixtures export's `kalshi.prob` is the
    RAW stored per-side value, not rescaled — consumers normalize it.
    CORRECTION #117 (architect 2026-09-30): soccer (three_way) needs HOME,
    DRAW and AWAY and normalizes over all three. H/(H+A) on a 1X2 market is
    not a home-win probability, and a missing TIE leg is incomplete, never
    a two-way set."""
    legs = ("HOME", "DRAW", "AWAY") if three_way else ("HOME", "AWAY")
    latest: dict[str, object] = {}
    for snap in snapshots:
        if snap.source != "kalshi" or snap.selection not in legs:
            continue
        if kickoff is not None and snap.captured_at is not None and snap.captured_at >= kickoff:
            continue  # in-play never
        cur = latest.get(snap.selection)
        if (cur is None or (snap.captured_at is not None
                            and (cur.captured_at is None or snap.captured_at > cur.captured_at))):
            latest[snap.selection] = snap
    latest = one_capture(latest)
    if set(latest) != set(legs):
        return None
    vals = [latest[k].devig_prob for k in legs]
    if any(v is None for v in vals) or sum(vals) <= 0:
        return None
    caps = [s.captured_at for s in latest.values() if s.captured_at is not None]
    home = latest["HOME"]
    return {"home": home.devig_prob / sum(vals), "captured_at": max(caps) if caps else None,
            # K-track: the HOME contract's quotes (None on pre-K1 snapshots)
            "home_bid": getattr(home, "yes_bid", None),
            "home_ask": getattr(home, "yes_ask", None)}


def latest_kalshi_by_selection(snapshots, kickoff) -> dict:
    """{selection: PRE-KICKOFF kalshi snapshot} of the board's capture (736 item 4(b), one_capture; in-play never): a
    leg the board's capture lacks is absent. With the rule off, each selection's latest row."""
    latest: dict = {}
    for snap in snapshots:
        if snap.source != "kalshi":
            continue
        if kickoff is not None and snap.captured_at is not None and snap.captured_at >= kickoff:
            continue
        cur = latest.get(snap.selection)
        if cur is None or (snap.captured_at is not None
                           and (cur.captured_at is None or snap.captured_at > cur.captured_at)):
            latest[snap.selection] = snap
    return one_capture(latest)


def kalshi_legs(latest: dict | None) -> dict | None:
    """ORDER LINE (ARCHITECT 2026-10-04): per captured leg, the Kalshi market
    ticker and its yes bid / ask — what the Desk needs to write a copy-exact
    order. Additive export field `kalshi_legs`; ticker null before
    migrate_kalshi_ticker.py or on earlier captures (never guessed)."""
    if not latest:
        return None
    from sqlalchemy.orm import object_session

    from src.db.database import read_kalshi_tickers
    snaps = list(latest.values())
    sess = next((object_session(s) for s in snaps if object_session(s) is not None), None)
    tick = read_kalshi_tickers(sess, [getattr(s, "id", None) for s in snaps])
    return {sel: {"ticker": tick.get(getattr(s, "id", None)),
                  "bid": getattr(s, "yes_bid", None), "ask": getattr(s, "yes_ask", None)}
            for sel, s in sorted(latest.items())}


def kalshi_legs_captured_at(latest: dict | None) -> dict | None:
    """#1102 PR1, F3: beside `kalshi_legs`, per leg the capture time of the snapshot it reads (the legs of the board's
    capture, latest_kalshi_by_selection; a mismatched game's legs are dropped before this, as for kalshi_legs), ISO Z
    in whole seconds. The
    same keys as kalshi_legs and null with it, never {}; a leg whose capture is unknown is null (law 4)."""
    if not latest:
        return None
    from src.timeutil import iso_z_seconds
    return {sel: iso_z_seconds(getattr(s, "captured_at", None)) for sel, s in sorted(latest.items())}


def venue_gap(book_home: float | None, kalshi_home: float | None) -> tuple[float | None, str | None]:
    """(|book_fair - kalshi| in pp, flag). Flag = STALE-BOOK? at >= 8.0pp."""
    if book_home is None or kalshi_home is None:
        return None, None
    gap = round(abs(book_home - kalshi_home) * 100, 1)
    return gap, (STALE_BOOK_FLAG if gap >= STALE_BOOK_GAP_PP else None)
