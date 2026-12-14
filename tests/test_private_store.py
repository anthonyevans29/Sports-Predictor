"""THE PRIVATE STORE'S SCHEMA (inferred-layer PR 1; addendum 634 items 2(a), 2(l), 5; docs/specs/inferred-layer.md
sections 1.1, 1.2, 1.4; #1114 items 4 and 12). Synthetic only: every store here is a throwaway SQLite file under
tmp_path, written through a raw sqlite3 connection (the way a hand or a stray script would reach it),
never sports.db and never data/.

Then src/private/store.py (plan section 5 items 7-10; critique F4, F5, F6, F7, F14): the name rule, SP_PRIVATE_DIR's
and PRIVATE_BACKUP_DIR's refusals (component-wise containment, overlaps, owner and mode), the payload rule, the backup
names, the locks and their marker, the atomic init, store_type() and migrated().

Pins: each type's file holds only its own tables; append-only on every table (no UPDATE, no DELETE, and no INSERT OR
REPLACE rewrite of a stored id or unique key: critique F1); the insert guards (tier, kind, status word, settlement); the
element and confidence rules; the kinds copy equal to AVAILABILITY_KINDS; init_db() makes no private table."""
import ast
import re
import sqlite3
from pathlib import Path

import pytest
from sqlalchemy import create_engine

from src.db import schema as sports_schema
from src.private import schema as ps

ROOT = Path(__file__).resolve().parent.parent
NOW = "2026-12-03T13:26:00Z"

# One valid row per table (and per row kind), the columns named
ROWS = {
    "private_store": {"id": 1, "source": "example_news", "store_type": "inferred", "created_at": NOW},
    "private_migrations": {"file": "migrate_private_0001.py", "applied_at": NOW, "how": "init"},
    "api_observations": {"tier": "api", "payload_path": "payloads/2026-12-03/a.json", "payload_sha256": "p" * 64,
                         "fetched_at": NOW, "http_status": 200},
    "api_assertions": {"observation_id": 1, "tier": "api", "kind": "injury_status", "provider_ids": '{"player": 1}',
                       "external_ids": None, "source_stamp": None, "attrs": '{"status": "Out"}'},
    "inferred_observations": {"tier": "inferred", "text": "He starts tonight.", "text_sha256": "t" * 64,
                              "page_url": "https://example.test/a", "page_sha256": "g" * 64,
                              "payload_path": "payloads/2026-12-03/a.html", "trim_version": "trim-1",
                              "fetched_at": NOW, "shown_published_at": None, "shown_time_rule": None},
    "inferred_call_inputs:observation": {"tier": "inferred", "call_id": "c1", "row_kind": "observation",
                                         "position": 1, "observation_id": 1, "observation_sha256": "t" * 64},
    "inferred_call_inputs:facts": {"tier": "inferred", "call_id": "c1", "row_kind": "facts",
                                   "home_provider_id": "10", "away_provider_id": "20", "start_time": NOW,
                                   "max_tokens": 512, "request_body_sha256": "r" * 64, "builder_version": "b1"},
    "inferred_assertions": {"tier": "inferred", "call_id": "c1", "kind": "inferred_starter", "status_word": "likely",
                            "element": "nhl_starting_goalie", "side": "home", "provider_ids": '{"player": 8}',
                            "external_ids": None, "claim": '{"player": "A"}',
                            "evidence": '[{"observation_id": 1}]', "fetched_at": NOW, "provider": "p",
                            "model": "m", "prompt_file": "prompts/g.md", "prompt_sha256": "s" * 64,
                            "lineage": "L1", "confidence": 0.7},
    "inferred_calls:reservation": {"call_id": "c1", "row_kind": "reservation", "element": "nhl_starting_goalie",
                                   "games": '[{"game": 1, "sides": ["home"]}]', "domain": "example_news",
                                   "provider": "p", "model": "m", "prompt_sha256": "s" * 64, "started_at": NOW,
                                   "bound_tokens": 4000},
    "inferred_calls:settlement": {"call_id": "c1", "row_kind": "settlement", "ended_at": NOW, "input_tokens": 900,
                                  "output_tokens": 120, "outcome": "answered"},
}
STORE_ROW = {"api": {**ROWS["private_store"], "source": "example_api", "store_type": "api"},
             "inferred": ROWS["private_store"],
             "ledger": {**ROWS["private_store"], "source": "inferred_calls", "store_type": "ledger"}}
# The rows each table's row needs first (observations before what cites them, a reservation before its settlement)
PREREQS = {
    "api_assertions": ["api_observations"],
    "inferred_call_inputs:observation": ["inferred_observations"],
    "inferred_calls:settlement": ["inferred_calls:reservation"],
}
TYPE_OF = {t: st for st, names in ps.TABLES_BY_TYPE.items() for t in names if t not in ps.COMMON_TABLES}


def _table(key):
    return key.split(":")[0]


def _open(path):
    c = sqlite3.connect(str(path), isolation_level=None)
    return c


@pytest.fixture
def store(tmp_path):
    """make(store_type) -> a raw sqlite3 connection to a fresh store of that type (tables and triggers, no rows)."""
    def make(store_type):
        path = tmp_path / f"{store_type}.db"
        engine = create_engine(f"sqlite:///{path}")
        ps.create_tables(engine, store_type)
        engine.dispose()
        return _open(path)
    return make


def ins(conn, key, verb="INSERT", **over):
    row = {**ROWS[key], **over}
    cols = ", ".join(row)
    marks = ", ".join(f":{k}" for k in row)
    return conn.execute(f"{verb} INTO {_table(key)} ({cols}) VALUES ({marks})", row)


def _seed(conn, key):
    """Insert the key's prerequisite rows, then the key's own row."""
    for pre in PREREQS.get(key, []):
        ins(conn, pre)
    ins(conn, key)


def _rows(conn, table):
    return conn.execute(f"SELECT * FROM {table} ORDER BY 1").fetchall()


