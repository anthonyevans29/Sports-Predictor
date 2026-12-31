## 2026-12-28 (#1394: 822-mlb-seven-counts — the seven counts on the two machines' MLB rows of 2026, one read-only script (ARCHITECT 2026-12-28, addendum 822 item 2))
- **scripts/mlb_two_machine_counts.py**, `--laptop COPY --host COPY`: ids, statuses, scores, start times, the 1,000 rows a 2027 price starts from, the host's club keys and the ungraded predictions, as DEV 4's comment on #97, 7953296699, defines them. Counts and ids alone: no score, price, probability or name.
- Each file is read mode=ro and immutable, and refused under a directory named data, beside a sidecar, or given twice. No network; nothing written.
- **tests/test_mlb_two_machine_counts.py:** every difference the comment names is planted; a pair with no difference must print its lines and no other.
- **scripts/README.md:** the script's line, and the count line (122 indexed, TOOL 74).
- No model, bar, export, Desk call, stored row or timer changes. The block that runs it is the architect's. Refs #97.
