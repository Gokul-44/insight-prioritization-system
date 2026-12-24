"""The evaluation measures, checked against values worked by hand."""
import runpy
from pathlib import Path

import pytest

M = runpy.run_path(str(Path(__file__).resolve().parents[1] / "eval" / "metrics.py"))


def test_ndcg_is_1_for_the_best_order_and_less_for_a_worse_one():
    tiers = {"a": 1, "b": 2, "c": 3, "d": 4}
    assert M["ndcg"](["a", "b", "c", "d"], tiers) == pytest.approx(1.0)
    # gains 0,3 at places 1,2: (0 + 3/log2(3)) / (3 + 0)
    assert M["ndcg"](["d", "a"], {"a": 1, "d": 4}) == pytest.approx(0.6309, abs=1e-4)


def test_ndcg_has_no_value_when_nothing_matters():
    assert M["ndcg"](["a", "b"], {"a": 4, "b": 4}) is None


def test_kendall_tau_b_handles_ties_in_the_tiers():
    assert M["kendall_tau_b"](["a", "b", "c"], {"a": 1, "b": 2, "c": 3}) == pytest.approx(1.0)
    assert M["kendall_tau_b"](["c", "b", "a"], {"a": 1, "b": 2, "c": 3}) == pytest.approx(-1.0)
    # one tied pair: 2 agreeing pairs / sqrt(3 * 2)
    assert M["kendall_tau_b"](["a", "b", "c"], {"a": 1, "b": 1, "c": 2}) == pytest.approx(0.8165, abs=1e-4)


def test_weighted_kappa_is_1_for_full_agreement_and_0_for_chance():
    assert M["weighted_kappa"]([0, 1, 2, 3, 4], [0, 1, 2, 3, 4]) == pytest.approx(1.0)
    assert M["weighted_kappa"]([0, 0, 4, 4], [0, 4, 0, 4]) == pytest.approx(0.0)


def test_kappa_counts_a_near_miss_as_better_than_a_far_one():
    truth = [0, 1, 2, 3, 4]
    near = M["weighted_kappa"](truth, [1, 1, 2, 3, 4])
    far = M["weighted_kappa"](truth, [4, 1, 2, 3, 4])
    assert near > far


def test_precision_and_recall_of_flagged_claims():
    found = M["precision_recall"](flagged={"a", "b"}, planted={"b", "c", "d"})
    assert found == {"precision": 0.5, "recall": pytest.approx(1 / 3),
                     "caught": ["b"], "missed": ["c", "d"], "false_alarms": ["a"]}
