"""THE READER'S TEXT (lane inferred-layer, PR 2; ARCHITECT 2026-12-03, addendum 634 items 2(d), 2(m) and 4(c)):
src/private/inferred_text.py and src/private/nhl_clubs.py. Pure functions: no store, no file, no network.

EVERY PAGE HERE IS SYNTHETIC and every goalie's name is made up; the 32 club names are the stored ones (addendum 341
item 2, as tests/test_availability_nhl_landing.py lists them)."""
from __future__ import annotations

import codecs
import hashlib
import json
import random
import re
import time
from collections import Counter
from datetime import date, datetime, timezone

import pytest

from src.private import domains
from src.private import inferred_text as it
from src.private import store as st
from src.private.nhl_clubs import CLUBS, club_forms

HOME, AWAY, DAY = "Toronto Maple Leafs", "Montreal Canadiens", date(2026, 12, 22)      # a Tuesday
POOL = ("T. Quillfeather", "B. Marrowby", "O. S\u00f8nderg\u00e5rd", "J. Van Aldous", "C. Steady")

# addendum 341 item 2, verbatim: the host's 32 stored NHL names (2026-11-11)
HOST_NHL_TEAMS = (
    "Anaheim Ducks", "Boston Bruins", "Buffalo Sabres", "Calgary Flames", "Carolina Hurricanes", "Chicago Blackhawks",
    "Colorado Avalanche", "Columbus Blue Jackets", "Dallas Stars", "Detroit Red Wings", "Edmonton Oilers",
    "Florida Panthers", "Los Angeles Kings", "Minnesota Wild", "Montreal Canadiens", "Nashville Predators",
    "New Jersey Devils", "New York Islanders", "New York Rangers", "Ottawa Senators", "Philadelphia Flyers",
    "Pittsburgh Penguins", "San Jose Sharks", "Seattle Kraken", "St. Louis Blues", "Tampa Bay Lightning",
    "Toronto Maple Leafs", "Utah Mammoth", "Vancouver Canucks", "Vegas Golden Knights", "Washington Capitals",
    "Winnipeg Jets")


def trim(*paragraphs, home=HOME, away=AWAY, pool=POOL, day=DAY):
    return it.trim(paragraphs, home, away, pool, day)


def arm_of(paragraph, **kw):
    """The one arm that held this paragraph, or None when no arm did. No paragraph passed here may be a market one."""
    t = trim(paragraph, **kw)
    assert not t.dropped_market
    assert t.kept + t.dropped_other == 1
    return next(iter(t.arms), None)


# ---------------------------------------------------------------------------
# The clubs' table
# ---------------------------------------------------------------------------

def test_the_table_holds_the_32_stored_names_and_each_nickname_is_the_name_s_own_end():
    assert tuple(sorted(CLUBS)) == HOST_NHL_TEAMS
    for name, club in CLUBS.items():
        assert set(club) == {"nickname", "city", "also"}
        assert name.endswith(" " + club["nickname"])
        assert club["city"] is None or name == f"{club['city']} {club['nickname']}"


def test_no_form_names_two_clubs_and_the_shared_city_names_none():
    held = Counter(it.fold(f).lower() for name in CLUBS for f in set(club_forms(name)))
    assert [f for f, n in held.items() if n > 1] == []
    assert "new york" not in held
    assert [n for n, c in CLUBS.items() if c["city"] is None] == ["New York Islanders", "New York Rangers"]


def test_club_forms_of_a_known_and_an_unknown_name():
    assert club_forms("Toronto Maple Leafs") == ("Toronto Maple Leafs", "Maple Leafs", "Toronto", "Leafs")
    assert club_forms("New York Rangers") == ("New York Rangers", "Rangers")
    assert club_forms("Leafs") == ("Leafs",), "a short name is not a stored name: no guess at the club"
    assert club_forms("Riverton Otters") == ("Riverton Otters",)


# ---------------------------------------------------------------------------
# The paragraphs
# ---------------------------------------------------------------------------

