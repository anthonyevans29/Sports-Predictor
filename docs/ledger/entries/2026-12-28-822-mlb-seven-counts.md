**2026-12-28 — #97: the seven counts on the two machines' MLB rows of 2026, one read-only script with its tests (ARCHITECT 2026-12-28 08:13 ET, addendum 822 item 2, amending 753 item 5(c)). No real database was read. DEV 4 (Lane D), #1394.**
- **The order, addendum 822 item 2, verbatim in part:**
  > (a) DEV 4 — ship it as a read-only script with its tests, one small PR, a reviewable head by Wed 2026-12-30
  >     17:00 ET.
  > (b) Its two files are named by argument, the laptop's own backup and the host's pulled copy. Each is opened
  >     read-only and immutable (198 item 6(ii)) and refused under data/. It reaches no network and writes
  >     nothing.
  > (c) It prints what the comment says each count prints, in the comment's order, and nothing more.
  > (d) Its tests build the two files in the test's own temporary folder by the repository's schema and plant
  >     each difference the comment names. Count 7 gains planted predictions, since the comment says the
  >     scratch files held none.
  > (e) The PR sets the scripts' count line (796 item 1(e)). It is read-only code under the review stop rule.
- **scripts/mlb_two_machine_counts.py**, `--laptop COPY --host COPY`: the definition is DEV 4's comment on #97, 7953296699, followed word by word. Ids, statuses, scores, start times, the 1,000 rows a 2027 price starts from, the host's club keys, the ungraded predictions. Counts and ids alone.
- **Written afresh:** the scratch code the comment speaks of went with its container's scratch files. The script is built from the comment's words, and its tests are new.
- **The fence:** each file passes the shared copy fence and is refused under any directory named data or beside a sidecar. One file given twice, or two names for the same bytes, is refused, since it would print no difference at all. Each file's sha256 is checked again after the read.
- **Tests:** every difference the comment names is planted, and a pair with no difference must print its lines and no other. Count 5's statement is compared as SQL with the live path's own, read from training.py; count 7's rows are compared with the ones evaluate_finished's own statement takes.
- **One reading to know when the console is read:** the comment says that a row the join does not take "enters no other count", and gives counts 3(b), 3(c), 4(b), 5, 6 and 7 to one file alone. The script holds the first to the counts over joined rows and reads a file's own rows whole for the others. A FINISHED row that the host alone holds can therefore stand under 1(a) and, if it shares a gamePk, under 3(b).
- **What did not change:** no model, bar, export, Desk call, stored row or timer. The block that runs it is the architect's (822 item 2(f)). Refs #97, #1092.