def _objects(conn, kind):
    return sorted(r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type = ?", (kind,)))


def _type_for_key(key):
    return TYPE_OF.get(_table(key), "inferred")


# ---------------------------------------------------------------------------
# 1. Each type's store holds only its own tables (634 2(a); #1114 item 12)
# ---------------------------------------------------------------------------

@pytest.mark.parametrize("store_type", ps.STORE_TYPES)
def test_each_type_holds_only_its_own_tables_and_triggers(store, store_type):
    conn = store(store_type)
    assert _objects(conn, "table") == sorted(ps.TABLES_BY_TYPE[store_type])
    assert _objects(conn, "trigger") == sorted(name for name, _t, _s in ps.triggers_for(store_type))
    # every table of the type: a no-update, a no-delete and an insert guard
    for t in ps.TABLES_BY_TYPE[store_type]:
        for suffix in ("no_update", "no_delete", "insert_guard"):
            assert f"trg_private_{t}_{suffix}" in _objects(conn, "trigger")


def test_the_three_types_hold_disjoint_tables_beside_the_common_two():
    own = {st: set(names) - set(ps.COMMON_TABLES) for st, names in ps.TABLES_BY_TYPE.items()}
    assert set(ps.TABLES_BY_TYPE) == set(ps.STORE_TYPES) == {"api", "inferred", "ledger"}
    assert own["api"] == {"api_observations", "api_assertions"}
    assert own["inferred"] == {"inferred_observations", "inferred_call_inputs", "inferred_assertions"}
    assert own["ledger"] == {"inferred_calls"}
    assert not (own["api"] & own["inferred"]) and not (own["api"] & own["ledger"])
    assert not (own["inferred"] & own["ledger"])
    # every table of the MetaData belongs to some type, and every trigger is a trg_private_*
    assert set(ps.metadata.tables) == set().union(*ps.TABLES_BY_TYPE.values())
    assert all(name.startswith("trg_private_") for name, _t, _s in ps.PRIVATE_TRIGGERS)


def test_create_tables_is_idempotent_and_lays_missing_triggers_on_existing_tables(tmp_path):
    """The migrate file's case: a store whose tables exist gets its triggers (CREATE TRIGGER IF NOT EXISTS)."""
    path = tmp_path / "s.db"
    engine = create_engine(f"sqlite:///{path}")
    ps.create_tables(engine, "inferred")
    conn = _open(path)
    ins(conn, "inferred_observations")
    for name, _t, _s in ps.triggers_for("inferred"):
        conn.execute(f"DROP TRIGGER {name}")          # a tmp file only
    assert _objects(conn, "trigger") == []
    ps.create_tables(engine, "inferred")
    ps.create_tables(engine, "inferred")
    assert _objects(conn, "trigger") == sorted(n for n, _t, _s in ps.triggers_for("inferred"))
    assert len(_rows(conn, "inferred_observations")) == 1
    engine.dispose()


def test_an_unknown_store_type_has_no_tables():
    with pytest.raises(KeyError):
        ps.tables_for("sports")


# ---------------------------------------------------------------------------
# 2. Append-only: UPDATE and DELETE abort on every table
# ---------------------------------------------------------------------------

ALL_KEYS = ["private_store", "private_migrations", "api_observations", "api_assertions", "inferred_observations",
            "inferred_call_inputs:observation", "inferred_call_inputs:facts", "inferred_assertions",
            "inferred_calls:reservation", "inferred_calls:settlement"]


def test_every_table_is_covered_by_these_tests():
    assert {_table(k) for k in ALL_KEYS} == set(ps.metadata.tables)


@pytest.mark.parametrize("key", ALL_KEYS)
def test_update_and_delete_abort_on_every_table(store, key):
    table = _table(key)
    conn = store(TYPE_OF.get(table, "inferred"))
    _seed(conn, key)
    before = _rows(conn, table)
    col = "rowid"
    with pytest.raises(sqlite3.IntegrityError, match=f"{table} is append-only"):
        conn.execute(f"UPDATE {table} SET {col} = {col}")
    with pytest.raises(sqlite3.IntegrityError, match=f"{table} is append-only"):
        conn.execute(f"DELETE FROM {table}")
    assert _rows(conn, table) == before


# ---------------------------------------------------------------------------
# INSERT OR REPLACE cannot rewrite a stored row (critique F1): a REPLACE conflict deletes the old row without firing a
# delete trigger, so each insert guard refuses an id or unique key already stored; the original row stands.
# ---------------------------------------------------------------------------

def _replace_by_id(key):
    """The same table's row again, with the stored row's id (or key) and changed content."""
    changed = {
        "private_store": {"created_at": "2027-01-01T00:00:00Z"},
        "private_migrations": {"applied_at": "2027-01-01T00:00:00Z", "how": "migrate"},
        "api_observations": {"payload_sha256": "x" * 64},
        "api_assertions": {"attrs": '{"status": "Active"}'},
        "inferred_observations": {"text": "He sits tonight."},
        "inferred_call_inputs:observation": {"call_id": "c9"},
        "inferred_call_inputs:facts": {"call_id": "c9"},
        "inferred_assertions": {"confidence": 0.1},
        "inferred_calls:reservation": {"call_id": "c9"},
        "inferred_calls:settlement": {"outcome": "refused", "call_id": "c1"},
    }[key]
    return changed


@pytest.mark.parametrize("key", ALL_KEYS)
def test_insert_or_replace_on_a_stored_id_aborts_and_the_original_stands(store, key):
    table = _table(key)
    conn = store(TYPE_OF.get(table, "inferred"))
    _seed(conn, key)
    before = _rows(conn, table)
    over = dict(_replace_by_id(key))
    if table not in ("private_store", "private_migrations"):
        over["id"] = conn.execute(f"SELECT MAX(id) FROM {table}").fetchone()[0]
    with pytest.raises(sqlite3.IntegrityError, match="append-only"):
        ins(conn, key, verb="INSERT OR REPLACE", **over)
    assert _rows(conn, table) == before


@pytest.mark.parametrize("key, over", [
    # a fresh id, the same unique key
    ("private_store", {}),
    ("private_migrations", {}),
    ("inferred_call_inputs:observation", {"id": 99}),         # UNIQUE(call_id, position)
    ("inferred_call_inputs:facts", {"id": 99}),               # one facts row per call (the partial unique index)
    ("inferred_calls:reservation", {"id": 99}),               # UNIQUE(call_id, row_kind)
    ("inferred_calls:settlement", {"id": 99}),
])
def test_insert_or_replace_on_a_stored_unique_key_aborts_and_the_original_stands(store, key, over):
    table = _table(key)
    conn = store(TYPE_OF.get(table, "inferred"))
    _seed(conn, key)
    before = _rows(conn, table)
    for verb in ("INSERT OR REPLACE", "REPLACE", "INSERT"):
        with pytest.raises(sqlite3.IntegrityError):
            ins(conn, key, verb=verb, **over)
    assert _rows(conn, table) == before


def test_the_private_store_row_is_written_once_whatever_its_id(store):
    conn = store("inferred")
    ins(conn, "private_store")
    with pytest.raises(sqlite3.IntegrityError, match="identity is written once"):
        ins(conn, "private_store", verb="INSERT OR REPLACE", store_type="ledger", source="inferred_calls")
    assert _rows(conn, "private_store") == [(1, "example_news", "inferred", NOW)]


# ---------------------------------------------------------------------------
# 3. The insert guards and the CHECKs
# ---------------------------------------------------------------------------

@pytest.mark.parametrize("key, tier", [
    ("api_observations", "inferred"),
    ("api_assertions", "inferred"),
    ("inferred_observations", "api"),
    ("inferred_call_inputs:facts", "api"),
    ("inferred_assertions", "api"),
    ("inferred_assertions", "INFERRED"),
])
def test_a_wrong_tier_is_refused(store, key, tier):
    conn = store(_type_for_key(key))
    for pre in PREREQS.get(key, []):
        ins(conn, pre)
    with pytest.raises(sqlite3.IntegrityError, match="tier is not"):
        ins(conn, key, tier=tier)
    assert _rows(conn, _table(key)) == []


@pytest.mark.parametrize("kind", ps.API_KINDS + ("unknown_kind", "INFERRED_STARTER"))
def test_an_api_or_unknown_kind_on_an_inferred_claim_is_refused(store, kind):
    conn = store("inferred")
    with pytest.raises(sqlite3.IntegrityError, match="kind is not an inferred kind"):
        ins(conn, "inferred_assertions", kind=kind)


@pytest.mark.parametrize("kind", ps.INFERRED_KINDS + ("unknown_kind",))
def test_an_inferred_or_unknown_kind_on_an_api_fact_is_refused(store, kind):
    """context_note is inferred-only (critique F17): the api kinds are the record's copy, exactly."""
    conn = store("api")
    ins(conn, "api_observations")
    with pytest.raises(sqlite3.IntegrityError, match="kind is not an api kind"):
        ins(conn, "api_assertions", kind=kind)


@pytest.mark.parametrize("kind", ps.API_KINDS)
def test_every_api_kind_is_accepted_on_an_api_fact(store, kind):
    conn = store("api")
    ins(conn, "api_observations")
    ins(conn, "api_assertions", kind=kind)


def test_an_api_fact_needs_its_observation(store):
    conn = store("api")
    with pytest.raises(sqlite3.IntegrityError, match="no such observation"):
        ins(conn, "api_assertions")


@pytest.mark.parametrize("word", ["unknown", "Likely", "", "confirmed"])
def test_an_unknown_status_word_is_refused(store, word):
    conn = store("inferred")
    with pytest.raises(sqlite3.IntegrityError, match="status_word is not in the vocabulary"):
        ins(conn, "inferred_assertions", status_word=word)


@pytest.mark.parametrize("word", ps.STATUS_WORDS)
def test_every_status_word_is_accepted(store, word):
    conn = store("inferred")
    ins(conn, "inferred_assertions", status_word=word)


def test_the_element_is_required_except_on_a_context_note(store):
    conn = store("inferred")
    with pytest.raises(sqlite3.IntegrityError, match="ck_inferred_assertions_element"):
        ins(conn, "inferred_assertions", element=None)
    ins(conn, "inferred_assertions", kind="context_note", element=None)
    ins(conn, "inferred_assertions", kind="context_note", element="nhl_starting_goalie")
    assert len(_rows(conn, "inferred_assertions")) == 2


@pytest.mark.parametrize("value, ok", [(None, False), (-0.01, False), (1.01, False), ("high", False),
                                       (0, True), (0.0, True), (0.5, True), (1, True), (1.0, True)])
def test_the_confidence_is_required_and_between_0_and_1(store, value, ok):
    conn = store("inferred")
    if ok:
        ins(conn, "inferred_assertions", confidence=value)
        assert len(_rows(conn, "inferred_assertions")) == 1
    else:
        with pytest.raises(sqlite3.IntegrityError):
            ins(conn, "inferred_assertions", confidence=value)


def test_a_settlement_needs_its_reservation(store):
    conn = store("ledger")
    with pytest.raises(sqlite3.IntegrityError, match="a settlement needs its call's reservation"):
        ins(conn, "inferred_calls:settlement")
    ins(conn, "inferred_calls:reservation", call_id="other")
    with pytest.raises(sqlite3.IntegrityError, match="a settlement needs its call's reservation"):
        ins(conn, "inferred_calls:settlement")
    ins(conn, "inferred_calls:reservation")
    ins(conn, "inferred_calls:settlement")
    assert len(_rows(conn, "inferred_calls")) == 3


@pytest.mark.parametrize("over, ok", [
    ({"outcome": "failed", "input_tokens": None, "output_tokens": None}, True),   # no usage block: keeps its bound
    ({"outcome": "failed"}, True),
    ({"outcome": "no_evidence"}, True),
    ({"outcome": "refused"}, True),
    ({"outcome": "answered", "input_tokens": None, "output_tokens": None}, False),
    ({"input_tokens": None}, False),                       # the two counts are both set or both NULL
    ({"outcome": "timeout"}, False),
    ({"outcome": None}, False),
    ({"ended_at": None}, False),
    ({"input_tokens": -1}, False),
    ({"bound_tokens": 10}, False),                         # a reservation column on a settlement
])
def test_the_settlement_row_shape(store, over, ok):
    conn = store("ledger")
    ins(conn, "inferred_calls:reservation")
    if ok:
        ins(conn, "inferred_calls:settlement", **over)
    else:
        with pytest.raises(sqlite3.IntegrityError):
            ins(conn, "inferred_calls:settlement", **over)


@pytest.mark.parametrize("over", [{"element": None}, {"games": None}, {"domain": None}, {"provider": None},
                                  {"model": None}, {"prompt_sha256": None}, {"started_at": None},
                                  {"bound_tokens": None}, {"bound_tokens": 0}, {"outcome": "answered"},
                                  {"input_tokens": 1, "output_tokens": 1}, {"row_kind": "other"}])
def test_the_reservation_row_shape(store, over):
    conn = store("ledger")
    with pytest.raises(sqlite3.IntegrityError):
        ins(conn, "inferred_calls:reservation", **over)


@pytest.mark.parametrize("key, over", [
    ("inferred_call_inputs:observation", {"position": None}),
    ("inferred_call_inputs:observation", {"observation_sha256": None}),
    ("inferred_call_inputs:observation", {"max_tokens": 10}),
    ("inferred_call_inputs:facts", {"request_body_sha256": None}),          # 634 2(m)
    ("inferred_call_inputs:facts", {"builder_version": None}),              # 634 2(m)
    ("inferred_call_inputs:facts", {"position": 1}),
    ("inferred_call_inputs:facts", {"row_kind": "answer"}),
])
def test_the_call_input_row_shape(store, key, over):
    conn = store("inferred")
    ins(conn, "inferred_observations")
    with pytest.raises(sqlite3.IntegrityError):
        ins(conn, key, **over)


def test_a_manifest_row_names_a_stored_observation_by_its_own_hash(store):
    conn = store("inferred")
    with pytest.raises(sqlite3.IntegrityError, match="no such observation"):
        ins(conn, "inferred_call_inputs:observation")
    ins(conn, "inferred_observations")
    with pytest.raises(sqlite3.IntegrityError, match="not that observation's text_sha256"):
        ins(conn, "inferred_call_inputs:observation", observation_sha256="z" * 64)
    ins(conn, "inferred_call_inputs:observation")
    ins(conn, "inferred_call_inputs:observation", position=2)               # the same page handed twice, in order
    ins(conn, "inferred_call_inputs:facts")
    assert len(_rows(conn, "inferred_call_inputs")) == 3


def test_the_shown_publication_time_columns_are_nullable_1114_item_4(store):
    conn = store("inferred")
    ins(conn, "inferred_observations")                                      # not shown: NULL, never guessed
    ins(conn, "inferred_observations", shown_published_at="2026-12-03T11:00:00Z", shown_time_rule="time-tag-1")
    cols = {r[1]: r for r in conn.execute("PRAGMA table_info(inferred_observations)")}
    assert cols["shown_published_at"][2:4] == ("TEXT", 0) and cols["shown_time_rule"][2:4] == ("TEXT", 0)


@pytest.mark.parametrize("over", [
    {"source": "sports"},                                        # reserved (spec section 1)
    {"source": "inferred_calls"},                                # the ledger's name with type inferred
    {"store_type": "ledger"},                                    # type ledger with another name
    {"store_type": "sports"},
    {"store_type": "API"},
    {"id": 2},
])
def test_the_store_identity_row_checks(store, over):
    conn = store("inferred")
    with pytest.raises(sqlite3.IntegrityError):
        ins(conn, "private_store", **over)
    assert _rows(conn, "private_store") == []


@pytest.mark.parametrize("store_type", ps.STORE_TYPES)
def test_each_type_accepts_its_identity_row(store, store_type):
    conn = store(store_type)
    row = STORE_ROW[store_type]
    conn.execute("INSERT INTO private_store (id, source, store_type, created_at) VALUES (?, ?, ?, ?)",
                 (row["id"], row["source"], row["store_type"], row["created_at"]))
    assert _rows(conn, "private_store")[0][2] == store_type


def test_a_migration_row_says_how(store):
    conn = store("ledger")
    with pytest.raises(sqlite3.IntegrityError):
        ins(conn, "private_migrations", how="by_hand")
    ins(conn, "private_migrations", how="migrate")


# ---------------------------------------------------------------------------
# 4. The vocabularies: the kinds copy equals AVAILABILITY_KINDS literally, and AVAILABILITY_KINDS is unchanged
# ---------------------------------------------------------------------------

AVAILABILITY_KINDS_AT_BASE = ("depth_rank", "projected_starter", "confirmed_starter", "eventual_starter", "inactive",
                              "injury_status", "plays_for")


def test_the_kinds_copy_equals_availability_kinds_and_that_tuple_is_unchanged():
    assert sports_schema.AVAILABILITY_KINDS == AVAILABILITY_KINDS_AT_BASE
    assert ps.PRIVATE_RECORD_KINDS == sports_schema.AVAILABILITY_KINDS
    assert ps.API_KINDS == ps.PRIVATE_RECORD_KINDS                # critique F17: the literal copy, nothing added
    assert ps.INFERRED_KINDS == ("inferred_starter", "context_note")
    assert not set(ps.API_KINDS) & set(ps.INFERRED_KINDS)        # spec 3.4: never an api kind on an inferred claim
    assert ps.STATUS_WORDS == ("projected", "likely", "stated")
    assert ps.STORE_TYPES == ("api", "inferred", "ledger")
    assert ps.ELEMENTLESS_KINDS == ("context_note",)
    assert ps.CALL_OUTCOMES == ("answered", "no_evidence", "refused", "failed")


def _module_tree():
    return ast.parse((ROOT / "src" / "private" / "schema.py").read_text(encoding="utf-8"))


def test_the_kinds_are_a_literal_copy_and_the_schema_imports_only_sqlalchemy():
    """A copy, not an import (spec 1.2); and nothing from src.db.database or config, so loading the private schema
    opens no app engine (plan section 2)."""
    tree = _module_tree()
    assigned = {t.id: node.value for node in tree.body if isinstance(node, ast.Assign) for t in node.targets
                if isinstance(t, ast.Name)}
    assert isinstance(assigned["PRIVATE_RECORD_KINDS"], ast.Tuple)
    assert all(isinstance(e, ast.Constant) for e in assigned["PRIVATE_RECORD_KINDS"].elts)
    modules = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            modules |= {a.name for a in node.names}
        elif isinstance(node, ast.ImportFrom):
            modules.add(node.module)
    assert all(m == "__future__" or m.split(".")[0] == "sqlalchemy" for m in modules), modules


def test_the_trigger_sql_has_no_percent_or_question_mark():
    """DDL() formats with %, and the driver's paramstyle reads ? marks: neither may appear in a trigger's text."""
    for _n, _t, sql in ps.PRIVATE_TRIGGERS:
        assert "%" not in sql and "?" not in sql


# ---------------------------------------------------------------------------
# 5. init_db() creates no private table in sports.db; 6. the __tablename__ pin holds
# ---------------------------------------------------------------------------

def test_init_db_creates_no_private_table_or_trigger():
    from src.db import database
    database.init_db()
    assert ps.metadata is not sports_schema.Base.metadata
    assert not set(ps.metadata.tables) & set(sports_schema.Base.metadata.tables)
    with database.get_engine().connect() as c:
        names = {r[0] for r in c.exec_driver_sql("SELECT name FROM sqlite_master")}
    assert not names & set(ps.metadata.tables)
    assert not [n for n in names if n.startswith("trg_private_")]


def test_the_private_schema_assigns_no_tablename():
    """Spec 1.4: Core Table objects, no __tablename__; tests/test_schema_ddl_check.py's pin (only src/db/schema.py
    assigns one) holds unchanged."""
    assign = re.compile(r"^\s*__tablename__\s*=", re.M)                   # the pin's own pattern
    for path in (ROOT / "src" / "private").rglob("*.py"):
        assert not assign.search(path.read_text(encoding="utf-8")), path


# ===========================================================================
# src/private/store.py: names, folders, locks, init, readiness, payload rule (plan section 5 items 7-10; critique
# F4, F5, F6, F7, F14). Synthetic only: SP_PRIVATE_DIR and PRIVATE_BACKUP_DIR are tmp folders; no host.env and no
# checkout .env is read; nothing under data/ is created.
# ===========================================================================

import os  # noqa: E402
import subprocess  # noqa: E402
import sys  # noqa: E402
import time  # noqa: E402
from datetime import datetime, timezone  # noqa: E402

from sqlalchemy.orm import sessionmaker  # noqa: E402

from src.private import store as st  # noqa: E402

C = st._hosting("sp_common")
WHEN = datetime(2026, 12, 3, 13, 26, 5, tzinfo=timezone.utc)


def _folder(p, mode=0o700):
    p.mkdir(parents=True, exist_ok=True)
    os.chmod(p, mode)
    return p


@pytest.fixture
def priv(tmp_path, monkeypatch):
    """A private folder and a private backups folder (0700) under tmp_path; SP_PRIVATE_DIR set in the environment;
    no host.env, no .env; the sports backups in tmp; no inherited lock marker. Returns the private folder."""
    monkeypatch.setattr(C, "HOST_ENV", tmp_path / "no-host.env")
    monkeypatch.setattr(C, "_DOTENV_CACHE", {})
    monkeypatch.setenv("SP_BACKUP_DIR", str(tmp_path / "backups"))
    monkeypatch.delenv(st.HELD_ENV, raising=False)
    root = _folder(tmp_path / "private")
    monkeypatch.setenv("SP_PRIVATE_DIR", str(root))
    monkeypatch.setattr(st, "PRIVATE_BACKUP_DIR", str(_folder(tmp_path / "private-backups")))
    return root


@pytest.fixture
def repo_with_migrate(tmp_path):
    r = tmp_path / "fake-repo"
    r.mkdir()
    (r / "migrate_private_0001.py").write_text("# synthetic\n")
    (r / "migrate_availability_record.py").write_text("# not a private migrate file\n")
    (r / "migrate_private_0002.txt").write_text("# not a .py\n")
    return r


# --- 7. Names (#1114 item 5) ------------------------------------------------

@pytest.mark.parametrize("name", ["sports", "a.b", "a/b", "../x", "-x", "Upper", "", "a" * 65, ".locks",
                                  ".init-x-1", "a b", "x\n", None, 5])
def test_a_bad_or_reserved_source_name_is_refused(name):
    with pytest.raises(st.Refused):
        st.check_source(name)


@pytest.mark.parametrize("name", ["a", "nhl-news_1", "a" * 64, "inferred_calls", "0x"])
def test_a_good_source_name_passes(name):
    assert st.check_source(name) == name


@pytest.mark.parametrize("name, store_type, ok", [
    ("inferred_calls", "ledger", True), ("inferred_calls", "inferred", False), ("inferred_calls", "api", False),
    ("other_news", "ledger", False), ("other_news", "inferred", True), ("other_news", "bogus", False)])
def test_the_ledger_name_and_the_ledger_type_go_only_together(name, store_type, ok):
    if ok:
        assert st.check_source(name, store_type) == name
    else:
        with pytest.raises(st.Refused):
            st.check_source(name, store_type)


def test_a_symlinked_source_folder_is_refused(priv, tmp_path):
    elsewhere = _folder(tmp_path / "elsewhere")
    (elsewhere / "store.db").write_text("x")
    (priv / "evil").symlink_to(elsewhere, target_is_directory=True)
    for f in (st.source_dir, st.require_store, st.store_path):
        with pytest.raises(st.Refused, match="symlink"):
            f("evil")


def test_require_store_refuses_a_missing_folder_or_store_and_creates_nothing(priv):
    with pytest.raises(st.Refused, match="does not exist"):
        st.require_store("absent")
    assert not (priv / "absent").exists()
    _folder(priv / "half")
    with pytest.raises(st.Refused, match="not a store file"):
        st.require_store("half")
    assert not (priv / "half" / "store.db").exists()


# --- 7. SP_PRIVATE_DIR's refusals -------------------------------------------

@pytest.mark.parametrize("value", [None, "", "   "])
def test_sp_private_dir_unset_or_empty_is_not_configured(priv, monkeypatch, value):
    if value is None:
        monkeypatch.delenv("SP_PRIVATE_DIR")
    else:
        monkeypatch.setenv("SP_PRIVATE_DIR", value)
    assert st.setting_value() is None
    with pytest.raises(st.NotConfigured, match="unset"):
        st.private_dir()


def test_sp_private_dir_is_read_from_host_env_when_the_environment_has_none(priv, monkeypatch, tmp_path):
    monkeypatch.delenv("SP_PRIVATE_DIR")
    env = tmp_path / "host.env"
    env.write_text(f"SP_PRIVATE_DIR={priv}\n")
    monkeypatch.setattr(C, "HOST_ENV", env)
    assert st.private_dir() == priv.resolve()


def test_a_relative_sp_private_dir_is_refused(priv, monkeypatch):
    monkeypatch.setenv("SP_PRIVATE_DIR", "private")
    with pytest.raises(st.Refused, match="not an absolute path"):
        st.private_dir()


def test_an_absent_sp_private_dir_is_refused_and_not_created(priv, monkeypatch, tmp_path):
    monkeypatch.setenv("SP_PRIVATE_DIR", str(tmp_path / "not-made"))
    with pytest.raises(st.Refused, match="does not exist"):
        st.private_dir()
    assert not (tmp_path / "not-made").exists()


def test_the_ruled_folder_and_a_present_one_pass(priv):
    assert st.private_dir() == priv.resolve()
    assert st.private_backup_dir() == (priv.parent / "private-backups").resolve()


@pytest.mark.parametrize("where", [
    "equals the private backups", "inside the private backups", "contains the private backups",
    "inside SP_BACKUP_DIR", "equals SP_BACKUP_DIR", "contains SP_BACKUP_DIR",
    "inside REMOTE_DIR", "inside the checkout", "inside the fake checkout's data", "inside the fake checkout's exports",
    "contains the fake checkout", "inside the live DB's folder"])
def test_sp_private_dir_overlapping_a_kept_folder_is_refused(priv, monkeypatch, tmp_path, where):
    """Critique F5: equal, inside or containing, each refused before anything is created. The fake checkout stands in
    for sp_common.REPO, so no test path is ever under the real data/."""
    fake = tmp_path / "repo"
    monkeypatch.setattr(C, "REPO", fake)
    pb = Path(st.PRIVATE_BACKUP_DIR)
    live = tmp_path / "live"
    monkeypatch.setenv("DATABASE_URL", f"sqlite:///{live / 'sports.db'}")
    value = {
        "equals the private backups": pb,
        "inside the private backups": pb / "x",
        "contains the private backups": tmp_path,
        "inside SP_BACKUP_DIR": tmp_path / "backups" / "private",
        "equals SP_BACKUP_DIR": tmp_path / "backups",
        "contains SP_BACKUP_DIR": None,
        "inside REMOTE_DIR": Path("/var/backups/sports-predictor/private"),
        "inside the checkout": st.REPO / "private-not-made",
        "inside the fake checkout's data": fake / "data" / "private",
        "inside the fake checkout's exports": fake / "exports" / "private",
        "contains the fake checkout": tmp_path / "outer",
        "inside the live DB's folder": live / "private",
    }[where]
    if where == "contains SP_BACKUP_DIR":
        monkeypatch.setenv("SP_BACKUP_DIR", str(tmp_path / "wide" / "backups"))
        value = tmp_path / "wide"
    if where == "contains the fake checkout":
        monkeypatch.setattr(C, "REPO", tmp_path / "outer" / "repo")
    monkeypatch.setenv("SP_PRIVATE_DIR", str(value))
    before = sorted(p.name for p in tmp_path.iterdir())
    with pytest.raises(st.Refused, match=r"\b(is|is inside|contains)\b"):
        st.private_dir(must_exist=False)
    assert sorted(p.name for p in tmp_path.iterdir()) == before
    assert not (st.REPO / "private-not-made").exists()


def test_containment_is_by_component_never_by_string_prefix():
    """Critique F4: the ruled backups folder is the SIBLING of the sports backups, though its name starts with theirs."""
    assert "/var/backups/sports-predictor-private".startswith("/var/backups/sports-predictor")
    assert not st.inside("/var/backups/sports-predictor-private", "/var/backups/sports-predictor")
    assert st.inside("/var/backups/sports-predictor/private", "/var/backups/sports-predictor")
    assert st.inside("/var/backups/sports-predictor", "/var/backups/sports-predictor")
    assert st.inside("/var/backups/sports-predictor/a/../b", "/var/backups/sports-predictor")
    assert not st.inside("/var/backups/sports-predictor/../x", "/var/backups/sports-predictor")


def test_the_ruled_backups_folder_is_accepted_and_a_real_child_of_the_sports_backups_refused(priv, monkeypatch):
    """F4 through private_backup_dir: the ruled sibling passes the overlap check; a child of REMOTE_DIR does not."""
    monkeypatch.setattr(st, "PRIVATE_BACKUP_DIR", "/var/backups/sports-predictor-private")
    # realpath both sides: on the macOS laptop /var is a link to /private/var (review nit)
    assert st.private_backup_dir(must_exist=False) == Path(os.path.realpath("/var/backups/sports-predictor-private"))
    monkeypatch.setattr(st, "PRIVATE_BACKUP_DIR", "/var/backups/sports-predictor/private")
    with pytest.raises(st.Refused, match="REMOTE_DIR"):
        st.private_backup_dir(must_exist=False)


def test_a_sibling_of_the_sports_backups_is_accepted_as_sp_private_dir(priv, monkeypatch, tmp_path):
    """F4 on a real folder: SP_BACKUP_DIR=<tmp>/backups and SP_PRIVATE_DIR=<tmp>/backups-private are siblings."""
    sib = _folder(tmp_path / "backups-private")
    monkeypatch.setenv("SP_PRIVATE_DIR", str(sib))
    assert st.private_dir() == sib.resolve()


def test_the_private_backups_folder_overlapping_a_kept_folder_is_refused(priv, monkeypatch, tmp_path):
    monkeypatch.setattr(st, "PRIVATE_BACKUP_DIR", str(tmp_path / "backups" / "private"))
    with pytest.raises(st.Refused, match="SP_BACKUP_DIR"):
        st.private_backup_dir(must_exist=False)
    monkeypatch.setattr(st, "PRIVATE_BACKUP_DIR", "relative/path")
    with pytest.raises(st.Refused, match="not an absolute path"):
        st.private_backup_dir(must_exist=False)


def test_the_backups_folder_constant_is_read_at_call_time(priv, monkeypatch, tmp_path):
    other = _folder(tmp_path / "other-private-backups")
    monkeypatch.setattr(st, "PRIVATE_BACKUP_DIR", str(other))
    assert st.private_backup_dir() == other.resolve()
    assert st.backup_source_dir("x") == other.resolve() / "x"


@pytest.mark.parametrize("which", ["private", "backups"])
def test_a_folder_not_0700_is_refused_and_check_owner_false_passes_it(priv, which):
    """Critique F14: mode 0755 is refused (never chmod-ed here); the test-only parameter skips the check."""
    folder = priv if which == "private" else Path(st.PRIVATE_BACKUP_DIR)
    f = st.private_dir if which == "private" else st.private_backup_dir
    os.chmod(folder, 0o755)
    with pytest.raises(st.Refused, match="mode 0755"):
        f()
    assert stat_mode(folder) == 0o755                   # not changed by the refusal
    assert f(check_owner=False) == folder.resolve()


@pytest.mark.skipif(not hasattr(os, "geteuid") or os.geteuid() != 0, reason="chown to another uid needs root")
@pytest.mark.parametrize("which", ["private", "backups"])
def test_a_folder_owned_by_another_user_is_refused(priv, which):
    folder = priv if which == "private" else Path(st.PRIVATE_BACKUP_DIR)
    f = st.private_dir if which == "private" else st.private_backup_dir
    os.chown(folder, 54321, 54321)
    with pytest.raises(st.Refused, match="owned by uid 54321"):
        f()


def test_no_setting_turns_the_owner_check_off():
    """The skip is a parameter for tests, never an environment switch: the module reads one setting only."""
    src = (ROOT / "src" / "private" / "store.py").read_text(encoding="utf-8")
    assert re.findall(r"setting\((\w+)\)", src) == ["SETTING"]
    assert "os.environ.get(" not in src.replace("os.environ.get(HELD_ENV)", "")


def stat_mode(p):
    return os.stat(p).st_mode & 0o777


# --- 10. The payload rule (spec 1.2) ----------------------------------------

def test_payload_path_builds_the_rule_and_accepts_its_own_output():
    rel = st.payload_path("example_news", "2026-12-03", "page.html")
    assert rel == "example_news/payloads/2026-12-03/page.html"
    assert st.payload_path_refusal(rel, "example_news") is None
    assert st.payload_path("example_news", WHEN, "p.html") == "example_news/payloads/2026-12-03/p.html"


@pytest.mark.parametrize("rel", [
    "example_news/payloads/2026-12-03/../../../x", "example_news/payloads/../x/y", "/abs/payloads/2026-12-03/x",
    "other/payloads/2026-12-03/x", "example_news/receipts/2026-12-03/x", "example_news/payloads/2026-13-01/x",
    "example_news/payloads/20261203/x", "example_news/payloads/2026-12-03/a/b", "example_news/payloads/2026-12-03",
    "example_news\\payloads\\2026-12-03\\x", "example_news/payloads/2026-12-03/", "example_news//payloads/2026-12-03/x",
    "example_news/payloads/2026-12-03/.", ""])
def test_a_payload_path_that_escapes_or_breaks_the_rule_is_refused(rel):
    assert st.payload_path_refusal(rel, "example_news")


@pytest.mark.parametrize("name", ["../x", "a/b", "", ".", ".."])
def test_payload_path_refuses_a_bad_file_name(name):
    with pytest.raises(st.Refused):
        st.payload_path("example_news", "2026-12-03", name)


def test_payload_file_refuses_a_symlink_out_of_the_payloads_folder(priv, tmp_path):
    payloads = _folder(priv / "example_news" / "payloads")
    outside = _folder(tmp_path / "outside")
    (payloads / "2026-12-03").symlink_to(outside, target_is_directory=True)
    with pytest.raises(st.Refused, match="outside"):
        st.payload_file("example_news/payloads/2026-12-03/x.html", "example_news")
    _folder(payloads / "2026-12-04")
    assert st.payload_file("example_news/payloads/2026-12-04/x.html", "example_news") == \
        priv.resolve() / "example_news" / "payloads" / "2026-12-04" / "x.html"


def test_payload_file_refuses_a_symlinked_payloads_folder(priv, tmp_path):
    """Codex review on #1238: a <source>/payloads that is itself a link resolves both sides of the final check to the
    same outside folder, so the payloads folder is refused first (a link, or a folder outside the source)."""
    _folder(priv / "example_news")
    outside = _folder(tmp_path / "outside")
    _folder(outside / "2026-12-03")
    (priv / "example_news" / "payloads").symlink_to(outside, target_is_directory=True)
    with pytest.raises(st.Refused, match="payloads folder is a real folder"):
        st.payload_file("example_news/payloads/2026-12-03/x.html", "example_news")


# --- Backup names (#1114 item 13: one pattern for the backup, the prune and the destroy) -------------------------

def test_backup_name_and_its_same_day_repeat():
    assert st.backup_name("foo", WHEN) == "foo_2026-12-03.db"
    assert st.backup_name("foo", WHEN, repeat=True) == "foo_2026-12-03_132605.db"
    with pytest.raises(st.Refused):
        st.backup_name("sports", WHEN)


def test_backup_re_matches_only_its_own_sources_files():
    foo = st.backup_re("foo")
    assert foo.match("foo_2026-12-03.db").group(1) == "2026-12-03"
    assert foo.match("foo_2026-12-03_132605.db")
    for other in ("foo_bar_2026-12-03.db", "foo-bar_2026-12-03.db", "foo_2026-12-03.db.sha256",
                  "foo_2026-12-03.db.partial", "xfoo_2026-12-03.db", "foo_2026-12-03_1326.db", "sports_2026-12-03.db"):
        assert not foo.match(other), other
    assert st.backup_re("foo_bar").match("foo_bar_2026-12-03.db")
    assert not st.backup_re("a-b").match("aXb_2026-12-03.db")                     # the name is escaped


def test_no_private_backup_name_matches_the_pull_pattern():
    """Spec 2: the reserved name keeps every private file out of pull_backup's DAILY pattern."""
    daily = st._hosting("pull_backup").DAILY
    for src in ("example_news", "inferred_calls", "sports-x", "sportsx"):
        assert not daily.match(st.backup_name(src, WHEN))


# --- 8. The locks (spec 4; critique F7) -------------------------------------

def test_source_lock_makes_the_lock_folder_0700_outside_every_source(priv):
    assert not (priv / st.LOCKS).exists()
    with st.source_lock("example_news") as p:
        assert p == priv.resolve() / ".locks" / "example_news.lock"
        assert stat_mode(priv / ".locks") == 0o700
    assert not (priv / "example_news").exists()           # the lock never makes the source's folder


def test_source_lock_puts_an_existing_lock_folder_back_to_0700_and_refuses_a_symlinked_one(priv, tmp_path):
    _folder(priv / ".locks", 0o755)
    with st.source_lock("a"):
        pass
    assert stat_mode(priv / ".locks") == 0o700
    for p in (priv / ".locks").iterdir():
        p.unlink()
    (priv / ".locks").rmdir()
    (priv / ".locks").symlink_to(_folder(tmp_path / "lock-elsewhere"), target_is_directory=True)
    with pytest.raises(st.Refused, match="symlink"):
        with st.source_lock("a"):
            pass


def test_source_lock_a_second_take_in_this_process_is_refused_then_free_after(priv):
    with st.source_lock("example_news"):
        with pytest.raises(st.Refused, match="held"):
            with st.source_lock("example_news"):
                pass
        with st.source_lock("other_news"):            # another source's lock is its own
            pass
    with st.source_lock("example_news"):              # released on exit
        pass



def test_a_lock_file_that_cannot_be_opened_is_a_refusal_never_an_oserror(priv, tmp_path, monkeypatch):
    """A linked lock file (O_NOFOLLOW: ELOOP) and a .locks folder that cannot be made are refusals: a caller that reads
    an exit code (the destroy, the migrate file, the backups) never sees an uncaught OSError (review finding)."""
    elsewhere = tmp_path / "lock-target"
    elsewhere.write_text("")
    _folder(priv / ".locks")
    (priv / ".locks" / "example_news.lock").symlink_to(elsewhere)
    with pytest.raises(st.Refused, match="cannot be opened"):
        with st.source_lock("example_news"):
            pass
    (priv / ".locks" / f"{ps.LEDGER_SOURCE}.lock").symlink_to(elsewhere)
    with pytest.raises(st.Refused, match="cannot be opened"):
        with st.ledger_lock(wait_s=0.0):
            pass

    def no_folder(root=None):
        raise PermissionError("synthetic: the lock folder cannot be made")
    monkeypatch.setattr(st, "locks_dir", no_folder)
    with pytest.raises(st.Refused, match="cannot be taken"):
        with st.source_lock("other_news"):
            pass

_CHILD = """
import sys
sys.path.insert(0, {root!r})
from src.private import store as st
try:
    with st.source_lock({src!r}, inherited_ok={inh}):
        print("TOOK")
except st.Refused as e:
    print("REFUSED", e)
"""


def _child(src, inherited_ok=False, env=None):
    code = _CHILD.format(root=str(ROOT), src=src, inh=inherited_ok)
    r = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, timeout=60,
                       env={**os.environ, **(env or {})})
    assert r.returncode == 0, r.stderr
    return r.stdout.strip()


