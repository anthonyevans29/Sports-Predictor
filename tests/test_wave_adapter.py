"""The second wave in the Kalshi adapter (ARCHITECT 2026-12-18, addendum 731 item 4; addendum 678 items 1 and 2).

Addendum 678 item 1, verbatim: "Their series are KXEFLL1GAME, KXSCOTTISHPREMGAME, KXEREDIVISIEGAME, KXCZEFLGAME,
KXAUTBUNDESGAME and KXSWISSLEAGUEGAME." Its (a): "HELD OUT, to join when their names are ruled: POR, TUR and GRE." Its
(b): "NOT IN THE WAVE: EL2 and BEL, whose series no open board has confirmed." Item 2, in part: "MARKET-ONLY CAPTURE
AND NOTHING ELSE".

Pinned: each of the six resolves "mapped" with no discovery call; the adapter's mapped set less PL, UNL, CL and the
five is exactly the six; EFL and CNL still refuse, naming the series and the ruling; the five held out resolve to no
series; the read-only replay plans the six as mapped soccer series, and the history path reads each as the soccer
path's own series under its own code. No network: the adapter's _get raises."""
import pytest

from src.adapters.kalshi import KalshiAdapter

WAVE = {"EL1": "KXEFLL1GAME", "SCO": "KXSCOTTISHPREMGAME", "NED": "KXEREDIVISIEGAME", "CZE": "KXCZEFLGAME",
        "AUT": "KXAUTBUNDESGAME", "SUI": "KXSWISSLEAGUEGAME"}                 # 678 item 1's series
FIVE = {"PD": "KXLALIGAGAME", "SA": "KXSERIEAGAME", "BL1": "KXBUNDESLIGAGAME", "FL1": "KXLIGUE1GAME",
        "ELC": "KXEFLCHAMPIONSHIPGAME"}                                         # soccer-expansion-v1's pins (2026-10-07)
HELD_OUT = ("POR", "TUR", "GRE", "EL2", "BEL")                                   # 678 item 1(a) and (b)


def adapter():
    a = KalshiAdapter.__new__(KalshiAdapter)
    a._get = lambda path, params=None: (_ for _ in ()).throw(AssertionError("no Kalshi call: {}".format(path)))
    return a


@pytest.mark.parametrize("code", sorted(WAVE))
def test_each_wave_league_resolves_mapped_with_no_discovery(code):
    assert adapter().resolve_soccer_series(code) == (WAVE[code], "mapped")


def test_the_mapped_set_less_pl_unl_cl_and_the_five_is_exactly_the_six():
    m = dict(KalshiAdapter.SOCCER_GAME_SERIES)
    assert {c: s for c, s in m.items() if c not in {"PL", "UNL", "CL", *FIVE}} == WAVE
    assert {c: m[c] for c in FIVE} == FIVE                                       # the five as pinned
    assert (m["PL"], m["UNL"], m["CL"]) == ("KXEPLGAME", "KXUEFANLGAME", "KXUCLGAME")
    assert len(set(m.values())) == len(m)                                        # one series per code
    assert not set(WAVE) & set(KalshiAdapter.SOCCER_SERIES_DISCOVERY)


def test_efl_and_cnl_still_refuse_naming_the_series_and_the_ruling():
    assert KalshiAdapter.SOCCER_SERIES_RESERVED == {"CNL": "KXCONCACAFNLGAME", "EFL": "KXEFLCUPGAME"}
    assert set(KalshiAdapter.SOCCER_SERIES_RESERVED_RULING) == set(KalshiAdapter.SOCCER_SERIES_RESERVED)
    assert not set(WAVE) & set(KalshiAdapter.SOCCER_SERIES_RESERVED)
    a = adapter()
    assert a.resolve_soccer_series("EFL") == (None, "EFL: series KXEFLCUPGAME is reserved (ARCHITECT 2026-10-07, "
                                                    "'recorded, not wired'), not wired — no sync until it is")
    assert a.resolve_soccer_series("CNL") == (None, "CNL: series KXCONCACAFNLGAME is reserved (ARCHITECT 2026-10-05, "
                                                    "'for later'), not wired — no sync until it is")


@pytest.mark.parametrize("code", HELD_OUT)
def test_the_five_held_out_resolve_to_no_series(code):
    assert code not in KalshiAdapter.SOCCER_GAME_SERIES and code not in KalshiAdapter.SOCCER_SERIES_RESERVED
    assert adapter().resolve_soccer_series(code) == (None, "no Kalshi series mapped or discoverable for " + code)


def test_the_replay_plans_the_six_as_mapped_soccer_series():
    """kalshi_replay.series_plan reads SOCCER_GAME_SERIES: the operator's replay now asks fourteen soccer series."""
    from src.ingestion import kalshi_replay as kr
    plan = [p for p in kr.series_plan(adapter()) if p["path"] == "soccer"]
    assert len(plan) == 14 and not [p for p in plan if "unresolved" in p]
    got = {p["competition"]: (p["series"], p["how"]) for p in plan}
    assert {c: got[c] for c in WAVE} == {c: (s, "mapped") for c, s in WAVE.items()}


@pytest.mark.parametrize("code", sorted(WAVE))
def test_the_history_path_reads_each_wave_series_as_its_own_soccer_code(code):
    """kalshi_history.competition_for: the shared map (venue.KALSHI_SERIES_BY_COMPETITION) does not name a wave
    series, so the soccer path's own map places it, under its own code, with a Tie leg."""
    from src.ingestion.kalshi_history import competition_for
    from src.ingestion.kalshi_sync import series_competition
    assert series_competition(WAVE[code]) is None
    assert competition_for(WAVE[code], KalshiAdapter) == (code, True)
