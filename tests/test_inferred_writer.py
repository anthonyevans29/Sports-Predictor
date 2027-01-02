"""THE WRITERS OF A DOMAIN'S STORE (inferred-layer PR 2; addendum 634 items 2(b), 2(m), 4(a), 4(c) and 4(i);
docs/specs/inferred-layer.md sections 1.1, 1.2 and 7.4). src/private/register.py and src/private/writer.py. Synthetic
only: every store is a throwaway under tmp_path, every page and name invented, every address on example.test.

Pins: the register's refusals and its declared models; the lineage's five parts; the payload (modes, reuse, collision,
no half file); the manifest in one transaction; the evidence rule, with a count for each cause, judged alike with a
store and with none; every refusal leaves the store's rows as they were; no page text and no name in any refusal's
message."""
import hashlib
import json
import os
import sqlite3
import stat
import traceback
from collections import Counter
from dataclasses import replace
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace as NS

import pytest
from sqlalchemy import event

from src.private import register as rg
from src.private import schema as ps
from src.private import store as st
from src.private import writer as w

SOURCE = "example_news"
DAY = "2026-12-22"
ELEMENT = "nhl_starting_goalie"
MODEL = "example-model"
PROMPT_SHA = "d" * 64
BODY_SHA = "b" * 64
BUILDER = "1.0123456789ab"
FETCHED = "2026-12-22T20:15:00Z"
SHOWN = "2026-12-22T18:00:00Z"
# Words that must never reach a message, a repr or a traceback
PAGE_WORDS = "Zebediah Quillfeather was the first goalie off the ice"
NAME = "Zebediah Quillfeather"
SHORT = "Z. Quillfeather"


def _mode(p):
    return stat.S_IMODE(os.stat(p).st_mode)


@pytest.fixture
def priv(tmp_path, monkeypatch):
    """A private folder (0700) under tmp_path holding one empty inferred store; the environment names it, and no
    host.env and no .env is read (tests/test_private_store.py's `priv`)."""
    c = st._hosting("sp_common")
    monkeypatch.setattr(c, "HOST_ENV", tmp_path / "no-host.env")
    monkeypatch.setattr(c, "_DOTENV_CACHE", {})
    monkeypatch.setenv("SP_BACKUP_DIR", str(tmp_path / "backups"))
    monkeypatch.delenv(st.HELD_ENV, raising=False)
    root = tmp_path / "private"
    root.mkdir()
    os.chmod(root, 0o700)
    monkeypatch.setenv("SP_PRIVATE_DIR", str(root))
    st.init_store(SOURCE, "inferred", root=root)
    return root


@pytest.fixture
def engine(priv):
    e = st.engine_for(priv / SOURCE / "store.db")
    yield e
    e.dispose()


@pytest.fixture
def reg(tmp_path):
    """A synthetic register that carries the element."""
    p = tmp_path / "register.json"
    p.write_text(json.dumps({"version": 1, "elements": {ELEMENT: {"sample": 30, "margin": 0.1}}}))
    return p


def rows(priv, source=SOURCE):
    """Every row of every table of a store: what a refusal must leave as it was."""
    con = sqlite3.connect(priv / source / "store.db")
    try:
        names = [r[0] for r in con.execute("SELECT name FROM sqlite_master WHERE type = 'table' ORDER BY name")]
        return {t: con.execute(f"SELECT * FROM {t} ORDER BY 1").fetchall() for t in names}
    finally:
        con.close()


def table(priv, name, source=SOURCE):
    con = sqlite3.connect(priv / source / "store.db")
    con.row_factory = sqlite3.Row
    try:
        return [dict(r) for r in con.execute(f"SELECT * FROM {name} ORDER BY id")]
    finally:
        con.close()


def obs(n=1, **over):
    base = {"text": f"{PAGE_WORDS}, page {n}.", "page_url": f"https://example.test/{n}", "page_sha256": "c" * 64,
            "payload_path": f"{SOURCE}/payloads/{DAY}/{'c' * 64}.html", "trim_version": "1.trim", "fetched_at": FETCHED,
            "shown_published_at": SHOWN, "shown_time_rule": "meta:article:published_time"}
    return w.ObservationIn(**{**base, **over})


def facts(**over):
    base = {"home_provider_id": "10", "away_provider_id": "20", "start_time": "2026-12-23T00:00:00Z", "max_tokens": 512,
            "request_body_sha256": BODY_SHA, "builder_version": BUILDER}
    return w.FactsIn(**{**base, **over})


def claim(**over):
    base = {"side": "home", "status_word": "likely", "name_printed": NAME, "name_short": SHORT, "confidence": 0.7,
            "evidence": [{"position": 1, "shown_published_at": SHOWN}], "provider_ids": {"api_hockey": "501"},
            "external_ids": {"api_hockey": "501"}}
    return w.ClaimIn(**{**base, **over})


LINEAGE = "|".join((ELEMENT, SOURCE, MODEL, PROMPT_SHA, BUILDER))


def write(engine, claims, reg, call_id="c1", **over):
    kw = {"element": ELEMENT, "provider": "example", "model": MODEL, "prompt_file": "prompts/example/v1.md",
          "prompt_sha256": PROMPT_SHA, "lineage": LINEAGE, "fetched_at": FETCHED, "register_path": reg}
    return w.write_claims(engine, call_id, claims, **{**kw, **over})


