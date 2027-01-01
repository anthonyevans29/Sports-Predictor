**2026-12-31 — #1430: the NHL observer asks its provider with no lock held, and so does the nflverse command, though not yet inside its chain (ARCHITECT 2026-12-31 10:20 ET, addendum 849 item 5(a)). DEV 4 (Lane D), #1436.**
- **The order, verbatim:**

  > (a) YOUR QUESTION UNDER 5: YES. "A job that prices nothing never makes a closing wait on the provider" (842
  >     item 4) is a rule for every such job, and the two you name hold the chains' lock across a fetch, by my
  >     own read of their lock lines. DEV 4 — ONE SMALL PR for both, in the shape #1407 takes: the provider is
  >     asked with no lock held, the lock is taken for each write alone, and #1407's three tests come in each
  >     job's own form. The docstring that calls the old way the cup-observe pattern is corrected in it. A head
  >     by Fri 2027-01-15 12:00 ET. DEV 1: one Issue for it, a finding.
- **`availability-nhl-observe`.** Each due poll is asked with no lock held. After each answer the tick writes what it has
  in hand, each row under the lock taken for it alone. While another run holds the lock it asks on, and it waits only
  when all are asked. Then it asks what fell due meanwhile. A row keeps its answer's time.
- **What that changes beside the lock.** A poll that is due when a tick starts is now asked on time, also while a chain
  runs. Before, the tick waited for the chain first and wrote the poll as `missed` once its five minutes were gone.
- **`availability-nflverse`.** The file is asked for, kept and parsed with no lock taken by the command. The lock is taken
  for the write, and what is stored is read again under it.
- **What the lock guarded, and what guards it now.** Two overlapping observer ticks could never ask one poll twice; now
  they can, and it is stored once, because the store is read once more under the lock. Two reads of the release file at
  once each store an observation, and the rows once. A read that another run overtook stores no row, so that no row
  stands behind one stamped later; the next read brings what it holds.
- **Two readers went through it before it was opened.** They found the two cases above that my own tests did not have:
  the poll that falls due while a tick waits, and the overtaken read.
- **What this does not reach, and is asked on the PR.** On the host the nflverse read is the one step of the chain
  `availability-daily`, and `sp_run.py` holds the lock around every step of a chain. So at 08:45 UTC the lock is still
  held across that fetch. The cure is in `sp_run.py` and `chains.py`, which are not this lane's files. #1430 stays open
  for it.
- **Read whole by the architect the same day, no P1, one fix round (addendum 860 item 1), verbatim in part:**

  > (a) THE TICK's LOOP ENDS BY A COUNT. [...] A bound on the rounds of one tick, and a test that fails when the bound
  >     is passed. Asking a provider without end is the one failure this job must not have, however unlikely the store
  >     makes it.
  > (b) A LOCK THAT NEVER COMES FREE ends the read by hand in a traceback, with no failed observation. It ends in one
  >     line as a refusal, and the line says what was kept.
  > (c) Q2, THE OBSERVE UNIT's COMMENT (857 item 3(c)): here. [...]
  > (d) THE SPEC SAYS THAT THE FIVE MINUTES STILL APPLY to a poll that falls due while a tick waits for the lock [...]
  > (e) THE READ's HELP says what a run by hand beside another run costs, as the observer's help now does.
- **Built so.** (a) At most ten rounds in one tick (`MAX_ROUNDS`); one is usual, two where the lock was held. A tick
  that still has a poll due after them says so, leaves it to the next tick and exits 1, which pages through the unit.
  (b) Exit 2, one line that names the kept file, or says that none was kept, and why a read had failed. (c) The comment
  of `sp-availability-observe.service` says what the tick does now; the installed copy takes it when the installer next
  runs, by the architect's block. (d) and (e) in the spec and in the command's help.
- **Standing, 860 item 1(g):** nobody runs `availability-nhl-observe` by hand without its dry run on a machine where its
  timer is enabled.
- No model, bar, export, Desk call, stored row, timer or unit setting changes.
