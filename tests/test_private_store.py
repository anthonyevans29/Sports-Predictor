"""THE PRIVATE STORE'S SCHEMA (inferred-layer PR 1; addendum 634 items 2(a), 2(l), 5; docs/specs/inferred-layer.md
sections 1.1, 1.2, 1.4; #1114 items 4 and 12). Synthetic only: every store here is a throwaway SQLite file under
tmp_path, written through a raw sqlite3 connection (the way a hand or a stray script would reach it),
never sports.db and never data/.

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