def test_source_lock_a_second_take_in_another_process_is_refused(priv):
    with st.source_lock("example_news"):
        assert _child("example_news").startswith("REFUSED")
        assert _child("other_news") == "TOOK"
    assert _child("example_news") == "TOOK"


def test_the_marker_is_honoured_only_from_another_pid(priv, monkeypatch):
    monkeypatch.setenv(st.HELD_ENV, "1:example_news,other_news")
    assert st.held_by_caller("example_news") and st.held_by_caller("other_news")
    assert not st.held_by_caller("third")
    monkeypatch.setenv(st.HELD_ENV, f"{os.getpid()}:example_news")
    assert not st.held_by_caller("example_news")              # its own pid: the marker is not an ancestor's
    monkeypatch.setenv(st.HELD_ENV, "")
    assert not st.held_by_caller("example_news")


def test_a_child_under_the_parents_marker_runs_without_locking_only_when_asked(priv):
    """run_migrations' pattern: the parent holds the lock and names it in HELD_ENV; its child (another pid) is
    let through with inherited_ok=True, and refused without it (a by-hand run takes the lock itself)."""
    with st.source_lock("example_news"):
        with st.held_marker(["example_news"]):
            assert os.environ[st.HELD_ENV] == f"{os.getpid()}:example_news"
            assert _child("example_news", inherited_ok=True) == "TOOK"
            assert _child("example_news", inherited_ok=False).startswith("REFUSED")
            assert _child("other_news", inherited_ok=True) == "TOOK"     # not named: takes its own (free) lock
        assert st.HELD_ENV not in os.environ                             # restored
        assert _child("example_news", inherited_ok=True).startswith("REFUSED")


