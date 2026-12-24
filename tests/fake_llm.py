"""A stand-in for the model, so tests never use the network or a key."""
import json

from ips.llm import Call, LLMError


class FakeClient:
    """Rates a message by the words in it: fire 4, stuck 3, slow 2, anything else 1."""

    def __init__(self, keys=("groq",), fail=(), confirm=True):
        self.keys, self.fail, self.confirm = keys, set(fail), confirm
        self.asked = []  # (provider, purpose, texts)

    def providers(self):
        return list(self.keys)

    def ask(self, provider, purpose, system, user, schema):
        if provider in self.fail:
            raise LLMError("provider is down")
        messages = json.loads(user)["messages"]
        self.asked.append((provider, purpose, [m["text"] for m in messages]))
        if purpose == "confirm":
            data = {"checks": [{"n": m["n"], "confirmed": self.confirm} for m in messages]}
        else:
            data = {"labels": [{"n": m["n"], "level": level_of(m["text"])} for m in messages]}
        return data, Call(provider=provider, model="test-model")


def level_of(text):
    for word, level in (("fire", 4), ("stuck", 3), ("slow", 2)):
        if word in text:
            return level
    return 1
