"""
THE READER'S TEXT: a page's bytes as text, its paragraphs, the trim for one game, the market check, the page's own
publication time, and the version of all of it (lane inferred-layer, PR 2; ARCHITECT 2026-12-03, addendum 634 items
2(d), 2(m) and 4(c); docs/specs/inferred-layer.md sections 1.1, 5 and 14). Pure functions: nothing here fetches, reads
or writes a file.

- THE TRIM, 634 item 2(d): it "keeps a paragraph that names a goalie of either club's pool, or names both clubs and
  the date, or carries one of a fixed list of goalie words (the PR lists them: goalie, goaltender, netminder, starter,
  in net, the crease). Without the third arm a recalled goalie, who is in no pool, is trimmed away on the day he
  matters."
- THE MARKET CHECK, 634 item 2(d): "The check runs on the text handed to the model, paragraph by paragraph, after the
  trim: a paragraph that matches is dropped and counted, and a page with none left gives no observation." Its words are
  the ruling's: "odds, moneyline, money line, puck line, betting line, spread, sportsbook, betting, wager, parlay,
  over/under, prop bet, a signed price of three or four digits, and the names of the books and exchanges the PR lists."
  And of the word that is NOT on it: 'The bare word "line" cannot be on the list'.
- THE SHOWN TIME: 375 item 2(b)'s "publication time each source showed", read by the ONE rule the domain's list line
  names (domains.SHOWN_TIME_RULES). Null and labelled where the page gives no instant (law 4); no other rule is tried.
- THE VERSION, text_version(): every list and pattern of this module and the clubs' table are hashed into it, so a
  changed list is a new version by itself. The number before the hash is for the code around them, kept by hand; a
  golden test holds it. The version is part of the request builder's, and so of the lineage (634 items 2(m) and 4(c)).

WHAT IS MATCHED IS A FOLDED COPY, WHAT IS KEPT IS THE PAGE'S OWN TEXT. fold() drops accents and gives the typographic
dashes and apostrophes their plain form, for the comparison only.
"""
from __future__ import annotations

import codecs
import hashlib
import json
import re
import unicodedata
from collections import Counter
from dataclasses import dataclass
from datetime import date, datetime
from html.parser import HTMLParser

from src.private import store
from src.private.domains import SHOWN_TIME_RULES
from src.private.nhl_clubs import CLUBS, club_forms
from src.private.register import INSTANT_RE, utc_stamp

# The hand-kept number of the code below (not of its lists, which text_version hashes). It goes up when the same page
# and the same lists give another output; tests/test_inferred_text.py's golden page says when.
CODE_NUMBER = 1

# ---------------------------------------------------------------------------
# The page's bytes
# ---------------------------------------------------------------------------

# A page's encoding, in a browser's order: the mark it begins with, the charset its answer names, the one its first
# META_BYTES name, else UTF-8, and where the bytes are not UTF-8, windows-1252. It is read here and not by the terms
# phase's decoder, so that what the model reads is one module's, under one version.
BYTE_MARKS = (("\u00ef\u00bb\u00bf", "utf-8"), ("\u00ff\u00fe", "utf-16-le"), ("\u00fe\u00ff", "utf-16-be"))
CHARSET_RE = r"""charset\s*=\s*["']?\s*([A-Za-z0-9._:\-]+)"""
META_CHARSET_RE = r"<meta\b[^>]*?" + CHARSET_RE
META_BYTES = 1024
# Python's own names of the encodings a browser reads a page in, and of the three it reads as windows-1252. A charset is
# looked up by Python, so any of its labels will do; one that is not here (utf-7, punycode, "hex") is no page's.
AS_1252 = ("ascii", "cp1252", "iso8859-1")
PAGE_CODECS = ("utf-8", "utf-16", "utf-16-le", "utf-16-be", "cp866", "cp1250", "cp1251", "cp1253", "cp1254", "cp1255",
               "cp1256", "cp1257", "cp1258", "iso8859-2", "iso8859-3", "iso8859-4", "iso8859-5", "iso8859-6",
               "iso8859-7", "iso8859-8", "iso8859-9", "iso8859-10", "iso8859-13", "iso8859-14", "iso8859-15",
               "iso8859-16", "koi8-r", "koi8-u", "mac-roman", "big5", "euc_jp", "euc_kr", "gb18030", "gb2312", "gbk",
               "iso2022_jp", "shift_jis")

