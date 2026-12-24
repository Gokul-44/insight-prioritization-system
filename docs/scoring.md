# Scoring v1

This is the written rule for the Insight Prioritization Score. The numbers live in
`config/scoring_v1.yaml`, the severity rubric in `config/rubric.yaml`, and the code in
`src/ips/score.py`.

Every input number comes from SQL or from labelled records. No language model produces a score.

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

Up to 100 records per insight are labelled, chosen by a stable hash of the record ID.

| Level | Problem | Positive insight |
|---|---|---|
| 0 | Cosmetic | Trivial praise |
| 1 | Annoyance | Pleasant |
| 2 | Extra effort or workaround | Saves clear effort |
| 3 | Core need blocked or money lost | Main reason to stay or buy |
| 4 | Safety, legal or irreversible harm | Life-changing or strong advocacy |

### Trend (T): is it growing

`k1` of `n1` feedback records match in the recent window, `k0` of `n0` in the baseline.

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
O = clip( 100 * max(0, pa - pu - se) / 0.20 )
```

`se` is the standard error of the difference. O is skipped if `k < 30`.
For positive insights the gap is `pu - pa`.

An outcome counts only if it is dated on or before `as_of` and, for matching entities,
on or after their first matching record. Undated outcomes work in live mode only.

O shows **association, not cause**.

## Confidence

`C = min(claim, lineage, coverage)`

| Part | Rule |
|---|---|
| Claim check | verified 1.0 (within 20%, or within 2 for small counts); inaccurate 0.8 (up to 2x off); uncheckable or no claim 0.7; contradicted 0.2 (over 2x off, wrong direction, or zero records). The worst claim wins |
| Lineage | Referenced records found / referenced. Untraceable = 0 |
| Coverage | Sum of the weights of the factors that had data |

## Final score

```
Base  = weighted mean of available factors: S .30, I .30, F .20, T .20
Score = Base * (0.6 + 0.4 * C)
Cap   : at most 25 if contradicted or untraceable  -> lane "Verify first"
Floor : at least 70 if 3+ distinct entities have level-4 records (problem insights only)
Order : cap first, then floor. Real critical records always win.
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
| No labelled records | S is missing |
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

## Known limits of this rule

- Severity is a mean, so many mild reports lower it even when the severe ones remain.
- Severity reads a sample of up to 100 records, so a very rare critical case can be missed.
- The floor counts entities with level-4 labels, so wrong labels can trigger it.

## Worked cases

Illustrative inputs, not measured results. `N = 4000`, `n1 = 1500`, `n0 = 2900`.

| Case | k | S | k1 / k0 | r | pa / pu | F, T, I | Score |
|---|---|---|---|---|---|---|---|
| eSIM failures | 180 | 65 | 110 / 90 | 1.6 | .14 / .06 | 70.5, 82.6, 45.9 | 63.9 |
| Overheating (3+ level-4) | 6 | 100 | 3 / 3 | 1.0 | skipped | 0, missing, 50 | 70.0 (51.7 without floor) |
| Billing confusion | 480 | 50 | 165 / 325 | 1.0 | .09 / .06 | 89.5, 50, 29.1 | 51.6 |
| App colour | 720 | 12.5 | 250 / 490 | 0.9 | .065 / .06 | 97.4, 50, 23.2 | 40.2 |
| Contradicted claim | 14 | 45 | 5 / 9 | 1.0 | skipped | 18.6, 50, 50 | 25.0 |
| eSIM + 60 new (`N = 4060`, `n1 = 1560`) | 240 | 65 | 170 / 90 | 1.6 | .14 / .06 | 75.8, 100, 47.0 | 68.8 |

## Fair-test rule

Scoring v1 is committed before any data is generated. After the `scoring-v1` tag, the
formula, weights, anchors and rubric are not changed. Poor results are reported as they
are. If a real bug forces a change, it becomes v2 and both versions are reported.
