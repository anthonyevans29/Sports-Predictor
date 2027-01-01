"""
SQLAlchemy schema for the sports predictor.

Design principles:
  1. Sport-aware. Every team/competition/match carries a `sport` enum so the
     same DB serves soccer, NFL, MLB, NHL.
  2. Source-agnostic. `external_ids` (JSON) maps source_name -> source_id, so
     the same logical entity can be cross-referenced from Football-Data.org,
     API-Football, FlashScore, etc.
  3. Flexible stats. `match_stats.extra_stats` is JSON — sport-specific metrics
     (xG, EPA, advanced hockey stats) live there without schema churn.
  4. Predictions are first-class. Every model run is logged so we can backtest
     and version models over time.
"""
from __future__ import annotations

import enum
from datetime import datetime
from typing import Any

from sqlalchemy import (
    DDL,
    JSON,
    Boolean,
    CheckConstraint,
    DateTime,
    Enum,
    Float,
    ForeignKey,
    Index,
    Integer,
    String,
    UniqueConstraint,
    event,
    text,
)
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship
from src.timeutil import utc_now_naive


class Base(DeclarativeBase):
    pass


# ---------------------------------------------------------------------------
# Enums
# ---------------------------------------------------------------------------


class Sport(str, enum.Enum):
    SOCCER = "soccer"
    NFL = "nfl"
    MLB = "mlb"
    NHL = "nhl"
    # ARCHITECT 2026-11-05, addendum 261 items 0 and 1 (lane basketball-market-only): "a new sport is a Sport enum
    # value (schema.Sport, stored as a string column — Code verifies on the laptop's schema that no CHECK constraint
    # pins the set; if one does, the value is a migration, not an edit)". The metadata creates no CHECK (Enum's
    # create_constraint is False); the column stores the member NAME ('BASKETBALL'), on SQLite a VARCHAR whose
    # declared length is not enforced. The laptop's own schema is the operator's read (the PR body names it).
    BASKETBALL = "basketball"
    # ARCHITECT 2026-11-05, addendum 261 item 2(a) and 2(c) (lane tennis-market-only, #838): "Sport.TENNIS,
    # competitions ATP and WTA, players as teams (item 2(a): sport TENNIS, external_ids kind player)". Stored as the
    # member NAME ('TENNIS'), as BASKETBALL above: no CHECK constraint in the metadata; the laptop's own schema is the
    # operator's read (the PR body names it).
    TENNIS = "tennis"


class MatchStatus(str, enum.Enum):
    """A match's status word, stored as the member NAME.

    SETTLED_SCALAR, THE MEANING (ARCHITECT 2026-11-08, addendum 288 item 3, verbatim: "the status word's docstring
    carries this sentence and the quote"): "SETTLED_SCALAR = the match did not occur (injury, walkover, forfeiture or
    cancellation before a ball was played) and the venue settled at "a fair price" — 20 ATP and the WTA scalar events,
    the fractions kept verbatim; a retirement AFTER a ball is played produces a yes/no settlement, the advancing player
    the winner — FINISHED, as built (287's reading confirmed by the venue's words)". The venue's clause, quoted from
    the markets' rules_secondary (288 item 3, verbatim; also kalshi_tennis.CONTRACT_TERMS_QUOTE): "If the match does
    not occur (signaled by a ball being played) due to a player injury, walkover, forfeiture, or any other
    cancellation (all before the match starts), the market will resolve to a fair price in accordance with the rules.
    If this match is postponed or delayed, the market will remain open and close after the rescheduled match has
    finished (within two weeks)."
    """
    SCHEDULED = "scheduled"
    LIVE = "live"
    FINISHED = "finished"
    POSTPONED = "postponed"
    CANCELLED = "cancelled"
    # ARCHITECT 2026-10-03 (dedupe-matches --orphans): a SCHEDULED row whose
    # provider id is retired (NOT FOUND), with no live twin and no provider
    # game for the pair: never deleted, never a fixture, never an odds target.
    STALE_ORPHAN = "stale_orphan"
    # ARCHITECT 2026-11-06, addendum 269 item 3(b) (lane tennis-market-only, #838): "'scalar' → the status
    # SETTLED_SCALAR (or the vocabulary's word Code proposes), NO winner, the fraction kept as the settlement value".
    # The ruling's own word, proposed as is. Written by the kalshi_tennis adapter only (a finalized KXATPMATCH /
    # KXWTAMATCH event whose markets both settled 'scalar'): never FINISHED, never a winner, never a score; the fraction
    # as served is on the row's external_ids["kalshi_settlement"]. Not void (closing.VOID): the market existed and
    # settled. Stored as the member NAME (14 characters; SQLite does not enforce the column's declared length).
    # THE MEANING and the venue's clause (addendum 288 item 3): MatchStatus's docstring, above (help() shows it).
    SETTLED_SCALAR = "settled_scalar"


class Result(str, enum.Enum):
    HOME = "H"
    DRAW = "D"
    AWAY = "A"


# ---------------------------------------------------------------------------
# Core entities
# ---------------------------------------------------------------------------


class Competition(Base):
    """A league or cup — e.g. Premier League, Champions League, NFL, etc."""

    __tablename__ = "competitions"

    id: Mapped[int] = mapped_column(primary_key=True)
    sport: Mapped[Sport] = mapped_column(Enum(Sport), index=True)
    code: Mapped[str] = mapped_column(String(16), index=True)  # PL, CL, FAC, NFL
    name: Mapped[str] = mapped_column(String(128))
    area: Mapped[str] = mapped_column(String(64))  # England, Europe, USA
    type: Mapped[str] = mapped_column(String(32))  # LEAGUE, CUP, INTL
    external_ids: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)

    teams: Mapped[list["Team"]] = relationship(
        secondary="competition_teams", back_populates="competitions"
    )
    matches: Mapped[list["Match"]] = relationship(back_populates="competition")

    __table_args__ = (UniqueConstraint("sport", "code", name="uq_competition_sport_code"),)


class Team(Base):
    __tablename__ = "teams"

    id: Mapped[int] = mapped_column(primary_key=True)
    sport: Mapped[Sport] = mapped_column(Enum(Sport), index=True)
    name: Mapped[str] = mapped_column(String(128), index=True)
    short_name: Mapped[str | None] = mapped_column(String(64))
    tla: Mapped[str | None] = mapped_column(String(8))  # Three-letter abbreviation, e.g. ARS
    area: Mapped[str | None] = mapped_column(String(64))
    founded: Mapped[int | None] = mapped_column(Integer)
    venue: Mapped[str | None] = mapped_column(String(128))
    external_ids: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)

    competitions: Mapped[list[Competition]] = relationship(
        secondary="competition_teams", back_populates="teams"
    )
    home_matches: Mapped[list["Match"]] = relationship(
        foreign_keys="Match.home_team_id", back_populates="home_team"
    )
    away_matches: Mapped[list["Match"]] = relationship(
        foreign_keys="Match.away_team_id", back_populates="away_team"
    )
    players: Mapped[list["Player"]] = relationship(back_populates="team")
    ratings: Mapped[list["TeamRating"]] = relationship(back_populates="team")


class CompetitionTeam(Base):
    """Association: which teams play in which competition in which season."""

    __tablename__ = "competition_teams"

    competition_id: Mapped[int] = mapped_column(ForeignKey("competitions.id"), primary_key=True)
    team_id: Mapped[int] = mapped_column(ForeignKey("teams.id"), primary_key=True)
    season: Mapped[str] = mapped_column(String(16), primary_key=True)  # "2024/25"


# ---------------------------------------------------------------------------
# Matches & stats
# ---------------------------------------------------------------------------


class Match(Base):
    __tablename__ = "matches"

    id: Mapped[int] = mapped_column(primary_key=True)
    sport: Mapped[Sport] = mapped_column(Enum(Sport), index=True)
    competition_id: Mapped[int] = mapped_column(ForeignKey("competitions.id"), index=True)
    season: Mapped[str] = mapped_column(String(16), index=True)
    matchday: Mapped[int | None] = mapped_column(Integer)
    stage: Mapped[str | None] = mapped_column(String(64))  # GROUP_STAGE, ROUND_OF_16, etc.

    utc_date: Mapped[datetime] = mapped_column(DateTime, index=True)
    status: Mapped[MatchStatus] = mapped_column(Enum(MatchStatus), index=True)
    # The provider's own status code, verbatim (e.g. hockey FT / AOT / AP,
    # soccer FT / AET / PEN). `status` is our mapped vocabulary; this keeps
    # the distinction the mapping collapses (2026-09-26). NULL = not synced
    # since the column was added. Added by migrate_status_raw.py.
    status_raw: Mapped[str | None] = mapped_column(String(16))

    home_team_id: Mapped[int] = mapped_column(ForeignKey("teams.id"), index=True)
    away_team_id: Mapped[int] = mapped_column(ForeignKey("teams.id"), index=True)

    # Scores — nullable until played
    home_score: Mapped[int | None] = mapped_column(Integer)
    away_score: Mapped[int | None] = mapped_column(Integer)
    home_score_ht: Mapped[int | None] = mapped_column(Integer)
    away_score_ht: Mapped[int | None] = mapped_column(Integer)
    # Soccer: API-Football score.fulltime verbatim — the 90-minute score
    # (home/away_score are `goals`, which INCLUDE extra time). NULL = not
    # synced since the column was added, or not a soccer row. The ET flag
    # is status_raw in (AET, PEN). Added by migrate_score_90.py (2026-09-26).
    home_score_90: Mapped[int | None] = mapped_column(Integer)
    away_score_90: Mapped[int | None] = mapped_column(Integer)
    full_time_result: Mapped[Result | None] = mapped_column(Enum(Result))

    venue: Mapped[str | None] = mapped_column(String(128))
    referee: Mapped[str | None] = mapped_column(String(128))
    external_ids: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    # NOT MAPPED (ARCHITECT 2026-10-18, addendum 130 item 2(b): "additive columns by the unmapped pattern, like
    # #588's"): matches.series_game_number (INTEGER), games_in_series (INTEGER), series_description (VARCHAR(64)) and
    # rescheduled_from (VARCHAR(32), ISO-8601 UTC "%Y-%m-%dT%H:%M:%SZ"): statsapi's seriesGameNumber, gamesInSeries,
    # seriesDescription and rescheduledFrom for the game, NULL where its entry has none, on rows the laptop's statsapi
    # sync wrote after the migration (every other source, and every row before it, stays NULL; no backfill). Added by
    # migrate_match_series_fields.py. It follows the ORDER LINE note of 2026-10-04 (odds_snapshots below), as #588 did
    # for injuries.player_source_id: every chain reads `matches`, and a mapped column breaks every query on a DB that
    # has not migrated. Written by guarded Core SQL only when the columns exist (src.db.database.write_match_series);
    # read by one thing: retire-orphans' receipt (2) (ARCHITECT 2026-10-20, addendum 146 item 3(a)(2);
    # src.db.database.read_match_series, src.ingestion.mlb_orphans). No export, Desk, matcher or card reads them.

    competition: Mapped[Competition] = relationship(back_populates="matches")
    home_team: Mapped[Team] = relationship(foreign_keys=[home_team_id], back_populates="home_matches")
    away_team: Mapped[Team] = relationship(foreign_keys=[away_team_id], back_populates="away_matches")
    stats: Mapped[list["MatchStats"]] = relationship(back_populates="match")
    odds: Mapped[list["Odds"]] = relationship(back_populates="match")
    predictions: Mapped[list["Prediction"]] = relationship(back_populates="match")

    __table_args__ = (
        Index("ix_match_date_status", "utc_date", "status"),
        Index("ix_match_competition_season", "competition_id", "season"),
    )