def test_paragraphs_by_block_with_entities_and_whitespace_and_what_is_left_out():
    html = """<!doctype html><html><head><title>A title</title><style>p{}</style><script>var a = "<p>no</p>";</script>
      </head><body><h1>Morning  skate</h1><script>track("<div>no</div>")</script>
      <p>Quill&shy;feather &amp; Marrowby\n\t  took <b>half</b><i>way</i> each&nbsp;.</p>
      <noscript><p>turn it on</p></noscript><template><p>a card</p></template><!-- a comment -->
      <svg><title>icon</title><text>no</text></svg><div>one<br>two<div>three</div>four</div>
      <iframe><p>no frames</p></iframe><ul><li>five<li>six</ul></body></html>"""
    assert it.paragraphs(html) == ["Morning skate", "Quillfeather & Marrowby took halfway each .", "one two", "three",
                                   "four", "five", "six"]


def test_a_table_row_is_one_paragraph_so_a_name_keeps_its_status():
    html = "<table><tr><th>Club</th><th>Goalie</th></tr><tr><td>TOR</td><td>T. Quillfeather</td><td>Confirmed</td></tr>"
    assert it.paragraphs(html) == ["Club Goalie", "TOR T. Quillfeather Confirmed"]


@pytest.mark.parametrize("html,want", [
    ("", []),
    ("plain text", ["plain text"]),
    ("<p>one<p>two", ["one", "two"]),
    ("<head><title>T</title><meta charset=utf-8><p>no end of head</p>", ["no end of head"]),
    ("<title>T<p>no end of title</p>", ["no end of title"]),
    ("<p>a <svg><path d='x'>b</p><p>c</p>", ["a", "c"]),
    ("<svg><title>t</svg><p>a</p>", ["a"]),
    ("<svg><foreignObject><div>no</div></foreignObject></svg><p>a</p>", ["a"]),
    ("a <![if !IE]>b<![endif]> <![CDATA[ c ]]> d <![nonsense e", ["a b d"]),
    ("</p></svg></head>a", ["a"]),
    ("a</b", None),                                      # older versions of the standard library show a tag cut short
    ("<p class='a' <b>bold</b> x &bogus; &#xD800; <", None),
    ("<script>no end <p>a</p>", []),
    ("a<!-->b<!--->c<!-- x > y -->d<!-- z --!>e<!-- <p>no end", ["abcde"]),
    (f"<p title='&#{'9' * 5_000};'>a &#{'9' * 5_000}; b</p><p>c</p>", ["a \ufffd b", "c"]),    # int() raises on these
])
def test_broken_html_never_raises_and_loses_no_text_after_it(html, want):
    got = it.paragraphs(html)
    assert want is None or got == want


def test_no_cut_of_a_page_raises():
    """Every rule of shown_time and paragraphs on 600 cuts and shuffles of one page's pieces."""
    pieces = ["<p>", "</p>", "<svg>", "</svg>", "<title>", "<head>", "</head>", "<![", "<!--", "-->", "<!", "</",
              "<", ">", "&", "&#", "&#x110000;", "\x00", "<script type='application/ld+json'>", "</script>",
              '{"datePublished":', '"2026-12-22T10:00:00Z"', "}", "<time datetime=",
              "<meta property='article:published_time' content='",
              "'", '"', "]]>", "<?", "<td>", "text", "\u00e9", "<template>", "</template>", "<noscript>", "[" * 30]
    rng = random.Random(634)
    for _ in range(600):
        html = "".join(rng.choice(pieces) for _ in range(rng.randint(1, 25)))
        assert all(isinstance(p, str) and p for p in it.paragraphs(html))
        for rule in it.SHOWN_TIME_RULES:
            when, cause = it.shown_time(html, rule)
            assert (when is None) != (cause is None)


# ---------------------------------------------------------------------------
# The trim's three arms (634 item 2(d))
# ---------------------------------------------------------------------------

@pytest.mark.parametrize("paragraph", [
    "Quillfeather led the team out.", "It is MARROWBY's night.", "Coach said S\u00f8nderg\u00e5rd skated.",
    "Coach said Sondergard skated.", "The Quillfeather\u2013Marrowby pair split the drills.",
    "J. Van Aldous was out first.", "Look for Steady tonight."])
def test_the_pool_arm(paragraph):
    assert arm_of(paragraph) == "pool"