def refused(call, match=None):
    """The call is Refused; its whole printed traceback, the chain included, holds no page text and no name."""
    with pytest.raises(st.Refused, match=match) as e:
        call()
    shown = "".join(traceback.format_exception(e.type, e.value, e.tb, chain=True)) + repr(e.value)
    # the test's own source lines are in a traceback; only the constants' values are looked for
    for secret in (NAME, SHORT, PAGE_WORDS, "Quillfeather"):
        assert secret not in shown
    return str(e.value)


# --- The register (spec 7.4; 634 item 4(i)) ---------------------------------

def test_the_registers_path_is_the_ruled_one():
    assert rg.PATH == st.REPO / "docs" / "inferred" / "register.json"


def test_an_element_with_its_sample_and_margin_is_returned_as_written(reg):
    assert rg.element(ELEMENT, reg) == {"sample": 30, "margin": 0.1}


def test_an_absent_register_refuses_every_element_and_declares_no_start(tmp_path, monkeypatch):
    absent = tmp_path / "absent.json"
    with pytest.raises(st.Refused, match="no register yet"):
        rg.element(ELEMENT, absent)
    assert rg.declared(ELEMENT, SOURCE, PROMPT_SHA, BUILDER, absent) == ()
    monkeypatch.setattr(rg, "PATH", absent)                     # read at call time
    with pytest.raises(st.Refused, match="no register yet"):
        rg.element(ELEMENT)
    assert rg.declared(ELEMENT, SOURCE, PROMPT_SHA, BUILDER) == ()


@pytest.mark.parametrize("body", ["not json", "[]", "{}", '{"version": 2, "elements": {}}', '{"version": true}',
                                  '{"version": "1"}', "\ud800", pytest.param("[" * 200_000, id="nested too deep")])
def test_a_register_that_cannot_be_read_or_is_of_another_shape_is_refused(tmp_path, body):
    p = tmp_path / "register.json"
    p.write_bytes(body.encode("utf-8", "surrogatepass"))
    for call in (lambda: rg.element(ELEMENT, p), lambda: rg.declared(ELEMENT, SOURCE, PROMPT_SHA, BUILDER, p)):
        with pytest.raises(st.Refused, match="register"):
            call()


@pytest.mark.parametrize("entry, match", [
    (None, "carries no element"), ([], "carries no element"), ({"margin": 0.1}, "sample"),
    ({"sample": 0, "margin": 0.1}, "sample"), ({"sample": True, "margin": 0.1}, "sample"),
    ({"sample": 30.5, "margin": 0.1}, "sample"), ({"sample": 30}, "margin"),
    ({"sample": 30, "margin": "0.1"}, "margin"), ({"sample": 30, "margin": False}, "margin"),
    ({"sample": 30, "margin": 0}, "margin"),
    ({"sample": 30, "margin": float("nan")}, "margin"), ({"sample": 30, "margin": float("inf")}, "margin")])
def test_an_element_with_no_written_sample_and_margin_is_refused(tmp_path, entry, match):
    p = tmp_path / "register.json"
    p.write_text(json.dumps({"version": 1, "elements": {} if entry is None else {ELEMENT: entry}}))
    with pytest.raises(st.Refused, match=match):
        rg.element(ELEMENT, p)


@pytest.mark.parametrize("body", [
    '{"version": 1, "elements": {"%s": {"sample": 300, "sample": 3, "margin": 0.1}}}' % ELEMENT,
    '{"version": 1, "lineages": {"%s": {"declared_start": "2027-02-01T00:00:00Z", "declared_start": null}}}',
    '{"version": 1, "lineages": {"%s": {"declared_start": "2027-02-01T00:00:00Z"}, "%s": {}}}',
    '{"version": 1, "elements": {}, "elements": {}}'])
def test_a_register_that_writes_a_key_twice_is_refused(tmp_path, body):
    """json keeps the last of two silently, and a sample, a margin or a start that was ruled does not move."""
    p = tmp_path / "register.json"
    p.write_text(body.replace("%s", "|".join((ELEMENT, SOURCE, MODEL, PROMPT_SHA, BUILDER))))
    for call in (lambda: rg.element(ELEMENT, p), lambda: rg.declared(ELEMENT, SOURCE, PROMPT_SHA, BUILDER, p)):
        with pytest.raises(st.Refused, match="writes a key twice"):
            call()


def test_a_margin_wider_than_a_float_is_judged_not_an_error(tmp_path):
    p = tmp_path / "register.json"
    p.write_text(json.dumps({"version": 1, "elements": {ELEMENT: {"sample": 30, "margin": 10**400}}}))
    assert rg.element(ELEMENT, p)["margin"] == 10**400


@pytest.mark.parametrize("text, want", [
    ("2026-12-22T10:30:00-05:00", "2026-12-22T15:30:00Z"), ("2026-12-22T10:30:00-0500", "2026-12-22T15:30:00Z"),
    ("2026-12-22T10:30:00-05", "2026-12-22T15:30:00Z"), ("2026-12-22T10:30:00.5-05:00", "2026-12-22T15:30:00Z"),
    ("2026-12-22 15:30Z", "2026-12-22T15:30:00Z"), ("2026-12-22t15:30:00z", "2026-12-22T15:30:00Z"),
    ("0001-01-01T00:00:00Z", "0001-01-01T00:00:00Z"),       # a year Linux's strftime would write as "1"
    ("20261222T103000-0500", None), ("2026-W52-2T15:30:00Z", None), ("2026-12-22T15:30:00", None),
    ("2026-12-22", None), ("2026-02-30T15:30:00Z", None), ("2026-12-22T15:30:00+24:00", None),
    ("0001-01-01T00:00:00+01:00", None), (" 2026-12-22T15:30:00Z", None), ("2026-12-22T15:30:00Z\n", None)])