# ---------------------------------------------------------------------------
# The page's elements
# ---------------------------------------------------------------------------

# Elements whose text is left out: scripts, styles, icons and what a browser holds back; the <title>, also where the
# page writes no <head> tag; and the fallback text of frames, which no browser shows.
SKIPPED = ("script", "style", "noscript", "template", "svg", "head", "title", "iframe", "noembed", "noframes")
# What may stand in a <head> whose end tag is left out (HTML allows that): any other element ends it.
HEAD_CONTENT = ("base", "basefont", "bgsound", "link", "meta", "noscript", "script", "style", "template", "title")
# A paragraph ends where one of these begins or ends.
BLOCKS = ("address", "article", "aside", "blockquote", "body", "button", "caption", "center", "dd", "details", "dialog",
          "dir", "div", "dl", "dt", "fieldset", "figcaption", "figure", "footer", "form", "h1", "h2", "h3", "h4", "h5",
          "h6", "header", "hgroup", "hr", "html", "legend", "li", "main", "menu", "nav", "ol", "optgroup", "option",
          "p", "pre", "search", "section", "select", "summary", "table", "tbody", "textarea", "tfoot", "thead", "tr",
          "ul")
# These set a space, not a new paragraph: a table row is one paragraph, so a name keeps the word in the next cell.
SPACED = ("br", "td", "th")
# Characters a page holds and never shows: NUL, the soft hyphen, the zero-width characters, the byte-order mark.
INVISIBLE = "\u0000\u00ad\u200b\u200c\u200d\u2060\ufeff"
_DROP = {ord(c): None for c in INVISIBLE}

LD_JSON = "application/ld+json"

# ---------------------------------------------------------------------------
# The folded copy
# ---------------------------------------------------------------------------

# Letters that Unicode does not split into a letter and an accent, as an unaccented name spells them.
LETTERS = {"\u00d8": "O", "\u00f8": "o", "\u0141": "L", "\u0142": "l", "\u0110": "D", "\u0111": "d", "\u00d0": "D",
           "\u00f0": "d", "\u00de": "Th", "\u00fe": "th", "\u00c6": "Ae", "\u00e6": "ae", "\u0152": "Oe",
           "\u0153": "oe", "\u00df": "ss"}
# The Unicode minus, the en dash and the two typographic hyphens; the curly and modifier apostrophes. The em dash stays
# as it is: it is punctuation between words, never a sign.
MARKS = {"\u2212": "-", "\u2013": "-", "\u2010": "-", "\u2011": "-", "\u2019": "'", "\u2018": "'", "\u02bc": "'"}
_PLAIN = str.maketrans({**LETTERS, **MARKS})

# A whole word or phrase: no letter, digit or underscore on either side.
WHOLE = r"(?<!\w)(?:%s)(?!\w)"

# ---------------------------------------------------------------------------
# The trim's words
# ---------------------------------------------------------------------------

# 634 item 2(d)'s six, and the plain plurals of the four that have one.
GOALIE_WORDS = ("goalie", "goaltender", "netminder", "starter", "in net", "the crease")
GOALIE_PLURALS = ("goalies", "goaltenders", "netminders", "starters")

MONTHS = (("January", "Jan"), ("February", "Feb"), ("March", "Mar"), ("April", "Apr"), ("May",), ("June", "Jun"),
          ("July", "Jul"), ("August", "Aug"), ("September", "Sept", "Sep"), ("October", "Oct"), ("November", "Nov"),
          ("December", "Dec"))
