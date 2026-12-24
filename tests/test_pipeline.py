"""The first dataset from start to finish: generate, then score from real SQL."""
import runpy
import sqlite3

import pytest

from ips.cli import main
from ips.contracts import Weights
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
    scored = run(NAME, db=db).scored
    assert len(scored) == 7
    for item in scored:
        assert item.evidence.problem is None, item.evidence.problem
        assert item.evidence.facts.matched_entities > 0
        assert 0 <= item.result.score <= 100


def test_two_runs_give_the_same_result(db):
    assert run(NAME, db=db) == run(NAME, db=db)


def test_without_severity_labels_everything_needs_verifying(db):
    assert {item.result.lane for item in run(NAME, db=db).scored} == {"verify_first"}


def test_score_command_prints_table_and_sql(db, capsys):
    main(["score", NAME, "--db", str(db)])
    out = capsys.readouterr().out
    assert "No severity labels yet" in out and "Verify first" in out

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
