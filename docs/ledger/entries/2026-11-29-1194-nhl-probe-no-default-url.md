**2026-11-29 — The NHL API probe's M1 has no default URL (593 item 5; DEV 4, Lane D; Closes #1194; #1195).**
- **Ruling (593 item 5, in part):** "(a) STANDING FROM NOW: nobody runs that script's M1 without an explicit URL, and by 517 item 2(b) a request to that source is my block's alone. ... (b) THE MEND, one small PR, read-only tooling ...: the default list goes; without the flag M1 makes no request and prints that it did not run; a test pins both."
- **What landed:** the list removed; M1 asks only what --moneypuck-url names, and nothing without it, its need NOT RUN; tests pin it.
- **593 item 5(c):** the record holds no run of the script from 2026-11-24 on (count 0); its runs on record are 09-26 and 09-30 (#124).