class MatchStats(Base):
    """Per-team stats for a match. extra_stats holds sport-specific metrics."""

    __tablename__ = "match_stats"

    id: Mapped[int] = mapped_column(primary_key=True)
    match_id: Mapped[int] = mapped_column(ForeignKey("matches.id"), index=True)
    team_id: Mapped[int] = mapped_column(ForeignKey("teams.id"), index=True)

    # Common (mostly soccer-shaped — leave null for other sports)
    shots: Mapped[int | None] = mapped_column(Integer)
    shots_on_target: Mapped[int | None] = mapped_column(Integer)
    possession_pct: Mapped[float | None] = mapped_column(Float)
    corners: Mapped[int | None] = mapped_column(Integer)
    fouls: Mapped[int | None] = mapped_column(Integer)
    yellow_cards: Mapped[int | None] = mapped_column(Integer)
    red_cards: Mapped[int | None] = mapped_column(Integer)
    xg: Mapped[float | None] = mapped_column(Float)

    # Flex: { "epa": 0.12, "save_pct": 0.93, ... }
    extra_stats: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)

    match: Mapped[Match] = relationship(back_populates="stats")

    __table_args__ = (UniqueConstraint("match_id", "team_id", name="uq_match_team_stats"),)


# ---------------------------------------------------------------------------
# Players & lineups (lightweight; expand later)
# ---------------------------------------------------------------------------


class Player(Base):
    __tablename__ = "players"

    id: Mapped[int] = mapped_column(primary_key=True)
    sport: Mapped[Sport] = mapped_column(Enum(Sport), index=True)
    name: Mapped[str] = mapped_column(String(128), index=True)
    position: Mapped[str | None] = mapped_column(String(64))
    date_of_birth: Mapped[datetime | None] = mapped_column(DateTime)
    nationality: Mapped[str | None] = mapped_column(String(64))
    team_id: Mapped[int | None] = mapped_column(ForeignKey("teams.id"))
    external_ids: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)

    team: Mapped[Team | None] = relationship(back_populates="players")


# ---------------------------------------------------------------------------
# Odds & predictions
# ---------------------------------------------------------------------------


class Odds(Base):
    """A snapshot of bookmaker prices for a match."""

    __tablename__ = "odds"

    id: Mapped[int] = mapped_column(primary_key=True)
    match_id: Mapped[int] = mapped_column(ForeignKey("matches.id"), index=True)
    bookmaker: Mapped[str] = mapped_column(String(64), index=True)
    market: Mapped[str] = mapped_column(String(32))  # "1X2", "AH", "OU_2.5", "ML", "SPREAD", "TOTALS", "SPREADS"
    selection: Mapped[str] = mapped_column(String(32))  # "HOME", "DRAW", "AWAY", "OVER", etc.
    price_decimal: Mapped[float] = mapped_column(Float)
    # Phase 10: line value for totals (e.g. 8.5) and spreads (±1.5).
    # NULL for 1X2 / moneyline markets where line is implicit.
    line: Mapped[float | None] = mapped_column(Float)
    is_opening: Mapped[bool] = mapped_column(Boolean, default=False)
    is_closing: Mapped[bool] = mapped_column(Boolean, default=False)
    captured_at: Mapped[datetime] = mapped_column(DateTime, default=utc_now_naive, index=True)
    # Phase 10: which data source produced this row. Lets us coexist
    # multiple odds providers without overlap (e.g. soccer from API-Football,
    # MLB from API-Baseball) and replace odds per-source idempotently.
    source: Mapped[str | None] = mapped_column(String(32), index=True)
    # SOURCE TIME (ARCHITECT 2026-10-09, addendum 32 items 3-4): odds.source_updated_at, the provider's own
    # time for the game's odds (american football's response[].update, and api-football's since #615), naive UTC:
    # the newest that any quote in the answer can be; a quote may be older; never the time of a quote. NULL =
    # unknown, never fresh (every source whose answer carries no update time: MLB's api-baseball, #628, and
    # hockey; every row written before migrate_odds_source_updated_at.py; no backfill). Written by the book odds
    # syncs from the adapter's row (sync-odds-football; sync-odds since #615).
    # NOT MAPPED (ARCHITECT 2026-10-09, addendum 35 item 2: "follow the ORDER LINE note of 2026-10-04 in
    # schema.py: not mapped in the ORM, written and read by guarded Core SQL, and only when the column
    # exists"): src.db.database.write_source_times / attach_source_times.

    match: Mapped[Match] = relationship(back_populates="odds")


class OddsSnapshot(Base):
    """
    A point-in-time snapshot of the DE-VIGGED CONSENSUS market for a match,
    captured several times a day (8/12/4/8) to measure intraday line movement
    and closing-line value. Unlike the Odds table (one row per bookmaker per
    market), this stores one row per selection per capture: the consensus
    implied probability across books, with the vig removed. Append-only — the
    day's captures accumulate as distinct rows keyed by captured_at.

    Deliberately MARKET-ONLY: we do not store the model's prediction here. The
    model's prob for a game is fixed at morning predict time, so storing it in
    every snapshot is redundant and would entangle the market record with the
    model. The model is joined in at analysis time (clv-report), keeping this a
    clean independent record of what the market did.
    """

    __tablename__ = "odds_snapshots"

    id: Mapped[int] = mapped_column(primary_key=True)
    match_id: Mapped[int] = mapped_column(ForeignKey("matches.id"), index=True)
    market: Mapped[str] = mapped_column(String(32))      # "1X2", "TOTALS"
    selection: Mapped[str] = mapped_column(String(32))   # "HOME","AWAY","OVER","UNDER"
    # SEMANTICS (K0 receipt, 2026-09-27 — NOT renamed, to avoid churn): for
    # BOOK rows this is the de-vigged consensus prob. For source="kalshi"
    # rows it is NOT de-vigged: it is the yes bid/ask MIDPOINT when both are
    # quoted, else the single quoted side (a raw bid OR ask), else the last
    # price — one contract's raw price; the exports sum-normalize the sides.
    devig_prob: Mapped[float] = mapped_column(Float)
    line: Mapped[float | None] = mapped_column(Float)    # totals line; NULL for 1X2
    n_books: Mapped[int] = mapped_column(Integer, default=0)  # how many books in the consensus
    captured_at: Mapped[datetime] = mapped_column(DateTime, default=utc_now_naive, index=True)
    source: Mapped[str | None] = mapped_column(String(32), index=True)
    # K-track (2026-09-27): the executable quotes behind a kalshi snapshot, in
    # dollars (0.00-1.00). NULL for book rows, for kalshi rows captured before
    # this column existed (no backfill is possible), or when a side wasn't
    # quoted. Added by migrate_kalshi_quotes.py.
    yes_bid: Mapped[float | None] = mapped_column(Float)
    yes_ask: Mapped[float | None] = mapped_column(Float)
    # SOURCE TIME (ARCHITECT 2026-10-09, addendum 32 item 4): odds_snapshots.source_updated_at, on a book
    # consensus snapshot a book odds sync appends (sync-odds-football; sync-odds since #615, the rows its close
    # priced, close.priced_rows), the provider's update time of the rows it was built from (the oldest where they
    # differ; NULL when any is unknown). NULL = unknown, never fresh. Added by
    # migrate_odds_source_updated_at.py. NOT MAPPED (addendum 35 item 2), like market_ticker below.
    # ORDER LINE (ARCHITECT 2026-10-04): odds_snapshots.market_ticker (added by
    # migrate_kalshi_ticker.py) is deliberately NOT mapped here. The ORM names
    # every mapped column in its INSERT (deferred or not), so a mapped column
    # would break every snapshot insert on a DB that has not migrated yet. It is
    # read and written by Core SQL only when it exists:
    # src.db.database.write_kalshi_tickers / read_kalshi_tickers.

    match: Mapped[Match] = relationship()


class UmpireGame(Base):
    """
    TRACKING-ONLY, append-only: one row per finished game recording the plate
    umpire and the game's run/K/BB environment. We are BUILDING a dataset to
    later answer "does this umpire affect run scoring?" — we are NOT feeding it
    into predictions. Nothing reads this into the model; an umpire-report joins
    it at analysis time and always shows sample size (a plate ump works only
    ~25-30 games/season, so per-ump numbers are noise until n is large).

    Same discipline as OddsSnapshot: instrument first, conclude later. Store the
    raw outcome numbers; derive any tendency at read time so the rule can be
    tuned without re-capturing.
    """

    __tablename__ = "umpire_games"

    id: Mapped[int] = mapped_column(primary_key=True)
    match_id: Mapped[int | None] = mapped_column(ForeignKey("matches.id"), index=True)
    source_game_id: Mapped[str] = mapped_column(String(32), index=True)  # MLB gamePk
    game_date: Mapped[datetime] = mapped_column(DateTime, index=True)
    plate_umpire: Mapped[str | None] = mapped_column(String(96), index=True)
    home_team: Mapped[str | None] = mapped_column(String(96))
    away_team: Mapped[str | None] = mapped_column(String(96))
    total_runs: Mapped[int | None] = mapped_column(Integer)
    total_line: Mapped[float | None] = mapped_column(Float)  # market O/U if known
    strikeouts: Mapped[int | None] = mapped_column(Integer)  # both teams
    walks: Mapped[int | None] = mapped_column(Integer)       # both teams
    home_runs: Mapped[int | None] = mapped_column(Integer)   # both teams
    captured_at: Mapped[datetime] = mapped_column(DateTime, default=utc_now_naive)

    match: Mapped[Match | None] = relationship()

    __table_args__ = (
        # one row per game; re-running the sync upserts rather than duplicates
        Index("ix_umpire_game_source", "source_game_id", unique=True),
    )


class GameWeather(Base):
    """
    TRACKING-ONLY, append-only: weather captured near first pitch for a game.
    Snapshots the conditions as they were forecast/observed at capture time so
    later analysis has a FROZEN record (don't reconstruct weather months later).
    Nothing feeds the model — weather is currently DISPLAY-ONLY in the app; this
    table is the instrument that will let us test whether it SHOULD be an input
    for totals. Indoor venues are recorded with roof_state so we can exclude or
    flag them rather than silently dropping.

    Same discipline as OddsSnapshot/UmpireGame: capture raw, conclude later.
    """

    __tablename__ = "game_weather"

    id: Mapped[int] = mapped_column(primary_key=True)
    match_id: Mapped[int | None] = mapped_column(ForeignKey("matches.id"), index=True)
    source_game_id: Mapped[str | None] = mapped_column(String(32), index=True)
    game_date: Mapped[datetime] = mapped_column(DateTime, index=True)
    venue: Mapped[str | None] = mapped_column(String(96))
    roof_state: Mapped[str | None] = mapped_column(String(16))  # outdoor/indoor(roof)
    temperature_f: Mapped[float | None] = mapped_column(Float)
    wind_mph: Mapped[float | None] = mapped_column(Float)
    wind_dir_deg: Mapped[float | None] = mapped_column(Float)  # reserved; None for now
    precipitation_in: Mapped[float | None] = mapped_column(Float)
    condition: Mapped[str | None] = mapped_column(String(48))
    captured_at: Mapped[datetime] = mapped_column(DateTime, default=utc_now_naive)

    match: Mapped[Match | None] = relationship()

    __table_args__ = (
        Index("ix_game_weather_match", "match_id", "captured_at"),
    )