def test_inherited_ok_with_this_processs_own_marker_still_takes_the_lock(priv):
    with st.held_marker(["example_news"]):
        with st.source_lock("example_news", inherited_ok=True) as p:
            assert p is not None
            with pytest.raises(st.Refused):
                with st.source_lock("example_news"):
                    pass


def test_ledger_lock_waits_a_bounded_time_then_refuses(priv):
    with st.ledger_lock(wait_s=0.0) as p:
        assert p.name == "inferred_calls.lock"
        t0 = time.monotonic()
        with pytest.raises(st.Refused, match="still held after 0.3s"):
            with st.ledger_lock(wait_s=0.3):
                pass
        waited = time.monotonic() - t0
        assert 0.3 <= waited < 3.0
    with st.ledger_lock(wait_s=0.0):                    # free again
        pass
    assert st.LEDGER_WAIT_S <= 10                       # "a bounded few seconds" (spec 4)


def test_ledger_lock_is_taken_when_freed_within_the_wait(priv):
    import threading
    started = threading.Event()

    def hold():
        with st.ledger_lock(wait_s=0.0):
            started.set()
            time.sleep(0.3)
    t = threading.Thread(target=hold)
    t.start()
    started.wait(5)
    with st.ledger_lock(wait_s=5.0):
        pass
    t.join()


