# Scoring v1

This is the written rule for the Insight Prioritization Score. The numbers live in
`config/scoring_v1.yaml`, the severity rubric in `config/rubric.yaml`, and the code in
`src/ips/score.py`.

Every input number comes from SQL or from labelled records. No language model produces a score.

Revised on 24 December 2026, before any data existed: six changes after an independent review
(outcome gap scale, equal outcome clocks, confirmed level-4 labels, claim understatement,
missing severity, trend counted in entities).

## Words used here

| Term | Meaning |
|---|---|
| Entity | The thing feedback is about or from: a customer, vehicle, booking and so on |
| `as_of` | The scoring date. Default: the date of the latest record |
| Recent window | The last 28 days up to `as_of` |
| Baseline window | The 56 days before the recent window |
| `N` | Distinct entities with any feedback in the 84 days (both windows) |
| `k` | Distinct entities matching the insight in the same 84 days |
| Cautious | Moved one standard error (z = 1) toward the less extreme value, so small samples cannot score high by luck |
| Standard error | How much a measured number would usually move by chance |

`clip(x)` limits a value to 0-100.

## Factors

### Frequency (F): how many are affected

`F = clip(100 * ln(wilson_low(k, N) / 0.001) / ln(200))`

`wilson_low` is the lower end of the Wilson interval: a cautious estimate of a share.
A share of 0.1% gives 0 and 20% gives 100.

### Severity (S): how bad it is for them

`S = 25 * mean(level)` over the labelled records.

Up to 25 records per insight are labelled, chosen by a stable hash of the record ID.
(This was 100. It was lowered on 24 December 2026, before the freeze, to stay inside the free
limits of the model provider. A smaller sample makes S less precise and can miss a rare case.)

On problem insights a level-4 label counts only after a second, separate model check confirms
it. Unconfirmed, or if the check cannot run, the record counts as level 3.

If the model cannot be reached, the order is: the same model at a second host; a saved answer;
the record's star rating (never level 4); otherwise the record has no label.

| Level | Problem | Positive insight |
|---|---|---|
| 0 | Cosmetic | Trivial praise |
| 1 | Annoyance | Pleasant |
| 2 | Extra effort or workaround | Saves clear effort |
| 3 | Core need blocked or money lost | Main reason to stay or buy |
| 4 | Injury or danger, legal action or arrest, or a loss that cannot be undone | Life-changing or strong advocacy |

### Trend (T): is it growing

`k1` of `n1` entities with feedback match in the recent window, `k0` of `n0` in the baseline.
Entities are counted, not messages, so one person writing 200 times counts once.

```
g  = ln( ((k1 + 0.5) / n1) / ((k0 + 0.5) / n0) )
se = sqrt( 1/(k1 + 0.5) + 1/(k0 + 0.5) )
T  = clip( 50 + 50 * sign(g) * max(0, |g| - se) / ln 3 )
```

Flat gives 50, three times the share gives 100, one third gives 0.
Trend is missing if `k1 + k0 < 10` or there is under 8 weeks of history.

### Impact (I): what is at stake per affected entity

`I = mean(V, O)`, using whichever exist.

**Value (V).** `r` = mean value of matching entities / mean value of all `N` entities,
with values capped at the 99th percentile. Small samples are pulled toward 1:

```
r' = 1 + (r - 1) * k / (k + 30)
V  = clip( 50 + 50 * ln(r') / ln 4 )
```

**Outcome gap (O).** `pa` and `pu` are the bad-outcome rates (for example, leaving) for
matching and other entities.

```
gap = pa - pu
O   = clip( 50 + 50 * sign(gap) * max(0, |gap| - se) / 0.20 )
```

`se` is the standard error of the difference. O is skipped if `k < 30`.
For positive insights the gap is `pu - pa`. O uses the same scale as V: **50 means no
detectable difference**, so evidence of harm never pulls a score down.

Every entity has the same clock: an outcome counts only if it is dated on or before `as_of`
and on or after that entity's first feedback record in the 84 days. Undated outcomes work
in live mode only.

O shows **association, not cause**.

## Confidence

`C = min(claim, lineage, coverage)`

| Part | Rule |
|---|---|
| Claim check | verified 1.0 (within 20%, or within 2 for small counts); inaccurate 0.8 (overstated up to 2x, or understated by any amount); uncheckable or no claim 0.7; contradicted 0.2 (overstated over 2x, wrong direction, or zero records). The worst claim wins |
| Lineage | Referenced records found / referenced. Untraceable = 0 |
| Coverage | Sum of the weights of the factors that had data |

