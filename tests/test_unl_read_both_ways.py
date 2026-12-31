"""intl-elo-v2's confirmation read BOTH WAYS and the UNL provenance receipt (#336; ARCHITECT 2026-10-23, addenda 159
item 2, 160 item 3 and 161 item 2; 2026-11-19, addenda 427 item 3 and 429 item 1; 2026-12-31, addendum 857 item 1(i)).

857 item 1(i): "The stored side of the read both ways is the flag column of a copy made before --apply, never a flag
computed again from the stored country."

Everything here is invented: the countries, the grounds and their ids, the ruled lines, the games (841 item 5(c)). The
database is a throwaway file of its own; between the two copies the real `intl-venue-override --apply` runs on it. The
registry is a file under tmp_path, or a stand-in: the real one is never written."""
import json
import math
import sqlite3
from dataclasses import replace
from datetime import datetime, timedelta
from pathlib import Path

import pytest
from click.testing import CliRunner
from sqlalchemy import select

from src.ingestion import intl_venues as iv
from src.walters import intl_both_ways as bw
from src.walters import intl_elo as ie
from src.walters import intl_provenance as ip
from src.walters import intl_shadow as us
from src.walters import registry as reg

NOW = datetime(2096, 3, 1)
ENTRY = {"id": "intl-elo-v2", "status": "confirming",
         "run": {"result": {"fit_c_mult": 1.5, "fit_k_mult": 2.0}},
         "verdict": {"verdict": "PASS", "at": "2096-01-01T00:00:00Z"},
         "confirmation_plan": {"n_games": 3, "metric": "log_loss", "bar": 1.0986, "must_beat_reference": True,
                               "reference": "naive - 0.010"}}
LINE = {"venue_id": 990001, "country": "Alba", "addendum": 901, "ruled": "2095-01-08", "basis": "ruled by name and "
        "city"}
# key: (home, away, kickoff, home goals, away goals, venue id, the provider's country, the flag before --apply)
GAMES = {
    "t1": ("Alba", "Borduria", datetime(2019, 6, 1), 0, 1, 990001, "Syldavia", True),        # the ruled ground
    "t2": ("Borduria", "Ruritania", datetime(2019, 6, 2), 2, 0, 990011, "Borduria", False),
    "t3": ("Ruritania", "Syldavia", datetime(2019, 6, 3), 1, 1, 990012, "Elsewhere", True),  # neutral on both sides
    "t4": ("Syldavia", "Alba", datetime(2019, 6, 4), 1, 1, 990013, "Syldavia", False),
    "t5": ("Alba", "Ruritania", datetime(2020, 6, 1), 3, 0, 990001, "Syldavia", True),
    "c1": ("Alba", "Syldavia", datetime(2096, 2, 1, 18), 2, 1, 990001, "Syldavia", True),
    "c2": ("Borduria", "Ruritania", datetime(2096, 2, 2, 18), 0, 0, 990011, "Borduria", False),
    "c3": ("Ruritania", "Alba", datetime(2096, 2, 3, 18), 1, 2, 990012, "Elsewhere", True),
    "x1": ("Alba", "Borduria", datetime(2096, 2, 10, 18), 1, 0, 990001, "Syldavia", True),   # after the cohort
}
COHORT = ("c1", "c2", "c3")
MOVED = ("t1", "t5", "c1")                                          # what --apply changes, of the games the read uses


@pytest.fixture
def world(tmp_path, monkeypatch):
    from sqlalchemy import create_engine
    from sqlalchemy.orm import sessionmaker

    import src.db.database as db
    from src.db.schema import Competition, IntlMatchVenue, Match, MatchStatus, Sport, Team

    table = tmp_path / "lines.json"
    table.write_text(json.dumps({"lines": [LINE]}))
    monkeypatch.setattr(iv, "LINES_PATH", table)
    f = tmp_path / "store.db"
    eng = create_engine(f"sqlite:///{f}", future=True)
    monkeypatch.setattr(db, "_engine", eng)
    monkeypatch.setattr(db, "SessionLocal", sessionmaker(bind=eng, autoflush=False, future=True,
                                                         expire_on_commit=False))
    db.init_db()
    ids = {}
    with db.session_scope() as s:
        unl = Competition(sport=Sport.SOCCER, code="UNL", name="UNL", area="I", type="INTL")
        t = {a: Team(sport=Sport.SOCCER, name=f"{a} XI", area=a) for a in ("Alba", "Borduria", "Ruritania", "Syldavia")}
        s.add_all([unl, *t.values()])
        s.flush()
        for key, (home, away, when, hg, ag, vid, vc, flag) in GAMES.items():
            m = Match(sport=Sport.SOCCER, competition_id=unl.id, season="2095/96" if when.year > 2090 else "2018/19",
                      utc_date=when, status=MatchStatus.FINISHED, status_raw="FT", home_team_id=t[home].id,
                      away_team_id=t[away].id, home_score=hg, away_score=ag)
            s.add(m)
            s.flush()
            ids[key] = m.id
            s.add(IntlMatchVenue(match_id=m.id, venue_id=vid, venue_country=vc, home_country=home, neutral_v3=flag,
                                 rule=iv.NEUTRAL_V3_RULE, derived_at=datetime(2095, 1, 1)))
    vd = tmp_path / "venues"
    (vd / "by_id").mkdir(parents=True)
    for country in ("Alba", "Borduria", "Ruritania", "Syldavia"):
        (vd / f"venues_{country.lower()}.json").write_text(json.dumps({"response": []}))
    for vid, country in ((990011, "Borduria"), (990012, "Elsewhere"), (990013, "Syldavia")):
        (vd / "by_id" / f"venue_id_{vid}.json").write_text(json.dumps(
            {"response": [{"id": vid, "name": "Ground", "city": "Town", "country": country}]}))
    cohort = [ids[k] for k in COHORT]
    monkeypatch.setattr(us, "utc_now_naive", lambda: NOW)
    w = type("World", (), {})()
    w.ids, w.store, w.vd, w.table, w.cohort, w.tmp = ids, f, vd, table, cohort, tmp_path
    w.ledger, w.ids_dir = _registry(monkeypatch, tmp_path, cohort)
    yield w
    eng.dispose()


