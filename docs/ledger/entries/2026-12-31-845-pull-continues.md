**2026-12-31 — #1053: the backup pull goes on from where a broken copy stopped, and learns a second way in (ARCHITECT 2026-12-31 09:53 ET, addendum 845 items 1, 2 and 5). DEV 4 (Lane D), #1433.**
- **The order, verbatim (845 item 2(b) and (c)):**

  > (b) Q2, THE RECEIPT: YES. 826 item 3(e) said the receipts stay as 552 item 3 has them. They do, and what
  >     you name is added: the way, the tries, the seconds and bytes fetched, what the new door said when it
  >     failed, and the stage word. Without the door's own words a broken door would hide behind a fallback
  >     that works. Its words are kept in the form the present way's are (552 item 3(f); 554 item 2(c)). My
  >     morning block's read follows.
  > (c) Q3, PR A FIRST: YES, AND IT MERGES AFTER v1.6.17 IS DEPLOYED, NOT BEFORE. It changes the present way's
  >     transport for every night from the laptop's first pull of main, and Saturday's sitting needs the pull
  >     as it is: the Championship's one read stands on that copy. A head within a day, as you offer; I read it
  >     by Wed 2027-01-06. Three conditions on it. (i) Where the new transport fails on the present way for a
  >     reason that is not the line, the run falls back once to the present call, so that no night and no
  >     sitting is worse than today's. (ii) A run holds to the daily its first list chose. (iii) At the first
  >     sitting after it merges my block cuts one transfer once, the transfer's own process and not the run,
  >     and prints the continuation.
- **What the job does now.** It fetches the copy with sftp, and goes on from the byte where a broken copy stopped. The
  sum judges at the end: a continued copy with a wrong sum is thrown away and fetched once from nothing.
- **Two ways in.** The host's new door is asked first, and only if the switch file is on the laptop. There is none until
  the architect's block writes it, so until then every night goes by the present way. When the door fails, the present
  way ends what the door began. A full disk, a wrong sum on a copy fetched whole and a bad integrity read end the run.
- **Tries.** The door gets four, with waits of 1, 5 and 15 minutes. A refused key or a changed host key is not tried
  again. The present way gets one, and more only when its line breaks during the copy. The night ends two hours after
  its start, by the wall clock.
- **Condition (i).** Where sftp fails on the present way for a reason that is not the line, the run makes the scp call it
  made until now, once. So it does where sftp brings nothing from a host that answers.
- **Condition (ii).** The name is chosen once, by the first list, for both ways and every try.
- **Condition (iii).** The transfer's own process is named `sftp`. A plain kill of it is enough: the run prints that the
  line broke, waits a minute and prints from which byte it goes on.
- **The receipt adds** the way, the tries, the seconds and bytes fetched, the byte each continued transfer began at, and
  what the door or sftp said when it failed. The masking learned the door's user, the key's folder, the home folder, web
  addresses, key fingerprints, ports and other names of the host.
- **A lock.** A second run on the same folder touches nothing, writes a receipt whose stage is `lock` and leaves with 1.
- **Four readers went through it before it was opened,** each with the real programs or a stand-in host. They found among
  others that `sftp -q` keeps ssh's own words back, that a plain kill of sftp ends with exit 1 and not by signal, and
  that a closed window left the transfer running. All they found is cured, but for one thing that was there before.
- **Left as it was, and said here.** A copy whose `.sha256` was never put beside it is receipted "already present" each
  night and never counts as a verified copy. It takes a run killed between two renames.
- **It merges after v1.6.17 is deployed, not before (845 item 2(c)).** No host file, unit, timer, key, model, export or
  Desk change.
