"""The Trust report's rows. Every number below is made up to test the wording."""
from ips.trust import headline, notes

EMPTY = {"claims": {"status": "not measured", "why": "no runs"},
         "severity_agreement": {"status": "not measured", "why": "nothing labelled"},
         "people_agreement": {"status": "not measured", "why": "needs people"},
         "datasets": {}}


def dataset(role="unseen", ndcg=None, kept=0.95, repeat=None, second=None):
    ranking = {"status": "not measured", "why": "tiers not written yet"} if ndcg is None else {
        "status": "measured", "ips": {"ndcg_at_5": ndcg[0]},
        "frequency_only": {"ndcg_at_5": ndcg[1]}, "llm_only": {"ndcg_at_5": ndcg[2]}}
    return {"role": role, "status": "run", "complete": True, "insights": 12, "ranking": ranking,
            "weights": {"top3_kept_share": kept, "top3_same_without_factor": {"severity": False,
                                                                              "trend": True}},
            "early": {"status": "not measured", "why": "none"},
            "repeat": repeat or {"status": "not measured", "why": "not run"},
            "second_model": second or {"status": "not measured", "why": "not run"}}


def rows(summary):
    return {row["Question"]: row for row in headline(summary)}


def test_nothing_measured_says_so_and_never_invents_a_result():
    found = rows(EMPTY)
    assert len(found) == 11
    assert {row["Status"] for row in found.values()} == {"not measured"}


def test_a_target_is_met_only_when_every_measured_dataset_meets_it():
    found = rows({**EMPTY, "datasets": {"one": dataset(ndcg=(0.95, 0.5, 0.6)),
                                        "two": dataset(ndcg=(0.80, 0.85, 0.6))}})
    assert found["Good ranking?"]["Status"] == "not met"
    assert "one 0.95" in found["Good ranking?"]["Measured"]
    assert found["Better than simple methods?"]["Status"] == "not met"  # two loses to counting
    assert found["Weights fragile?"]["Status"] == "met"


def test_fewer_than_five_repeats_is_partial_never_met():
    repeat = {"status": "partial", "runs": 2, "label_agreement": 1.0, "max_score_change": 0.0,
              "same_top3": True, "seconds": [10, 11], "calls": [12, 12], "tokens": [9, 9],
              "cost_usd_at_list_price": [0.01, 0.01]}
    found = rows({**EMPTY, "datasets": {"one": dataset(repeat=repeat)}})
    assert found["Consistent?"]["Status"] == "partial"
    assert "2 of 5 runs" in found["Consistent?"]["Measured"]


def test_claim_catching_needs_every_planted_claim():
    claims = {"status": "measured", "precision": 1.0, "recall": 0.9, "planted": 10,
              "caught": ["a"] * 9, "missed": ["b"], "false_alarms": []}
    assert rows({**EMPTY, "claims": claims})["Catches false claims?"]["Status"] == "not met"


def test_one_saved_repeat_is_partial_with_nothing_to_compare():
    repeat = {"status": "partial", "runs": 1, "seconds": [58.4], "calls": [14], "tokens": [9],
              "cost_usd_at_list_price": [0.0065]}
    found = rows({**EMPTY, "datasets": {"one": dataset(repeat=repeat)}})
    assert found["Consistent?"]["Status"] == "partial"
    assert "1 of 5 runs" in found["Consistent?"]["Measured"]
    assert found["Practical?"]["Status"] == "reported"
    assert "1 fresh run" in found["Practical?"]["Measured"]


def test_notes_say_what_was_left_out_and_follow_the_saved_results():
    build = {name: dataset(role="build") for name in ("telecom", "automotive", "retail")}
    empty = {**EMPTY, "datasets": {**build, "realestate": dataset(),
                                   "complaints": {"role": "public", "status": "not run"}}}
    said = " ".join(notes(empty))
    assert "complaints were not loaded" in said
    assert "left blank on purpose: telecom, automotive and retail." in said
    assert "sheet for realestate is not filled in" in said
    assert "message sheet is not filled in" in said

    rated = {**empty, "severity_agreement": {"status": "measured", "labelled": 40},
             "datasets": {**empty["datasets"], "realestate": dataset(ndcg=(0.9, 0.5, 0.6))}}
    said = " ".join(notes(rated))
    assert "One person rated the priorities for realestate" in said
    assert "One person labelled 40 messages" in said
    assert "not filled in" not in said