def test_a_time_as_text_is_read_the_same_on_every_python(text, want):
    """datetime.fromisoformat reads several of these on Python 3.11 and refuses them on 3.10."""
    if want is not None:
        assert rg.utc_stamp(text, "a time") == want == rg.utc_stamp(want, "a time")
        return
    with pytest.raises(st.Refused, match="a time is not a time with its offset") as e:
        rg.utc_stamp(text, "a time")
    assert text not in str(e.value)


def test_a_register_whose_lineages_are_no_object_is_refused(tmp_path):
    p = tmp_path / "register.json"
    p.write_text('{"version": 1, "lineages": []}')
    with pytest.raises(st.Refused, match="lineages"):
        rg.declared(ELEMENT, SOURCE, PROMPT_SHA, BUILDER, p)


def test_the_declared_lineages_of_four_parts_give_their_model_and_start(tmp_path):
    """The timed read takes its model from here, so what it calls is what an addendum declared."""
    p = tmp_path / "register.json"

    def put(lineages):
        p.write_text(json.dumps({"version": 1, "lineages": lineages}))

    def line(**over):
        parts = {"element": ELEMENT, "source": SOURCE, "model": MODEL, "prompt_sha256": PROMPT_SHA,
                 "builder_version": BUILDER}
        return w.lineage(**{**parts, **over})

    def ask(path=p):
        return rg.declared(ELEMENT, SOURCE, PROMPT_SHA, BUILDER, path)
    start = {"declared_start": "2027-02-01T12:00:00-05:00"}
    assert ask(tmp_path / "absent.json") == ()
    put({})
    assert ask() == ()
    put({line(): start})
    assert ask() == ((LINEAGE, MODEL, "2027-02-01T17:00:00Z"),)
    others = {line(element="nhl_other"): start, line(source="other_news"): start, line(prompt_sha256="e" * 64): start,
              line(builder_version=BUILDER + "0"): start, line() + "|x": start, ELEMENT: start,
              LINEAGE.replace(MODEL, " "): start}
    put(others)
    assert ask() == (), "another element, domain, prompt or builder is another lineage"
    put({**others, line(model="example-model-2"): start, line(): {}, line(model="example-model-3"): start})
    assert ask() == ((line(model="example-model-2"), "example-model-2", "2027-02-01T17:00:00Z"),
                     (line(model="example-model-3"), "example-model-3", "2027-02-01T17:00:00Z")), \
        "one with no start written is not declared; two declared are both given, for the caller to refuse"
    put({**others, line(): start, line(source="other_news"): {"declared_start": "soon"}})
    assert len(ask()) == 1, "another domain's bad entry is not this read's to judge"


@pytest.mark.parametrize("entry", [{"declared_start": "2027-02-01T12:00:00"}, {"declared_start": "soon"},
                                   {"declared_start": 5}, "2027", [], None])
def test_a_declared_lineage_whose_start_is_not_a_time_is_refused(tmp_path, monkeypatch, entry):
    p = tmp_path / "register.json"
    p.write_text(json.dumps({"version": 1, "lineages": {LINEAGE: entry}}))
    monkeypatch.setattr(rg, "PATH", p)                          # read at call time
    with pytest.raises(st.Refused, match="this lineage|the lineage"):
        rg.declared(ELEMENT, SOURCE, PROMPT_SHA, BUILDER)
    p.write_text('{"version": 1, "lineages": []}')
    with pytest.raises(st.Refused, match="lineages"):
        rg.declared(ELEMENT, SOURCE, PROMPT_SHA, BUILDER)


@pytest.mark.parametrize("value, stamp", [
    ("2026-12-22T18:00:00Z", SHOWN), ("2026-12-22T13:00:00-05:00", SHOWN), ("2026-12-22T18:00:00.250+00:00", SHOWN),
    (datetime(2026, 12, 22, 13, tzinfo=timezone(timedelta(hours=-5))), SHOWN)])
def test_a_time_with_its_offset_becomes_one_utc_form(value, stamp):
    assert rg.utc_stamp(value, "t") == stamp


@pytest.mark.parametrize("value", ["2026-12-22T18:00:00", "2026-12-22", "", "tonight", None, 5, datetime(2026, 12, 22),
                                   "0001-01-01T00:00:00+05:00"])
def test_a_time_with_no_offset_is_refused_never_read_as_utc(value):
    with pytest.raises(st.Refused, match="the page's time is not a time with its offset"):
        rg.utc_stamp(value, "the page's time")


# --- The lineage (634 item 4(c)) --------------------------------------------

def test_a_lineage_is_the_five_parts_whole_in_the_ruled_order():
    assert w.lineage(ELEMENT, SOURCE, MODEL, PROMPT_SHA, BUILDER) == \
        f"nhl_starting_goalie|example_news|example-model|{PROMPT_SHA}|1.0123456789ab"