WEEKDAYS = ("Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday")
# The game's date as a page writes it: "December 22", "Dec. 22", "Dec 22"; "22 December"; the weekday. A capital is
# asked for ("may 5" is not a date). A year printed after the day must be the game's: "Dec. 22, 2024" is another day.
OTHER_YEAR = r"(?!,?\s+\(?(?!%(year)s(?!\w))(?:19|20)[0-9]{2}(?!\w))"
# And a date printed after the weekday must be the game's too: "Tuesday, Dec. 15" is not Tuesday the 22nd.
OTHER_DAY = (r"(?!,?\s+\(?(?:(?!(?:%(months)s)\s+%(day)s(?![0-9])" + OTHER_YEAR + r")(?:%(any_month)s)\.?\s+[0-9]"
             r"|(?!%(day)s\s+%(month)s(?!\w)" + OTHER_YEAR + r")[0-9]{1,2}\s+(?:%(any_month)s)(?!\w)"
             r"|(?!0?%(mon)s/0?%(day)s(?:/(?:%(year)s|%(yy)s))?(?![\w/]))[0-9]{1,2}/[0-9]))")
DATE_WORDS = (r"(?<!\w)(?:%(months)s)\s+%(day)s(?!\w)" + OTHER_YEAR,
              r"(?<!\w)%(day)s\s+%(month)s(?!\w)" + OTHER_YEAR,
              r"(?<!\w)%(weekday)s(?!\w)" + OTHER_DAY)
# "12/22", with or without the game's year, and "2026-12-22".
DATE_NUMBERS = (r"(?<![\w/])0?%(mon)s/0?%(day)s(?:/(?:%(year)s|%(yy)s))?(?![\w/])",
                r"(?<![0-9-])%(iso)s(?![0-9-])")

# ---------------------------------------------------------------------------
# The market check's words
# ---------------------------------------------------------------------------

# 634 item 2(d)'s list, exactly and in its order.
MARKET_WORDS = ("odds", "moneyline", "money line", "puck line", "betting line", "spread", "sportsbook", "betting",
                "wager", "parlay", "over/under", "prop bet")
# The plural and inflected forms of a listed word, each counted under that word.
MARKET_FORMS = {"moneyline": ("moneylines",), "money line": ("money lines",), "puck line": ("puck lines",),
                "betting line": ("betting lines",), "spread": ("spreads",), "sportsbook": ("sportsbooks",),
                "wager": ("wagers", "wagered", "wagering"), "parlay": ("parlays", "parlayed", "parlaying"),
                "over/under": ("over/unders",), "prop bet": ("prop bets",)}

# How the space or the slash inside a listed word may be printed: a hyphen in its place ("puck-line", "over-under") is
# the same word spelled another way. No other word is added.
SPELLED = {" ": r"(?:\s+|-)", "/": r"(?:\s*/\s*|-)"}

# The books and exchanges. A coined name counts in any capitals ("FANDUEL", "Draftkings"), and is counted under the name
# as it stands here; so "ESPN bet on the young goalie" drops its paragraph, and is counted. A name that a page prints
# for something else stands only in its full form: "Caesars" is on a home arena, "Fanatics" makes the sweaters, "Bally"
# and "theScore" are media names, "Hard Rock" is a stadium.
BOOK_NAMES = (
    "DraftKings", "FanDuel", "BetMGM", "Caesars Sportsbook", "Fanatics Sportsbook", "ESPN BET", "theScore Bet",
    "BetRivers", "Hard Rock Bet", "bet365", "PointsBet", "Bally Bet", "BetParx", "Betway", "Unibet", "William Hill",
    "Pinnacle", "Bovada", "BetOnline", "BetUS", "MyBookie", "Circa Sports", "SuperBook", "Betano", "Betfred",
    "BetVictor", "BET99", "Sports Interaction", "NorthStar Bets", "888sport", "Ladbrokes", "Paddy Power", "Sky Bet",
    # the exchanges and prediction markets
    "Kalshi", "Polymarket", "Betfair", "Smarkets", "Matchbook", "ProphetX", "Prophet Exchange", "Novig", "Sporttrade")
