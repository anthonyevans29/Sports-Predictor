"""THE KIND-PLUS-TIER PRECEDENCE TEST (inferred-layer PR 2; addendum 691 item 4(d): "the kind-plus-tier precedence test:
PR 2's, with the reader, the first code that selects by kind and tier"; addenda 375 item 2(a) and 634 item 2(l);
docs/specs/inferred-layer.md section 3.4). src/private/precedence.py, on synthetic rows with invented names.

Pins: an api fact is used over an inferred row, which comes back whole beside it; the api kinds' order; no choice in
silence among several; the refusals; a context note never selected; the row shape, on rows a real store gave."""
import itertools
import json
import os

import pytest
from sqlalchemy import select as sql_select

from src.private import precedence as pr
from src.private import schema as ps
from src.private import store as st
from src.private import writer as w

ELEMENT = "nhl_starting_goalie"
GAME = "api_hockey:501"
NAME = "Quillfeather"


def api(kind="projected_starter", **over):
    return {"tier": "api", "kind": kind, "side": "home", "provider_ids": {"api_hockey": "501"},
            "fetched_at": "2027-01-13T22:00:00Z", "attrs": {"player_name": f"A. {NAME}"}, **over}


def inferred(call_id="c1", **over):
    return {"tier": "inferred", "kind": "inferred_starter", "element": ELEMENT, "side": "home", "call_id": call_id,
            "provider_ids": '{"api_hockey":"501"}', "external_ids": '{"api_hockey":"501"}', "status_word": "stated",
            "confidence": 0.99, "fetched_at": "2027-01-13T21:00:00Z", "claim": f'{{"name_printed":"Ann {NAME}"}}',
            **over}


NOTE = inferred("n1", kind="context_note", element=None, side=None, fetched_at="2027-01-13T23:00:00Z")


def select(api_rows=(), inferred_rows=(), *, element=ELEMENT, game=GAME, side="home"):
    return pr.select(element, game, side, api_rows, inferred_rows)


def refused(match, *args, **kw):
    with pytest.raises(st.Refused, match=match) as e:
        select(*args, **kw)
    assert NAME not in str(e.value) and e.value.__cause__ is None


# --- The rule ---------------------------------------------------------------

@pytest.mark.parametrize("kind", pr.API_KINDS[ELEMENT])
def test_an_api_fact_is_used_over_an_inferred_row_and_the_inferred_row_is_still_there(kind):
    """375 item 2(a): "where an API fact exists for the same question the API fact is used and the inferred row stays as
    the record to be scored." The inferred row here is later, stated and all but certain, and names another goalie."""
    fact, claim = api(kind), inferred(fetched_at="2027-01-13T23:59:59Z", confidence=1.0)
    kept = dict(claim)
    got = select([fact], [claim])
    assert got.tier == "api" and got.row is fact
    assert got.also_inferred == (claim,) and claim == kept


def test_with_no_api_fact_the_inferred_row_is_used_and_says_its_tier():
    claim = inferred()
    got = select([], [claim])
    assert got.tier == "inferred" and got.row is claim and got.also_inferred == ()


def test_no_row_is_no_answer():
    assert select() is None
    assert select([], [NOTE]) is None


def test_an_api_kind_that_answers_another_question_does_not_win():
    claim = inferred()
    others = [api(k) for k in ps.API_KINDS if k not in pr.API_KINDS[ELEMENT]]
    assert others and select(others, [claim]).row is claim


@pytest.mark.parametrize("over", [
    {"side": "away"}, {"provider_ids": {"api_hockey": "502"}}, {"provider_ids": {"api_hockey": "5010"}},
])
def test_an_api_fact_of_another_game_or_side_does_not_win(over):
    claim = inferred()
    assert select([api(**over)], [claim]).row is claim


def test_an_inferred_row_of_another_question_is_no_part_of_the_answer():
    mine = inferred()
    others = [inferred("c2", side="away"), inferred("c3", element="another_element"),
              inferred("c4", provider_ids='{"api_hockey":"502"}', external_ids=None)]
    assert select([], [*others, mine]) == pr.Selected("inferred", mine, ())
    assert select([api()], others).also_inferred == ()


