## 2026-12-31 (#1415: counts-test-marker — main's CI was red by chance on a test of the seven counts; tests only)
- **tests/test_mlb_two_machine_counts.py:** the test that asks for no printed score took four digits of a file's sha256 for the planted score 7777. It now takes the two fingerprints out of the text, each required to stand there once, before it looks.
- **tests/test_nhl_cohort_count.py:** the same fix, in the test that asks for no goalie's id.
- No script is touched, and none printed what it must not. No model, bar, export, Desk call, stored row or timer changes. Refs #97.