@pytest.mark.parametrize("paragraph", [
    "He kept a steady hand.", "Quillfeathers of the world.", "Aldous was out first.", "Van der Aldous was out first.",
    "T. Quill skated."])
def test_what_is_not_a_pool_name(paragraph):
    """An ordinary word that is also a surname, part of a longer word, a part of a surname."""
    assert arm_of(paragraph) is None


def test_a_stored_name_with_no_surname_matches_nothing_and_can_be_counted():
    assert it.surname("T. Quillfeather") == "Quillfeather"
    assert it.surname("J. Van Aldous") == "Van Aldous"
    assert [it.surname(n) for n in ("Quillfeather", "", None)] == [None, None, None]
    assert arm_of("Quillfeather led the team out.", pool=("Quillfeather", "", None)) is None


@pytest.mark.parametrize("when", ["December 22", "Dec. 22", "Dec 22", "22 December", "12/22", "12/22/2026",
                                  "2026-12-22", "Tuesday", "DEC. 22", "December 22, 2026", "Tuesday's",
                                  "Tuesday, Dec. 22,", "Tuesday, December 22nd,", "Tuesday 22 December",
                                  "Tuesday, 12/22/26,", "Tuesday, 7 p.m. or later, not", "Dec. 22 (Tuesday)"])
def test_the_clubs_and_date_arm(when):
    assert arm_of(f"The Leafs host Montr\u00e9al: {when} at 7 p.m.") == "clubs_and_date"


@pytest.mark.parametrize("paragraph", [
    "The Leafs host Montreal tonight.", "The Leafs host Montreal today.", "The Leafs host Montreal on December 23.",
    "The Leafs host Montreal on December 2.", "The Leafs met Montreal on Dec. 22, 2024.",
    "The Leafs met Montreal on 12/22/2025.", "The Leafs met Montreal, file 2026-12-2214.",
    "The Leafs met Montreal on 1/12/22.", "The Leafs host Montreal on Monday.",
    "The Leafs met Montreal on Dec. 22 (2024).", "The Leafs beat Montreal on Tuesday, Dec. 15.",
    "The Leafs beat Montreal on Tuesday (December 29).", "The Leafs beat Montreal on Tuesday 15 December.",
    "The Leafs beat Montreal on Tuesday, 12/15.", "The Leafs beat Montreal on Tuesday, December 22, 2020.",
    "The Leafs host Boston on December 22.", "The leafs of montreal on December 22.", "December 22"])
def test_what_is_not_both_clubs_and_the_date(paragraph):
    assert arm_of(paragraph) is None


def test_the_date_forms_of_a_one_digit_day_and_of_may():
    for when in ("Jan. 5", "5 January", "1/5", "01/05/2027", "2027-01-05"):
        assert arm_of(f"Leafs at Montreal, {when}", day=date(2027, 1, 5)) == "clubs_and_date", when
    assert arm_of("Leafs at Montreal, 15 January", day=date(2027, 1, 5)) is None
    assert arm_of("Leafs at Montreal, May 5", day=date(2027, 5, 5)) == "clubs_and_date"
    assert arm_of("Montreal and the Leafs may 5 times change lines", day=date(2027, 5, 5)) is None


def test_two_clubs_of_one_city_are_named_only_by_what_is_their_own():
    ny = {"home": "New York Rangers", "away": "New York Islanders"}
    assert arm_of("New York plays New York on December 22.", **ny) is None
    assert arm_of("The Rangers are in New York on December 22.", **ny) is None
    assert arm_of("The Rangers meet the Isles on December 22.", **ny) == "clubs_and_date"


@pytest.mark.parametrize("word", ["goalie", "goaltender", "netminder", "starter", "in net", "the crease", "goalies",
                                  "goaltenders", "netminders", "starters", "Goalie", "IN NET"])
def test_the_goalie_word_arm(word):
    assert arm_of(f"Someone unknown to us, {word}, was named.") == "goalie_word"


def test_the_goalie_words_are_the_ruled_six():
    assert it.GOALIE_WORDS == ("goalie", "goaltender", "netminder", "starter", "in net", "the crease")
    assert arm_of("The goaltending was fine, a net gain; a crease in the paper.") is None


