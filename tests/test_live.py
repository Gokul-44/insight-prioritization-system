"""The app is live: edits from outside change scores, and every run leaves a record."""
import json
import runpy
import sqlite3

import pytest

from ips import pipeline
from ips.cli import main
from ips.history import history
from ips.lab import add_feedback, changes, new_insight
from ips.pipeline import ROOT, load_inputs, outputs, run
from ips.telemetry import output_hash, read_records


@pytest.fixture
def db(tmp_path):
    path = tmp_path / "set.db"
    runpy.run_path(str(ROOT / "data" / "generators" / "telecom.py"))["build"](path)
    return path


def scores(db, **kwargs):
    return run("telecom", db=db, ranges=False, **kwargs)


def test_an_outside_edit_changes_a_score(db):
    before = scores(db).get("TEL-07")
    added = add_feedback("telecom", "TEL-07", 300, db=db)
    after = scores(db).get("TEL-07")
    assert added == 300
    assert after.evidence.facts.matched_entities == before.evidence.facts.matched_entities + 300
    assert after.result.factors.trend > before.result.factors.trend
    assert after.result.score > before.result.score


def test_added_complaints_can_carry_their_own_words(db):
    add_feedback("telecom", "TEL-04", 3, db=db, text="The router started smoking")
    connection = sqlite3.connect(db)
    found = connection.execute(
        "SELECT count(*) FROM interactions WHERE text = 'The router started smoking' "
        "AND category = 'router_overheating' AND created_on = '2026-12-20'").fetchone()[0]
    connection.close()
    assert found == 3


def test_adding_more_than_possible_stops_at_what_is_possible(db):
    assert add_feedback("telecom", "TEL-04", 10**6, db=db) < 5000


def test_add_command(db, capsys):
    main(["add", "telecom", "TEL-07", "--count", "25", "--db", str(db)])
    out = capsys.readouterr().out
    assert "Added 25" in out and "->" in out


def test_saved_answers_give_the_same_output_hash(db):
    first, second = scores(db), scores(db)
    assert first.run_id != second.run_id
    assert output_hash(outputs(first)) == output_hash(outputs(second))
    add_feedback("telecom", "TEL-07", 50, db=db)
    assert output_hash(outputs(scores(db))) != output_hash(outputs(first))


def test_each_run_leaves_a_record(db):
    outcome = run("telecom", db=db, ranges=False, record=True)
    record = read_records(pipeline.RUNS, 1)[0]
    assert record["run_id"] == outcome.run_id
    assert record["inputs"]["database"] and record["inputs"]["insights"]
    assert record["output_hash"] == output_hash(outputs(outcome))
    assert record["sql"] and all(q["ms"] >= 0 for q in record["sql"])
    assert record["label_sources"] == {"rating": sum(s.severity.read for s in outcome.scored)}
    assert "key" not in json.dumps(record).lower()


def test_past_weeks_use_only_what_was_known_then(db, tmp_path):
    from datetime import date

    then = date(2026, 11, 15)
    cut = tmp_path / "cut.db"
    cut.write_bytes(db.read_bytes())
    connection = sqlite3.connect(cut)
    connection.execute("DELETE FROM interactions WHERE created_on > ?", (then.isoformat(),))
    connection.execute("UPDATE customers SET status = 'active', churned_on = NULL "
                       "WHERE churned_on > ?", (then.isoformat(),))
    connection.commit()
    connection.close()

    def seen(path):
        return [(s.insight.insight_id, s.evidence.facts, s.result.score)
                for s in scores(path, as_of=then).scored]

    assert seen(db) == seen(cut)


def test_adding_an_insight_leaves_other_scores_unchanged(db):
    before = scores(db)
    insights, lineage = load_inputs("telecom")
    added, line = new_insight("telecom", "NEW-01", "Plan questions", "problem",
                              "category = 'general'", db=db)
    after = scores(db, inputs=(insights + [added], {**lineage, "NEW-01": line}))
    assert after.get("NEW-01").evidence.facts.matched_entities > 0
    for item in before.scored:
        assert after.get(item.insight.insight_id).result.score == item.result.score


def test_an_unsafe_or_broken_condition_is_refused(db):
    for condition in ("1=1; DROP TABLE customers", "no_such_column = 1", "   "):
        with pytest.raises(ValueError):
            new_insight("telecom", "NEW-01", "Bad", "problem", condition, db=db)


def test_what_changed_names_the_factors_that_moved(db):
    before = scores(db)
    add_feedback("telecom", "TEL-07", 300, db=db)
    row = next(r for r in changes(before, scores(db)) if r["insight_id"] == "TEL-07")
    assert row["score_after"] > row["score_before"]
    assert row["affected_after"] == row["affected_before"] + 300
    assert "trend" in row["moved"]


def test_history_shows_each_week_as_it_looked_then(db):
    rows = history("telecom", db=db, weeks=4)
    weeks = sorted({r["week"] for r in rows})
    assert len(weeks) == 4 and weeks[-1] == scores(db).as_of
    last = [r for r in rows if r["week"] == weeks[-1]]
    assert sorted(r["position"] for r in last) == list(range(1, len(last) + 1))
    assert sorted(r["position_by_count"] for r in last) == list(range(1, len(last) + 1))
    top = min(last, key=lambda r: r["position_by_count"])
    assert top["affected"] == max(r["affected"] for r in last)


def test_adding_complaints_works_with_text_ids_and_no_entity_table(tmp_path, monkeypatch):
    from ips.contracts import IndustryProfile, Lineage

    path = tmp_path / "text.db"
    connection = sqlite3.connect(path)
    connection.execute("CREATE TABLE notes (ref TEXT PRIMARY KEY, noted_on TEXT, note TEXT, "
                       "topic TEXT)")
    connection.executemany("INSERT INTO notes VALUES (?,?,?,?)", [
        (f"A-{n}", "2026-11-02", f"cold room {n}", "heat") for n in range(1, 21)])
    connection.commit()
    connection.close()
    profile = IndustryProfile(name="text", currency="USD", concepts={
        "record_id": "notes.ref", "entity_id": "notes.ref", "event_time": "notes.noted_on",
        "text": "notes.note"})
    line = Lineage(insight_id="X-1", source_table="notes", filter="topic = 'heat'",
                   window={"start": "2026-09-01", "end": "2026-11-02"}, generated_by="test")
    monkeypatch.setattr(pipeline, "load_profile", lambda name: profile)
    monkeypatch.setattr(pipeline, "load_inputs", lambda name: ([], {"X-1": line}))
    assert add_feedback("text", "X-1", 5, db=path) == 5
    connection = sqlite3.connect(path)
    assert connection.execute("SELECT count(DISTINCT ref) FROM notes").fetchone()[0] == 25
    connection.close()