def _registry(monkeypatch, tmp_path, cohort):
    ids_dir = tmp_path / "registry" / "ids"
    ids_dir.mkdir(parents=True)
    (ids_dir / "intl-elo-v2.cohort.txt").write_text("\n".join(map(str, cohort)) + "\n")
    ledger = tmp_path / "registry" / "experiments.json"
    ledger.write_text(json.dumps([{**ENTRY, "confirmation_cohort": {
        "n": 3, "ids_sha256": reg._ids_sha(cohort), "ids_file": "docs/registry/ids/intl-elo-v2.cohort.txt"}}]) + "\n")
    get0, record0 = reg.get, reg.record_confirmation
    monkeypatch.setattr(reg, "get", lambda eid, path=None: get0(eid, path=str(ledger)))
    monkeypatch.setattr(reg, "IDS_DIR", str(ids_dir))
    monkeypatch.setattr(reg, "record_confirmation",
                        lambda *a, **k: record0(*a, path=str(ledger), ids_dir=str(ids_dir), **k))
    return ledger, ids_dir


def _copy(w, name) -> Path:
    """A .backup-API copy of the throwaway store."""
    dst = w.tmp / f"{name}.db"
    a, b = sqlite3.connect(str(w.store)), sqlite3.connect(str(dst))
    try:
        a.backup(b)
    finally:
        b.close()
        a.close()
    return dst


def _apply(w):
    r = iv.rederive(apply=True, cohort_ids=set(w.cohort), venues_dir=str(w.vd))
    assert r["applied"]
    return r


def _edit(mid, table="venue", **kv):
    from src.db.database import session_scope
    from src.db.schema import IntlMatchVenue, Match
    with session_scope() as s:
        row = s.get(IntlMatchVenue if table == "venue" else Match, mid)
        for k, v in kv.items():
            setattr(row, k, v)


def _games(path=None):
    from src.db.database import session_scope
    from src.walters import mlb_pitchers_gate as mp
    with (mp.readonly_session(path) if path else session_scope()) as s:
        games, _ = ie.load(s, rule="v3")
        s.rollback()
    return games


def _side(w, path=None):
    """The --before copy's side, of a copy or of the store as it stands."""
    from src.db.database import session_scope
    from src.walters import mlb_pitchers_gate as mp
    with (mp.readonly_session(path) if path else session_scope()) as s:
        return bw.before_side(s, str(w.vd), None)


def _read(w, before):
    return us.confirmation_read(now=NOW, before=before, venues_dir=str(w.vd))


def _confirm(w, *args):
    return CliRunner().invoke(__import__("cli").cli, ["intl-elo-confirm", "--venues-dir", str(w.vd), *map(str, args)])


def _by_hand(games, scored, flags=None):
    """The frozen method written out again, on the games' own flags or on others: (log-loss, naive, prices by id)."""
    if flags:
        games = [replace(g, neutral=flags.get(g.id, g.neutral)) for g in games]
    train = [g for g in games if g.kickoff.year in (2019, 2020)]
    home, neutral = [g for g in train if not g.neutral], [g for g in train if g.neutral]
    rates = {o: sum(g.outcome == o for g in home) / len(home) for o in "HDA"}
    d = sum(g.outcome == "D" for g in neutral) / len(neutral)
    apart = {"H": (1 - d) / 2, "D": d, "A": (1 - d) / 2}
    m = ie.IntlElo(mu=sum(g.hg + g.ag for g in train) / (2 * len(train)), c_mult=1.5, k_mult=2.0)
    ll = naive = 0.0
    prices = {}
    for g in games:
        if g.id in scored:
            prices[g.id] = dict(zip("HDA", m.probs(g)))
            ll -= math.log(prices[g.id][g.outcome])
            naive -= math.log(max((apart if g.neutral else rates)[g.outcome], 1e-12))
        m.update(g)
    return ll / len(scored), naive / len(scored), prices


# ---- the read both ways ----------------------------------------------------------------------------------------------

def test_each_line_is_the_frozen_method_on_its_own_flags_the_naive_rates_included(world):
    w = world
    before, games0 = _side(w), _games()
    r = _apply(w)
    assert {x["match_id"]: (x["before"], x["after"]) for x in r["flag_changed"]} == {
        w.ids[k]: (True, False) for k in (*MOVED, "x1")}
    got = _read(w, before)
    b, after = got["both"], _games()
    ll, naive, prices = _by_hand(after, w.cohort)
    ll0, naive0, prices0 = _by_hand(games0, w.cohort)
    assert ll != pytest.approx(ll0) and naive != pytest.approx(naive0)
    assert b["corrected"]["log_loss"] == pytest.approx(ll) and b["corrected"]["naive_log_loss"] == pytest.approx(naive)
    assert b["stored"]["log_loss"] == pytest.approx(ll0) and b["stored"]["naive_log_loss"] == pytest.approx(naive0)
    for x in (b["corrected"], b["stored"]):
        assert x["reference_log_loss"] == pytest.approx(x["naive_log_loss"] - 0.010) and x["n"] == 3
    assert (b["corrected"]["train_home"], b["corrected"]["train_neutral"]) == (4, 1)
    assert (b["stored"]["train_home"], b["stored"]["train_neutral"]) == (2, 3)
    off = {i: max(abs(prices[i][o] - prices0[i][o]) for o in "HDA") for i in w.cohort}
    most = max(off, key=off.get)
    assert b["priced_differently"] == sum(v > 0 for v in off.values()) == 3 and b["priced_of"] == 3
    assert b["largest"] == (pytest.approx(off[most]), -most)
    assert b["moved"] == {("neutral", "home"): 3} and b["moved_cohort"] == [w.ids["c1"]] and b["apart"] == []
    assert b["used"] == 8 and bw.refusal(b) is None                      # x1 kicked off after the last cohort fixture


def test_the_corrected_line_is_the_reads_own_and_nothing_else_of_the_read_changes(world):
    w = world
    before = _side(w)
    _apply(w)
    plain, both = us.confirmation_read(now=NOW), _read(w, before)
    b = both.pop("both")
    assert both == plain and "both" not in plain
    assert [b["corrected"][k] for k in ("log_loss", "naive_log_loss", "reference_log_loss")] == [
        plain[k] for k in ("log_loss", "naive_log_loss", "reference_log_loss")]


def test_the_stored_side_is_the_copys_flag_column_never_the_stored_country(world):
    """857 item 1(i). On the copy c2's flag says neutral while its stored countries say home: the column is what the
    stored line is read on; the copy's countries, rule and table are not asked."""
    w = world
    _edit(w.ids["c2"], neutral_v3=True)
    before = _side(w)
    _edit(w.ids["c2"], neutral_v3=False)
    _apply(w)
    b = _read(w, before)["both"]
    ll0, naive0, _ = _by_hand(_games(), w.cohort, {w.ids[k]: True for k in ("t1", "t5", "c1", "c2")})
    assert b["stored"]["log_loss"] == pytest.approx(ll0) and b["stored"]["naive_log_loss"] == pytest.approx(naive0)
    assert b["moved_cohort"] == sorted([w.ids["c1"], w.ids["c2"]])


