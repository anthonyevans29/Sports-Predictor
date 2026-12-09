"""
THE PRIVATE STORE'S SCHEMA (lane inferred-layer, PR 1; ARCHITECT 2026-12-03, addendum 634 items 2(a), 2(l), 2(m) and 5;
docs/specs/inferred-layer.md sections 1.1, 1.2 and 1.4; #1114 items 4 and 12).

- Core Table objects in their OWN MetaData, never Base.metadata and never a __tablename__ (spec 1.4: the test that only
  src/db/schema.py assigns __tablename__ holds unchanged). init_db() never creates a private table.
- One SQLite file per source, and a source's file holds only its own type's tables (634 2(a); #1114 item 12):
  TABLES_BY_TYPE names them. Three store types: an api source, an inferred reader's domain, and the calls ledger
  (the one source named inferred_calls, spec 1.1).
- APPEND-ONLY, enforced in the file itself (375 item 2(b): "a change of mind is a new row"; 634 2(a): "a destroy is one
  folder, never a DELETE"): every table has a no-UPDATE and a no-DELETE trigger, and an insert guard that also refuses
  a row whose id, or whose unique key, is already stored. An INSERT OR REPLACE deletes the row it conflicts with
  WITHOUT firing a delete trigger (recursive_triggers is off), so the conflict is refused before it can happen; the
  same reasoning as sports.db's availability triggers (src/db/schema.py, AVAILABILITY_TRIGGERS).
- The vocabularies are this module's own. PRIVATE_RECORD_KINDS is a LITERAL COPY of src/db/schema.py's
  AVAILABILITY_KINDS, never an import (spec 1.2: "extended, not replaced"; AVAILABILITY_KINDS and the
  trg_availability_* triggers are untouched); a test pins the copy equal.

This module imports only SQLAlchemy: nothing from src.db.database or config, so loading the schema never opens the app
engine (whose connect hook makes data/'s folder) and never reads a setting.
"""
from __future__ import annotations

from sqlalchemy import (
    DDL,
    CheckConstraint,
    Column,
    Float,
    ForeignKey,
    Index,
    Integer,
    MetaData,
    Table,
    Text,
    UniqueConstraint,
    event,
    text,
)
from sqlalchemy.engine import Engine

metadata = MetaData()

# ---------------------------------------------------------------------------
# The vocabularies
# ---------------------------------------------------------------------------

STORE_TYPES = ("api", "inferred", "ledger")
TIERS = ("api", "inferred")
# The calls ledger is its own source with this one name; type ledger goes only with it, and it only with type ledger.
LEDGER_SOURCE = "inferred_calls"
# Reserved: no private file can ever match the backup pull's sports_* pattern (spec section 1).
RESERVED_SOURCE = "sports"

# A LITERAL COPY of src/db/schema.py AVAILABILITY_KINDS (spec 1.2; critique F17): the api tier's kinds, exactly.
PRIVATE_RECORD_KINDS = ("depth_rank", "projected_starter", "confirmed_starter", "eventual_starter", "inactive",
                        "injury_status", "plays_for")
API_KINDS = PRIVATE_RECORD_KINDS
# The inferred tier's own kinds (spec 3.4: an inferred claim never uses an api kind). context_note is inferred-only
# (375 2(c): notes are defined inside the inferred layer) and is the one kind with no element.
INFERRED_KINDS = ("inferred_starter", "context_note")
ELEMENTLESS_KINDS = ("context_note",)
# 375 item 2(b). The pilot's reader writes no projected row (634 4(a)); the vocabulary keeps the word.
STATUS_WORDS = ("projected", "likely", "stated")
# inferred_call_inputs: one row per observation handed, one row for the facts handed (spec 1.1).
CALL_INPUT_ROW_KINDS = ("observation", "facts")
# inferred_calls: the reservation before the request, the settlement after (spec 1.1).
LEDGER_ROW_KINDS = ("reservation", "settlement")
CALL_OUTCOMES = ("answered", "no_evidence", "refused", "failed")
# private_migrations.how: written by private-init for every migrate file present at birth, or by the migrate file.
MIGRATION_HOWS = ("init", "migrate")

APPEND_ONLY = "is append-only (375 item 2(b); 634 item 2(a): nothing updates or deletes a row)"


