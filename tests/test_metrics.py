"""The evaluation measures, checked against values worked by hand."""
import json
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


def test_repeat_runs_report_how_far_apart_they_are(tmp_path, monkeypatch):
    """Two made-up fresh runs: one label and one score move, and one insight changes band."""
    def run(level, score, band):
        first = {"insight_id": "a", "lane": "problem", "duplicate_of": None, "score": score,
                 "band": band, "labels": {"m1": level, "m2": 1}}
        second = {**first, "insight_id": "b", "score": 20.0, "band": "Monitor", "labels": {"m1": 0}}
        return {"seconds": 1, "calls": 1, "tokens": 1, "cost_usd_at_list_price": 0,
                "insights": [first, second]}

    (tmp_path / "repeat").mkdir()
    for number, made in enumerate((run(2, 46.0, "Plan"), run(3, 42.0, "Monitor")), start=1):
        (tmp_path / "repeat" / f"x-{number}.json").write_text(json.dumps(made), encoding="utf-8")
    folder = Path(__file__).resolve().parents[1] / "eval"
    monkeypatch.syspath_prepend(str(folder))  # run.py imports metrics.py beside it
    measure = runpy.run_path(str(folder / "run.py"))["repeat_measure"]
    measure.__globals__["RESULTS"] = tmp_path
    found = measure("x")
    assert (found["labels_compared"], found["labels_differ_by_one_level"],
            found["labels_differ_by_more"]) == (3, 1, 0)
    assert (found["max_score_change"], found["insights_moved_over_2"],
            found["insights_changed_band"], found["insights_compared"]) == (4.0, 1, 1, 2)