def test_both_lines_use_the_read_stores_games_and_a_difference_beyond_the_flags_is_named(world):
    """The flag is the only thing that differs between the two lines. Named: a score that was corrected in between, a
    game that one of the two lacks, and one whose kickoff left the games the read walks. Not named: a game that the
    read never reaches on either, one at the last fixture's own kickoff but after it in the walk among them."""
    w = world
    before = _side(w)
    games = {g.id: g for g in before["games"]}
    one, end = games[w.ids["t2"]], games[w.ids["c3"]].kickoff
    del games[w.ids["t4"]]
    games[one.id] = replace(one, hg=5)
    games[w.ids["x1"]] = replace(games[w.ids["x1"]], kickoff=datetime(2096, 2, 1, 12))     # after c3 where it is read
    for i, at in ((777_777, datetime(2019, 7, 1)), (777_778, NOW), (777_779, end)):
        games[i] = replace(one, id=i, kickoff=at)
    before["games"] = list(games.values())
    _apply(w)
    b = _read(w, before)["both"]
    assert b["apart"] == sorted([w.ids["t2"], w.ids["t4"], w.ids["x1"], 777_777])
    ll0, naive0, _ = _by_hand(_games(), w.cohort, {w.ids[k]: True for k in MOVED})
    assert b["stored"]["log_loss"] == pytest.approx(ll0) and b["stored"]["naive_log_loss"] == pytest.approx(naive0)
    assert any(x.startswith("    TO THE ARCHITECT: the two stores differ in more than the flags at 4 of the games up "
                            "to the last cohort fixture") for x in bw.lines(b, 3, 1.0986))


def test_the_column_counts_whatever_else_the_copy_knows_of_the_game(world):
    """c3 is played between the two copies: its flag stood on the --before copy, and is no change. A game with no venue
    row there is unknown, as the read itself takes it."""
    from src.db.database import session_scope
    from src.db.schema import IntlMatchVenue, MatchStatus
    w = world
    _edit(w.ids["c3"], "match", status=MatchStatus.SCHEDULED, status_raw="NS", home_score=None, away_score=None)
    with session_scope() as s:
        row = s.get(IntlMatchVenue, w.ids["t3"])
        kept = {k: getattr(row, k) for k in ("venue_id", "venue_country", "home_country", "neutral_v3", "rule")}
        s.delete(row)
    before = _side(w)
    _edit(w.ids["c3"], "match", status=MatchStatus.FINISHED, status_raw="FT", home_score=1, away_score=2)
    with session_scope() as s:
        s.add(IntlMatchVenue(match_id=w.ids["t3"], **kept))
    _apply(w)
    b = _read(w, before)["both"]
    assert b["moved"] == {("neutral", "home"): 3, ("unknown", "neutral"): 1} and b["moved_cohort"] == [w.ids["c1"]]
    ll0, naive0, _ = _by_hand(_games(), w.cohort, {**{w.ids[k]: True for k in MOVED}, w.ids["t3"]: None})
    assert b["stored"]["log_loss"] == pytest.approx(ll0) and b["stored"]["naive_log_loss"] == pytest.approx(naive0)
    assert b["apart"] == [w.ids["c3"]]


@pytest.mark.parametrize("change", [{"home_score": 1}, {"away_score": 4}, {"utc_date": datetime(2019, 6, 2, 1)}])
def test_each_part_of_a_game_but_its_flag_is_compared(world, change):
    w = world
    before = _side(w)
    _edit(w.ids["t2"], "match", **change)
    b = _read(w, before)["both"]
    assert b["apart"] == [w.ids["t2"]]


def test_the_guard_reads_only_the_games_the_read_uses(world):
    """429 item 1(d). x1 is after the last cohort fixture: a flag there prices nothing in this read."""
    w = world
    before = _side(w)
    _apply(w)
    _edit(w.ids["x1"], neutral_v3=True)
    b = _read(w, before)["both"]
    assert bw.refusal(b) is None and sum(b["moved"].values()) == 3
    _edit(w.ids["t4"], neutral_v3=True)                                   # a training game's flag is not the table's
    b = _read(w, before)["both"]
    assert b["not_applied"] == [w.ids["t4"]] and f"({w.ids['t4']})" in bw.refusal(b)


def test_a_ground_not_asked_and_a_missing_country_answer_are_not_the_ruled_flags(world):
    """Which ids name different grounds (480 item 1(d)) is read from every home country's answer: one that is missing
    is named, wherever that country's games stand."""
    w = world
    before = _side(w)
    _apply(w)
    (w.vd / "by_id" / "venue_id_990013.json").unlink()
    b = _read(w, before)["both"]
    assert b["not_asked"] == [w.ids["t4"]] and b["not_applied"] == []
    assert bw.refusal(b) == (f"1 of the games the read uses stand at a ground with no line and no by-id answer kept "
                             f"here ({w.ids['t4']})")
    (w.vd / "venues_ruritania.json").unlink()
    b = _read(w, before)["both"]
    assert b["unsaved"] == ["Ruritania"]
    assert "; no saved country answer (venues_<country>.json) under --venues-dir for Ruritania: which" in bw.refusal(b)
    _edit(w.ids["x1"], home_country="Farland")                            # one game, after the cohort
    assert _read(w, before)["both"]["unsaved"] == ["Farland", "Ruritania"]


def test_a_used_game_with_no_venue_row_is_not_the_tables(world):
    """The re-derivation reads rows alone, so it cannot see one; a row that names no ground is unknown as ruled, and
    refuses nothing."""
    from src.db.database import session_scope
    from src.db.schema import IntlMatchVenue
    w = world
    before = _side(w)
    _apply(w)
    _edit(w.ids["t4"], venue_id=None, venue_country=None, neutral_v3=None)
    with session_scope() as s:
        s.delete(s.get(IntlMatchVenue, w.ids["x1"]))                      # after the cohort: not the read's
    b = _read(w, before)["both"]
    assert b["no_row"] == [] and bw.refusal(b) is None
    with session_scope() as s:
        s.delete(s.get(IntlMatchVenue, w.ids["c2"]))
    b = _read(w, before)["both"]
    assert b["no_row"] == [w.ids["c2"]]
    assert bw.refusal(b) == (f"1 of the games the read uses have no venue row on this store ({w.ids['c2']}): "
                             "`intl-venue-sync` has never read their ground")


