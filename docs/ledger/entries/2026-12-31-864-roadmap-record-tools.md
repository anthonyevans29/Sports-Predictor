**2026-12-31 — The roadmap gains lane record-tools: a register of the standing rules, an index of the addenda, a glossary (ARCHITECT 2026-12-31 13:50 ET, addendum 864 item 2). The roadmap and its test. DEV 1 (Lane A), #1446.**
- **The operator's word and the order, addendum 864 items 1 and 2, verbatim:**

  > 1. THE OPERATOR ASKED at 13:46 ET, in his words: "Should we create an addendum glossary and index? It must be
  >    getting hard to manage all these addendums". It is. This is the 864th; the rules that outlive an addendum
  >    stand in many of them, in CLAUDE.md in part, and in my own notes; and today I amended three of my own
  >    earlier items because a later one cut across them. My answer was three things, the first worth more than
  >    the other two, and his word at 13:47 ET is yes.
  >
  > 2. DEV 1 — THREE THINGS, THREE SMALL PRs, in this order, begun once v1.6.17 is deployed and its records are
  >    in. One Issue for the three, a lane; and three dated steps on the roadmap, by a roadmap PR, since a dated
  >    order needs both. They are read-only code under the stop rule.
  >    (a) THE REGISTER OF STANDING RULES, FIRST. A data file under docs/, of the roadmap's kind, with a command
  >        that prints it and writes nothing, and a check in CI. One entry for each rule that outlives its
  >        addendum: an id; the rule in the addendum's own words; the addendum, its item and its date; whom it
  >        binds; what ends it, in the addendum's own words, or that it has no end date; each amendment, with its
  >        addendum, its item and its words; and whether it is in force or ended, and by what. THE CHECK: every
  >        quoted word stands in the record of the addendum it names, spaces apart; no entry is ever removed and
  >        no rule's words change: a rule is amended or ended by a line that names an addendum, as a date moves on
  >        the roadmap only with its moved line. CLAUDE.md keeps the rules a session reads at every turn and gains
  >        one line that names the register; nothing else of it changes in that PR. A head by Mon 2027-01-11 12:00
  >        ET.
  >    (b) ITS SEED IS MINE: by Mon 2027-01-04 I post what I hold as in force, by addendum and item, with my
  >        answer to your wider read (826 item 6), whose twenty orders get their home by it. You check each line
  >        against the record, add what the record's own standing lines show that my list lacks, and bring me what
  >        you cannot place. Where a rule's words stand in no file of the repository, say so by its number: the
  >        operator holds my copy of every addendum (490 item 3).
  >    (c) THE INDEX OF ADDENDA, SECOND: GENERATED, NEVER KEPT BY HAND. One line an addendum: its number; its date
  >        and time; the title words of its header; the Issues and PRs that its second line sends it to; and where
  >        its record stands in the repository. A script writes the file from the repository's own record,
  >        BACKLOG.md and the entries not yet folded, and CI fails where the file is not what the script writes. A
  >        number whose text the record does not hold whole is listed at the file's head and never guessed. From
  >        463 on the channel can check it, by a run that reads only and is no part of CI. The script counts on
  >        the scripts' line (796 item 1(e)). A head by Fri 2027-01-15 12:00 ET.
  >    (d) THE GLOSSARY, THIRD: the project's own words in plain words, for a reader of the public repository who
  >        has read nothing else. A term, one or two sentences, and where it is defined: an addendum and item, or
  >        a file. About a hundred terms; begin with those that CLAUDE.md and the roadmap use. No amount, no
  >        address and no person's name; a term whose meaning is private says only that. You draft it and I read
  >        it. A head by Fri 2027-01-22 12:00 ET.
  >    (e) NOT BUILT: a summary of each addendum written by hand. A second telling of a ruling drifts from the
  >        first, and the index's line is the header's own words.

- **docs/roadmap.json:** lane `record-tools` on #1445, last in the file, below the model lanes. Three steps, owner code, due 2027-01-11, 2027-01-15 and 2027-01-22: the days of the three heads, 12:00 ET each. State "to declare", no competition, no earliest_live. No other lane changes, no date moves and no moved line is written.
- **What is not begun:** none of the three. They begin once v1.6.17 is deployed and its records are in, and the register waits for the architect's seed, by Mon 2027-01-04.
- **What did not change:** no code, model, gate, bar, export or timer. Refs #1445.
track:ops,class:lane,sport:all,size:S
