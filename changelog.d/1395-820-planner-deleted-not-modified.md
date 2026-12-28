## 2026-12-28 (#1395: 820-planner-deleted-not-modified — the deploy names a deleted migration on its deletion line alone (ARCHITECT 2026-12-28, addendum 820 item 3(c)))
- `deploy/hosting/sp_deploy.py`: the migration planner's MODIFIED list leaves out the migrations the range deleted. A deleted migration is named on the deletion line alone; before, the deploy named it there and again as MODIFIED. The receipt's `modified_migrations` follows.
- The lineage rule is not touched: a deletion anywhere in the range still sets lineage unknown and makes every new migration undetermined. A migration deleted and re-added in the range is still MODIFIED.
- No migrate file is added (820 item 3(b)). Deploy script and tests only; no model, export, Desk call or stored row changes. Refs #1392.
