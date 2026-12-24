# Evaluation method

Written before the `scoring-v1` tag, so that no choice below can be made after seeing
results. Nothing here has been run yet, and there are no results.

## What each dataset can show

| Dataset | What it can show | What it cannot show |
|---|---|---|
| Telecom, Automotive, Retail | Planted patterns behave as intended | Ranking quality: the builder shaped both the data and the rules |
| Real estate (made after the freeze) | Ranking against a person's tiers, on data the rules never saw | Real-world accuracy: it is still invented |
| Public complaints | That real, messy text goes through, and label quality | Ranking quality: there is no correct answer and no money or outcome data |

## The truth

A person writes tiers 1 to 4 on the sheets in `eval/truth/` before seeing any score. The
sheet shows plain counts, average worth, outcome share and three messages for each insight,
in mixed-up order, without saying what was planted. Tiers are committed before scoring
results are opened.

## What is compared

- The insights compared are the problem insights that the system places under "Fix first".
  Both baselines get exactly this set.
- A duplicate group counts once, as its lead, for every method.
- Contradicted claims are reported separately: caught or not.
- Praise is reported separately and is not mixed into the problem ranking.

**Frequency-only.** Order by the number of different entities in the 84-day window. Ties go
by insight ID.

**LLM-only.** The same model, temperature and seed. One call per dataset with every
insight's title and summary, nothing else, and this instruction:

> You are given business insights. Give each one a priority from 0 to 100, where 100 means
> it must be dealt with first. Judge only from the text given. Answer every insight exactly
> once, using its number n.

## Measures

- nDCG@5 with gain 3, 2, 1, 0 for tiers 1, 2, 3, 4. Kendall's tau-b.
- Severity labels: a person labels 100 messages blind, drawn so that no two share the same
  planted sentence and at least 30 are public complaints. Weighted kappa against the model.
- Second model: same top 3 on Fix first.
- "Flags earlier": counted only from the week a planted growth begins (23 November 2026 in
  the build sets). For each method, the first week from then on in which the insight is in
  the top 3. If a method already had it there before growth began, report "already high"
  and claim no lead.

## Conditions for a run to count

- Databases rebuilt from the generators immediately before.
- No "replayed" labels, and the share of rating estimates is stated.
- Past-week results leave out AUT-11 and RET-11, whose queries also read a table that the
  replay does not cut by date.
- Money values without their own date (monthly spend, vehicle price) are today's values in
  past weeks. Say so next to any past-week number.