@pytest.mark.parametrize("at", range(5))
@pytest.mark.parametrize("bad", ["", " ", None, "a|b"])
def test_a_lineage_with_an_empty_part_or_a_separator_inside_one_is_refused(at, bad):
    parts = [ELEMENT, SOURCE, MODEL, PROMPT_SHA, BUILDER]
    parts[at] = bad
    with pytest.raises(st.Refused, match="the lineage"):
        w.lineage(*parts)


# --- The payload (spec 1.2) -------------------------------------------------

PAGE = f"<html><body><p>{PAGE_WORDS}</p></body></html>".encode()
PAGE_SHA = hashlib.sha256(PAGE).hexdigest()


def test_a_payload_is_kept_whole_under_its_own_hash(priv):
    old = os.umask(0o022)
    try:
        rel, sha = w.write_payload(SOURCE, priv, DAY, PAGE, ".html")
    finally:
        os.umask(old)
    assert sha == PAGE_SHA and rel == f"{SOURCE}/payloads/{DAY}/{PAGE_SHA}.html"
    assert st.payload_path_refusal(rel, SOURCE) is None
    assert (priv / rel).read_bytes() == PAGE and _mode(priv / rel) == 0o600
    assert _mode((priv / rel).parent) == 0o700
    assert [p.name for p in (priv / rel).parent.iterdir()] == [f"{PAGE_SHA}.html"]      # no temporary file is left


def test_the_same_bytes_are_used_again_and_other_bytes_under_the_name_are_refused(priv):
    rel, _ = w.write_payload(SOURCE, priv, DAY, PAGE, ".html")
    before = os.stat(priv / rel)
    assert w.write_payload(SOURCE, priv, DAY, PAGE, ".html") == (rel, PAGE_SHA)
    after = os.stat(priv / rel)
    assert (after.st_ino, after.st_mtime_ns) == (before.st_ino, before.st_mtime_ns)
    (priv / rel).write_bytes(b"other bytes")
    refused(lambda: w.write_payload(SOURCE, priv, DAY, PAGE, ".html"), "never written over")
    assert (priv / rel).read_bytes() == b"other bytes"
    assert len(list((priv / rel).parent.iterdir())) == 1


def test_a_name_taken_between_the_look_and_the_link_is_never_written_over(priv, monkeypatch):
    """os.link is the exclusive step: a file that appears after the first look is compared, then used or refused."""
    monkeypatch.setattr(w.os.path, "lexists", lambda p: False)
    rel, _ = w.write_payload(SOURCE, priv, DAY, PAGE, ".html")
    assert w.write_payload(SOURCE, priv, DAY, PAGE, ".html") == (rel, PAGE_SHA)
    (priv / rel).write_bytes(b"other bytes")
    refused(lambda: w.write_payload(SOURCE, priv, DAY, PAGE, ".html"), "never written over")
    assert (priv / rel).read_bytes() == b"other bytes"
    assert len(list((priv / rel).parent.iterdir())) == 1


def test_a_payloads_name_and_its_days_folder_are_flushed_even_when_it_was_already_there(priv, monkeypatch):
    """A row will cite the file. A day's new folder is an entry of payloads/, so that folder is flushed too; and a name
    found already there may be the work of a run that died before its own flush."""
    flushed, real = [], os.fsync

    def fsync(fd):
        flushed.append(os.fstat(fd).st_ino)
        return real(fd)
    monkeypatch.setattr(w.os, "fsync", fsync)
    page = priv / w.write_payload(SOURCE, priv, DAY, PAGE, ".html")[0]
    file, day, payloads = (os.stat(p).st_ino for p in (page, page.parent, page.parent.parent))
    assert flushed == [file, day, payloads]
    w.write_payload(SOURCE, priv, DAY, PAGE, ".html")
    assert flushed == [file, day, payloads, day, payloads]


def test_a_payload_that_cannot_be_placed_leaves_nothing_half_written(priv, monkeypatch):
    def no_link(a, b):
        raise OSError(28, "No space left on device (synthetic)")
    monkeypatch.setattr(w.os, "link", no_link)
    refused(lambda: w.write_payload(SOURCE, priv, DAY, PAGE, ".html"), "cannot be kept")
    assert list((priv / SOURCE / "payloads" / DAY).iterdir()) == []


def test_a_payload_never_follows_a_link_and_never_makes_the_payloads_folder(priv, tmp_path):
    base = priv / SOURCE / "payloads"
    (base / "2026-12-21").mkdir()
    (base / DAY).symlink_to(base / "2026-12-21", target_is_directory=True)
    refused(lambda: w.write_payload(SOURCE, priv, DAY, PAGE, ".html"), "symlink")
    assert list((base / "2026-12-21").iterdir()) == []
    kept = tmp_path / "kept.html"
    kept.write_bytes(PAGE)
    (base / "2026-12-21" / f"{PAGE_SHA}.html").symlink_to(kept)
    refused(lambda: w.write_payload(SOURCE, priv, "2026-12-21", PAGE, ".html"))
    w.write_payload(SOURCE, priv, "2026-12-20", PAGE, ".html")
    (base / "2026-12-19").mkdir()                               # a link to the same bytes inside payloads/ is no copy
    (base / "2026-12-19" / f"{PAGE_SHA}.html").symlink_to(base / "2026-12-20" / f"{PAGE_SHA}.html")
    refused(lambda: w.write_payload(SOURCE, priv, "2026-12-19", PAGE, ".html"), "never written over")
    st.init_store("other_news", "inferred", root=priv)
    (priv / "other_news" / "payloads").rmdir()
    refused(lambda: w.write_payload("other_news", priv, DAY, PAGE, ".html"), "cannot be kept")
    assert not (priv / "other_news" / "payloads").exists()
    refused(lambda: w.write_payload("absent_news", priv, DAY, PAGE, ".html"), "cannot be kept")
    assert not (priv / "absent_news").exists()


