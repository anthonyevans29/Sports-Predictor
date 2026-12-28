## 2026-12-22 (#1343: inferred-layer PR 3 — the score, the gate, the register and the summary (ARCHITECT 2026-12-03, addendum 634 items 4 and 5))
- **Nothing runs from this merge.** The register names no lineage, no claim exists, and neither command is on a timer, a unit or a chain. No prediction, export or Desk output changes, and no bar moves.
- **docs/inferred/register.json**, new: the gate for `nhl_starting_goalie` as addendum 634 item 4 wrote it, and an empty list of lineages. The code holds no default for any of its numbers.
- **`cli.py inferred-score --element E --sports-copy PATH --private-backup-dir DIR`**, by hand on the host: it reads .backup copies alone, works out who started each game (src/availability/inferred_nhl_truth.py), and writes one report for each lineage in the domain's private folder, by ids and never over another.
- **`cli.py inferred-gate --element E --lineage KEY`**: the verdicts (PASS, FAIL, NOT YET, NOT REACHED) again, from the latest report alone. A sample is read once: every later report carries it.
- **exports/inferred/<element>.md**, the summary: labelled "inferred, shadow, not a fact"; counts and shares, with no goalie's name and no id.
- **deploy/hosting/exports_mirror.py** carries `inferred/`, .md files only, by the bulletins' own rules (637 item 1(a)).
- **`private-destroy`'s wording**: what is left of a destroyed domain now includes its line in the summary.
- **docs:** inferred-layer.md sections 1, 3.2, 4, 7 and 8, exports-mirror.md, seven rows of CLI.md, and docs/README.md.
- Refs #992, #1112, #1114.
