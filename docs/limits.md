# Known limits

## Data the system can read

- One feedback table with its ID, date and words. The column that names the entity must
  have the same name in the feedback, entity, value and outcome tables.
- Dates must be written year first (`2026-11-05`, with or without a time).
- SQLite only.

## What the three build datasets do and do not show

- They are invented, and their patterns are cleaner than real data: each entity raises one
  topic, topic tags are never wrong, and growth is a sharp step over four weeks. In all
  three, the growing problem is also the one among high-worth entities with more bad
  outcomes.
- Claims in them were computed from the same rows that check them. Catching a wrong claim
  shows the check works, not how often real claims would be caught.
- So they are tests of behaviour, not evidence that the ranking is right.

## Past weeks (time machine)

- A query that reads a second table (warranty claims, returns) can see rows dated after the
  week shown. This affects one insight each in the automotive and retail sets.
- Money values without their own date are today's values.
- Claims are not checked.

## Choices made after the first data existed

Some rules changed before the freeze but after the first data existed. The main changes:

- the sample per insight went from 100 to 25 messages, to fit free model limits;
- star ratings were added as a stand-in when no model is available;
- praise is now rated by how much it matters to the writer, not by how serious it is;
- the wording of level 4 and of its second check was narrowed.

The other fixes from the fairness review are listed in `docs/reviews.md`. No weight or anchor
changed.

## Without a model

Severity comes from star ratings, which can never say "safety", so the safety floor cannot
act. Data without ratings goes to "Check before acting".

## The unseen data

- The real estate set was generated after the `scoring-v1` tag, to the list in
  `eval/unseen_spec.md`. It is still invented, by the same author.
- It has no star ratings, so without a model or saved answers every insight there goes to
  "Check before acting".

## Public complaints

- On 14 August 2026 the US Consumer Financial Protection Bureau stopped publishing
  complaint text in its database. Older text is in its official Narratives Archive.
- The official site refuses automated downloads, so a person downloads the files and
  `data/generators/complaints.py` loads them.
- The evaluation method asks for at least 30 public complaints among the 100 messages a
  person labels. That is possible only after the complaints are loaded. A sheet without them
  departs from the method, and the result must say so.

## Severity and the safety minimum (measured, 25 December 2026)

- A second open-weight model did not give the same top 3 on any of the four data sets. It
  shared 2 of 3 on one and 1 of 3 on the other three.
- Of 1,041 messages rated by both, the two agreed on 563. The main model was higher on 305
  and lower on 173.
- The safety minimum is fragile. It needs three confirmed level-4 cases, and similar safety
  messages did not always get the same level. A rare real safety problem can miss it, and a
  problem that is not about safety can receive it. Each case needs a person's check.
- The second model ran with its "thinking" step off, to fit its free limit. The comparison
  is therefore between two set-ups, not only two models.

## What was rated and what was not (25 December 2026)

- At most one person rates items in this project. No second or third person has ranked
  anything, so agreement between people is not measured.
- The telecom, automotive and retail priority sheets were left blank on purpose.
- The real estate priority sheet and the 100-message sheet are not filled in, so ranking
  quality and severity agreement are not measured.
- The public bank complaints were not loaded. Nothing has been tested on real text.
- The repeat test ran 5 times, on telecom only. See the next section.

## Fresh answers are not consistent (measured, 25 December 2026)

Telecom, all 5 planned runs, each starting with no saved severity answers.

- **Missed:** 156 of 258 messages (60%) got the same level in every run. The target was 95%.
- **Missed:** the largest score change was 29.1 points. The target was 2 or less.
- **Missed:** the top 3 was the same in 4 runs and changed in the fifth.
- 5 of 12 insights moved by more than 2 points, and 2 changed their action band.
- 93 messages differed by one level and 9 by two or more.
- **The worst case is a safety case.** In the fifth run the model gave no message level 4, not
  even "My child nearly burnt a hand on your router". The safety minimum did not apply, so the
  router insight fell from 70 to 40.9, from 2nd to 8th, and from Act now to Monitor.
- The product saves model answers, so showing the same data again gives the same result. That
  hides the variation and does not remove it.
