"""Severity labels: sampling, saved answers, the second safety check and fallbacks."""
import pytest

from fake_llm import FakeClient
from ips.config import load_llm_config, load_rubric
from ips.severity import Labeler, LabelStore, Record, sample, summarise


def records(*texts, rating=None):
    return [Record(id=i, entity=i, text=text, rating=rating) for i, text in enumerate(texts, 1)]


@pytest.fixture
def make(tmp_path):
    def build(client, fresh=False):
        return Labeler(client, LabelStore(tmp_path / "labels.jsonl"), load_rubric(),
                       load_llm_config(), fresh=fresh)
    return build


def test_sample_is_stable_and_does_not_depend_on_order():
    ids = list(range(1000))
    first = sample(ids, 25)
    assert len(first) == 25
    assert first == sample(list(reversed(ids)), 25)
    assert set(sample(ids, 10)) <= set(first)
    assert len(sample(ids, None)) == 1000


def test_summary_reads_a_sample_and_counts_it(make):
    items = records(*["app is slow"] * 40)
    found = summarise(items, "problem", make(FakeClient()), limit=25)
    assert (found.read, found.total) == (25, 40)
    assert found.mean_level == 2


def test_calls_hold_at_most_25_messages(make):
    client = FakeClient()
    summarise(records(*[f"slow {i}" for i in range(60)]), "problem", make(client), limit=None)
    assert [len(texts) for _, _, texts in client.asked] == [25, 25, 10]


def test_identical_messages_are_sent_once(make):
    client = FakeClient()
    summarise(records("slow", "slow", "stuck"), "problem", make(client), limit=25)
    assert sorted(client.asked[0][2]) == ["slow", "stuck"]


def test_saved_answers_are_reused(make):
    items = records("app is slow", "phone is stuck")
    first = summarise(items, "problem", make(FakeClient()), limit=25)
    client = FakeClient()
    second = summarise(items, "problem", make(client), limit=25)
    assert client.asked == []
    assert second.mean_level == first.mean_level
    assert second.sources == {"cached": 2}


def test_fresh_run_ignores_saved_answers(make):
    items = records("app is slow")
    summarise(items, "problem", make(FakeClient()), limit=25)
    client = FakeClient()
    found = summarise(items, "problem", make(client, fresh=True), limit=25)
    assert client.asked and found.sources == {"live": 1}


def test_level_four_counts_only_after_a_second_check(make):
    items = records("router caught fire", "router caught fire again", "fire in the socket")
    confirmed = summarise(items, "problem", make(FakeClient()), limit=25)
    assert confirmed.critical_entities == 3 and confirmed.mean_level == 4


def test_unconfirmed_level_four_counts_as_three(make):
    items = records("my phone is on fire sale", "fire", "fire!")
    found = summarise(items, "problem", make(FakeClient(confirm=False)), limit=25)
    assert found.critical_entities == 0 and found.mean_level == 3
    assert found.unconfirmed == 3


def test_positive_insights_need_no_safety_check(make):
    client = FakeClient()
    found = summarise(records("fire sale, amazing"), "positive", make(client), limit=25)
    assert found.mean_level == 4 and found.critical_entities == 0
    assert [purpose for _, purpose, _ in client.asked] == ["severity"]


def test_second_provider_is_used_when_the_first_fails(make):
    client = FakeClient(keys=("groq", "openrouter"), fail=("groq",))
    found = summarise(records("slow"), "problem", make(client), limit=25)
    assert client.asked[0][0] == "openrouter" and found.sources == {"live": 1}


def test_saved_answers_are_replayed_when_a_fresh_run_cannot_call(make):
    items = records("app is slow")
    summarise(items, "problem", make(FakeClient()), limit=25)
    found = summarise(items, "problem", make(FakeClient(fail=("groq",)), fresh=True), limit=25)
    assert found.sources == {"replayed": 1} and found.mean_level == 2


def test_ratings_stand_in_when_no_model_is_available(make):
    found = summarise(records("bad", "worse", rating=1), "problem",
                      make(FakeClient(keys=())), limit=25)
    assert found.sources == {"rating": 2}
    assert found.mean_level == 3 and found.critical_entities == 0  # a rating never proves safety


def test_nothing_to_go_on_leaves_severity_missing(make):
    found = summarise(records("bad"), "problem", make(FakeClient(keys=())), limit=25)
    assert found.mean_level is None and found.sources == {"missing": 1}


def test_a_wrong_answer_from_the_model_is_not_used(make):
    class Short(FakeClient):
        def ask(self, *args):
            data, call = super().ask(*args)
            data["labels"] = data["labels"][:1]
            return data, call

    found = summarise(records("slow", "stuck", rating=2), "problem", make(Short()), limit=25)
    assert found.sources == {"rating": 2}