def _words(words) -> str:
    return ", ".join("'" + w.replace("'", "''") + "'" for w in words)


def _abort(msg: str) -> str:
    return "SELECT RAISE(ABORT, '" + msg.replace("'", "''") + "')"


# ---------------------------------------------------------------------------
# Common to every store: the store's identity (one row, written once) and its migrations
# ---------------------------------------------------------------------------

private_store = Table(
    "private_store", metadata,
    Column("id", Integer, primary_key=True, autoincrement=False),
    Column("source", Text, nullable=False),
    Column("store_type", Text, nullable=False),
    Column("created_at", Text, nullable=False),             # UTC ISO
    CheckConstraint("id = 1", name="ck_private_store_one_row"),
    CheckConstraint(f"store_type IN ({_words(STORE_TYPES)})", name="ck_private_store_type"),
    CheckConstraint(f"source <> '{RESERVED_SOURCE}'", name="ck_private_store_not_sports"),
    CheckConstraint(f"(store_type = 'ledger') = (source = '{LEDGER_SOURCE}')", name="ck_private_store_ledger_name"),
)

private_migrations = Table(
    "private_migrations", metadata,
    Column("file", Text, primary_key=True),                 # migrate_private_<what>.py
    Column("applied_at", Text, nullable=False),             # UTC ISO
    Column("how", Text, nullable=False),
    CheckConstraint(f"how IN ({_words(MIGRATION_HOWS)})", name="ck_private_migrations_how"),
)

# ---------------------------------------------------------------------------
# Tier api (spec 1.1). Defined for 634 2(a) and #1114 item 12; no api source is initialised in the pilot (634 2(l)).
# ---------------------------------------------------------------------------

api_observations = Table(
    "api_observations", metadata,
    Column("id", Integer, primary_key=True),
    Column("tier", Text, nullable=False),
    Column("payload_path", Text, nullable=False),           # under <source>/payloads/ only (spec 1.2)
    Column("payload_sha256", Text, nullable=False),
    Column("fetched_at", Text, nullable=False),             # OUR clock, UTC ISO
    Column("http_status", Integer),
)

api_assertions = Table(
    "api_assertions", metadata,
    Column("id", Integer, primary_key=True),
    Column("observation_id", Integer, ForeignKey("api_observations.id"), nullable=False),
    Column("tier", Text, nullable=False),
    Column("kind", Text, nullable=False),
    Column("provider_ids", Text, nullable=False),           # JSON: the league's own ids (spec 1.3)
    Column("external_ids", Text),                           # JSON: the stored match's external_ids; NULL unmapped
    Column("source_stamp", Text),                           # the source's own time; NULL where it gives none
    Column("attrs", Text, nullable=False),                  # JSON: the league's words verbatim
)

# ---------------------------------------------------------------------------
# Tier inferred: one store per news domain (spec 1.1, 3.2)
# ---------------------------------------------------------------------------

inferred_observations = Table(
    "inferred_observations", metadata,
    Column("id", Integer, primary_key=True),
    Column("tier", Text, nullable=False),
    Column("text", Text, nullable=False),                   # the page trimmed for one game, as handed to a call
    Column("text_sha256", Text, nullable=False),
    Column("page_url", Text, nullable=False),
    Column("page_sha256", Text, nullable=False),            # the raw page's
    Column("payload_path", Text, nullable=False),           # the raw page, kept once per run in payloads/
    Column("trim_version", Text, nullable=False),
    Column("fetched_at", Text, nullable=False),             # OUR clock, UTC ISO
    # #1114 item 4: the publication time the page showed, and the rule that read it. NULL = not shown (law 4: never
    # guessed). The extraction and its comparison are PR 2's.
    Column("shown_published_at", Text),
    Column("shown_time_rule", Text),
)

_OBS_ROW = ("position", "observation_id", "observation_sha256")
_FACTS_ROW = ("home_provider_id", "away_provider_id", "start_time", "max_tokens", "request_body_sha256",
              "builder_version")


def _shape(row_kind: str, required, absent) -> str:
    """One arm of a per-row-kind CHECK: this row kind, its own columns set, the other kind's columns NULL."""
    return ("(row_kind = '" + row_kind + "'" + "".join(f" AND {c} IS NOT NULL" for c in required)
            + "".join(f" AND {c} IS NULL" for c in absent) + ")")


