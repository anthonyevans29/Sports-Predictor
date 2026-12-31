## 2026-12-31 (#1441: the Cockpit's eight stale browser scripts run again — scripts only (ARCHITECT 2026-12-31, addendum 857 item 4(b)))
- **All 30 of the Cockpit's browser scripts pass on main's page.** Before, 22 did. No line of the page changes, and no check in a script is changed, added or removed.
- **Seven had been stale since #1409:** they wrote a ledger into the browser under an open page. Since then an open page keeps its own copy and merges such a text into it. The scripts now open the page on the ledger they write, or save it by the page's own save: `cockpit_exec_verify.py`, `cockpit_exposure_verify.py`, `cockpit_ledger_verify.py`, `cockpit_maker_taker_verify.py`, `cockpit_no_side_verify.py`, `cockpit_redated_verify.py` and `ledger_fills_parity_verify.py`.
- **One since #909:** `cockpit_mirror_verify.py` typed into the token box, which #909 folded away. It now unfolds it first.
- CI does not run these scripts (#1440). Refs #1440, #1399.
