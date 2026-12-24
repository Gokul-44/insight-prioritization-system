"""Duplicate insights share a rank; the ranges say how sure the order is."""
from ips.config import load_config
from ips.contracts import Facts
from ips.dedupe import group
from ips.ranges import Sample, bootstrap
from ips.score import rank, score

CFG = load_config()


def facts(**changes):
    base = dict(total_entities=4000, matched_entities=200, mean_level=2.0,
                recent_matched=100, recent_total=1500, baseline_matched=190,
                baseline_total=2900, history_days=182, value_ratio=1.0, claim_status="verified")
    return Facts(**{**base, **changes})


def results(**levels):
    return {key: score(facts(mean_level=level), CFG) for key, level in levels.items()}


def test_same_records_and_polarity_make_a_duplicate_of_the_higher_score():
    found = group(results(a=3, b=2, c=1),
                  {"a": set(range(10)), "b": set(range(8)), "c": {100, 101}}, CFG)
    assert found.duplicate_of == {"b": "a"} and found.related == {}


def test_overlap_in_the_middle_is_only_related():
    found = group(results(a=3, b=2), {"a": set(range(10)), "b": set(range(5, 12))}, CFG)
    assert found.duplicate_of == {} and found.related == {"a": ["b"], "b": ["a"]}


def test_different_polarity_is_never_a_duplicate():
    scored = {"a": score(facts(), CFG), "b": score(facts(polarity="positive"), CFG)}
    found = group(scored, {"a": {1, 2, 3}, "b": {1, 2, 3}}, CFG)
    assert found.duplicate_of == {} and found.related == {}


def test_no_records_means_no_overlap():
    assert group(results(a=3, b=2), {"a": set(), "b": set()}, CFG).duplicate_of == {}


def test_duplicates_share_the_lead_rank_and_take_no_place():
    scored = results(a=4, b=3, c=2)
    assert rank(scored, {"b": "a"}) == {"a": 1, "b": 1, "c": 2}


def test_a_duplicate_in_another_lane_is_ranked_on_its_own():
    scored = {"a": score(facts(mean_level=4), CFG),
              "b": score(facts(claim_status="contradicted"), CFG),
              "c": score(facts(claim_status="contradicted", mean_level=0), CFG)}
    assert rank(scored, {"b": "a"}) == {"a": 1, "b": 1, "c": 2}


def sample_of(entities, level=2, **changes):
    """An insight whose matching entities are the given numbers, one record each."""
    matched = set(entities)
    return Sample(polarity="problem", matched=matched, recent={e for e in matched if e % 2},
                  baseline={e for e in matched if not e % 2},
                  levels={e: [level] for e in matched}, critical=changes.get("critical", set()),
                  claim_status="verified", lineage_found=1.0)


def world(**samples):
    everyone = set(range(1000))
    return dict(entities=everyone, recent={e for e in everyone if e % 2},
                baseline={e for e in everyone if not e % 2}, history_days=182, values={},
                bad=None, samples=samples, cfg=CFG)


def test_ranges_surround_the_score_and_repeat_exactly():
    setup = world(a=sample_of(range(200)), b=sample_of(range(500, 520)))
    first, second = bootstrap(**setup), bootstrap(**setup)
    assert first == second
    low, high = first.ranges["a"]
    exact = score(facts(total_entities=1000, matched_entities=200, recent_matched=100,
                        recent_total=500, baseline_matched=100, baseline_total=500,
                        value_ratio=None), CFG).score
    assert low <= exact <= high and high - low < 10


def test_near_equal_neighbours_are_too_close_to_call():
    found = bootstrap(**world(a=sample_of(range(100)), b=sample_of(range(300, 400))))
    assert ("a", "b") in found.too_close


def test_far_apart_neighbours_are_not():
    found = bootstrap(**world(a=sample_of(range(300), level=4),
                              b=sample_of(range(500, 510), level=0)))
    assert found.too_close == set()