def test_a_before_copy_with_nothing_left_to_write_was_not_made_before_apply(world):
    """857 item 1(i): "a copy made before --apply". A flag that --apply leaves as it is still gets the line's rule, so
    a copy made before it always has something left to write at a ruled ground."""
    w = world
    for k in (*MOVED, "x1"):
        _edit(w.ids[k], neutral_v3=False)                                 # the flags right already, the rules not
    before = _side(w)
    _apply(w)
    b = _read(w, before)["both"]
    assert sum(b["moved"].values()) == 0 and b["was_pending"] == 3 and bw.refusal(b) is None
    after = _side(w)
    after["ruled"]["pending"].append(w.ids["x1"])                         # after the cohort: not the read's
    assert bw.refusal(_read(w, after)["both"]) == (
        "on the --before copy the ruled table has nothing left to write for the games the read uses: it was made after "
        "`intl-venue-override --apply`, or --apply changes none of those games (then to the architect)")


def test_a_before_copy_made_between_two_applies_is_named_to_the_architect(world):
    """A line is ruled after a first --apply: the copy taken then has that line left to write, and the first one's
    corrections in its flag column already. A game not asked, and one the table wrote before its kickoff, are not
    counted."""
    w = world
    assert _read(w, _side(w))["both"]["late"] == []
    _apply(w)
    _edit(w.ids["x1"], derived_at=datetime(2097, 1, 1))                   # after the cohort: not the read's
    _edit(w.ids["c1"], derived_at=datetime(2096, 1, 31))
    _edit(w.ids["t2"], rule=f"{iv.RULED_TAG}: {iv.NOT_ASKED}", derived_at=datetime(2097, 1, 1))
    two = {**LINE, "venue_id": 990013, "country": "Alba", "addendum": 902}
    w.table.write_text(json.dumps({"lines": [LINE, two]}))
    between = _side(w)
    _apply(w)
    b = _read(w, between)["both"]
    assert bw.refusal(b) is None and b["moved"] == {("home", "neutral"): 1} and b["late"] == [w.ids["t1"], w.ids["t5"]]
    assert ("    TO THE ARCHITECT: on the --before copy the ruled table had already written 2 of the games the read "
            f"uses after their kickoff ({w.ids['t1']}, {w.ids['t5']}): was that copy made after an "
            "`intl-venue-override --apply`?") in bw.lines(b, 3, 1.0986)


def test_the_lines_print_each_line_whole(world):
    w = world
    before = _side(w)
    _apply(w)
    r = _read(w, before)
    b = r["both"]
    text = bw.lines(b, r["n_games"], r["bar"])

    def whole(x, home, neutral):
        return (f"3/3 labelled · log-loss {x['log_loss']:.4f} · naive {x['naive_log_loss']:.4f} · reference (naive − "
                f"0.010) {x['reference_log_loss']:.4f} · bar 1.0986 · naive rates: home H/D/A {home} training games, "
                f"neutral H/D/A {neutral}")
    assert text == [
        "  BOTH WAYS (160 item 3; 429 item 1(a); 857 item 1(i)): each line on its own flags throughout, its naive "
        "rates included; the verdict and --record stand on the corrected flags",
        "    corrected flags (neutral_v3 as stored where the read runs): "
        + whole(b["corrected"], "0.5000/0.2500/0.2500 from 4", "0.0000/1.0000/0.0000 from 1"),
        "    stored flags (neutral_v3 as stored on the --before copy): "
        + whole(b["stored"], "0.5000/0.5000/0.0000 from 2", "0.3333/0.3333/0.3333 from 3"),
        f"    cohort fixtures priced differently: 3 of 3 · largest single difference in a probability: "
        f"{b['largest'][0]:.6f} (fixture {-b['largest'][1]})",
        f"    flags that differ between the two, over the 8 games the read uses: 3 (neutral -> home 3) · cohort "
        f"fixtures among them 1 ({w.ids['c1']})",
        "    the ruled venue table (1 line(s)): every flag the read uses is the one it gives"]


def test_two_copies_with_the_same_flags_say_so(world):
    w = world
    _apply(w)
    b = _read(w, _side(w))["both"]
    text = bw.lines(b, 3, 1.0986)
    assert "    cohort fixtures priced differently: 0 of 3 · largest single difference in a probability: none" in text
    assert "    flags that differ between the two, over the 8 games the read uses: 0: the two lines are one" in text
    assert text[-1].startswith("    the ruled venue table (1 line(s)): --record REFUSES: on the --before copy")


def test_an_unlabelled_cohort_prints_the_rates_and_no_figure(world, monkeypatch):
    w = world
    before = _side(w)
    _apply(w)
    monkeypatch.setattr(us, "_labelled", lambda cohort_ids, games: set())
    b = _read(w, before)["both"]
    text = bw.lines(b, 3, 1.0986)
    assert "0/3 labelled · naive rates: home H/D/A 0.5000/0.2500/0.2500 from 4 training games" in text[1]
    assert "log-loss" not in text[1] + text[2] and b["used"] == 9


# ---- the command -----------------------------------------------------------------------------------------------------

def test_the_command_reads_two_copies_and_records_the_corrected_line(world):
    w = world
    old = _copy(w, "before")
    _apply(w)
    new = _copy(w, "after")
    shas = us.copy_sha256(old), us.copy_sha256(new)
    out = _confirm(w, "--db", new, "--before", old)
    assert out.exit_code == 0, out.output
    L = out.output.splitlines()
    assert L[0] == (f"--before {old} · sha256 {shas[0]} · a .backup copy, opened mode=ro&immutable=1 (the stored "
                    "side)")
    assert L[1] == (f"--db {new} · sha256 {shas[1]} · a .backup copy, opened mode=ro&immutable=1 (the app's database "
                    "is not read)")
    r = _read(w, _side(w, old))
    assert L[4:] == bw.lines(r["both"], 3, 1.0986)
    rec = _confirm(w, "--db", new, "--before", old, "--record", "--ruling", "ARCHITECT: a test")
    assert rec.exit_code == 0 and rec.output.startswith(out.output) and "  RECORDED: " in rec.output
    got = json.loads(w.ledger.read_text())[0]["confirmation"]["result"]
    assert got == {"log_loss": r["log_loss"], "naive_log_loss": r["naive_log_loss"],
                   "reference_log_loss": r["reference_log_loss"], "first_game_at": "2096-02-01T18:00:00Z"}
    assert got["log_loss"] == r["both"]["corrected"]["log_loss"] != r["both"]["stored"]["log_loss"]
    assert (us.copy_sha256(old), us.copy_sha256(new)) == shas and not us.copy_sidecars(old) + us.copy_sidecars(new)