inferred_call_inputs = Table(
    "inferred_call_inputs", metadata,
    Column("id", Integer, primary_key=True),
    Column("tier", Text, nullable=False),
    Column("call_id", Text, nullable=False),
    Column("row_kind", Text, nullable=False),
    # an observation row: its place in the call's ordered input, the observation and its sha256
    Column("position", Integer),
    Column("observation_id", Integer, ForeignKey("inferred_observations.id")),
    Column("observation_sha256", Text),
    # the facts row: the two teams' provider ids and the start time as handed, the output bound, and (634 2(m)) the
    # sha256 of the whole serialised request body and the request builder's version
    Column("home_provider_id", Text),
    Column("away_provider_id", Text),
    Column("start_time", Text),
    Column("max_tokens", Integer),
    Column("request_body_sha256", Text),
    Column("builder_version", Text),
    CheckConstraint(f"row_kind IN ({_words(CALL_INPUT_ROW_KINDS)})", name="ck_inferred_call_inputs_row_kind"),
    CheckConstraint(_shape("observation", _OBS_ROW, _FACTS_ROW) + " OR " + _shape("facts", _FACTS_ROW, _OBS_ROW),
                    name="ck_inferred_call_inputs_shape"),
    UniqueConstraint("call_id", "position", name="uq_inferred_call_inputs_call_position"),
    # one facts row per call
    Index("uq_inferred_call_inputs_call_facts", "call_id", unique=True, sqlite_where=text("row_kind = 'facts'")),
)

inferred_assertions = Table(
    "inferred_assertions", metadata,
    Column("id", Integer, primary_key=True),
    Column("tier", Text, nullable=False),
    Column("call_id", Text, nullable=False),
    Column("kind", Text, nullable=False),
    Column("status_word", Text, nullable=False),
    Column("element", Text),                                # NULL only for a context_note (the CHECK below)
    Column("side", Text),
    Column("provider_ids", Text, nullable=False),           # JSON
    Column("external_ids", Text),                           # JSON
    Column("claim", Text, nullable=False),                  # JSON
    Column("evidence", Text, nullable=False),               # JSON [{observation_id, url, shown_published_at}]
    Column("fetched_at", Text, nullable=False),
    Column("provider", Text, nullable=False),
    Column("model", Text, nullable=False),
    Column("prompt_file", Text, nullable=False),
    Column("prompt_sha256", Text, nullable=False),
    Column("lineage", Text, nullable=False),                # spec 7.5; 634 4(c)
    Column("confidence", Float, nullable=False),            # 375 2(a) "with a confidence"; 634 4(f)
    CheckConstraint(f"element IS NOT NULL OR kind IN ({_words(ELEMENTLESS_KINDS)})",
                    name="ck_inferred_assertions_element"),
    CheckConstraint("confidence >= 0 AND confidence <= 1", name="ck_inferred_assertions_confidence"),
)

# ---------------------------------------------------------------------------
# The calls ledger: the source named inferred_calls only, timer calls only (spec 1.1). No page text, page hash or
# answer text: the input manifest stays in the domain's store.
# ---------------------------------------------------------------------------

_RESERVATION_ROW = ("element", "games", "domain", "provider", "model", "prompt_sha256", "started_at", "bound_tokens")
_SETTLEMENT_ROW = ("ended_at", "outcome")
_SETTLEMENT_ONLY = ("ended_at", "input_tokens", "output_tokens", "outcome")