# --- Init (spec 1.4; critique F6) and 9. migrated() -------------------------

def _session(path):
    eng = st.engine_for(path, "ro")
    return eng, sessionmaker(bind=eng)()


@pytest.mark.parametrize("store_type, name", [("inferred", "example_news"), ("ledger", "inferred_calls")])
def test_init_makes_the_folder_the_store_and_records_the_migrate_files(priv, repo_with_migrate, store_type, name):
    r = st.init_store(name, store_type, repo=repo_with_migrate, now=WHEN)
    d = priv / name
    assert r["path"] == str(priv.resolve() / name) and r["type"] == store_type and r["source"] == name
    assert stat_mode(d) == 0o700
    assert sorted(p.name for p in d.iterdir()) == ["payloads", "receipts", "store.db"]
    assert all(stat_mode(d / s) == 0o700 for s in ("payloads", "receipts"))
    assert stat_mode(d / "store.db") == 0o600
    assert r["store_sha256"] == st._sha256(d / "store.db")
    assert r["migrations"] == ["migrate_private_0001.py"] and r["removed_stale"] == []
    con = sqlite3.connect(d / "store.db")
    tables = {x[0] for x in con.execute("SELECT name FROM sqlite_master WHERE type='table'")}
    assert tables == set(ps.TABLES_BY_TYPE[store_type]) == set(r["tables"])      # its own type's tables only
    assert set(r["triggers"]) == {t[0] for t in ps.triggers_for(store_type)}
    assert con.execute("SELECT id, source, store_type, created_at FROM private_store").fetchall() == \
        [(1, name, store_type, "2026-12-03T13:26:05Z")]
    assert con.execute("SELECT file, applied_at, how FROM private_migrations").fetchall() == \
        [("migrate_private_0001.py", "2026-12-03T13:26:05Z", "init")]
    con.close()
    assert not [p for p in priv.iterdir() if p.name.startswith(st.STAGING_PREFIX)]     # nothing staged is left
    assert st.store_type(d / "store.db") == store_type