def test_without_db_the_corrected_side_is_the_apps_own_store(world):
    w = world
    old = _copy(w, "before")
    _apply(w)
    new = _copy(w, "after")
    a, b = _confirm(w, "--before", old), _confirm(w, "--before", old, "--db", new)
    assert a.exit_code == b.exit_code == 0
    assert a.output.splitlines()[1:] == b.output.splitlines()[2:]


def test_the_answers_kept_elsewhere_are_read_for_both_copies_and_an_unknown_ground_is_no_home_flag(world):
    """The laptop keeps the by-id answers outside --venues-dir. No line here, so 480 item 1(b)'s condition alone moves
    a flag: c2's ground is served under another country, and reads unknown. It is priced as home is, and is counted."""
    w = world
    w.table.write_text(json.dumps({"lines": []}))
    kept = w.tmp / "kept"
    (w.vd / "by_id").rename(kept)
    for vid, country in ((990001, "Syldavia"), (990011, "Elsewhere")):
        (kept / f"venue_id_{vid}.json").write_text(json.dumps(
            {"response": [{"id": vid, "name": "Ground", "city": "Town", "country": country}]}))
    old = _copy(w, "before")
    assert iv.rederive(apply=True, cohort_ids=set(w.cohort), venues_dir=str(w.vd), by_id_dir=str(kept))["applied"]
    new, record = _copy(w, "after"), ("--record", "--ruling", "ARCHITECT: a test")
    _refused(w, _confirm(w, "--db", new, "--before", old, *record), "REFUSED: 8 of the games the read uses stand at a "
             "ground with no line and no by-id answer kept here")
    out = _confirm(w, "--db", new, "--before", old, "--by-id-dir", kept, *record)
    assert out.exit_code == 0 and "  RECORDED: " in out.output, out.output
    assert "priced differently: 0 of 3 · largest single difference in a probability: none" in out.output
    assert (f"over the 8 games the read uses: 2 (home -> unknown 2) · cohort fixtures among them 1 ({w.ids['c2']})"
            ) in out.output


def _refused(w, out, why):
    assert out.exit_code == 2 and why in out.output, out.output
    assert "RECORDED" not in out.output and not (w.ids_dir / "intl-elo-v2.confirm.txt").exists()
    assert "confirmation" not in json.loads(w.ledger.read_text())[0]


def test_a_bad_db_copy_is_refused_before_the_other_is_read(world):
    w = world
    out = _confirm(w, "--db", w.tmp / "nowhere.db", "--before", _copy(w, "before"))
    assert out.exit_code == 2 and out.output.startswith(f"REFUSED: --db {w.tmp / 'nowhere.db'}")
    assert "sha256" not in out.output


def test_a_before_copy_with_no_neutral_training_game_is_refused_never_a_traceback(world):
    w = world
    for k in ("t1", "t3", "t5"):
        _edit(w.ids[k], neutral_v3=None)
    old = _copy(w, "before")
    _edit(w.ids["t3"], neutral_v3=True)
    _apply(w)
    out = _confirm(w, "--before", old)
    assert out.exit_code == 2
    assert "REFUSED: --before: its flags give no naive rates (naive baseline needs both" in out.output


def test_record_is_refused_where_the_line_it_would_take_is_not_the_corrected_one_read_both_ways(world):
    w = world
    old = _copy(w, "before")
    _apply(w)
    new = _copy(w, "after")
    record = ("--record", "--ruling", "ARCHITECT: a test")
    _refused(w, _confirm(w, "--db", new, *record), "REFUSED: the ruled venue table holds 1 line(s), so the verdict and "
             "--record stand on the corrected flags, with the read reported both ways")
    _refused(w, _confirm(w, "--db", old, "--before", new, *record), "REFUSED: 3 of the games the read uses hold a flag "
             "that the ruled table does not give")                                              # the two swapped
    _refused(w, _confirm(w, "--db", new, "--before", new, *record), "REFUSED: --before and --db are the same copy")
    _edit(w.ids["x1"], "match", away_score=7)
    _refused(w, _confirm(w, "--db", new, "--before", _copy(w, "next_morning"), *record), "REFUSED: on the --before "
             "copy the ruled table has nothing left to write")
    (w.vd / "by_id" / "venue_id_990011.json").unlink()
    _refused(w, _confirm(w, "--db", new, "--before", old, *record), "REFUSED: 2 of the games the read uses stand at a "
             "ground with no line and no by-id answer kept here")
    w.table.write_text("{}")
    _refused(w, _confirm(w, "--db", new, *record), "the ruled venue table lines.json cannot be read")
    _refused(w, _confirm(w, "--db", new, "--before", old, *record), "the ruled venue table lines.json cannot be read")


def test_with_no_line_in_the_table_record_stands_as_it_did_and_before_still_guards_it(world):
    w = world
    w.table.write_text(json.dumps({"lines": []}))
    old = _copy(w, "before")                          # 990001 has no line and no by-id answer: not the table's flags
    record = ("--record", "--ruling", "ARCHITECT: a test")
    _refused(w, _confirm(w, "--before", old, *record), "REFUSED: 3 of the games the read uses stand at a ground with "
             "no line")
    out = _confirm(w, *record)
    assert out.exit_code == 0 and "  RECORDED: " in out.output


@pytest.mark.parametrize("flag", ["--freeze-cohort", "--substitute"])
def test_the_registry_steps_take_no_before_copy(world, flag):
    out = _confirm(world, flag, "--before", world.tmp / "nowhere.db")
    assert out.exit_code == 2
    assert out.output == (f"REFUSED: --before is the read both ways' stored side; {flag} takes no copy. Nothing was "
                          "read or written.\n")


def test_the_fence_on_the_before_copy_names_its_own_option(world):
    w = world
    out = _confirm(w, "--before", w.tmp / "nowhere.db")
    assert out.exit_code == 2 and out.output.startswith(f"REFUSED: --before {w.tmp / 'nowhere.db'}")
    old = _copy(w, "before")
    (w.tmp / "before.db-wal").write_bytes(b"")
    out = _confirm(w, "--before", old)
    assert out.exit_code == 2 and out.output.startswith(f"REFUSED: --before {old} has a -wal sidecar")
    assert "--db" not in out.output


