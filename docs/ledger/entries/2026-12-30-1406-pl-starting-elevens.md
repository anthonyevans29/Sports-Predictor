**2026-12-30 — #1406: the Premier League's starting elevens are kept at T-15, T-5 and T+10 in the live line-up store the four cups have used since October (ARCHITECT 2026-12-30 18:15 ET, addendum 836 item 1, by the operator's decision of 18:10 ET). No migration and no unit change: the host's tick takes the league with the tag. Nothing prices from it. DEV 3 (Lane C), #1407.**
- **The order, addendum 836 item 1, verbatim:**

  > 1. THE PREMIER LEAGUE's STARTING ELEVENS ARE KEPT FROM NOW ON, by the operator's decision of 18:10 ET today,
  >    in his words: "then at least we have a clear record of a starting 11".
  >    (a) WHY. No row of ours says who started a Premier League game: no chain stores a league line-up, so the
  >        pages' unavailable lists cannot be set against one. His reviewer's audit of this week's round (item 3)
  >        makes that count again from outside. Tuesday's run found the provider's eleven at T-15 on 3 of 3 (832
  >        item 1).
  >    (b) THE BUILD, DEV 3. The live T-15 observation the four cups have had since October (158 item 3(a); 169
  >        item 4(i)) takes the Premier League as well. The same store: its table carries the competition's code
  >        and its key is the game, the kickoff and the poll, so a league row needs no new column. The same polls
  >        (T-15, T-5 and T+10), the same statuses, the same append-only rule and the same lock.
  >    (c) NO MIGRATE FILE (820 item 3(b)). If the store cannot take a league row as it stands, stop and say so
  >        here.
  >    (d) IT REACHES THE HOST THROUGH THE TICK THAT RUNS THERE ALREADY, every five minutes: the set of
  >        competitions that tick reads by default gains the league. So no unit, no timer and no enabling block
  >        changes, and the held list is untouched. It starts with the deploy of the tag that carries it. If it
  >        cannot be done so, say so before building around it.
  >    (e) THE PLAYER's OWN ID. The adapter's parse of a line-up keeps a name, a position and a shirt number for
  >        each player and drops the provider's id for him. A count of listed players who then started (item 2(c))
  >        is safer by id than by name. Keep the id beside the name in the stored row IF that changes no value the
  >        generic line-up sync writes, shown by a test. If it cannot be done so, build without it and say why.
  >    (f) THE FENCES. Nothing prices from this store and no line-up reader sees it, as its own text says. No row
  >        of the lineups table is written: #388 stands as 23 item 3 left it, "PL lineups stay out", since adding
  >        them "changes a model input: gate-class". v22 reads nothing new. No export, page, bulletin or Desk rule
  >        reads the store. The operator's line of 12-20, that no live model change is authorised, is kept whole.
  >        No name and nothing of a line-up goes on an Issue, a PR or here: counts only (832 item 1(e)).
  >    (g) THE PR BODY SAYS: every reader of the table on main, and that none takes a league row for a cup's (I
  >        find no reader of its rows outside its own module and its tests); the provider calls a matchday adds,
  >        three a game, beside the plan's daily limit; and, from the code, what the tick's hold of the chains'
  >        lock at T-15 and T-5 can do to a closing's later attempt on a day of several kickoffs at once, since a
  >        closing waits for that lock until T-5. The command may keep its name.
  >    (h) DATES. A reviewable head by Mon 2027-01-04 12:00 ET; my read by Wed 2027-01-06. It prices nothing, so
  >        it is not money-path code for the review rule. It rides the next tag, which I date when this is merged.
  >        DEV 3 opens its Issue at the next read, with this item quoted, and links #106.
  >    (i) 819 ITEM 2(d) IS AMENDED IN ONE PLACE. It asked for words alone on the store; the store is now built.
  >        The paragraph in the #656 proposal is still owed by 2027-01-29, and says the rest: the source, the
  >        horizon, and whether the successor carries an availability term.

- **What was built:** `cup_lineups_live.COMPETITIONS` is the module's own set now, the four cups and `PL`; `lineups_history.COMPETITIONS`, which the history ingest writes the `lineups` table by, stays the four. The command's choice, its help, docs/CLI.md, docs/specs/hosting-h1.md and the table's docstring say so.
- **The player's own id (1(e)):** kept, as text, null where the provider's slot carries none (null, empty or 0). Shown on the kept answers: the parser changes no other value, and the generic sync writes the same rows with and without it on both of its ways, the confirmed answer and the projected eleven. The elevens are still compared by name, so a kickoff whose first row was stored before the ids shows no false correction.
- **What 1(g) asked:** the readers of the table, the provider's calls (three a game, 30 for a ten-game round, beside 7,500 a day) and what the tick's hold of the lock can do to a closing's attempt are in #1407's body, from the code. At its first head the tick held the lock across all its calls, and the body stated that as a cost to a closing's attempt; the fix round below takes it away.
- **Found on the way:** the stored soccer injury lists hold no player id, so the count of 836 item 2(c) goes by name today; nothing is built for it. `dedupe-matches --apply` stops with an error, not a refusal, when both rows of a pair hold the same poll: older than this, the same for the cups, #1408.
- **The fix round, addendum 842 item 4 (ARCHITECT 2026-12-31 09:26 ET), verbatim in its first two points:**

  > 4. #1407 AT a0b2bb3f (DEV 3): READ WHOLE, NO P1. 836 item 1 is met point by point: no migrate file; no row of
  >    the lineups table; the closing's code untouched; the host's existing tick alone; the player's id kept with
  >    a test that binds. ONE FIX ROUND BEFORE IT MERGES, and it is about the closing.
  >    (a) WHAT THE READ FOUND. A tick with a poll due holds the chains' DB lock across all its calls to the
  >        provider. Kickoffs 45 minutes apart, the midweek pattern, put one group's T+10 polls and the next
  >        group's closing on the same second. At the default pace the closing's first attempt then starts about
  >        half a minute late; where the provider answers with a refusal to wait on, minutes late. A lost closing
  >        is not reached.
  >    (b) RULED: A JOB THAT PRICES NOTHING NEVER MAKES A CLOSING WAIT ON THE PROVIDER. DEV 3: the tick asks the
  >        provider outside the DB lock and takes the lock for each write alone. The stored observed time stays
  >        the answer's. Tests: the lock is free while the adapter is asked; a held lock delays the write and not
  >        the stamp; two ticks cannot store one poll twice. The cups' polls get the same. One push, a head by Fri
  >        2027-01-01 12:00 ET so that it can ride v1.6.17. I read the push within hours of it. If it misses
  >        Friday's stop it rides the next tag, and nothing of the release waits for it.

- **What the fix round built:** a tick reads its due polls and asks each with no lock held. Each row is written under the chains' DB lock, taken for that row alone: after its answer where the lock is free; where another run holds it, the tick asks its other polls first, then waits and writes. So a held lock delays no poll, and a run stopped midway loses only what it asked while the lock was held. The observed time is our clock at the answer, however long the write waits. Two overlapping runs can ask one poll twice and never store it twice. The first-complete and correction marks are set under the lock, from what is stored then. A game whose stored match row went while the provider was asked gets no row and is counted: a dedupe takes no DB lock, before this change or after it. The cups and the league share the code.
- **What did not change:** no model, bar, export, page, bulletin, Desk rule, unit or timer; no row of the `lineups` table; v22 reads nothing new (#388 stands). No provider was called and no stored game was read. Refs #1406, #106.