def test_init_refuses_an_existing_source_and_never_reinitialises(priv, repo_with_migrate):
    st.init_store("example_news", "inferred", repo=repo_with_migrate)
    sha = st._sha256(priv / "example_news" / "store.db")
    with pytest.raises(st.Refused, match="already exists"):
        st.init_store("example_news", "inferred", repo=repo_with_migrate)
    assert st._sha256(priv / "example_news" / "store.db") == sha
    _folder(priv / "half_made")                                     # any entry of that name, even an empty folder
    with pytest.raises(st.Refused, match="already exists"):
        st.init_store("half_made", "inferred", repo=repo_with_migrate)


@pytest.mark.parametrize("name, store_type, match", [
    ("example_api", "api", "no api source"), ("example_news", "ledger", "calls ledger"),
    ("inferred_calls", "inferred", "calls ledger"), ("sports", "inferred", "reserved"),
    ("Bad.Name", "inferred", "does not match"), ("example_news", "nope", "store type")])
def test_init_refuses_a_bad_name_or_type_and_makes_nothing(priv, repo_with_migrate, name, store_type, match):
    with pytest.raises(st.Refused, match=match):
        st.init_store(name, store_type, repo=repo_with_migrate)
    assert list(priv.iterdir()) == []


def test_init_refuses_while_the_lock_is_held(priv, repo_with_migrate):
    with st.source_lock("example_news"):
        with pytest.raises(st.Refused, match="held"):
            st.init_store("example_news", "inferred", repo=repo_with_migrate)
    assert not (priv / "example_news").exists()