class PitcherAppearance(Base):
    """
    TRACKING-ONLY, append-only: one row per pitcher per finished game, recording
    pitches thrown + outs + starter flag. This is the RAW from which bullpen
    AVAILABILITY and starter WORKLOAD are derived at read time (who pitched
    yesterday, who's on back-to-back, pitch counts last N days). We store raw
    appearances rather than a computed 'available/unavailable' flag so the
    availability rule can be tuned later without re-capturing.

    Nothing feeds the model. Same discipline as OddsSnapshot/UmpireGame/
    GameWeather. Serves the 'depleted-bullpen favorites are overrated'
    hypothesis — going forward via this tracker, and retroactively via a
    diagnostic over these same rows once backfilled.
    """

    __tablename__ = "pitcher_appearances"

    id: Mapped[int] = mapped_column(primary_key=True)
    match_id: Mapped[int | None] = mapped_column(ForeignKey("matches.id"), index=True)
    source_game_id: Mapped[str] = mapped_column(String(32), index=True)
    game_date: Mapped[datetime] = mapped_column(DateTime, index=True)
    team_source_id: Mapped[str | None] = mapped_column(String(32), index=True)
    pitcher_id: Mapped[str | None] = mapped_column(String(32), index=True)
    pitcher_name: Mapped[str | None] = mapped_column(String(96))
    pitches: Mapped[int | None] = mapped_column(Integer)
    outs: Mapped[int | None] = mapped_column(Integer)
    is_starter: Mapped[bool] = mapped_column(default=False)
    # effectiveness (per-appearance) — bullpen PERFORMANCE, distinct from usage.
    # nullable: older rows predate this capture and stay null.
    earned_runs: Mapped[int | None] = mapped_column(Integer)
    hits_allowed: Mapped[int | None] = mapped_column(Integer)
    walks_allowed: Mapped[int | None] = mapped_column(Integer)
    strikeouts: Mapped[int | None] = mapped_column(Integer)
    captured_at: Mapped[datetime] = mapped_column(DateTime, default=utc_now_naive)

    match: Mapped[Match | None] = relationship()

    __table_args__ = (
        # one row per pitcher per game
        Index("ix_appearance_game_pitcher", "source_game_id", "pitcher_id", unique=True),
    )


class NHLGoalieAppearance(Base):
    """
    NHL-GOALIE lane (architect 2026-09-30): one row per goalie per NHL game,
    from the NHL's own API (api-web.nhle.com gamecenter boxscore). The H2
    reopening source: api-sports' hockey product has no goalie data.

    Append-and-refresh, never deleted. `match_id` links to OUR NHL match when
    the game maps uniquely (date ± 12h + both team names); games outside our
    DB (e.g. 2023-24 warm-up history) keep match_id NULL and still feed a
    goalie's as-of history. `is_starter` is the API's own starter flag —
    NULL when the flag was not found (never inferred). Stats stay NULL when
    not found (law 4). Nothing here is a model feature until a candidate
    passes the frozen NHL gate.
    """

    __tablename__ = "nhl_goalie_appearances"

    id: Mapped[int] = mapped_column(primary_key=True)
    nhl_game_id: Mapped[int] = mapped_column(Integer, index=True)
    match_id: Mapped[int | None] = mapped_column(ForeignKey("matches.id"), index=True)
    game_start: Mapped[datetime] = mapped_column(DateTime, index=True)   # UTC, naive
    game_type: Mapped[int | None] = mapped_column(Integer)               # the API's gameType (2 regular, 3 playoffs)
    side: Mapped[str] = mapped_column(String(4))                         # "home" / "away"
    team_abbrev: Mapped[str | None] = mapped_column(String(8))
    goalie_id: Mapped[int] = mapped_column(Integer, index=True)          # the NHL playerId
    goalie_name: Mapped[str | None] = mapped_column(String(96))
    is_starter: Mapped[bool | None] = mapped_column(Boolean)
    shots_against: Mapped[int | None] = mapped_column(Integer)
    saves: Mapped[int | None] = mapped_column(Integer)
    goals_against: Mapped[int | None] = mapped_column(Integer)
    toi_seconds: Mapped[int | None] = mapped_column(Integer)
    decision: Mapped[str | None] = mapped_column(String(4))
    captured_at: Mapped[datetime] = mapped_column(DateTime, default=utc_now_naive)

    match: Mapped[Match | None] = relationship()

    __table_args__ = (
        Index("ix_nhl_goalie_game_goalie", "nhl_game_id", "goalie_id", unique=True),
    )


class NHLShotEvent(Base):
    """
    NHL-xG lane (1) INGEST, architect 2026-09-30: one row per shot-type
    event (shot on goal / missed / blocked / goal — any play whose event type
    names a shot or goal) from the NHL's own play-by-play
    (api-web.nhle.com /v1/gamecenter/<id>/play-by-play), 2023-24 onward.

    Keyed to OUR matches through the goalie-sync mapping: `match_id` is the
    nhl_goalie_appearances link for the same nhl_game_id when one exists,
    else the same refusal-on-ambiguity matcher; NULL when neither maps.
    Raw values only — no derived distance/angle/situation class here (those
    belong to the frozen v6 declaration). Every field the API did not carry
    stays NULL (law 4): shot type is OPTIONAL by ruling (absent on blocked
    shots by nature). `side` is the SHOOTER's side from the game's roster;
    `owner_side` is the play's owner team, kept separately because the two
    need not agree (e.g. on blocked shots) — never reconciled by guessing.
    Nothing here is a model feature until a candidate passes the frozen gate.
    """

    __tablename__ = "nhl_shot_events"

    id: Mapped[int] = mapped_column(primary_key=True)
    nhl_game_id: Mapped[int] = mapped_column(Integer, index=True)
    event_id: Mapped[int] = mapped_column(Integer)                        # the API's per-game event id
    match_id: Mapped[int | None] = mapped_column(ForeignKey("matches.id"), index=True)
    game_start: Mapped[datetime] = mapped_column(DateTime, index=True)   # UTC, naive
    game_type: Mapped[int | None] = mapped_column(Integer)
    period: Mapped[int | None] = mapped_column(Integer)
    period_type: Mapped[str | None] = mapped_column(String(8))           # REG / OT / SO as the API says
    time_in_period_s: Mapped[int | None] = mapped_column(Integer)
    event_type: Mapped[str] = mapped_column(String(32))                  # e.g. shot-on-goal / missed-shot / goal
    shot_type: Mapped[str | None] = mapped_column(String(24))            # OPTIONAL (ruling)
    side: Mapped[str | None] = mapped_column(String(4))                  # shooter's side, from the roster
    owner_side: Mapped[str | None] = mapped_column(String(4))            # the play's owner team side
    team_abbrev: Mapped[str | None] = mapped_column(String(8))           # of `side`
    shooter_id: Mapped[int | None] = mapped_column(Integer, index=True)
    goalie_id: Mapped[int | None] = mapped_column(Integer)               # goalie in net (NULL = empty net or absent)
    x: Mapped[float | None] = mapped_column(Float)
    y: Mapped[float | None] = mapped_column(Float)
    zone_code: Mapped[str | None] = mapped_column(String(4))
    home_defending_side: Mapped[str | None] = mapped_column(String(8))
    situation_code: Mapped[str | None] = mapped_column(String(8))
    captured_at: Mapped[datetime] = mapped_column(DateTime, default=utc_now_naive)

    match: Mapped[Match | None] = relationship()

    __table_args__ = (
        Index("ix_nhl_shot_game_event", "nhl_game_id", "event_id", unique=True),
    )


class MatchNeutralDerived(Base):
    """
    National-team lane (#220, ARCHITECT 2026-10-02): "Neutral derivation RULED
    YES: ... derive neutral = venue city != home team's ground city, store as
    `neutral_derived` with the rule stated — never as a provider fact."

    One row per match the intl ingest stored. `neutral_derived` is OUR
    inference under `rule` (the full rule text, verbatim, so a row explains
    itself); NULL when either city is missing (law 4: unknown stays unknown).
    The two inputs are kept as served, so a re-derivation needs no new calls.
    Nothing here is a provider field.
    """

    __tablename__ = "match_neutral_derived"

    match_id: Mapped[int] = mapped_column(ForeignKey("matches.id"), primary_key=True)
    neutral_derived: Mapped[bool | None] = mapped_column(Boolean)
    rule: Mapped[str] = mapped_column(String(512))
    venue_city: Mapped[str | None] = mapped_column(String(128))         # fixture.venue.city, as served
    home_ground_city: Mapped[str | None] = mapped_column(String(128))   # /teams venue.city, same comp-season
    # Both cities are the LISTING's, kept as served on a row listed reversed too; `rule` says so (addendum 297 C item 6)
    source: Mapped[str] = mapped_column(String(32), default="api_football")
    derived_at: Mapped[datetime] = mapped_column(DateTime, default=utc_now_naive)

    match: Mapped[Match] = relationship()


class IntlMatchVenue(Base):
    """
    intl-neutral-v3 (ARCHITECT 2026-10-02; intl-elo-v2 (b)): "neutral rule v3
    (venue country != home team's country) replaces v2 — route B, 218 calls,
    run on the laptop as an ingest step before v2's run; derived, labelled."

    One row per stored national-team match: the fixture's venue id as served
    (from the saved /fixtures response), the venue's COUNTRY as served by
    /venues?country=<home country> (route B), and the home team's /teams
    country (teams.area). `neutral_v3` is OUR derivation under `rule`
    (stated in full), NULL when either country is unknown. Never a provider
    fact.
    """

    __tablename__ = "intl_match_venue"

    match_id: Mapped[int] = mapped_column(ForeignKey("matches.id"), primary_key=True)
    venue_id: Mapped[int | None] = mapped_column(Integer, index=True)
    venue_country: Mapped[str | None] = mapped_column(String(64))       # /venues country, as served
    home_country: Mapped[str | None] = mapped_column(String(64))        # /teams team.country (teams.area)
    neutral_v3: Mapped[bool | None] = mapped_column(Boolean)
    rule: Mapped[str] = mapped_column(String(512))
    source: Mapped[str] = mapped_column(String(32), default="api_football")
    derived_at: Mapped[datetime] = mapped_column(DateTime, default=utc_now_naive)

    match: Mapped[Match] = relationship()


class IntlVenueResolved(Base):
    """
    VENUE-COUNTRY NORMALIZATION (ARCHITECT build lane 5, 2026-10-04; data lane
    only): "Intl venue-country normalization for the 313 unmatched venues and
    the 57% unflagged rows". A SEPARATE table on purpose: intl-elo-v2 is frozen
    through its confirmation window and reads intl_match_venue.neutral_v3 only,
    so nothing here can move its inputs. One row per national-team match that
    v3 left unknown (neutral_v3 NULL): the venue country as resolved (route A
    /venues?id, or a UNIQUE city / name match against the saved /venues
    catalog), how (`country_source`), and `neutral_resolved` under `rule`;
    `reason` names why a row stays unknown. Derived by us — never a provider
    fact. A later candidate may read it only under its own declaration.
    """

    __tablename__ = "intl_venue_resolved"

    match_id: Mapped[int] = mapped_column(ForeignKey("matches.id"), primary_key=True)
    venue_id: Mapped[int | None] = mapped_column(Integer, index=True)
    venue_country: Mapped[str | None] = mapped_column(String(64))       # as resolved (provider spelling)
    home_country: Mapped[str | None] = mapped_column(String(64))        # /teams team.country, as stored
    country_source: Mapped[str | None] = mapped_column(String(32))      # venues_by_country|venues_by_id|city_match|name_match
    neutral_resolved: Mapped[bool | None] = mapped_column(Boolean)
    reason: Mapped[str | None] = mapped_column(String(128))             # why still unknown (NULL when resolved)
    rule: Mapped[str] = mapped_column(String(512))
    derived_at: Mapped[datetime] = mapped_column(DateTime, default=utc_now_naive)


