"""THE PRIVATE STORE (lane inferred-layer, PR 1; ARCHITECT 2026-12-03, addendum 634 item 5; docs/specs/inferred-layer.md
section 1). Host only: one SQLite file per source under SP_PRIVATE_DIR, never sports.db, never carried off the host.
schema.py holds its own MetaData (Core Table objects, no __tablename__), its vocabularies and its trigger set; nothing
here imports src.db.database or config, so no app engine (and its data/ mkdir hook) is ever opened by the store."""