def test_init_refuses_when_sp_private_dir_is_unset_absent_or_not_0700(priv, monkeypatch, repo_with_migrate, tmp_path):
    os.chmod(priv, 0o755)
    with pytest.raises(st.Refused, match="mode 0755"):
        st.init_store("example_news", "inferred", repo=repo_with_migrate)
    assert list(priv.iterdir()) == []
    monkeypatch.setenv("SP_PRIVATE_DIR", str(tmp_path / "not-made"))
    with pytest.raises(st.Refused, match="does not exist"):
        st.init_store("example_news", "inferred", repo=repo_with_migrate)
    assert not (tmp_path / "not-made").exists()
    monkeypatch.delenv("SP_PRIVATE_DIR")
    with pytest.raises(st.NotConfigured):
        st.init_store("example_news", "inferred", repo=repo_with_migrate)


def test_a_crash_mid_init_leaves_no_source_and_no_staging(priv, monkeypatch, repo_with_migrate):
    """Critique F6: the store is built in .init-<source>-<pid>/ and renamed whole; a failure part-way leaves neither
    a half-made <source>/ (which every writer and the destroy would refuse) nor the staging folder."""
    def boom(bind, store_type):
        raise RuntimeError("disk full (synthetic)")
    monkeypatch.setattr(ps, "create_tables", boom)
    with pytest.raises(RuntimeError, match="synthetic"):
        st.init_store("example_news", "inferred", repo=repo_with_migrate)
    assert sorted(p.name for p in priv.iterdir()) == [".locks"]
    monkeypatch.undo()


