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

Two changes were made before the freeze but after the first small telecom set: the sample
per insight went from 100 to 25 messages to fit free model limits, and star ratings were
added as a stand-in when no model is available. No weight or anchor changed.

## Without a model

Severity comes from star ratings, which can never say "safety", so the safety floor cannot
act. Data without ratings goes to "Check before acting".
