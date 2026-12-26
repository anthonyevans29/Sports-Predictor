"""THE BACKUP SOURCE's CAPTURE (ARCHITECT 2026-12-03, addendum 645 items 2-3; the plan #1244 as ruled by addendum 654
item 2, Q1 to Q16; addendum 655 closes Q7). Host only. One request to the backup source per clean NFL or Premier League
closing run, its answer stored in a file of the host's own, paired to our games through tables that live on the host.

    python deploy/hosting/odds_capture.py --family NFL|SOCCER --run-id <closing run id> --closing-file exports/<name>

It is started by the closing run alone (deploy/hosting/closing.py, _capture: one child-process argv, never an import,
Q16), under the chain lock: by a run by hand after its closing's own receipt line, by the watch after the tick's last
due closing (Q14 as built). Nothing else names it.

WHAT IT DOES, in order (each refusal is one receipt line with its code, and a refusal line in the capture's file
where that file is usable; nothing is asked after a refusal):
  NOT_HOST     SP_EXPORTS_MIRROR_ROLE is not host (645 item 2: the host asks, nothing else does).
  NO_LOCK      the chain lock is not held by the caller (sp_common.HELD_ENV): the day's count cannot race.
  NO_FILE      SP_ODDS_CAPTURE_FILE unset (Q5: a host.env NAME, no fallback); BAD_FILE: the path is under the
               checkout, under data/, under the backups folder, is the receipts log, or its folder does not exist.
  NO_TABLE     SP_ODDS_CAPTURE_TABLES unset, or the family's table file absent (Q11/Q12, reading B: the tables live on
               the host, placed by the architect's block; the repo ships the machinery alone); BAD_TABLE: a table the
               strict loader refuses, or whose competition or season is not the closing's games'.
  NO_GAMES     the closing file names no game, or is not this run's (BAD_CLOSING), or the database read fails (DB_ERROR).
  STARTED      a game of the closing has kicked off by the time the capture would ask (a capture queued after the
               tick's closings, Q14): no in-play price is ever stored as the close.
  NO_KEY       ODDS_API_KEY empty in the checkout's .env (Q15: read straight from that file, the environment ignored).
  CAP_DAY      12 asks already in the file this UTC day, both sports together (645 item 3(c)).
  CAP_CREDITS  the newest answer line that carries the remaining-credits header read under 50, or carries it in a
               form that does not read as a finite number, or was cut short in the file (law 4: an unknown never
               counts for the cap). Q3: while the service has never answered (no answer line with a status), the
               request goes, its ask line saying "credits unknown"; once it has answered and no answer carried the
               header, the capture refuses.
Then ONE request (the key in the x-api-key header, never in the address: Q4; a redirect is never followed, so the key
goes to no second address), an ask line before it and an answer line
after it (status and the credits headers as served: Q6), and one game line per game of ours that paired (Q6's fields).
HTTP_ERROR / TIMEOUT / BAD_ANSWER: the answer line says what came back; nothing is paired.

THE RECEIPT (kind odds_capture, Q13): OUR OWN STATES ONLY: family, run id, closing file, code, asked, our games, paired,
unpaired, each table file's sha256 and the seconds. The credits, the status and any text of the service's stay in the
capture's file. Its exit is 0 always (Q2 (i)): the line is read and listed, never stops a tag or a deploy.

THE KEY: its exact value is masked in everything this script writes or prints, beside sp_common.redact (whose value
pass reads the environment first, which this script ignores), so a different value in the environment leaves no gap.

THE FENCE (645 item 3(g)): stdlib and sp_common only, nothing of src/; nothing of the Desk, an export, a page, the
bulletin or the mirror imports this module or opens its file or its tables (tests/test_odds_capture_645.py).
"""
from __future__ import annotations

import argparse
import json
import math
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timedelta, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import sp_common as c  # noqa: E402

