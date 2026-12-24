"""Severity labels: sampling, saved answers, the second safety check and fallbacks."""
import pytest

from fake_llm import FakeClient
from ips.config import load_llm_config, load_rubric
from ips.llm import LLMError
from ips.severity import CONFIRM_PROMPT, Labeler, LabelStore, Record, sample, summarise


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
            data["labels"] = [{**row, "n": row["n"] + 100} for row in data["labels"]]
            return data, call

    found = summarise(records("slow", "stuck", rating=2), "problem", make(Short()), limit=25)
    assert found.sources == {"rating": 2}


class Refuses(FakeClient):
    """Cannot answer more than `most` messages at once."""

    def __init__(self, most):
        super().__init__()
        self.most = most

    def ask(self, provider, purpose, system, user, schema):
        data, call = super().ask(provider, purpose, system, user, schema)
        if len(data["labels"]) > self.most:
            raise LLMError("unreadable answer", bad_reply=True)
        return data, call


def test_a_batch_the_model_cannot_answer_is_split_once(make):
    texts = [f"slow {n}" for n in range(10)]
    found = summarise(records(*texts), "problem", make(Refuses(5)), limit=25)
    assert found.sources == {"live": 10} and found.mean_level == 2


def test_splitting_stops_after_one_step(make):
    model = Refuses(1)
    found = summarise(records(*[f"slow {n}" for n in range(10)]), "problem", make(model),
                      limit=25)
    assert found.sources == {"missing": 10} and len(model.asked) == 3


def test_another_models_answers_are_never_replayed(make, tmp_path):
    summarise(records("slow"), "problem", make(FakeClient()), limit=25)
    cfg = load_llm_config().model_copy(update={"model": "another/model"})
    other = Labeler(FakeClient(fail=("groq",)), LabelStore(tmp_path / "labels.jsonl"),
                    load_rubric(), cfg, fresh=True)
    assert summarise(records("slow"), "problem", other, limit=25).sources == {"missing": 1}


def test_editing_the_rubric_text_drops_saved_answers(make, tmp_path):
    first = FakeClient()
    summarise(records("slow"), "problem", make(first), limit=25)
    rubric = load_rubric()
    changed = rubric.model_copy(update={"problem": {**rubric.problem, 0: "Looks only"}})
    second = FakeClient()
    summarise(records("slow"), "problem", Labeler(second, LabelStore(tmp_path / "labels.jsonl"),
                                                  changed, load_llm_config()), limit=25)
    assert len(second.asked) == 1


def test_praise_is_not_rated_for_seriousness(make):
    class Listens(FakeClient):
        def ask(self, provider, purpose, system, user, schema):
            self.system = system
            return super().ask(provider, purpose, system, user, schema)

    model = Listens()
    summarise(records("lovely"), "positive", make(model), limit=25)
    assert "serious" not in model.system and "matters" in model.system


def test_level_4_needs_harm_or_action_not_just_a_mention_of_law():
    assert load_rubric().problem[4] == (
        "Injury or danger, legal action or arrest, or a loss that cannot be undone")
    assert ("Mentioning a law, threatening to sue or a money dispute alone does not count."
            in CONFIRM_PROMPT)