A claim is checked over the insight's own lineage date range. For growth, that range's last
28 days are compared with the 56 days before them.

## Final score

```
Base  = weighted mean of available factors: S .30, I .30, F .20, T .20
Score = Base * (0.6 + 0.4 * C)
Cap   : at most 25 if contradicted or untraceable  -> lane "Verify first"
Floor : at least 70 if 3+ distinct entities have confirmed level-4 records
        (problem insights only, never untraceable ones)
Order : cap first, then floor. Real critical records beat a wrong claim.
Lane  : an insight with no severity is scored as usual but shown under "Verify first"
Bands : >=65 Act now | 45-64 Plan | 30-44 Monitor | <30 Park
```

- Bands are compared on the unrounded score. Scores are shown to one decimal.
- Lanes: problem, positive ("Protect and grow"), verify first.
- Rank within a lane: score, then severity, then ID.
- Duplicates: from the highest score down, an insight joins an existing lead if polarity
  matches and record overlap (Jaccard: shared / total) is at least 0.6. It keeps its own
  score and shares the lead's rank. Overlap of 0.3 to 0.6 is shown as "related".
- Score range: 200 seeded resamples of entities; the 10th to 90th percentile is shown.
  Neighbours that swap order in more than 25% of resamples are "too close to call".
- Scores are absolute. Adding an insight never changes another score, only ranks and
  duplicate groups. Adding data can change other scores: frequency shifts a little because
  `N` changes, and trend can move a lot, because it measures an insight's **share** of all
  feedback. A surge in one topic lowers the trend of the others.

The weights are a **business judgement**: consequence (S + I) 60%, spread (F + T) 40%.
They are not learned from data.

## Edge cases

| Case | Rule |
|---|---|
| `k = 0` | F = 0 |
| `N = 0` | F is missing |
| No labelled records | S is missing; the insight goes to "Verify first" |
| Which records are labelled | Matching records inside the 84 days |
| Mean value of all entities is 0 or less | V is missing, because `r` has no meaning |
| History | Days from the earliest feedback record to `as_of`; needs at least 56 |
| A window with no records at all | T is missing |
| Shrunk value ratio of 0 or less | V = 0 |
| No entities outside the insight, or a missing rate | O is skipped |
| No factor has data | Base = 0 |
| Contradicted claim **and** 3+ level-4 entities | Score is at least 70 and the insight stays in its normal lane, with the claim flagged |
| "Within 2 for small counts" | Applies to entity counts only, and never when the true count is 0 |
| Missing severity in a rank tie | Sorts last |
| Untraceable insight with level-4 records | Capped at 25, no floor |

## Known limits of this rule

- Severity is a mean, so many mild reports lower it even when the severe ones remain.
- Severity reads a sample of up to 25 records, so a very rare critical case can be missed.
- Messages longer than 600 characters are cut before the model reads them.
- The floor counts entities with confirmed level-4 labels. Both model checks can still be wrong.
- Because clocks start at the first record, an outcome can be dated before the matching
  complaint. O is association, not cause.

## Worked cases

Illustrative inputs, not measured results. `N = 4000`, `n1 = 1500`, `n0 = 2900`.

| Case | k | S | k1 / k0 | r | pa / pu | F, T, I | Score |
|---|---|---|---|---|---|---|---|
| eSIM failures | 180 | 65 | 110 / 90 | 1.6 | .14 / .06 | 70.5, 82.6, 64.2 | 69.4 |
| Overheating (3+ level-4) | 6 | 100 | 3 / 3 | 1.0 | skipped | 0, missing, 50 | 70.0 (51.7 without floor) |
| Billing confusion | 480 | 50 | 165 / 325 | 1.0 | .09 / .06 | 89.5, 50, 52.0 | 58.5 |
| App colour | 720 | 12.5 | 250 / 490 | 0.9 | .065 / .06 | 97.4, 50, 48.2 | 47.7 |
| Contradicted claim | 14 | 45 | 5 / 9 | 1.0 | skipped | 18.6, 50, 50 | 25.0 |
| eSIM + 60 new (`N = 4060`, `n1 = 1560`) | 240 | 65 | 170 / 90 | 1.6 | .14 / .06 | 75.8, 100, 64.9 | 74.1 |

## Fair-test rule

Scoring v1 is committed before any data is generated. After the `scoring-v1` tag, the
formula, weights, anchors and rubric are not changed. Poor results are reported as they
are. If a real bug forces a change, it becomes v2 and both versions are reported.