KIND = "odds_capture"
FILE_SETTING = "SP_ODDS_CAPTURE_FILE"          # Q5: the capture's file, a host.env NAME, refused when unset
TABLES_SETTING = "SP_ODDS_CAPTURE_TABLES"      # Q11/Q12 (B): the folder of the host's tables, a host.env NAME
ROLE_SETTING = "SP_EXPORTS_MIRROR_ROLE"        # closing.ROLE_SETTING (this module never imports closing; pinned)
KEY_NAME = "ODDS_API_KEY"                      # 645 item 3(f): on both redaction lists (pinned)
KEY_HEADER = "x-api-key"                       # Q4: the request header 643's console answered HTTP 200 to
CREDIT_HEADERS = ("x-requests-remaining", "x-requests-used", "x-requests-last")   # Q4: as served
CAP_DAY = 12                                   # 645 item 3(c): no more than 12 requests in a UTC day
CAP_CREDITS = 50                               # 645 item 3(c): none when the remaining credits last read under 50
SOCKET_TIMEOUT_S = 10                          # the request's own bound; the closing's bound on this process is 20 s
PAIR_WINDOW = timedelta(hours=2)               # Q8: the served kickoff within two hours of ours
BASE_URL = "https://api.the-odds-api.com/v4/sports/{sport}/odds/"   # 700 item 1(c): the form every console proved
# Per family (645 item 3(a)): the sport key asked, the regions, the market, the table file and its provider key.
FAMILY = {
    "SOCCER": {"sport": "soccer_epl", "regions": "uk,eu", "table": "PL.json", "key": "api_football",
               "draw": True},
    "NFL": {"sport": "americanfootball_nfl", "regions": "us", "table": "NFL.json", "key": "api_american_football",
            "draw": False},
}
MARKET = "h2h"                                 # 645 item 3(a): the head-to-head market only
DRAW_NAME = "Draw"                             # the soccer draw outcome, paired by its outcome, outside the table
TABLE_TOP = ("service", "competition", "season", "ruled", "lines")
TABLE_LINE = ("name", "key", "id")
SERVICE = "the_odds_api"


class Refusal(Exception):
    """A refusal: its code (the receipt's) and a detail of our own (never the service's text)."""

    def __init__(self, code: str, detail: str = ""):
        super().__init__(code)
        self.code, self.detail = code, detail


# ------------------------------------------------------------------------------------------------------- masking --
class Mask:
    """The exact key value, masked beside sp_common.redact, in every string this script writes or prints."""

    def __init__(self, key: str | None = None):
        self.key = key or ""

    def s(self, text: str) -> str:
        if self.key:
            text = text.replace(self.key, "[REDACTED]")
        return c.redact(text)

    def obj(self, o):
        """Every string of a JSON-shaped value masked one by one (never the serialised line: a pattern match across
        a closing quote would break the line's JSON)."""
        if isinstance(o, str):
            return self.s(o)
        if isinstance(o, dict):
            return {self.s(str(k)): self.obj(v) for k, v in o.items()}
        if isinstance(o, (list, tuple)):
            return [self.obj(v) for v in o]
        return o