def test_a_recalled_goalie_who_is_in_no_pool_is_kept_by_the_goalie_word():
    """634 item 2(d): "Without the third arm a recalled goalie, who is in no pool, is trimmed away on the day he
    matters." """
    t = trim("Recalled this morning, Percival Ongley will be in net.", "Tickets are on sale.")
    assert t.text == "Recalled this morning, Percival Ongley will be in net."
    assert (t.kept, t.dropped_other, t.arms) == (1, 1, Counter({"goalie_word": 1}))


def test_the_first_arm_that_holds_a_paragraph_is_its_arm():
    t = trim("Quillfeather is the starter: Leafs, Canadiens, December 22.",
             "The Leafs and Canadiens meet December 22; no starter is named.", "No starter is named.")
    assert t.arms == Counter({"pool": 1, "clubs_and_date": 1, "goalie_word": 1})
    assert t.kept == 3


# ---------------------------------------------------------------------------
# The market check, after the trim (634 item 2(d))
# ---------------------------------------------------------------------------

def test_the_market_words_are_the_ruling_s_list_and_nothing_else():
    ruled = ("odds, moneyline, money line, puck line, betting line, spread, sportsbook, betting, wager, parlay, "
             "over/under, prop bet")
    assert it.MARKET_WORDS == tuple(ruled.split(", "))
    assert set(it.MARKET_FORMS) < set(it.MARKET_WORDS)
    assert "line" not in it.MARKET_WORDS


@pytest.mark.parametrize("paragraph", [
    "The goalie faced a shot from the blue line.", "The starter saw the top line of forwards.",
    "Line rushes, then the goalie drills.", "The goalie is out of line; a line change, the goal line, the red line.",
    "The goalie bet on himself.", "A widespread view of the goalie."])
def test_hockey_s_own_lines_survive(paragraph):
    assert it.market_word(paragraph) is None
    assert trim(paragraph).kept == 1


@pytest.mark.parametrize("printed,word", [
    ("odds", "odds"), ("Odds", "odds"), ("moneyline", "moneyline"), ("moneylines", "moneyline"),
    ("money line", "money line"), ("puck line", "puck line"), ("puck-line", "puck line"), ("puck lines", "puck line"),
    ("betting line", "betting line"), ("betting", "betting"), ("spread", "spread"), ("spreads", "spread"),
    ("sportsbook", "sportsbook"), ("sportsbooks", "sportsbook"), ("wager", "wager"), ("wagers", "wager"),
    ("wagered", "wager"), ("wagering", "wager"), ("parlay", "parlay"), ("parlays", "parlay"),
    ("parlayed", "parlay"), ("parlaying", "parlay"), ("money lines", "money line"), ("betting lines", "betting line"),
    ("over/unders", "over/under"),
    ("over/under", "over/under"), ("over / under", "over/under"), ("over-under", "over/under"),
    ("prop bet", "prop bet"), ("prop bets", "prop bet"), ("PROP BETS", "prop bet")])
def test_each_listed_word_and_its_forms_drop_their_paragraph(printed, word):
    t = trim(f"The goalie and the {printed} for the game.", "The goalie is named.")
    assert t.text == "The goalie is named."
    assert (t.kept, t.dropped_market, t.dropped_other) == (1, Counter({word: 1}), 0)
    assert t.arms == Counter({"goalie_word": 1}), "a dropped paragraph is counted under no arm"


@pytest.mark.parametrize("price", ["-150", "+130", "-1200", "+1450", "+1,200", "\u2212150", "\u2013110", "(+105)",
                                   "-110.", "TOR-150", "MTL+130", "-110/+100", "Over 5.5 -110", "+130 22 10 48",
                                   "-1.5+180", "6.5-110", "+150 22-10-4 2.45 .915", "+130 22 10 4 640", "Leafs-150"])
def test_a_signed_price_of_three_or_four_digits(price):
    assert it.market_word(f"The goalie, {price}") == "signed price"
    assert trim(f"The goalie, {price}").dropped_market == Counter({"signed price": 1})