# Those of BOOK_NAMES that are ordinary words, so that only their capitals mark them as names ("the pinnacle of his
# game", "a matchbook"): these count as they stand above and in full capitals, and no other way. One that opens a
# sentence drops its paragraph, and is counted.
ORDINARY_BOOKS = ("Pinnacle", "Sports Interaction", "Matchbook")

# A signed price: "+" or "-" (fold() has made the Unicode minus and the en dash a "-") and exactly three or four digits,
# "+1,200" among them. Not one: more or fewer digits ("+12", "-110.5"), a sign that follows a digit (the season
# "2025-2026", a date, a telephone's "555-1234"), a year joined to a word ("mid-2025"), the hyphen of "top-100" and
# "sub-900", and an international telephone number: after its "+", an area code or none, then three digits and three or
# four, one separator throughout. (A table row's games, wins and averages after a price do not make one.) A hyphen
# after any other word may be a price's sign ("TOR-150"), so "Section-114" is dropped and counted. The one digit a price
# may follow is a half goal's, since a widget prints the two together ("-1.5+180"). No price starts with 0.
SIGNED_PRICE_RE = (r"(?:(?<![0-9])|(?<=\.5))(?!(?<=[A-Za-z])-(?:19|20)[0-9]{2}(?!\w))"
                   r"(?!(?:(?<=\b[Tt]op)|(?<=\bTOP)|(?<=\b[Ss]ub))-)"
                   r"(?!\+[0-9]{3,4}(?P<gap>[ .-])(?:\(?[0-9]{1,4}\)?(?P=gap))?[0-9]{3}(?P=gap)[0-9]{3,4}(?!\w))"
                   r"[+-][1-9](?:[0-9]{2,3}|,[0-9]{3})(?!\w)(?![.,-][0-9])")
# What a price is counted under in Trimmed.dropped_market.
SIGNED_PRICE = "signed price"

# ---------------------------------------------------------------------------
# The shown time
# ---------------------------------------------------------------------------

# Why a page has no shown time. "unreadable": a value is there and it is not one this reader can state as an instant (an
# impossible date or another format beside an offset, a JSON-LD block that does not parse, a value that is not text).
NOT_SHOWN, NO_OFFSET, AMBIGUOUS, UNREADABLE = "not shown", "no offset", "ambiguous", "unreadable"
# The run before the offset is bounded: unbounded, 40 kB of ":00:00..." in one attribute took seconds, and the time
# grew with the square of its length.
HAS_OFFSET_RE = r":[0-9]{2}[0-9:., ]{0,24}(?:[Zz]|[+-][0-9]{2}:?[0-9]{2})\Z"


def decode(body: bytes, content_type: str = "") -> str:
    """The page's bytes as text, in the encoding a browser would read it in (BYTE_MARKS says the order). A charset that
    Python does not know, or that no page is written in (PAGE_CODECS), is passed over as one not given; a byte that the
    encoding does not hold becomes the replacement mark."""
    start = body[:META_BYTES].decode("latin-1")     # byte for byte
    for mark, encoding in BYTE_MARKS:
        if start.startswith(mark):
            return body[len(mark):].decode(encoding, "replace")
    for found, in_page in ((re.search(CHARSET_RE, content_type, re.I), False),
                           (re.search(META_CHARSET_RE, start, re.I), True)):
        encoding = _encoding(found.group(1)) if found else None
        if encoding is not None:
            # A page that could be read far enough to find the word is not in UTF-16: HTML has it mean UTF-8.
            return body.decode("utf-8" if in_page and encoding.startswith("utf-16") else encoding, "replace")
    try:
        return body.decode("utf-8")
    except UnicodeDecodeError:
        return body.decode("windows-1252", "replace")