# --------------------------------------------------------------------------------------------------- the tables --
def load_table(p: Path, family: str) -> dict:
    """The strict loader (the kalshi_table.load line rules, a top level of its own): exactly {service, competition,
    season, ruled, lines}; each line exactly {name, key, id}, non-empty stripped strings; one provider key, the
    family's; no duplicate name, no two names equal under case-folding, no duplicate id. Raises Refusal("BAD_TABLE")."""
    want = FAMILY[family]["key"]
    try:
        doc = json.loads(p.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, ValueError) as e:
        raise Refusal("BAD_TABLE", f"{p.name}: unreadable ({type(e).__name__})") from None
    if not isinstance(doc, dict) or sorted(doc) != sorted(TABLE_TOP):
        raise Refusal("BAD_TABLE", f"{p.name}: the top level is not exactly {', '.join(TABLE_TOP)}")
    for k in ("service", "competition", "season", "ruled"):
        v = doc[k]
        if not isinstance(v, str) or not v.strip() or v != v.strip():
            raise Refusal("BAD_TABLE", f"{p.name}: {k} is not a non-empty stripped string")
    if doc["service"] != SERVICE:
        raise Refusal("BAD_TABLE", f"{p.name}: service is not {SERVICE}")
    lines = doc["lines"]
    if not isinstance(lines, list) or not lines:
        raise Refusal("BAD_TABLE", f"{p.name}: lines is not a non-empty list")
    names, folded, ids = {}, set(), set()
    for i, ln in enumerate(lines, 1):
        if not isinstance(ln, dict) or sorted(ln) != sorted(TABLE_LINE):
            raise Refusal("BAD_TABLE", f"{p.name}: line {i} is not exactly {', '.join(TABLE_LINE)}")
        for k in TABLE_LINE:
            v = ln[k]
            if not isinstance(v, str) or not v.strip() or v != v.strip():
                raise Refusal("BAD_TABLE", f"{p.name}: line {i}: {k} is not a non-empty stripped string")
        if ln["key"] != want:
            raise Refusal("BAD_TABLE", f"{p.name}: line {i}: key is not {want}")
        if ln["name"] in names or ln["name"].casefold() in folded:
            raise Refusal("BAD_TABLE", f"{p.name}: line {i}: a name twice")
        if ln["id"] in ids:
            raise Refusal("BAD_TABLE", f"{p.name}: line {i}: an id twice")
        names[ln["name"]] = ln["id"]
        folded.add(ln["name"].casefold())
        ids.add(ln["id"])
    return {"competition": doc["competition"], "season": doc["season"], "ruled": doc["ruled"], "names": names}


# ------------------------------------------------------------------------------------------------------ the file --
def capture_path() -> Path:
    """Q5: SP_ODDS_CAPTURE_FILE, refused when unset (NO_FILE) or placed where 645 item 2 forbids (BAD_FILE)."""
    raw = (c.setting(FILE_SETTING) or "").strip()
    if not raw:
        raise Refusal("NO_FILE", f"{FILE_SETTING} unset")
    p = Path(raw)
    if not p.is_absolute():
        raise Refusal("BAD_FILE", f"{FILE_SETTING} is not an absolute path")
    p = p.resolve()
    forbidden = [("the checkout", c.REPO.resolve()), ("data/", (c.REPO / "data").resolve()),
                 ("the backups folder", Path(c.setting("SP_BACKUP_DIR")
                                             or Path.home() / "backups" / "sports-predictor").resolve()),
                 ("the database's folder", c.db_path().resolve().parent)]
    for what, d in forbidden:
        if p == d or d in p.parents:
            raise Refusal("BAD_FILE", f"{FILE_SETTING} is under {what}")
    if p == c.receipts_path().resolve():
        raise Refusal("BAD_FILE", f"{FILE_SETTING} is the receipts log")
    if not p.parent.is_dir():
        raise Refusal("BAD_FILE", f"{FILE_SETTING}'s folder does not exist")
    return p


def append_line(p: Path, line: dict, mask: Mask) -> None:
    """One JSON line appended (sp_common.append_receipt's form): nothing is rewritten, truncated or rotated. A file
    whose last line was cut short (a killed child, a full disk) gets a newline first, so the torn bytes never absorb
    this line: they stay one unparsed line of their own."""
    head = {k: line[k] for k in ("type", "ts") if k in line}     # first, so a line cut short still says what it was
    data = (json.dumps(mask.obj({**head, **line}), ensure_ascii=False) + "\n").encode("utf-8")
    with open(p, "ab") as f:
        if f.tell() > 0:
            with open(p, "rb") as r:
                r.seek(-1, 2)
                if r.read(1) != b"\n":
                    data = b"\n" + data
        f.write(data)


_ASK_MARK = re.compile(r'"type":\s*"ask"')
_ANSWER_MARK = re.compile(r'"type":\s*"answer"|"headers":\s*\{')
_TS = re.compile(r'"ts":\s*"(\d{4}-\d{2}-\d{2})')
_LEAD = '{"type": "'                    # append_line writes every line's type first, in json.dumps' own spacing
_COUNTED = ("ask", "answer")