@pytest.mark.parametrize("not_a_price", [
    "2025-26", "2025-2026", "2025\u201326", "2025\u20132026", "555-1234", "416-555-0100", "1-800-555-0100",
    "+358 40 555 0100", "+1 416 555 0100", "+14165550100", "+12", "-5", "+12345", "2026-12-22", "12-22-2026", "150",
    "- 150", "19:00 -0500", "mid-2025", "a career -110.5", "a 3-2 win", "a \u2014 200 games", "+1,200,000", "No. 150",
    "+353 1 234 5678", "+1416 555 0100", "+420-601-123-456", "a top-100 prospect", "Top-100", "TOP-100",
    "a sub-900 night", "a 0-150 record", "0150"])
def test_what_is_not_a_signed_price(not_a_price):
    assert it.market_word(f"The goalie, {not_a_price}") is None
    assert trim(f"The goalie, {not_a_price}").kept == 1


@pytest.mark.parametrize("name", it.BOOK_NAMES)
def test_each_book_drops_its_paragraph(name):
    word = "sportsbook" if name.endswith("Sportsbook") else name
    assert it.market_word(f"The goalie, says {name}.") == word
    assert it.market_word(f"The goalie, says {name.upper()}'s page.") == word


@pytest.mark.parametrize("printed,name", [
    ("FANDUEL", "FanDuel"), ("Draftkings", "DraftKings"), ("draftkings.com", "DraftKings"), ("Bet365", "bet365"),
    ("ESPN Bet", "ESPN BET"), ("theScore BET", "theScore Bet"), ("TheScore Bet", "theScore Bet"),
    ("Northstar Bets", "NorthStar Bets"), ("kalshi", "Kalshi"), ("PolyMarket", "Polymarket")])
def test_a_coined_name_counts_in_any_capitals_and_under_its_listed_form(printed, name):
    """The first review of this module: "presented by DRAFTKINGS" passed the check."""
    t = trim(f"The goalie report, presented by {printed}.", "The goalie skated.")
    assert (t.text, t.dropped_market) == ("The goalie skated.", Counter({name: 1}))


def test_a_book_that_is_an_ordinary_word_counts_as_listed_and_in_full_capitals_only():
    assert set(it.ORDINARY_BOOKS) < set(it.BOOK_NAMES)
    for name in it.ORDINARY_BOOKS:
        for printed, want in ((name, name), (name.upper(), name), (name.lower(), None), (name.lower() + "s", None),
                              (name[0].lower() + name[1:].upper(), None)):
            assert it.market_word(f"The goalie, {printed} aside.") == want, printed


def test_an_ordinary_word_an_arena_or_a_maker_is_not_a_book():
    for paragraph in ("The goalie is at the pinnacle of his game.", "The goalie is in net at Little Caesars Arena.",
                      "The goalie wore a Fanatics sweater.", "The goalie spoke on Bally Sports.",
                      "A matchbook goalie."):
        assert it.market_word(paragraph) is None, paragraph


def test_the_trim_comes_first_and_the_check_after_it():
    """A betting paragraph that no arm holds is the trim's drop, never the market check's; one that an arm holds is the
    check's, counted by its word."""
    t = trim("Our sportsbook odds: -150.", "The odds favour Quillfeather.", "The goalie skated.", "Buy tickets.")
    assert t.dropped_other == 2
    assert t.dropped_market == Counter({"odds": 1})
    assert t.text == "The goalie skated."


def test_nothing_left_gives_none_and_every_paragraph_is_in_one_count():
    assert trim().text is None
    t = trim("Quillfeather, -150.", "Buy tickets.")
    assert (t.text, t.kept, t.arms) == (None, 0, Counter())
    assert t.kept + sum(t.dropped_market.values()) + t.dropped_other == 2


def test_the_kept_text_is_the_page_s_own_with_a_blank_line_between():
    t = trim("S\u00f8nderg\u00e5rd\u2019s start.", "no", "The goalie\u2013coach talk.")
    assert t.text == "S\u00f8nderg\u00e5rd\u2019s start.\n\nThe goalie\u2013coach talk."