def test_a_before_copy_that_changes_while_it_is_read_is_refused(world, monkeypatch):
    w = world
    old = _copy(w, "before")
    load0 = ie.load

    def load(s, rule="v1"):
        got = load0(s, rule=rule)
        with open(old, "ab") as f:
            f.write(b"\0")
        return got
    monkeypatch.setattr(ie, "load", load)
    out = _confirm(w, "--before", old)
    assert out.exit_code == 2 and f"REFUSED: --before {old} changed during the read" in out.output


# ---- the provenance receipt ------------------------------------------------------------------------------------------

def _teams(mid):
    from src.db.database import session_scope
    from src.db.schema import Match
    with session_scope() as s:
        m = s.get(Match, mid)
        return (m.home_team.name, m.away_team.name) if m else ("Nobody", "Nobody")


def _file(folder: Path, at: datetime, rows, teams=None):
    """A shadow file: rows are (match id, kickoff, flag, the three prices)."""
    folder.mkdir(parents=True, exist_ok=True)
    f = folder / f"unl_shadow_{at:%Y-%m-%d_%H%M}.json"
    f.write_text(json.dumps({"engine": us.ENGINE, "exported_at": at.isoformat(), "predictions": [
        {"match_id": mid, "utc_date": ko.isoformat(), **dict(zip(("home_team", "away_team"), teams or _teams(mid))),
         "prediction": {"neutral_v3": flag, **dict(zip(ip.PRICES, prices))}} for mid, ko, flag, prices in rows]}))
    return f


def _receipt(*dirs):
    from src.db.database import readonly_scope
    with readonly_scope() as s:
        return ip.receipt(s, [str(d) for d in dirs])


def _state(r, w):
    return {k: next(x for x in r["rows"] if x["id"] == w.ids[k])["state"] for k in COHORT}


def _at_nine(k):
    return GAMES[k][2].replace(hour=9)


def test_the_receipt_replays_the_changed_fixture_and_lists_the_missing(world):
    """c1 was priced neutral and reads home after --apply; c2's file is in the host's dated folder; c3 has none."""
    w = world
    laptop, host = w.tmp / "laptop", w.tmp / "host"
    _, _, prices = _by_hand(_games(), w.cohort)
    saved = [round(prices[w.ids["c1"]][o], 4) for o in "HDA"]
    f1 = _file(laptop, _at_nine("c1"), [(w.ids["c1"], GAMES["c1"][2], True, saved)])
    _file(host / "2096-02-02", _at_nine("c2"), [(w.ids["c2"], GAMES["c2"][2], False, [0.5, 0.3, 0.2])])
    _file(host / "latest", _at_nine("c3"), [(w.ids["c3"], GAMES["c3"][2], True, [0.5, 0.3, 0.2])])    # never read
    r = _receipt(laptop, host)
    assert _state(r, w) == {"c1": "same", "c2": "same", "c3": "missing"} and r["files"] == 2
    assert ip.lines(r)[-2:] == [
        "  no material difference on the 0 fixture(s) whose flag is not the file's",
        "  not judged: 1 with nothing to compare, and 2 with the same flag (never replayed: other games' flags can "
        "still move their price)"]
    _apply(w)
    r = _receipt(laptop, host)
    assert _state(r, w) == {"c1": "changed", "c2": "same", "c3": "missing"}
    c1 = r["rows"][0]
    assert sum(" · no later ingest on this store" in z for z in ip.lines(r)) == 1      # written by today's clock
    _edit(w.ids["c1"], derived_at=datetime(2096, 2, 20))
    r = _receipt(laptop, host)
    _, _, now = _by_hand(_games(), w.cohort)
    assert c1["replayed"] == pytest.approx([now[w.ids["c1"]][o] for o in "HDA"]) and list(c1["saved"]) == saved
    assert c1["off"] == pytest.approx(max(abs(a - b) for a, b in zip(c1["replayed"], saved))) and c1["off"] > 0.01
    text = ip.lines(r)
    assert text[0] == ("UNL PROVENANCE RECEIPT (ARCHITECT 2026-10-23, addendum 159 item 2 (#336)) · read-only · cohort "
                       "FROZEN (3/3 fixtures)")
    assert "never on an Issue or a PR" in text[1]
    assert text[2].startswith("  the frozen method: c_mult 1.5 · k_mult 2.0 (the registry's run record) · mu 1.0000 ")
    assert text[3] == f"  shadow files: 2 found in {laptop}, {host}, {host / '2096-02-02'}"
    row = next(x for x in text if x.startswith(f"    {w.ids['c1']} · UNL"))
    assert row.startswith(f"    {w.ids['c1']} · UNL · 2096-02-01 18:00Z · FT · 90-minute result H (2-1) · neutral_v3 "
                          "home, ingested ")
    assert ", RULED VENUE TABLE: venue 990001 -> Alba (" in row
    assert row.endswith(f") · file {f1} (2096-02-01 09:00Z) priced it neutral")
    assert next(x for x in text if x.startswith(f"    {w.ids['c3']} · ")).endswith(" · file MISSING")
    assert " · neutral_v3 home, ingested 2095-01-01 00:00Z · file " in next(    # a rule of no line of the table's: none
        x for x in text if x.startswith(f"    {w.ids['c2']} · "))
    assert f"  missing shadow files: 1 ({w.ids['c3']})" in text
    assert f"  stored flag not the pre-kickoff file's: 1 ({w.ids['c1']})" in text
    assert (f"    {w.ids['c1']} · priced neutral, stored now home · replayed "
            + "/".join(f"{p:.4f}" for p in c1["replayed"]) + " · saved " + "/".join(f"{p:.4f}" for p in saved)
            + f" · largest difference {c1['off']:.6f}") in text
    assert text[-2] == (f"  TO THE ARCHITECT: a material difference on 1 ({w.ids['c1']}); nobody picks the better set "
                        "(159 item 2)")
    assert text[-1].startswith("  not judged: 1 with nothing to compare, and 1 with the same flag ")