def _encoding(label: str) -> str | None:
    try:
        name = codecs.lookup(label).name
    except LookupError:
        return None
    return "windows-1252" if name in AS_1252 else name if name in PAGE_CODECS else None


# No page means a character by this many digits, and Python's parser raises on more than 4,300 of them. Such a reference
# is read as the first number that is no character's, which gives the replacement mark, as in a browser.
LONG_REF_RE = r"&#[0-9]{1000,}"


class _Page(HTMLParser):
    """One page, read once by the standard library's tokenizer: its paragraphs, and the raw values of the three places
    a publication time may stand in. A <head>, a <title> or an <svg> with no end tag ends where the page's content
    plainly goes on (_close_implied); a <script>, a <noscript> or a <template> with none runs to the page's end, as it
    does in a browser."""

    # Pinned, because the versions of the standard library differ here: the text inside <script> and <style> alone is
    # raw. Newer ones also read a <title> as raw text, and lose the rest of the page to one left open inside an <svg>.
    CDATA_CONTENT_ELEMENTS = ("script", "style")
    RCDATA_CONTENT_ELEMENTS = ()

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.paragraphs: list[str] = []
        self.meta: list[tuple[str, str]] = []       # (property or name, content)
        self.time: list[str] = []                   # <time datetime="...">
        self.ld: list[str] = []                     # each JSON-LD block, whole
        self._buf: list[str] = []
        self._skip: list[str] = []                  # the open elements whose text is left out, outermost first
        self._open = Counter()                      # how many of each are in _skip: a tag costs the same at any depth
        self._ld: list[str] | None = None           # the JSON-LD block being read

    def _flush(self) -> None:
        text = " ".join("".join(self._buf).translate(_DROP).split())
        self._buf.clear()
        if text:
            self.paragraphs.append(text)

    def _pop(self) -> str:
        tag = self._skip.pop()
        self._open[tag] -= 1
        return tag

    def _close_implied(self, tag: str) -> None:
        if tag in BLOCKS:                           # one inside an <svg>'s own <foreignObject> does not end the <svg>
            while self._skip[-1:] in (["title"], ["svg"]):
                self._pop()
        if self._skip[-1:] == ["head"] and tag not in HEAD_CONTENT:
            self._pop()

    def handle_starttag(self, tag, attrs):
        self._close_implied(tag)
        given = {k: v or "" for k, v in reversed(attrs)}            # an attribute written twice: the first one counts
        if len(self._skip) == self._open["head"]:                   # in the page itself or its <head>
            if tag == "meta":
                self.meta += [(given[k].strip().lower(), given.get("content", "")) for k in ("property", "name")
                              if k in given]
            elif tag == "time" and "datetime" in given:
                self.time.append(given["datetime"])
            elif tag == "script" and given.get("type", "").split(";")[0].strip().lower() == LD_JSON:
                self._ld = []
        if tag in SKIPPED or (tag == "foreignobject" and self._skip[-1:] == ["svg"]):
            self._skip.append(tag)
            self._open[tag] += 1
        elif not self._skip:
            self._break(tag)

    def handle_endtag(self, tag):
        if tag == "script":
            self._end_ld()
        if self._open[tag]:
            while self._pop() != tag:
                pass
        elif not self._skip:
            self._break(tag)

    def _break(self, tag: str) -> None:
        if tag in BLOCKS:
            self._flush()
        elif tag in SPACED:
            self._buf.append(" ")

    def _end_ld(self) -> None:
        if self._ld is not None:
            self.ld.append("".join(self._ld))
            self._ld = None

    def handle_data(self, data):
        if self._ld is not None:
            self._ld.append(data)
        elif not self._skip:
            self._buf.append(data)

    def parse_comment(self, i, report=True):
        """One comment, ended as a browser ends it: "<!-->" is a whole one, "--!>" ends one, and one with no end runs
        to the page's end. Older versions of the standard library hide the text after "<!-->" or show an open one."""
        end = re.compile(r"<!--(?:-?>|.*?--!?>)", re.S).match(self.rawdata, i)
        return end.end() if end else len(self.rawdata)

    def parse_html_declaration(self, i):
        """ "<![if ...]>" and "<![CDATA[" are comments up to the next ">", as in a browser: older versions of the
        standard library raise on the first and hide what follows the second."""
        if not self.rawdata.startswith("<![", i):
            return super().parse_html_declaration(i)
        end = self.rawdata.find(">", i)
        return end + 1 if end >= 0 else len(self.rawdata)

    def finish(self) -> "_Page":
        self.close()
        self._end_ld()
        self._flush()
        return self


