**2026-12-21 — The Desk's MLB market-only rule, its own small gate-class PR (ARCHITECT 2026-12-21 09:52 ET, addendum 744 item 2): no MLB row is a Desk call, in 214's form as #778 built it for the NFL, typed, on from its merge. POLICY_VERSION stays v1.2. K1 and K3 not changed. DEV 2 (Lane B).**
- **The rule (addendum 744 item 2), verbatim in part:**

  > (a) THE RULE. NO MLB ROW IS A DESK CALL: no model-edge call, no venue call, no Kalshi-only call, no units,
  >     no position. It stands until a successor is certified and has met its confirmation, and it is lifted by
  >     my ruling and by nothing else. v2 cannot lift it: it is no candidate and has no confirmation window
  >     (item 5).
  > (b) THE FORM IS 214's, as #778 built it for the NFL. The chain runs for an MLB row as it does today; then
  >     the row is turned PASS, units 0, pass kind market_only. The chain's own call, units, class, pass kind
  >     and reasons ride in market_only_hold, for the record only. The value shadow and the exec block follow
  >     the chain's own kind. It is not passAll. It is TYPED, as 483 item 5(c) ruled for the NFL's: the rule
  >     and its words change only with the ruling that lifts them, never by a registry read.
  > [...]
  > (e) K1 AND K3 ARE NOT CHANGED HERE.

- **As built:**
  - Its own switch and words beside the NFL's in src/walters/desk_policy.py (`MLB_MARKET_ONLY_RULE`, `_SPORTS`, `_KIND` = "market_only", `_REASON`, `_TAG`, `_VENUE_REASON`), never "MLB" in the NFL's tuple.
  - `mlb_market_only` after K1 and the NFL turn in `desk_call`; `market_only_hold` rule "addendum 744 (MLB market-only)", certification typed "uncertified"; the venue engine's MLB branch; `desk_meta.mlb_market_only_rule`; off in `base_v11()`, on in `addendum_off()`; `mlb_market_only_rule_off()`.
  - On a market-only MLB row: K1's Kalshi-only PASS is held (`would_pass_kind` kalshi_only_suspended, `kalshi_only_hold` beside it, no exec block or value shadow); the >8pp quarantine shadow keeps its size, tag, exec block and value shadow; the postseason half and the exec gate size the held units; started and kickoff-clock rows are held under their own kinds; the stale-price rule (off) never turns a PASS.
  - desk-rescore: verdict "mlb market-only"; a Kalshi-only row still counts as suspended (`chain_pass_kind`) and a row the >8pp quarantine shadows still counts as quarantined (`chain_quarantined`).
  - The Cockpit's MLB policy line and the summary's per-sport market-only count; the K1 paragraph (K1 unchanged, 744 item 2(e)) and the Ask prompt's MLB quarantine text are not touched.
  - The frozen golden runs with the rule off and is unchanged; with the rule on only its MLB rows move (tests/test_mlb_market_only_744.py).
- **The Cockpit's search line (ARCHITECT 2026-12-24 11:11 ET, addendum 776 item 3), verbatim in part:** "One line more, for #1332 when it takes main, since it changes tools/cockpit.html anyway: right after the page's title, a meta tag named claude:search whose content says in two to four plain sentences, under 600 characters, what the page is, what a person does in it and how it looks; no person, no place and no figure in it. The page's host asks for it on every page it serves, and the tag belongs in the repository's file so that the live page stays the file of main." As built: one line after `<title>Cockpit</title>` in tools/cockpit.html, three sentences, 556 characters, no digit; nothing else of the page moves.
- **Before its merge (ARCHITECT 2026-12-24 19:13 ET, addendum 797 items 2(d) and 4(a)), 2(d) verbatim:** "ONE SENTENCE MORE, in the Desk's spec, with the push of item 4: that the NFL's rescore differs, a held NFL quarantine shadow not being counted on that line, and stays so." As built: main taken in at 00ad0665, with no conflict, and the sentence follows the spec's rescore line: a held NFL quarantine shadow reads `nfl market-only` and is not counted on the quarantined line, as #778 built it; only an MLB row the quarantine shadowed is counted there, by its `chain_quarantined` (cli.py's desk-rescore count; desk_policy's rescore row). No code moves with it.
- No stored file is rewritten. No bar, date or held timer moves. Refs #97.
