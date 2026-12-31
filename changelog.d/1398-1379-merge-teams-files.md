## 2026-12-28 (#1398: 1379-merge-teams-files — merge-teams opens its dry run read-only, reads a copy, and never creates a database (ARCHITECT 2026-12-25, addendum 808 item 2(a)))
- `merge-teams`: the dry run opens the live DB read-only. `--db COPY` dry-runs a `.backup` copy (`mode=ro` with `immutable=1`), and is refused with `--apply`.
- A database file that is absent is refused, exit 2, before anything is opened, and is never created. Before, the dry run created it with 0 bytes, and `--apply` created it through its backup check.
- The dry run refuses a file it cannot read in one line, exit 2, where it ended in a traceback.
- What `--apply` merges is unchanged. No model, export or Desk call changes.
