# Desk policy v1.2: the unit is a fraction of the pool (ARCHITECT 2026-10-30, addendum 179, #732)

Policy class. The rule ships in its own small PR first (review stop rule, item 5), and nothing else rides it. The rule is the operator's ruling of 09:26 ET. No dollar figure of any kind appears in this spec, the code, the tests or the ledger entry: names and fractions only.

## The ruling (verbatim, items 1 to 7)

> "1. THE RULING (operator): a unit is 8% of the money pool, growing and shrinking with it. The architect advised 2–3% (quarter-Kelly on noisy edges; the exec >= 4 cohort stands 8–5 and -1.0u) and the operator kept 8%: recorded here as the operator's sizing decision with the architect's advice beside it, not re-opened. The half-unit cohort (0 < exec < 4, QB-clean) is therefore 4% of the pool; LADDER notional and the floor-blocked notional lines stay notional at 1u."

> "2. THE POOL: the Kalshi account's value — cash balance plus open positions at cost; nothing off Kalshi counts (the architect's reading; the operator corrects it if the pool is wider). Law 1 first: Code prints the KEY NAMES of the Kalshi portfolio balance endpoint's real response and, if open positions' cost is not in it, the positions endpoint's — names only, never a value — and builds the read on the names that exist, not on remembered ones."

> "3. THE READ, ONCE A DAY: the day's unit is computed at the day's FIRST Desk page on the host (the first slate stage of the ET day) as floor(UNIT_FRACTION × pool) in whole dollars, written to a small state file under logs/ (never data/) keyed by the ET date, and every later page that day — slates and closings of every family — reads that file; the unit never changes inside a day and never from a bet's own result. The laptop's morning console prints the same read for the record (its own call); the laptop's pages (MLB, when the season returns) read it the same way."

> "4. FLOOR, FAILURE, FALLBACK: the floor is SP_UNIT_FLOOR_USD, set by hand in host.env and the laptop's .env (value never in the repo; blocks check the name only), with the one requirement that a half-unit buys at least one contract at any price. A balance read that fails leaves the day's unit UNREAD: the page carries no order line and says "unit unread — no order" (law 4); a PLAY with no order line is not placed; the previous day's cached unit is NOT reused silently. SP_UNIT_USD is retired from the Desk's sizing (kept in .env only as the ledger's historical unit for rows before the switch)."

> "5. WHAT IS PUBLIC AND WHAT IS NOT: the fraction (UNIT_FRACTION = 0.08, HALF_UNIT_FRACTION = 0.04) and the names are code (desk_policy, v1.2) and may be printed; the pool's dollar value and the day's dollar unit go on the pages (the private mirror) and the laptop's logs only — never the public repo, an Issue, a PR, a test fixture or a ledger entry."

> "6. THE RECORD: W-L and units stay the record; every page's order line stamps the day's unit ("1u = $X") as now, so the ledger's dollar P&L per row is the row's unit × its result; nothing in RESULTS.md, the cohort lines or the tally changes meaning."

> "7. ORDER LINES: contracts = floor(units × unit_dollars / limit) as today, on the day's unit. The Desk's "take at the ask, spread < 3¢" doctrine stays; Code adds to the page the order's size against the visible depth at the ask (contracts available at the limit, from the orderbook read the Desk already makes) and a line "size over the ask's depth: N contracts" when it is — informational; the architect reads it on the first pages at the new size before any doctrine change."

## The code

**`src/walters/desk_policy.py`.** `POLICY_VERSION = "v1.2"`. The module defines these constants:

| Constant | Value |
|---|---|
| `UNIT_FRACTION` | `0.08` |
| `HALF_UNIT_FRACTION` | `0.04` |
| `UNIT_FLOOR_ENV` | `"SP_UNIT_FLOOR_USD"` (the name only) |
| `UNIT_UNREAD_TEXT` | `"unit unread — no order"` |

How sizing works:

- Every call, tier and units count is v1.1's. A unit's dollars are the day's unit.
- A 0.5u row is `HALF_UNIT_FRACTION` of the pool by arithmetic, so the half-unit cohort has no code path of its own.
- LADDER notional and the floor-blocked notional lines are in units and stay so.