@pytest.mark.parametrize("day, body, suffix", [
    ("22 December", PAGE, ".html"), (DAY, PAGE_WORDS, ".html"), (DAY, PAGE, "html"), (DAY, PAGE, ""), (DAY, PAGE, "/x"),
    (DAY, PAGE, ".HTML"), (DAY, PAGE, ".html\n"), (DAY, PAGE, "../x"), (DAY, PAGE, None)])
def test_a_payload_with_a_bad_day_body_or_suffix_is_refused(priv, day, body, suffix):
    refused(lambda: w.write_payload(SOURCE, priv, day, body, suffix))
    assert list((priv / SOURCE / "payloads").iterdir()) == []


# --- The manifest (spec 1.1; 634 item 2(m)) ---------------------------------

def test_a_manifest_names_exactly_what_the_call_was_handed_in_order(priv, engine):
    ids = w.write_manifest(engine, "c1", [obs(1), obs(2, shown_published_at=None), obs(3)], facts())
    ob = table(priv, "inferred_observations")
    assert tuple(o["id"] for o in ob) == ids and len(ids) == 3
    assert [o["page_url"] for o in ob] == [f"https://example.test/{n}" for n in (1, 2, 3)]
    assert [o["text_sha256"] for o in ob] == [hashlib.sha256(obs(n).text.encode()).hexdigest() for n in (1, 2, 3)]
    assert [o["shown_published_at"] for o in ob] == [SHOWN, None, SHOWN]
    assert {o["tier"] for o in ob} == {"inferred"}
    ci = table(priv, "inferred_call_inputs")
    assert [(r["row_kind"], r["position"], r["observation_id"], r["observation_sha256"]) for r in ci] == \
        [("observation", n, ids[n - 1], ob[n - 1]["text_sha256"]) for n in (1, 2, 3)] + [("facts", None, None, None)]
    f = ci[-1]
    assert {k: f[k] for k in ps._FACTS_ROW} == {
        "home_provider_id": "10", "away_provider_id": "20", "start_time": "2026-12-23T00:00:00Z", "max_tokens": 512,
        "request_body_sha256": BODY_SHA, "builder_version": BUILDER}


def test_times_are_stored_in_one_utc_form_and_the_start_as_handed(priv, engine):
    w.write_manifest(engine, "c1", [obs(fetched_at="2026-12-22T15:15:00-05:00",
                                        shown_published_at="2026-12-22T13:00:00-05:00")],
                     facts(start_time="2026-12-22 19:00 ET"))
    o = table(priv, "inferred_observations")[0]
    assert (o["fetched_at"], o["shown_published_at"]) == (FETCHED, SHOWN)
    assert table(priv, "inferred_call_inputs")[-1]["start_time"] == "2026-12-22 19:00 ET"


def test_a_text_is_stored_as_the_very_text_its_hash_names(priv, engine):
    text = "Line one\r\nline\x00two \u200b \U0001f945 e\u0301 \ufeff"
    w.write_manifest(engine, "c1", [obs(text=text)], facts())
    o = table(priv, "inferred_observations")[0]
    assert o["text"] == text and o["text_sha256"] == hashlib.sha256(o["text"].encode("utf-8")).hexdigest()


def test_a_commit_the_database_refuses_leaves_nothing_and_no_open_transaction(priv):
    """Another connection is reading, so the commit itself fails (the busy wait is cut to nothing here)."""
    e = st.engine_for(priv / SOURCE / "store.db")
    event.listen(e, "connect", lambda c, _r: c.execute("PRAGMA busy_timeout = 0"))
    before = rows(priv)
    reader = sqlite3.connect(priv / SOURCE / "store.db", isolation_level=None)
    reader.execute("BEGIN")
    reader.execute("SELECT * FROM private_store").fetchall()
    refused(lambda: w.write_manifest(e, "c1", [obs()], facts()), "nor any part of it .*locked")
    reader.execute("COMMIT")
    reader.close()
    assert rows(priv) == before
    w.write_manifest(e, "c1", [obs()], facts())                 # nothing of the first try holds the file
    e.dispose()


def test_a_second_manifest_of_one_call_is_refused_whole(priv, engine):
    """The database refuses the position; the new observations written before it in the transaction go back too."""
    w.write_manifest(engine, "c1", [obs(1)], facts())
    before = rows(priv)
    msg = refused(lambda: w.write_manifest(engine, "c1", [obs(2), obs(3)], facts()), "not written")
    assert "append-only" in msg                                 # the trigger's own words
    assert rows(priv) == before