def test_a_context_note_is_never_selected_nor_listed():
    """375 item 2(c): a context note is "never scored, never a model input"."""
    mine = inferred()
    assert select([], [NOTE, mine]) == pr.Selected("inferred", mine, ())
    assert select([api()], [NOTE, mine]).also_inferred == (mine,)
    # nor one that carries this very question
    assert select([], [{**NOTE, "element": ELEMENT, "side": "home"}]) is None


# --- Several rows for one question ------------------------------------------

def test_of_several_inferred_rows_the_latest_is_used_and_the_rest_are_listed():
    old, mid = inferred("c1", fetched_at="2027-01-13T13:00:00Z"), inferred("c2", fetched_at="2027-01-13T21:00:00Z")
    new = inferred("c3", fetched_at="2027-01-13T22:30:00Z")
    for order in itertools.permutations((old, mid, new)):
        assert select([], order) == pr.Selected("inferred", new, (mid, old))
        assert select([api()], order).also_inferred == (new, mid, old)


def test_two_inferred_rows_of_one_second_are_ordered_the_same_way_every_time():
    a, b = inferred("c1"), inferred("c2")
    assert select([], [a, b]) == select([], [b, a]) == pr.Selected("inferred", b, (a,))


def test_the_latest_is_read_as_a_time_not_as_text():
    late = inferred("c1", fetched_at="2027-01-13T20:00:00-05:00")                  # 01:00Z on the 14th
    assert select([], [inferred("c2", fetched_at="2027-01-13T23:00:00Z"), late]).row is late


def test_the_strongest_api_kind_is_used_then_its_latest_fetch():
    eventual, confirmed = api("eventual_starter"), api("confirmed_starter", fetched_at="2027-01-13T23:00:00Z")
    old, new = api(fetched_at="2027-01-13T22:00:00Z"), api(fetched_at="2027-01-13T23:30:00Z")
    for order in itertools.permutations((eventual, confirmed, old, new)):
        assert select(order).row is eventual
    assert select([old, new, confirmed]).row is confirmed
    assert select([new, old]).row is new and select([old, new]).row is new


def test_two_api_rows_of_one_kind_and_fetch_are_refused_never_chosen_between():
    """A side that used two goalies: the landing feed writes one eventual_starter row for each."""
    refused("2 eventual_starter rows of one fetch time", [api("eventual_starter"), api("eventual_starter"), api()],
            [inferred()])
    assert select([api("eventual_starter"), api("eventual_starter", side="away")]).tier == "api"


# --- The refusals -----------------------------------------------------------

@pytest.mark.parametrize("api_rows,inferred_rows", [
    ([api("inferred_starter")], []),                               # tier api, an inferred kind
    ([api("context_note")], []),
    ([], [inferred(kind="projected_starter")]),                    # tier inferred, an api kind (spec 3.4)
    ([], [inferred(kind="no such kind")]),
    ([inferred()], []),                                            # agreeing with itself, in the wrong list
    ([], [api()]),
    ([api(tier=None)], []),
    ([], [{k: v for k, v in inferred().items() if k != "tier"}]),
])
def test_a_row_whose_tier_and_kind_disagree_is_refused(api_rows, inferred_rows):
    refused("a row handed as tier", api_rows, inferred_rows)


def test_a_bad_row_is_refused_whatever_question_it_answers_and_whatever_wins():
    refused("a row handed as tier inferred", [api()], [inferred(kind="projected_starter", side="away")])


def test_a_row_that_cannot_be_placed_is_refused_never_passed_over():
    """An api fact with no side, or with the league's id alone, would otherwise lose to the inferred row unseen."""
    refused("names no side", [api(side=None)], [inferred()])
    refused("names no side", [{k: v for k, v in api().items() if k != "side"}], [inferred()])
    refused("no api_hockey id", [api(provider_ids={"nhl": "2026020650"})], [inferred()])
    refused("no api_hockey id", [api(provider_ids=None)], [inferred()])
    refused("no api_hockey id", [api(provider_ids={"api_hockey": " "})], [inferred()])
    refused("more than one api_hockey id", [api(external_ids={"api_hockey": "502"})], [inferred()])
    refused("not JSON", [], [inferred(provider_ids=f"{{{NAME}")])
    refused("not an object", [], [inferred(provider_ids=f'["{NAME}"]')])
    for bad in (None, "2027-01-13T22:00:00", NAME):                               # no time, no offset, not a time
        refused("fetch time", [api(fetched_at=bad)], [inferred()])
        refused("fetch time", [], [inferred(fetched_at=bad)])