class NCAACFBDLabel(Base):
    """
    NCAA CFBD LABEL LANE (ARCHITECT 2026-10-07, #176 probe read, ruling (1)):
    "A side table keyed by our match id: source game id, orientation (same /
    swapped), neutral flag, both scores, season; 2025 and 2026. The matches
    table is never rewritten."

    One row per NCAA match joined to a CollegeFootballData (CFBD) game by
    `ncaa-cfbd-labels` (src/ingestion/ncaa_cfbd.py). CFBD is the NCAA label
    source of record; `matches` is never updated.

    * orientation: 'same' = CFBD's home team is OUR matches.home_team_id;
      'swapped' = CFBD's home team is OUR matches.away_team_id.
    * home_score / away_score: the SOURCE's scores stated in OUR orientation,
      i.e. home_score = the points CFBD reports for OUR matches.home_team_id,
      away_score = the points CFBD reports for OUR matches.away_team_id
      (for a 'swapped' row: home_score = CFBD awayPoints, away_score = CFBD
      homePoints). A reader that wants the source's own home/away applies the
      orientation (src/walters/ncaa_backtest.py does).
    * neutral: CFBD's neutral-site flag as served (NULL only if the source
      did not carry it — law 4).
    * correction_reason: NULL when the source's scores (our orientation)
      equal the matches row; otherwise why they differ ('score-reversed: ...'
      / 'score-disagree: ...'). The stream reads THESE scores (ruling (4)).
    * season_type: CFBD's seasonType as served (J4, ARCHITECT 2026-10-08);
      NULL until the next ingest after migrate_ncaa_cfbd_v2.py.
    * week: CFBD's week as served (ncaa-elo-v2 D10; ARCHITECT 2026-10-23,
      addendum 158 item 1(a)); NULL until the next ingest after
      migrate_ncaa_cfbd_week.py, and NULL for a week served as anything but
      an integer.
    Created by migrate_ncaa_cfbd_labels.py. Upserted by match id, never
    deleted by the ingest.
    """

    __tablename__ = "ncaa_cfbd_labels"

    match_id: Mapped[int] = mapped_column(ForeignKey("matches.id"), primary_key=True)
    source: Mapped[str] = mapped_column(String(32), default="cfbd")
    source_game_id: Mapped[int | None] = mapped_column(Integer, index=True)    # CFBD game id, as served
    season: Mapped[str] = mapped_column(String(16), index=True)                # the CFBD --year queried ("2025")
    orientation: Mapped[str] = mapped_column(String(8))                        # 'same' | 'swapped'
    neutral: Mapped[bool | None] = mapped_column(Boolean)
    home_score: Mapped[int] = mapped_column(Integer)                           # source, OUR orientation
    away_score: Mapped[int] = mapped_column(Integer)                           # source, OUR orientation
    source_home_team: Mapped[str | None] = mapped_column(String(128))          # CFBD homeTeam, as served
    source_away_team: Mapped[str | None] = mapped_column(String(128))          # CFBD awayTeam, as served
    join_via: Mapped[str | None] = mapped_column(String(16))                   # exact | substring | alias | dateshift
    correction_reason: Mapped[str | None] = mapped_column(String(256))
    # J4 (ARCHITECT 2026-10-08): CFBD's seasonType as served ('regular' / 'postseason' / ...), nullable,
    # added by migrate_ncaa_cfbd_v2.py, filled on the next ingest. DATA ONLY: nothing reads it as a rule.
    season_type: Mapped[str | None] = mapped_column(String(32), nullable=True)
    # ncaa-elo-v2 D10 (ARCHITECT 2026-10-23, addendum 158 item 1(a)): CFBD's week as served (an integer; anything
    # else NULL, law 4), nullable, added by migrate_ncaa_cfbd_week.py, filled on the next ingest. Only the 2023
    # second read reads it (scored from week 5, its baseline from the weeks before).
    week: Mapped[int | None] = mapped_column(Integer, nullable=True)
    payload_file: Mapped[str | None] = mapped_column(String(256))              # the saved payload (exports/)
    fetched_at: Mapped[datetime] = mapped_column(DateTime)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=utc_now_naive)

    match: Mapped[Match] = relationship()


class NCAACFBDIngestRecord(Base):
    """
    NCAA CFBD INGEST RECORD (ARCHITECT 2026-10-08, addendum 11 item 2, LABEL
    SET, L1, verbatim): "Every non-dry ingest writes one ingest record per
    season to a new table with its own additive migrate script: season,
    division, fetched_at, payload_file, records, in scope, joined, and the
    unlabelled games as the receipt lists them. A run that joins nothing still
    writes its record."

    Append-only (the ingest never updates or deletes a record). The season's
    LATEST record (by fetched_at, then id) is the coverage fact (L2); a label
    is CURRENT when its fetched_at equals that record's (L3). Created by
    migrate_ncaa_cfbd_v2.py.
    """

    __tablename__ = "ncaa_cfbd_ingest_records"

    id: Mapped[int] = mapped_column(primary_key=True)
    season: Mapped[str] = mapped_column(String(16), index=True)                # the CFBD --year
    division: Mapped[str] = mapped_column(String(16))                          # always 'fbs' (L4)
    fetched_at: Mapped[datetime] = mapped_column(DateTime)                     # = the run's labels' fetched_at
    payload_file: Mapped[str | None] = mapped_column(String(256))
    records: Mapped[int] = mapped_column(Integer)
    in_scope: Mapped[int] = mapped_column(Integer)
    joined: Mapped[int] = mapped_column(Integer)
    unlabelled: Mapped[list] = mapped_column(JSON, default=list)               # as the receipt lists them


class NCAACFBDPregame(Base):
    """
    NCAA CFBD PREGAME NEUTRAL FLAG (ARCHITECT 2026-11-03, addendum 236 item 3(1), verbatim in part): "THE NEUTRAL
    FLAG: option (iii) — CFBD's pregame neutral-site field for the fixture, read at the labels ingest and ruled as
    ours with its rule stated on every row ("neutral per CFBD's pregame field, read <stamp>; absent: unknown, D8");
    (iv)'s "unknown" where CFBD has none; never a hand table for the current season".

    One row per stored NCAA fixture joined, by the ingest's EXACT name tier only (no scores exist before the game, so
    the substring tier and the J1 dateshift, which need agreeing scores, never join one), to a CFBD game that CFBD
    serves as not completed with both classifications fbs. Upserted by match id by `ncaa-cfbd-labels`
    (src/ingestion/ncaa_cfbd.py), stamped with the run's fetched_at. A row is CURRENT when its fetched_at equals its
    season's latest ingest record's (L3's rule); the shadow reads current rows only, any other reads unknown.

    NEVER a label: this table never enters ncaa_cfbd_labels, the D2 stream, the FBS team set or the coverage fact.
    `neutral` is CFBD's neutralSite as served (NULL when the record carries none: unknown, law 4). Created by
    migrate_ncaa_cfbd_pregame.py (its own marker); the ingest writes it only with that marker present.
    """

    __tablename__ = "ncaa_cfbd_pregame"

    match_id: Mapped[int] = mapped_column(ForeignKey("matches.id"), primary_key=True)
    source: Mapped[str] = mapped_column(String(32), default="cfbd")
    source_game_id: Mapped[int | None] = mapped_column(Integer, index=True)    # CFBD game id, as served
    season: Mapped[str] = mapped_column(String(16), index=True)                # the CFBD --year queried
    orientation: Mapped[str] = mapped_column(String(8))                        # 'same' | 'swapped': prices (addendum 239 item 2; ncaa_shadow.live_game: a current 'swapped' row gives the 55 to CFBD's home, as the gate's walk)
    neutral: Mapped[bool | None] = mapped_column(Boolean)                      # CFBD neutralSite, as served
    source_home_team: Mapped[str | None] = mapped_column(String(128))
    source_away_team: Mapped[str | None] = mapped_column(String(128))
    source_start: Mapped[datetime | None] = mapped_column(DateTime)            # CFBD startDate (UTC, naive)
    join_via: Mapped[str | None] = mapped_column(String(16))                   # exact | alias
    payload_file: Mapped[str | None] = mapped_column(String(256))
    fetched_at: Mapped[datetime] = mapped_column(DateTime)                     # the run's (L3's current rule)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=utc_now_naive)


class TeamRating(Base):
    """Time-series of team ratings (Elo, xG attack/defense, etc.)"""

    __tablename__ = "team_ratings"

    id: Mapped[int] = mapped_column(primary_key=True)
    team_id: Mapped[int] = mapped_column(ForeignKey("teams.id"), index=True)
    competition_id: Mapped[int | None] = mapped_column(ForeignKey("competitions.id"))
    rating_type: Mapped[str] = mapped_column(String(32))  # "elo", "xg_attack", "xg_defense"
    value: Mapped[float] = mapped_column(Float)
    as_of_date: Mapped[datetime] = mapped_column(DateTime, index=True)
    model_version: Mapped[str | None] = mapped_column(String(32))

    team: Mapped[Team] = relationship(back_populates="ratings")

    __table_args__ = (Index("ix_rating_team_type_date", "team_id", "rating_type", "as_of_date"),)


class Prediction(Base):
    """A single model's prediction for a match."""

    __tablename__ = "predictions"

    id: Mapped[int] = mapped_column(primary_key=True)
    match_id: Mapped[int] = mapped_column(ForeignKey("matches.id"), index=True)
    model_version: Mapped[str] = mapped_column(String(64))
    computed_at: Mapped[datetime] = mapped_column(DateTime, default=utc_now_naive)

    # 1X2 probabilities (soccer) / win probabilities (other sports)
    home_win_prob: Mapped[float] = mapped_column(Float)
    draw_prob: Mapped[float | None] = mapped_column(Float)
    away_win_prob: Mapped[float] = mapped_column(Float)

    # Expected scoreline (soccer/baseball/hockey)
    expected_home_score: Mapped[float | None] = mapped_column(Float)
    expected_away_score: Mapped[float | None] = mapped_column(Float)

    # Spread/handicap (NFL/NBA-style)
    predicted_spread: Mapped[float | None] = mapped_column(Float)
    predicted_total: Mapped[float | None] = mapped_column(Float)

    # Over/under (totals) probabilities — set when the Poisson model produces them.
    # We store a single canonical line (e.g. 2.5) per prediction; multi-line totals
    # are computed on the fly from expected goals when needed.
    over_under_line: Mapped[float | None] = mapped_column(Float)
    over_prob: Mapped[float | None] = mapped_column(Float)
    under_prob: Mapped[float | None] = mapped_column(Float)

    # Phase 7 — cup knockout "to advance" probabilities (post-ET-pens).
    # Only populated for cup matches in knockout rounds. For 90-minute draws,
    # we redistribute the draw probability mass into ET/pens (roughly 50/50,
    # with a slight home edge in penalty shootouts).
    to_advance_home_prob: Mapped[float | None] = mapped_column(Float)
    to_advance_away_prob: Mapped[float | None] = mapped_column(Float)

    # Walters-style value detection: edge vs best market price
    best_value_market: Mapped[str | None] = mapped_column(String(32))
    best_value_selection: Mapped[str | None] = mapped_column(String(32))
    best_value_edge_pct: Mapped[float | None] = mapped_column(Float)
    recommended_unit_size: Mapped[float | None] = mapped_column(Float)  # Fractional Kelly output

    # Free-form: feature values, factor breakdown
    factor_breakdown: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)

    match: Mapped[Match] = relationship(back_populates="predictions")
    outcome: Mapped["PredictionOutcome | None"] = relationship(
        back_populates="prediction", uselist=False
    )

    __table_args__ = (
        Index("ix_prediction_match_version", "match_id", "model_version"),
    )


