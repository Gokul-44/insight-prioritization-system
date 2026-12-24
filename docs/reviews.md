# Independent reviews

Two read-only reviews were done by a second model. Each finding was checked before acting.

## Review 1: scoring formula and golden tests (before any data)

Fixed: critical entities could exceed matched entities; a negative value ratio was accepted;
missing tests; an unclear sentence in the documentation. Six rule changes were proposed,
approved and applied before any data existed.

Rejected:

- *Score "no claim" as high as "inaccurate".* An unchecked insight has earned less trust
  than one the data partly supports.
- *Average only the worst half of severity labels.* The safety floor already protects rare
  serious cases, and the plain average is easier to explain.
- *A test said to be missing* existed in another file.
- *Give no score when severity is missing.* It is scored and shown under "Check before
  acting", so nothing disappears from view.

## Review 2: fairness, data leaks, hardcoding (before the freeze)

| Finding | What was done |
|---|---|
| Level 4 wording "legal" could push most bank complaints to the safety floor | Wording narrowed, approved by the project owner (see below) |
| Praise was rated for how "serious" it is | Praise now asks how much it matters to the writer |
| One bad or failed reply lost 25 labels | Server and network errors are retried; a bad reply is split once |
| Another model's saved answers could be replayed | Replay now matches the model; prompt wording is part of the key |
| Worksheets showed what had been planted | Planted notes moved to a key; sheets show facts in mixed order |
| Evaluation method not fixed | Written in `eval/protocol.md` |
| Dates without dashes passed the checks and matched nothing | Refused |
| Outcome column mapped with no bad value was silently dropped | Now a failed check |
| "Add complaints" crashed on text IDs | Fixed |
| A screen test added rows to the real demo database | Fixed, with a guard against it happening again |
| Past-week test proved nothing | Replaced: compares with a database that ends on that date |
| Synthetic data shaped like the formula; claim checking circular | Stated in `docs/limits.md`; unseen data specified in `eval/unseen_spec.md` |
| "Flags earlier" partly from worth and outcomes, not growth | Lead time now counted only from the start of growth |
| Past weeks could read later rows through a second table | Stated; those two insights are left out of past-week results |

The level 4 change was approved on 25 December 2026, before the freeze and before any
complaint data was downloaded or opened:

- Level 4 reads "Injury or danger, legal action or arrest, or a loss that cannot be undone".
- The second check now uses the same words and adds "Mentioning a law, threatening to sue or
  a money dispute alone does not count."

The reason is general: a message that only names a law or disputes a charge is not evidence
of harm, in any industry. Whether the new wording behaves well on real complaints has to be
measured; the review's concern was a prediction, not a result.

Rejected:

- *Support a different entity column name in the feedback table.* It adds a concept to the
  engine. The limit is stated instead.
- *The bad-outcome word list contains this project's own words.* They are ordinary words
  for leaving, and a person confirms the value anyway.