def test_the_game_s_date_is_a_date_never_an_instant():
    assert arm_of("Leafs, Montreal, Dec. 22", day="2026-12-22") == "clubs_and_date"
    for bad in (datetime(2026, 12, 23, 0, 0, tzinfo=timezone.utc), "2026-12-22T00:00:00Z", "20261222", "2026-02-30",
                None):
        with pytest.raises(st.Refused, match="US Eastern"):
            trim("Leafs, Montreal, Dec. 22", day=bad)


# ---------------------------------------------------------------------------
# The shown time
# ---------------------------------------------------------------------------

def meta(*values):
    return "<head>" + "".join(f'<meta property="article:published_time" content="{v}">' for v in values) + "</head>"


def ld(*values):
    return "".join(f'<script type="application/ld+json">{{"@graph": [{{"datePublished": {json.dumps(v)}}}]}}</script>'
                   for v in values)


def times(*values):
    return "<body>" + "".join(f'<p><time datetime="{v}">then</time></p>' for v in values)


RULES = {"meta:article:published_time": meta, "jsonld:datePublished": ld, "time:datetime": times}


def test_the_rules_are_the_list_s_own():
    assert it.SHOWN_TIME_RULES is domains.SHOWN_TIME_RULES
    assert set(RULES) | {"none"} == set(it.SHOWN_TIME_RULES)
    with pytest.raises(st.Refused, match="not one of"):
        it.shown_time("<p>a</p>", "meta:date")


@pytest.mark.parametrize("rule", RULES)
def test_a_shown_time_by_each_rule(rule):
    page = RULES[rule]
    for value, want in (("2026-12-22T15:04:05Z", "2026-12-22T15:04:05Z"),
                        ("2026-12-22T20:04:05-05:00", "2026-12-23T01:04:05Z"),
                        ("2026-12-22T20:04:05.123-0500", "2026-12-23T01:04:05Z"),
                        ("2026-12-22 10:04+01", "2026-12-22T09:04:00Z")):
        assert it.shown_time(page(value), rule) == (want, None), value
    same = page("2026-12-22T10:00:00-05:00", "2026-12-22T15:00:00Z")
    assert it.shown_time(same, rule) == ("2026-12-22T15:00:00Z", None)
    assert it.shown_time(page(), rule) == (None, "not shown")
    assert it.shown_time(page("", " "), rule) == (None, "not shown")
    for value in ("2026-12-22T10:00:00", "2026-12-22", "December 22, 2026 10:00 AM", "12-22-2026"):
        assert it.shown_time(page(value), rule) == (None, "no offset"), value
    assert it.shown_time(page("2026-12-22T10:00:00Z", "2026-12-22T10:00:01Z"), rule) == (None, "ambiguous")
    assert it.shown_time(page("2026-12-22T10:00:00Z", "2026-12-21"), rule) == (None, "ambiguous")
    for value in ("2026-13-45T10:00:00Z", "Tue, 22 Dec 2026 10:00:00 -0500", "2026-12-22T10:00:00+05:99"):
        assert it.shown_time(page(value), rule) == (None, "unreadable"), value


def test_a_long_value_costs_no_more_than_its_length():
    """A page writes the value, so no value may hold the reader for minutes."""
    began = time.process_time()
    for value in (":00" * 15000, "2026-12-22T10:00:00" + ":00:" * 12000, "1:11 " * 9000 + "x"):
        assert it.shown_time(times(value), "time:datetime")[0] is None
    assert time.process_time() - began < 1


def test_no_other_rule_is_ever_tried_and_none_reads_nothing():
    pages = {rule: page("2026-12-22T10:00:00Z") for rule, page in RULES.items()}
    for asked in it.SHOWN_TIME_RULES:
        for held, html in pages.items():
            want = ("2026-12-22T10:00:00Z", None) if asked == held else (None, "not shown")
            assert it.shown_time(html, asked) == want, (asked, held)


def test_a_time_inside_what_the_page_does_not_show_is_not_its_own():
    hidden = times("2026-12-22T10:00:00Z") + meta("2026-12-22T10:00:00Z")
    for tag in ("template", "noscript"):
        for rule in ("time:datetime", "meta:article:published_time"):
            assert it.shown_time(f"<{tag}>{hidden}</{tag}>", rule) == (None, "not shown")