`unit_size()` returns the unit in force. When more than one applies, the first in this list wins:

1. `unit_override` (desk-rescore: the file's own basis);
2. `UNIT_PIN` (tests only);
3. the day that `annotate` / `parlays_doc` read once for their own `now` (`_day_scope`);
4. otherwise, a read of the wall clock's ET day.

Each order line is written on that unit:

- **Read day.** The basis is `1u = $<n>`, in the pre-v1.2 label's shape. `contracts = floor(units × n / limit)`.
- **Unread day.** `order.text` and `order.contracts` are null, `order.why` is `UNIT_UNREAD_TEXT` verbatim, and `order.unit` is `unit unread`. The exec gate prices its fee at the reference fill (10 contracts per 1u, the pre-v1.2 default), and `desk.exec` / `desk.ladder_exec` carry `contracts_basis` "reference fill, no order (unit unread)" beside that count. **This is not neutral (judgement J1, for the architect):** the taker fee rounds per fill of the order's own count (#87 v1.1 (h)), so on a read day it rounds at units × the day's unit / limit, and a borderline row's exec edge, tier and units can differ between a read day and an unread one. A synthetic receipt: an NFL row at a 0.55 ask whose exec edge sits at 4pp is a 1u PLAY on an unread day and a 0.5u PLAY on a read day. Which basis is right is the architect's ruling; the record's tier depends on the read until then.

`desk_meta.unit` holds `{state, et_date, label, why, fraction, half_fraction, floor_name}`.

**`src/walters/desk_unit.py`.** The day's file is `logs/desk_unit_<ET date>.json`.

- The folder is `SP_DESK_UNIT_DIR`, else the checkout's `logs/`. A path with a `data` segment is refused (law 5).
- The file is written ONCE: a hidden temporary name, then `os.link`, which refuses an existing name.
- A later read that day, a retried slate or a second process finds the file and never reads the pool again.
- `unit = max(floor(UNIT_FRACTION × pool), floor)` in whole dollars.
  - The floor must be a positive whole number. Half of the floor, and half of the unit, must buy one contract at 0.99, the highest limit an order writes. If not, the day is unread.
  - With the floor unset, no floor is applied and the record says so. The half-unit requirement still holds.
- A failed read writes nothing: that page is unread ("unit unread — no order"), and the next page that day, slate or closing, reads again; the first page whose read succeeds writes the day's file, which then stands (ARCHITECT 2026-10-30 10:15 ET, addendum 180 item 4, verbatim: "the unit file for the ET date is written by the FIRST page that day whose read succeeds; a page that finds no file for its ET date makes the read itself and writes the file on success; a page that finds the file never rewrites it (fixed for the day stands). So a failed read at the first page costs that page its order line, not the day's.").
- A day with no file is unread, and yesterday's file is never read.
- A file that is not this day's `desk_unit_v1` record is unread.

**`src/walters/kalshi_pool.py`.** The pool is cash plus open positions at cost, in dollars. It is a GET read through `scripts/kalshi_trade_api_probe.py`'s `Client` (loaded from its file, with the probe unchanged) and signed with `KALSHI_API_KEY_ID` / `KALSHI_PRIVATE_KEY_PATH`.

- **The names (#732's receipt) and their read (ARCHITECT 2026-10-30 13:00 ET, addendum 186), verbatim:** "THE MONEY UNIT: the `_dollars` STRING fields, read as Decimal — never the int fields (balance, portfolio_value), whose unit is not asserted by the response. That settles per_dollar: there is none to assume." "THE POOL = Decimal(balance_dollars) + Σ Decimal(market_positions[].market_exposure_dollars) over EVERY page of /portfolio/positions (cursor until empty; the request's paging names are the documented ones — limit and the cursor parameter — quoted from the API reference in the PR, as Code's spec already requires; a page loop past a cap of 20 pages reads UNREAD, never a partial pool). ... portfolio_value is NOT used (it is Kalshi's own valuation; the pool is at cost, not marked to market). event_positions is not used (one pool, no double count)."
- **The definitions.** Read by the architect from the live reference 2026-10-30 (docs.kalshi.com is not reachable from Code's session); addendum 187, verbatim:
  - https://docs.kalshi.com/api-reference/portfolio/get-positions: `market_exposure_dollars` "Cost of the aggregate market position in dollars" (the cost basis 186 item 3 requires); `cursor` "The Cursor represents a pointer to the next page of records in the pagination. Use the value returned from the previous response to get the next page."; `limit` "Parameter to specify the number of results per page. Defaults to 100."; the endpoint "Returns unsettled positions by default"; `count_filter` "Restricts the positions to those with any of following fields with non-zero values, as a comma separated list. The following values are accepted - position, total_traded". Not used, for the record: `total_traded_dollars` "Total spent on this market in dollars"; `event_exposure_dollars` "Cost of the aggregate event position in dollars"; `position_fp` "String representation of the number of contracts bought in this market. Negative means NO contracts and positive means YES contracts".
  - https://docs.kalshi.com/api-reference/portfolio/get-balance: the endpoint "Returns the balance and portfolio value for a member. Both values include all exchange indexes unless `exchange_index` is provided."; `balance_dollars` "Member's available balance as a fixed-point dollar string for the requested account and exchange index."; `balance_breakdown` "User balance breakdown per exchange instance, omitted only when using a subaccount-restricted API key." So `balance_dollars` is the total across the exchange indexes when `exchange_index` is omitted (the read omits it): the breakdown is not read, and its absence never makes a day unread (186 item 4's first branch).
- **`POOL_FIELDS`:** `cash` `balance_dollars`; `positions` `{path /portfolio/positions, list market_positions, cost market_exposure_dollars, cursor cursor, cursor_param cursor, limit_param limit, params {count_filter: position}}`. `settlement_status` is omitted (unsettled = open), `limit` is the documented default 100, and the loop follows the cursor until it is empty, with a 20-page cap (`MAX_PAGES`): past it the day is unread. Every amount is a `_dollars` string read as Decimal; an int, a float or a bool is unread ("not a dollar string"). `per_dollar` is gone.
- **For the record (187 item 4):** `balance_dollars` is the AVAILABLE balance, so cash reserved by a resting order is outside the pool until it fills or cancels (conservative; the Desk places no resting orders).
- A missing key, a non-200 answer, a timeout, a bad value or a spec in another shape is unread, never a partial pool.

**`cli.py desk-unit`.** This runs the read once a day and prints the fractions, the floor's name and the state.

- The pool and the unit in dollars print only where the role as the process was started with it (`config.PROCESS_ENV_ROLE`, read before `.env` is loaded: addendum 183 item 2(1), "never from a file the code opens"; no role, no figure) is `laptop`.
- It ends `DESK-UNIT state=… et_date=… new=…`.
- It exits 0, except exit 2 for a `data/` folder.

**`deploy/hosting/closing.py`.** `_slate` runs `read_day_unit` after the backup and before the steps: `python cli.py desk-unit` through the chain's step runner.

- The read is not one of `resolve_steps`' steps.
- Its exit never fails the slate.
- The receipt keeps `unit` {state, et_date, new, exit}, never a figure.
- Pages:
  - On an unread day the slate page adds `unit unread — no order` on its own line.
  - A closing page's PLAY line, and the console summary, print the unread text verbatim in place of the order.
  - An order's `depth_note` follows the order.
- C8 stands: closing.py neither imports the Desk nor names a trading path. The docstring's "never opens Kalshi's trading API" is amended to name the slate's one read (judgement J2).

**Depth (item 7): WITHDRAWN AS WRITTEN (addendum 182 item 5); a follow-up Issue.** Item 7 says "from the orderbook read the Desk already makes". **No orderbook read exists today.** The `/markets` listing's level sizes are received but not stored, so no export leg carries a size, and no depth field's key name has been read from a real response (law 1). So no field name is guessed: `desk_policy.depth_note(contracts, depth)` holds the line's text, "size over the ask's depth: N contracts" (N the depth at the ask, a TAKE order only), and its arithmetic, and `order_line` reads no depth from any leg. The closing page passes an order's `depth_note` through when an export ever writes one; none does. Wiring it (a stored size, under its enumerated key name, and the order's size against the depth on the page, not only the over-depth line) waits for the architect's ruling on #732.

## Ruled (ARCHITECT 2026-10-30 11:20 ET, addendum 182)

- **The merge and tag hold (item 1)** stood as built, and is met by round three's push (addenda 186-187: `POOL_FIELDS` on #732's names): the PR was not merge-ready while `POOL_FIELDS` was None. No stub merge, no switch keeping the v1.1 unit, and v1.6.2 does not carry the change until the names are in it. The names land as one reviewed change in this PR, with a test on those names, after the operator's block output is on #732.
- **J1 (item 2), as built.** "The exec edge is the edge of the order the Desk would place; with no order (unread) the reference fill (ORDER_UNIT_CONTRACTS per 1u, the pre-v1.2 basis) is the basis, labelled contracts_basis on the row." The synthetic receipt (the 0.55 ask at 4pp, both bases' tier) is pinned: `test_j1_the_read_can_move_a_borderline_tier`. The thresholds stand.
- **J3 (item 3).** "the floor never funds a unit the pool cannot. A floor above floor(pool) makes the day UNREAD, the reason named ("floor above the pool") ... A floor above the fraction's unit but within the pool applies as the operator's hand-set minimum, said by name as built."
- **J6 (item 4).** Each machine reads its own pool and writes its own file. `compare_exports` masks the unit-bearing fields (order.unit, order.text, order.contracts, desk_meta.unit, and the laptop-only pool field wherever it appears), compares the rest and prints the masked count. That is its own small PR after this one, merged before v1.6.2's compare morning.
- **Item 7 (item 5), withdrawn as written.** The premise ("the orderbook read the Desk already makes") was wrong: there is none. `depth_note`'s text and the page's pass-through stay as built (small, inert). Wiring it is a follow-up Issue, with no date, after the first week at the new size.
- **The Cockpit (item 6)** is one follow-up PR on `tools/cockpit.html` (below).
- **J2, J7, J11, J12 (item 7):** as built.
- **J4 and J5 (addendum 180 item 4).** "the unit file for the ET date is written by the FIRST page that day whose read succeeds; a page that finds no file for its ET date makes the read itself and writes the file on success; a page that finds the file never rewrites it (fixed for the day stands). So a failed read at the first page costs that page its order line, not the day's." A failed read is retried by the next page, and a closing that finds no day file runs `desk-unit` itself before its export, as the slate does.

## NFL market-only (ARCHITECT 2026-11-02 10:15 ET, addendum 214)

- **Item 2 (verbatim, in part):** "nfl_elo_v1's certification was earned on defective data and is VOID on the evidence; the model is UNCERTIFIED as of this addendum. NFL goes MARKET-ONLY (PAPER, exactly as NHL and NCAA: no model-edge call, no units, no position; the value shadow lines continue unstaked as the record) until a forward confirmation passes."
- **Item 4(a) (verbatim):** "THE POLICY PR, small: the NFL family's Desk engine reads market-only — every NFL row's call is PASS with the reason "nfl_elo_v1 uncertified (addendum 214): market-only until the confirmation read"; units 0; the model's probabilities, divergence and quarantine fields stay on the page labelled uncertified (the confirmation's record); shadow_units as today; the Cockpit shows the state as it shows NHL's. Tests pin: no NFL PLAY can be produced."
- **The code.** `desk_policy.NFL_MARKET_ONLY_RULE` (on), applied by `nfl_market_only` after the whole chain (and after Q3 K1). `POLICY["NFL"]` is unchanged, so the floor, the quarantine, the QB and empty-injury-list rules, the exec gate and the kalshi-only reference still run and size the record; then every NFL row becomes PASS, units 0, class pass, `pass_kind` `market_only`, its reasons the ruled line alone, the tag "market-only: nfl_elo_v1 uncertified (addendum 214)" appended to the chain's tags. Edge, market reference, `shadow_units` (a quarantine shadow keeps its size and tags), the exec block (priced at the size the chain gave) and the value shadow are the chain's, as before. `desk.market_only_hold` carries the chain's own call, units, class, pass kind and reasons, record only. It is not NHL's `passAll`: that turns a row PASS before the quarantine and value-shadow lines and skips the kalshi-only reference, which would lose the record. No order, no parlay leg (a parlay takes non-PASS calls only), and an NFL fixtures row gets no venue call ("NFL market-only (addendum 214): no units, no position — no venue call"). `desk_meta.nfl_market_only_rule` says it is on. `POLICY_VERSION` stays v1.2 (the architect's question). The frozen golden runs with it off (`base_v11()`); `nfl_market_only_rule_off()` is for comparisons and the tests of the sizing rules.
- **The file.** `export-nfl-predictions` adds the top-level `certification` field ("uncertified (addendum 214): …"), additive; the note's lead says UNCERTIFIED; no field is renamed or removed and every row still reaches the Desk.
- **The Cockpit.** The NFL policy line reads "PASS all (market-only since 2026-11-02, addendum 214 …)", as NHL's reads "PASS all (pre-gate …)"; a `market_only` row is tagged "market-only · uncertified", shows the hold (record only), and the Desk summary counts it.
- **Lifted** only by the architect's ruling on the forward confirmation (item 3).

## MLB market-only (ARCHITECT 2026-12-21 09:52 ET, addendum 744 item 2)

- **Item 2(a) (verbatim):** "THE RULE. NO MLB ROW IS A DESK CALL: no model-edge call, no venue call, no Kalshi-only call, no units, no position. It stands until a successor is certified and has met its confirmation, and it is lifted by my ruling and by nothing else. v2 cannot lift it: it is no candidate and has no confirmation window (item 5)."
- **Item 2(b) (verbatim):** "THE FORM IS 214's, as #778 built it for the NFL. The chain runs for an MLB row as it does today; then the row is turned PASS, units 0, pass kind market_only. The chain's own call, units, class, pass kind and reasons ride in market_only_hold, for the record only. The value shadow and the exec block follow the chain's own kind. It is not passAll. It is TYPED, as 483 item 5(c) ruled for the NFL's: the rule and its words change only with the ruling that lifts them, never by a registry read."
- **Item 2(c), the words:** reason "mlb v2 uncertified (addendum 744): market-only until a successor is certified and confirmed"; tag "market-only: mlb v2 uncertified (addendum 744)"; venue reason "MLB market-only (addendum 744): no units, no position — no venue call". **Item 2(e):** K1 and K3 are not changed.
- **The code.** Its own switch beside the NFL's, `desk_policy.MLB_MARKET_ONLY_RULE` (on), `MLB_MARKET_ONLY_SPORTS` ("MLB",), and `MLB_MARKET_ONLY_KIND`, the NFL's string `market_only`; never "MLB" added to `NFL_MARKET_ONLY_SPORTS` (the words differ). `mlb_market_only` runs in `desk_call` after K1 and after the NFL turn. `POLICY["MLB"]` is unchanged, so the floor, the >8pp quarantine, the postseason half, the exec gate (and its exec <= 0 PASS) and Q3 K1 still run and size the record; then every MLB row becomes PASS, units 0, class pass, `pass_kind` `market_only`, its reasons the ruled line alone, the ruled tag appended to the chain's tags. Edge, market reference, `shadow_units`, the exec block and the value shadow are the chain's; `desk.market_only_hold` carries the chain's own call, units, class, pass kind and reasons with `rule` "addendum 744 (MLB market-only)" and `certification` "uncertified" (typed, 483 item 5(c); the NFL hold's `rule` stays "addendum 214 (NFL market-only)"). `chain_kind` reads the hold's kind, so the value shadow and the exec block follow the chain's own kind.
- **Each MLB-only branch of the chain on a market-only row.** K1 (a Kalshi-only MLB row): K1's PASS comes first, so the hold reads `would_pass_kind` `kalshi_only_suspended` with K1's reason, `kalshi_only_hold` stays beside it, and there is no exec block or value shadow (a no-call kind), as before. The >8pp quarantine: the shadow keeps its size and tag (`is_quarantine_shadow` stays true), the hold's pass kind is null, and the value shadow and exec block are priced as the chain sized them. The postseason half and the exec gate: the held units are the halved ones; an exec <= 0 PASS is held as `exec_non_positive`. Started and kickoff-clock rows: held under their own no-call kinds (no exec block, no value shadow). The stale-price rule (off today) runs after the turn and turns only PLAY or LADDER, so it never turns an MLB row while 744 holds. No order, no parlay leg, no position, and an MLB fixtures row or Next-24h card row gets no venue call (the venue reason above).
- **Switches and version.** `desk_meta.mlb_market_only_rule` says it is on. `POLICY_VERSION` stays v1.2 (addendum 217 item 1's precedent for #778: a market-only state is a family's certification state, not a sizing rule). The frozen golden runs with it off (`base_v11()`); `addendum_off()` holds it on (desk-rescore's base arm); `mlb_market_only_rule_off()` is for comparisons and the tests of the sizing rules. `desk-rescore` names a published MLB PLAY it turns `MLB MARKET-ONLY`, and still counts a Kalshi-only one under the kalshi-only suspension (its rescore row's `chain_pass_kind`) and one the >8pp quarantine shadows as quarantined (its rescore row's `chain_quarantined`): the counts stay where the chain put them. NFL's verdict and counts are unchanged (a held NFL quarantine shadow is still not counted quarantined).
- **The Cockpit.** The MLB policy line reads "PASS all (market-only, addendum 744 …)", as the NFL's does; a `market_only` row is tagged "market-only · uncertified" and shows the hold, as the NFL's; the Desk summary counts market-only rows by the row's own sport ("market-only (MLB, uncertified)").
- **Lifted** only by the architect's ruling, after a successor is certified and has met its confirmation (item 2(a)).

## The early-entry arm (ARCHITECT 2026-11-07 08:55 ET, addendum 283; Issue #862)

The declaration, verbatim: "THE EARLY-ENTRY ARM, declared on the operator's decision (08:42 ET: "Let's do it"): the operator may open a position when a PREMATCH page shows a PLAY, days before kickoff if the page does; the CLOSING page stays THE call and settles what happens to the early position; never in play; measured from the first fill with a pre-committed read at 30 fills; the ledger attributes every fill. The venue's interest on open positions is a ledger line, not a reason. Nothing else about the Desk changes."

**Items 2 and 3, verbatim** (the arm's rules, standing from 2026-11-07, and its pre-committed measurement):

2. THE ARM, THE RULES (standing from today):
   (a) WHEN: a position may be opened on any match whose latest PREMATCH page (the family's export: today only SOCCER/PL has calls; NFL is market-only and its pages print PASS; MLB is off-season) shows desk.call PLAY — from the moment that page is published, any number of days before kickoff.
   (b) WHAT: the SAME SIDE the page picks; the SIZE the page's units (0.5u or 1u — the page's half-unit rules apply as printed); the PRICE at or below THAT PAGE's own ask (the exec basis printed on the page; the page's all-in cost less its fee is the ask it priced) — never above it, never at a later ask that is higher. The page's number is the limit, exactly as the closing page's number is the limit for the closing call.
   (c) THE CLOSING PAGE SETTLES IT: (i) the closing page PLAYs the same side → the early position IS the call's position; no second entry unless the closing units are LARGER, in which case the difference may be added at the closing limit (the ordinary call); (ii) the closing page PLAYs the same side at SMALLER units → the excess is sold before kickoff; (iii) the closing page PASSes, or picks another side → the early position is EXITED before kickoff at the market, whatever the price — the flip is the arm's cost and is booked to the arm, never hidden; the other side is entered only by the ordinary closing call if there is one.
   (d) NEVER IN PLAY: from kickoff a position is held to settlement. No sale, no add, no hedge after the start — the Desk makes no call after kickoff, the model has no in-play edge, and a live market is a counterparty that is watching the game. An exit after kickoff is a breach of the arm and is recorded as such.
   (e) THE PASS DISCIPLINE IS UNTOUCHED: a PASS on the prematch page is a PASS; a value shadow is a shadow; the floor, the half-unit rules, the exec rules, the QB rule and the no-NFL-position rule stand. The arm changes WHEN a PLAY may be filled, not WHAT is a PLAY.
   (f) INTEREST: the venue's interest on open positions is a LEDGER LINE of its own (the CSV import's interest rows, if the export carries them, under their own kind; never attributed to a call or to the arm); at single-digit annual rates it is about a hundredth of a cent per contract per day — against price moves of a cent or more it enters the read as a line, never as a reason to enter early. The rate is never written into the repo.

3. THE MEASUREMENT, pre-committed before the first fill: per early fill the ledger records early_price (the fill), closing_cost (the closing page's all-in cost on the same side; null if the close PASSed), early_clv_cents = (closing_cost − early_price) × 100 (positive = early was cheaper than the close would have been), flip_exit_price and flip_cost_cents where (c)(iii) applied. THE READ at n = 30 early fills (flips counted in the 30): the arm CONTINUES only if the mean early_clv_cents net of flip costs is GREATER than zero (a tie is a rejection — law 3); otherwise the arm CLOSES that day and the record says so. No read before 30; no re-cut of the 30. The read is mine, on the laptop's ledger, by a block.

- **What this section is.** The policy text of the arm (283 item 4: "the desk_policy text gains §(the arm) quoting items 2–3 verbatim"). It ships first, as its own small PR, by the review stop rule's item (5).
- **What follows it.** The ledger's attribution of early fills (`early`, `early_price`, `early_clv_cents`; "arm flip" paired with its exit and `flip_cost_cents`; "arm breach"), the receipt script's arm table and the bulletins' word "early" follow in their own PR (283 item 4).
- **What does not change.** The Desk's engine: the arm changes WHEN a PLAY may be filled, not WHAT is a PLAY (item 2(e)). `POLICY_VERSION` stays v1.2. No roadmap date, no model lane, no bar moves.
- **No figure is written here** (items 2(f) and 4): no dollar figure, no contract count, no interest rate.

## A non-positive exec edge is a PASS (ARCHITECT 2026-11-09 10:05 ET, addendum 305)

#87 v1.1 item 3 (ARCHITECT-RULE 2026-10-06), as AMENDED BY ADDITION by addendum 305 item 1 (2026-11-09), verbatim: "(3) exec edge = model_p − cost; a PLAY gets full tier units only at exec edge >= 4pp, else HALF units; an exec edge <= 0 is a PASS (pass_kind `exec_non_positive`; the reason names the all-in cost and the model's price): the Desk never buys above its own price."

- **Untouched:** "The 4pp line, the fee formula, the ask-taking default and the venue rule are untouched." A tightening: fewer calls, never more. Effective from the next slate after its merge, as v1.1 was.
- **Every path:** "The same rule on every path that emits a call or a would-be call: the slate and closing pages, the would-be record (#446, the NFL market-only rows), the arm's settlement reading (a PASS at the close under 283 → exit pre-kickoff, as written). Value shadows are unstaked and keep their own exec block as a record; they are not calls."
- **The code.** `desk_policy.EXEC_NON_POSITIVE` (on), in v1.1 (3)'s branch: a PLAY (not quarantined) whose exec edge at the order it would place is <= 0, exactly 0 included, is PASS, units 0, class pass, `pass_kind` `exec_non_positive`, its reason naming the figure that failed, its all-in cost and the model's price (addendum 309 item 1, below), first (the informational strong-tier and kalshi-status notes may follow, as on any PASS), no order; `desk.exec` stays as the record. 0 < exec < 4 stays half units unless the order placed prices ≤ 0 (addendum 309 item 1); no executable quote stays half units. Every page reads it from `desk.call`; under NFL market-only the held chain call (`market_only_hold.would_call`) is the PASS, so there is no would-be PLAY. `desk_meta.exec_non_positive_rule`; the frozen golden runs with the #87 addendum off and is unchanged.
- **Two figures (ARCHITECT 2026-11-09 12:50 ET, addendum 309 item 1, RULED), verbatim:** "the exec_non_positive check reads TWO figures and PASSES on either: (i) the gate's exec edge as #87 (h) prices it (the order the PLAY would place at tier size), exactly as 890c4271 has it; (ii) the exec edge re-priced at the units the order will actually carry after EVERY sizing rule has run (the 4pp halving, INTL half, postseason), computed with the same fee formula. Either ≤ 0 → PASS exec_non_positive, the reason naming the figure that failed (its all-in cost and the model's price; both when both fail). A tightening only: a row the gate passes and the final order fails is a PASS, never the reverse (a negative gate edge never becomes a PLAY because the half order prices 0.1pp cheaper). The exec block stays the gate's figures (h, the record), with the final order's cost added beside it as its own field (`exec.final_cost`, `exec.final_edge_pp`, `exec.final_units`) so the receipt of (d) can read both from the next file on."
- **As built (309).** `_desk_call` reads (i) in v1.1 (3)'s branch and, when it is <= 0, sizes the order as v1.1 would (the 4pp halving) without writing the PASS yet; after every sizing rule (the postseason half before the gate, the 4pp halving in it, the INTL half and the kalshi-only multiplier after it) it reads (ii) at the order's own units with `desk_cost_for` (ask + taker fee at that order's own fill) and writes the PASS when either is <= 0 (raw values, exactly 0 included). The reason: only (i) fails, "exec edge <x>pp at the gate's order (<u>u): ask + taker fee <cost> at or above the model's <p> → PASS (...)"; only (ii), "exec edge <x>pp at the gate's order but <y>pp at the order placed (<u>u): ask + taker fee <cost> at or above the model's <p> → PASS (...)"; both, both orders with their units and costs. Edges print signed to two decimals, prices to four. `desk.exec` keeps the gate's figures and gains `final_cost`, `final_edge_pp`, `final_units` on every row that reached the check (a PLAY, the PASS it causes, an NFL market-only row's held chain call); fields are added only. The receipt script reads the stored gate edge and says so in one header line.

## Not changed

- W-L and units stay the record.
- Nothing changes in RESULTS.md, the cohort lines, results-tally or exec_cohorts.
- No reader of `SP_UNIT_USD` remains in code.
  - A file exported before the switch carries its basis in its order lines' `unit` label, and desk-rescore reads it there.
  - The rescore receipt (docs/receipts) names a dollar unit, never its figure.
- The Cockpit is a separate lane, republished on the operator's word (a named follow-up on #732):
  - Its `POLICY_VERSION` still says v1.1, so from the switch every v1.2 file draws its source note "⚠ file policy v1.2 ≠ Cockpit v1.1" on the Desk summary line, and the ledger text and summary stamp policy v1.1. **That warning is expected until the Cockpit's constant moves to v1.2**. Until then it is not a real mismatch.
  - Its `fillUnitBasis` / exposure read ONE unit basis from the loaded files and convert EVERY fill in the ledger by it. Under v1.2 the unit moves daily, so past days' fills convert at the loaded file's day unit, and the cap-equivalent flags shift with the pool; files of two ET days loaded together read as a conflict (contracts only). The new `unit unread` label matches neither form and falls back to contracts only. Its comments still say "SP_UNIT_USD set / unset". The fix (restrict the conversion to fills of the file's own ET day, `desk_meta.unit.et_date`, or label the units "at the loaded file's day unit") is in that lane.

## When it takes effect

- **On the laptop**, at merge (`main`). The laptop's morning block runs `desk-unit`.
- **On the host**, on the next tag (v1.6.2) after a compare morning. Until then the host's pages keep the fixed unit (the host deploys tags, never `main`).
- **The switch date** is the first host page on v1.6.2. The first day's read on the host is the architect's block.
- **The names have landed** (addenda 186 and 187): `POOL_FIELDS` is filled in this PR, so the merge and tag hold of addendum 182 item 1 is met by this push. A machine with no Kalshi key reads every day unread ("no Kalshi API key configured"), so no page there carries an order line; nothing keeps the fixed unit on a machine running this code.
