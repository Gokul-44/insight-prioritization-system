"""Facts computed by SQL from a tiny database whose right answers are worked by hand.

As of 2026-12-20 the recent window starts 11-23 and the baseline window starts 09-28.
"""
import sqlite3
from datetime import date, timedelta

import pytest

from ips.config import load_config
from ips.contracts import IndustryProfile, Insight, Lineage
from ips.facts import Source
from ips.score import score

PROFILE = IndustryProfile(
    name="test", currency="XXX", bad_outcome="left",
    concepts={
        "record_id": "messages.id", "event_time": "messages.day", "text": "messages.note",
        "entity_id": "people.person", "value": "people.worth",
        "outcome": "people.status", "outcome_time": "people.left_on",
    },
)
INSIGHT = Insight(insight_id="X-1", title="t", summary="s", polarity="problem")

PEOPLE = [  # person, worth, status, left_on
    (1, 100, "left", "2026-12-21"),    # after the scoring date: not counted
    (2, 100, "left", "2026-10-15"),    # after their first record: counted
    (3, 100, "left", "2026-11-01"),    # before their first record: not counted
    (4, 300, "left", "2026-12-02"),    # counted
    (5, 999999, "left", "2026-12-01"),  # no feedback inside the 84 days
    (6, 5, "here", None),
]
MESSAGES = [  # id, person, day, category
    (1, 1, "2026-12-20", "a"),
    (2, 1, "2026-12-19", "a"),
    (3, 2, "2026-11-23", "a"),  # first day of the recent window
    (4, 3, "2026-11-22", "a"),  # last day of the baseline window
    (5, 4, "2026-09-28", "b"),  # first day of the baseline window
    (6, 5, "2026-09-27", "a"),  # one day too old
    (7, 6, "2026-06-22", "b"),  # where history starts
    (8, 2, "2026-10-01", "b"),
    (9, 4, "2026-12-01", "b"),
]


def build(path, people=PEOPLE, messages=MESSAGES):
    connection = sqlite3.connect(path)
    connection.executescript("""
        CREATE TABLE people (person INTEGER, worth REAL, status TEXT, left_on TEXT);
        CREATE TABLE messages (id INTEGER, person INTEGER, day TEXT, note TEXT, category TEXT);
    """)
    connection.executemany("INSERT INTO people VALUES (?, ?, ?, ?)", people)
    connection.executemany(
        "INSERT INTO messages VALUES (?, ?, ?, 'words', ?)", messages)
    connection.commit()
    connection.close()
    return path


def lineage(filter="category = 'a'", **changes):
    fields = dict(insight_id="X-1", source_table="messages", filter=filter,
                  window={"start": "2026-09-28", "end": "2026-12-20"}, generated_by="test")
    return Lineage(**{**fields, **changes})


@pytest.fixture
def db(tmp_path):
    return build(tmp_path / "facts.db")


def gather(db, line=None, **kwargs):
    return Source(db, PROFILE, **kwargs).facts_for(INSIGHT, line or lineage())


def test_counts_are_distinct_entities_per_window(db):
    facts = gather(db).facts
    assert (facts.total_entities, facts.matched_entities) == (4, 3)
    assert (facts.recent_matched, facts.recent_total) == (2, 3)
    assert (facts.baseline_matched, facts.baseline_total) == (1, 3)
    assert facts.history_days == 181


def test_repeat_messages_from_one_person_change_nothing(tmp_path):
    repeats = [(100 + i, 1, "2026-12-18", "a") for i in range(50)]
    noisy = build(tmp_path / "noisy.db", messages=MESSAGES + repeats)
    plain = build(tmp_path / "plain.db")
    assert gather(noisy).facts == gather(plain).facts


def test_value_ratio_caps_at_99th_percentile(db):
    # values 100, 100, 100, 300: the cap is 294, so the mean of all four is 148.5
    assert gather(db).facts.value_ratio == pytest.approx(100 / 148.5)