class PredictionHistory(Base):
    """
    APPEND-ONLY series of every prediction ever written (ARCHITECT 2026-10-06,
    #87 K-track: "no prediction history is kept, so model-vs-cost can't be
    evaluated per capture"). `predictions` stays current-only per match (S13);
    each new Prediction row is copied here at flush (src/db/database.py
    `_append_prediction_history`), so the window chain's hourly re-predicts
    become a stored series. No FK to predictions: those rows are replaced.
    Never updated, never deleted. Created by migrate_prediction_history.py.
    """

    __tablename__ = "prediction_history"

    id: Mapped[int] = mapped_column(primary_key=True)
    match_id: Mapped[int] = mapped_column(ForeignKey("matches.id"))
    model_version: Mapped[str] = mapped_column(String(64))
    computed_at: Mapped[datetime] = mapped_column(DateTime)
    home_win_prob: Mapped[float] = mapped_column(Float)
    draw_prob: Mapped[float | None] = mapped_column(Float)
    away_win_prob: Mapped[float] = mapped_column(Float)
    recorded_at: Mapped[datetime] = mapped_column(DateTime, default=utc_now_naive)

    __table_args__ = (
        Index("ix_prediction_history_match_computed", "match_id", "computed_at"),
    )


class PlayerPositionAnswer(Base):
    """
    THE POSITION LOOKUP (ARCHITECT 2026-10-12, addendum 44 item 4): "A listed player whose position the roster does
    not give is asked for by his provider id. The answer is kept, so a player is asked once and not at every read."
    One row per (source, provider player id): the `position` field of the provider's /players?id= answer, verbatim.
    Addendum 46 item 2 (RULED): "Only an answer that gives a position is kept. An answer that gives none, an empty
    answer included, leaves the player unresolved and counted. It is not a failed read, it is not kept, and he is
    asked again at the next read." A lookup that failed is never stored either. Only the position field is taken: nothing else
    of an answer is stored or shown. Created by migrate_player_position_answers.py; every read and write is guarded
    by the table's existence (src/walters/player_positions.py), so a pull or a deploy before the migration keeps
    working: the players are then asked at every read and nothing is kept.
    """

    __tablename__ = "player_position_answers"

    source: Mapped[str] = mapped_column(String(64), primary_key=True)
    player_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    player_name: Mapped[str | None] = mapped_column(String(128))
    position: Mapped[str] = mapped_column(String(32), nullable=False)    # addendum 46: positions only
    answered_at: Mapped[datetime] = mapped_column(DateTime, default=utc_now_naive)


# ---------------------------------------------------------------------------
# Model versioning & evaluation (Phase 2)
# ---------------------------------------------------------------------------


class ModelVersion(Base):
    """
    A versioned snapshot of a trained model.

    Every time we train (fresh or incremental), we create one of these. The
    `parameters` JSON holds whatever the model needs to reproduce its state
    — Elo K-factor, home advantage, factor weights, etc.

    `status` tracks the lifecycle:
      - "candidate" — just trained, not yet validated
      - "production" — currently serving live predictions
      - "shelved" — used to be live, kept for reproducibility
      - "rejected" — trained but never promoted (lost the holdout test)
      - "held" — PASSED the gate under improve's hold_on_pass (H0-5): not
        promoted. No command writes it any more: improve refuses soccer
        (#209) and MLB (addendum 736 item 2), and `ratify-candidate`, the
        only way from it to production, refuses MLB

    Only ONE row per (sport, model_family) should have status="production"
    at any time. Enforcing that as a constraint is overkill; the promotion
    logic in walters/training.py handles it.
    """

    __tablename__ = "model_versions"

    id: Mapped[int] = mapped_column(primary_key=True)
    sport: Mapped[Sport] = mapped_column(Enum(Sport), index=True)
    model_family: Mapped[str] = mapped_column(String(64), index=True)  # "soccer_elo_poisson"
    version: Mapped[str] = mapped_column(String(64), index=True)  # "v1.0.0", "v1.0.1", etc.
    parent_version: Mapped[str | None] = mapped_column(String(64))
    status: Mapped[str] = mapped_column(String(32), default="candidate", index=True)

    parameters: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    notes: Mapped[str | None] = mapped_column(String(1024))

    # Training metrics (computed at train time)
    train_size: Mapped[int | None] = mapped_column(Integer)
    train_log_loss: Mapped[float | None] = mapped_column(Float)
    train_brier: Mapped[float | None] = mapped_column(Float)

    # Holdout metrics (computed when comparing candidates to production)
    holdout_size: Mapped[int | None] = mapped_column(Integer)
    holdout_log_loss: Mapped[float | None] = mapped_column(Float)
    holdout_brier: Mapped[float | None] = mapped_column(Float)
    holdout_top_pick_acc: Mapped[float | None] = mapped_column(Float)

    created_at: Mapped[datetime] = mapped_column(DateTime, default=utc_now_naive)
    promoted_at: Mapped[datetime | None] = mapped_column(DateTime)

    __table_args__ = (
        UniqueConstraint("sport", "model_family", "version", name="uq_model_family_version"),
    )


class PredictionOutcome(Base):
    """
    Per-prediction scoring once the match has finished.

    Built by walters/evaluation.py. One row per Prediction. Stores both
    quantitative scores (log loss, Brier, RPS) and a qualitative auto-generated
    post-mortem so users can scan a "what went wrong" feed.
    """

    __tablename__ = "prediction_outcomes"

    id: Mapped[int] = mapped_column(primary_key=True)
    prediction_id: Mapped[int] = mapped_column(
        ForeignKey("predictions.id"), unique=True, index=True
    )
    evaluated_at: Mapped[datetime] = mapped_column(DateTime, default=utc_now_naive)

    # Actuals
    actual_result: Mapped[Result | None] = mapped_column(Enum(Result))
    actual_home_score: Mapped[int | None] = mapped_column(Integer)
    actual_away_score: Mapped[int | None] = mapped_column(Integer)

    # 1X2 scoring
    log_loss: Mapped[float | None] = mapped_column(Float)
    brier_score: Mapped[float | None] = mapped_column(Float)
    rps: Mapped[float | None] = mapped_column(Float)  # Ranked Probability Score
    top_pick_hit: Mapped[bool | None] = mapped_column(Boolean)

    # Totals scoring (if predicted)
    total_correct: Mapped[bool | None] = mapped_column(Boolean)  # over/under called right

    # Value realization (if a bet would have been placed)
    value_realized_pct: Mapped[float | None] = mapped_column(Float)

    # Phase 11: Closing-line value. The difference between our predicted
    # probability for our top pick and the bookmaker's de-vigged closing
    # implied probability for that same selection. Positive = we were on
    # the value side (market eventually agreed with us, at least partly).
    # Stored as a percentage-point delta (e.g. 0.05 = we had +5pp of value).
    # NULL when we have no closing odds for the match.
    clv: Mapped[float | None] = mapped_column(Float)
    closing_price: Mapped[float | None] = mapped_column(Float)
    closing_bookmaker: Mapped[str | None] = mapped_column(String(64))

    # Auto-generated post-mortem text. Templated, not LLM-generated.
    notes: Mapped[str | None] = mapped_column(String(1024))

    prediction: Mapped[Prediction] = relationship(back_populates="outcome")

    __table_args__ = (Index("ix_outcome_evaluated", "evaluated_at"),)


# ---------------------------------------------------------------------------
# Injuries (Phase 3)
# ---------------------------------------------------------------------------


class Injury(Base):
    """
    Current player availability issue.

    API-Football's /injuries endpoint returns these per team. We refresh by
    deleting all rows for a team and re-inserting — the upstream feed is the
    source of truth and we don't try to track injury history.

    Used by models/factors.injury_adjustment to estimate the xG impact of
    unavailable players.
    """

    __tablename__ = "injuries"

    id: Mapped[int] = mapped_column(primary_key=True)
    team_id: Mapped[int] = mapped_column(ForeignKey("teams.id"), index=True)
    player_name: Mapped[str] = mapped_column(String(128))
    player_position: Mapped[str | None] = mapped_column(String(32))
    reason: Mapped[str | None] = mapped_column(String(128))  # "Knee Injury", "Suspended"
    type: Mapped[str | None] = mapped_column(String(32))  # "Missing Fixture", "Questionable"
    fixture_source_id: Mapped[str | None] = mapped_column(String(64))  # which fixture this applies to (if any)
    source: Mapped[str] = mapped_column(String(64), default="api_football")
    refreshed_at: Mapped[datetime] = mapped_column(DateTime, default=utc_now_naive, index=True)
    # NOT MAPPED (ARCHITECT 2026-10-17, addendum 112 item 10, #458: "key by provider player id, name as display
    # only"): injuries.player_source_id, the provider's own player id (american football `response[].player.id`),
    # added by migrate_injury_player_source_id.py. It follows the ORDER LINE note of 2026-10-04 (odds_snapshots
    # above), as addendum 35 item 2 ruled for odds.source_updated_at: every chain reads this table (the window card
    # hourly, sync-injuries and the NFL export in the closing chain), and a mapped column breaks every query on a
    # DB that has not migrated. Written and read by guarded Core SQL only when the column exists:
    # src.db.database.write_injury_player_ids / read_injury_player_ids.

    __table_args__ = (Index("ix_injury_team_refreshed", "team_id", "refreshed_at"),)


# ---------------------------------------------------------------------------
# Lineups (Phase 4)
# ---------------------------------------------------------------------------


class Lineup(Base):
    """
    Per-match team lineup. One row per starting/bench slot per team.

    `kind` distinguishes:
      - "projected" — heuristic guess (recent starting XI minus injuries)
      - "confirmed" — official lineup, available ~T-20min from kickoff
      - "history" — a FINISHED cup fixture's eleven and bench, written by
        sync-lineups-history (addendum 74 item 1). Its refreshed_at is the
        ingest time, never a publication time. Never "confirmed": the live
        lineup factor reads every team's last confirmed starters.

    When sync-lineups runs (upcoming SCHEDULED matches only), all rows of the
    match are deleted and rewritten. sync-lineups-history replaces only the
    history rows of a (match, team) it is answered for.
    """

    __tablename__ = "lineups"

    id: Mapped[int] = mapped_column(primary_key=True)
    match_id: Mapped[int] = mapped_column(ForeignKey("matches.id"), index=True)
    team_id: Mapped[int] = mapped_column(ForeignKey("teams.id"), index=True)
    kind: Mapped[str] = mapped_column(String(16), default="projected")  # projected | confirmed | history

    formation: Mapped[str | None] = mapped_column(String(16))  # "4-3-3", "3-5-2"
    is_starter: Mapped[bool] = mapped_column(Boolean, default=True)
    player_name: Mapped[str] = mapped_column(String(128))
    player_position: Mapped[str | None] = mapped_column(String(32))
    shirt_number: Mapped[int | None] = mapped_column(Integer)

    source: Mapped[str] = mapped_column(String(64), default="api_football")
    refreshed_at: Mapped[datetime] = mapped_column(DateTime, default=utc_now_naive, index=True)

    __table_args__ = (
        Index("ix_lineup_match_team_kind", "match_id", "team_id", "kind"),
    )


