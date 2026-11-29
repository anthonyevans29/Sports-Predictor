# The public forward record, phase one: DRAFT FOR RULING (documents only)

**Status: DRAFT FOR RULING. Documents only: nothing is built, published, stamped or created.** No code, no
repository, no key, no account, no unit, no timer and no request to any outside service exists or ships with this
document. Every OPTION in (B) and every reading in (D) is for the architect's ruling; RECOMMENDED is a recommendation
only. The rule text beside it is written as it would be published once ruled: its draft status is said here and in
the folder's README, never inside the hashed bytes.

- **Rests on:** ARCHITECT addendum 590 item 8(a) (the plan's recommended options taken); addendum 591 item 1 (the
  operator's "Commitment only"); addendum 596 items 2, 3 and 4 (the outside services accepted, the rules from the
  read, phase one ordered as a spec first). Addendum 596 item 1 is the read those rest on.
- **Lane:** the public forward record, #1172 (DEV 2's design plan, the base). This is PR 1 of phase one (596 item
  4(a)). PR 2, the code, comes only after this is ruled (596 item 4(d)).
- **Beside it:** `docs/specs/public-forward-record/`: the draft rule text `rule-pfr-v1.txt`, a SAMPLE scope, one
  SAMPLE record, manifest and settlement file, and a README. In the samples every value from data is made up;
  phase one's fixed vocabulary is shown as is (D14). Their hashes are in section (E).