def torn_types(text: str) -> set[str]:
    """What a line that does not parse may have been, of the two the cap counts (law 4: an unknown counts against the
    cap, never for it). Read by its leading type: cut inside or before the type's value, it is every type that value
    could still begin, so `{"type": "a` is both an ask and an answer and `{"ty` is unknown, so both. A line with no
    such lead (another writer's) is read by its marks."""
    t = text.strip()
    if not t:
        return set()
    if len(t) <= len(_LEAD):
        if _LEAD.startswith(t):
            return set(_COUNTED)
    elif t.startswith(_LEAD):
        part = re.match(r"[a-z_]*", t[len(_LEAD):]).group(0)
        closed = t[len(_LEAD) + len(part):len(_LEAD) + len(part) + 1] == '"'
        return {x for x in _COUNTED if (x == part if closed else x.startswith(part))}
    got = set()
    if _ASK_MARK.search(t):
        got.add("ask")
    if _ANSWER_MARK.search(t):
        got.add("answer")
    return got


def file_lines(p: Path) -> list[dict]:
    """The capture file's lines, read as bytes and decoded per line (a torn multi-byte character never stops a read).
    A line that does not parse and may have been an ask (torn_types) is kept as an ask (law 4: an unknown counts
    against the cap, never for it), dated by its own ts where one is readable, else counted today; one that may have
    been an answer is kept as an answer whose credits are unknown (cap_check refuses on it); one that may have been
    either is kept as both."""
    out = []
    try:
        with open(p, "rb") as f:
            for raw in f:
                text = raw.decode("utf-8", "replace")
                try:
                    d = json.loads(text)
                except ValueError:
                    kinds = torn_types(text)
                    if "ask" in kinds:
                        m = _TS.search(text)
                        out.append({"type": "ask", "ts": m.group(1) if m else None, "torn": True})
                    if "answer" in kinds:
                        out.append({"type": "answer", "torn": True})      # its credits are unknown
                    continue
                if isinstance(d, dict):
                    out.append(d)
    except FileNotFoundError:
        pass
    return out


def cap_check(lines: list[dict], now: datetime) -> dict:
    """645 item 3(c), counted from the file alone: (CAP_DAY) 12 or more ask lines this UTC day refuses; (CAP_CREDITS)
    the newest answer line carrying the remaining-credits header under 50 refuses. Returns {"credits": int or
    "unknown", "asks_today": n}; raises Refusal."""
    day = now.strftime("%Y-%m-%d")
    asks = sum(1 for d in lines if d.get("type") == "ask"
               and (str(d.get("ts") or "").startswith(day) or (d.get("torn") and d.get("ts") is None)))
    if asks >= CAP_DAY:
        raise Refusal("CAP_DAY", f"{asks} asks this UTC day (cap {CAP_DAY})")
    credits: int | str = "unknown"
    answers = [d for d in lines if d.get("type") == "answer"]
    for d in reversed(answers):
        if d.get("torn"):
            raise Refusal("CAP_CREDITS", "the newest answer line in the file was cut short: its credits are unknown")
        v = (d.get("headers") or {}).get(CREDIT_HEADERS[0])
        if v is None:
            continue
        try:
            f = float(str(v).strip())
        except (TypeError, ValueError):
            f = math.nan
        if not math.isfinite(f):
            raise Refusal("CAP_CREDITS", "the last remaining-credits header does not read as a number")
        credits = int(f)
        break
    if credits == "unknown" and any(d.get("status") is not None for d in answers):
        raise Refusal("CAP_CREDITS", "the service has answered and no answer carried the remaining-credits header")
    if isinstance(credits, int) and credits < CAP_CREDITS:
        raise Refusal("CAP_CREDITS", f"remaining credits under {CAP_CREDITS} at the last answer")
    return {"credits": credits, "asks_today": asks}


