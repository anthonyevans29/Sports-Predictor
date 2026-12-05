# docs/specs/public-forward-record/ — the files beside the spec

**DRAFT FOR RULING. Documents only. Every value from data in the four sample files is made up.** Nothing here is published,
stamped, captured or used by any code. The spec is `docs/specs/public-forward-record.md` (#1172; addendum 596 item
4(a)).

**The rule text is a draft, though its bytes do not say so.** `rule-pfr-v1.txt` is written exactly as it would be
published once ruled, so the hash the architect rules is the hash the records would carry. Nothing is published
under it until it is ruled. Its draft status lives here and in the spec, never inside the hashed file.

| File | What it is | Published as is? |
|---|---|---|
| `rule-pfr-v1.txt` | The draft rule text, in plain words, whose SHA-256 every record carries in `rule=pfr-rule-v1/<sha256>`. It follows the spec's RECOMMENDED options and readings; its sections 12 and 13 carry the exact forms and the addresses. It changes with the rulings, and its hash with it. | Yes, once ruled: it is the text the records name. |
| `scope-sample.txt` | A SAMPLE scope file, in the grammar of the rule text's section 12: competition, season and its last date, eligibility rule, role, model, horizon, slot rule, base and addresses, result source, vocabularies, rule id and hash, reveal, deadline and how a reveal's time is shown (`reveal_witness`), authorities and their ids, the stamp retry, the witness and its latest times (`publish_by`, `capture_by`), the first slot, its place in the scope chain (`prev_scope=none`, `from_slot` equal to `first_slot`, as the first scope's), and the fixture list. | No. Its `name=` line says it is a sample, and every address is under `example.invalid`, which never resolves. |
| `record-sample.txt` | ONE SAMPLE record: exactly the sixteen lines, in order. | No. |
| `manifest-sample.txt` | ONE SAMPLE manifest for slot `2030-01-05T1500Z`: five header lines, then one committed line (the sample record's commitment) and one `MISSING no-prediction` line. | No. |
| `settlement-sample.txt` | ONE SAMPLE settlement file: the record `SETTLED A 1-2`, the missing line `MISSING no-prediction D 0-0`, each with its actual start. | No. |

## How each sample is marked SAMPLE without breaking its grammar

- The fixture key's source is `sample` (`sample:2029/30:900001`), a source no real record can carry: the real scope
  names `api_football` alone.
- The season is 2029/30 and the kickoff is in 2030. The teams (`Alpha Owls`, `Beta Hawks`, `Gamma Foxes`,
  `Delta Wolves`, `Epsilon Bears`, `Zeta Lynxes`) are invented.
- `kalshi_event=KXTESTGAME-30JAN05ALOBEH` is an invented ticker in Kalshi's event shape. *Inference*: no series of that
  name exists; nothing was fetched to check it. It is in the record only, never in the manifest.
- The nonce is `0123456789abcdef` four times. A real nonce is 32 bytes from the operating system's random source,
  a new one per record. This one is chosen to look made up.
- `prev=` in the manifest is 64 `a` characters and `prev_slot=2030-01-01T2000Z`, both made up. The sample manifest is
  not the chain's first (the scope's `first_slot` is earlier), so its `prev` is not the scope's hash.
- `result_source=` names no real source; `computed_at`, the probabilities, the score, the result and the actual
  start are invented.
- `sport=soccer`, `competition=PL`, `role=live`, `horizon=closing`, `outcomes=H,D,A` and
  `model=soccer_elo_poisson/v22` are the grammar's fixed vocabulary for phase one, not values from data. They are
  shown as phase one would print them.

## The hashes (computed with `sha256sum` after the bytes were final)

- `rule=` in the record, the scope and the settlement is the SHA-256 of `rule-pfr-v1.txt`.
- `scope=` in the manifest and the settlement is the SHA-256 of `scope-sample.txt`.
- The manifest's first fixture line (line 6) ends in the SHA-256 of `record-sample.txt`, as does the settlement's
  first data line (line 5).

Any edit to one of these files changes its hash. Every file that cites it must then be recomputed.

## Bytes

Every `.txt` file here is UTF-8 with no BOM, LF only, and one LF after the last line. There is no `.gitattributes`
in the repo (*inference*: a client that sets `core.autocrlf` could turn LF into CRLF on checkout and change every
hash; check with `grep -c $'\r' <file>`, which must print 0).
