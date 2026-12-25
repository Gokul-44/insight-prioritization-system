"""The first dataset from start to finish: generate, then score from real SQL."""
import runpy
import sqlite3

import pytest

from ips.cli import main
from ips.contracts import Output, Weights
from ips.pipeline import ROOT, load_profile, run, with_profile_weights

NAME = "telecom"


@pytest.fixture(scope="module")
def db(tmp_path_factory):
    path = tmp_path_factory.mktemp("data") / "set.db"
    runpy.run_path(str(ROOT / "data" / "generators" / f"{NAME}.py"))["build"](path)
    return path


def dump(path):
    connection = sqlite3.connect(path)
    lines = list(connection.iterdump())
    connection.close()
    return lines


def test_generator_gives_the_same_data_every_time(db, tmp_path):
    again = tmp_path / "again.db"
    runpy.run_path(str(ROOT / "data" / "generators" / f"{NAME}.py"))["build"](again)
    assert dump(again) == dump(db)


def test_every_insight_is_traced_and_scored(db):
    scored = run(NAME, db=db, ranges=False).scored
    assert len(scored) == 12
    for item in scored:
        assert item.evidence.problem is None, item.evidence.problem
        assert item.evidence.facts.matched_entities > 0
        assert 0 <= item.result.score <= 100


def test_two_runs_give_the_same_result(db):
    assert run(NAME, db=db) == run(NAME, db=db)


def test_without_a_model_severity_comes_from_ratings(db):
    for item in run(NAME, db=db, ranges=False).scored:
        assert set(item.severity.sources) == {"rating"}
        assert item.severity.read == min(25, item.severity.total)
        if item.claims.status != "contradicted":
            assert item.result.lane == item.insight.polarity


def test_read_all_reads_every_record(db):
    item = run(NAME, db=db, read_all=("TEL-02",), ranges=False).get("TEL-02")
    assert item.severity.read == item.severity.total > 25


def test_model_labels_drive_the_safety_floor(db, tmp_path):
    from fake_llm import FakeClient

    from ips.config import load_llm_config, load_rubric
    from ips.severity import Labeler, LabelStore

    class BurnsAreSerious(FakeClient):
        def ask(self, provider, purpose, system, user, schema):
            return super().ask(provider, purpose, system,
                               user.replace("burn", "fire").replace("melted", "fire")
                               .replace("hot", "fire"), schema)

    labeler = Labeler(BurnsAreSerious(), LabelStore(tmp_path / "l.jsonl"), load_rubric(),
                      load_llm_config())
    routers = run(NAME, db=db, labeler=labeler, ranges=False).get("TEL-04")
    assert routers.result.floored and routers.result.score >= 70
    assert "safety" in routers.reason


def test_each_insight_has_a_plain_reason(db):
    for item in run(NAME, db=db, ranges=False).scored:
        assert item.reason.endswith(".")
        assert "customers affected" in item.reason or item.reason.startswith("1 customer affected")


def test_score_command_prints_table_and_sql(db, capsys):
    main(["score", NAME, "--db", str(db)])
    out = capsys.readouterr().out
    assert "estimated from star ratings" in out and "Problems" in out

    main(["score", NAME, "--db", str(db), "--sql", "TEL-01"])
    out = capsys.readouterr().out
    assert "SELECT" in out and ":start" in out


def test_profile_can_set_its_own_weights(cfg):
    profile = load_profile(NAME)
    assert with_profile_weights(cfg, profile) == cfg
    own = Weights(severity=0.4, impact=0.2, frequency=0.2, trend=0.2)
    changed = with_profile_weights(cfg, profile.model_copy(update={"weights": own}))
    assert changed.weights == own and cfg.weights != own


def test_unknown_dataset_name_is_refused():
    with pytest.raises(ValueError):
        run("../secrets")


def test_output_follows_the_contract(db, tmp_path):
    import json

    main(["score", NAME, "--db", str(db), "--json", str(tmp_path / "out.json")])
    items = json.loads((tmp_path / "out.json").read_text(encoding="utf-8"))
    assert len(items) == 12
    for item in items:
        Output(**item)
        assert item["score_low"] <= item["score_high"]
        assert item["evidence"]["sql_ids"] and item["run_id"].startswith(NAME)
