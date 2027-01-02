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
  made until now, once. So it does where sftp brings nothing from a host that answers, and at the last try, where every
  try ended like a broken line (addendum 857 item 2(a), below).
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
- **Read by the architect at 223c140c, no P1; one fix round, verbatim (ARCHITECT 2026-12-31 11:52 ET, addendum 857 item
  2(a) to (c)):**

  > (a) THE PRESENT CALL AT THE LAST TRY. 845 item 2(c)(i) is AMENDED so far; you built its letter. A night
  >     whose transfer ends like a broken line four times never makes the present call, and your own test holds
  >     that. The program cannot tell a line from a transport that dies like one, and (i) is there "so that no
  >     night and no sitting is worse than today's". At the last try, where scp has not had its call, the run
  >     makes it, once, inside what is left of the night. The test changes with it.
  > (b) A NIGHT THAT scp SAVED SAYS SO IN THE RUN's LAST LINE, for 845 item 2(b)'s own reason: a transport that
  >     fails every night must not hide behind a fallback that works. Today the receipt and one progress line
  >     hold it, and the last line reads as a good night by the present way.
  > (c) THE COPY WITHOUT ITS SUM's FILE, older than this PR and named in your body ("It is one line to cure, if
  >     you want it"): yes. Where a run finds the copy present and right, it writes the sum's file if it is
  >     missing. One test.
- **Built so.** The last try is the fourth, or the one after which the night has no time for the next. The last line says
  "sftp failed at copy (…), scp saved the night" only where scp brought the whole copy; else it says that scp broke too,
  that its copy was not placed, or that it was not called. The receipt's new field `scp` holds the same. A right copy
  without its `.sha256` gets it on the next run and then counts as verified.
- **Two readers went through the round before the push.** They found that the first draft's last line credited scp also on
  a night that sftp had ended.
- **Two ends without scp stay, as they were at 223c140c:** a login that does not answer the run's own question, since scp
  uses the same login; and two continued copies with a wrong sum in one night.
- **It merges after v1.6.17 is deployed, not before (845 item 2(c)).** No host file, unit, timer, key, model, export or
  Desk change.