def _page(html: str) -> _Page:
    p = _Page()
    p.feed(re.sub(LONG_REF_RE, "&#1114112", html))
    return p.finish()


def paragraphs(html: str) -> list[str]:
    """The page's visible text, one entry per block element in page order: whitespace collapsed, entities decoded, the
    SKIPPED elements left out, a table row one entry. It never raises on broken HTML. Text that only a style sheet or a
    script hides is not told apart: neither is run."""
    return _page(html).paragraphs


def fold(text: str) -> str:
    """The copy that is matched: accents dropped, LETTERS and MARKS in their plain form, case kept."""
    split = unicodedata.normalize("NFD", text)
    return "".join(c for c in split if not unicodedata.combining(c)).translate(_PLAIN)


def _named(name: str, folded: str) -> bool:
    """`name` stands in the folded text as whole words, whatever its case, with a capital at the start of one of them:
    so "the price" is not a goalie named Price and "a wild night" is not a club."""
    words = WHOLE % r"\s+".join(re.escape(w) for w in fold(name).split())
    return _capital(words, folded)


def _capital(pattern: str, folded: str) -> bool:
    return any(any(w[0].isupper() for w in m.group().split()) for m in re.finditer(pattern, folded, re.I))


def surname(stored_name) -> str | None:
    """A pool name's surname: every word after the first ("J. Doe" gives "Doe"). None for a name with no second word
    and for an unknown name: it can match nothing, and a caller can count it."""
    return " ".join(str(stored_name or "").split()[1:]) or None


def _listed(words) -> str:
    """One pattern of these listed words, each whole and as SPELLED lets it be printed."""
    alternatives = "|".join(words)
    for char, printed in SPELLED.items():
        alternatives = alternatives.replace(char, printed)
    return WHOLE % alternatives


def market_word(paragraph: str) -> str | None:
    """The first of the ruled list that stands in this paragraph, in the list's own order: the listed word (a plural or
    an inflected form gives the word it is a form of), then SIGNED_PRICE, then a book's or an exchange's name."""
    text = fold(paragraph)
    for word in MARKET_WORDS:
        if re.search(_listed((word, *MARKET_FORMS.get(word, ()))), text, re.I):
            return word
    if re.search(SIGNED_PRICE_RE, text):
        return SIGNED_PRICE
    return next((b for b in BOOK_NAMES if _book(b, text)), None)


def _book(name: str, folded: str) -> bool:
    """A book's or an exchange's name stands whole in the folded text: a coined one in any capitals, one of
    ORDINARY_BOOKS as listed or in full capitals."""
    if name in ORDINARY_BOOKS:
        return any(re.search(WHOLE % re.escape(n), folded) for n in (name, name.upper()))
    return bool(re.search(WHOLE % re.escape(name), folded, re.I))