class CupLineupObservation(Base):
    """
    CUPS STEP B, THE LIVE T-15 OBSERVATION STORE (ARCHITECT 2026-10-23, addendum 158 item 3(a); lane cups, #106),
    verbatim: "Step B, due 10-29, is the LIVE T-15 observation store: per fixture the scheduled poll time and the actual
    observation time, eleven team-mapped starters per side, the FIRST complete observation preserved and every later
    correction appended (never replaced: the generic sync-lineups replace-on-answer is not Step B's store), and explicit
    rows for failed, partial or late observations. The T-35 inputs and forecast of a declared candidate are kept apart
    from the T-15 label."

    One row per (fixture, kickoff, poll): APPEND-ONLY. Nothing updates or deletes a row; a later poll that answers a
    different eleven is its own row (differs_from_first). The kickoff is part of the key (Codex on #662): a fixture a
    schedule sync re-dates starts a fresh poll set, with its own first complete row, and the old kickoff's rows stay as
    they were. Written ONLY by `observe-cup-lineups`
    (src/ingestion/cup_lineups_live.py); nothing prices from it (it is not the lineups table, so no lineup reader sees
    it), and it holds no candidate input or forecast: those are kept apart, in their own store, by the declaration.
    status: 'complete' (eleven team-mapped starters per side), 'partial' (an answer short of that, or a side mapped to
    neither team), 'empty' (an answer with no lineup), 'failed' (the call raised; error kept), 'missed' (the poll's time
    passed by more than MISSED_AFTER with no call made: no call, no lineup). late: the call was made more than
    LATE_LIMIT after scheduled_at. Created by migrate_cup_lineup_observations.py.

    THE PREMIER LEAGUE's rows sit here too since addendum 836 item 1 (ARCHITECT 2026-12-30; #1406), "PL" in
    `competition`; no column changed. A reader of the cups names the cups: the table's own name does not leave the
    league out. `lineup` holds each player's name with the provider's own id ("id", text) since the same item; a row
    stored before it has no "id".
    """

    __tablename__ = "cup_lineup_observations"

    id: Mapped[int] = mapped_column(primary_key=True)
    match_id: Mapped[int] = mapped_column(ForeignKey("matches.id"), index=True)
    competition: Mapped[str] = mapped_column(String(8), index=True)
    fixture_source_id: Mapped[str | None] = mapped_column(String(32))
    kickoff_at: Mapped[datetime] = mapped_column(DateTime)              # the stored kickoff when polled (UTC, naive)
    poll_label: Mapped[str] = mapped_column(String(16))                 # "T-15" (the label poll), "T-5", "T+10"
    scheduled_at: Mapped[datetime] = mapped_column(DateTime)            # kickoff_at - the poll's offset
    observed_at: Mapped[datetime | None] = mapped_column(DateTime)      # OUR clock at the answer; NULL when no call
    status: Mapped[str] = mapped_column(String(16))                     # complete | partial | empty | failed | missed
    late: Mapped[bool] = mapped_column(Boolean, default=False)
    home_starters: Mapped[int | None] = mapped_column(Integer)          # team-mapped starters, home side
    away_starters: Mapped[int | None] = mapped_column(Integer)
    unmapped_sides: Mapped[int | None] = mapped_column(Integer)         # answer blocks mapped to neither team
    lineup: Mapped[dict | None] = mapped_column(JSON)                   # {"home"|"away": {team_id, formation, starters, bench}}
    is_first_complete: Mapped[bool] = mapped_column(Boolean, default=False)
    differs_from_first: Mapped[bool | None] = mapped_column(Boolean)    # a later complete row: a correction?
    error: Mapped[str | None] = mapped_column(String(256))
    source: Mapped[str] = mapped_column(String(64), default="api_football")
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utc_now_naive)

    match: Mapped[Match] = relationship()

    __table_args__ = (
        UniqueConstraint("match_id", "kickoff_at", "poll_label", name="uq_cup_lineup_obs_match_kickoff_poll"),
    )


# ---------------------------------------------------------------------------
# THE AVAILABILITY RECORD (ARCHITECT 2026-11-04 13:05 ET, addendum 252; lane availability-record)
# ---------------------------------------------------------------------------

# The fixed vocabularies, verbatim from the ruling. Sources: item 3's three words (the third is the paid feed's, used
# only if the operator names one on 11-13), and the soccer injuries feed's (ARCHITECT 2026-12-23, addendum 762 item 3(d):
# "THE SOURCE WORD: api_football_injuries"). A store migrated before a word was added refuses it until
# migrate_availability_record.py's step SOURCE-VOCABULARY-GUARD has run there (762 item 3(f)).
# Statuses: item 1(a), "Step B's five, the same meanings". Kinds: item 1(b).
AVAILABILITY_SOURCES = ("nflverse_depth_charts", "nhl_api_landing", "sportsdataio_goalies", "api_football_injuries")
AVAILABILITY_STATUSES = ("complete", "partial", "empty", "failed", "missed")
AVAILABILITY_KINDS = ("depth_rank", "projected_starter", "confirmed_starter", "eventual_starter", "inactive",
                      "injury_status", "plays_for")
APPEND_ONLY = "is append-only (addendum 252 item 1: NOTHING UPDATES OR DELETES A ROW)"
# THE SNAPSHOT SOURCES and the kind each one snapshots (addendum 259 item 2; record.SNAPSHOT_SOURCES reads this one
# mapping): declared here so the insert guard below can name them (addendum 262 item 1)
AVAILABILITY_SNAPSHOT_SOURCES = {"nflverse_depth_charts": "depth_rank"}


def _sql_words(words) -> str:
    return ", ".join("'" + w.replace("'", "''") + "'" for w in words)


class AvailabilityObservation(Base):
    """
    THE AVAILABILITY RECORD, ITS OBSERVATIONS (ARCHITECT 2026-11-04 13:05 ET, addendum 252 item 1(a); lane
    availability-record). Verbatim: "`availability_observations` — one row per fetch: sport; source (a fixed vocabulary,
    item 3); endpoint (the URL or file name, no secrets); the match_id where the fetch is per game (NULL for a
    league-wide file), the stored kickoff then; poll_label where polled on a schedule (the probe's T-120 … T-0);
    scheduled_at; fetched_at (OUR clock, UTC); http_status; payload_sha256; payload_path (the raw answer kept on disk
    under logs/availability/<source>/<date>/, never under data/, never mirrored); status: complete | partial | empty |
    failed | missed (Step B's five, the same meanings); late; error (redacted); rows_asserted. NOTHING UPDATES OR
    DELETES A ROW. A fetch that raised is a row; a poll whose time passed with no call is a row."

    APPEND-ONLY, enforced in the file itself: the triggers below (AVAILABILITY_TRIGGERS) abort every UPDATE and DELETE
    on both tables, whoever runs it, and refuse a source outside the vocabulary. They are created with the table (the
    after_create hook, so init_db(), the tests and the migration all make them) and again by
    migrate_availability_record.py (CREATE TRIGGER IF NOT EXISTS). Written ONLY by src/availability/record.py
    (write_observation), which also refuses an endpoint that carries a secret and a payload path outside
    logs/availability/<source>/<date>/. match_id is a plain integer, no foreign key: the row keeps the id as recorded
    and dedupe-matches never re-points it (the update trigger would abort its run; see the spec). fetched_at is
    NULL exactly when the status is 'missed' (no call was made). created_at is our insert time.
    """

    __tablename__ = "availability_observations"

    id: Mapped[int] = mapped_column(primary_key=True)
    sport: Mapped[Sport] = mapped_column(Enum(Sport), index=True)
    source: Mapped[str] = mapped_column(String(32))
    endpoint: Mapped[str] = mapped_column(String(512))
    match_id: Mapped[int | None] = mapped_column(Integer, index=True)       # ours, as recorded; NULL league-wide
    kickoff_at: Mapped[datetime | None] = mapped_column(DateTime)           # the stored kickoff then (UTC, naive)
    poll_label: Mapped[str | None] = mapped_column(String(16))              # "T-120" … "T-0", "T+20"; NULL unpolled
    scheduled_at: Mapped[datetime | None] = mapped_column(DateTime)         # the poll's time; a missed row has one
    fetched_at: Mapped[datetime | None] = mapped_column(DateTime)           # OUR clock, UTC; NULL only when missed
    http_status: Mapped[int | None] = mapped_column(Integer)
    payload_sha256: Mapped[str | None] = mapped_column(String(64))
    payload_path: Mapped[str | None] = mapped_column(String(512))           # logs/availability/<source>/<date>/…
    status: Mapped[str] = mapped_column(String(16))                         # complete|partial|empty|failed|missed
    late: Mapped[bool] = mapped_column(Boolean, default=False)
    error: Mapped[str | None] = mapped_column(String(256))                  # redacted
    rows_asserted: Mapped[int] = mapped_column(Integer, default=0)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utc_now_naive)

    __table_args__ = (
        CheckConstraint(f"status IN ({_sql_words(AVAILABILITY_STATUSES)})", name="ck_avail_obs_status"),
        CheckConstraint("(status = 'missed' AND fetched_at IS NULL) OR (status <> 'missed' AND fetched_at IS NOT NULL)",
                        name="ck_avail_obs_missed_has_no_fetch"),
        CheckConstraint("status <> 'missed' OR scheduled_at IS NOT NULL", name="ck_avail_obs_missed_was_scheduled"),
        CheckConstraint("rows_asserted >= 0 AND (rows_asserted = 0 OR status IN ('complete', 'partial'))",
                        name="ck_avail_obs_rows_asserted"),
        # Step B's key: one poll of one game at one stored kickoff is asked once (a re-dated game starts a fresh set)
        Index("uq_avail_obs_source_match_kickoff_poll", "source", "match_id", "kickoff_at", "poll_label",
              unique=True,
              sqlite_where=text("match_id IS NOT NULL AND kickoff_at IS NOT NULL AND poll_label IS NOT NULL")),
        # THE POLL KEY OF AN UNMAPPED POLL (#835 item 2; ARCHITECT 2026-11-05 09:40 ET, addendum 258 item 2(2), verbatim
        # in part: "the poll's uniqueness is keyed on (source, endpoint, scheduled_at) where scheduled_at is set (the
        # endpoint carries the game's own id; the scheduled poll time is the poll), a partial unique index beside the
        # existing one [...] No new column."): one poll is asked once whether or not its match maps
        Index("uq_avail_obs_source_endpoint_scheduled", "source", "endpoint", "scheduled_at", unique=True,
              sqlite_where=text("scheduled_at IS NOT NULL")),
        Index("ix_avail_obs_sport_source_fetched", "sport", "source", "fetched_at"),
    )