def test_the_saved_files_own_rounding_is_no_material_difference(world):
    """The flag changed and the price did not, but for the file's four decimals."""
    w = world
    _edit(w.ids["c2"], neutral_v3=None)                                    # unknown prices as the listed home side
    _, _, prices = _by_hand(_games(), w.cohort)
    exact = [prices[w.ids["c2"]][o] for o in "HDA"]
    _file(w.tmp / "x", _at_nine("c2"), [(w.ids["c2"], GAMES["c2"][2], False, [round(p, 4) for p in exact])])
    r = _receipt(w.tmp / "x")
    assert _state(r, w)["c2"] == "changed" and 0 < r["rows"][1]["off"] <= 5e-5
    assert ip.lines(r)[-2] == "  no material difference on the 1 fixture(s) whose flag is not the file's"
    _file(w.tmp / "x", _at_nine("c2"), [(w.ids["c2"], GAMES["c2"][2], False, [round(exact[0], 4) + 1e-4, *exact[1:]])])
    assert ip.lines(_receipt(w.tmp / "x"))[-2].startswith("  TO THE ARCHITECT: a material difference on 1 ")


def test_a_price_that_is_no_number_is_a_material_difference(world):
    w = world
    _file(w.tmp / "x", _at_nine("c1"), [(w.ids["c1"], GAMES["c1"][2], False, [0.5, float("nan"), 0.2])])
    r = _receipt(w.tmp / "x")
    assert _state(r, w)["c1"] == "changed" and r["rows"][0]["off"] is None
    assert ip.lines(r)[-2].startswith("  TO THE ARCHITECT: a material difference on 1 ")


def test_the_replay_walks_what_was_played_before_the_file_and_never_the_fixture_itself(world):
    w = world
    _file(w.tmp / "x", _at_nine("c3"), [(w.ids["c3"], GAMES["c3"][2], False, [0.5, 0.3, 0.2])])
    first = _receipt(w.tmp / "x")["rows"][2]["replayed"]
    _edit(w.ids["c3"], "match", home_score=9, away_score=0)
    _edit(w.ids["x1"], "match", home_score=9, away_score=0)
    assert _receipt(w.tmp / "x")["rows"][2]["replayed"] == first          # its own result, and a later game's
    _edit(w.ids["c3"], "match", utc_date=datetime(2096, 2, 3, 6))         # its kickoff moved to before the file
    assert _receipt(w.tmp / "x")["rows"][2]["replayed"] == first
    _edit(w.ids["c1"], "match", home_score=0, away_score=9)               # a game played before the file is walked
    assert _receipt(w.tmp / "x")["rows"][2]["replayed"] != first


def test_the_last_file_before_the_kickoff_counts_wherever_it_lies(world):
    w = world
    ko = GAMES["c1"][2]
    a, b = w.tmp / "a", w.tmp / "b"
    _file(a, ko - timedelta(hours=2), [(w.ids["c1"], ko, True, [0.4, 0.3, 0.3])])
    _file(b, ko - timedelta(hours=9), [(w.ids["c1"], ko, False, [0.5, 0.3, 0.2])])
    _file(b, ko + timedelta(hours=1), [(w.ids["c1"], ko, False, [0.5, 0.3, 0.2])])
    r = _receipt(a, b)
    assert r["files"] == 3 and r["rows"][0]["file"] == str(a / "unl_shadow_2096-02-01_1600.json")
    assert _state(r, w)["c1"] == "same"
    assert _receipt(a, a, w.tmp / "a")["files"] == 1                       # one file, whatever paths lead to it


def test_what_cannot_be_compared_is_said_and_never_guessed(world):
    from src.db.database import session_scope
    from src.db.schema import IntlMatchVenue
    w = world
    x = w.tmp / "x"
    _file(x, _at_nine("c1"), [(w.ids["c1"], GAMES["c1"][2], True, [0.4, 0.3, 0.3])])
    f = _file(x, _at_nine("c2"), [(w.ids["c2"], GAMES["c2"][2], False, [0.5, 0.3, 0.2])])
    doc = json.loads(f.read_text())
    del doc["predictions"][0]["prediction"]["neutral_v3"]                  # a file that names no flag
    f.write_text(json.dumps(doc))
    _file(x, _at_nine("c3"), [(w.ids["c3"], GAMES["c3"][2], False, [None, 0.3, 0.2])])
    bad = [x / f"unl_shadow_2096-02-03_10{i:02}.json" for i in range(13)]
    at = '"exported_at": "2096-02-03T10:00:00"'
    for g, text in zip(bad, ("{not json", "[]", '{"engine": "model_shadow", "exported_at": 5}',
                             f'{{"engine": "model_shadow", {at}, "predictions": [7]}}',
                             f'{{"engine": "model_shadow", {at}, "predictions": 7}}',
                             f'{{"engine": "model_shadow", {at}, "predictions": [{{"match_id": 1, "utc_date": "2096", '
                             '"prediction": "x"}]}',
                             f'{{"engine": "another", {at}, "predictions": []}}',
                             '{"engine": "model_shadow", "predictions": []}',
                             '{"engine": "model_shadow", "exported_at": "2096-02-03 9h", "predictions": []}',
                             '{"engine": "model_shadow", "exported_at": 20960203, "predictions": []}',
                             f'{{"engine": "model_shadow", {at}, "predictions": [{{"match_id": [], "utc_date": ""}}]}}',
                             f'{{"engine": "model_shadow", {at}, "predictions": [{{"match_id": 1, "utc_date": 5}}]}}',
                             f'{{"engine": "model_shadow", {at}}}')):
        g.write_text(text)
    with session_scope() as s:
        s.delete(s.get(IntlMatchVenue, w.ids["c3"]))                       # no venue row: unknown, as the read takes it
    _edit(w.ids["c1"], derived_at=datetime(2096, 2, 20))                   # ingested again, the flag the same
    r = _receipt(x)
    assert _state(r, w) == {"c1": "same, ingested later", "c2": "not compared", "c3": "changed"}
    text = ip.lines(r)
    assert (f"  of them no shadow file, or one that cannot be read: 13 ({', '.join(map(str, bad))})") in text
    assert f"  same flag, ingested after the file: 1 ({w.ids['c1']})" in text
    assert f"  not compared (no flag in the file, or the fixture is not stored): 1 ({w.ids['c2']})" in text
    assert next(z for z in text if z.startswith(f"    {w.ids['c2']} · ")).endswith(" priced it on no flag it names")
    assert " · no venue row (unknown) · file " in next(z for z in text if z.startswith(f"    {w.ids['c3']} · "))
    assert next(z for z in text if z.startswith(f"    {w.ids['c3']} · priced")).endswith(
        " · saved price not in the file · no later ingest on this store: it did not change here after the file")
    assert text[-2].startswith(f"  TO THE ARCHITECT: a material difference on 1 ({w.ids['c3']})")
    assert text[-1].startswith("  not judged: 1 with nothing to compare, and 1 with the same flag ")


