"""The mapper proposes which columns mean what; SQL checks and a person decide."""
import runpy
import sqlite3

import pytest
import yaml

from ips.contracts import IndustryProfile
from ips.llm import LLMError
from ips.mapper import checks, guess, inspect, propose, save, usable
from ips.pipeline import ROOT, load_profile

BUILT = ("telecom", "automotive", "retail")


@pytest.fixture(scope="module")
def built(tmp_path_factory):
    folder = tmp_path_factory.mktemp("built")
    for name in BUILT:
        path = ROOT / "data" / "generators" / f"{name}.py"
        runpy.run_path(str(path))["build"](folder / f"{name}.db")
    return folder


@pytest.fixture
def library(tmp_path):
    """A domain that no generator or profile in this repository knows about."""
    path = tmp_path / "lib.db"
    connection = sqlite3.connect(path)
    connection.executescript("""
        CREATE TABLE members (member_id INTEGER PRIMARY KEY, yearly_fee INTEGER,
                              status TEXT, cancelled_on TEXT);
        CREATE TABLE notes (note_id INTEGER PRIMARY KEY, member_id INTEGER, noted_on TEXT,
                            stars INTEGER, note TEXT);
    """)
    connection.executemany("INSERT INTO members VALUES (?,?,?,?)", [
        (n, 40 + n, "cancelled" if n % 9 == 0 else "active",
         "2026-12-01" if n % 9 == 0 else None) for n in range(1, 91)])
    connection.executemany("INSERT INTO notes VALUES (?,?,?,?,?)", [
        (n, 1 + n % 90, f"2026-11-{1 + n % 28:02d}", 1 + n % 5,
         f"The reading room was too cold on visit number {n}") for n in range(1, 301)])
    connection.commit()
    connection.close()
    return path


def profile_from(proposal, name="lib"):
    return {"name": name, "currency": "USD", "concepts": proposal.concepts,
            "bad_outcome": proposal.bad_outcome}


@pytest.mark.parametrize("name", BUILT)
def test_name_rules_find_the_confirmed_columns(built, name):
    proposal = guess(inspect(built / f"{name}.db"))
    confirmed = load_profile(name)
    assert proposal.concepts == confirmed.concepts
    assert proposal.bad_outcome == confirmed.bad_outcome


def test_name_rules_work_on_a_new_domain(library):
    proposal = guess(inspect(library))
    assert proposal.concepts == {
        "record_id": "notes.note_id", "entity_id": "members.member_id",
        "event_time": "notes.noted_on", "text": "notes.note", "rating": "notes.stars",
        "value": "members.yearly_fee", "outcome": "members.status",
        "outcome_time": "members.cancelled_on"}
    assert proposal.bad_outcome == "cancelled" and proposal.noun == "members"
    assert usable(checks(library, profile_from(proposal)))


@pytest.mark.parametrize("name", BUILT)
def test_confirmed_profiles_pass_every_check(built, name):
    profile = load_profile(name).model_dump(exclude_none=True)
    results = checks(built / f"{name}.db", profile)
    assert usable(results), [r for r in results if not r.passed]
    assert all(r.passed for r in results)


@pytest.mark.parametrize("concept, column, about", [
    ("record_id", "notes.member_id", "record_id"),     # not unique
    ("event_time", "notes.note", "event_time"),        # not a date
    ("text", "notes.missing", "columns"),              # no such column
    ("rating", "members.yearly_fee", "rating"),        # outside 1 to 5
    ("value", "members.status", "value"),              # not a number
    ("entity_id", "members.yearly_fee", "columns"),    # feedback table has no such column
])
def test_a_wrong_mapping_is_caught(library, concept, column, about):
    profile = profile_from(guess(inspect(library)))
    profile["concepts"] = {**profile["concepts"], concept: column}
    failed = [r.name for r in checks(library, profile) if not r.passed]
    assert about in failed
    assert not usable(checks(library, profile))


def test_dates_without_dashes_are_refused(library):
    connection = sqlite3.connect(library)
    connection.execute("UPDATE notes SET noted_on = replace(noted_on, '-', '')")
    connection.commit()
    connection.close()
    proposal = guess(inspect(library))
    profile = profile_from(proposal)
    profile["concepts"]["event_time"] = "notes.noted_on"
    assert "event_time" in [r.name for r in checks(library, profile) if not r.passed]


def test_an_outcome_needs_a_bad_value(library):
    profile = profile_from(guess(inspect(library)))
    profile["bad_outcome"] = None
    assert not usable(checks(library, profile))


def test_a_column_name_cannot_smuggle_sql(library):
    profile = profile_from(guess(inspect(library)))
    profile["concepts"]["text"] = "notes.note FROM notes; DROP TABLE members --"
    assert not usable(checks(library, profile))
    assert sqlite3.connect(library).execute("SELECT count(*) FROM members").fetchone()[0] == 90


class Model:
    def __init__(self, answer=None, keys=("groq",)):
        self.answer, self.keys, self.asked = answer, list(keys), []

    def providers(self):
        return self.keys

    def ask(self, provider, purpose, system, user, schema):
        self.asked.append(user)
        if self.answer is None:
            raise LLMError("down")
        return self.answer, None


def test_the_model_proposal_is_used_when_its_columns_exist(library):
    answer = {concept: "" for concept in (
        "record_id", "entity_id", "event_time", "text", "rating", "value", "value_time",
        "outcome", "outcome_time")}
    answer.update(text="notes.note", value="members.nonsense", bad_outcome="", noun="readers")
    proposal = propose(inspect(library), Model(answer))
    assert proposal.source == "model" and proposal.noun == "readers"
    assert proposal.concepts["value"] == "members.yearly_fee"  # the nonsense one is dropped


@pytest.mark.parametrize("model", [Model(None), Model(None, keys=()), None])
def test_name_rules_stand_in_without_a_model(library, model):
    assert propose(inspect(library), model).source == "name rules"


def test_only_a_few_short_samples_are_sent(library):
    model = Model(None)
    propose(inspect(library), model)
    assert len(model.asked[0]) < 3000 and "visit number 299" not in model.asked[0]


def test_saving_records_who_confirmed(library, tmp_path):
    profile = profile_from(guess(inspect(library)))
    path = save(tmp_path, "lib", profile, "test confirmation")
    text = path.read_text(encoding="utf-8")
    assert text.startswith("# Mapping confirmed by: test confirmation")
    IndustryProfile(**yaml.safe_load(text))
    with pytest.raises(ValueError):
        save(tmp_path, "lib", profile, "   ")
