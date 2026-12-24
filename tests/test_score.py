"""Scoring tests. Expected numbers in GOLDEN are copied from docs/scoring.md."""
import pytest

from ips.contracts import Facts
from ips.score import band, rank, score

# id: (frequency, trend, impact, final score). None means "factor is missing".
GOLDEN = {
    "EX-1": (70.5, 82.6, 64.2, 69.4),
    "EX-2": (0.0, None, 50.0, 70.0),
    "EX-3": (89.5, 50.0, 52.0, 58.5),
    "EX-4": (97.4, 50.0, 48.2, 47.7),
    "EX-5": (18.6, 50.0, 50.0, 25.0),
}


def facts_for(examples, insight_id, **changes):
    insight = next(i for i in examples["insights"] if i["id"] == insight_id)
    return Facts(**{**insight["facts"], **changes})


def approx(value):
    return pytest.approx(value, abs=0.1)


# --- golden cases -----------------------------------------------------------

@pytest.mark.parametrize("insight_id", GOLDEN)
def test_golden_case(examples, cfg, insight_id):
    frequency, trend, impact, final = GOLDEN[insight_id]
    result = score(facts_for(examples, insight_id), cfg)

    assert result.factors.frequency == approx(frequency)
    assert result.factors.impact == approx(impact)
    if trend is None:
        assert result.factors.trend is None
    else:
        assert result.factors.trend == approx(trend)
    assert result.score == approx(final)


def test_golden_overheating_without_floor(examples, cfg):
    result = score(facts_for(examples, "EX-2", critical_entities=2), cfg)
    assert result.score == approx(51.7)
    assert not result.floored


def test_golden_what_if(examples, cfg):
    changes = examples["what_if"]["facts"]
    result = score(facts_for(examples, "EX-1", **changes), cfg)

    assert result.factors.frequency == approx(75.8)
    assert result.factors.trend == approx(100.0)
    assert result.factors.impact == approx(64.9)
    assert result.score == approx(74.1)
    assert result.band == "Act now"


def test_ips_order_differs_from_counting(examples, cfg):
    facts = {i["id"]: Facts(**i["facts"]) for i in examples["insights"]}
    by_count = sorted(facts, key=lambda i: -facts[i].matched_entities)
    by_score = sorted(facts, key=lambda i: -score(facts[i], cfg).score)

    assert by_count[0] == "EX-4" and by_count[-1] == "EX-2"
    assert by_score == ["EX-2", "EX-1", "EX-3", "EX-4", "EX-5"]


# --- factors ----------------------------------------------------------------

def base_facts(**changes):
    facts = dict(
        total_entities=4000, matched_entities=200, mean_level=2.0,
        recent_matched=100, recent_total=1500, baseline_matched=190,
        baseline_total=2900, history_days=182, value_ratio=1.0,
        outcome_rate_matched=0.08, outcome_rate_other=0.06, claim_status="verified",
    )
    return Facts(**{**facts, **changes})


