"""
THE NHL CLUBS' NAMES, as data (lane inferred-layer, PR 2; ARCHITECT 2026-12-03, addendum 634 item 2(d)): what a page
may call each of the 32 clubs, so that the trim (inferred_text.py) can tell a paragraph that "names both clubs and the
date".

- THE KEY is the club's name as api-sports serves it and sports.db stores it (addendum 341 item 2 lists the 32).
- "city" is None where two clubs share it: "New York" alone names neither the Rangers nor the Islanders.
- "also" holds the common short names and spellings. Three-letter codes (TOR, CAR, VAN) are left out: several are
  ordinary words once case is ignored.
- NO FORM NAMES TWO CLUBS (a test pins it), and an unknown name is never guessed at: club_forms gives it back alone.

The whole table is part of the builder's version (inferred_text.text_version), so a changed name starts a new lineage.
"""
from __future__ import annotations

CLUBS: dict[str, dict] = {
    "Anaheim Ducks": {"nickname": "Ducks", "city": "Anaheim", "also": ()},
    "Boston Bruins": {"nickname": "Bruins", "city": "Boston", "also": ()},
    "Buffalo Sabres": {"nickname": "Sabres", "city": "Buffalo", "also": ()},
    "Calgary Flames": {"nickname": "Flames", "city": "Calgary", "also": ()},
    "Carolina Hurricanes": {"nickname": "Hurricanes", "city": "Carolina", "also": ("Canes",)},
    "Chicago Blackhawks": {"nickname": "Blackhawks", "city": "Chicago", "also": ("Hawks",)},
    "Colorado Avalanche": {"nickname": "Avalanche", "city": "Colorado", "also": ("Avs",)},
    "Columbus Blue Jackets": {"nickname": "Blue Jackets", "city": "Columbus", "also": ("Jackets",)},
    "Dallas Stars": {"nickname": "Stars", "city": "Dallas", "also": ()},
    "Detroit Red Wings": {"nickname": "Red Wings", "city": "Detroit", "also": ("Wings",)},
    "Edmonton Oilers": {"nickname": "Oilers", "city": "Edmonton", "also": ()},
    "Florida Panthers": {"nickname": "Panthers", "city": "Florida", "also": ()},
    "Los Angeles Kings": {"nickname": "Kings", "city": "Los Angeles", "also": ("L.A.",)},
    "Minnesota Wild": {"nickname": "Wild", "city": "Minnesota", "also": ()},
    "Montreal Canadiens": {"nickname": "Canadiens", "city": "Montreal", "also": ("Habs",)},
    "Nashville Predators": {"nickname": "Predators", "city": "Nashville", "also": ("Preds",)},
    "New Jersey Devils": {"nickname": "Devils", "city": "New Jersey", "also": ()},
    "New York Islanders": {"nickname": "Islanders", "city": None, "also": ("Isles",)},
    "New York Rangers": {"nickname": "Rangers", "city": None, "also": ()},
    "Ottawa Senators": {"nickname": "Senators", "city": "Ottawa", "also": ("Sens",)},
    "Philadelphia Flyers": {"nickname": "Flyers", "city": "Philadelphia", "also": ()},
    "Pittsburgh Penguins": {"nickname": "Penguins", "city": "Pittsburgh", "also": ("Pens",)},
    "San Jose Sharks": {"nickname": "Sharks", "city": "San Jose", "also": ()},
    "Seattle Kraken": {"nickname": "Kraken", "city": "Seattle", "also": ()},
    "St. Louis Blues": {"nickname": "Blues", "city": "St. Louis", "also": ("St Louis", "Saint Louis")},
    "Tampa Bay Lightning": {"nickname": "Lightning", "city": "Tampa Bay", "also": ("Tampa", "Bolts")},
    "Toronto Maple Leafs": {"nickname": "Maple Leafs", "city": "Toronto", "also": ("Leafs",)},
    "Utah Mammoth": {"nickname": "Mammoth", "city": "Utah", "also": ()},
    "Vancouver Canucks": {"nickname": "Canucks", "city": "Vancouver", "also": ()},
    "Vegas Golden Knights": {"nickname": "Golden Knights", "city": "Vegas", "also": ("Knights",)},
    "Washington Capitals": {"nickname": "Capitals", "city": "Washington", "also": ("Caps",)},
    "Winnipeg Jets": {"nickname": "Jets", "city": "Winnipeg", "also": ()},
}


def club_forms(full_name: str) -> tuple[str, ...]:
    """Every form that names this club: the stored name, the nickname, the city when it is this club's alone, and the
    short names. A name the table does not hold gives itself alone, never a guess at which club it is."""
    club = CLUBS.get(full_name)
    if club is None:
        return (full_name,)
    return tuple(f for f in (full_name, club["nickname"], club["city"], *club["also"]) if f)