inferred_calls = Table(
    "inferred_calls", metadata,
    Column("id", Integer, primary_key=True),
    Column("call_id", Text, nullable=False),
    Column("row_kind", Text, nullable=False),
    # the reservation, before the request
    Column("element", Text),
    Column("games", Text),                                  # JSON: the games and sides asked
    Column("domain", Text),                                 # the one domain whose pages it read
    Column("provider", Text),
    Column("model", Text),
    Column("prompt_sha256", Text),
    Column("started_at", Text),
    Column("bound_tokens", Integer),                        # the input bound plus max_tokens (spec section 6)
    # the settlement, after
    Column("ended_at", Text),
    Column("input_tokens", Integer),                        # the provider's own counts; NULL = no usage block
    Column("output_tokens", Integer),
    Column("outcome", Text),
    CheckConstraint(f"row_kind IN ({_words(LEDGER_ROW_KINDS)})", name="ck_inferred_calls_row_kind"),
    CheckConstraint(f"outcome IS NULL OR outcome IN ({_words(CALL_OUTCOMES)})", name="ck_inferred_calls_outcome"),
    CheckConstraint(_shape("reservation", _RESERVATION_ROW, _SETTLEMENT_ONLY) + " OR "
                    + _shape("settlement", _SETTLEMENT_ROW, _RESERVATION_ROW), name="ck_inferred_calls_shape"),
    # A call that ends without a usage block settles as failed and keeps its bound (spec 1.1): only a failed
    # settlement may carry no counts, and the two counts are both set or both NULL.
    CheckConstraint("(input_tokens IS NULL) = (output_tokens IS NULL)", name="ck_inferred_calls_counts_paired"),
    CheckConstraint("row_kind <> 'settlement' OR outcome = 'failed' OR input_tokens IS NOT NULL",
                    name="ck_inferred_calls_counts_unless_failed"),
    CheckConstraint("bound_tokens IS NULL OR bound_tokens > 0", name="ck_inferred_calls_bound"),
    CheckConstraint("(input_tokens IS NULL OR input_tokens >= 0) AND (output_tokens IS NULL OR output_tokens >= 0)",
                    name="ck_inferred_calls_counts_nonnegative"),
    UniqueConstraint("call_id", "row_kind", name="uq_inferred_calls_call_row_kind"),
)

# ---------------------------------------------------------------------------
# Which tables each store type holds (634 2(a); #1114 item 12): the common two, then the type's own.
# ---------------------------------------------------------------------------

COMMON_TABLES = ("private_store", "private_migrations")
TABLES_BY_TYPE = {
    "api": COMMON_TABLES + ("api_observations", "api_assertions"),
    "inferred": COMMON_TABLES + ("inferred_observations", "inferred_call_inputs", "inferred_assertions"),
    "ledger": COMMON_TABLES + ("inferred_calls",),
}

# ---------------------------------------------------------------------------
# The triggers (trg_private_*): no UPDATE and no DELETE on every table, and one insert guard per table.
# (name, table, CREATE TRIGGER IF NOT EXISTS ...): one list, used by the after_create hooks below and by
# create_tables() (so a migrate file can lay them on a store whose tables already exist).
# ---------------------------------------------------------------------------


def _exists(table: str, where: str) -> str:
    return f"EXISTS (SELECT 1 FROM {table} x WHERE {where})"


def _guard(table: str, arms) -> tuple:
    """The table's insert guard: one RAISE(ABORT) per (message, condition) arm, in order."""
    name = f"trg_private_{table}_insert_guard"
    # "<table> is append-only ...", else "<table>: <reason>"
    body = " ".join(f"{_abort(table + (' ' if msg.startswith('is ') else ': ') + msg)} WHERE {cond};"
                    for msg, cond in arms)
    return (name, table, f"CREATE TRIGGER IF NOT EXISTS {name} BEFORE INSERT ON {table} BEGIN {body} END")


def _id_arm(table: str) -> tuple:
    """The REPLACE guard on the id: a row with this id already stored aborts the insert (critique F1)."""
    return (f"{APPEND_ONLY}: a row with this id exists", _exists(table, "x.id = NEW.id"))


def _tier_arm(tier: str) -> tuple:
    return (f"tier is not '{tier}' (375 item 2(a): every row carries its tier)", f"NEW.tier IS NOT '{tier}'")


