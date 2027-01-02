## 2027-01-01 (#1454: the texts that still said MLB's improve or ratify runs say that they refuse)
- **cli.py** (the help of `improve`, of its `--hold-on-pass` and of `ratify-candidate`; `train`'s last line), **src/web/routes/admin.py** and **src/web/templates/predictions.html** (the improve job's description, the line shown without a production model): each told a reader to run a loop that #1325 retired; each now says that it refuses (ARCHITECT 2026-12-31 09:48 ET, addendum 844 item 1(c) Q4, #1426).
- **docs/specs/hosting-h1.md, docs/specs/hosting-h0.md, docs/specs/h2-cutover-runbook.md:** no `improve` step in mlb-morning or in the laptop's routine (15 steps, eleven commands), and no held PASS to ratify. The H0 draft keeps its text under one dated note.
- **deploy/hosting/sp_run.py, src/db/schema.py, src/walters/input_candidates.py, src/walters/training.py** (docstrings; training.py's two by addendum 870 item 6), **src/models/baseball.py** (two comments): the same correction.
- **tests/test_refuse_mlb_improve_736.py:** one test holds the new words.
- No executable token, model, bar, export, timer, unit or stored row changes.
