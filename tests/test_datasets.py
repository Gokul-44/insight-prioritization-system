"""Every planted pattern must behave as intended, in all three build datasets.

This checks behaviours only. It says nothing about whether the overall order is right:
that is for the evaluation, against priorities written by a person.
"""
import json
import runpy
import sqlite3

import pytest

from fake_llm import FakeClient
from ips.config import load_llm_config, load_rubric
from ips import pipeline
from ips.pipeline import ROOT, load_profile, run
from ips.severity import Labeler, LabelStore

# name: prefix, safety, duplicate pair, off claim, false claim, tiny, falling, rising, praise
PLANTED = {
    "telecom": ("TEL", "04", ("02", "10"), "09", "08", "06", "07", "01", "05"),
    "automotive": ("AUT", "04", ("01", "10"), "08", "09", "06", "07", "01", "05"),
    "retail": ("RET", "04", ("02", "10"), "08", "09", "06", "07", "01", "05"),
}
DANGER = ("burn", "smoke", "smoking", "spark", "flame", "shock", "brake", "braking",
          "scorch", "melted", "too hot", "so hot")


class DangerWords(FakeClient):
    """Stands in for the model: a message naming a danger is level 4."""

    def ask(self, provider, purpose, system, user, schema):
        for word in DANGER:
            user = user.replace(word, "fire")
        return super().ask(provider, purpose, system, user, schema)


def builder(name):
    return runpy.run_path(str(ROOT / "data" / "generators" / f"{name}.py"))["build"]


@pytest.fixture(scope="module", params=PLANTED)
def planted(request, tmp_path_factory):
    name = request.param
    folder = tmp_path_factory.mktemp(name)
    builder(name)(folder / "set.db", inputs_folder=folder)
    labeler = Labeler(DangerWords(), LabelStore(folder / "answers.jsonl"), load_rubric(),
                      load_llm_config())
    return name, folder, run(name, db=folder / "set.db", labeler=labeler, ranges=False)


def test_committed_inputs_match_the_generator(planted):
    name, folder, _ = planted
    for written in folder.rglob("*"):
        if written.suffix in (".json", ".yaml"):
            committed = ROOT / "data" / written.parent.name / written.name
            assert committed.read_text(encoding="utf-8") == written.read_text(encoding="utf-8")


def test_planted_patterns_behave(planted):
    name, _, outcome = planted
    prefix, safety, pair, off, false, tiny, falling, rising, praise = PLANTED[name]

    def item(number):
        return outcome.get(f"{prefix}-{number}")

    assert len(outcome.scored) == 12
    assert not [s.evidence.problem for s in outcome.scored if s.evidence.problem]

    assert item(safety).result.floored and item(safety).result.score >= 70
    first, second = (item(n) for n in pair)
    assert (first.duplicate_of == second.insight.insight_id
            or second.duplicate_of == first.insight.insight_id)
    assert first.rank == second.rank
    assert item(off).claims.status == "inaccurate"
    assert item(false).claims.status == "contradicted"
    assert item(false).result.lane == "verify_first" and item(false).result.score <= 25
    assert item(tiny).result.factors.trend is None
    assert item(falling).result.factors.trend < 40
    assert item(rising).result.factors.trend > 60
    assert item(praise).result.lane == "positive"


def test_no_dataset_needs_engine_changes(planted):
    name, _, _ = planted
    profile = load_profile(name)
    assert profile.notice.startswith("Synthetic") and profile.noun != "entities"


def test_the_unseen_industry_matches_what_was_promised_before_the_freeze(tmp_path):
    """eval/unseen_spec.md, committed before the tag: sizes, noise and claim errors."""
    build = runpy.run_path(str(pipeline.ROOT / "data" / "generators" / "realestate.py"))
    database, inputs = tmp_path / "realestate.db", tmp_path / "inputs"
    build["build"](database, inputs_folder=inputs)
    with sqlite3.connect(database) as db:
        assert db.execute("SELECT COUNT(*) FROM bookings").fetchone()[0] == 2500
        assert db.execute("SELECT COUNT(*) FROM call_notes").fetchone()[0] == 6000
        columns = [row[1] for row in db.execute("PRAGMA table_info(call_notes)")]
        notes = db.execute("SELECT topic, note FROM call_notes").fetchall()
    assert "rating" not in columns
    parking = [topic for topic, note in notes if "Visitor parking is always full" in note]
    assert 0.02 < sum(topic != "parking" for topic in parking) / len(parking) < 0.2
    insights = json.loads((inputs / "insights" / "realestate.json").read_text(encoding="utf-8"))
    assert 8 <= len(insights) <= 12
    again = tmp_path / "again.db"
    build["build"](again)
    with sqlite3.connect(again) as db:
        assert db.execute("SELECT topic, note FROM call_notes").fetchall() == notes