# --------------------------------------------------------------------------------------------- the closing's games --
def closing_games(rel: str, family: str, run_id: str) -> list:
    """The closing block's match_ids (closing.closing_doc), from this run's own closing file under the checkout."""
    p = (c.REPO / rel).resolve()
    exports = (c.REPO / "exports").resolve()
    if exports not in p.parents:
        raise Refusal("BAD_CLOSING", "the closing file is not under exports/")
    try:
        doc = json.loads(p.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, ValueError) as e:
        raise Refusal("BAD_CLOSING", f"the closing file is unreadable ({type(e).__name__})") from None
    blk = doc.get("closing") if isinstance(doc, dict) else None
    if not isinstance(blk, dict) or blk.get("family") != family or blk.get("run_id") != run_id:
        raise Refusal("BAD_CLOSING", "the closing file is not this run's")
    ids = [x for x in (blk.get("match_ids") or []) if isinstance(x, int) and not isinstance(x, bool)]
    if not ids:
        raise Refusal("NO_GAMES", "the closing names no game")
    return ids


def _ext(raw, key: str) -> str | None:
    """A team's provider id under `key` from its external_ids JSON, as a string (the table's ids are strings)."""
    try:
        d = json.loads(raw) if isinstance(raw, str) else (raw or {})
    except ValueError:
        return None
    v = d.get(key) if isinstance(d, dict) else None
    return None if v is None or isinstance(v, bool) else str(v).strip() or None


def _utc(v) -> datetime | None:
    """A stored utc_date (naive, read as UTC) or a served ISO time, as an aware UTC datetime."""
    if v is None:
        return None
    try:
        d = datetime.fromisoformat(str(v).strip().replace("Z", "+00:00").replace(" ", "T"))
    except ValueError:
        return None
    return d.replace(tzinfo=timezone.utc) if d.tzinfo is None else d.astimezone(timezone.utc)


def our_games(ids: list[int], key: str) -> list[dict]:
    """The closing's games from the live database, read-only (sp_common.ro_connect, mode=ro): the kickoff, the season,
    the competition code and each side's provider id under `key`. Nothing is written."""
    try:
        con = c.ro_connect(c.db_path())
    except Exception as e:  # noqa: BLE001
        raise Refusal("DB_ERROR", f"the database could not be opened read-only ({type(e).__name__})") from None
    try:
        q = ("SELECT m.id, m.utc_date, m.season, k.code, h.external_ids, a.external_ids FROM matches m "
             "JOIN teams h ON h.id = m.home_team_id JOIN teams a ON a.id = m.away_team_id "
             "JOIN competitions k ON k.id = m.competition_id WHERE m.id IN (%s)" % ",".join("?" * len(ids)))
        rows = con.execute(q, ids).fetchall()
    except Exception as e:  # noqa: BLE001
        raise Refusal("DB_ERROR", f"the database read failed ({type(e).__name__})") from None
    finally:
        con.close()
    by = {r[0]: r for r in rows}
    out = []
    for mid in ids:
        r = by.get(mid)
        if r is None:
            out.append({"match_id": mid, "kickoff": None, "season": None, "comp": None, "home": None, "away": None})
            continue
        out.append({"match_id": mid, "kickoff": _utc(r[1]), "season": r[2], "comp": r[3],
                    "home": _ext(r[4], key), "away": _ext(r[5], key)})
    return out


# ------------------------------------------------------------------------------------------------------ the ask --
def build_request(family: str, key: str) -> urllib.request.Request:
    """THE request (645 item 3(a), Q4): the family's sport key and regions, the head-to-head market, decimal prices and
    ISO times; the key in the x-api-key header and never in the address."""
    f = FAMILY[family]
    q = urllib.parse.urlencode({"regions": f["regions"], "markets": MARKET, "oddsFormat": "decimal",
                                "dateFormat": "iso"})
    url = BASE_URL.format(sport=f["sport"]) + "?" + q
    return urllib.request.Request(url, headers={KEY_HEADER: key, "Accept": "application/json"}, method="GET")


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    """A redirect is never followed: the key in the header goes to the one address built, never a second (a 3xx
    surfaces as an HTTPError: HTTP_ERROR)."""

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


OPENER = urllib.request.build_opener(_NoRedirect)


