## 2027-01-01 (#1453: new-year-clock-tests — CI went red everywhere at the new year: two tests read the run's own clock as a planted value; tests only)
- **tests/test_nhl_source_probe.py:** the test that asks for no bare answer's value plants the year 2027, and the probe's header prints the run's own clock. All through 2027 the clock holds "2027". The test now takes that clock out of the text, required to stand there once, before it looks.
- **tests/test_second_wave_read.py:** the same cure, in the test that plants a plan's end date of 2027-01-01. That one failed on that day alone.
- No script is touched, and none printed what it must not. No model, bar, export, Desk call, stored row or timer changes. Refs #97, #1092.