@pytest.mark.parametrize("observations, over, match", [
    ([], {}, "no observation"),
    ([obs(text="  ")], {}, "text is missing"),
    ([obs(text=PAGE_WORDS + "\ud800")], {}, "UTF-8"),
    ([obs(1), obs(2, page_url="")], {}, "observation 2's page address"),
    ([obs(1), obs(2, page_sha256=PAGE_WORDS)], {}, "observation 2's page_sha256"),
    ([obs(1), obs(2, payload_path=f"other_news/payloads/{DAY}/x.html")], {}, "observation 2: payload_path"),
    ([obs(payload_path=f"{SOURCE}/receipts/{DAY}/x.html")], {}, "observation 1: payload_path"),
    ([obs(1), obs(2, page_sha256="a" * 64)], {}, "observation 2: its payload is not the page"),
    ([obs(payload_path=f"{SOURCE}/payloads/{DAY}/{'c' * 64}.\ud800")], {}, "payload path"),
    ([obs(trim_version="")], {}, "trim version"),
    ([obs(1), obs(2, fetched_at="2026-12-22T20:15:00")], {}, "observation 2's fetch time"),
    ([obs(shown_published_at="yesterday")], {}, "shown time"),
    ([obs(shown_time_rule=None)], {}, "the rule that read"),
    ([obs(shown_published_at=None, shown_time_rule="\ud800")], {}, "the rule that read"),
    ([obs()], {"home_provider_id": ""}, "home club"),
    ([obs()], {"away_provider_id": None}, "away club"),
    ([obs()], {"start_time": ""}, "start time"),
    ([obs()], {"max_tokens": 0}, "max_tokens"),
    ([obs()], {"max_tokens": True}, "max_tokens"),
    ([obs()], {"max_tokens": 2**63}, "max_tokens"),
    ([obs()], {"request_body_sha256": PAGE_WORDS}, "request_body_sha256"),
    ([obs()], {"builder_version": None}, "builder's version")])
def test_a_manifest_with_a_missing_or_malformed_value_writes_nothing(priv, engine, observations, over, match):
    before = rows(priv)
    refused(lambda: w.write_manifest(engine, "c1", observations, facts(**over)), match)
    assert rows(priv) == before


def test_a_manifest_goes_only_into_an_inferred_domains_store(priv):
    st.init_store(ps.LEDGER_SOURCE, "ledger", root=priv)
    e = st.engine_for(priv / ps.LEDGER_SOURCE / "store.db")
    before = rows(priv, ps.LEDGER_SOURCE)
    refused(lambda: w.write_manifest(e, "c1", [obs()], facts()), "not an inferred domain's store")
    e.dispose()
    assert rows(priv, ps.LEDGER_SOURCE) == before


# --- The claims and the evidence rule (spec 1.1; 634 items 2(b) and 4(a)) ---

def test_a_claim_is_stored_with_its_evidence_from_the_stored_rows(priv, engine, reg):
    ids = w.write_manifest(engine, "c1", [obs(1), obs(2)], facts())
    r = write(engine, [claim(evidence=[{"position": 2, "shown_published_at": "2026-12-22T13:00:00-05:00"},
                                       {"position": 1, "shown_published_at": None}]),
                       claim(side="away", status_word="stated", confidence=1, name_short=None, external_ids=None)], reg)
    assert r == w.ClaimResult(2, Counter())
    home, away = table(priv, "inferred_assertions")
    assert json.loads(home["evidence"]) == [
        {"observation_id": ids[1], "url": "https://example.test/2", "shown_published_at": SHOWN},
        {"observation_id": ids[0], "url": "https://example.test/1", "shown_published_at": SHOWN}]
    assert json.loads(home["claim"]) == {"name_printed": NAME, "name_short": SHORT}
    assert json.loads(away["claim"]) == {"name_printed": NAME, "name_short": None}
    assert (away["confidence"], away["external_ids"], away["status_word"]) == (1.0, None, "stated")
    assert {k: home[k] for k in home if k not in ("id", "evidence", "claim")} == {
        "tier": "inferred", "call_id": "c1", "kind": "inferred_starter", "status_word": "likely", "element": ELEMENT,
        "side": "home", "provider_ids": '{"api_hockey":"501"}', "external_ids": '{"api_hockey":"501"}',
        "fetched_at": FETCHED, "provider": "example", "model": MODEL, "prompt_file": "prompts/example/v1.md",
        "prompt_sha256": PROMPT_SHA, "lineage": LINEAGE, "confidence": 0.7}


def test_a_page_cited_twice_is_one_link(priv, engine, reg):
    ids = w.write_manifest(engine, "c1", [obs(1), obs(2)], facts())
    cited = [{"position": 2}, {"position": 1}, {"position": 2, "shown_published_at": SHOWN}]
    assert write(engine, [claim(evidence=cited)], reg).written == 1
    links = json.loads(table(priv, "inferred_assertions")[0]["evidence"])
    assert [k["observation_id"] for k in links] == [ids[1], ids[0]]


def test_a_page_that_showed_no_time_gives_a_claim_with_a_null_time(priv, engine, reg):
    """The default put to the architect: stored, null and so labelled, where the answer gives no time either."""
    w.write_manifest(engine, "c1", [obs(shown_published_at=None, shown_time_rule="none")], facts())
    assert write(engine, [claim(evidence=[{"position": 1, "shown_published_at": None}])], reg).written == 1
    assert json.loads(table(priv, "inferred_assertions")[0]["evidence"])[0]["shown_published_at"] is None