def fetch(req: urllib.request.Request) -> tuple[int | None, dict, bytes | None, str | None]:
    """(status, the credits headers as served, body, error code). The service's tests replace this."""
    try:
        with OPENER.open(req, timeout=SOCKET_TIMEOUT_S) as r:
            hdr = {h: r.headers.get(h) for h in CREDIT_HEADERS}     # kept before the body: the request was charged
            try:
                return r.status, hdr, r.read(), None
            except Exception as e:  # noqa: BLE001 - a body cut short (IncompleteRead, a reset, the socket bound)
                return r.status, hdr, None, "TIMEOUT" if "timed out" in str(e) else "BAD_ANSWER"
    except urllib.error.HTTPError as e:
        hdr = {h: (e.headers.get(h) if e.headers else None) for h in CREDIT_HEADERS}
        return e.code, hdr, None, "HTTP_ERROR"
    except (TimeoutError, OSError) as e:      # socket.timeout and URLError are OSErrors
        reason = getattr(e, "reason", e)
        return None, {}, None, "TIMEOUT" if isinstance(reason, TimeoutError) or "timed out" in str(reason) \
            else "HTTP_ERROR"
    except Exception:  # noqa: BLE001 - http.client's own (BadStatusLine, a malformed answer): never a raise
        return None, {}, None, "HTTP_ERROR"


# ----------------------------------------------------------------------------------------------------- pairing --
def pair(events: list, games: list[dict], names: dict, draw: bool, asked: datetime | None = None) -> dict:
    """645 item 3(e): a served game pairs to ours by BOTH names through the table and the kickoff within PAIR_WINDOW,
    either way round, when it fits exactly one of our games and no other served game fits that one (a served game
    that fits several of ours counts against each of them); anything else is counted (ambiguous: the served games
    involved) and never stored under a guess (the Kalshi matcher's rule). Returns {match_id: (event, orientation)},
    orientation "same" (served home is our home) or "swapped", and the counts. A served game whose own kickoff is at or
    before `asked` (the time asked) is in play by the service's schedule: it never pairs and spoils every game of ours
    it fits (counted served_started), so a schedule that differs from ours never stores an in-play price as a close."""
    fits: dict[int, list] = {}
    started: set = set()
    served_not_ours = 0
    many: list = []                     # served games that fit more than one of ours
    for ev in events:
        if not isinstance(ev, dict):
            served_not_ours += 1
            continue
        h, a = names.get(ev.get("home_team")), names.get(ev.get("away_team"))
        ko = _utc(ev.get("commence_time"))
        cand = []
        if h and a and ko:
            for g in games:
                if g["kickoff"] is None or abs(g["kickoff"] - ko) > PAIR_WINDOW:
                    continue
                if (g["home"], g["away"]) == (h, a):
                    cand.append((g["match_id"], "same"))
                elif (g["home"], g["away"]) == (a, h):
                    cand.append((g["match_id"], "swapped"))
        if not cand:
            served_not_ours += 1
            continue
        if len(cand) > 1:
            many.append(id(ev))
        if asked is not None and ko <= asked:
            started.add(id(ev))
        for mid, orient in cand:        # every fit counts against a game, a many-fit served game's included
            fits.setdefault(mid, []).append((ev, orient))
    paired, bad = {}, set(many) | started
    for mid, evs in fits.items():
        if len(evs) == 1 and id(evs[0][0]) not in bad:
            paired[mid] = evs[0]
        else:
            bad.update(id(e) for e, _ in evs)
    return {"paired": paired, "served_not_ours": served_not_ours, "ambiguous": len(bad - started),
            "served_started": len(started)}


def side_of(outcome: str, ev: dict, orientation: str, draw: bool) -> str | None:
    """Our side beside a served outcome name (Q6): home, away, or draw (by its outcome, outside the table)."""
    if draw and outcome == DRAW_NAME:
        return "draw"
    if outcome == ev.get("home_team"):
        return "home" if orientation == "same" else "away"
    if outcome == ev.get("away_team"):
        return "away" if orientation == "same" else "home"
    return None


