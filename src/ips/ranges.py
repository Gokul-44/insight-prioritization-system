"""How much could chance move a score? Resample the entities and score again, many times."""
from dataclasses import dataclass, field
from statistics import quantiles

import numpy as np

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
    size = len(people)
    place = {who: i for i, who in enumerate(people)}

    def mask(group) -> np.ndarray:
        """1 for the entities in the group, 0 for the rest, in the order of `people`."""
        out = np.zeros(size, dtype=np.int64)
        out[[place[who] for who in group if who in place]] = 1
        return out

    everyone_recent, everyone_baseline = mask(recent), mask(baseline)
    valued, bad_mask = mask(values), mask(bad or ())
    worth = np.array([values.get(who, 0) for who in people], dtype=float)
    prepared = {}
    for key, s in samples.items():
        level_sum = np.array([sum(s.levels.get(who, ())) for who in people], dtype=float)
        level_count = np.array([len(s.levels.get(who, ())) for who in people])
        prepared[key] = (s, mask(s.matched), mask(s.recent), mask(s.baseline),
                         mask(s.critical), level_sum, level_count)

    def scored(weight: np.ndarray) -> dict:
        """Score every insight with each entity counted `weight` times."""
        def count(chosen: np.ndarray) -> int:
            return int(weight @ chosen)

        their_total = count(valued)
        mean_value = weight @ worth / their_total if their_total else 0
        bad_total = count(bad_mask)
        out = {}
        for key, (s, matched, s_recent, s_base, critical, level_sum, level_count) in \
                prepared.items():
            k = count(matched)
            labelled = count(level_count)
            with_value = count(matched * valued)
            ratio = None
            if with_value and mean_value > 0:
                ratio = float(weight @ (worth * matched) / with_value / mean_value)
            pa = pu = None
            if bad is not None:
                bad_matched = count(matched * bad_mask)
                pa = bad_matched / k if k else None
                pu = (bad_total - bad_matched) / (size - k) if size > k else None
            facts = Facts(
                polarity=s.polarity, total_entities=size, matched_entities=k,
                mean_level=float(weight @ level_sum) / labelled if labelled else None,
                critical_entities=count(critical) if labelled else 0,
                recent_matched=count(s_recent), recent_total=count(everyone_recent),
                baseline_matched=count(s_base), baseline_total=count(everyone_baseline),
                history_days=history_days, value_ratio=ratio,
                outcome_rate_matched=pa, outcome_rate_other=pu,
                claim_status=s.claim_status, lineage_found=s.lineage_found)
            out[key] = score(facts, cfg)
        return out

    exact = scored(np.ones(size, dtype=np.int64))
    places = rank(exact, duplicate_of)
    pairs = []
    for lane in {r.lane for r in exact.values()}:
        leads = [k for k in ordered(exact) if exact[k].lane == lane
                 and not (duplicate_of or {}).get(k)]
        leads.sort(key=places.get)
        pairs += list(zip(leads, leads[1:]))

    rng = np.random.default_rng(cfg.ranges.seed)
    draws: dict[str, list[float]] = {key: [] for key in samples}
    for _ in range(cfg.ranges.resamples):
        picked = rng.integers(0, size, size)  # draw as many entities as there are, with repeats
        for key, result in scored(np.bincount(picked, minlength=size)).items():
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