def test_an_answer_that_gives_no_time_keeps_the_pages_own(priv, engine, reg):
    w.write_manifest(engine, "c1", [obs()], facts())
    assert write(engine, [claim(evidence=[{"position": 1}])], reg).written == 1
    assert json.loads(table(priv, "inferred_assertions")[0]["evidence"])[0]["shown_published_at"] == SHOWN


# (what the answer gives, the cause it is counted under); observation 2 of the call showed no time
CAUSE_CASES = [
    ({"evidence": []}, "no evidence"),
    ({"evidence": None}, "no evidence"),
    ({"evidence": [{"position": 3}]}, "evidence outside the call"),                 # another call has one: see the test
    ({"evidence": [{"position": 1}, {"position": 9}]}, "evidence outside the call"),
    ({"evidence": [{"position": 0}]}, "evidence outside the call"),
    ({"evidence": [{"position": True}]}, "evidence outside the call"),
    ({"evidence": [{"position": "1"}]}, "evidence outside the call"),
    ({"evidence": [{"url": "https://example.test/1"}]}, "evidence outside the call"),
    ({"evidence": ["https://example.test/1"]}, "evidence outside the call"),
    ({"status_word": "projected"}, "projected"),
    ({"status_word": "confirmed"}, "status word"),
    ({"status_word": "Likely"}, "status word"),
    ({"status_word": None}, "status word"),
    ({"side": "HOME"}, "side"),
    ({"side": None}, "side"),
    ({"name_printed": "  "}, "no name"),
    ({"name_printed": None}, "no name"),
    ({"confidence": 1.01}, "confidence"),
    ({"confidence": -0.1}, "confidence"),
    ({"confidence": True}, "confidence"),
    ({"confidence": "0.7"}, "confidence"),
    ({"confidence": None}, "confidence"),
    ({"confidence": float("nan")}, "confidence"),
    ({"evidence": [{"position": 1, "shown_published_at": "2026-12-22T18:00:01Z"}]}, "shown time differs"),
    ({"evidence": [{"position": 1, "shown_published_at": "2026-12-22T18:00:00"}]}, "shown time differs"),
    ({"evidence": [{"position": 1, "shown_published_at": "this morning"}]}, "shown time differs"),
    ({"evidence": [{"position": 1}, {"position": 2, "shown_published_at": SHOWN}]}, "shown time differs"),
]


@pytest.mark.parametrize("over, cause", CAUSE_CASES)
def test_each_refused_claim_is_counted_by_its_cause_and_writes_no_row(priv, engine, reg, over, cause):
    """Call c2 of the same store has a position 3; call c1's claim may not cite it."""
    w.write_manifest(engine, "c1", [obs(1), obs(2, shown_published_at=None)], facts())
    w.write_manifest(engine, "c2", [obs(1), obs(2), obs(3)], facts())
    before = rows(priv)
    assert write(engine, [claim(**over)], reg) == w.ClaimResult(0, Counter({cause: 1}))
    assert rows(priv) == before


def test_every_cause_has_its_case_and_the_first_that_applies_is_the_one_counted(priv, engine, reg):
    assert set(w.CAUSES) == {c for _o, c in CAUSE_CASES} | {"two answers for one side"}
    w.write_manifest(engine, "c1", [obs(1)], facts())
    wrong = {"evidence": [], "status_word": "projected", "side": "both", "name_printed": "", "confidence": 7}
    repair = [("evidence", [{"position": 5}], "evidence outside the call"),
              ("evidence", [{"position": 1, "shown_published_at": "never"}], "projected"),
              ("status_word", "sure", "status word"), ("status_word", "likely", "side"),
              ("side", "away", "no name"), ("name_printed", NAME, "confidence"),
              ("confidence", 0.5, "shown time differs")]
    c = claim(**wrong)
    seen = [write(engine, [c], reg).refused]
    for name, value, _cause in repair:
        c = replace(c, **{name: value})
        seen.append(write(engine, [c], reg).refused)
    assert seen == [Counter({x: 1}) for x in ["no evidence"] + [cause for _n, _v, cause in repair]]


@pytest.mark.parametrize("over, cause", CAUSE_CASES)
def test_check_claims_judges_an_answer_by_the_same_rule_with_no_store(over, cause):
    """The bench's use of it: its pages are any objects with .shown_published_at. The same cases as the store's test
    above, so the two can never part."""
    pages = {1: NS(shown_published_at=SHOWN), 2: NS(shown_published_at=None)}
    before = dict(pages)
    assert w.check_claims([claim(**over)], pages) == ([], Counter({cause: 1}))
    good = claim(side="away", evidence=[{"position": 2}, {"position": 1, "shown_published_at": SHOWN}, {"position": 2}])
    accepted, refused_ = w.check_claims(iter([claim(**over), good]), pages)
    assert refused_ == Counter({cause: 1}) and [c for c, _cited in accepted] == [good]
    assert accepted[0][1] == (pages[2], pages[1]), "the pages it cites, each once, in the order cited"
    assert pages == before


def test_check_claims_counts_every_claim_once_and_keeps_the_answers_order():
    pages = {1: NS(shown_published_at=SHOWN)}
    home, away = claim(), claim(side="away")
    assert w.check_claims([away, home], pages) == ([(away, (pages[1],)), (home, (pages[1],))], Counter())
    assert w.check_claims([home, home, away], pages) == ([(away, (pages[1],))],
                                                         Counter({"two answers for one side": 2}))
    assert w.check_claims([], pages) == ([], Counter())
    assert w.check_claims([home], {}) == ([], Counter({"evidence outside the call": 1}))