def test_currency_changes_nothing(tmp_path):
    converted = [(p, worth * 83.2, status, left) for p, worth, status, left in PEOPLE]
    other = build(tmp_path / "converted.db", people=converted)
    plain = build(tmp_path / "plain.db")
    assert gather(other).facts.value_ratio == pytest.approx(gather(plain).facts.value_ratio)


def test_every_entity_has_the_same_outcome_clock(db):
    facts = gather(db).facts
    assert facts.outcome_rate_matched == pytest.approx(1 / 3)  # person 2 of 1, 2, 3
    assert facts.outcome_rate_other == pytest.approx(1.0)      # person 4


def test_as_of_hides_later_records(db):
    found = gather(db, as_of=date(2026, 11, 22))
    assert found.facts.matched_entities == 2  # persons 3 and 5
    assert max(found.record_ids) == 6


def test_evidence_lists_records_and_the_exact_query(db):
    found = gather(db)
    assert found.record_ids == [1, 2, 3, 4]
    assert "category = 'a'" in found.query
    assert found.params == {"start": "2026-09-28", "after": "2026-12-21"}


def test_join_in_lineage(db):
    line = lineage("category = 'a' AND people.worth > 50",
                   joins=[{"table": "people", "on": "messages.person = people.person"}])
    assert gather(db, line).facts.matched_entities == 3


def test_referenced_records_that_exist_are_counted(db):
    assert gather(db, lineage(record_ids=[1, 3, 999])).facts.lineage_found == pytest.approx(2 / 3)


@pytest.mark.parametrize("line", [
    lineage("category = 'a'; DROP TABLE messages"),
    lineage("no_such_column = 1"),
    lineage(source_table="people"),
])
def test_bad_lineage_is_untraceable(db, line):
    found = gather(db, line)
    assert found.facts.lineage_found == 0 and found.facts.matched_entities == 0
    assert found.problem


def test_missing_lineage_is_untraceable(db):
    found = Source(db, PROFILE).facts_for(INSIGHT, None)
    assert found.facts.lineage_found == 0 and found.problem == "no lineage given"


def test_claims_are_not_checked_yet(db):
    assert gather(db).facts.claim_status == "uncheckable"


def test_missing_concepts_leave_factors_empty(db):
    bare = PROFILE.model_copy(update={"concepts": {
        name: column for name, column in PROFILE.concepts.items()
        if name not in ("value", "outcome", "outcome_time")}})
    facts = Source(db, bare).facts_for(INSIGHT, lineage()).facts
    assert facts.value_ratio is None and facts.outcome_rate_matched is None


def test_data_without_customers_money_or_ratings_is_still_scored(tmp_path):
    """Each message is its own entity, as with public complaints."""
    path = tmp_path / "bare.db"
    db = sqlite3.connect(path)
    db.execute("CREATE TABLE notes (note_id INTEGER PRIMARY KEY, written_on TEXT, "
               "words TEXT, topic TEXT)")
    start = date(2026, 9, 1)
    db.executemany("INSERT INTO notes VALUES (?, ?, ?, ?)",
                   [(i, (start + timedelta(days=i % 100)).isoformat(), f"message {i}",
                     "fees" if i % 4 == 0 else "other") for i in range(1, 401)])
    db.commit()
    db.close()
    profile = IndustryProfile(name="bare", currency="", concepts={
        "record_id": "notes.note_id", "entity_id": "notes.note_id",
        "event_time": "notes.written_on", "text": "notes.words"})
    line = Lineage(insight_id="B1", source_table="notes", filter="topic = 'fees'",
                   window={"start": "2026-09-01", "end": "2026-12-09"}, generated_by="test")
    insight = Insight(insight_id="B1", title="Fees", summary="Fees.", polarity="problem")
    found = Source(path, profile).facts_for(insight, line)
    result = score(found.facts, load_config())
    assert found.facts.matched_entities > 0
    assert found.facts.value_ratio is None and found.facts.outcome_rate_matched is None
    assert result.factors.impact is None and result.factors.frequency is not None
