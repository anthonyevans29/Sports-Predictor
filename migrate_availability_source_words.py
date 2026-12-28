"""
Migration (2026-12-23, ARCHITECT addendum 762 item 3(d) and (f); #1052; lane availability-record): the soccer injuries
feed's source word, `api_football_injuries`, enters the availability record's stored vocabulary. The change is one
trigger, trg_availability_observations_insert_guard (src/db/schema.py, AVAILABILITY_SOURCES).

It does no more than run migrate_availability_record.py, whose named step SOURCE-VOCABULARY-GUARD replaces that trigger
in one transaction, with its SQL before and after and every other trigger compared. It is a file of its own because a
change to the stored schema ships with a NEW migration file (addendum 354 item 2(a), #950): the deploy lists, orders and
prints new files alone. Run twice, the step keeps the guard and says so.

RUN ORDER: 762 item 3(f), verbatim: "It runs by my OPERATOR ONLY block on each machine, after the .backup, after the tag
that carries it. No session runs it on a real store." On the host, sp_deploy prints the exact `--run-migrations` command
(backup + this, under one lock).

Usage:
    python migrate_availability_source_words.py
"""
from __future__ import annotations

import sys

from migrate_availability_record import main

if __name__ == "__main__":
    sys.exit(main())
