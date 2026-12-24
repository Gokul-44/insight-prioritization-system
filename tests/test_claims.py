"""Claim checks: what the insight says against what the data says."""
import pytest

from ips.claims import Actuals, check, extract_claims, judge
from ips.config import load_config
from ips.contracts import Claim, Insight

CFG = load_config().claim_check


@pytest.mark.parametrize("metric, claimed, actual, status", [
    ("distinct_entities", 100, 100, "verified"),
    ("distinct_entities", 118, 100, "verified"),      # within 20%
    ("distinct_entities", 6, 4, "verified"),          # within 2, a small count
    ("distinct_entities", 160, 100, "inaccurate"),    # overstated under 2x
    ("distinct_entities", 201, 100, "contradicted"),  # overstated over 2x
    ("distinct_entities", 80, 180, "inaccurate"),     # understated, however far
    ("distinct_entities", 5, 0, "contradicted"),      # nothing there at all
    ("share", 0.20, 0.19, "verified"),
    ("share", 0.50, 0.10, "contradicted"),
    ("share", 0.02, 0.10, "inaccurate"),
    ("growth_ratio", 2.0, 1.8, "verified"),
    ("growth_ratio", 3.0, 1.2, "contradicted"),       # overstated over 2x
    ("growth_ratio", 2.0, 0.6, "contradicted"),       # says up, data says down
    ("growth_ratio", 0.5, 1.6, "contradicted"),       # says down, data says up
    ("growth_ratio", 1.3, 3.0, "inaccurate"),         # understated growth
    ("growth_ratio", 0.2, 0.6, "contradicted"),       # fall overstated over 2x
    ("growth_ratio", 0.4, 0.6, "inaccurate"),
    ("growth_ratio", 1.05, 0.95, "verified"),         # both roughly flat
])
def test_one_claim(metric, claimed, actual, status):
    assert judge(Claim(metric=metric, value=claimed), actual, CFG) == status


def actuals(**changes):
    return Actuals(**{**dict(distinct_entities=100, share=0.1, growth_ratio=1.0), **changes})


def claims(*pairs):
    return [Claim(metric=metric, value=value) for metric, value in pairs]


def test_the_worst_claim_wins():
    found = check(claims(("distinct_entities", 100), ("share", 0.5)), actuals(), CFG)
    assert found.status == "contradicted"
    assert [row.status for row in found.rows] == ["verified", "contradicted"]


def test_no_claim_or_no_way_to_check_is_uncheckable():
    assert check([], actuals(), CFG).status == "uncheckable"
    assert check(claims(("growth_ratio", 2)), actuals(growth_ratio=None), CFG).status \
        == "uncheckable"
    assert check(claims(("distinct_entities", 100)), None, CFG).status == "uncheckable"


def test_an_uncheckable_claim_does_not_hide_a_checked_one():
    found = check(claims(("growth_ratio", 2), ("distinct_entities", 500)),
                  actuals(growth_ratio=None), CFG)
    assert found.status == "contradicted"


class Extractor:
    """Stands in for the labeller: returns fixed claims for any text."""

    def __init__(self, found):
        self.found = found

    class cfg:
        prompt_version = "p1"

    def ask_each(self, kind, texts, system, list_name, value_name, schema):
        return {item: (self.found, "live") for item in texts}


def insight(summary, **changes):
    return Insight(insight_id="X-1", title="Failures", summary=summary, polarity="problem",
                   **changes)


def test_claims_are_read_from_prose_only_if_the_number_is_there():
    model = Extractor([{"metric": "distinct_entities", "value": 120},
                       {"metric": "growth_ratio", "value": 3}])  # 3 was never written
    found = extract_claims([insight("About 1,200 sent messages; 120 customers cannot log in.")],
                           model)
    assert found == {"X-1": claims(("distinct_entities", 120))}


def test_percentages_and_doubling_count_as_written():
    model = Extractor([{"metric": "share", "value": 0.18},
                       {"metric": "growth_ratio", "value": 2}])
    found = extract_claims([insight("18% of customers are hit and complaints doubled.")], model)
    assert found["X-1"] == claims(("share", 0.18), ("growth_ratio", 2))


def test_insights_that_state_claims_are_left_alone():
    given = insight("5 customers", claims=[{"metric": "distinct_entities", "value": 5}])
    assert extract_claims([given], Extractor([])) == {}