- **Cites:** code as `path:line` on main at 73003d98. *Inference* marks anything not read in our code or in the
  architect's text. No outside page was fetched for this document; what an outside service does is quoted from 596
  item 1 (the architect's first-hand read) or marked *inference*.

## (R) The rulings, verbatim

> **590 item 8(a):** "TAKEN AS RECOMMENDED: the sixteen fixed-order lines; a random nonce for each record, each kept;
> the manifest with its chain; the declared scope with every eligible fixture on it; a placeholder kickoff never
> committed; the daily reveal with a declared deadline; the allowlist and the guard on every outbound file. The
> manifest's line count follows from the public scope and is no count of the Desk's."

> **590 item 8(b):** "THE FIRST PHASE, when it is ordered: the Premier League's live model alone, at the closing
> run's horizon. Shadows, other families and MLB are later phases, each by its own ruling."

> **591 item 1(a):** "So it is the plan's Answer 2: before kickoff the public sees a commitment and nothing else; the
> record and its nonce are revealed after settlement. No probability of ours is public before kickoff, for any role.
> The middle options are not taken."

> **596 item 2(a):** "So: three authorities, FreeTSA, DigiCert and Sectigo. The Archive's captures are anonymous: no
> account, no key, no new credential for it anywhere."

> **596 item 2(b):** "THEY ARE LOGGED ON #1122 AS RISKS HE ACCEPTED, with item 1 as what each page says. Before
> anything of this project is sold, they are read again with the others."

> **596 item 2(c):** "BEFORE THE FIRST CAPTURE IS EVER ASKED FOR, the Archive's Terms of Use page is read first-hand,
> by a block of mine on the laptop, one request for one public page. If it says what he has not accepted, it goes
> back to him."

> **596 item 3:** "(a) THE REQUESTS ARE FEW AND SLOW. For one manifest: one request to each authority; never two to
> one authority inside 15 seconds; one retry at most, a minute or more later; a plain client name. An authority that
> refuses or does not answer is written down as no stamp for that manifest and is never chased. One capture request
> for the manifest's slot address, and one retry at most. (b) THE PRE-KICKOFF RULE STANDS AS THE PLAN WROTE IT: every
> stamp taken is listed, at least one is needed, and each must sit before the earlier of the two kickoffs. (c) THE
> ONE-BATCH RULE IS AMENDED. A slot with no capture, refused or blocked, is NOT VOID. Its lines are marked
> UNWITNESSED, counted apart, and outside every figure the record gives for its witnessed slots; the rule text says
> in plain words that for such a slot a reader cannot rule out a second batch. Two different witnessed byte strings
> for one slot void the slot: that stands. (d) OpenTimestamps and the transparency log are no part of phase one."

> **596 item 4(b):** "WHAT IS FIXED FOR IT: 590 item 8(a) whole; 591 item 1 (commitment only); the Premier League's
> live model alone, role live, at the closing run's horizon; MLB, the shadows and every other family outside; items
> 2 and 3 above."

> **596 item 4(c):** "WHAT THE SPEC MUST SETTLE, each as options with one recommended, for my ruling at the read:
> what a slot is at the closing horizon, how its address is fixed before its games are known to us, and what a moved
> kickoff does to it; the order of the steps from the closing page to the capture, with the clock each step has;
> that the publisher is its own unit and can never delay, fail or change a closing page or a bulletin; where the
> nonces live on the host and how they are backed up; what a reader does, step by step, with nothing of ours
> installed; and every way it can fail, with what the public record then shows."

> **596 item 4(e):** "THE OPERATOR's HAND, only after PR 2 is read, by my blocks and his own account: the public
> repository and its rules, the one deploy key on the host, the unit and its timer. Nothing of these is asked for
> before then, and no session creates a repository, a key or an account."

## (A) What is fixed

Each item restates a ruling. Where the plan (#1172) gave the detail and 590 took it, the detail is the plan's; where
this spec departs from or adds to the plan's detail, section (D) names it. The exact forms of every published file
are in the rule text's section 12 and its addresses in section 13, so that the one text every record names carries
them.

### A1. The record: sixteen fixed-order lines (#1172 (c)(i) option 1; 590 item 8(a))

- **Bytes.** UTF-8, NFC, LF only, no BOM, one LF after every line (the last included), no blank lines. Each line is
  `key=value`, split on the first `=`. No value is empty. No value has a leading or trailing space.
- **Keys, exactly 16, in this order:** `pfr, fixture, kalshi_event, sport, competition, home, away, kickoff, rule,
  model, role, horizon, computed_at, outcomes, p, nonce`.
- **Characters.** `home` and `away` are Team.name verbatim (src/db/schema.py:138). They are the only values that may
  be non-ASCII. They hold no C0 or C1 control, no CR, no LF, no U+2028 or U+2029. Every other value is in
  `[A-Za-z0-9._:/,+-]`. Phase one adds one constraint for the manifest's sake (section A3): no `|` in a team name.
- **The values in phase one:**

| Key | Value | Source in our code |
|---|---|---|
| `pfr` | `1` | the grammar's version |
| `fixture` | `api_football:<season>:<provider id>`, e.g. the season `2026/27` | `matches.external_ids` (src/db/schema.py:210), set from `nm.source: nm.source_id` (src/ingestion/service.py:964); source name src/adapters/api_football.py:202; id `str(fixture["id"])` (api_football.py:839); season `f"{season_int}/{yy}"` (api_football.py:813-819). The export carries no provider id (src/walters/export.py:334-342), so PR 2 reads `external_ids["api_football"]` by match id. Our `match_id` never appears. |
| `kalshi_event` | the event ticker, or `none` | Not stored. We store each leg's market ticker in the unmapped `odds_snapshots.market_ticker` (src/db/schema.py:364-366). From that stored leg ticker the event is the ticker minus its last `-` segment, which is the fallback of `kalshi_match.event_of` (src/ingestion/kalshi_match.py:216-217); event_of takes a market's own `event_ticker` first (:213-215), which the stored row does not carry. PL's series is `KXEPLGAME` (src/adapters/kalshi.py:227). In the record only, never in the manifest (A3). |
| `sport` | `soccer` | the enum's value `Sport.SOCCER = "soccer"` (src/db/schema.py:51); the column stores the member name (schema.py:56-59), so the record's spelling is a declared choice (section D) |
| `competition` | `PL` | Competition.code, exported at src/walters/export.py:338 |
| `home`, `away` | Team.name | src/db/schema.py:138; set from the provider (src/adapters/api_football.py:295); a current-season team sync overwrites it (src/ingestion/service.py:663), so the record keeps the name at commitment |
| `kickoff` | whole-second Z, e.g. `2026-12-05T15:00:00Z` | `matches.utc_date`, naive UTC (src/db/schema.py:184), written by `iso_z_seconds` (src/timeutil.py:36-44), never the export's `isoformat()` with no Z (src/walters/export.py:336) |
| `rule` | `pfr-rule-v1/<sha256 of the rule text>` | `docs/specs/public-forward-record/rule-pfr-v1.txt` |
| `model` | `soccer_elo_poisson/v22` | the family `MODEL_FAMILIES[Sport.SOCCER]` (src/walters/training.py:71-74) and the bare `mv.version` the row stores (training.py:973-975); a bare version names no model (src/walters/registry.py:302-304) |
| `role` | `live` | 596 item 4(b) |
| `horizon` | `closing` | defined by the scope (section B1, B2) |
| `computed_at` | whole-second Z | the `prediction_history` row's `computed_at` (append-only, src/db/schema.py:863-888; copied at flush, src/db/database.py:432-438). Our own clock: informative, never evidence of time; a record whose `computed_at` lies outside its horizon's window (K-45 to K-20, both included) holds no forecast, against us (rule text sections 1 and 11; D30) |
| `outcomes` | `H,D,A` | Result H/D/A (src/db/schema.py:101-104) |
| `p` | three `d.dddd` values summing to exactly `1.0000` | integer basis points by largest remainder over the stored `home_win_prob`, `draw_prob`, `away_win_prob` normalised by their sum, ties to the earlier outcome (#1172). The export's per-side `round(v, 4)` has no sum guarantee (src/walters/export.py:397-398). |
| `nonce` | 64 lowercase hex | A2 |

- **The commitment** is the lowercase hex SHA-256 of the record's exact bytes.
- **In the rule text:** the key list, the byte rules, the characters, the `p` rule, the nonce and the time forms are
  written into rule-pfr-v1.txt section 12, so a reader checks a record against the text it names, not against this
  spec.

### A2. A random 32-byte nonce per record, each one kept (#1172 nonce option (a); 590 item 8(a))

32 bytes from the operating system's random source, a new one for every record, written as 64 lowercase hex. Every
nonce is kept until its record is revealed, and the revealed record keeps it for ever. No seed, no derivation
(#1172's option (b) was not taken). Why it is needed: the 4-decimal grid of three-way probabilities has about fifty
million points, so without a secret nonce the probabilities would fall out of the commitment before kickoff (#1172).

### A3. The manifest and its chain (#1172 batch option (a); 590 item 8(a))

One manifest per slot (section B1). Its header is five lines; then one line per in-scope fixture of the slot.

```
pfr-manifest=1
slot=<YYYY-MM-DDTHHMMZ>
scope=<sha256 of the scope that governs the slot (D26)>
prev_slot=<the previous manifest's slot, or none>
prev=<sha256 of the previous manifest, or of the first scope>
<competition> | <kickoff> | <home> | <away> | <fixture> | <horizon> | <status>
```

- **The fixture line is the plan's:** "the public descriptor (competition, kickoff, home, away), the fixture key, the
  horizon, then the commitment" (#1172 (c)(i)). `kalshi_event` is not on it: it stays inside the record, revealed
  after kickoff. A `none` there before kickoff would tell the public that our matcher holds no Kalshi leg for the
  game, which is more than a commitment (591 item 1(a)).
- `<status>` is the record's commitment (64 hex), or `MISSING <reason>`. The reasons are fixed (A4).
- The fields are joined by ` | ` (space, bar, space). The fixture lines are sorted by `<fixture>`, bytewise.
- **The chain is in build order.** `prev_slot` and `prev` name the manifest built before this one (the first names
  `none` and the first scope's SHA-256). The build unit has no network (B3) and cannot know whether a push succeeded,
  so the chain cannot be "the previous published one"; instead, **every manifest that is built is published**, late
  if it must be (B2 step 4), so the chain has no hole of our making. A manifest is built when it has passed the guard
  and been written to the outbox; one the guard refuses, or a build that crashes before that, is not built and is not
  in the chain (rule text section 4; D24). A `prev` that names no published manifest at `prev_slot`'s address is a manifest built and never
  published: every eligible game of that slot played within an hour of it is `NO-LINE publisher`, witness `UNASKED`,
  under that slot's name in its date's settlement file, against us, and the gap is public; any other eligible fixture
  of it is settled as rule text section 7 says.
  `prev_slot` is this spec's addition to the plan's header (section D): with slot names that are kickoff minutes, a
  reader cannot find the previous manifest from its hash alone.
- A team name that cannot be written (it fails A1's characters or the guard, A7) is written `-` on that line, and the
  line is `MISSING guard`.
- **MARKET-ONLY in phase one: not used.** The plan's vocabulary kept `MARKET-ONLY` for a market-only game (#1172
  (c)(iv), option (a)). Phase one's scope is the Premier League alone, which has a live model; market-only is a
  competition's state in our code (src/walters/export.py:1172-1192), so no PL line can be market-only. The word stays
  reserved for a later phase, by its own ruling. The sample manifest therefore carries none.
- **One line per fixture that is not void** (this spec's addition, D27): across the manifests of the chain a fixture
  has at most one line that is not void. A fixture that already has a line in a built manifest is in no later slot
  unless the kickoff we hold for it, as that slot's manifest is built, is more than 1 hour from the committed kickoff
  of each of its earlier lines, so that each earlier line is void as postponed or re-dated (rule text sections 7 and
  10) if the game starts then: a condition known at build time, where the void itself is known only after the start.
  If two or more of a fixture's lines are not void all the same, the first built stands and every later one holds no
  forecast, a missing forecast against us (rule text sections 4 and 8; B5 step 9b).
- **The line count** follows from the public scope and is no count of the Desk's (590 item 8(a)).

### A4. The declared scope, every eligible fixture on it (#1172 (c)(iii) option 1; 590 item 8(a))

One scope file, at `<base>/scopes/<its SHA-256>.txt`, published, stamped and captured before its `from_slot` (B2, "the
scope"; the first slot it governs, for the first scope its `first_slot`: D26); its grammar is the rule text's
section 12. It names: the competition (PL), the season and its last date (`season_end`), the eligibility rule, the
role (live), the model, the horizon and its rule, the slot rule, the base address and every address pattern (the same
as the rule text's section 13, the reveal list's included, each `none` where `reveal_witness` is none), the fixture
key's form and source precedence (`api_football` alone in phase one), the public result source, the placeholder rule,
the MISSING, NO-LINE, VOID, settlement, witness and note vocabularies, the rule id and its hash, the reveal, its
deadline and how the time of a reveal is shown (`reveal_witness`, D25), the authorities and their lowercase ids, the
stamp retry reading, the witness and its latest times (`publish_by`, `capture_by`, A13), the first slot, its place in
the scope chain (`prev_scope`, `from_slot`, D26), and **every eligible fixture known when it is built** as
`fixture=<key> | <home> | <away>`, a team name that cannot be written given as `-`. Under D9's recommended reading,
the publisher also issues a replacement scope whenever the league adds a fixture: a duty of PR 2's, not in the rule
text, with no effect on eligibility, which is by rule. Kickoffs are not in the scope: they move.

**Eligibility is by rule, not by list** (rule-pfr-v1.txt section 3): every fixture of the named competition and
season whose committed kickoff is at or after the scope's first slot: the kickoff on its first manifest line, or, for a
fixture with no line, the time it actually started (rule text section 4). The list is a declaration of what we knew. A
fixture the league adds after the scope is out is eligible all the same, and a played one with no line counts
against us (`NO-LINE`, B6). A replacement scope can never make an eligible fixture ineligible, so a scope change can
never drop an upcoming game (section D). The scopes form one chain by `prev_scope`, and a replacement governs from
the first minute of a UTC date, so every slot, and every settlement file, has exactly one governing scope, and a
manifest that names any other scope holds no valid line (rule text section 3; D26). **What a replacement may change**
is its `prev_scope` line, its `from_slot` line and its fixture lines, and nothing else: every other line (the sport,
the competition, the season and `season_end`, the eligibility rule, the role, the model, the horizon and its rule, the
outcomes, the rule id and hash, the base and every address, `reveal_witness`, the authorities, `first_slot`, every
vocabulary and plain-words line) is the first scope's, byte for byte. A scope that changes one of them governs nothing,
so every manifest that names it holds no valid line, against us, and the scope before it governs on (rule text section
3; D26(iv)). So phase one's form (596 item 4(b): the PL live model, role live, the closing horizon) is fixed for the
whole chain: no replacement can add a competition or change the role, the horizon, the outcomes or the model.

The fixed vocabulary, none of it depending on the Desk or the market:
- **MISSING** (a manifest line): `no-prediction`, `data`, `guard`, `placeholder-kickoff`.
- **NO-LINE** (a settlement line: an eligible game played that no published manifest gives a line that is not
  void): `publisher`,
  `placeholder-kickoff`, `moved-late`, `data`.
- **VOID** (a settlement line): `cancelled`, `postponed`, `re-dated`, `two-versions`.
- **Other settlement marks:** `SETTLED`, `LATE`, `EARLY` (D29), `UNREVEALED`, `UNREVEALABLE`; each line also carries a witness
  mark, `WITNESSED`, `UNWITNESSED`, `UNASKED`, `VOID-SLOT` or `NO-SLOT`.
- **Notes** (a settlement `NOTE` line): `nonce-leaked`, `authority-revoked`, `authority-expired`, `guard-refused`,
  `capture-removed`; the two authority words carry the authority's id, as `authority-revoked:digicert` (A6).

### A5. A placeholder kickoff is never committed (590 item 8(a); #1172 (c)(iii), option (a))

The plan's option (a), which 590 took: "never committed, `MISSING placeholder-kickoff`". Phase one keeps that form:
a fixture whose stored kickoff is a placeholder is listed `MISSING placeholder-kickoff` in the slot of the
placeholder's own minute, the minute it is stored at, and is never committed there. The placeholder line is settled
as any moved line is, from public facts only. Played within an hour of the placeholder: the MISSING line stands,
against us. Played more than an hour from it: the line is void, and the game gets a new line in its real time's slot
when a real time is stored before that slot is built. Played more than an hour from it with no new line (no real time
stored in time, or a placeholder stored at a later date than the real game): `NO-LINE placeholder-kickoff`, against
us.

**What a placeholder is, for PL.** What our code defines:
- The house placeholder is `04:00:00Z` (`is_placeholder_kickoff`, src/ingestion/placeholder.py:28-30). Its own
  docstring scopes it to the college schedule (placeholder.py:1): "The provider's TBD kickoff for the college
  schedule", and says 04:00Z is midnight US Eastern only "until the clocks change on 2026-11-01" (placeholder.py:9-10).
  Outside the college code, its one caller is the grading's labelling of closing rows (src/walters/redated.py:32,
  :64).
- API-Football's own status code `TBD` maps to SCHEDULED (src/adapters/api_football.py:179); the raw code is kept
  verbatim as `matches.status_raw` (api_football.py:790, :842; src/db/schema.py:186-190).

*Not read:* what API-Football stores as the kickoff of a PL fixture whose time is not yet fixed. So the rule text
defines a placeholder by our own stored facts, without claiming what the source sends: the status we hold is the
source's code for a time not yet fixed (for API-Football, the stored `status_raw` `TBD`), or the stored time is
`04:00:00Z` (rule text section 10). *Inference*: for PL the `TBD` code is the test that matters, and a genuine 04:00Z
PL kickoff does not happen. A read of what API-Football stores for an unknown PL time is offered in D19, not
required.

### A6. The daily reveal with a declared deadline (#1172 (c)(v) option 2; 590 item 8(a))

Once a day, the reveal publishes every record whose game was played to its result since the last reveal, within an
hour of its committed kickoff, and every void record whose game has since been played to its result at its new time,
been marked cancelled by the public source, or reached the end of the scope's season (`season_end`) unplayed. **A void
record whose game has not yet been played to its result is held.** A postponed game, or one re-dated later by more
than an hour, is void on its old line, but its old record is our probability for a game still to be played: "No
probability of ours is public before kickoff, for any role", and "the record and its nonce are revealed after
settlement" (591 item 1(a)). So the record waits for the game's result, and only then is it revealed (D7).

The deadline is declared in the rule text and the scope (its length and its anchor are D7's questions): 72 hours after
the game actually started; for a game marked cancelled, 72 hours after the public source marks it so; for a game never
played, 72 hours after the end of the scope's `season_end` date. A record not published by it is `UNREVEALED`, and
stays so even if published later, so a late reveal can never be chosen. A record and a settlement file sit at
addresses we can write at any time, and GitHub's history is never evidence, so what shows that a reveal met its
deadline, and that a settlement line was never changed, is D25's question; the rule text's section 9 leaves it to the
scope's `reveal_witness` line, and says in plain words that where it declares none, or stamps alone, the deadline is
our claim alone.

The files of a reveal, as this spec proposes them. A1's byte layer (UTF-8, NFC, LF only, a final LF, no BOM, no
blank line) holds for each; their line grammars are their own (rule-pfr-v1.txt section 12), since they are not
`key=value` and carry spaces and `|`:
- **The record**, at `<base>/records/<commitment>.txt`: its name is its own SHA-256, so the file checks itself.
- **The settlement file**, one per UTC date of the slots whose lines it holds, at
  `<base>/settlements/<YYYY-MM-DD>.txt`, append-only: a change of state is a new line below; nothing above it is
  rewritten. A `NO-LINE` line's slot is the minute its game actually started, except a `NO-LINE publisher` line of a
  manifest built and not published; its witness and its group follow the slot it is written under. Its reason
  `publisher` or `data` is judged on another slot: the minute of the last kickoff we held for the game before it
  started, or, when our source never listed it, the minute it actually started (rule text section 8).

```
pfr-settlement=1
date=<YYYY-MM-DD>
rule=pfr-rule-v1/<sha256>
scope=<sha256 of the scope that governs the date's slots (D26)>
<slot> | <fixture> | <witness> | <status> [<reason>] [<H|D|A> <home goals>-<away goals>] | <actual start or -> | <commitment or ->
NOTE | <slot> | <fixture or -> | <word>
```

  - `<witness>` is `WITNESSED`, `UNWITNESSED`, `UNASKED`, `VOID-SLOT` (a slot void for two versions) or `NO-SLOT` (a
    NO-LINE line whose slot, the minute its game actually started, has no built manifest; a NO-LINE line whose slot
    has one takes that slot's witness). A `NO-LINE publisher` line of a manifest built and not published keeps that
    manifest's slot, with the witness `UNASKED`. The mark is our claim: the listing decides a slot's state, and the
    mark tells only whether we asked in time (A13).
  - The score follows the status only for a game played within an hour of its line's slot, so a `VOID postponed` or
    `VOID re-dated` line carries none.
  - `<actual start>` is the start by the scope's public source, whole-second Z, or `-` for a game not played, so a
    reader can check the time rule's bound and every `VOID re-dated`.
  - The lines for one slot and fixture that do not begin with `NOTE`, read from the top, are its history, and **the
    last of them is its current state**. A line marked `UNREVEALED` is followed in its history only by lines marked
    `UNREVEALED` or `EARLY` (D29).
  - A `NOTE` line carries one word from a fixed vocabulary (A4), is outside every history, and is never a free
    sentence. What each word does to the counts is in the rule text's section 8. `authority-revoked` and
    `authority-expired` are followed by `:` and the authority's id (`authority-revoked:digicert`); their slot is the
    first slot built after the revocation or the expiry, and their fixture is `-` (rule text section 12).
- **The record captures and the reveal list** (D25's recommended option, `reveal_witness=captures`). Each revealed
  record's address is captured at its reveal, once with one retry at most, and again at each later reveal before its
  deadline when no capture was taken; a record is published by its deadline only when a capture of its address taken
  before that deadline holds its bytes, whose SHA-256 is its commitment, so a not-found page witnesses nothing. Each
  reveal also publishes one reveal list, `<base>/reveals/<YYYY-MM-DD>.txt`: `pfr-reveal=1`, `date=`, then a line
  `settlement <YYYY-MM-DD> <sha256>` for each settlement file it publishes, the SHA-256 of that file as published
  then; stamped and captured as a manifest is, with its own stamp list at `<base>/reveals/<YYYY-MM-DD>.stamps.txt`
  (rule text sections 9, 12 and 13). A capture holds a reveal list for date D only when its first two lines are
  `pfr-reveal=1` and `date=D`, and a list counts from its earliest such capture, when every stamp of it is before that
  capture. A reader checks that each hash a captured list names is that of a beginning of the file's current bytes, no
  shorter from one date's list to a later one's, so a changed line shows (B5 step 10b). A stamp alone shows only that
  a list existed by a time, never that it, or a record, was public: a record's commitment is in its manifest before
  kickoff, so a list that named it would show nothing of its bytes.
- **The stamp list**, `<base>/slots/<slot>.stamps.txt`, written by the send unit after its requests: one line per
  authority, in the order `freetsa`, `digicert`, `sectigo`: `freetsa=stamp`, `digicert=no-stamp no-answer`,
  `sectigo=no-stamp refused`; the other reasons are `bad-reply`, `withheld` (A7) and `not-asked`. It is our claim of
  what we asked for, never evidence: the tokens are. A reply we receive and leave off it cannot be detected by a
  reader (D28).

### A7. The allowlist and the guard on every outbound file (590 item 8(a))

- **The allowlist.** An outbound file is built field by field from the sixteen keys, the manifest grammar, the
  settlement grammar, the stamp list grammar, the reveal list grammar (D25's recommended option), the scope and the
  rule text, or is an authority's reply as received. It is never a copy of `exports/`, of the mirror, or of
  `exports/bulletins/`. Those carry order lines sized from the day's unit (deploy/hosting/closing.py:86-91) and the
  bulletin pairs (closing.py:92-98, 162-163).
- **The guard.** Every outbound text file passes `bulletin_offence` (src/privacy_patterns.py:380-390), line by line
  and whole, before it leaves. A record the guard refuses becomes `MISSING guard`. A manifest the guard refuses is not
  built (A3). A settlement file or a record at reveal that the guard refuses does not leave; what then shows is in B6.
- **An authority's reply** (a `.tsr` token, or a `.bad` reply that did not verify) is binary DER or whatever the
  authority sent, not text of ours. Its only content of ours is the manifest's (or the scope's, or the reveal list's)
  SHA-256. Proposed (D18): before it leaves, the send unit runs the guard over its text form (`openssl ts -reply -in
  <file> -text`, or the bytes as text for a `.bad` reply), and checks a token against its own query and the manifest's
  hash. A reply the guard refuses does not leave; the stamp list says `no-stamp withheld` for it, and the rule text
  (section 5) reads a withheld reply as a stamp after kickoff: every record of that manifest is `LATE`, a scope with
  one governs nothing, and a reveal list with one never counts. So a reply the guard withholds never lifts a record
  out of `LATE`, and `bad-reply` keeps its one meaning: a reply that does not verify, published. A reply we receive
  and leave off the stamp list altogether (written `no-answer`, `refused` or `not-asked`) cannot be detected by a reader; what that can and
  can never buy is said in the rule text's section 5 (D28).
- **What never appears** (#1172 (c)(vii)): the unit label, order text, contracts, cost and exec fields, `desk_meta`,
  `edge_pp`, `value_shadow`, `ladder_exec`, `best_value_*`, `recommended_unit_size`, `kalshi_legs` quotes, fee
  arithmetic, any amount, any account id, any `match_id`. From `kalshi_legs` only the ticker could ever be taken
  (src/walters/venue.py:320-335); the record takes the event, not the leg.

### A8. Commitment only before kickoff (591 item 1)

Before kickoff the public sees commitments (in the manifest) and nothing else. No probability of ours is public
before kickoff, for any game, a postponed or re-dated one included (A6). The record and its nonce are revealed after
settlement, once its game is over: played to its result, marked cancelled, or unplayed at the season's end (A6, D7).
A record that a capture of its address, holding its bytes, shows public before its game actually started (by the
scope's public source) broke this rule: it is `EARLY`, holds no forecast, and its line, void or not, is a missing
forecast against us, whatever its settlement line says; we add `EARLY` and a `NOTE nonce-leaked` once we learn of it
(rule text sections 1, 8 and 9; B5 step 10b; D29).

### A9. Phase one's forecasts: the PL live model alone, role live, at the closing run's horizon (596 item 4(b))

- **In:** `soccer_elo_poisson/v22`, the live PL model (CLAUDE.md, "Current production state"), role `live`, horizon
  `closing`. The host's closing run covers SOCCER with comps `("PL",)` only (deploy/hosting/closing.py:143-144).
- **Out:** MLB, the shadows (the leagues, soccer-v23's, the NFL and NHL shadows, intl), NFL, every other family and
  competition. Each is a later phase by its own ruling (590 item 8(b)).

### A10. The authorities and the witness (596 item 2)

- **Time-stamping authorities:** FreeTSA, DigiCert, Sectigo (596 item 2(a)), with the lowercase ids `freetsa`,
  `digicert`, `sectigo` in every address. The operator accepted them as risks, logged on #1122 with 596 item 1 as what
  each page says; "Before anything of this project is sold, they are read again with the others" (596 item 2(b)). Each
  is asked over RFC 3161. The endpoints, for ruling: **(a) the ones #1172 (c)(ii) item 2 lists, fixed in PR 2 and not
  in the scope, which names the authorities and their ids alone (RECOMMENDED;** no further read is asked for; a reader
  needs no endpoint, only each authority's certificates); (b) each confirmed first by a read of the architect's, a
  request beyond 596 item 1's (section C).
- **The witness:** the Internet Archive's Save Page Now, **anonymous**: no account, no key, no credential anywhere
  (596 item 2(a)).

### A11. The request discipline (596 item 3(a))

For one manifest (and for the scope, which is stamped and captured as a manifest is, and, under D25's recommended
option, for the day's reveal list):
- one request to each authority, a plain client name, never two to one authority inside 15 seconds;
- one retry at most, a minute or more after the first;
- an authority that refuses or does not answer is written down as no stamp for that manifest and never chased;
- one capture request for the manifest's slot address, and one retry at most.

Under D25's recommended option each revealed record's address is captured too, and never stamped: one capture request
and one retry at most at its reveal, and the same at each later reveal before its deadline when no capture was taken
(rule text section 6).

How this spec reads the open words is in section D (D1: which retry, and for what). The recommended reading is in
the rule text's section 5 and the scope's `stamp_retry` line: at most one stamp retry for the manifest, to the first
authority that gave no answer at all, never after a refusal. This spec also adds, for ruling (D24): the send unit spaces
every capture request 25 seconds or more from the last, so no 60-second window can hold more than three; and no stamp
or capture is asked for once its latest start (B2) has passed. A DNS failure is no answer (it is not a refusal).

### A12. The pre-kickoff rule (596 item 3(b))

Every stamp taken is listed beside the manifest. At least one is needed. Each must sit (its `genTime` plus its
stated accuracy) strictly before the earlier of the committed kickoff and the actual kickoff by the scope's public
source. A stamp is a reply that verifies as an RFC 3161 token over the manifest's SHA-256 (rule text section 5); a
reply that does not verify is `no-stamp bad-reply`, published as received so a reader can see it fails; a reply our
guard refuses is `no-stamp withheld`, and every record of its manifest is then `LATE` (A7, D18).
The rule is checked over the stamps listed: a reply we leave off the list cannot be detected by a reader. The rule
text's section 5 says so in plain words, and says what that can never buy: no manifest can be shown to exist earlier
than its earliest published stamp that verifies, so a manifest made after kickoff has no stamp before it, and a
WITNESSED slot's manifest is the bytes its pre-kickoff captures hold (A13), so leaving out a late reply never makes a
post-kickoff manifest count; what it can buy is that a record whose manifest has a stamp before kickoff escapes
`LATE`, a scope with a stamp before its `from_slot` governs, or a reveal list with a stamp before its earliest capture
counts, when another authority signed after that time, the reply written `no-answer`, `refused` or `not-asked` (D28).
3(b) stands as ruled.
A stamp that states no accuracy is read with accuracy zero (the plan left zero-or-refuse to the scope: section D). A
kickoff moved earlier by under an hour is not void (src/walters/redated.py:57-66), which is why the earlier of the two
is the bound. A record that fails the rule is `LATE`.

### A13. The one-batch rule, as amended (596 item 3(c))

- **Holds a manifest for slot S** (D24) means: the capture's bytes begin with the line `pfr-manifest=1` and then the line
  `slot=S`. A not-found page, a redirect or anything else holds none, and it is not a witnessed byte string.
- **Before the first kickoff** (D24) means before the earlier of the committed and the actual start of the slot's
  first game.
- **WITNESSED:** at least one capture of the slot's address taken before the slot's first kickoff holds a manifest
  for that slot, and all such captures hold the same bytes. Those bytes are the slot's manifest.
- **VOID two-versions:** two different witnessed byte strings for one slot void the slot.
- **UNWITNESSED:** no capture before the first kickoff holds a manifest for the slot, although we published the
  manifest and asked for its capture in time, that is by the scope's `publish_by` and `capture_by` (the manifest
  published by K-3, its capture first asked for by K-2; B2 steps 4 and 6; rule text section 6): the Archive refused or
  blocked it, did not answer, or captured something else. The slot is NOT VOID. Its lines are marked UNWITNESSED,
  counted apart, and outside every figure the record gives for its witnessed slots. The rule text says in plain words
  that for such a slot a reader cannot rule out a second batch (rule-pfr-v1.txt, section 6).
- **UNASKED** (this spec's reading, for ruling: D17): no capture before the first kickoff holds a manifest for the
  slot, and we did not publish the manifest by `publish_by`, or did not ask for its capture by `capture_by`. This
  narrows 3(c): its "a slot with no capture, refused or blocked" is read as the Archive's refusal or block of a
  capture we asked for in time, and a slot we did not put before the Archive in time is marked UNASKED, not
  UNWITNESSED. That its committed lines then count against us, as missing forecasts, is this spec's reading, not the
  plan's: under the plan's one-batch rule such a manifest simply did not count.
- **The listing decides** whether a slot is WITNESSED, VOID or neither, whatever our mark says; WITNESSED is never
  ours to give. Our settlement's witness mark is our claim, never evidence, and it records only what no listing
  shows: whether we published the manifest by `publish_by` and asked for its capture by `capture_by`. `UNASKED` says
  we did not; every other mark for a slot whose manifest we built says we did. So a slot the listing neither
  witnesses nor voids is UNASKED when our mark says `UNASKED`, or when rule text section 4 shows its manifest was
  built and not published (B5 step 9: no `CHAIN-OK`), whatever our mark says; and UNWITNESSED otherwise, whatever our
  mark said, a slot we marked `WITNESSED` included (under D12(a) that mark rests on Save Page Now's answer, which cannot show the
  capture holds the manifest). A capture the Archive no longer lists witnesses nothing, and every summary counts the
  slots with a `NOTE capture-removed` apart (a note we write only when we learn of a removal, D12); we never ask the
  Archive to remove one (D23). The rule text's section 6 says all of this in plain words (D17).

### A14. Not in phase one (596 item 3(d))

OpenTimestamps, transparency logs (Rekor) and Sigstore are not used. Sigstore is not used as an authority either
(596 item 1(d)).

### A15. The Archive's Terms of Use, before the first capture (596 item 2(c))

"BEFORE THE FIRST CAPTURE IS EVER ASKED FOR, the Archive's Terms of Use page is read first-hand, by a block of mine
on the laptop, one request for one public page. If it says what he has not accepted, it goes back to him." This
spec reads it wider, for ruling (D24): no capture, and no other request to the Archive (the settlement-time reads of
D12 included), is ever made before that block has run on the laptop; if the page says what the operator has not
accepted, the design goes back to him before anything else. PR 2 ships with every capture path off, as this spec
reads 4(d)'s "off".

### A16. The Archive's own limits (596 item 1(e)) and what they imply

The architect's read: "Max captures per minute for authenticated users = 7 and for anonymous users = 3."; "Max
captures per day for anonymous users = 200"; "Max captures per day for a URL = 5"; and the 2026-09-15 post on
protections against automated traffic that "sometimes catch real people by mistake."

What they imply for the design:
- **Three a minute.** One capture per slot, plus one retry, every capture request 25 seconds or more from any other,
  so no 60-second window, closed at both ends, holds more than three (requests at 0, 25 and 50 s; the next at 75 s).
  With one slot per kickoff minute (B1), no two slots share a minute.
- **Two hundred a day.** *Inference*: a PL day holds at most about ten games in a handful of kickoff minutes, so a day
  asks for at most about twenty captures with every retry used, plus two for a new scope and, under D25's recommended
  option, two for the day's reveal list and two for each record it reveals: about twenty-two more on the day after a
  busy one, and a few more for a record whose capture was not taken and is asked for again. About forty-four in all;
  the limit is never near.
- **Five a day per URL.** The address must be new for every slot: never a fixed `latest` file. B1's address is the
  slot's own minute, a scope's is its own hash, a record's its commitment and a reveal list's its date. We use at most
  two of the five a day. Anyone can ask for a capture of a public URL, so a stranger can use the rest: a stranger's
  capture of the same bytes is one more witness; a stranger's capture before our push holds a not-found page and
  witnesses nothing. A stranger who spends all five before our push makes the slot UNWITNESSED (B6).
- **Automated-traffic protection.** A data-centre address may be caught (*inference*: the host is a DigitalOcean
  droplet, docs/specs/hosting-h1.md:110-111). A caught request is a refusal: the one capture retry may follow (D1);
  if that is caught or refused too, the slot is UNWITNESSED, counted apart, and never chased further.

## (B) What the spec must settle (596 item 4(c))

Notation: `K` is a slot's minute, the committed kickoff of every fixture in it. `T` is a closing group's start time,
its earliest kickoff, as closing.py uses it; the closing run itself starts at T-35 (RUN_LEAD_MIN,
deploy/hosting/closing.py:150) and targets its page by T-30 (PAGE_BY_MIN, :152). `T-n` is n minutes before T. Every
clock below is UTC.

### B1. What a slot is, how its address is fixed before its games are known, and what a moved kickoff does

What the closing run does today: it groups from the earliest unstarted game no closing has finished with, covering
every game within the 10 minutes after it (deploy/hosting/closing.py:381-397; COVER_MIN at :151); "finished with"
depends on its own receipts (closing.py:452-488); a covered game whose stored start moves leaves the run and is a new
start time (closing.py:1115-1138). So the closing's groups are our state, not public facts.

**Options:**

1. **One slot per kickoff minute (RECOMMENDED).** A slot is one UTC minute. A fixture is in the slot of its
   committed kickoff. The address is `<base>/slots/<YYYY-MM-DDTHHMMZ>.txt`, `<base>` fixed in the scope before the
   season and never changed (rule text section 13); anyone works it out from the kickoff alone. *Why:* membership
   and address are functions of a public fact (the kickoff time), so a reader can check, for every played game, the
   one address where its line must be. A game with no line is visible from the schedule. *Cost:* one manifest, three
   stamps and one capture per distinct kickoff minute (*inference*: three to five on a busy PL day); two games ten
   minutes apart, which one closing covers, are two slots.
2. **A fixed grid of cells (for example 15 minutes).** Address from the cell's start; a fixture is in the cell its
   kickoff falls in. *Cost:* a cell's manifest must be out before its first kickoff, so a later game in the cell is
   committed as early as the first; fewer manifests only where kickoffs share a cell but not a minute (*inference*:
   rare in the PL); a reader must know the grid.
3. **The closing run's group.** Address from the group's start time (closing.py:381-397). *Cost:* membership
   depends on our grouping state (closing.py:452-488), not on public facts; a reader cannot derive which address to
   check for a game; a moved game changes groups by our state alone.

*Ruled out, not an option:* one slot per day. Its later games' closing runs have not happened when it goes out, so
it is not the closing horizon that 596 item 4(b) fixes.

**A moved kickoff, under option 1:**
- **Moved before its slot's manifest is built:** it is built in the slot of its new minute. Its old minute lists it
  nowhere; if the old minute then holds no fixture, no manifest exists at that address.
- **Moved after its line is out, by 1 hour or less, either way:** the line stands and is graded. It is not committed
  again: rule text section 4 leaves it out of its new minute's slot, and were it committed there all the same, the game would have two lines that are not void, and the later one
  holds no forecast and counts against us while the first stands (rule text section 4; D27). The time rule (A12) bounds
  its stamps by the earlier of the committed and the actual kickoff, so a game moved earlier can make the record `LATE`;
  the witness rule (A13) likewise bounds its captures.
- **Moved after its line is out, by more than 1 hour:** the line is `VOID re-dated` (the house rule: void when the
  starts differ by MORE than DESK_CLOCK_DRIFT, 1 hour, src/walters/redated.py:57-66; the constant at
  src/walters/desk_policy.py:275). The game gets a new line in the slot of its new kickoff, as the house grades the
  fresh run on the new date (redated.py:137-146). Moved later: the old record is held until the game is played to its
  result (A6).
- **Postponed:** the line is `VOID postponed`, and its record is held until the game is played to its result, is
  marked cancelled, or the season ends (A6). While the stored kickoff is a placeholder, the fixture is `MISSING placeholder-kickoff` in
  the placeholder's slot (A5). Once a real date is stored, it gets a new line in that slot. A fixture whose stored
  status is CANCELLED or POSTPONED when its slot is built is left out of the slot, as the closing drops them, with
  STALE_ORPHAN (closing.py:212); if it is then played at that minute, it is `NO-LINE data`, against us (rule text sections 4 and 8; D24).
- **Moved into a minute whose manifest is already out:** a slot has one batch, so it cannot be added. It has no line:
  `NO-LINE moved-late`, against us. *Inference*: rare, since it needs a move inside 20 minutes of a kickoff that
  another game shares.
- **Moved to a minute whose build time has passed but whose latest start (K-8) has not:** the build unit builds that
  slot at once. The chain is in build order (A3), so a slot built late sits after any slot built before it, whatever
  their kickoffs.

### B2. The order of the steps from the closing page to the capture, with the clock each step has

What the closing does today, which this never touches: the watch ticks every minute (sp-closing-watch.timer:10-13);
a start is due when 5 <= minutes-to-start <= 35 (closing.py:2628-2639); the run waits for the lock until T-5 at the
latest (closing.py:2596-2608); the page's time is `page.at` (closing.py:2393-2394); then the closing file is written
(`write_closing_file`, closing.py:1832, called at :2410-2414), the bulletin hook, bounded at 90 s (closing.py:162,
2432), the mirror push, bounded at 90 s (closing.py:157, 2433), and one receipt line (closing.py:2445-2454). T-30 is
a target only: PAGE_BY_MIN (closing.py:152) is read nowhere else in the code; tests pin its value
(tests/test_slate_run.py:825). The closing's predict step reprices every scheduled PL game, not only the covered ones
(the freshen's `predict --sport soccer` has no match filter: deploy/hosting/chains.py:602-608;
src/walters/training.py:537-553), and on the host the PL predict runs only in the closing's freshen and its slate
stage (chains.py:162-165).

**Options:**

1. **A fixed clock from the kickoff: build at K-20, stamp, push, capture (RECOMMENDED).** The publisher never learns
   of the closing page; it reads the clock. *Why:* nothing of the closing's (its receipts, its files) is read, so the
   publisher cannot depend on, wait for or disturb it; one push per slot carries the manifest, its replies and its
   stamp list together. *Cost:* the committed forecast is the latest stored by K-20, which is not always the one the
   game's own closing page priced: a later closing of a neighbouring group can supply it (D5); and a closing that
   pages late (after K-20) is not in the record (B6, "closing late").
2. **A fixed clock, push and capture first, stamp after.** The public witness comes a minute or two earlier. *Cost:*
   two pushes per slot (the replies follow); the stamps, which the time rule needs, come later, closer to kickoff.
3. **Driven by the closing's receipt.** Build when the slot's closing receipt shows exit 0. *Cost:* the receipt line
   carries the page text (closing.py:2393-2394, `rec["page"]["text"]`), so the publisher would read the Desk's
   words; the receipts rotate monthly by rename (deploy/hosting/etc/logrotate-sports-predictor:1-10); the slot then
   follows the closing's groups (B1 option 3's cost).

**The timeline under option 1** (for a game in a group that starts at its own kickoff; a game covered by a group
that starts up to 10 minutes earlier has its closing run up to 10 minutes earlier still). The rows below use D1's
and D12's recommended readings and change with their ruling.

| Step | Unit | Starts | Bound | Latest start | If it is late |
|---|---|---|---|---|---|
| closing run (not ours) | sp-closing-watch | T-35, that is K-35 to K-45 | 45 min (sp-closing-watch.service:34) | T-5 | no forecast in the window: `MISSING no-prediction` |
| closing page (not ours) | sp-closing-watch | target T-30 | — | — | — |
| 1. build: read, records, nonces written and synced to disk, manifest, guard, outbox | pfr-build | K-20 | 60 s | K-8 | not started by K-8: not built, no manifest; every game of the slot played within an hour of it `NO-LINE publisher` |
| 2. stamps: freetsa, then digicert, then sectigo, one request each; each reply checked against its query and the manifest's hash | pfr-send | the next tick, about K-19 | 20 s each, one after another | K-6 | not asked: `no-stamp not-asked` |
| 3. the one stamp retry for the manifest, for no answer only, to the first authority that gave none | pfr-send | 60 s or more after that authority's first request | 20 s | K-5 | not asked: no stamp from that authority |
| 4. push: manifest, replies, stamp list | pfr-send | after step 3, about K-17 | 90 s | K-4:30, so that it is done by K-3 (the scope's `publish_by`, the time by which the manifest is published) | not published by K-3: pushed on every later tick until it succeeds (A3), and no capture is asked for (steps 5 to 7 are skipped); unless a capture taken before K holds the manifest anyway, the slot is `UNASKED`, its committed lines count against us; its stamps are judged by the time rule as any are |
| 5. read-back of the slot address: at most two fetches, the second 30 s after the first and only if the first differs from the manifest | pfr-send | after the push | 20 s each | K-3 | skipped: the capture is asked for anyway |
| 6. capture of the slot address | pfr-send | after step 5 | 60 s | K-2 (the scope's `capture_by`) | not asked by K-2: `UNASKED`, unless a capture taken before K holds the manifest anyway |
| 7. capture retry, for a refusal or no answer only | pfr-send | 60 s or more after step 6 | 60 s | K-2 | not asked: the slot stands on step 6's answer (`UNWITNESSED` if it took none) |
| 8. its own log line: each request's time and answer, the capture's answer included | pfr-send | — | — | before K | — |

**The scope** has the same steps without a clock from a kickoff: it is built once by a PR 2 command (read by the
architect before it leaves), then stamped, pushed, read back and captured by `pfr-send` as a manifest is, at least
24 hours before its `from_slot` (proposed, D24). A scope not stamped and captured before its `from_slot` governs
nothing (rule text section 3): for the first scope, the record has not started; for a replacement, the scope before it
still governs. A replacement's `from_slot` is the first minute of a UTC date (D26).

**The reveal list and the record captures** (D25's recommended option) have the same steps once a day, without a clock
from a kickoff: after the day's reveal is in the outbox, `pfr-send` stamps the reveal list, which names the settlement
files alone (one request to each authority, 15 seconds apart, the one retry for no answer), pushes it with its
replies, its stamp list and the day's records, and asks for its capture once, with one retry at most. It then asks for
the capture of each record the reveal published, once each with one retry at most; a record whose capture was not
taken is asked for again at the next day's reveal while its deadline has not passed. Every capture request is at least
25 seconds from any other.

- **The horizon, as the scope declares it:** the live model's latest forecast for the fixture stored by K-20, made
  no earlier than K-45, whenever the build runs (a slot built late, B1, still takes nothing stored after K-20). *Why K-45:* a game's own closing starts no earlier than K-45 (a group covers 10
  minutes, closing.py:151, and starts at T-35, closing.py:150). **What this does not promise:** that the committed
  forecast is the one the game's own closing page used. A later group's closing can run inside the window (its run
  at T'-35, for a group whose start T' is up to 15 minutes after K), and its freshen reprices every scheduled PL game
  (chains.py:602-608; training.py:537-553); its forecast is then the committed one, made after the game's own page.
  The record's `computed_at` shows when it was made, as our own claim: one outside the window makes the record no
  forecast (D30). *Inference*: a held or retried slate stage
  (SLATE_LEAD_MIN 150 and SLATE_LOCK_WAIT_S, closing.py:2861, :2865; SLATE_GUARD_MIN, :2869) could also fall inside
  the window; that was not traced in full. The alternatives are in D5.
- **Why K-20:** it leaves the closing 10 minutes past its page target, and the publisher 20 minutes for steps that
  need about 5.
- **Why these latest starts:** "each must sit before" the kickoff (596 item 3(b)): a stamp asked for after K-5
  could land after kickoff and spoil every record in the slot. A capture must be taken before the first kickoff to
  witness anything.
- **Why the read-back:** a capture fetches the address as the web serves it. *Inference*: a file host's cache can
  serve a not-found page for a short while after a push, and a capture of that witnesses nothing. The read-back is a
  request to our own file host, not to an authority or the Archive, so it is outside 596 item 3(a)'s count; it is
  flagged for ruling in D16.
- **Spacing across slots:** the send unit keeps, per authority, the time of its last request and waits until 15
  seconds have passed; it keeps 25 seconds or more between any two capture requests.

### B3. The publisher is its own unit and can never delay, fail or change a closing page or a bulletin

What the host has: every unit runs as User=sp (sp-chain@.service:11-12; sp-web.service:9); sp has passwordless sudo
(docs/specs/hosting-h1.md:160-163), though the chain and closing units carry NoNewPrivileges=yes
(sp-chain@.service:16; sp-closing-watch.service:26); the one DB flock (deploy/hosting/sp_common.py:316-357) is what a
closing waits on, until T-5 (closing.py:2596-2608); a oneshot still running is skipped by its timer, never doubled
(sp-cup-observe.service:24-25). The tightest sandbox in the repo is sp-availability-graph.service:1-73 (no
EnvironmentFile, PrivateNetwork, ProtectSystem=strict, one writable path, /etc/sports-predictor inaccessible, .env
bound to /dev/null, data/ an empty read-only folder, PrivateUsers, ProtectProc). **That unit never reads the live
DB:** it reads "a `.backup` COPY of the database opened mode=ro + immutable=1, never the live file"
(sp-availability-graph.service:6), and data/ is an empty folder inside it (:61). A sandboxed read of the live WAL file
(src/db/database.py:53) has no precedent in the repo. The closing reads `receipts.jsonl` whole on every tick
(closing.py:400-414), keeping only the kinds it asks for (:410).

What a failure page does today: `sp-notify@<instance>` runs as sp with the network (sp-notify@.service), reads the
failed unit's last 30 journal lines (sp_notify.py:35-41, :153-155), puts them in the page body, POSTs it to ntfy.sh
(:122-133), and **always appends a `failure` receipt to receipts.jsonl** (sp_notify.py:7, :136; :158 for a held
page). It knows units by name (unit_for, :26-32), so an unknown instance is read as `sp-chain@<instance>.service`; it
throttles failure pages only for the units in THROTTLED_UNITS (:51), one page in 30 minutes. The closing's phone page
goes to the same ntfy service through a second topic (closing.py:217, :565-582), and a page that is not accepted is a
failed closing that the watch retries (closing.py:2395-2398).

**Options:**

1. **Two units split by what they may see (RECOMMENDED).**
   - `pfr-build`, its own oneshot and minute timer: **no network** (PrivateNetwork=yes), NoNewPrivileges=yes,
     User=sp, reads the live DB through a read-only connection (`mode=ro`, as `ro_connect` does:
     sp_common.py:388-391), takes **no** lock, reads no `exports/`, no `exports/bulletins/`, no `logs/`, no receipts,
     no `.env` beyond what the DB path needs. It writes two places only: its own state folder (the record store with
     the nonces, B4, and an outbox of files that may leave: manifests, and records only once A6 lets them out), and,
     under B4's recommended option, the subfolder `/var/backups/sports-predictor/pfr/`. Under ProtectSystem=strict
     those are its two ReadWritePaths.
   - `pfr-send`, its own oneshot and minute timer, as **its own system user** with no sudo and no sp group,
     NoNewPrivileges=yes: network on, reads only the outbox, writes only its own state (a clone of the public repo,
     its log), holds the one deploy key. It never sees the DB, `.env`, the nonce store or any unrevealed record.
   - *Why:* `pfr-send`, the process with the network and the key, cannot read a nonce before kickoff, and the
     process that reads the DB cannot send anything. Neither takes the flock, so neither can push a closing into a
     T-5 miss. Neither writes anything the closing or the bulletin reads (exports/, bulletins/, the lock file,
     receipts.jsonl), and nothing on their behalf writes receipts.jsonl either (below).
   - **The real boundary of the store:** it is owned by sp at 0700, so **every process running as sp can read every
     unrevealed nonce**: sp-web, every sp-chain@ chain, the closing watch, sp-notify@ and `pfr-notify@`, all with the
     network. A pre-kickoff leak then needs only a fault in any sp code, not in `pfr-send`. Option 1b closes that.
   - *Cost:* two units, two timers, a new system user and a group-readable outbox (an OPERATOR ONLY install step,
     after PR 2); a hand-off format to test. **596 item 4(e) names "the unit and its timer"**: this option adds a
     second unit and timer, a new system user and the publisher's own failure pager, `pfr-notify@`, a templated unit
     with no timer (section C), beyond that list, so ruling it amends 4(e)'s list; it also reads 4(c)'s
     "the publisher is its own unit" as two units. *Inference*: a
     read-only open of a live WAL file may need its `-shm` writable at the filesystem level. The house's own note is
     about a copy with no sidecars (a plain mode=ro open refuses a WAL file where it cannot create them: CLAUDE.md,
     addendum 198 item 6(ii)); for the live file, with its sidecars, this was not read. So `pfr-build` may not be
     able to hold data/ read-only under ProtectSystem=strict; PR 2 tests the open inside the sandbox, on a copy,
     before anything is enabled. A refused open fails every tick, once a minute, so the failure page rule below
     matters.
   1b. **Option 1, with `pfr-build` as its own system user too**, owning the store at 0700, given read access to the
     DB file only. *Why:* an ordinary sp process can no longer read the store; a nonce leaks only by a fault in
     `pfr-build` or by a root process (sp's sudo, from a unit without NoNewPrivileges). *Cost:* a third system user;
     the DB folder and its `-wal`/`-shm` sidecars must be readable (and the `-shm` perhaps writable) by that user,
     a change to data/'s permissions that was not read (*inference*), OPERATOR ONLY.
2. **One unit, network on, reading the DB.** It meets 4(e)'s "the unit and its timer" word for word. *Cost:* the
   process holding the network and the key also reads every unrevealed record and the whole DB; a fault in its
   sending code can leak a nonce before kickoff.

*Ruled out, not options:* a hook in the closing run, as the bulletin hook is (closing.py:718-763): it changes the
closing run, runs inside its lock and its 45-minute bound, and its failure is the closing's to receipt, against 596
item 4(c). A .path unit on the closing file: it reads exports/, which the allowlist forbids, and no .path unit exists
in deploy/hosting/systemd to follow.

**Under option 1, what can never happen, and why:**
- **Delay:** no flock is taken. *Inference*: in WAL mode a reader does not block a writer; a short read can only hold
  back a checkpoint. The build's reads are a few indexed rows (`ix_prediction_history_match_computed`,
  src/db/schema.py:886). Nice=10, as the graph unit.
- **Fail:** separate units, separate timers, their own OnFailure; the closing never reads anything they write.
  **Their failures never reach receipts.jsonl.** Why not through `sp-notify@`, read in the code: sp-notify appends a
  `failure` receipt for every failure, a page its throttle holds back included (sp_notify.py:136 in `deliver`; :158
  for a held page; "Always writes a receipt", :7), and its throttle check reads the whole receipts file (:63-76); the
  closing's `receipts()` parses every line of the file before it keeps its own kinds (closing.py:400-414, the kind
  filter at :410), on every tick, and the file rotates monthly (deploy/hosting/etc/logrotate-sports-predictor:3-4). A
  publisher unit failing on every minute tick through sp-notify would add 1,440 lines a day, about 43,000 a month
  for each unit and 86,000 for the two, every one parsed by every closing tick. So, under option 1 (D13): (i) neither
  unit names `sp-notify@` as its OnFailure, and no publisher code calls `append_receipt` (sp_common.py:271-283) or
  opens receipts.jsonl; (ii) their OnFailure is the publisher's own pager, `pfr-notify@` (PR 2's code, a oneshot with
  the network and no timer, as sp: it reads the ntfy topic as sp-notify does, sp_notify.py:90-91, :108-119), which
  appends one line per failure (the time, the unit, its exit) to the publisher's own log in its own state folder (for
  example `/var/lib/sp-pfr/notify/`, its one writable path) and sends at most one page per failure window (30
  minutes, as THROTTLE_MIN, sp_notify.py:52), judged from a marker in that folder alone, carrying the unit's name and
  its exit only, with no journal tail, so it cannot flood the ntfy service the closing's phone page uses
  (*inference*: that ntfy.sh rate-limits a host that pages every minute); (iii) `pfr-build` never prints or logs a
  probability, a nonce or a record's bytes, with a test, so no journal and no log of it can carry one; (iv) PR 2
  carries a test that a failing publisher unit, its pager included, adds no line to receipts.jsonl. **For ruling,
  with option 1 (D13): (a) no back-off: each timer runs every minute whatever the last tick did; a failing tick costs
  one log line and at most one page in 30 minutes, and a slot whose build or send failed is tried again on the next
  tick, inside its latest start (RECOMMENDED);** (b) a back-off: a unit skips its tick (an `ExecCondition` on a
  failure marker in its own state folder) while the marker is fresher than a declared number of minutes; *cost:* a
  slot whose latest start falls inside the back-off is lost to a fault that may already have cleared (`NO-LINE
  publisher` or `UNASKED`, against us).
- **Change:** no write path to `exports/`, `exports/bulletins/`, `logs/`, the mirror clone (logs/exports-mirror,
  deploy/hosting/exports_mirror.py:27) or the lock. The publisher's files are never placed in exports/, so the mirror,
  which copies every top-level exports/*.json and *.md (exports_mirror.py:30-34), never carries them.
- **Enablement:** shipped disabled; enabled only by the architect's block (596 item 4(e)). Its entry on T11's
  TIMERS_BY_BLOCK (sp_common.py:179-187; docs/specs/hosting-h1.md:776) changes installed host code, a deploy script.
  **For ruling: (a) that edit waits for the install, by its own ruling, so PR 2 changes no installed file and stays
  "off and uninstalled" (596 item 4(d)) (RECOMMENDED);** (b) PR 2 carries it, inert until the units exist. Under (i)
  and (ii) above, sp_notify.py is not edited at all; `pfr-notify@` and its unit file are PR 2's own, uninstalled.

### B4. Where the nonces live on the host, and how they are backed up

What the host has: `/var/lib/sports-predictor` and `/var/log/sports-predictor` are sp 0750, `/var/backups/sports-
predictor` sp 0700 (deploy/hosting/install.sh:7-10); `sp_backup.py` copies the live DB only, by the .backup API, with
a sha256 sidecar (deploy/hosting/sp_backup.py:1-16), daily at 09:30 UTC (sp-backup.timer:7); the prune considers only
`sports_*.db` and their sidecars (deploy/hosting/sp_prune.py:11-12, :26, :30), so a subfolder of the backup folder is
safe from it; the laptop pulls the newest daily copy matched as `^sports_\d{4}-\d{2}-\d{2}(_\d{6})?\.db$`
(deploy/hosting/pull_backup.py:69); DigitalOcean weekly droplet images are on (docs/specs/hosting-h1.md:117). *Not
found:* any backup of a non-DB host store.

The store: a folder of its own, for example `/var/lib/sp-pfr/records/`, owner sp (or, under B3 option 1b, the build
unit's own user), mode 0700; one file per record, named by its commitment, written and synced to disk in step 1
**before** its commitment leaves (B2). Never in `exports/`, the mirror, `data/` or sports.db. Who can read it is B3's
"real boundary".

**What loss means:** the record can never be revealed: `UNREVEALABLE`, against us (rule-pfr-v1.txt, section 8). **What
a leak means:** early disclosure of that one record only, since each nonce is random and its own (A2); before
kickoff, a leak is our probability for that one game made public; after kickoff, it is harmless (the record is
revealed anyway).

**Options:**

1. **Host only: the store plus the weekly droplet image.** *Cost:* a disk loss loses every record not yet revealed and
   not yet in an image; the image holds the nonces at the provider.
2. **The store, plus a dated copy into the backup folder once a day, carried off the host by the laptop's daily pull
   (RECOMMENDED).** `/var/backups/sports-predictor/pfr/pfr_<YYYY-MM-DD>.tar`, 0600, with a sha256 sidecar, written by
   `pfr-build` (not by `sp_backup.py`, which stays the DB's). **The tar takes only records whose game has started by
   its stored status (LIVE or FINISHED, src/db/schema.py:83-84) or is CANCELLED, never records picked by time of
   day.** A record held for a postponed or re-dated game (A6) stays out of every tar until its game starts. The
   laptop's pull widens to that name, by its own ruling. *Why:* every record the copy carries is past its game's
   actual start, so a leak of the laptop's copy discloses nothing before a game. The reveal follows within a day, so
   custody is short. *Cost:* a change to the laptop's pull (pull_backup.py:69, 101); a second write path for
   `pfr-build` (B3); between a record's creation and the next pull, a disk loss still loses it (*inference*: under a
   day), and a held record's only copy is the store until its game starts.
3. **The store, plus each record encrypted at once to a public key whose private half the operator holds off the
   host, copied off the host.** *Cost:* a new key pair and its custody by the operator's hand (590 item 8(c)); a tool on
   the host (*inference*: openssl is not in P3's install line, docs/specs/hosting-h1.md:140, but is in the Ubuntu base);
   a recovery only the operator can run. It closes option 2's same-day window, held records included.

*Ruled out, not an option:* one seed and a derivation (#1172's option (b)): 590 item 8(a) took a random nonce for
each record.

### B5. What a reader does, step by step, with nothing of ours installed

**Options:**

1. **Shell commands only.** The steps below, with `sha256sum`, `grep`, `openssl` and `curl`. *Cost:* many steps by
   hand; key order and the `p` sum are checked by eye or by `paste`/`bc`.
2. **The shell commands, plus a short checker published as text (RECOMMENDED).** The commands below are the check
   and stand alone. Beside them, PR 2 writes, in our repository, one standard-library Python file, to be read and run
   with `python3 -I`, that enforces the rule text's section 12 (key order, the bytes, the `p` sum, the nonce shape,
   the scope, manifest, stamp list and settlement grammars) over files the reader fetched (#1172 (c)(v)). Publishing
   it is a step of the operator's hand after PR 2 is read (596 item 4(e)), by its own ruling; until then it is on no
   allowlist (A7) and has no address in the rule text. *Why:* the commands are the
   evidence; the checker only saves typing, and anyone can read every line of it. *Cost:* one more published file;
   it is ours, so a reader who trusts nothing of ours uses option 1's commands alone.
3. **A browser only.** *Cost:* a browser fetches the files and shows the Archive's listing, but it computes no
   SHA-256 and verifies no RFC 3161 token without code of someone's; the commitment check cannot be done.

The steps, under every option, in bash or zsh (step 3's `$'\r'` is theirs). Tools: `sha256sum` (macOS: `shasum -a
256`), `grep`, `cut`, `cmp`, `cp`, `tr`, `paste`, `bc`, `tail`, `head`, `sed`, `awk`, `sort`, `wc`, `date`, `cat`,
`printf`, `rm`, `openssl`, and `curl`. Every address comes from the rule text's section 13 and the scope's `base=`;
below, `B` is that base, `H` the scope's SHA-256 and `S` a slot name. Every fetch uses `curl -fsS`: a fetch that fails
means the file is not published (for a record past its deadline, `UNREVEALED`; for a stamp, no stamp), never a hash
mismatch. **The witnessed bytes decide, never the live files** (rule text section 6): the slot's manifest is the bytes
its pre-kickoff captures hold (step 2), and the scope is the bytes a capture taken before its `from_slot` holds (step
4), and the previous manifest of the chain is its own witnessed bytes (step 9); every later step reads those, and the
live file at each address is only compared with them: a difference is reported, never used. *Inference*: the Archive's CDX listing, its parameters and its raw (`id_`) capture form are as
#1172 and the CDX server's README describe them; none was fetched for this document. Every step was run offline on
the sample files laid out at section 13's addresses, with `B` a `file://` address: the Archive's two addresses were
pointed for the run at a local folder holding a made-up listing and capture, the authorities were stood in for by a
local test authority made with `openssl` (its own root, intermediate and signer), step 9 used a made-up next
manifest, step 9b a made-up later manifest and settlement file, and step 10b's reveal lists and record capture
made-up ones; step 6 was run on made-up replacement scopes (one keeping every frozen line, one adding a competition,
one changing the model), step 8 on made-up records whose `computed_at` sat on, inside and one second outside each end
of the window, and step 10b's record part on made-up captures before, at and after the game's start and after the
deadline; no network fetch was made.

```
# 1. The rule text. Its hash is the one every record names. Every step removes its output files first, so a fetch
#    that fails can never leave an earlier file to be read in its place.
rm -f rule.txt
curl -fsS -o rule.txt "$B/rules/pfr-rule-v1.txt"
sha256sum rule.txt                      # = the hex after rule=pfr-rule-v1/ in every record

# 2. The slot's manifest: the bytes its captures hold, never the live file. List the captures of the slot address,
#    keep those taken before the slot's first kickoff, and fetch each raw into its own file.
S=2030-01-05T1500Z                      # a slot: its address is the base, slots/, and the kickoff minute (UTC)
K1=20300105150000                       # the earlier of the committed and the actual start of its first game
rm -f cdx.txt caps.sha m.txt live.txt
curl -fsS -o cdx.txt "https://web.archive.org/cdx/search/cdx?url=$B/slots/$S.txt&filter=statuscode:200" ||
  echo "LISTING FETCH FAILED: not read; the slot is undecided until it is"
#    each line: urlkey, timestamp (UTC, YYYYMMDDhhmmss), original, mimetype, statuscode, digest, length
for TS in $(awk -v k="$K1" '$(2) < k { print $(2) }' cdx.txt 2>/dev/null); do
  rm -f "cap.$TS.txt"
  if curl -fsS -o "cap.$TS.txt" "https://web.archive.org/web/${TS}id_/$B/slots/$S.txt"; then
    if [ "$(head -2 "cap.$TS.txt")" = "$(printf 'pfr-manifest=1\nslot=%s' "$S")" ]; then
      sha256sum "cap.$TS.txt" | cut -d' ' -f1 >> caps.sha
      [ -e m.txt ] || cp "cap.$TS.txt" m.txt
    else echo "$TS holds no manifest for $S"; fi
  else echo "FETCH FAILED for $TS: not read; the slot is undecided until it is"; fi
done
[ -e caps.sha ] && sort -u caps.sha | wc -l   # 1: WITNESSED, and m.txt is the slot's manifest
#    2 or more: VOID two-versions, and no manifest of the slot counts; no caps.sha: no capture holds a manifest for
#    the slot, and m.txt is absent: nothing below can count. The slot is UNASKED if the settlement's witness mark
#    says UNASKED, or if step 9 shows its manifest built and not published (no CHAIN-OK), whatever the mark says;
#    and UNWITNESSED for any other mark, WITNESSED included (rule text section 6)
[ -e m.txt ] && curl -fsS -o live.txt "$B/slots/$S.txt" &&
  { cmp -s live.txt m.txt && echo LIVE-SAME || echo "LIVE DIFFERS: reported, never used"; }

# 3. The slot's manifest, m.txt, as its captures hold it.
sha256sum m.txt
grep -c $'\r' m.txt                     # 0: LF only
head -5 m.txt                           # pfr-manifest=1, slot=, scope=, prev_slot=, prev=

# 4. The scope, named by its hash in m.txt: the bytes a capture taken before its from_slot holds. Any capture whose
#    SHA-256 is H holds exactly the scope; the live file is only compared with it.
H=$(grep '^scope=' m.txt | cut -d= -f2)
rm -f scdx.txt scaps.ts scope.txt scope.live.txt
curl -fsS -o scdx.txt "https://web.archive.org/cdx/search/cdx?url=$B/scopes/$H.txt&filter=statuscode:200" ||
  echo "LISTING FETCH FAILED: not read; the scope is undecided until it is"
for TS in $(cut -d' ' -f2 scdx.txt 2>/dev/null); do
  rm -f "scap.$TS.txt"
  if curl -fsS -o "scap.$TS.txt" "https://web.archive.org/web/${TS}id_/$B/scopes/$H.txt" &&
     [ "$(sha256sum "scap.$TS.txt" | cut -d' ' -f1)" = "$H" ]; then
    echo "$TS" >> scaps.ts; [ -e scope.txt ] || cp "scap.$TS.txt" scope.txt
  else echo "$TS does not hold the scope"; fi
done
F=$(grep '^from_slot=' scope.txt | cut -d= -f2)
FK=$(printf '%s' "$F" | tr -d 'TZ-')00  # from_slot as YYYYMMDDhhmmss
awk -v k="$FK" '$(1) < k' scaps.ts | head -1 # a capture holding the scope, taken before its from_slot; none: it
#                                              governs nothing (rule text section 3)
grep -E '^(base|competitions|season|season_end|eligible|first_slot|prev_scope|from_slot|result_source|reveal_witness|publish_by|capture_by)=' scope.txt
grep -F 'fixture=' scope.txt            # the fixtures declared; eligibility is by the rule in eligible=
[ -e scope.txt ] && curl -fsS -o scope.live.txt "$B/scopes/$H.txt" &&
  { cmp -s scope.live.txt scope.txt && echo LIVE-SAME || echo "LIVE DIFFERS: reported, never used"; }

# 5. The scope's stamps, each checked at its own time, before its from_slot (rule text section 3).
ROOT=root.pem; INTER=intermediates.pem  # the authority's own certificates, fetched from it, never from us
rm -f scope.stamps.txt
rm -f "$H".freetsa.tsr "$H".digicert.tsr "$H".sectigo.tsr
curl -fsS -o scope.stamps.txt "$B/scopes/$H.stamps.txt"
curl -fsS -O "$B/scopes/$H.freetsa.tsr"            # and .digicert.tsr, .sectigo.tsr, as its list says
openssl ts -reply -in "$H.freetsa.tsr" -text | grep -E '^(Time stamp|Accuracy):'   # time + accuracy before from_slot
GT=$(openssl ts -reply -in "$H.freetsa.tsr" -text | sed -n 's/^Time stamp: //p')
E=$(date -u -d "$GT" +%s)               # GNU date; BSD and macOS: date -j -u -f '%b %e %T %Y %Z' "$GT" +%s, any
#                                         fraction of a second first removed from GT (*inference*: not run here)
openssl ts -verify -attime "$E" -data scope.txt -in "$H.freetsa.tsr" -CAfile "$ROOT" -untrusted "$INTER"
#    -attime checks every certificate at the token's own time, so a stamp whose authority's certificate has since
#    expired still verifies at its own time (rule text section 8, authority-expired); without it the check is at
#    the reader's clock

# 6. The scope chain. Walk back from H by prev_scope to the first scope, each named by its hash, and compare the
#    frozen lines (every line but prev_scope, from_slot and the fixture lines) of each with the scope it names.
G=$H; N=""
rm -f frozen.prev frozen.txt
while :; do
  rm -f sc.txt
  curl -fsS -o sc.txt "$B/scopes/$G.txt" && [ "$(sha256sum sc.txt | cut -d' ' -f1)" = "$G" ] ||
    { echo "SCOPE $G NOT FOUND OR NOT ITS HASH"; break; }
  echo "$G from_slot=$(grep '^from_slot=' sc.txt | cut -d= -f2) first_slot=$(grep '^first_slot=' sc.txt | cut -d= -f2)"
  grep -vE '^(prev_scope|from_slot|fixture)=' sc.txt > frozen.txt
  [ -e frozen.prev ] && { cmp -s frozen.txt frozen.prev && echo "FROZEN-SAME: $N keeps $G's lines" ||
    echo "FROZEN DIFFERS: $N changes a line of $G: it governs nothing, nor does any scope after it"; }
  mv frozen.txt frozen.prev; N=$G
  G=$(grep '^prev_scope=' sc.txt | cut -d= -f2)
  [ "$G" = none ] && { echo CHAIN-START; break; }
done
[ "$(printf '%s\n' "$F" "$S" | sort | head -1)" = "$F" ] && echo "FROM-OK: from_slot $F is at or before $S"
#    the first scope's from_slot is its first_slot; each later one's is a YYYY-MM-DDT0000Z after its prev_scope's,
#    and every line but prev_scope, from_slot and the fixture lines is its prev_scope's, byte for byte and in order
#    (FROZEN-SAME): the sport, competitions, season, season_end, eligible, role, model, horizon, horizon_rule,
#    outcomes, rule, base, every address, reveal_witness, authorities and first_slot among them, so every scope of
#    the chain has the first scope's; on a FROZEN DIFFERS line, the scope it names first, and every scope after
#    it, govern nothing (rule text section 3; D26(iv)). Each scope of the chain must pass steps 4 and 5 itself
#    (captured and stamped before its from_slot), or it and every scope after it govern nothing (rule text section 3).
#    H governs S only if, besides FROM-OK, no governing scope the reader has seen (named by any manifest) names H as its
#    prev_scope with a from_slot at or before S, and no other scope names H's prev_scope.
#    A manifest naming any scope but the one that governs its slot holds no valid line (rule text section 3).

# 7. The manifest's stamps, each checked at its own time. Fetch each authority's root and intermediate certificates
#    from the authority itself, never from us.
rm -f st.txt
rm -f "$S".freetsa.tsr "$S".digicert.tsr "$S".sectigo.tsr
curl -fsS -o st.txt "$B/slots/$S.stamps.txt" && cat st.txt        # freetsa=stamp, ...
curl -fsS -O "$B/slots/$S.freetsa.tsr"  # and $S.digicert.tsr, $S.sectigo.tsr for each authority listed as stamp
openssl ts -reply -in "$S.freetsa.tsr" -text     # read "Time stamp:" and "Accuracy:" (every Accuracy field is hex: 0x01F4 millis = 500 ms)
GT=$(openssl ts -reply -in "$S.freetsa.tsr" -text | sed -n 's/^Time stamp: //p')
E=$(date -u -d "$GT" +%s)               # as in step 5
openssl ts -verify -attime "$E" -data m.txt -in "$S.freetsa.tsr" -CAfile "$ROOT" -untrusted "$INTER"   # ROOT, INTER: this authority's
#    the signing certificate is inside the token (it was asked for with -cert); -untrusted is the chain between the root and the signer
#    "Verification: OK"; time + accuracy strictly before the earlier of the committed and the actual kickoff
#    a no-stamp bad-reply line has its reply at $S.<authority>.bad: it must fail this same check
#    a no-stamp withheld line has no reply published: every record of the slot is LATE (rule text section 5)

# 8. A record. Take its commitment from the manifest line of its fixture; the record's file is named by it. Every
#    field the record shares with its manifest line and with its scope must agree (rule text section 1).
L=$(grep -F '| sample:2029/30:900001 |' m.txt)
C=$(printf '%s\n' "$L" | cut -d'|' -f7 | sed 's/^ //;s/ $//')
rm -f r.txt
if printf '%s\n' "$C" | grep -qE '^[0-9a-f]{64}$'; then
  curl -fsS -o r.txt "$B/records/$C.txt" && {
    sha256sum r.txt                     # = C
    cut -d= -f1 r.txt | paste -sd' ' -  # the sixteen keys, in the rule text's section 12 order
    grep '^p=' r.txt | cut -d= -f2 | tr ',' '\n' | paste -sd+ - | bc    # 1.0000
    v() { grep "^${1}=" r.txt | cut -d= -f2-; }                          # a value of the record
    s() { grep "^${1}=" scope.txt | cut -d= -f2-; }                      # a value of the scope (step 4)
    f() { printf '%s\n' "$L" | cut -d'|' -f"${1}" | sed 's/^ //;s/ $//'; } # a field of the manifest line
    [ "$(v competition)" = "$(f 1)" ] && [ "$(v kickoff)" = "$(f 2)" ] && [ "$(v home)" = "$(f 3)" ] &&
      [ "$(v away)" = "$(f 4)" ] && [ "$(v fixture)" = "$(f 5)" ] && [ "$(v horizon)" = "$(f 6)" ] &&
      echo LINE-OK || echo "REFUSED: the record disagrees with its manifest line"
    [ "$(v sport)" = "$(s sport)" ] && [ "$(v model)" = "$(s model)" ] && [ "$(v role)" = "$(s role)" ] &&
      [ "$(v horizon)" = "$(s horizon)" ] && [ "$(v outcomes)" = "$(s outcomes)" ] &&
      [ "$(v rule)" = "$(s rule)" ] && [ "$(v rule)" = "pfr-rule-v1/$(sha256sum rule.txt | cut -d' ' -f1)" ] &&
      printf ',%s,' "$(s competitions)" | grep -qF ",$(v competition)," &&
      echo SCOPE-OK || echo "REFUSED: the record disagrees with its scope"
    KS=$(date -u -d "$(f 2)" +%s); CS=$(date -u -d "$(v computed_at)" +%s)   # GNU date; BSD, macOS: as in step 5
    [ "$CS" -ge $((KS - 2700)) ] && [ "$CS" -le $((KS - 1200)) ] && echo WINDOW-OK ||
      echo "REFUSED: computed_at is outside the closing window, 45 to 20 minutes before the committed kickoff"
    #  a REFUSED record counts as a missing forecast, against us, whatever its settlement line says (rule text
    #  sections 1 and 11). computed_at is our own claim: WINDOW-OK proves nothing, a REFUSED is our own admission
  }
else echo "no record: the line says $C"; fi   # MISSING has none

# 9. The chain. Each manifest names the one built before it by slot and hash; the first names none and the first scope.
#    The previous manifest is the one its own captures hold: run step 2 for slot P first, in a folder of its own,
#    p/ (mkdir p && cd p, then step 2 with S=$P and K1 for P's first game, then cd ..); p/m.txt is P's manifest.
rm -f prev.txt prev.live.txt
P=$(grep '^prev_slot=' m.txt | cut -d= -f2)
Q=$(grep '^prev=' m.txt | cut -d= -f2)
if [ "$P" = none ]; then
  curl -fsS -o prev.txt "$B/scopes/$Q.txt" && [ "$(sha256sum prev.txt | cut -d' ' -f1)" = "$Q" ] && echo CHAIN-OK
else
  [ -e p/m.txt ] && [ "$(sha256sum p/m.txt | cut -d' ' -f1)" = "$Q" ] && echo CHAIN-OK
  [ -e p/m.txt ] && curl -fsS -o prev.live.txt "$B/slots/$P.txt" &&
    { cmp -s prev.live.txt p/m.txt && echo LIVE-SAME || echo "LIVE DIFFERS: reported, never used"; }
fi
#    no CHAIN-OK: when P's witnessed manifest has another hash, or no file is published at P, the manifest Q names was
#    built and not published (rule text section 4): P's games played within an hour of it are NO-LINE publisher; when
#    P has no witnessed manifest (step 2 for P: UNWITNESSED, UNASKED or VOID), P counts as its step 2 says

# 9b. One line per fixture that is not void (rule text section 4). Walk the whole chain back from its newest
#    manifest by prev_slot, as step 9 does for P, each slot in a folder of its own: c.1/ the newest, c.2/ the one it
#    names, and so on to the first. Each folder's m.txt is that slot's witnessed manifest (step 2), or, for a slot
#    with none, the live file at its address when its SHA-256 is the prev the manifest after it names. Then list
#    every line of the fixture, the oldest built first, each with its current state from its slot's date's file.
FX=sample:2029/30:900001
rm -f lines.txt
for d in $(ls -d c.[0-9]* | sort -t. -k2,2nr); do  # the oldest built first
  [ -e "$d/m.txt" ] && grep -qF "| $FX |" "$d/m.txt" || continue
  SL=$(grep '^slot=' "$d/m.txt" | cut -d= -f2)
  rm -f "$d/day.txt"
  curl -fsS -o "$d/day.txt" "$B/settlements/$(printf '%s' "$SL" | cut -c1-10).txt" || echo "$SL: NO SETTLEMENT FILE"
  ST=$(grep -F "$SL | $FX |" "$d/day.txt" 2>/dev/null | grep -v '^NOTE ' | tail -1 | cut -d'|' -f4 | sed 's/^ //;s/ $//')
  echo "$SL ${ST:-no-settlement-line}" >> lines.txt
done
cat lines.txt                           # every line of the fixture in the chain, with its current state
grep -v ' VOID ' lines.txt | tail -n +2 # each line printed here holds no forecast: a missing forecast, against us
#    a VOID re-dated line is checked by its actual start (step 10); a line with no settlement line is not void

# 10. The settlement. The file of the slot's date; a fixture's last line that is not a NOTE is its current state.
rm -f day.txt nl.txt
curl -fsS -o day.txt "$B/settlements/2030-01-05.txt"
grep '^scope=' day.txt                  # = H when H governs the date's slots (rule text section 12)
grep -F "$S | sample:2029/30:900001 |" day.txt | grep -v '^NOTE ' | tail -1
#    a NO-LINE line sits under the minute its game actually started (NO-SLOT when no manifest was built for it), so
#    it is in the settlement file of the actual start's UTC date, which can differ from the slot's; a NO-LINE
#    publisher line of a manifest built and not published is in that manifest's slot's file
A=2030-01-05                            # the UTC date the game actually started, from the public schedule
curl -fsS -o nl.txt "$B/settlements/$A.txt" && grep -F '| sample:2029/30:900001 |' nl.txt | grep -F '| NO-LINE '

# 10b. When it was revealed (D25, D29; rule text section 9). First the record: its earliest capture that holds its
#     bytes must be taken at or after its game's actual start (else EARLY, under every reveal_witness) and, where the
#     scope's reveal_witness is captures, before its deadline; otherwise the deadline is our claim alone.
AS=20300105150000                       # the game's actual start by the public source, YYYYMMDDhhmmss (a game never
#                                         started has no such bound: AS=0, so no capture is before it)
DL=20300108150000                       # the record's deadline (72 hours after its game actually started), YYYYMMDDhhmmss
rm -f rcdx.txt
curl -fsS -o rcdx.txt "https://web.archive.org/cdx/search/cdx?url=$B/records/$C.txt&filter=statuscode:200" ||
  echo "LISTING FETCH FAILED: not read; the reveal is undecided until it is"
for TS in $(cut -d' ' -f2 rcdx.txt 2>/dev/null); do   # every capture, the listing in time order
  rm -f "rcap.$TS.txt"
  if curl -fsS -o "rcap.$TS.txt" "https://web.archive.org/web/${TS}id_/$B/records/$C.txt"; then
    if [ "$(sha256sum "rcap.$TS.txt" | cut -d' ' -f1)" = "$C" ]; then
      if [ "$TS" -lt "$AS" ]; then echo "EARLY: $TS, before its game started"
      elif [ "$TS" -lt "$DL" ]; then echo "REVEALED BY THE DEADLINE: $TS"
      else echo "FIRST HELD AFTER THE DEADLINE: $TS"; fi
      break
    fi
    echo "$TS does not hold the record"
  else echo "FETCH FAILED for $TS: not read; the reveal is undecided until it is"; fi
done
#     EARLY: its probability was public before kickoff: no forecast, its line, void or not, against us, whatever the
#     settlement says. Where reveal_witness is captures: no REVEALED line, and every fetch read: not published by its
#     deadline, UNREVEALED, against us, whatever the settlement says (rule text section 9). A FETCH FAILED line before
#     the first capture that holds the record leaves EARLY undecided until it is read
#     Then the settlement file: every reveal list from the game's date on, each as its captures hold it, in date order.
for R in 2030-01-06 2030-01-07 2030-01-08; do  # every reveal date from the game's to the deadline's, and later ones
  mkdir -p "rv.$R"; rm -f "rv.$R/cdx.txt" "rv.$R/caps.sha" "rv.$R/rv.txt" "rv.$R/first.ts"
  curl -fsS -o "rv.$R/cdx.txt" "https://web.archive.org/cdx/search/cdx?url=$B/reveals/$R.txt&filter=statuscode:200" ||
    echo "LISTING FETCH FAILED for $R: not read; undecided until it is"
  for TS in $(cut -d' ' -f2 "rv.$R/cdx.txt" 2>/dev/null); do   # the listing is in time order
    rm -f "rv.$R/cap.$TS.txt"
    if curl -fsS -o "rv.$R/cap.$TS.txt" "https://web.archive.org/web/${TS}id_/$B/reveals/$R.txt"; then
      if [ "$(head -2 "rv.$R/cap.$TS.txt")" = "$(printf 'pfr-reveal=1\ndate=%s' "$R")" ]; then
        sha256sum "rv.$R/cap.$TS.txt" | cut -d' ' -f1 >> "rv.$R/caps.sha"
        [ -e "rv.$R/rv.txt" ] || { cp "rv.$R/cap.$TS.txt" "rv.$R/rv.txt"; echo "$TS" > "rv.$R/first.ts"; }
      else echo "$R: $TS holds no reveal list"; fi
    else echo "$R: FETCH FAILED for $TS: not read; undecided until it is"; fi
  done
  [ -e "rv.$R/caps.sha" ] && echo "$R: versions $(sort -u "rv.$R/caps.sha" | wc -l), first held at $(cat "rv.$R/first.ts")"
done
#     versions 1: rv.$R/rv.txt is that date's list; 2 or more: every line of every settlement file either names counts
#     against us; no versions line: no capture holds a list for that date, and it counts for nothing
k=$(grep -nF "$S | sample:2029/30:900001 |" day.txt | grep -v '^[0-9]*:NOTE ' | tail -1 | cut -d: -f1)   # its line
[ -n "$k" ] || echo "NO LINE for the fixture in day.txt"
last=0
for R in 2030-01-06 2030-01-07 2030-01-08; do
  [ -e "rv.$R/rv.txt" ] || continue
  h=$(grep '^settlement 2030-01-05 ' "rv.$R/rv.txt" | cut -d' ' -f3)
  [ -n "$h" ] || continue
  n=0; m=0
  while [ "$n" -lt "$(wc -l < day.txt)" ]; do
    n=$((n+1)); [ "$(head -n "$n" day.txt | sha256sum | cut -d' ' -f1)" = "$h" ] && m=$n
  done
  if [ "$m" -eq 0 ]; then echo "$R: CHANGED: its hash is that of no beginning of day.txt"
  elif [ "$m" -lt "$last" ]; then echo "$R: CHANGED: shorter than an earlier date's list"
  else last=$m; [ -n "$k" ] && [ "$m" -ge "$k" ] && echo "$R: PREFIX-OK, $m lines, the line included" || echo "$R: PREFIX-OK, $m lines"; fi
done
#     CHANGED: the file was changed, and every line of it counts against us. The line was published at the first date
#     whose list prints "the line included", has one version, and whose stamps all sit before its first.ts:
R=2030-01-06
rm -f "rv.$R/st.txt" "rv.$R/$R.freetsa.tsr" "rv.$R/$R.digicert.tsr" "rv.$R/$R.sectigo.tsr"
curl -fsS -o "rv.$R/st.txt" "$B/reveals/$R.stamps.txt" && cat "rv.$R/st.txt"
curl -fsS -o "rv.$R/$R.freetsa.tsr" "$B/reveals/$R.freetsa.tsr"     # and the others its list says stamp
openssl ts -reply -in "rv.$R/$R.freetsa.tsr" -text | grep -E '^(Time stamp|Accuracy):'
GT=$(openssl ts -reply -in "rv.$R/$R.freetsa.tsr" -text | sed -n 's/^Time stamp: //p')
E=$(date -u -d "$GT" +%s)               # as in step 5
openssl ts -verify -attime "$E" -data "rv.$R/rv.txt" -in "rv.$R/$R.freetsa.tsr" -CAfile "$ROOT" -untrusted "$INTER"
#     "Verification: OK"; time + accuracy strictly before first.ts, or the list never counts (rule text section 9)

# 11. The schedule. For every played game of the competition and season, from the public schedule, from first_slot:
#    its line must be in the manifest at its committed kickoff's slot, or the settlement must say NO-LINE for it.
#    A game in neither is a gap the rule text counts against us.
```

The rule text tells the reader how to count (section 8): two groups, the unwitnessed group apart; void lines in no
figure, listed as their own count, except one whose record step 10b prints EARLY; MISSING, NO-LINE, LATE, EARLY,
UNREVEALED, UNREVEALABLE, every committed line of an UNASKED slot, every line of a manifest that names the wrong scope
or a scope that governs nothing (step 6), every line step 9b prints as holding no forecast, every line whose record
step 8 refuses (its window included) and every line whose record step 10b prints EARLY against us, each at a declared
bounded value.

### B6. Every way it can fail, and what the public record then shows

**B6's question: how the failures that are ours count. Options:**

1. **Against us, in the group the line belongs to (RECOMMENDED; the rule text's section 8).** MISSING, NO-LINE, LATE,
   EARLY, UNREVEALED, UNREVEALABLE and every committed line of an UNASKED slot are missing forecasts, scored at a declared
   bounded value. *Why:* "A missing forecast counts against us" (#1172 (c)(iii)), so leaving a forecast out can never
   improve a figure. *Cost:* one host outage on a busy day weighs heavily on a small sample.
2. **Counted apart, each as its own count, out of every score.** *Cost:* a failure of ours could then lift a figure
   by removing a game we would have lost; the plan's "counts against us" is not met.

A slot with no capture whose failure may be ours (UNASKED or UNWITNESSED) is D17's question; the table uses its
recommended reading.

**The failures** (under the recommended options):

| Failure | What the public record shows | Counted how |
|---|---|---|
| One authority down, or it refuses | its `.tsr` is absent; the stamp list says `no-stamp refused` or `no-stamp no-answer`; no retry after a refusal | the other stamps decide the time rule; nothing apart |
| A DNS failure for an authority | as no answer | as no answer: the one retry may follow (D1) |
| An authority answers with a reply that does not verify (wrong imprint, wrong nonce, not granted, malformed, bad chain) | the stamp list says `no-stamp bad-reply`; the reply is published as received at `<slot>.<authority>.bad` | no stamp; not retried; a reader checks that it fails (D18) |
| All three authorities down or refusing | no `.tsr`; the manifest and capture may still be out | every record of the slot `LATE`: against us (at least one stamp is needed, 596 item 3(b)) |
| A stamp lands after kickoff (authority slow or its clock ahead) | the token shows its time | every record of the slot whose kickoff it passes is `LATE`: "each must sit before" |
| Capture refused, blocked, rate-limited or no answer | no capture in the listing before the first kickoff, or one of a not-found page | the slot's lines `UNWITNESSED`: counted apart, outside every witnessed figure |
| Save Page Now answered that a capture was taken, our mark says `WITNESSED`, and the capture holds a not-found page or is not listed (D12(a)) | no capture in the listing before the first kickoff holds a manifest for the slot | `UNWITNESSED`, whatever our mark said: the mark only says we asked in time, and WITNESSED is the listing's to give (rule text section 6): counted apart |
| The Archive captures a redirect or another URL (a 3xx in the listing, or `original` not the slot address) | that capture holds no manifest for the slot | witnesses nothing; if no other capture does, `UNWITNESSED` |
| The file host still serves a not-found page after both read-backs | the capture may hold a not-found page | witnesses nothing; `UNWITNESSED` (we asked in time). The read-back does not repeat further (D16) |
| A stranger spends the URL's five captures first | the listing shows the strangers' captures | if one holds our manifest, WITNESSED; else `UNWITNESSED` |
| Push fails until after K-3, then succeeds | the manifest appears after K-3 (before or after K); no capture is asked for | the slot `UNASKED` unless a capture taken before K holds the manifest anyway: its committed lines against us; its stamps are judged by the time rule |
| Push accepted by the server but seen as failed by the send unit | the files are at their addresses | the next tick finds the push already done (*inference*: a git push of the same commit is a no-op); nothing changes |
| A partial push | *Inference*: a git push updates a ref only when every object arrived, so the remote shows all of the commit or none | as a failed push |
| Push never succeeds (the host lost) | nothing at the address; the next published manifest's `prev_slot` and `prev` name a manifest no one can fetch | the slot's games played within an hour of it `NO-LINE publisher`: against us; the gap in the chain is public |
| Publisher late: not started by K-8, or the host down | no manifest at the address; the chain skips it (it was never built) | `NO-LINE publisher` for each game of the slot played within an hour of it: against us |
| The build crashes after the nonce is written, before the manifest is in the outbox | nothing public; the record is in the store | not built: `NO-LINE publisher` if not rebuilt by K-8; the stored record is never published |
| Closing late (pages after K-20) or failed | the latest forecast in the window, `computed_at` older; or none | committed as stored; none in the window: `MISSING no-prediction`, against us |
| A later group's closing reprices the game inside the window | the record's `computed_at` is after the game's own closing page | committed as stored (D5) |
| Host clock wrong | `computed_at` (our clock) is off; the tokens' and captures' times are the authorities' and the Archive's | a clock behind can build too late: `LATE` or `UNASKED`; a clock ahead can build before the closing: `MISSING no-prediction`; a `computed_at` it writes outside K-45 to K-20 of the committed kickoff makes the record no forecast, against us (D30). *Not found:* any clock-sync claim or check in the repo |
| Guard refuses a record | the line is `MISSING guard`, names `-` if they tripped it | against us |
| Guard refuses a whole manifest | not built: no manifest, not in the chain | `NO-LINE publisher`: against us |
| Guard refuses a team name in the scope | the scope's line for that fixture gives `-` for the name | the fixture stays eligible by rule; its manifest line follows A3 |
| Guard refuses a settlement file | it does not leave; the records it would reveal wait | each record's deadline runs; one not out by its deadline is `UNREVEALED`, against us; a `NOTE guard-refused` follows once a file leaves |
| Guard refuses a record at reveal (the patterns changed since the build) | it does not leave | `UNREVEALED` at its deadline, against us; a `NOTE guard-refused` |
| Guard refuses an authority's reply | it does not leave; the stamp list says `no-stamp withheld` | read as a stamp after kickoff: every record of the manifest `LATE`, against us (D18); a scope with one governs nothing; a reveal list with one never counts (rule text section 9) |
| A valid reply received after kickoff (or after a scope's `from_slot`, or a reveal list's earliest capture) and left off the stamp list (written `no-answer`, `refused` or `not-asked`) | nothing a reader can detect: the list shows no stamp from that authority | the time rule is read on the stamps listed (D28): a record whose manifest has a listed stamp before kickoff escapes `LATE`, and likewise a scope governs or a reveal list counts; a manifest made after kickoff has no stamp before it and stays `LATE`, and a WITNESSED slot's manifest is still its pre-kickoff captures' bytes |
| A publisher unit fails, once or on every tick | nothing public; no line in receipts.jsonl: one line in the publisher's own log per failure, and at most one page in 30 minutes, unit name and exit only, through `pfr-notify@` to the ntfy service the closing's phone page also uses (B3, D13) | nothing apart: what the failure costs a slot is its own row in this table (`NO-LINE publisher`, `UNASKED`, `no-stamp not-asked`) |
| Model produced no prediction, or another model version is production | `MISSING no-prediction` | against us; a production change is never a replacement scope: one that names another model governs nothing (D26(iv)), so the scope's model stays the one every record must carry until the next season's chain or a ruled new rule version |
| Placeholder kickoff | the fixture `MISSING placeholder-kickoff` in its placeholder's slot | against us if played within an hour of the placeholder; void on that line if played more than an hour from it, and then a new line in its real time's slot if that time is stored before that slot is built, else `NO-LINE placeholder-kickoff`: either counts |
| Placeholder stored at a date after the real game | no line before the game | `NO-LINE placeholder-kickoff`, against us |
| Moved kickoff, by 1 hour or less | the old line stands | graded; `LATE` if moved earlier past its stamps |
| A fixture committed again in a second slot while its first line is not void (for example a move of an hour or less) | two lines of one fixture in the manifests of the chain, neither void | the first built stands; each later one holds no forecast: a missing forecast, against us (rule text sections 4 and 8; B5 step 9b; D27) |
| Moved kickoff, by more than 1 hour | the old line `VOID re-dated`; a new line in the new slot | void: out of the figures; the new line counts; the old record is held until the game is played to its result |
| Moved into a minute already out | no line for it | `NO-LINE moved-late`: against us |
| Postponed | the line `VOID postponed`; its record held until the rescheduled game is played to its result, it is marked cancelled, or the season ends; a new line once re-dated | void; the new line counts; the held record's deadline runs from the game's actual start |
| Cancelled | the line `VOID cancelled`; the record revealed at the next reveal | void |
| A data value missing (no provider key, no team) | `MISSING data` | against us |
| Nonce lost | the record never appears; the settlement says `UNREVEALABLE` | against us |
| Nonce leaked before kickoff | nothing at the time; once known, a `NOTE nonce-leaked` | the forecast still counts: a leak is a privacy failure, not a forecast failure; but a record that a capture of its address shows public before its game started is `EARLY` (next row) |
| A record published before its game started (a push of `records/` too soon, by any fault) (D29) | a capture of its address, holding its bytes, taken before the actual start by the public source; once we learn of it, an `EARLY` line and a `NOTE nonce-leaked` | `EARLY`: no forecast; its line, void or not, a missing forecast against us, whatever its settlement line says (B5 step 10b; rule text section 9); 591 item 1's rule is broken in public, and the record says so |
| Reveal late past the deadline | the settlement says `UNREVEALED`; a later reveal is shown beside it | stays `UNREVEALED`: against us |
| A record revealed after its deadline, with no `UNREVEALED` line (D25) | under D25(a): no capture of its address taken before the deadline holds its bytes | `UNREVEALED`, against us, whatever the settlement says; under D25(c) or (d): nothing shows it, and the rule text says the deadline is our claim alone |
| A record's capture refused, blocked or not answered, or a capture of a not-found page (D25(a)) | no capture of its address holds its bytes | asked for again at each later reveal before its deadline, once a day with one retry; none holding it by the deadline: `UNREVEALED`, against us |
| A settlement line changed after it was published (D25) | under D25(a): a hash a captured reveal list names is not that of a beginning of the file's current bytes, or is that of a shorter one than an earlier date's list names | every line of that file against us; under D25(c) or (d): nothing shows it |
| All three authorities refuse or do not answer a reveal list (D25(a)) | its stamp list says so; no `.tsr` | the list never counts, so no settlement line is shown published by it; the next day's list names the files again; the records are judged by their own captures, not by the list |
| A reveal list's capture refused, blocked or not answered (D25(a)) | no capture of its address holds a reveal list for its date | the list never counts, and its hashes are checked against nothing; the next day's list names the files again; a second, different list for that date could not be ruled out by a capture |
| Two captures of one reveal list's address differ (D25(a)) | two byte strings at one address, each beginning `pfr-reveal=1` and its `date=` line; a not-found page or a redirect holds no reveal list and counts for nothing | every line of every settlement file either names against us |
| A manifest names a scope other than the one governing its slot (D26) | its `scope=` is not the chain's scope for that slot, or names a scope that governs nothing | the manifest holds no valid line: every line of it against us (rule text section 3) |
| Two scopes name the same `prev_scope` (D26) | both at their hash addresses, named by manifests | neither governs anything; the scope before them still governs, and a manifest naming either holds no valid line |
| A revealed record disagrees with its manifest line or its scope (B5 step 8) | the record file and the line differ in a shared field | the record is no forecast: a missing forecast, against us, whatever its settlement line says (rule text section 1) |
| A revealed record's `computed_at` is outside its horizon's window, earlier than K-45 or later than K-20 of its line's committed kickoff (D30) | the record's own `computed_at` line | the record is no forecast: a missing forecast, against us (B5 step 8, WINDOW; rule text sections 1 and 11); `computed_at` is our claim, so a record inside the window proves nothing, and only the stamps bound the time |
| Two captures differ | two witnessed byte strings at one address | the whole slot `VOID two-versions`, witness `VOID-SLOT`: listed as its own count in every summary |
| A TSA certificate expires or is revoked later | the token is unchanged; a `NOTE authority-expired` or `NOTE authority-revoked` | after expiry, a token checked at its own `genTime` stays good (B5 steps 5 and 7 pass `-attime`, the epoch of the token's `Time stamp:`; run here on a local test authority); after a revocation for key compromise, that authority's stamps no longer count and the other two decide |
| The Archive removes a capture later | the listing no longer shows it; a `NOTE capture-removed` once we learn of it (D12) | the listing decides: if no other capture witnesses the slot, it is `UNWITNESSED`, whatever our mark said; every summary counts these slots apart (A13, D23); we never ask for a removal |
| A stale cached copy of a file that grows (a settlement file after a line is added) | an older version of the file | harmless: the file only grows, and a reader fetches it again; a scope is named by its hash, so it is never replaced at one address |
| GitHub history rewritten, or the repo removed | the repo is never evidence (#1172 (c)(ii) item 1) | every manifest is still bound by its tokens and captures; a changed file fails its hash; a reader keeps their own copies |
| The scope not stamped or not captured before its `from_slot` | its stamp list or its capture is missing | it governs nothing: no slot is built under it; for the first scope the record has not started; for a replacement the scope before it still governs |
| Scope changed mid-season | a new scope file at its own hash address, naming the scope it replaces as `prev_scope`, stamped and captured before its `from_slot`, the first minute of a UTC date; from that date on, manifests carry its hash | the chain shows both; a replacement changes only its `prev_scope`, its `from_slot` and its fixture lines (D26(iv)), so it never makes an eligible fixture ineligible, never changes the competition, role, model, horizon, outcomes or `reveal_witness`, and the line of the scope governing a record's slot decides its reveal; one settlement file never spans two scopes (D26) |
| A replacement scope changes any other line: a competition added, the role, model, horizon or outcomes changed, an address moved (D26(iv)) | B5 step 6 prints `FROZEN DIFFERS` for it | it governs nothing, nor does any scope after it; the scope before it governs on; every manifest that names it holds no valid line: every line of it against us (rule text section 3) |
| A replacement scope's only capture holds a not-found page, or none is taken (D26(iii)) | no capture before its `from_slot` holds its bytes | it governs nothing, nor does any scope after it that names it; the scope before it governs on; under D26(iii)(a) the read before its `from_slot` shows this, and the build goes on naming the scope before it |
| The Archive's Terms of Use say what the operator has not accepted (596 item 2(c)) | no capture is ever asked for | the design goes back to the operator before phase one starts |

## (C) What this PR does not do

- **No code.** No module, command, unit, timer, test or schema change. The only files are this spec, the files
  beside it, the docs index lines and the two ledger fragments.
- **No repository, key, account or credential** is created, asked for or named by value. No request goes to any
  outside service: no authority, no Archive, no GitHub API, no Kalshi.
- **Nothing is published, stamped or captured.** The rule text is a draft: once ruled, its hash is what the records
  carry, and a later change is a new version.
- **PR 2 (596 item 4(d)):** only after this is ruled. Off and uninstalled; its tests and its dry run make no request
  to any outside service. Under B3's recommended option it carries, besides its own tests, a test that a failing
  publisher unit, its pager `pfr-notify@` included, adds no line to receipts.jsonl (B3, D13).
- **The operator's hand (596 item 4(e)), verbatim:** "THE OPERATOR's HAND, only after PR 2 is read, by my blocks and
  his own account: the public repository and its rules, the one deploy key on the host, the unit and its timer.
  Nothing of these is asked for before then, and no session creates a repository, a key or an account."
- **Beyond 4(e)'s list, each for ruling,** the options and readings here would add or ask for:
  - a second unit and timer and a new system user (B3 option 1, which also reads 4(c)'s "its own unit" as two);
    under 1b a third user and a change to data/'s permissions;
  - the publisher's own failure pager, `pfr-notify@`, a third unit with no timer, writing its own log in its own
    state folder and never receipts.jsonl (B3 (i)-(ii), D13);
  - an edit to installed host code, sp_common.py's TIMERS_BY_BLOCK (B3, "Enablement": whether it ships in PR 2 or
    waits for the install is a question there); sp_notify.py is not edited;
  - a new non-DB write into `/var/backups/sports-predictor/pfr/` and a change to the laptop's daily pull
    (pull_backup.py:69, 101) (B4 option 2);
  - a second key, held by the operator (B4 option 3, not recommended);
  - the checker's publication (B5 option 2);
  - a read of the scope by the architect before it leaves (B2, "the scope");
  - requests beyond 596 item 3(a)'s, which is "For one manifest": under D25's recommended option, three stamp requests
    (one retry at most) and one capture request (one retry at most) a day for the reveal list, and one capture request
    (one retry at most) a day for each revealed record not yet captured; under D26(iii)'s recommended option, one read
    of the Archive's listing and one raw fetch for each replacement scope;
  - reads offered to the architect, none required by a recommended option: what API-Football stores for an unknown
    PL time (D19), the authorities' endpoints (A10), the public result source (D21).
- **No bar, no date, no held timer moves.** docs/roadmap.json has no line for this lane and is not touched.

## (D) Readings chosen (for the architect)

Each is a choice this spec made where the rulings and the plan left one open, or a change from the plan's taken
detail. Each gives the reading taken, marked RECOMMENDED, and at least one alternative. Each that a reader relies on
is written into the rule text or the scope as recommended, and changes with the ruling. The operational ones bind PR 2
only and are in neither: D9(c)'s replacement scope for an added fixture, D13, D16, D24's capture spacing, the scope's
24-hour lead, the wider reading of A15, D25(a)'s daily request clock (B2, "the reveal list") and D26(iii)(a)'s read;
D11's reserved word is in neither either, since phase one does not use it; D14 is about the samples alone.

1. **The stamp retry.** 596 item 3(a) reads, for one manifest, "one retry at most, a minute or more later" and "An
   authority that refuses or does not answer is written down as no stamp for that manifest and is never chased".
   The readings: **(a) one retry for the manifest in total, for no answer only, to the first authority that gave
   none, a minute or more after that authority's first request (RECOMMENDED;** the rule text's section 5 and the
   scope's `stamp_retry`): "For one manifest: ... one retry at most" read literally, and "never chased" read as
   nothing after that one retry; (b) one retry per authority, for no answer only (the earlier draft): up to six
   requests for a manifest; (c) no stamp retry at all: the only reading under which "does not answer ... never
   chased" holds word for word, at the cost of a stamp lost to one timeout. Under every reading a refusal is never
   retried. **The capture retry**, where 3(a) says only "one retry at most": **(a) it follows a refusal or no answer,
   then nothing more (RECOMMENDED;** A16, B2 step 7); (b) it follows no answer only, as the stamp retry does. A DNS
   failure is no answer.
2. **A LATE record.** The ruling says at least one stamp is needed; it does not say how a record without one counts.
   **(a) Against us, as a missing forecast (RECOMMENDED);** (b) counted apart, as UNWITNESSED lines are: a stamp we
   let slip could then take a losing record out of the figures.
3. **"Counts against us"** is written as: never dropped from any count, and in each score a declared bounded value.
   **(a) In a score with a worst value, that value (the three-outcome Brier score's is 2); in the log loss, which has
   none, the loss of 0.0001 on the outcome that happened, 9.2103 (RECOMMENDED).** *Why bounded:* "the worst value that
   score allows" (the earlier draft) is infinite for the log loss, so one missing line would make every log loss
   infinite and the figure empty. Alternatives: (b) the worst value seen among our own forecasts in the same group
   (not fixed in advance); (c) no log loss at all. **A floor on printed probabilities** (no outcome printed below
   0.0001), not in the rule text: **(a) none in phase one (RECOMMENDED):** the plan's `p` rule, which 590 took, stands
   as written; *inference*: for PL three-way forecasts a `0.0000` does not occur; (b) a floor of 0.0001: it changes a
   taken rule and needs its own ruling, and without it a real record that printed `0.0000` would give a reader an
   infinite log loss for a game we forecast; (c) no floor on what is printed, but the log loss reads each printed `p`
   as at least 0.0001: a new reading of the scoring, for ruling, not of the `p` rule. Under (a), the rule text's
   section 8 says plainly that leaving a forecast out can improve one figure, the log loss of a record that printed
   `0.0000` on the outcome that happened; (c) would remove that exception.
4. **The counting groups.** **(a) UNWITNESSED takes precedence (RECOMMENDED):** every line of an UNWITNESSED slot,
   MISSING and LATE included, is in the unwitnessed group, and the against-us rule applies inside each group; void
   lines and VOID slots are in no figure, and every summary lists them, the UNWITNESSED slots and the slots with a
   `NOTE capture-removed` as their own counts. The record itself gives no figures; the rule governs any figure anyone
   computes from it, ours included (rule text section 8). (b) The MISSING and LATE lines of an UNWITNESSED slot in
   the main group: a slot's failures would then be scored where its forecasts are not.
5. **The horizon is a clock, not a run:** the latest live forecast stored by K-20 and made no earlier than K-45,
   whenever the build runs (the scope's `horizon_rule`). Said
   plainly: the committed forecast can differ from the one the game's own closing page used, and can postdate that
   page, when a later group's closing reprices every PL game inside the window (chains.py:602-608;
   training.py:537-553). The readings: **(a) the latest stored by K-20 (RECOMMENDED):** the publisher reads the clock
   alone; cost: sometimes the committed forecast is one made by a later group's closing, whose start is up to 15
   minutes after K, after the game's own page; (b) the latest stored by K-30 (PAGE_BY_MIN): cost: a game whose own
   page is late (after K-30) is committed on an older forecast, and a neighbour's freshen can still land before K-30;
   (c) the forecast as of the game's own closing run: cost: the publisher must learn the closing's grouping, which is
   our state in its receipts (B1 option 3's cost, B2 option 3's).
6. **A stamp with no accuracy.** **(a) Read with accuracy zero (RECOMMENDED);** (b) that authority's stamp refused
   (the plan's alternative).
7. **The reveal and its deadline**, three questions. (i) *When a void record is revealed.* 591 item 1(a) says "the
   record and its nonce are revealed after settlement" and "No probability of ours is public before kickoff". **(a) A
   void record is held until its game is played to its result, is marked cancelled, or the season ends
   (RECOMMENDED):** both sentences then hold for the game itself, not only for its old line, which is settled VOID
   before the game is played; (b) held until the game kicks off (the earlier draft): our old probability would be
   public while the game is played, before its settlement; (c) revealed with its void line: before the game. (ii)
   *The deadline's length*, which no ruling gives (590 item 8(a) takes "a declared deadline"; the plan says only
   that): **(a) 72 hours (RECOMMENDED):** three daily reveals, so one missed run is not a failure; (b) 48 hours; (c)
   168 hours. (iii) *Its anchor*: **(a) the game's actual start; for a game marked cancelled, the public source's
   mark; for a game never played, the end of the scope's `season_end` date (RECOMMENDED);** (b) the committed
   kickoff: a postponed game's record would then be revealed before the game, or marked UNREVEALED against us for
   keeping it back. "Cancelled" is the public source's mark (rule text section 7), never our own status word.
8. **`sport=soccer`.** **(a) The enum's value (src/db/schema.py:51) (RECOMMENDED);** (b) the stored member name
   `SOCCER`.
9. **The scope's fixture list.** 590 item 8(a) takes "the declared scope with every eligible fixture on it". A scope
   lists the eligible fixtures known when it is built, by key and teams, with no kickoffs, so a fixture the league
   adds later is not on it: reading (a) departs from 590's words for such a fixture. The readings: (a) eligibility by
   rule (competition, season, first slot), the list a declaration (the rule text's section 3); (b) a replacement scope
   for every added fixture, before its slot: 590's words, but a fixture added too late for a new scope's stamps and
   capture would be on none; **(c) both (RECOMMENDED):** eligibility by rule, so an added fixture is never out, and a
   replacement scope whenever the league adds one, so the scope in force carries every eligible fixture known. The
   replacement is a publisher duty of PR 2's, not in the rule text: eligibility never waits for it.
10. **The manifest's separator.** **(a) ` | `; a team name with `|` is written `-` and its line is `MISSING guard`
    (RECOMMENDED);** (b) a tab: invisible to a reader by eye.
11. **MARKET-ONLY in phase one** (A3). **(a) Not used, the word reserved for a later phase (RECOMMENDED);** (b)
    dropped from the vocabulary.
12. **The settlement's witness mark.** The readings: **(a) from the capture's own answer, logged by the send unit before
    kickoff (B2 step 8), with no read of the Archive after the games (RECOMMENDED):** no request outside 596 item 3(a)'s
    count, and no read after the results are known that could move a slot. Save Page Now's answer cannot show that the
    capture holds the manifest's bytes, so the mark is never evidence of a witness: it records only that we published
    the manifest and asked for its capture in time, which is what separates UNWITNESSED from UNASKED. Whenever the
    listing does not witness the slot (and does not void it), a slot we asked for in time reads UNWITNESSED, whatever
    our mark said, a `WITNESSED` mark included; WITNESSED is the listing's alone to give (rule text section 6; A13).
    Under (a) we make no read after the games, so a `NOTE capture-removed` is written only when we learn of a removal
    otherwise: a reader's report, or a later read under its own ruling, after the Terms of Use read (596 item 2(c)); (b)
    from a read of the Archive at settlement time (the earlier draft: one CDX listing per slot and one raw fetch per
    capture listed): these are requests to the Archive outside 3(a)'s count, which need a ruling and the Terms of Use
    read first (596 item 2(c)); a failed or blocked read would need its own mark (for example `WITNESS-UNREAD`, read
    again later), never UNWITNESSED; (c) no mark at all: the reader decides from the listing. Under every reading the
    rule text says the listing decides and we never ask the Archive to remove a capture.
13. **Nothing of the publisher's writes `receipts.jsonl`, its failures included.** Read in the code: sp-notify@
    appends a `failure` receipt for every failure, a page its throttle holds back included (sp_notify.py:7, :136,
    :158), and the closing's `receipts()` parses every line of the monthly file on every tick before it filters by kind
    (closing.py:400-414, :410); two units failing every minute through it would add about 86,000 lines a month. **(a)
    The publisher's units never name sp-notify@ and never call `append_receipt`; their OnFailure is the publisher's own
    pager, `pfr-notify@`, which writes one line per failure to the publisher's own log in its own state folder and
    sends at most one page per 30-minute failure window, unit name and exit only; PR 2 tests that a failing publisher
    adds no line to receipts.jsonl; no back-off (RECOMMENDED;** B3); (b) as (a), with a back-off: a unit skips its tick
    while a failure marker in its own state folder is fresh; *cost:* a slot whose latest start falls inside the
    back-off is lost to a fault that may have cleared, against us; (c) through sp-notify@, with both units added to
    unit_for and THROTTLED_UNITS (the earlier draft): one page in 30 minutes, but still one receipt per failure, held
    pages included, in the file every closing tick parses whole; (d) the publisher writes receipt kinds of its own: a
    write into that same file.
14. **The samples print phase one's fixed vocabulary** (`PL`, `soccer`, `live`, `closing`, the model id) as is, and
    make up every value that would come from data. **(a) As written (RECOMMENDED);** (b) a made-up vocabulary too: the
    samples would then not show phase one's form.
15. **A scope change.** **(a) It never makes an eligible fixture ineligible and changes no line but its `prev_scope`,
    its `from_slot` and its fixture lines, so never the base or an address pattern (D26(iv)); it governs only from its
    `from_slot`, after its own stamps and capture (D26); a fixture can leave the record only by a ruled new rule
    version (RECOMMENDED);** (b) a replacement may drop a fixture not yet committed: a scope change could then follow
    the Desk's view of a game.
16. **The read-backs.** **(a) At most two fetches of the slot address before its capture (B2 step 5), to our own file
    host (RECOMMENDED):** requests outside 596 item 3(a)'s count (which counts the authorities and the Archive),
    flagged for ruling; (b) none, accepting that a capture may meet a cached not-found page. Not taken: repeating the
    read-back until a latest time, which adds requests against "few and slow".
17. **UNASKED** (A13). 596 item 3(c) says "A slot with no capture, refused or blocked, is NOT VOID. Its lines are marked
    UNWITNESSED". **(a) UNASKED when we did not publish the manifest by the scope's `publish_by` or did not ask for its
    capture by `capture_by`, and no capture before kickoff holds it; UNWITNESSED only when we asked in time and the
    Archive refused, blocked, did not answer or captured something else (RECOMMENDED):** this narrows 3(c)'s "a slot
    with no capture" to the Archive's refusal or block of a capture asked for in time, and scores an UNASKED slot's
    committed lines against us, which is this spec's reading, not the plan's. *Cost:* our own claim decides between the
    two (the Archive lists no refused request): the mark `UNASKED` says we did not ask in time, and every other mark
    says we did, a `WITNESSED` mark the listing does not bear out included, which then reads UNWITNESSED (D12); the rule
    text's section 6 says so in plain words; so a false "refused" is still possible; it narrows the lever, it does not
    close it (*inference*). (b) UNWITNESSED for every slot with no capture, whatever the cause (3(c)'s words, the
    earlier draft): before kickoff, and with the Desk's knowledge, the send side could take a built and stamped slot out
    of every figure simply by not pushing it or not asking for its capture.
18. **A reply that does not verify, and a reply the guard refuses.** A reply that does not verify is no stamp (`no-stamp
    bad-reply`), not retried, and published as received (`<slot>.<authority>.bad`): 596 item 3(b) says "every stamp
    taken is listed". 590 item 8(a) takes "the guard on every outbound file", and a withheld reply could let us call a
    valid but late token bad and escape LATE. The readings for a reply the guard refuses: **(a) it is withheld, listed
    `no-stamp withheld`, and read as a stamp after kickoff, so every record of its manifest is LATE, a scope with one
    governs nothing and a reveal list with one never counts (RECOMMENDED;** the rule text's section 5): the guard runs
    on every outbound file, and a reply the guard withholds never lifts a record out of LATE. A valid reply we leave off
    the list altogether, as if no answer came, is not detectable by a reader; what that can and cannot buy, and the
    options, are D28's; (b) no guard on replies, only a check that the token's imprint is the manifest's SHA-256, and
    every reply published: a file would leave unguarded, against 590's words; (c) withheld and listed `no-stamp
    bad-reply` (the earlier draft): it reopens the lever.
19. **The placeholder.** The plan's form is kept: `MISSING placeholder-kickoff`, in the slot of the placeholder's own
    minute (A5). The readings: **(a) the test is our stored facts: the status we hold is the source's code for a time
    not yet fixed (for API-Football, `TBD`), or the stored time is `04:00:00Z` (RECOMMENDED;** rule text section 10),
    with no claim about what the source sends; (b) `04:00:00Z` alone, the house rule (placeholder.py:28-30): a PL
    fixture stored as `TBD` at an ordinary time would be committed at that time. A read on the laptop of what
    API-Football stores for an unknown PL time is offered, not required, under (a).
20. **The chain.** **(a) In build order, with `prev_slot` added to the plan's header, and every built manifest
    published, late if need be (A3) (RECOMMENDED);** (b) `prev` names the previous published manifest, which a build
    unit with no network cannot know.
21. **The public result source and the actual start.** The scope names the public source of start times and final
    scores (`result_source`), and every settlement line carries the actual start. No outside page was read to choose
    it. The readings: **(a) the competition's own published fixtures and results, named in the real scope by its
    address (RECOMMENDED;** *inference*: not read here); (b) another public results page, chosen by the architect's
    read; not taken: our own provider, whose ids need a key to resolve (#1172 (c)(i)), so a stranger cannot read it.
22. **Every published address is fixed in the rule text** (section 13), under one base the scope names: the rule text
    at `rules/pfr-rule-v1.txt`, each scope at `scopes/<its SHA-256>.txt` with its own stamps, so an older manifest's
    `scope=` always resolves; the authorities' ids in addresses are lowercase. **(a) As written (RECOMMENDED);** (b)
    the patterns in the scope only: within a chain they are frozen all the same (rule text section 3; D26(iv)), so
    the cost is that a reader must hold the scope before finding any file, the scope's own address among them, and
    a new season's chain could move them.
23. **A capture the Archive later stops listing.** The readings: **(a) the listing alone decides (RECOMMENDED;** the
    rule text's section 6): a capture no longer listed witnesses nothing, so the slot leaves the main group unless
    another capture witnesses it; we never ask for a removal, and every summary counts the slots with a `NOTE
    capture-removed` apart (written when we learn of a removal, D12(a)), so a pattern of removals shows; (b) a slot
    whose capture was listed and read byte for byte before its removal stays in the main group: it needs D12(b)'s
    read, which needs its own ruling and the Terms of Use read first; (c) a slot our settlement marked WITNESSED stays
    WITNESSED in every figure we give (the earlier draft): our claim would decide, against the rule text's "never
    evidence", and under D12(a) the mark cannot show the bytes; under (a), a slot we marked WITNESSED that the listing
    does not witness reads UNWITNESSED (rule text section 6; D12).
24. **What this spec adds to the plan's detail,** each **(a) as written (RECOMMENDED)** with its alternative:
    - the send unit spaces capture requests 25 seconds or more apart, and asks for no stamp or capture after its
      latest start (A11, B2); alternative: no spacing beyond 596 item 3(a)'s words;
    - "holds a manifest for slot S" is a capture whose first two lines are `pfr-manifest=1` and `slot=S` (A13);
      alternative: every capture with a 200 status is a byte string, so a not-found page would void a slot;
    - "before the first kickoff" in the witness rule is the earlier of the committed and the actual start, 3(b)'s bound
      carried over (A13); alternative: the committed kickoff alone;
    - `NO-LINE` and its four reasons (rule text section 8), and a fixture shown as cancelled or postponed at build time
      has no line (rule text section 4, B1); alternative: such a fixture gets a line `MISSING data`, so every eligible
      fixture is on a line;
    - the witness marks `VOID-SLOT` and `NO-SLOT`, and the `NOTE` line with its five words and their effects (rule text
      sections 8 and 12); alternative: free-text notes, which are no fixed vocabulary and could leak;
    - the settlement grammar: one file per UTC date of a slot, append-only, the last line that is not a `NOTE` the
      current state, `UNREVEALED` followed only by `UNREVEALED` or `EARLY` (rule text section 12; D29); alternative:
      one file per season, re-fetched whole;
    - the stamp list and its reasons `no-answer`, `refused`, `bad-reply`, `withheld`, `not-asked` (A6); alternative:
      the tokens alone, so a missing stamp is not listed, against 3(b)'s "every stamp taken is listed";
    - a scope not stamped and captured before its `from_slot` governs nothing (rule text section 3), and its lead of 24
      hours or more (B2, "the scope"); alternative: a lead of one hour;
    - a revealed record that disagrees with its manifest line (competition, kickoff, home, away, fixture, horizon) or
      with its scope (sport, model, role, horizon, outcomes, rule, a competition the scope names), or breaks section
      12's form, is no forecast: a missing forecast, against us, whatever its settlement line says (rule text sections
      1 and 8; B5 step 8); alternative: such a record is void, out of every figure, which would let a wrong record
      leave a losing game out;
    - a line's committed kickoff is the kickoff written on it, and a fixture with no line is judged by its actual start
      (rule text section 4); alternative: the kickoff stored when the scope is built;
    - the scope's `publish_by` and `capture_by`: the manifest published by K-3, its capture first asked for by K-2 (B2
      steps 4 and 6; rule text section 6); alternative: other
      minutes, ruled with B2;
    - a manifest is built when it has passed the guard and been written to the outbox; one the guard refuses, or a
      build that stops before that, is not built (A3; rule text section 4); alternative: built once its build starts,
      so a build that crashes after its first nonce is written is a manifest built and not published;
    - 596 item 2(c) holds back "THE FIRST CAPTURE"; this spec reads it as holding back every request to the Archive,
      the settlement-time reads of D12(b) included, until the Terms of Use read has run (A15); alternative: only
      captures wait for that read.
25. **What shows that a reveal met its deadline** (rule text section 9; A6). A record and a settlement file sit at
    addresses we can write at any time; neither is stamped nor captured under 596 item 3(a), whose discipline is "For
    one manifest"; and the repository's history is never evidence (#1172 (c)(ii) item 1). So, without more, a record
    revealed late looks the same as one revealed on time, and an append-only settlement file could be rewritten. A
    stamp does not close it: "A stamp proves a hash existed by time T; it never proves it was the only one" (#1172),
    nor that the file was public; and a record's commitment is public in its manifest before kickoff, so a list that
    names it shows nothing of the record's bytes. Only a public witness of the revealed bytes shows a reveal. Every
    option but (d) adds requests to outside services beyond 3(a)'s, so each needs a ruling; 3(a) stands as it is for
    manifests. The rule text's section 9 is written for three declarations of the scope's `reveal_witness` line,
    `none`, `stamps` and `captures`; under `none` and `stamps` it says in plain words that the deadline is our claim
    alone; the line of the scope that governs a record's slot decides, and a replacement never changes it (rule text
    section 3; D26). The readings: **(a) Captures: each revealed record's address captured, and a daily reveal list of
    the settlement files, stamped and captured (RECOMMENDED;** the sample scope's `reveal_witness=captures`; A6; B2,
    "the reveal list"; B5 step 10b). A record is published by its deadline only when a capture of its address, taken
    before that deadline, holds its bytes: their SHA-256 is its commitment, so a not-found page, or any capture taken
    before the record was published, witnesses nothing; a capture by anyone that holds its bytes counts, and one
    taken before its game started makes it `EARLY` (D29). Each record's capture is asked for at its reveal, once
    with one retry at most, and again at each later reveal before its deadline when none was taken; a record no
    capture holds by its deadline is `UNREVEALED`, against us, even when the Archive refused (said plainly; the
    alternative, counting it apart as an UNWITNESSED slot is, would let a refusal we claim take a losing record out
    of the figures, *inference*). Each reveal also publishes a reveal list at `<base>/reveals/<YYYY-MM-DD>.txt` (rule
    text sections 12 and 13) naming every settlement file it publishes by its SHA-256 then; it is stamped under a
    manifest's discipline (one request each, never two to one authority inside 15 seconds, one retry at most, for no
    answer only, a minute or more later) and its address is captured once, with one retry at most. A capture holds a
    reveal list for date D only when its first two lines are `pfr-reveal=1` and `date=D`; a list counts from its
    earliest such capture, and only when every stamp of it sits before that capture. Each hash a captured list names
    for a settlement file must be that of a beginning of the file's current bytes, no shorter from one date's list to
    a later one's, so a changed line shows, and every line of a changed file counts against us; two captures of one
    list's address that each hold a list for its date and differ make every line of every file either names count
    against us. *The extra requests:* each day, three stamp requests and at most one retry for the list, so with A11's
    discipline one more request to each authority a day; one capture request and at most one retry for the list, and
    the same for each record revealed, each at an address of its own, so at most two of a URL's five a day (596 item
    1(e)); on the day after a busy one about twenty-two captures more, about forty-four of the anonymous 200 with
    A16's count, and the 25-second spacing keeps any minute at three or fewer. *Cost:* requests beyond 3(a)'s words; a
    day whose stamps all fail waits for the next day's list, inside the 72 hours. (b) **The reveal list carries the
    records' bytes,** and only the list is captured: one capture a day in place of one per record. *Cost:* a list
    grammar that holds sixteen-line records, which the rule text's section 12 does not draft; it would change with the
    ruling. Carrying only each nonce and `p` would not do: a reader could not rebuild a record's bytes, since
    `kalshi_event` and `computed_at` are in no public file before the reveal. (c) **Stamps alone on the reveal list
    (`reveal_witness=stamps`), no capture:** neither the reveal deadline nor the settlement file's append-only history
    is shown to a reader, since we could stamp several lists for one date and later publish the one that suits us; a
    record's reveal time and every settlement line stay our claim, as under (d); three stamp requests a day and at
    most one retry, no capture. (d) **No binding (`reveal_witness=none`),** no request beyond 3(a): the rule text says
    in plain words that the deadline is our claim alone and that a reader cannot verify when we published a record or
    a settlement line, or that we never changed one.
26. **The scope chain, and when a replacement takes effect** (rule text sections 3 and 12; A4; B5 step 6). The earlier
    draft let a replacement scope begin at any slot and named no predecessor: two valid scopes could then be named
    alternately, slot by slot, and one UTC date could be governed by two scopes while its settlement file has one
    `scope=` line. (i) *The chain.* **(a) Every scope names `prev_scope` (the SHA-256 of the scope it replaces, or
    `none` for the first) and `from_slot` (the first slot it governs); a replacement keeps every line of its
    predecessor but `prev_scope`, `from_slot` and its fixture lines ((iv)); a scope governs from its `from_slot`
    until its replacement's; a manifest must name the scope that governs its slot, and one that names any other
    holds no valid line, every line of it against us; two scopes that name one `prev_scope` govern nothing, and the scope before them governs on; a scope other than the first
    governs only when the scope it names as `prev_scope` governs the minute before its `from_slot`; a replacement
    never changes `reveal_witness`, so the line of the scope that governs a record's slot (its settlement file's
    `scope=`) decides how its reveal is shown, and every scope of a season has the same one (RECOMMENDED;** the sample
    scope: `prev_scope=none`, `from_slot` equal to its `first_slot`); (b) no chain, each manifest's `scope=` deciding
    (the earlier draft): two valid scopes could be alternated. *A limit, said plainly:* a reader knows only the scopes
    the manifests name, so a replacement no manifest names is never seen; a manifest that fails to name a replacement
    that governs its slot shows once a later manifest names it. (ii) *Where a replacement begins.* **(a) At the first
    minute (00:00Z) of a UTC date after the date of its predecessor's `from_slot`, so that every UTC date, and so
    every settlement file, has one governing scope, the one its `scope=` line names (RECOMMENDED;** rule text sections
    3 and 12); the first scope's `from_slot` is its `first_slot`; cost: a replacement waits for the next date, on top
    of its 24-hour lead (D24), which costs no fixture, since eligibility is by rule (D9); (b) at any slot, with
    `scope=` moved from the settlement file's header to every line: one more field per line, and a file may mix
    scopes. (iii) *Which scope a build names, when it cannot see the witness.* A replacement governs only when a
    capture taken before its `from_slot` holds its bytes, and only when the scope it names governs the minute before
    its `from_slot` (rule text section 3); but under D12(a) the publisher reads no listing of the Archive's, and Save
    Page Now's answer cannot show that a capture holds the bytes. So a build cannot know which scope governs: a
    replacement whose only capture held a not-found page governs nothing, and naming it makes every manifest of its
    dates count against us; falling back to the old scope when the replacement in fact governs does the same. The
    readings: **(a) one read of the Archive's listing of the replacement's address, and one raw fetch of a capture it
    lists, by `pfr-send`, after the capture and at least an hour before `from_slot`; the build names the replacement
    from its `from_slot` only when that read shows a capture before then that holds its bytes, and otherwise goes on
    naming the scope before it (RECOMMENDED):** requests outside 596 item 3(a)'s count, flagged for ruling as D16's
    read-backs are and, under A15, made only after the Terms of Use read; *cost:* it narrows the gap and does not
    close it: a capture the read missed, or a stranger's capture of the same bytes taken after the read and before
    `from_slot`, still makes the replacement govern, and every manifest of its dates that names the scope before it
    then counts against us (*inference*); (b) a rule-text reading: a replacement governs only when, besides its stamps
    and its capture, the first manifest built at or after its `from_slot` names it; no read, but the publisher then
    chooses, before kickoff, whether a replacement takes effect, a lever over which scope's forecasts count for a
    date, though never after a result (*inference*); (c) no read: the build names the replacement whenever Save Page
    Now's answer says a capture was taken (D12(a)); a capture of a not-found page then makes every manifest of its
    dates count against us. (iv) *What a replacement may change* (rule text section 3; A4; B5 step 6). The
    earlier draft kept only a replacement's season and `first_slot` (and said it never changes the base, an address or
    `reveal_witness`, with no effect named): a replacement could then add a competition or change the role, the
    horizon, the outcomes or the model and still govern, and the records judged against it would pass, though 596 item
    4(b) fixes phase one as the PL live model, role live, at the closing horizon. The readings: **(a) a replacement
    changes only its `prev_scope` line, its `from_slot` line and its fixture lines (which it may add to, change or
    drop, eligibility being by rule, D9); every other line is its predecessor's, byte for byte and in order, so every
    scope of the chain has the first scope's sport, competitions, season and `season_end`, `eligible`, role, model,
    horizon and `horizon_rule`, outcomes, rule id and hash, base and every address, `reveal_witness`, authorities,
    `first_slot`, vocabularies and plain-words lines; a scope that changes any of them governs nothing, nor does any
    scope after it, and every manifest that names it holds no valid line, against us; the reader's step 6 compares
    them (RECOMMENDED);** *cost, said plainly:* a model promotion is then no scope change: from the day the scope's
    model is not the live one, its lines are `MISSING no-prediction`, against us, until the next season's chain or a
    ruled new rule version; a moved address of the public result source, or a corrected plain-words line, waits the
    same way; and `season_end` cannot follow a league that extends its season (a game played after it is still
    eligible, and a void record of a game unplayed by then is revealed at its deadline). (b) A named list of frozen
    lines (sport, competitions, model, role, horizon, `horizon_rule`, outcomes, rule, base and the addresses,
    `reveal_witness`, authorities, season, `first_slot`), every other line free to change: `result_source` and
    `season_end` could then follow the league, but a replacement could move the public source that settles every
    line, or the deadline of every unplayed game, a lever over settlement chosen before the results (*inference*).
    (c) As (a), with the model free to change to the PL model that is then live, at a date boundary: reads 596 item
    4(b)'s "the live model" as the role, not a version; *cost:* one chain mixes two models, and every figure over it
    spans both unless split by `model=`.
27. **One line per fixture that is not void** (rule text sections 4 and 8; A3; B5 step 9b). The earlier draft let a
    fixture be committed in a second slot while its first line still stood: a game moved by an hour or less after its
    line was out, committed again in its new minute's slot, would have two lines, neither void, two settlement
    histories, and both counted. Nothing a reader checked forbade it. **(a) A fixture has at most one line that is not
    void across the manifests of the chain; a fixture with a line in a built manifest is in no later slot unless the
    kickoff we hold for it, as that slot's manifest is built, is more than 1 hour from the committed kickoff of each of
    its earlier lines, so that each earlier line is void as postponed or re-dated if the game starts then (rule text
    sections 4, 7 and 10; the condition rests on what is known at build time, since a void is decided by the actual
    start); if two or more of a fixture's lines are not void, the first built stands and every
    later one holds no forecast, a missing forecast against us whatever its settlement line says; our settlement writes
    each line's own section 7 status, and the reader finds the extra line over the walked chain, step 9b
    (RECOMMENDED);** *why the first stands:* it was built and published first, so the publisher cannot choose, after a
    move, which of two forecasts counts. (b) As (a), with a settlement status of its own for the extra line (for example
    `DUPLICATE`): our claim made visible, but one more word in the fixed vocabulary, the scope and section 12, and the
    reader's check over the chain is still what decides. (c) The later line stands and the earlier one is void: a move
    of minutes, which is our source's state and not always a public fact, would let the send side replace a committed
    forecast with a later one before kickoff, and a void would no longer follow from public facts alone (rule text
    section 7), so not recommended.
28. **A stamp we receive and do not list** (rule text section 5; A6, A7, A12). 596 item 3(b) is ruled and stands: "every
    stamp taken is listed, at least one is needed, and each must sit before the earlier of the two kickoffs". But a
    reader checks it over the stamps the list names: a valid reply that came after kickoff and that we wrote as
    `no-answer`, `refused` or `not-asked` cannot be detected, so the earlier draft's "withholding can never help us" was
    false. What leaving out such a reply can buy: a record whose manifest has a listed stamp before kickoff escapes
    `LATE`, a scope with a listed stamp before its `from_slot` governs, or a reveal list with a listed stamp before its
    earliest capture counts (rule text sections 3 and 9), when another authority signed after that time. What it can never buy: a stamp over a SHA-256 cannot be made before the file exists,
    so no manifest can be shown to exist earlier than its earliest published stamp that verifies, and a manifest made
    after kickoff has no stamp before it, whatever is left out; and a WITNESSED slot's manifest is the bytes its
    pre-kickoff captures hold (rule text section 6), so leaving out a reply never chooses between manifests. The
    readings: **(a) say that limit in plain words in the rule text, as above, and keep 3(b)'s rule as ruled
    (RECOMMENDED;** the rule text's section 5); (b) require all three authorities' replies, each listed and published,
    before a manifest counts: a reply left out then makes every record of the slot `LATE`, so leaving one out never
    helps; *cost:* one authority down, refusing or slow (FreeTSA's page: "provided on a best-effort basis", 596 item
    1(a)) makes every record of the slot `LATE`, against us, and it adds to 3(b) a condition the ruling does not state;
    (c) other, by the architect's ruling. No reading loosens 3(b): none reads the time rule on fewer stamps than the
    list names.
29. **A record public before its game started** (591 item 1; rule text sections 1, 8 and 9; A8; B5 step 10b). 591 item
    1(a) rules "No probability of ours is public before kickoff, for any role". The earlier draft bounded a reveal only
    from above, by its deadline: a capture of a record's address taken before kickoff (a push of `records/` too soon,
    by any fault) satisfied it, and the record read as revealed and counted. Two questions. (i) *The bound.* **(a) The
    game's actual start, by the scope's public source: a record any capture of whose address holding its bytes was
    taken before it is `EARLY`; a game that never started gives no bound (RECOMMENDED).** *Why the actual start:* 591's
    "before kickoff" is the game's; the earlier of the committed and the actual start (the time rule's bound, 596 item
    3(b)) would let a record public during a delay, before its game began, go unmarked; the later of the two would mark
    `EARLY` a void record that section 9 reveals after its game, re-dated earlier, was played but before its old
    kickoff. *Cost, said plainly:* a game revealed as cancelled and later played after all makes its record `EARLY`
    through a reveal the rule itself ordered, against us; and for a game never started an early publication is not
    caught by this bound. (b) The earlier of the committed and the actual start: one bound for both rules, at the cost
    above. (c) No earliest bound, the record counting as it stands with a `NOTE nonce-leaked`, as a leaked nonce does:
    591's rule would then bind no figure. (ii) *The penalty.* **(a) An `EARLY` record holds no forecast: its line, void
    or not, is a missing forecast against us, in its slot's group, whatever its settlement line says; our settlement
    adds `EARLY` (a new status word) and a `NOTE nonce-leaked` once we learn of it, and the captures decide
    (RECOMMENDED;** the scope's `marks` line carries `EARLY`). Under D12(a) we read no listing after the games, so the
    mark follows a report or our own finding, never a read of ours, and adds no request; *why void or not:* the held
    void record is exactly what 591's rule protects (A6), and counting it against us can never help us. (b) Void:
    out of every figure, listed apart: a lever, since a forecast we doubt could be taken out of the figures before
    kickoff by publishing it early. (c) As it stands, with a NOTE only: no figure would show the breach.
30. **A record's `computed_at` outside its horizon's window** (rule text sections 1 and 11; A1; B5 step 8). The plan
    says `computed_at` is our own clock, informative, never evidence (#1172 (c)(i)). The earlier draft checked only its
    form, so a record that said itself it was made before K-45 or stored after K-20 still counted. **(a) A record whose
    `computed_at` lies outside its horizon's window, counted back from the committed kickoff on its manifest line (for
    `closing`, K-45 to K-20, both ends included, D5(a)), holds no forecast: a missing forecast, against us; the rule
    text says plainly that `computed_at` is our claim, so the check catches a breach a record admits and never proves
    a record compliant, the stamps alone bounding the time (RECOMMENDED).** (b) The window counted from the actual
    start: a game that started earlier or later than the kickoff we committed would then make a record that kept its
    window by that kickoff count against us, for a fact the build could not know. (c) No check, as the earlier
    draft: an admitted breach of the horizon counts.

## (E) The files beside this spec, and their hashes

`docs/specs/public-forward-record/` (README.md says what each is; in the samples every value from data is made up;
phase one's fixed vocabulary is shown as is, D14):

| File | SHA-256 | Cited by |
|---|---|---|
| `rule-pfr-v1.txt` | `a65f799b3ffa6854b4ad93f8594355c9f78e7067e5018f8962d9a7356e42fede` | `rule=` in the record, the scope and the settlement |
| `scope-sample.txt` | `e4f94d63ac3529c716a12178ed54e9b258d1c4a6261f50de6b5c1d95d9f2f9a3` | `scope=` in the manifest and the settlement |
| `record-sample.txt` | `be1a9f1c6f1d58815d51ad172faf3b3939c05eeab52ebe310bb5df1763bb47ed` | the manifest's first fixture line (line 6); the settlement's first data line (line 5) |
| `manifest-sample.txt` | `d88a19f63b27976913029543d547fc9d677ee891a04525ad2e186edc2814ed64` | (the next manifest's `prev`, were there one) |
| `settlement-sample.txt` | `d7eb76b90dbe548c39ef168c26b8a83b6f2e4afb528d8e7fc7748d2811a60847` | — |

Every one of the five passes `bulletin_offence` (src/privacy_patterns.py:380-390) on every line and as a whole text.