def game_line(g: dict, ev: dict, orientation: str, draw: bool, asked_at: str, run_id: str, rel: str) -> dict:
    """One line per game of ours that paired (645 item 3(d) and Q6): our match id, the kickoff, the time asked, the
    service's event id, the served kickoff, and per book its key, its own last-update time, the market's last update
    and the prices under the served outcome names with our side beside each."""
    books = []
    for b in ev.get("bookmakers") or []:
        if not isinstance(b, dict):
            continue
        mk = next((m for m in (b.get("markets") or []) if isinstance(m, dict) and m.get("key") == MARKET), None)
        if mk is None:
            continue
        books.append({"key": b.get("key"), "last_update": b.get("last_update"),
                      "market_last_update": mk.get("last_update"),
                      "prices": [{"name": o.get("name"), "price": o.get("price"),
                                  "side": side_of(o.get("name"), ev, orientation, draw)}
                                 for o in (mk.get("outcomes") or []) if isinstance(o, dict)]})
    return {"type": "game", "run_id": run_id, "closing_file": rel, "match_id": g["match_id"],
            "kickoff": g["kickoff"].strftime("%Y-%m-%dT%H:%M:%SZ"), "asked_at": asked_at, "event_id": ev.get("id"),
            "served_kickoff": ev.get("commence_time"), "orientation": orientation, "books": books}


