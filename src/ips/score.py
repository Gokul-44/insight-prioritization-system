"""Scoring v1: pure functions, no I/O and no LLM. The rule is written in docs/scoring.md."""
from math import log, sqrt

from ips.config import ScoringConfig
from ips.contracts import Band, Facts, Factors, ScoreResult


def clip(x: float) -> float:
    return max(0.0, min(100.0, x))


def wilson_low(successes: int, total: int, z: float) -> float:
    """A cautious estimate of a share: the lower end of the Wilson interval."""
    share = successes / total
    centre = share + z * z / (2 * total)
    margin = z * sqrt(share * (1 - share) / total + z * z / (4 * total * total))
    return (centre - margin) / (1 + z * z / total)


def frequency(facts: Facts, cfg: ScoringConfig) -> float | None:
    if facts.total_entities == 0:
        return None
    if facts.matched_entities == 0:
        return 0.0
    share = wilson_low(facts.matched_entities, facts.total_entities, cfg.cautious_z)
    zero, full = cfg.frequency.zero_at_share, cfg.frequency.full_at_share
    return clip(100 * log(share / zero) / log(full / zero))


def severity(facts: Facts, cfg: ScoringConfig) -> float | None:
    if facts.mean_level is None:
        return None
    return clip(cfg.severity.points_per_level * facts.mean_level)


def trend(facts: Facts, cfg: ScoringConfig) -> float | None:
    k1, n1 = facts.recent_matched, facts.recent_total
    k0, n0 = facts.baseline_matched, facts.baseline_total
    if (facts.history_days < cfg.windows.min_history_days
            or n1 == 0 or n0 == 0
            or k1 + k0 < cfg.trend.min_matched_records):
        return None
    growth = log(((k1 + 0.5) / n1) / ((k0 + 0.5) / n0))
    error = cfg.cautious_z * sqrt(1 / (k1 + 0.5) + 1 / (k0 + 0.5))
    cautious = max(0.0, abs(growth) - error) * (1 if growth > 0 else -1)
    return clip(50 + 50 * cautious / log(cfg.trend.full_at_ratio))


def value_score(facts: Facts, cfg: ScoringConfig) -> float | None:
    if facts.value_ratio is None:
        return None
    k = facts.matched_entities
    shrunk = 1 + (facts.value_ratio - 1) * k / (k + cfg.value.shrink_k)
    if shrunk <= 0:
        return 0.0
    return clip(50 + 50 * log(shrunk) / log(cfg.value.full_at_ratio))


def outcome_score(facts: Facts, cfg: ScoringConfig) -> float | None:
    pa, pu = facts.outcome_rate_matched, facts.outcome_rate_other
    k = facts.matched_entities
    others = facts.total_entities - k
    if pa is None or pu is None or k < cfg.outcome_gap.min_matched_entities or others <= 0:
        return None
    error = cfg.cautious_z * sqrt(pa * (1 - pa) / k + pu * (1 - pu) / others)
    gap = pa - pu if facts.polarity == "problem" else pu - pa
    cautious = max(0.0, abs(gap) - error) * (1 if gap > 0 else -1)
    return clip(50 + 50 * cautious / cfg.outcome_gap.full_at_gap)  # 50: no difference


def band(value: float, cfg: ScoringConfig) -> Band:
    if value >= cfg.bands.act_now:
        return "Act now"
    if value >= cfg.bands.plan:
        return "Plan"
    if value >= cfg.bands.monitor:
        return "Monitor"
    return "Park"


def score(facts: Facts, cfg: ScoringConfig) -> ScoreResult:
    value = value_score(facts, cfg)
    outcome = outcome_score(facts, cfg)
    impact_parts = [x for x in (value, outcome) if x is not None]
    factors = Factors(
        frequency=frequency(facts, cfg),
        severity=severity(facts, cfg),
        trend=trend(facts, cfg),
        impact=sum(impact_parts) / len(impact_parts) if impact_parts else None,
    )

    weights = cfg.weights.model_dump()
    available = {name: x for name, x in factors.model_dump().items() if x is not None}
    used = sum(weights[name] for name in available)
    base = sum(weights[name] * x for name, x in available.items()) / used if used else 0.0
    coverage = used / sum(weights.values())

    confidence = min(getattr(cfg.confidence, facts.claim_status),
                     facts.lineage_found, coverage)
    share = cfg.confidence.base_share
    final = base * (share + (1 - share) * confidence)

    # Order matters: cap first, then floor, so real critical records always win.
    distrusted = facts.claim_status == "contradicted" or facts.lineage_found == 0
    if distrusted:
        final = min(final, cfg.cap.max_score)
    floored = (facts.polarity == "problem"
               and facts.lineage_found > 0  # untraceable records prove nothing
               and facts.critical_entities >= cfg.floor.min_critical_entities
               and final < cfg.floor.min_score)
    if floored:
        final = cfg.floor.min_score
    capped = distrusted and not floored
    # Without severity the score is kept, but a person must check it before acting.
    unchecked = capped or factors.severity is None

    return ScoreResult(
        polarity=facts.polarity, factors=factors, value_score=value, outcome_score=outcome,
        base=base, confidence=confidence, score=final, band=band(final, cfg),
        lane="verify_first" if unchecked else facts.polarity,
        claim_status=facts.claim_status, capped=capped, floored=floored,
    )


def ordered(results: dict[str, ScoreResult]) -> list[str]:
    """IDs from first to last: by score, then severity (missing last), then ID."""
    def key(insight_id: str):
        result = results[insight_id]
        severity_value = result.factors.severity
        return (-result.score, -(-1 if severity_value is None else severity_value), insight_id)

    return sorted(results, key=key)


def rank(results: dict[str, ScoreResult],
         duplicate_of: dict[str, str] | None = None) -> dict[str, int]:
    """Rank inside each lane. A duplicate shares its lead's rank and takes no place."""
    duplicate_of = duplicate_of or {}
    ranks: dict[str, int] = {}
    seen: dict[str, int] = {}
    for insight_id in ordered(results):
        lane = results[insight_id].lane
        lead = duplicate_of.get(insight_id)
        if lead and results[lead].lane == lane:
            ranks[insight_id] = ranks[lead]
            continue
        seen[lane] = seen.get(lane, 0) + 1
        ranks[insight_id] = seen[lane]
    return ranks