def test_an_attribute_written_twice_is_read_as_a_browser_reads_it():
    html = '<p><time datetime="2026-12-22T10:00:00Z" datetime="2026-12-20T10:00:00Z">then</time></p>'
    assert it.shown_time(html, "time:datetime") == ("2026-12-22T10:00:00Z", None)


def test_a_json_ld_block_that_does_not_parse_or_repeats_the_key():
    good, rule = ld("2026-12-22T10:00:00Z"), "jsonld:datePublished"
    broken = '<script type="application/ld+json">{"datePublished": "2026-12-22T10:00:00Z",}</script>'
    assert it.shown_time(broken, rule) == (None, "unreadable")
    assert it.shown_time(good + broken, rule) == (None, "ambiguous")
    assert it.shown_time(good + '<script type="application/ld+json">{oops}</script>', rule)[0] == "2026-12-22T10:00:00Z"
    twice = '<script type="application/ld+json">{"datePublished": "2026-12-22T10:00Z", "datePublished": "x"}</script>'
    assert it.shown_time(twice, rule) == (None, "ambiguous")
    assert it.shown_time(ld(1766412345), rule) == (None, "unreadable")
    assert it.shown_time(ld(None), rule) == (None, "not shown")


# ---------------------------------------------------------------------------
# The version (634 items 2(m) and 4(c))
# ---------------------------------------------------------------------------

# Constants that decide no output: the code's own number, and the labels of a count and of a missing time.
NOT_LISTS = {"CODE_NUMBER", "SIGNED_PRICE", "NOT_SHOWN", "NO_OFFSET", "AMBIGUOUS", "UNREADABLE"}


def test_every_constant_of_the_module_is_in_the_version():
    constants = {n for n in vars(it) if re.fullmatch(r"[A-Z][A-Z0-9_]*", n)}
    assert constants - NOT_LISTS == set(it._lists())
    for name, value in it._lists().items():
        assert value is getattr(it, name), name


def test_the_version_s_shape_and_that_a_changed_list_changes_it(monkeypatch):
    first = it.text_version()
    assert re.fullmatch(rf"{it.CODE_NUMBER}\.[0-9a-f]{{12}}", first)
    assert it.text_version() == first
    seen = {first}
    for name, value in it._lists().items():
        changed = {**value, "x": "y"} if isinstance(value, dict) else value + (
            1 if isinstance(value, int) else type(value)("x"))
        with monkeypatch.context() as m:
            m.setattr(it, name, changed)
            seen.add(it.text_version())
    assert len(seen) == len(it._lists()) + 1
    with monkeypatch.context() as m:
        m.setitem(it.CLUBS["Utah Mammoth"], "also", ("Tusks",))
        assert it.text_version() not in seen
    assert it.text_version() == first


NAME = "S\u00f8nderg\u00e5rd\u2019s start"


@pytest.mark.parametrize("body, content_type, want", [
    (NAME.encode(), "", NAME), (NAME.encode("windows-1252"), "", NAME),
    (b"\xef\xbb\xbf" + NAME.encode(), "text/html; charset=iso-8859-1", NAME),
    (b"\xff\xfe" + NAME.encode("utf-16-le"), "", NAME), (b"\xfe\xff" + NAME.encode("utf-16-be"), "", NAME),
    (NAME.encode("windows-1252"), "text/html; charset=ISO-8859-1", NAME),
    ("\u0416".encode("koi8-r"), 'text/html;Charset = "koi8-r"', "\u0416"),
    (b'<meta charset="koi8-r">' + "\u0416".encode("koi8-r"), "text/html", '<meta charset="koi8-r">\u0416'),
    (b"<META http-equiv=x content='text/html; charset=koi8-r'>\xf6", "", "<META http-equiv=x content='text/html; "
                                                                          "charset=koi8-r'>\u0416"),
    (b"<meta charset=koi8-r>\xe9", "text/html; charset=latin1", "<meta charset=koi8-r>\u00e9"),    # the answer first
    (b"<meta charset=utf-16>" + NAME.encode(), "", "<meta charset=utf-16>" + NAME),
    (b" " * 1024 + b"<meta charset=koi8-r>\xe9", "", " " * 1024 + "<meta charset=koi8-r>\u00e9"),      # too far in
    (NAME.encode(), "text/html; charset=hex", NAME), (NAME.encode(), "text/html; charset=no-such", NAME),
    (b"a +2AA- b", "text/html; charset=utf-7", "a +2AA- b"),
    (b"C:\\new", "text/html; charset=unicode_escape", "C:\\new"),
    (NAME.encode("windows-1252"), "text/html; charset=ANSI_X3.4-1968", NAME),
    (NAME.encode("windows-1252"), "text/html; charset=csISOLatin1", NAME),
    (b"<meta charset=koi8-r>\xf6", "text/html; charset=no-such", "<meta charset=koi8-r>\u0416"),
    (b"a\xffb", "text/html; charset=utf-8", "a\ufffdb"), (b"a\x81b", "", "a\ufffdb"), (b"", "", "")])