def test_a_row_that_names_other_teams_is_left_out_and_goes_to_the_architect(world):
    """Match ids are each machine's own: the later file names other teams, and the fixture's own file stands. Where no
    other row is left (c2: a team renamed since looks the same) the fixture is not called missing."""
    w = world
    own = _file(w.tmp / "x", _at_nine("c1"), [(w.ids["c1"], GAMES["c1"][2], True, [0.4, 0.3, 0.3])])
    _file(w.tmp / "x", _at_nine("c1") + timedelta(hours=1), [(w.ids["c1"], GAMES["c1"][2], False, [0.5, 0.3, 0.2])],
          teams=("Alba XI", "Borduria XI"))
    _file(w.tmp / "x", _at_nine("c2"), [(w.ids["c2"], GAMES["c2"][2], False, [0.5, 0.3, 0.2])], teams=("A", "B"))
    r = _receipt(w.tmp / "x")
    assert r["rows"][0]["file"] == str(own) and _state(r, w) == {"c1": "same", "c2": "other names", "c3": "missing"}
    text = ip.lines(r)
    n = next(i for i, z in enumerate(text) if z.startswith("  TO THE ARCHITECT: rows left out at 2 "))
    assert text[n].startswith(f"  TO THE ARCHITECT: rows left out at 2 ({w.ids['c1']}, {w.ids['c2']}): they name ")
    x = w.tmp / "x"
    assert text[n + 1:n + 3] == [
        f"    {w.ids['c1']} · {x / 'unl_shadow_2096-02-01_1000.json'} names Alba XI - Borduria XI · stored Alba XI - "
        "Syldavia XI",
        f"    {w.ids['c2']} · {x / 'unl_shadow_2096-02-02_0900.json'} names A - B · stored Borduria XI - Ruritania XI"]
    assert f"  missing shadow files: 1 ({w.ids['c3']})" in text
    assert next(z for z in text if z.startswith(f"    {w.ids['c2']} · UNL")).endswith(" · file left out, by its teams' "
                                                                                     "names")
    assert text[-1].startswith("  not judged: 2 with nothing to compare, and 1 with the same flag ")


def test_the_result_is_the_one_the_read_takes_and_a_late_file_says_so(world):
    from src.db.schema import MatchStatus
    w = world
    _edit(w.ids["c1"], "match", status=MatchStatus.CANCELLED, status_raw="ABD", home_score_90=2, away_score_90=1)
    _edit(w.ids["c2"], "match", utc_date=datetime(2096, 2, 2, 8))          # moved to before its file was written
    _file(w.tmp / "x", _at_nine("c2"), [(w.ids["c2"], GAMES["c2"][2], False, [0.5, 0.3, 0.2])])
    text = ip.lines(_receipt(w.tmp / "x"))
    assert " · ABD · 90-minute result none · " in next(z for z in text if z.startswith(f"    {w.ids['c1']} · "))
    late = next(z for z in text if z.startswith(f"    {w.ids['c2']} · "))
    assert " · 90-minute result D (0-0) · " in late
    assert late.endswith(" priced it home, written after the kickoff stored now (its own row said a later one)")
    assert sum("written after the kickoff" in z for z in text) == 1


def test_a_cohort_fixture_that_is_not_stored_is_named(world, monkeypatch):
    w = world
    cohort0 = us.cohort
    monkeypatch.setattr(us, "cohort", lambda e, s: {**cohort0(e, s), "ids": [w.ids["c1"], 777_777, 777_778]})
    _file(w.tmp / "x", _at_nine("c1"), [(777_778, GAMES["c1"][2], False, [0.5, 0.3, 0.2])])
    r = _receipt(w.tmp / "x")
    assert [x["state"] for x in r["rows"]] == ["missing", "missing", "not compared"]
    text = ip.lines(r)
    assert [z for z in text if "NOT STORED" in z] == ["    777777 · NOT STORED here", "    777778 · NOT STORED here"]


def test_the_receipt_refuses_what_it_must_not_read(world):
    w = world
    _file(w.tmp / "x" / "latest", _at_nine("c1"), [])
    for bad, why in ((w.tmp / "x" / "latest", "latest/ is never read"), (w.tmp / "nowhere", "not a directory")):
        with pytest.raises(us.ShadowRefused, match=why) as err:
            _receipt(bad)
        assert str(err.value).startswith(f"--export-dir {bad}")


def test_the_receipt_command_is_the_same_on_the_store_and_on_a_copy_and_writes_nothing(world):
    from cli import cli
    w = world
    _file(w.tmp / "x", _at_nine("c1"), [(w.ids["c1"], GAMES["c1"][2], True, [0.4, 0.3, 0.3])])
    _file(w.tmp / "y", _at_nine("c2"), [(w.ids["c2"], GAMES["c2"][2], False, [0.5, 0.3, 0.2])])
    copy = _copy(w, "copy")
    shas = us.copy_sha256(copy), us.copy_sha256(w.store)
    args = ["unl-provenance-receipt", "--export-dir", str(w.tmp / "x"), "--export-dir", str(w.tmp / "y")]
    a, b = CliRunner().invoke(cli, args), CliRunner().invoke(cli, [*args, "--db", str(copy)])
    assert a.exit_code == b.exit_code == 0 and b.output.split("\n", 1)[1] == a.output
    assert f"  missing shadow files: 1 ({w.ids['c3']})\n" in a.output
    assert b.output.startswith(f"--db {copy} · sha256 {shas[0]} · a .backup copy, opened mode=ro&immutable=1 (the "
                               "app's database is not read)")
    assert (us.copy_sha256(copy), us.copy_sha256(w.store)) == shas
    out = CliRunner().invoke(cli, ["unl-provenance-receipt", "--export-dir", str(w.tmp / "nowhere")])
    assert out.exit_code == 2
    assert out.output == f"REFUSED: --export-dir {w.tmp / 'nowhere'}: not a directory; nothing read\n"
    out = CliRunner().invoke(cli, ["unl-provenance-receipt"])
    assert out.exit_code == 2 and "--export-dir" in out.output


def test_the_registry_the_tests_write_is_never_the_repositorys(world):
    assert Path(world.ledger).is_relative_to(world.tmp) and Path(reg.IDS_DIR).is_relative_to(world.tmp)
    with __import__("src.db.database", fromlist=["x"]).session_scope() as s:
        from src.db.schema import Match
        assert len(s.execute(select(Match.id)).all()) == len(GAMES)