# -------------------------------------------------------------------------------------------------------- the run --
def capture(family: str, run_id: str, rel: str, now: datetime | None = None, publication: str | None = None) -> dict:
    """One capture run: the refusals in order, then the ask. Returns the receipt (our own states only, Q13); never
    raises a Refusal (it becomes the code). `publication` "pending": the closing's mirror publication had not been
    pushed when the capture was asked (ARCHITECT 2026-12-20, addendum 739 item 2 Q3: "its line says the publication
    was pending"); it changes nothing else."""
    t0 = time.time()
    now = now or c.utc_now()
    rec = {"kind": KIND, "family": family, "run_id": run_id, "closing_file": rel, "code": None, "asked": False,
           "exit": 0, **({"publication": publication} if publication else {})}
    mask = Mask()
    path: Path | None = None
    try:
        if family not in FAMILY:
            raise Refusal("BAD_FAMILY", "the families are " + ", ".join(FAMILY))
        if (c.setting(ROLE_SETTING) or "").strip() != "host":
            raise Refusal("NOT_HOST", f"{ROLE_SETTING} is not host")
        if not c.lock_held_by_caller():
            raise Refusal("NO_LOCK", "the chain lock is not held by the closing that started this")
        path = capture_path()
        folder = (c.setting(TABLES_SETTING) or "").strip()
        if not folder:
            raise Refusal("NO_TABLE", f"{TABLES_SETTING} unset")
        tp = Path(folder) / FAMILY[family]["table"]
        if not tp.is_file():
            raise Refusal("NO_TABLE", f"{FAMILY[family]['table']} absent")
        rec["tables"] = {tp.name: c.sha256_file(tp)}
        table = load_table(tp, family)
        ids = closing_games(rel, family, run_id)
        rec["games"] = len(ids)
        games = our_games(ids, FAMILY[family]["key"])
        comps = {g["comp"] for g in games if g["comp"] is not None}
        seasons = {g["season"] for g in games if g["season"] is not None}
        if comps - {table["competition"]}:
            raise Refusal("BAD_TABLE", "the table's competition is not the closing's games'")
        if seasons - {table["season"]}:
            raise Refusal("BAD_TABLE", "the table's season is not the closing's games'")
        kos = [g["kickoff"] for g in games if g["kickoff"] is not None]
        if kos and min(kos) <= now:
            raise Refusal("STARTED", "a game of the closing has kicked off")
        key = (c.parse_env_file(c.REPO / ".env").get(KEY_NAME) or "").strip()
        if not key:
            raise Refusal("NO_KEY", f"{KEY_NAME} empty in the checkout's .env")
        mask = Mask(key)
        cap = cap_check(file_lines(path), now)
        asked_at = now.strftime("%Y-%m-%dT%H:%M:%SZ")
        req = build_request(family, key)
        append_line(path, {"type": "ask", "ts": asked_at, "family": family, "run_id": run_id, "closing_file": rel,
                           "sport": FAMILY[family]["sport"], "regions": FAMILY[family]["regions"], "markets": MARKET,
                           "credits": cap["credits"], "asks_today": cap["asks_today"] + 1}, mask)
        rec["asked"] = True
        status, hdr, body, err = fetch(req)
        events = None
        if err is None:
            try:
                events = json.loads(body.decode("utf-8"))
                if not isinstance(events, list):
                    events, err = None, "BAD_ANSWER"
            except (UnicodeDecodeError, ValueError, AttributeError):
                err = "BAD_ANSWER"
        append_line(path, {"type": "answer", "ts": c.iso(), "family": family, "run_id": run_id, "status": status,
                           "headers": hdr, "error": err, "served": len(events) if events is not None else None}, mask)
        if err:
            raise Refusal(err, "the answer is in the capture's file")
        got = pair(events, games, table["names"], FAMILY[family]["draw"], now)
        by = {g["match_id"]: g for g in games}
        for mid, (ev, orient) in sorted(got["paired"].items()):
            append_line(path, game_line(by[mid], ev, orient, FAMILY[family]["draw"], asked_at, run_id, rel), mask)
        append_line(path, {"type": "pairing", "ts": c.iso(), "family": family, "run_id": run_id,
                           "paired": sorted(got["paired"]), "unpaired": sorted(set(ids) - set(got["paired"])),
                           "served_not_ours": got["served_not_ours"], "ambiguous": got["ambiguous"],
                           "served_started": got["served_started"]}, mask)
        rec.update(code="OK", paired=len(got["paired"]), unpaired=len(ids) - len(got["paired"]))
    except Refusal as r:
        rec["code"] = r.code
        rec["detail"] = r.detail
        if path is not None and not rec["asked"]:
            try:
                append_line(path, {"type": "refusal", "ts": c.iso(), "family": family, "run_id": run_id,
                                   "code": r.code, "detail": r.detail}, mask)
            except OSError:
                pass
    except Exception as e:  # noqa: BLE001 - every failure is a line; the closing is never cost
        rec["code"] = "ERROR"
        rec["detail"] = type(e).__name__
        if path is not None:
            try:
                append_line(path, {"type": "refusal", "ts": c.iso(), "family": family, "run_id": run_id,
                                   "code": "ERROR", "detail": rec["detail"], "asked": rec["asked"]}, mask)
            except OSError:
                pass
    rec["seconds"] = round(time.time() - t0, 1)
    rec = mask.obj(rec)
    try:
        c.append_receipt(rec)
    except Exception:  # noqa: BLE001
        pass
    return rec


def summary(rec: dict) -> str:
    """The one console line (our own states only)."""
    bits = [f"odds capture {rec.get('family')}: {rec.get('code')}"]
    if rec.get("games") is not None:
        bits.append(f"{rec['games']} game(s)")
    if rec.get("paired") is not None:
        bits.append(f"{rec['paired']} paired, {rec.get('unpaired')} unpaired")
    if rec.get("detail"):
        bits.append(str(rec["detail"]))
    if rec.get("publication"):
        bits.append(f"the closing's publication {rec['publication']}")
    return " · ".join(bits)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="odds_capture.py", description=__doc__.split("\n\n")[0])
    ap.add_argument("--family", required=True, choices=sorted(FAMILY))
    ap.add_argument("--run-id", required=True)
    ap.add_argument("--closing-file", required=True)
    ap.add_argument("--publication", choices=["pending"], default=None,
                    help="the closing's mirror publication was still pending when this was asked (739 item 2 Q3)")
    a = ap.parse_args(argv)
    rec = capture(a.family, a.run_id, a.closing_file, publication=a.publication)
    print(summary(rec))
    return 0                                   # Q2 (i): exit 0 always


if __name__ == "__main__":
    sys.exit(main())