def test_two_answers_for_one_side_are_both_refused_and_the_other_side_stands(priv, engine, reg):
    w.write_manifest(engine, "c1", [obs()], facts())
    r = write(engine, [claim(), claim(name_printed="Orson Applewhite"), claim(side="away")], reg)
    assert r == w.ClaimResult(1, Counter({"two answers for one side": 2}))
    assert [a["side"] for a in table(priv, "inferred_assertions")] == ["away"]


def test_a_second_answer_refused_for_its_own_cause_still_makes_two(priv, engine, reg):
    w.write_manifest(engine, "c1", [obs()], facts())
    r = write(engine, [claim(evidence=[]), claim()], reg)
    assert r == w.ClaimResult(0, Counter({"no evidence": 1, "two answers for one side": 1}))


def test_an_answer_with_no_claim_writes_none(priv, engine, reg):
    w.write_manifest(engine, "c1", [obs()], facts())
    before = rows(priv)
    assert write(engine, [], reg) == w.ClaimResult(0, Counter())
    assert rows(priv) == before


@pytest.mark.parametrize("over, match", [
    ({"call_id": "c9"}, "no manifest in this store"),
    ({"call_id": ""}, "call's id"),
    ({"element": "nhl_other"}, "carries no element"),
    ({"register_path": "absent"}, "no register yet"),
    ({"lineage": LINEAGE + "x"}, "lineage given"),
    ({"model": "another-model"}, "lineage given"),              # the row's model and its lineage's are one
    ({"prompt_sha256": PAGE_WORDS}, "prompt_sha256"),
    ({"provider": ""}, "the provider"),
    ({"prompt_file": None}, "the prompt's file"),
    ({"fetched_at": "2026-12-22T20:15:00"}, "fetch time")])
def test_what_is_refused_outright_writes_nothing(priv, engine, reg, tmp_path, over, match):
    w.write_manifest(engine, "c1", [obs()], facts())
    before = rows(priv)
    if over.get("register_path"):
        over = {"register_path": tmp_path / "absent.json"}
    refused(lambda: write(engine, [claim()], reg, **over), match)
    assert rows(priv) == before


def test_a_lineage_whose_builder_is_not_the_manifests_is_refused(priv, engine, reg):
    """634 item 2(m): the builder's version of the call's own manifest is part of the lineage."""
    w.write_manifest(engine, "c1", [obs()], facts(builder_version="2.other"))
    before = rows(priv)
    refused(lambda: write(engine, [claim()], reg), "lineage given")
    assert rows(priv) == before


@pytest.mark.parametrize("over, match", [
    ({"provider_ids": None}, "provider ids"), ({"provider_ids": {}}, "provider ids"),
    ({"provider_ids": "501"}, "provider ids"), ({"provider_ids": {"api_hockey": None}}, "provider ids"),
    ({"provider_ids": {"nhl": "7", "api_hockey": " "}}, "provider ids"),
    ({"external_ids": '{"api_hockey":"501"}'}, "provider ids"),     # a JSON text would be stored as JSON of a text
    ({"provider_ids": {"api_hockey": float("nan")}}, "no JSON form"), ({"external_ids": {"x": {1}}}, "no JSON form")])
def test_a_claim_with_no_provider_ids_of_its_game_stops_the_write(priv, engine, reg, over, match):
    w.write_manifest(engine, "c1", [obs()], facts())
    before = rows(priv)
    refused(lambda: write(engine, [claim(), claim(side="away", **over)], reg), match)
    assert rows(priv) == before


def test_one_call_answers_once(priv, engine, reg):
    w.write_manifest(engine, "c1", [obs()], facts())
    assert write(engine, [claim()], reg).written == 1
    before = rows(priv)
    refused(lambda: write(engine, [claim(side="away")], reg), "already written")
    assert rows(priv) == before


def test_a_database_error_part_way_leaves_no_claim_and_says_no_name(priv, engine, reg):
    """One transaction: the home row, already inserted, goes back when the away row is refused by the database; the
    message carries SQLite's words, never the bound values SQLAlchemy would print."""
    w.write_manifest(engine, "c1", [obs()], facts())
    with sqlite3.connect(priv / SOURCE / "store.db") as con:
        con.execute("CREATE TRIGGER synthetic BEFORE INSERT ON inferred_assertions WHEN NEW.side = 'away' "
                    "BEGIN SELECT RAISE(ABORT, 'synthetic fault'); END")
    con.close()
    before = rows(priv)
    msg = refused(lambda: write(engine, [claim(), claim(side="away")], reg), "synthetic fault")
    assert "IntegrityError" in msg
    assert rows(priv) == before


def test_no_page_text_and_no_name_in_the_reprs(priv, engine, reg):
    w.write_manifest(engine, "c1", [obs()], facts())
    quoting = claim(status_word=NAME, evidence=[{"position": 1, "quote": PAGE_WORDS}])       # the model's own words
    shown = repr([obs(), claim(), quoting, facts(), write(engine, [claim()], reg)])
    assert "Quillfeather" not in shown and "goalie off the ice" not in shown