def test_a_pages_bytes_are_read_as_a_browser_reads_them(body, content_type, want):
    assert it.decode(body, content_type) == want


def test_the_codecs_a_page_may_name_are_pythons_own_names_and_decode_to_text():
    """A name spelled otherwise would never match what codecs.lookup gives, on 3.10 or later."""
    for name in (*it.AS_1252, *it.PAGE_CODECS):
        assert codecs.lookup(name).name == name and isinstance(b"a".decode(name, "replace"), str)
    assert not set(it.AS_1252) & set(it.PAGE_CODECS)


GOLDEN_PAGE = """<!doctype html><html><head><title>Skate notes</title>
<meta property="article:published_time" content="2026-12-22T11:30:00-05:00"><style>p { margin: 0 }</style></head>
<body><nav><ul><li>Scores</li><li>Odds</li></ul></nav><article><h1>Leafs, Canadiens meet Tuesday</h1>
<p>T. <b>Quill</b>feather was first off the ice&nbsp;&mdash; the usual sign.</p>
<p>Percival Ongley, recalled overnight, could be in net<br>for Montr&eacute;al.</p>
<p>The second line of forwards stayed out late.</p>
<p>Marrowby is &minus;135 at the window.</p><p>The goalie market: prop bets are up.</p>
<table><tr><td>MTL</td><td>O. S&oslash;nderg&aring;rd</td><td>Expected</td></tr></table>
<script>var odds = "-150";</script></article><footer><p>All rights reserved, 2025-26.</p></footer></body></html>"""
# The bytes of one line in each way that decode() finds an encoding.
GOLDEN_BYTES = ((NAME.encode(), ""), (NAME.encode("windows-1252"), ""), (b"\xff\xfe" + NAME.encode("utf-16-le"), ""),
                (NAME.encode("windows-1252"), "text/html; charset=latin1"), (b"<meta charset=koi8-r>\xf6", ""),
                (NAME.encode(), "text/html; charset=hex"))
# {the code's number: the sha256 of what it makes of GOLDEN_PAGE and GOLDEN_BYTES}. A row is added, never changed.
GOLDEN = {1: "18b42061626d4b0fe56cf3e7dbc93ee3b11958a72e5fa4a4451652418addc4b7"}


def test_the_golden_page():
    t = it.trim(it.paragraphs(GOLDEN_PAGE), HOME, AWAY, POOL, DAY)
    assert (t.kept, t.dropped_other) == (4, 4), t
    assert t.dropped_market == Counter({"signed price": 1, "prop bet": 1})
    assert t.arms == Counter({"pool": 2, "goalie_word": 1, "clubs_and_date": 1})
    out = json.dumps([it.paragraphs(GOLDEN_PAGE), t.text, t.kept, t.dropped_market, t.dropped_other, t.arms,
                      it.shown_time(GOLDEN_PAGE, "meta:article:published_time"),
                      [it.decode(*page) for page in GOLDEN_BYTES]], sort_keys=True)
    got = hashlib.sha256(out.encode("utf-8")).hexdigest()
    assert GOLDEN.get(it.CODE_NUMBER) == got, (
        f"the golden page gives another output ({got}). If the CODE changed it, bump inferred_text.CODE_NUMBER and add "
        "a row to GOLDEN: the number is part of the lineage, so two outputs never share one version. If only a LIST "
        "changed it, text_version() has already changed by itself: bump the number all the same, for its own row.")