def test_a_question_that_is_not_one_is_refused():
    refused("no api kind is written", element="another_element")
    for game in ("501", "", ":501", "api_hockey:"):
        refused("a question is one game", game=game)
    refused("a question is one game", side="both")


# --- The row shape ----------------------------------------------------------

def test_a_match_is_found_by_either_column_as_an_object_or_as_the_stored_json():
    for ids in ({"provider_ids": {"nhl": "2026020650"}, "external_ids": {"api_hockey": 501}},
                {"provider_ids": '{"api_hockey": "501"}', "external_ids": None},
                {"provider_ids": {"api_hockey": " 501 "}, "external_ids": {"api_hockey": ""}},
                {"provider_ids": {"api_hockey": "501"}, "external_ids": '{"api_hockey":"501","kept":"x"}'}):
        assert select([api(**ids)], [inferred()]).tier == "api"


def test_the_kinds_are_the_stores_own():
    """Checked against schema.py's copy: every api kind named here is in it, none of them is an inferred kind."""
    for kinds in pr.API_KINDS.values():
        assert kinds and set(kinds) <= set(ps.API_KINDS) and not set(kinds) & set(ps.INFERRED_KINDS)
    assert pr.API_KINDS == {ELEMENT: ("eventual_starter", "confirmed_starter", "projected_starter")}
    assert pr.INFERRED_KIND == "inferred_starter" and pr.INFERRED_KIND in ps.INFERRED_KINDS


def test_no_goalies_name_is_in_the_answers_repr():
    assert NAME not in repr(select([api()], [inferred()])) and NAME not in repr(select([], [inferred()]))


def test_a_claim_as_its_store_gives_it_is_the_shape_that_is_read(tmp_path, monkeypatch):
    """A claim written by the writer and read back column by column goes in as it is, and choosing changes no row."""
    common = st._hosting("sp_common")                                              # no host.env and no .env is read
    monkeypatch.setattr(common, "HOST_ENV", tmp_path / "no-host.env")
    monkeypatch.setattr(common, "_DOTENV_CACHE", {})
    monkeypatch.setenv("SP_BACKUP_DIR", str(tmp_path / "backups"))
    monkeypatch.delenv(st.HELD_ENV, raising=False)
    root = tmp_path / "private"
    root.mkdir()
    os.chmod(root, 0o700)
    st.init_store("example_news", "inferred", root=root)
    register = tmp_path / "register.json"
    register.write_text(json.dumps({"version": 1, "elements": {ELEMENT: {"sample": 30, "margin": 0.1}}}))
    engine = st.engine_for(root / "example_news" / "store.db")
    stamp, sha = "2027-01-13T21:00:00Z", "c" * 64
    w.write_manifest(engine, "c1", [w.ObservationIn(
        "A page.", "https://example.test/1", sha, f"example_news/payloads/2027-01-13/{sha}.html", "1.trim", stamp, None,
        None)], w.FactsIn("71", "72", "2027-01-14T00:00:00Z", 512, "b" * 64, "1.builder"))
    done = w.write_claims(
        engine, "c1", [w.ClaimIn("home", "likely", f"Ann {NAME}", f"A. {NAME}", 0.7,
                                 [{"position": 1, "shown_published_at": None}], {"api_hockey": "501"},
                                 {"api_hockey": "501"})],
        element=ELEMENT, provider="example", model="example-model-1", prompt_file="prompts/example/v1.md",
        prompt_sha256="d" * 64, fetched_at=stamp, register_path=register,
        lineage=w.lineage(ELEMENT, "example_news", "example-model-1", "d" * 64, "1.builder"))
    assert done.written == 1

    def stored():
        with engine.connect() as c:
            return [dict(r._mapping) for r in c.execute(sql_select(ps.inferred_assertions))]
    row, = stored()
    assert isinstance(row["provider_ids"], str)                                   # JSON text, as the column keeps it
    assert select([], [row]) == pr.Selected("inferred", row, ())
    assert select([api()], [row]) == pr.Selected("api", api(), (row,))
    assert stored() == [row]
    engine.dispose()
