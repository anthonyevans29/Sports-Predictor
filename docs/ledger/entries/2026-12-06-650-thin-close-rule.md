**2026-12-06 — The thin-close rule, built and shipped OFF (ARCHITECT 2026-12-04 09:36 ET, addendum 650 item 1; #1186; PR #1261). The architect turns it on by an addendum that names the tag, after the merge and after his desk-rescore read with the switch on (item 1(g)). DEV 2 (Lane B).**
- **The ruling, in part (addendum 650 item 1), verbatim:**

  > (a) THE RULE: on a soccer row whose reference is the books, a PLAY or a LADDER becomes PASS when
  >     the close's session holds fewer than four complete books. It drops the call and holds
  >     nothing, as stale_price does, and its kind joins NO_CALL_KINDS.
  > (b) THE COUNT is the complete books of the close's own session, as the Desk already reads it;
  >     never the quoted count. FOUR.

- **What landed:**
  - The kind is `thin_close`. The reason is the ruled text, naming the count.
  - The rule is last on `desk_call`'s return and covers sport SOCCER alone. It turns only a PLAY or a LADDER on the books' reference.
  - Its switch ships off and is held off in `base_v11`. desk_meta carries `thin_close_rule`.
  - desk-rescore has its verdict and counter. A published LADDER the rule turns is re-scored and counted apart.
  - Nothing upstream of the Desk moves (item 1(e)).
- **Put to the architect in the PR body:**
  - INTL is not in scope (650 names soccer; 115 item 3a read "soccer" to include INTL for the host fence).
  - A count that is not a whole number is not read as thin.
  - How the item 1(g) read runs with the switch on.
- **Receipts:**
  - The golden holds with the switch on and off.
  - Full suite on 565d854e: 10158 passed, 24 skipped, 9 xfailed.
  - The adversarial review confirmed one P2 (the LADDER rescore gap), fixed before the PR opened.
- Refs #1186.
