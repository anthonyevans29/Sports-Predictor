**2026-12-31 — #97: main's CI went red on a test of the seven counts, by chance; that test and one more of the same kind are fixed and no script is touched. Test only. DEV 4 (Lane D), #1415.**
- **What failed:** on main at fc10e510 the 3.10 job stopped at `test_no_name_no_score_no_price_and_no_probability_is_printed` in tests/test_mlb_two_machine_counts.py (1 failed, 11,602 passed). The 3.11 job of the same push passed.
- **Why:** the test plants the score 7777 and asks that "7777" stands nowhere in the printed text. The script prints the sha256 of each file, as it should. Those are 128 digits that differ at each run, and this time one of them held "7777". By count that is one run of the suite in about 540.
- **The script printed no score.** The failing output, read whole in the job's log, holds "7777" in the fingerprint alone.
- **The fix:** the test takes the two fingerprints out of the text, each required to stand there once, and then looks for the planted words as before.
- **One more test had it:** `test_nothing_of_a_row_is_printed` in tests/test_nhl_cohort_count.py asks that "8010" is absent from a text that holds one fingerprint, one run in about 1,070. It gets the same fix.
- **Tried both ways, on each of the two:** on a file made so that its sha256 holds the four digits, the test as it was fails and the new one passes. With the planted figure added to the text, the new one still fails.
- **Looked for elsewhere:** the other tests that a search finds asking for a run of digits to be absent. None of them reads a text that holds a file's fingerprint.
- **What did not change:** no script, model, bar, export, Desk call, stored row or timer. Refs #97, #1092.