_INSERT_GUARDS = [
    _guard("private_store", [
        (f"{APPEND_ONLY}: the store's identity is written once", _exists("private_store", "1")),
    ]),
    _guard("private_migrations", [
        (f"{APPEND_ONLY}: this migrate file is already recorded", _exists("private_migrations", "x.file = NEW.file")),
    ]),
    _guard("api_observations", [
        _tier_arm("api"),
        _id_arm("api_observations"),
    ]),
    _guard("api_assertions", [
        _tier_arm("api"),
        ("kind is not an api kind (spec 1.2: the record's kinds, copied)", f"NEW.kind NOT IN ({_words(API_KINDS)})"),
        _id_arm("api_assertions"),
        ("no such observation", "NOT " + _exists("api_observations", "x.id = NEW.observation_id")),
    ]),
    _guard("inferred_observations", [
        _tier_arm("inferred"),
        _id_arm("inferred_observations"),
    ]),
    _guard("inferred_call_inputs", [
        _tier_arm("inferred"),
        _id_arm("inferred_call_inputs"),
        (f"{APPEND_ONLY}: this call already has a row at this position",
         "NEW.position IS NOT NULL AND "
         + _exists("inferred_call_inputs", "x.call_id = NEW.call_id AND x.position = NEW.position")),
        (f"{APPEND_ONLY}: this call already has its facts row",
         "NEW.row_kind = 'facts' AND "
         + _exists("inferred_call_inputs", "x.call_id = NEW.call_id AND x.row_kind = 'facts'")),
        ("no such observation",
         "NEW.observation_id IS NOT NULL AND NOT " + _exists("inferred_observations", "x.id = NEW.observation_id")),
        ("observation_sha256 is not that observation's text_sha256",
         "NEW.observation_id IS NOT NULL AND NEW.observation_sha256 IS NOT "
         "(SELECT o.text_sha256 FROM inferred_observations o WHERE o.id = NEW.observation_id)"),
    ]),
    _guard("inferred_assertions", [
        _tier_arm("inferred"),
        ("kind is not an inferred kind (spec 3.4: an inferred claim never uses an api kind)",
         f"NEW.kind NOT IN ({_words(INFERRED_KINDS)})"),
        ("status_word is not in the vocabulary (375 item 2(b))", f"NEW.status_word NOT IN ({_words(STATUS_WORDS)})"),
        _id_arm("inferred_assertions"),
    ]),
    _guard("inferred_calls", [
        _id_arm("inferred_calls"),
        (f"{APPEND_ONLY}: this call already has this row",
         _exists("inferred_calls", "x.call_id = NEW.call_id AND x.row_kind = NEW.row_kind")),
        ("a settlement needs its call's reservation (spec 1.1)",
         "NEW.row_kind = 'settlement' AND NOT "
         + _exists("inferred_calls", "x.call_id = NEW.call_id AND x.row_kind = 'reservation'")),
    ]),
]

PRIVATE_TRIGGERS = tuple(
    [(f"trg_private_{t}_no_{op.lower()}", t,
      f"CREATE TRIGGER IF NOT EXISTS trg_private_{t}_no_{op.lower()} BEFORE {op} ON {t} "
      f"BEGIN {_abort(f'{t} {APPEND_ONLY}')}; END")
     for t in metadata.tables for op in ("UPDATE", "DELETE")]
    + _INSERT_GUARDS)

for _name, _table, _sql in PRIVATE_TRIGGERS:
    event.listen(metadata.tables[_table], "after_create", DDL(_sql).execute_if(dialect="sqlite"))


def tables_for(store_type: str) -> list:
    """The Table objects a store of this type holds, in TABLES_BY_TYPE's order. KeyError on an unknown type."""
    return [metadata.tables[name] for name in TABLES_BY_TYPE[store_type]]


def triggers_for(store_type: str) -> list:
    """The (name, table, sql) triggers of this type's tables, in PRIVATE_TRIGGERS' order."""
    names = set(TABLES_BY_TYPE[store_type])
    return [trg for trg in PRIVATE_TRIGGERS if trg[1] in names]


def create_tables(bind, store_type: str) -> None:
    """The DDL only, for one store type: its tables (CREATE TABLE where absent) and every one of its triggers
    (CREATE TRIGGER IF NOT EXISTS, so a store whose tables already exist gets them too). Idempotent. Writes no row:
    the private_store and private_migrations rows, the locks and the paths are src/private/store.py's and the migrate
    file's."""
    if isinstance(bind, Engine):
        with bind.begin() as conn:
            create_tables(conn, store_type)
        return
    metadata.create_all(bind, tables=tables_for(store_type), checkfirst=True)
    for _n, _t, sql in triggers_for(store_type):
        bind.exec_driver_sql(sql)