class AvailabilityAssertion(Base):
    """
    THE AVAILABILITY RECORD, ITS ASSERTIONS (ARCHITECT 2026-11-04 13:05 ET, addendum 252 item 1(b)). Verbatim:
    "`availability_assertions` — one row per fact a payload asserted, keyed to its observation: observation_id; sport;
    kind (a fixed vocabulary: depth_rank | projected_starter | confirmed_starter | eventual_starter | inactive |
    injury_status | plays_for); player_id (ours, NULL with the source's id beside it when unmapped: source_player_id,
    player_name verbatim); team_id (ours; NULL + source_team verbatim when unmapped); match_id (NULL for a team-level
    fact); attrs JSON (pos_abb, pos_slot, pos_rank, status text, the side); source_stamp (THE SOURCE'S OWN TIME for the
    fact: nflverse's `dt`; NULL where the source gives none — the NHL landing gives none); recorded_at (= the
    observation's fetched_at, denormalised for the as-of query). No valid_to column and no update: an interval is
    DERIVED".

    APPEND-ONLY as the observations are (the triggers abort UPDATE and DELETE). The insert guard refuses a kind outside
    the vocabulary, an observation that does not exist, an observation other than the newest one (O(1) on the rowid:
    only the observation just inserted receives assertions, so nothing is appended to an older fetch and reported as
    known since it; item 5, "no backdating"), one whose status is not complete or partial, a sport other than the
    observation's, and a recorded_at other than the observation's fetched_at. player_id and match_id are
    plain integers, no foreign key: no NFL or NHL player row exists to map to today, so player_id stays NULL with the
    source's id and name beside it (law 4: counted, never guessed), and dedupe-matches (which re-points the foreign
    keys to matches.id) leaves a record row's match id as recorded. team_id declares its reference to teams.id (not
    enforced: the app runs with foreign_keys off) so merge-teams knows the column: a merge whose retired team holds
    record rows is refused by the update trigger, the pair left and the reason receipted. The interval and the as-of
    reading are derived in src/availability/record.py; nothing here stores an end.
    """

    __tablename__ = "availability_assertions"

    id: Mapped[int] = mapped_column(primary_key=True)
    observation_id: Mapped[int] = mapped_column(ForeignKey("availability_observations.id"), index=True)
    sport: Mapped[Sport] = mapped_column(Enum(Sport))
    kind: Mapped[str] = mapped_column(String(24))
    player_id: Mapped[int | None] = mapped_column(Integer)                  # ours; NULL when unmapped
    source_player_id: Mapped[str | None] = mapped_column(String(64))        # the source's id, verbatim
    player_name: Mapped[str | None] = mapped_column(String(128))            # verbatim
    team_id: Mapped[int | None] = mapped_column(ForeignKey("teams.id"))     # ours; NULL when unmapped
    source_team: Mapped[str | None] = mapped_column(String(64))             # verbatim
    match_id: Mapped[int | None] = mapped_column(Integer)                   # NULL for a team-level fact
    attrs: Mapped[dict | None] = mapped_column(JSON)
    source_stamp: Mapped[datetime | None] = mapped_column(DateTime)         # the source's own time (UTC, naive)
    recorded_at: Mapped[datetime] = mapped_column(DateTime)                 # = the observation's fetched_at

    __table_args__ = (
        CheckConstraint("player_id IS NOT NULL OR source_player_id IS NOT NULL OR player_name IS NOT NULL",
                        name="ck_avail_asr_names_a_player"),
        CheckConstraint("team_id IS NOT NULL OR source_team IS NOT NULL", name="ck_avail_asr_names_a_team"),
        Index("ix_avail_asr_kind_team_recorded", "kind", "team_id", "recorded_at"),
        Index("ix_avail_asr_kind_match_recorded", "kind", "match_id", "recorded_at"),
        Index("ix_avail_asr_source_player_recorded", "source_player_id", "recorded_at"),
        Index("ix_avail_asr_sport_stamp", "sport", "source_stamp"),
        # the as-of read under the recorded clock: its time cut (recorded_at before the day after the instant) as an
        # index range, where (sport) alone walked every row of the sport (Codex on #841, round 1; ARCHITECT
        # 2026-11-05, addendum 262 item 4: "AN INDEX IS ALLOWED [...] it joins #831's migration (additive,
        # idempotent [...])": migrate_availability_record.py creates it on a store migrated before it, IF NOT EXISTS)
        Index("ix_avail_asr_sport_recorded", "sport", "recorded_at"),
    )


def _abort(msg: str) -> str:
    return "SELECT RAISE(ABORT, '" + msg.replace("'", "''") + "')"


# (name, table, CREATE TRIGGER IF NOT EXISTS …): the append-only enforcement and the insert guards (addendum 252 items 1
# and 3). One list, used by the after_create hooks below and by migrate_availability_record.py.
# THE SNAPSHOT HASH GUARD (ARCHITECT 2026-11-05 11:55 ET, addendum 262 item 1: "An observation of a snapshot source with
# rows and no hash is REFUSED by the insert guard with its reason"): an insert guard of its own, because CREATE TRIGGER
# IF NOT EXISTS never changes the assertions' guard on a store #831 already migrated; migrate_availability_record.py
# creates it there on its next run (additive and idempotent, the same ritual as the recorded-clock index, 262 item 4).
# record.write_observation refuses the same before any session opens; this refuses a raw INSERT around the writer.
# The insert guards also refuse a row whose id (or, for a polled observation, whose poll) is already stored: an
# INSERT OR REPLACE deletes the row it conflicts with WITHOUT firing a delete trigger (recursive_triggers is off),
# so the conflict is refused before it can happen. An upsert's DO UPDATE fires the update trigger.
_OBS, _ASR = "availability_observations", "availability_assertions"
# The snapshot hash guard's message, built OUTSIDE the trigger's f-string: a replacement field that spans lines is
# PEP 701 (Python 3.12 only) and a SyntaxError on the laptop's 3.10 (ARCHITECT 2026-11-07, addendum 280 item 2(a)).
# The rendered trigger SQL is byte-identical to the one it replaces (tests/test_schema_py310.py pins it).
_ASR_SNAPSHOT_HASH_MSG = (_ASR + ": an observation of a snapshot source asserts a row and keeps no payload_sha256: "
                          "the hash is the load identity (addendum 262 item 1)")
# THE POLL GUARD (#835 item 2; ARCHITECT 2026-11-05 09:40 ET, addendum 258 item 2(2): "the insert-guard's "already
# observed" branch extended to it"): built as an insert guard of its own, as the snapshot hash guard is, because CREATE
# TRIGGER IF NOT EXISTS never changes trg_availability_observations_insert_guard on a store already migrated; the
# migration creates it there on its next run. Its message carries the insert guard's own words ("this poll is already
# observed"), so record.write_observation reads either as "already observed" (its row stands; nothing written).
_OBS_POLL_GUARD_MSG = (_OBS + ": this poll is already observed (its row stands; append-only): the same source, "
                       "endpoint and scheduled time (#835 item 2, addendum 258 item 2(2))")
AVAILABILITY_TRIGGERS = tuple(
    [(f"trg_{t}_no_{op.lower()}", t,
      f"CREATE TRIGGER IF NOT EXISTS trg_{t}_no_{op.lower()} BEFORE {op} ON {t} "
      f"BEGIN {_abort(f'{t} {APPEND_ONLY}')}; END")
     for t in (_OBS, _ASR) for op in ("UPDATE", "DELETE")]
    + [("trg_availability_observations_insert_guard", _OBS,
        f"CREATE TRIGGER IF NOT EXISTS trg_availability_observations_insert_guard BEFORE INSERT ON {_OBS} BEGIN "
        f"{_abort(f'{_OBS}: source is not in the vocabulary (addendum 252 item 3)')} "
        f"WHERE NEW.source NOT IN ({_sql_words(AVAILABILITY_SOURCES)}); "
        f"{_abort(f'{_OBS} {APPEND_ONLY}: a row with this id exists')} "
        f"WHERE EXISTS (SELECT 1 FROM {_OBS} x WHERE x.id = NEW.id); "
        f"{_abort(f'{_OBS}: this poll is already observed (its row stands; append-only)')} "
        f"WHERE NEW.match_id IS NOT NULL AND NEW.kickoff_at IS NOT NULL AND NEW.poll_label IS NOT NULL "
        f"AND EXISTS (SELECT 1 FROM {_OBS} x WHERE x.source = NEW.source AND x.match_id = NEW.match_id "
        f"AND x.kickoff_at = NEW.kickoff_at AND x.poll_label = NEW.poll_label); END"),
       ("trg_availability_assertions_insert_guard", _ASR,
        f"CREATE TRIGGER IF NOT EXISTS trg_availability_assertions_insert_guard BEFORE INSERT ON {_ASR} BEGIN "
        f"{_abort(f'{_ASR}: kind is not in the vocabulary (addendum 252 item 1(b))')} "
        f"WHERE NEW.kind NOT IN ({_sql_words(AVAILABILITY_KINDS)}); "
        f"{_abort(f'{_ASR} {APPEND_ONLY}: a row with this id exists')} "
        f"WHERE EXISTS (SELECT 1 FROM {_ASR} x WHERE x.id = NEW.id); "
        f"{_abort(f'{_ASR}: no such observation')} "
        f"WHERE NOT EXISTS (SELECT 1 FROM {_OBS} o WHERE o.id = NEW.observation_id); "
        f"{_abort(f'{_ASR}: only the newest observation receives assertions (no backdating, addendum 252 item 5)')} "
        f"WHERE NEW.observation_id <> (SELECT MAX(o.id) FROM {_OBS} o); "
        f"{_abort(f'{_ASR}: only a complete or partial observation asserts a fact')} "
        f"WHERE (SELECT o.status FROM {_OBS} o WHERE o.id = NEW.observation_id) NOT IN ('complete', 'partial'); "
        f"{_abort(f'{_ASR}: sport is not the observation sport')} "
        f"WHERE NEW.sport IS NOT (SELECT o.sport FROM {_OBS} o WHERE o.id = NEW.observation_id); "
        f"{_abort(f'{_ASR}: recorded_at is not the observation fetched_at (addendum 252 item 1(b))')} "
        f"WHERE NEW.recorded_at IS NOT (SELECT o.fetched_at FROM {_OBS} o WHERE o.id = NEW.observation_id); END"),
       ("trg_availability_assertions_snapshot_hash_guard", _ASR,
        f"CREATE TRIGGER IF NOT EXISTS trg_availability_assertions_snapshot_hash_guard BEFORE INSERT ON {_ASR} BEGIN "
        f"{_abort(_ASR_SNAPSHOT_HASH_MSG)} "
        f"WHERE EXISTS (SELECT 1 FROM {_OBS} o WHERE o.id = NEW.observation_id "
        f"AND o.source IN ({_sql_words(AVAILABILITY_SNAPSHOT_SOURCES)}) AND o.payload_sha256 IS NULL); END"),
       ("trg_availability_observations_poll_guard", _OBS,
        f"CREATE TRIGGER IF NOT EXISTS trg_availability_observations_poll_guard BEFORE INSERT ON {_OBS} BEGIN "
        f"{_abort(_OBS_POLL_GUARD_MSG)} "
        f"WHERE NEW.scheduled_at IS NOT NULL "
        f"AND EXISTS (SELECT 1 FROM {_OBS} x WHERE x.source = NEW.source AND x.endpoint = NEW.endpoint "
        f"AND x.scheduled_at = NEW.scheduled_at); END")])

for _name, _table, _sql in AVAILABILITY_TRIGGERS:
    event.listen(Base.metadata.tables[_table], "after_create", DDL(_sql).execute_if(dialect="sqlite"))


# ---------------------------------------------------------------------------
# Match participants — starter roles per sport (Phase 5)
# ---------------------------------------------------------------------------


class MatchParticipant(Base):
    """
    A player playing a specific role in a match.

    Sport-agnostic abstraction for "this player matters for this match":
      - baseball: role="starting_pitcher", "closer"
      - soccer:   role="goalkeeper" (when we care about specific keepers)
      - nfl:      role="starting_qb"

    `kind` mirrors Lineup: "projected" (probable, days before) vs "confirmed"
    (officially announced, hours before).

    For now MLB starting pitchers are the only use case. Schema is intentionally
    flexible so we don't migrate again when adding NFL QBs or NHL goalies.
    """

    __tablename__ = "match_participants"

    id: Mapped[int] = mapped_column(primary_key=True)
    match_id: Mapped[int] = mapped_column(ForeignKey("matches.id"), index=True)
    team_id: Mapped[int] = mapped_column(ForeignKey("teams.id"), index=True)
    role: Mapped[str] = mapped_column(String(32))  # "starting_pitcher", etc.
    kind: Mapped[str] = mapped_column(String(16), default="projected")
    player_source_id: Mapped[str | None] = mapped_column(String(64))
    player_name: Mapped[str] = mapped_column(String(128))
    source: Mapped[str] = mapped_column(String(64), default="mlb_stats_api")
    refreshed_at: Mapped[datetime] = mapped_column(DateTime, default=utc_now_naive)

    __table_args__ = (
        Index("ix_participant_match_team_role", "match_id", "team_id", "role"),
    )


# ---------------------------------------------------------------------------
# Player season stats (Phase 6a — player power ratings)
# ---------------------------------------------------------------------------