@dataclass(frozen=True)
class Trimmed:
    """A page trimmed for one game. Every paragraph is in exactly one count: kept, dropped_market or dropped_other."""
    text: str | None            # the kept paragraphs, a blank line between two; None when none is left: no observation
    kept: int
    dropped_market: Counter     # kept by an arm, then dropped by the market check: how many, by market_word's answer
    dropped_other: int          # held by no arm of the trim, whatever else they say
    arms: Counter               # the paragraphs of `kept`, by the first arm that held them; read by the trim's tests


def _day(game_date_et) -> date:
    """The game's date. An instant is refused: the date is the US Eastern one, and the caller is who converts."""
    if isinstance(game_date_et, str) and re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}", game_date_et):
        try:
            return date.fromisoformat(game_date_et)
        except ValueError:
            pass
    elif isinstance(game_date_et, date) and not isinstance(game_date_et, datetime):
        return game_date_et
    raise store.Refused("the game's date must be a date or YYYY-MM-DD, the US Eastern one, never an instant")


def _date_patterns(day: date) -> tuple[tuple[str, ...], tuple[str, ...]]:
    """(DATE_WORDS, DATE_NUMBERS) for this day."""
    names = MONTHS[day.month - 1]
    say = {"months": "|".join((names[0], *(n + r"\.?" for n in names[1:]))), "month": names[0], "mon": day.month,
           "day": day.day, "year": f"{day.year:04d}", "yy": f"{day.year % 100:02d}", "iso": day.isoformat(),
           "weekday": WEEKDAYS[day.weekday()], "any_month": "|".join(n for m in MONTHS for n in m)}
    return tuple(p % say for p in DATE_WORDS), tuple(p % say for p in DATE_NUMBERS)


def trim(paragraphs, home: str, away: str, pool, game_date_et) -> Trimmed:
    """The page's paragraphs for ONE game: the three arms of the trim, then the market check on what they hold.

    `home` and `away` are the clubs' stored names, `pool` the stored names of both clubs' goalies ("J. Doe"), and
    `game_date_et` the game's US Eastern date. The arms, in order, the first that holds a paragraph being its arm:
    "pool" (a pool goalie's surname), "clubs_and_date" (a form of each club and the game's date; "tonight" is not the
    date) and "goalie_word". The check comes after, so an odds paragraph that no arm holds is not a market drop."""
    surnames = tuple(dict.fromkeys(s for s in map(surname, pool) if s))
    clubs = (club_forms(home), club_forms(away))
    date_words, date_numbers = _date_patterns(_day(game_date_et))
    goalie_words = WHOLE % "|".join(GOALIE_WORDS + GOALIE_PLURALS).replace(" ", r"\s+")

    def arm(text: str) -> str | None:
        if any(_named(s, text) for s in surnames):
            return "pool"
        if all(any(_named(f, text) for f in forms) for forms in clubs) and (
                any(_capital(p, text) for p in date_words) or any(re.search(p, text) for p in date_numbers)):
            return "clubs_and_date"
        return "goalie_word" if re.search(goalie_words, text, re.I) else None

    kept, arms, market, other = [], Counter(), Counter(), 0
    for paragraph in paragraphs:
        held_by = arm(fold(paragraph))
        if held_by is None:
            other += 1
            continue
        word = market_word(paragraph)
        if word is not None:
            market[word] += 1
            continue
        kept.append(paragraph)
        arms[held_by] += 1
    return Trimmed("\n\n".join(kept) or None, len(kept), market, other, arms)


def _ld_dates(block: str) -> list[str | None]:
    """Every "datePublished" of one JSON-LD block, at any depth, a key written twice included. None stands for one that
    is there and is not text, or for a block that names one and does not parse."""
    found: list[str | None] = []

    def pairs(items):
        found.extend(v if isinstance(v, str) else None for k, v in items if k == "datePublished" and v is not None)
        return dict(items)

    try:
        json.loads(block, object_pairs_hook=pairs, strict=False)
    except (ValueError, RecursionError):
        return [None] if "datePublished" in block else []
    return found