def test_a_crash_at_the_rename_leaves_no_source(priv, monkeypatch, repo_with_migrate):
    def no_rename(a, b):
        raise OSError("rename failed (synthetic)")
    monkeypatch.setattr(st.os, "rename", no_rename)
    with pytest.raises(OSError, match="synthetic"):
        st.init_store("example_news", "inferred", repo=repo_with_migrate)
    assert sorted(p.name for p in priv.iterdir()) == [".locks"]


def test_a_stale_staging_folder_is_never_a_source_and_the_next_init_removes_it(priv, repo_with_migrate):
    stale = _folder(priv / ".init-example_news-999999")
    (stale / "store.db").write_text("half made")
    other = _folder(priv / ".init-example_news_two-999999")           # another source's staging: kept
    with pytest.raises(st.Refused):
        st.check_source(stale.name)
    r = st.init_store("example_news", "inferred", repo=repo_with_migrate)
    assert r["removed_stale"] == [".init-example_news-999999"]
    assert not stale.exists() and other.exists()
    assert st.store_type(priv / "example_news" / "store.db") == "inferred"


def test_migrated_is_false_without_its_rows_or_tables_and_true_after_init(priv, repo_with_migrate, tmp_path):
    st.init_store("example_news", "inferred", repo=repo_with_migrate)
    eng, s = _session(priv / "example_news" / "store.db")
    try:
        assert st.migrated(s, "migrate_private_0001.py") is True
        assert st.migrated(s, "migrate_private_0002.py") is False
    finally:
        s.close()
        eng.dispose()
    # The tables of its type, but no private_store row
    bare = tmp_path / "bare.db"
    e = st.engine_for(bare, "rwc")
    ps.create_tables(e, "inferred")
    with e.begin() as c:
        c.execute(ps.private_migrations.insert().values(file="migrate_private_0001.py", applied_at=NOW, how="init"))
    e.dispose()
    eng, s = _session(bare)
    assert st.migrated(s, "migrate_private_0001.py") is False
    s.close()
    eng.dispose()
    # The private_store row, but no migrations row
    norow = tmp_path / "norow.db"
    e = st.engine_for(norow, "rwc")
    ps.create_tables(e, "inferred")
    with e.begin() as c:
        c.execute(ps.private_store.insert().values(id=1, source="x", store_type="inferred", created_at=NOW))
    e.dispose()
    eng, s = _session(norow)
    assert st.migrated(s, "migrate_private_0001.py") is False
    s.close()
    eng.dispose()
    # A row and a migration recorded, but a table of its type missing
    gone = tmp_path / "gone.db"
    con = sqlite3.connect(gone)
    con.executescript("CREATE TABLE private_store(id, source, store_type, created_at);"
                      "CREATE TABLE private_migrations(file, applied_at, how);"
                      f"INSERT INTO private_store VALUES (1, 'x', 'inferred', '{NOW}');"
                      f"INSERT INTO private_migrations VALUES ('migrate_private_0001.py', '{NOW}', 'init');")
    con.close()
    eng, s = _session(gone)
    assert st.migrated(s, "migrate_private_0001.py") is False
    s.close()
    eng.dispose()


def test_store_type_is_none_when_unreadable_never_guessed(tmp_path):
    assert st.store_type(tmp_path / "absent.db") is None
    junk = tmp_path / "junk.db"
    junk.write_bytes(b"not sqlite at all" * 10)
    assert st.store_type(junk) is None
    empty = tmp_path / "empty.db"
    sqlite3.connect(empty).close()
    assert st.store_type(empty) is None
    assert not (tmp_path / "absent.db").exists()                  # a read never creates the file


def test_engine_for_rw_never_creates_and_ro_never_writes(tmp_path):
    from sqlalchemy.exc import OperationalError
    e = st.engine_for(tmp_path / "absent.db", "rw")
    with pytest.raises(OperationalError):
        e.connect().close()
    e.dispose()
    assert not (tmp_path / "absent.db").exists()
    e = st.engine_for(tmp_path / "new.db", "rwc")
    ps.create_tables(e, "ledger")
    e.dispose()
    e = st.engine_for(tmp_path / "new.db", "ro")
    with pytest.raises(OperationalError):
        with e.begin() as c:
            c.execute(ps.private_store.insert().values(id=1, source="inferred_calls", store_type="ledger",
                                                       created_at=NOW))
    with e.connect() as c:
        assert c.exec_driver_sql("PRAGMA foreign_keys").scalar() == 1
    e.dispose()
    with pytest.raises(ValueError):
        st.engine_for(tmp_path / "x.db", "memory")


def test_the_store_module_never_opens_the_app_engine():
    """engine_for is the store's own; nothing in src/private imports src.db.database or config."""
    for path in (ROOT / "src" / "private").glob("*.py"):
        tree = ast.parse(path.read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            if isinstance(node, ast.ImportFrom):
                assert not (node.module or "").startswith(("src.db", "config")), (path, node.module)
            if isinstance(node, ast.Import):
                assert not any(a.name.startswith(("src.db", "config")) for a in node.names), path
            if isinstance(node, (ast.Name, ast.Attribute)):                  # named in code, not in a docstring
                assert getattr(node, "id", getattr(node, "attr", None)) != "get_engine", path


def test_the_ruled_constants():
    assert st.RULED_PRIVATE_DIR == "/var/lib/sports-predictor/private"
    assert st.PRIVATE_BACKUP_DIR == "/var/backups/sports-predictor-private"
    assert not st.inside(st.PRIVATE_BACKUP_DIR, st._hosting("pull_backup").REMOTE_DIR)
