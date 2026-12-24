"""How much could chance move a score? Resample the entities and score again, many times."""
import random
from collections import Counter
from dataclasses import dataclass, field
from statistics import quantiles

from ips.config import ScoringConfig
from ips.contracts import ClaimStatus, Facts, Polarity
from ips.score import ordered, rank, score


@dataclass(frozen=True)
class Sample:
    """What one insight needs to be rescored on a resampled set of entities."""
    polarity: Polarity
    matched: set
    recent: set
    baseline: set
    levels: dict            # entity -> severity levels of its labelled records
    critical: set
    claim_status: ClaimStatus
    lineage_found: float


@dataclass(frozen=True)
class Ranges:
    ranges: dict[str, tuple[float, float]]
    too_close: set[tuple[str, str]] = field(default_factory=set)  # (above, below)


def bootstrap(*, entities: set, recent: set, baseline: set, history_days: int, values: dict,
              bad: set | None, samples: dict[str, Sample], cfg: ScoringConfig,
              duplicate_of: dict[str, str] | None = None) -> Ranges:
    people = sorted(entities)
    rng = random.Random(cfg.ranges.seed)

    def scored(weight: Counter) -> dict:
        def count(group) -> int:
            return sum(weight[who] for who in group)

        total = count(people)
        valued = count(values)
        mean_value = sum(weight[w] * v for w, v in values.items()) / valued if valued else 0
        bad_total = count(bad) if bad is not None else 0
        out = {}
        for key, s in samples.items():
            k = count(s.matched)
            labelled = sum(weight[w] * len(levels) for w, levels in s.levels.items())
            theirs = [w for w in s.matched if w in values]
            their_count = count(theirs)
            ratio = None
            if their_count and mean_value > 0:
                ratio = sum(weight[w] * values[w] for w in theirs) / their_count / mean_value
            pa = pu = None
            if bad is not None:
                bad_matched = count(s.matched & bad)
                pa = bad_matched / k if k else None
                pu = (bad_total - bad_matched) / (total - k) if total > k else None
            facts = Facts(
                polarity=s.polarity, total_entities=total, matched_entities=k,
                mean_level=(sum(weight[w] * sum(levels) for w, levels in s.levels.items())
                            / labelled if labelled else None),
                critical_entities=count(s.critical) if labelled else 0,
                recent_matched=count(s.recent), recent_total=count(recent),
                baseline_matched=count(s.baseline), baseline_total=count(baseline),
                history_days=history_days, value_ratio=ratio,
                outcome_rate_matched=pa, outcome_rate_other=pu,
                claim_status=s.claim_status, lineage_found=s.lineage_found)
            out[key] = score(facts, cfg)
        return out

    exact = scored(Counter(people))
    places = rank(exact, duplicate_of)
    pairs = []
    for lane in {r.lane for r in exact.values()}:
        leads = [k for k in ordered(exact) if exact[k].lane == lane
                 and not (duplicate_of or {}).get(k)]
        leads.sort(key=places.get)
        pairs += list(zip(leads, leads[1:]))

    draws: dict[str, list[float]] = {key: [] for key in samples}
    for _ in range(cfg.ranges.resamples):
        for key, result in scored(Counter(rng.choices(people, k=len(people)))).items():
            draws[key].append(result.score)

    low, high = int(cfg.ranges.low_percentile), int(cfg.ranges.high_percentile)
    ranges = {}
    for key, values_drawn in draws.items():
        cuts = quantiles(values_drawn, n=100, method="inclusive")
        ranges[key] = (cuts[low - 1], cuts[high - 1])
    too_close = set()
    for above, below in pairs:
        swaps = sum((b > a) + 0.5 * (b == a) for a, b in zip(draws[above], draws[below]))
        if swaps / cfg.ranges.resamples > cfg.ranges.too_close_swap_share:
            too_close.add((above, below))
    return Ranges(ranges, too_close)
