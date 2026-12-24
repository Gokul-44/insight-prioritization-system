import pytest
from pydantic import ValidationError

from ips.contracts import Facts, Insight, Lineage

GOOD_FACTS = dict(total_entities=100, matched_entities=10, recent_matched=5,
                  recent_total=50, baseline_matched=5, baseline_total=90,
                  history_days=100, claim_status="verified")


def test_insight_and_lineage_parse():
    insight = Insight(insight_id="X-1", title="t", summary="s", polarity="problem",
                      claims=[{"metric": "distinct_entities", "value": 180}])
    lineage = Lineage(insight_id="X-1", source_table="interactions",
                      filter="topic = 'a'", window={"start": "2026-09-28", "end": "2026-12-20"},
                      generated_by="upstream-llm")
    assert insight.claims[0].value == 180
    assert lineage.record_ids is None and lineage.joins == []


@pytest.mark.parametrize("bad", [
    {"polarity": "neutral"},
    {"claims": [{"metric": "revenue", "value": 1}]},
    {"extra_field": 1},
])
def test_insight_rejects_bad_input(bad):
    fields = dict(insight_id="X-1", title="t", summary="s", polarity="problem")
    with pytest.raises(ValidationError):
        Insight(**{**fields, **bad})


@pytest.mark.parametrize("bad", [
    {"matched_entities": 101},
    {"critical_entities": 11},
    {"critical_entities": 1, "mean_level": None},   # no labels, so no level 4
    {"recent_matched": 11},                         # more entities than matched at all
    {"baseline_matched": 11},
    {"recent_total": 101},                          # more entities than exist
    {"baseline_total": 101},
    {"recent_matched": 51},
    {"baseline_matched": 91},
    {"mean_level": 4.5},
    {"lineage_found": 1.5},
    {"outcome_rate_matched": 2.0},
])
def test_facts_reject_impossible_numbers(bad):
    with pytest.raises(ValidationError):
        Facts(**{**GOOD_FACTS, **bad})


def test_lineage_window_must_run_forwards():
    with pytest.raises(ValidationError):
        Lineage(insight_id="X-1", source_table="t", filter="1=1",
                window={"start": "2026-12-20", "end": "2026-09-28"}, generated_by="x")