def test_frequency_anchors(cfg):
    huge = 10_000_000  # so large that the cautious estimate equals the share
    low = base_facts(total_entities=huge, matched_entities=huge // 1000)
    high = base_facts(total_entities=huge, matched_entities=huge // 5)
    assert score(low, cfg).factors.frequency == approx(0.0)
    assert score(high, cfg).factors.frequency == approx(100.0)


def test_more_matching_entities_never_lower_frequency(cfg):
    values = [score(base_facts(matched_entities=k, recent_matched=0,
                               baseline_matched=0), cfg).factors.frequency
              for k in (0, 1, 5, 20, 100, 500, 1000, 4000)]
    assert values == sorted(values)
    assert values[0] == 0


def test_severity_is_25_points_per_level(cfg):
    assert score(base_facts(mean_level=3.0), cfg).factors.severity == 75


@pytest.mark.parametrize("recent, baseline, expected", [
    (100_000, 200_000, 50.0),   # flat: same share in both windows
    (300_000, 200_000, 100.0),  # three times the share
    (100_000, 600_000, 0.0),    # one third of the share
])
def test_trend_anchors(cfg, recent, baseline, expected):
    facts = base_facts(total_entities=10_000_000, matched_entities=1_000_000,
                       recent_matched=recent, recent_total=1_000_000,
                       baseline_matched=baseline, baseline_total=2_000_000)
    assert score(facts, cfg).factors.trend == pytest.approx(expected, abs=0.5)


@pytest.mark.parametrize("changes", [
    {"recent_matched": 4, "baseline_matched": 5},  # under 10 matching records
    {"history_days": 55},                          # under 8 weeks
    {"baseline_total": 0, "baseline_matched": 0},  # nothing to compare with
])
def test_trend_missing(cfg, changes):
    assert score(base_facts(**changes), cfg).factors.trend is None


def test_trend_needs_exactly_8_weeks_of_history(cfg):
    assert score(base_facts(history_days=56), cfg).factors.trend is not None


def test_value_at_or_below_nothing_scores_zero(cfg):
    assert score(base_facts(value_ratio=-5.0), cfg).value_score == 0


def test_outcome_gap_skipped_for_small_groups(cfg):
    def outcome(k):
        facts = base_facts(matched_entities=k, recent_matched=15, baseline_matched=15)
        return score(facts, cfg).outcome_score

    assert outcome(29) is None
    assert outcome(30) is not None


def test_positive_insight_reverses_the_outcome_gap(cfg):
    facts = base_facts(polarity="positive", outcome_rate_matched=0.02,
                       outcome_rate_other=0.12)
    # 50 + half of (gap 0.10 - standard error 0.0112) out of a full gap of 0.20
    assert score(facts, cfg).outcome_score == approx(72.2)
    assert score(facts, cfg).lane == "positive"


def test_no_detectable_outcome_gap_is_neutral(cfg):
    facts = base_facts(outcome_rate_matched=0.06, outcome_rate_other=0.06)
    assert score(facts, cfg).outcome_score == 50


def test_outcome_gap_below_others_scores_under_50(cfg):
    facts = base_facts(outcome_rate_matched=0.02, outcome_rate_other=0.12)
    assert score(facts, cfg).outcome_score == approx(27.8)


def test_evidence_of_harm_never_lowers_a_problem_score(cfg):
    without = score(base_facts(outcome_rate_matched=None), cfg)
    with_neutral_gap = score(base_facts(outcome_rate_matched=0.06), cfg)
    with_harm = score(base_facts(outcome_rate_matched=0.20), cfg)
    assert with_neutral_gap.score == pytest.approx(without.score)
    assert with_harm.score > without.score


# --- missing data and confidence --------------------------------------------

def test_missing_factors_lower_confidence_without_crashing(cfg):
    full = score(base_facts(), cfg)
    partial = score(base_facts(mean_level=None, value_ratio=None,
                               outcome_rate_matched=None), cfg)
    assert full.confidence == pytest.approx(1.0)
    assert partial.factors.severity is None and partial.factors.impact is None
    assert partial.confidence == pytest.approx(0.4)  # frequency + trend weights
    assert 0 <= partial.score <= 100


def test_no_factor_at_all(cfg):
    facts = base_facts(total_entities=0, matched_entities=0, mean_level=None,
                       recent_matched=0, baseline_matched=0, recent_total=0,
                       baseline_total=0, value_ratio=None,
                       outcome_rate_matched=None)
    result = score(facts, cfg)
    assert result.base == 0 and result.score == 0 and result.confidence == 0


@pytest.mark.parametrize("claim_status, confidence", [
    ("verified", 1.0), ("inaccurate", 0.8), ("uncheckable", 0.7),
])
def test_claim_status_sets_confidence(cfg, claim_status, confidence):
    result = score(base_facts(claim_status=claim_status), cfg)
    assert result.confidence == pytest.approx(confidence)
    assert result.score == pytest.approx(result.base * (0.6 + 0.4 * confidence))


def test_partly_found_lineage_lowers_confidence(cfg):
    assert score(base_facts(lineage_found=0.5), cfg).confidence == pytest.approx(0.5)


# --- cap, floor, lanes ------------------------------------------------------

@pytest.mark.parametrize("changes", [
    {"claim_status": "contradicted"},
    {"lineage_found": 0.0},
])
def test_distrusted_insight_is_capped_and_sent_to_verify(cfg, changes):
    result = score(base_facts(mean_level=4.0, **changes), cfg)
    assert result.score <= 25
    assert result.lane == "verify_first"
    assert result.band == "Park"


def test_critical_records_beat_a_contradicted_claim(cfg):
    facts = base_facts(claim_status="contradicted", critical_entities=3)
    result = score(facts, cfg)
    assert result.score == 70
    assert result.floored and result.lane == "problem"
    assert result.claim_status == "contradicted"


def test_untraceable_insight_gets_no_floor(cfg):
    result = score(base_facts(lineage_found=0.0, critical_entities=3), cfg)
    assert result.score <= 25
    assert result.lane == "verify_first" and not result.floored


def test_missing_severity_is_scored_but_sent_to_verify(cfg):
    result = score(base_facts(mean_level=None, value_ratio=4.0), cfg)
    assert result.score > 25 and not result.capped
    assert result.lane == "verify_first"


def test_floor_never_lowers_a_higher_score(examples, cfg):
    facts = base_facts(matched_entities=800, mean_level=4.0, recent_matched=600,
                       value_ratio=3.0, outcome_rate_matched=0.4, critical_entities=50)
    result = score(facts, cfg)
    assert result.score > 70 and not result.floored


def test_floor_is_only_for_problems(cfg):
    result = score(base_facts(polarity="positive", critical_entities=50), cfg)
    assert not result.floored


@pytest.mark.parametrize("value, expected", [
    (65, "Act now"), (64.96, "Plan"), (45, "Plan"), (44.99, "Monitor"),
    (30, "Monitor"), (29.99, "Park"),
])
def test_bands_use_the_unrounded_score(cfg, value, expected):
    assert band(value, cfg) == expected


# --- ranking ----------------------------------------------------------------

def test_rank_is_per_lane_with_stable_ties(cfg):
    results = {
        "b": score(base_facts(), cfg),
        "a": score(base_facts(), cfg),
        "p": score(base_facts(polarity="positive"), cfg),
        "v": score(base_facts(claim_status="contradicted"), cfg),
    }
    assert rank(results) == {"a": 1, "b": 2, "p": 1, "v": 1}


def test_equal_scores_rank_by_severity_with_missing_last(cfg):
    result = score(base_facts(), cfg)

    def with_severity(value):
        factors = result.factors.model_copy(update={"severity": value})
        return result.model_copy(update={"factors": factors})

    tied = {"a": with_severity(10.0), "b": with_severity(90.0), "c": with_severity(None)}
    assert rank(tied) == {"b": 1, "a": 2, "c": 3}


def test_adding_an_insight_leaves_other_scores_unchanged(examples, cfg):
    before = {i["id"]: score(Facts(**i["facts"]), cfg) for i in examples["insights"]}
    after = {**before, "new": score(base_facts(matched_entities=900, mean_level=4.0), cfg)}
    rank(after)
    assert all(after[i] == before[i] for i in before)