class PlayerSeasonStats(Base):
    """
    One row per (player, team, season). Aggregate stats for that span.

    The "team" dimension matters because mid-season transfers create two rows
    for the same player in the same season — useful for rating decay logic
    (e.g. weighting current-team performance higher than prior-team).

    Stats are sport-agnostic in name but the *meaning* is sport-specific:
      - Soccer: minutes, goals, assists, shots, key_passes, tackles, etc.
      - Baseball: maybe later — for now the rating model is team-rate based.

    All counting stats are season-to-date snapshots. Rates (per-90, per-game)
    are computed on demand from these counters + minutes/appearances.
    """

    __tablename__ = "player_season_stats"

    id: Mapped[int] = mapped_column(primary_key=True)
    player_id: Mapped[int] = mapped_column(ForeignKey("players.id"), index=True)
    team_id: Mapped[int] = mapped_column(ForeignKey("teams.id"), index=True)
    season: Mapped[str] = mapped_column(String(16), index=True)
    competition_code: Mapped[str | None] = mapped_column(String(32), index=True)

    # Time on pitch
    appearances: Mapped[int] = mapped_column(Integer, default=0)
    lineups: Mapped[int] = mapped_column(Integer, default=0)  # times in starting XI
    minutes: Mapped[int] = mapped_column(Integer, default=0)

    # Attacking
    goals: Mapped[int] = mapped_column(Integer, default=0)
    assists: Mapped[int] = mapped_column(Integer, default=0)
    shots: Mapped[int] = mapped_column(Integer, default=0)
    shots_on_target: Mapped[int] = mapped_column(Integer, default=0)

    # Creation / playmaking
    key_passes: Mapped[int] = mapped_column(Integer, default=0)
    pass_accuracy: Mapped[float | None] = mapped_column(Float)  # 0..1
    dribble_success: Mapped[int] = mapped_column(Integer, default=0)

    # Defending
    tackles: Mapped[int] = mapped_column(Integer, default=0)
    interceptions: Mapped[int] = mapped_column(Integer, default=0)
    duels_won: Mapped[int] = mapped_column(Integer, default=0)
    fouls_committed: Mapped[int] = mapped_column(Integer, default=0)
    fouls_drawn: Mapped[int] = mapped_column(Integer, default=0)

    # Cards / discipline
    yellow_cards: Mapped[int] = mapped_column(Integer, default=0)
    red_cards: Mapped[int] = mapped_column(Integer, default=0)

    # Goalkeeping (null for outfield)
    saves: Mapped[int | None] = mapped_column(Integer)
    goals_conceded: Mapped[int | None] = mapped_column(Integer)
    clean_sheets: Mapped[int | None] = mapped_column(Integer)

    # API-Football's own rating (helpful sanity check but not authoritative)
    rating_avg: Mapped[float | None] = mapped_column(Float)

    source: Mapped[str] = mapped_column(String(64), default="api_football")
    refreshed_at: Mapped[datetime] = mapped_column(DateTime, default=utc_now_naive)

    player: Mapped[Player] = relationship()
    team: Mapped[Team] = relationship()

    __table_args__ = (
        Index("ix_pss_player_team_season", "player_id", "team_id", "season", unique=True),
        Index("ix_pss_team_season", "team_id", "season"),
    )


# ---------------------------------------------------------------------------
# MLB pitcher season stats (Phase 11 — pitcher-aware run predictions)
# ---------------------------------------------------------------------------


class PitcherSeasonStats(Base):
    """
    Season-to-date pitching aggregates for an MLB pitcher.

    Separate from PlayerSeasonStats because the stat shape doesn't overlap
    (ERA/WHIP/IP/K vs goals/assists/tackles). Keeps schema honest about
    what each table actually contains rather than forcing a one-table-fits-all.

    Sourced from MLB Stats API (the trusted source). Refreshed by
    `sync-pitcher-stats`. Used at predict time to compute a pitcher-aware
    run-allowed multiplier on the opponent's run profile.
    """

    __tablename__ = "pitcher_season_stats"

    id: Mapped[int] = mapped_column(primary_key=True)
    # MLB Stats API's `person.id` for the pitcher. Stored as string for
    # consistency with other source IDs. We don't FK to Player because
    # we don't necessarily have a Player row for every pitcher (we only
    # sync probable starters into MatchParticipant; deeper player table
    # is a soccer-only thing for now).
    player_source_id: Mapped[str] = mapped_column(String(64), index=True)
    player_name: Mapped[str] = mapped_column(String(128))
    team_id: Mapped[int | None] = mapped_column(ForeignKey("teams.id"), index=True)
    season: Mapped[str] = mapped_column(String(16), index=True)

    # Core counters
    games: Mapped[int] = mapped_column(Integer, default=0)
    games_started: Mapped[int] = mapped_column(Integer, default=0)
    innings_pitched: Mapped[float] = mapped_column(Float, default=0.0)
    earned_runs: Mapped[int] = mapped_column(Integer, default=0)
    runs_allowed: Mapped[int] = mapped_column(Integer, default=0)
    hits_allowed: Mapped[int] = mapped_column(Integer, default=0)
    walks: Mapped[int] = mapped_column(Integer, default=0)
    strikeouts: Mapped[int] = mapped_column(Integer, default=0)
    home_runs_allowed: Mapped[int] = mapped_column(Integer, default=0)

    # Derived rates (also stored to avoid recomputation, but trust the
    # counters above as source of truth — these can drift if recomputed).
    era: Mapped[float | None] = mapped_column(Float)
    whip: Mapped[float | None] = mapped_column(Float)
    k_per_9: Mapped[float | None] = mapped_column(Float)
    bb_per_9: Mapped[float | None] = mapped_column(Float)

    source: Mapped[str] = mapped_column(String(64), default="mlb_stats_api")
    refreshed_at: Mapped[datetime] = mapped_column(DateTime, default=utc_now_naive)

    team: Mapped[Team | None] = relationship()

    __table_args__ = (
        Index("ix_pss_pitcher_season", "player_source_id", "season", unique=True),
    )


# ---------------------------------------------------------------------------
# MLB bullpen aggregate stats (Phase 12.2 — late-game pitching signal)
# ---------------------------------------------------------------------------


class BullpenSeasonStats(Base):
    """
    Season-to-date aggregate bullpen pitching stats for one MLB team.

    The bullpen handles ~40% of innings in a typical modern MLB game. Our
    prior modeling used only the starter's ERA, implicitly treating the
    bullpen as league-average. This table backs the bullpen component of
    the effective team ERA used in predictions.

    One row per (team, season). Sourced from MLB Stats API's pitching
    splits endpoint with type=bullpen. Refreshed by `sync-bullpen-stats`.
    """

    __tablename__ = "bullpen_season_stats"

    id: Mapped[int] = mapped_column(primary_key=True)
    team_id: Mapped[int] = mapped_column(ForeignKey("teams.id"), index=True)
    season: Mapped[str] = mapped_column(String(16), index=True)

    # Core aggregates
    games: Mapped[int] = mapped_column(Integer, default=0)
    innings_pitched: Mapped[float] = mapped_column(Float, default=0.0)
    earned_runs: Mapped[int] = mapped_column(Integer, default=0)
    runs_allowed: Mapped[int] = mapped_column(Integer, default=0)
    hits_allowed: Mapped[int] = mapped_column(Integer, default=0)
    walks: Mapped[int] = mapped_column(Integer, default=0)
    strikeouts: Mapped[int] = mapped_column(Integer, default=0)
    home_runs_allowed: Mapped[int] = mapped_column(Integer, default=0)
    saves: Mapped[int] = mapped_column(Integer, default=0)
    blown_saves: Mapped[int] = mapped_column(Integer, default=0)

    # Derived rates
    era: Mapped[float | None] = mapped_column(Float)
    whip: Mapped[float | None] = mapped_column(Float)
    k_per_9: Mapped[float | None] = mapped_column(Float)
    bb_per_9: Mapped[float | None] = mapped_column(Float)

    # Phase 12.4: recent bullpen form (rolling window, e.g. last 10 days).
    # Captures a bullpen that's caving (or locking in) recently — the
    # season aggregate is too slow to reflect a week-long collapse. Blended
    # 70/30 with season ERA at predict time. None when the recent window
    # has too few innings to be meaningful.
    recent_era: Mapped[float | None] = mapped_column(Float)
    recent_innings_pitched: Mapped[float | None] = mapped_column(Float)
    recent_window_days: Mapped[int | None] = mapped_column(Integer)
    recent_refreshed_at: Mapped[datetime | None] = mapped_column(DateTime)

    source: Mapped[str] = mapped_column(String(64), default="mlb_stats_api")
    refreshed_at: Mapped[datetime] = mapped_column(DateTime, default=utc_now_naive)

    team: Mapped[Team] = relationship()

    __table_args__ = (
        Index("ix_bss_team_season", "team_id", "season", unique=True),
    )


class KalshiSettledMarket(Base):
    """
    KALSHI SETTLED-MARKET HISTORY (ARCHITECT 2026-10-14 10:01 ET, addendum 67 item 1; Issue #519): "a stored record
    of every settled Kalshi game market in our series, with the last two-sided quote before kickoff, so the
    backtests and the older-season tests have a Kalshi close where no book close exists." Written ONLY by
    `kalshi-history` (src/ingestion/kalshi_history.py), which writes this table and nothing else: no odds snapshot,
    no close used by grading, no prediction row. Nothing reads it as a close until a later ruling says so.

    One row per market ticker (unique), inserted once and never deleted by the ingest. A market the shared
    matcher refuses is kept with match_id and side null and the refusal reason in notes, never guessed. Prices are
    the exchange's own (dollars, 0..1), read by each candle shape's own keys; a null price is never filled.
    Created by migrate_kalshi_settled_markets.py.

    THE IDENTITY HOLD (ARCHITECT 2026-10-18, addendum 127 item 3(c)): on a clock series a market can be HELD, kept
    with match_id null and "identity hold: earlier event <ticker> of the pair unsettled/out of step" in notes (an
    earlier event dated within 10 days before it, addendum 132 item 3(c)). "The one exception to 'inserted once'": a
    later run places a held row in place when its hold clears (match_id, side, source, fetched_at, the quote; notes
    appended). The ruled re-place, `kalshi-history place-held` (addendum 130 item 2(c)), writes the same columns on
    one row with match_id null and a hold or refusal note, and nothing when its candle call fails for now (addendum
    132 item 3(a)). Nothing writes a row that has a match_id: nothing already placed is moved.
    """

    __tablename__ = "kalshi_settled_markets"

    id: Mapped[int] = mapped_column(primary_key=True)
    ticker: Mapped[str] = mapped_column(String(128), unique=True, index=True)
    event_ticker: Mapped[str | None] = mapped_column(String(128), index=True)
    series: Mapped[str] = mapped_column(String(64), index=True)
    side: Mapped[str | None] = mapped_column(String(8))                          # 'HOME' | 'AWAY' | 'DRAW' | null
    match_id: Mapped[int | None] = mapped_column(ForeignKey("matches.id"), index=True)
    yes_sub_title: Mapped[str | None] = mapped_column(String(128))
    kalshi_result: Mapped[str | None] = mapped_column(String(8))                 # 'yes' | 'no' | null
    close_time: Mapped[datetime | None] = mapped_column(DateTime)               # naive UTC
    settled_time: Mapped[datetime | None] = mapped_column(DateTime)             # naive UTC
    source: Mapped[str] = mapped_column(String(16))                              # 'historical' | 'live'
    fetched_at: Mapped[datetime] = mapped_column(DateTime)
    last_ts: Mapped[datetime | None] = mapped_column(DateTime)                  # end_period_ts, naive UTC
    last_bid: Mapped[float | None] = mapped_column(Float)
    last_ask: Mapped[float | None] = mapped_column(Float)
    last_mid: Mapped[float | None] = mapped_column(Float)
    candles_6h: Mapped[int | None] = mapped_column(Integer)
    candles_two_sided: Mapped[int | None] = mapped_column(Integer)
    gaps: Mapped[int | None] = mapped_column(Integer)                            # minutes missing in the 6h window
    raw_first_candle: Mapped[dict | None] = mapped_column(JSON)
    notes: Mapped[str | None] = mapped_column(String(2000))