def _instant(value: str | None) -> tuple[str | None, str | None]:
    """(UTC ISO, None) for a date and time with its offset, else (None, why)."""
    if re.fullmatch(INSTANT_RE, value or "") is None:
        return None, NO_OFFSET if value is not None and not re.search(HAS_OFFSET_RE, value) else UNREADABLE
    try:
        return utc_stamp(value, "the shown time"), None
    except store.Refused:
        return None, UNREADABLE


def shown_time(html: str, rule: str) -> tuple[str | None, str | None]:
    """The page's own publication time by this one rule: ("YYYY-MM-DDTHH:MM:SSZ", None), or (None, the cause).

    A value counts only with an explicit offset or Z. The same instant given twice is one value; two values that differ
    are AMBIGUOUS, a value that does not count among them, since which one is the page's would be a guess."""
    if rule not in SHOWN_TIME_RULES:
        raise store.Refused(f"the shown-time rule is not one of {', '.join(SHOWN_TIME_RULES)}")
    page = _page(html)
    if rule == "meta:article:published_time":
        values = [content for key, content in page.meta if key == "article:published_time"]
    elif rule == "jsonld:datePublished":
        values = [v for block in page.ld for v in _ld_dates(block)]
    elif rule == "time:datetime":
        values = page.time
    else:                                           # "none": this site shows no time the reader can use
        values = []
    found = {}
    for value in values:
        value = value if value is None else value.strip()
        if value != "":
            read = _instant(value)
            found[read[0] or value] = read
    if not found:
        return None, NOT_SHOWN
    return next(iter(found.values())) if len(found) == 1 else (None, AMBIGUOUS)


def _lists() -> dict:
    """Every list and pattern that decides what the functions above give, by name. A test holds that no constant of this
    module is missing from it."""
    return {"AS_1252": AS_1252, "BLOCKS": BLOCKS, "BOOK_NAMES": BOOK_NAMES, "BYTE_MARKS": BYTE_MARKS,
            "CHARSET_RE": CHARSET_RE, "CLUBS": CLUBS, "DATE_NUMBERS": DATE_NUMBERS,
            "DATE_WORDS": DATE_WORDS, "GOALIE_PLURALS": GOALIE_PLURALS, "GOALIE_WORDS": GOALIE_WORDS,
            "HAS_OFFSET_RE": HAS_OFFSET_RE, "HEAD_CONTENT": HEAD_CONTENT, "INSTANT_RE": INSTANT_RE,
            "INVISIBLE": INVISIBLE, "LD_JSON": LD_JSON, "LETTERS": LETTERS, "LONG_REF_RE": LONG_REF_RE,
            "MARKET_FORMS": MARKET_FORMS, "MARKET_WORDS": MARKET_WORDS, "MARKS": MARKS, "META_BYTES": META_BYTES,
            "META_CHARSET_RE": META_CHARSET_RE, "MONTHS": MONTHS, "ORDINARY_BOOKS": ORDINARY_BOOKS,
            "OTHER_DAY": OTHER_DAY, "OTHER_YEAR": OTHER_YEAR, "PAGE_CODECS": PAGE_CODECS,
            "SHOWN_TIME_RULES": SHOWN_TIME_RULES, "SIGNED_PRICE_RE": SIGNED_PRICE_RE, "SKIPPED": SKIPPED,
            "SPACED": SPACED, "SPELLED": SPELLED, "WEEKDAYS": WEEKDAYS, "WHOLE": WHOLE}


def text_version() -> str:
    """"<CODE_NUMBER>.<the first 12 hex of the sha256 over the canonical JSON of _lists()>"."""
    canonical = json.dumps(_lists(), sort_keys=True, separators=(",", ":"))
    return f"{CODE_NUMBER}.{hashlib.sha256(canonical.encode('utf-8')).hexdigest()[:12]}"
