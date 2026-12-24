from pathlib import Path

import pytest
import yaml

from ips.config import load_config

ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture(scope="session")
def cfg():
    return load_config()


@pytest.fixture(scope="session")
def examples():
    return yaml.safe_load((ROOT / "config" / "examples.yaml").read_text(encoding="utf-8"))


@pytest.fixture(autouse=True)
def offline(monkeypatch, tmp_path):
    """Tests never call the model, read .env or write the saved answers in the repository."""
    from ips import pipeline
    from ips.config import load_llm_config, load_rubric
    from ips.llm import Client
    from ips.severity import Labeler, LabelStore

    def labeler(fresh=False, offline=False):
        return Labeler(Client(load_llm_config(), {}), LabelStore(tmp_path / "answers.jsonl"),
                       load_rubric(), load_llm_config(), fresh=fresh)

    monkeypatch.setattr(pipeline, "default_labeler", labeler)
    monkeypatch.setattr(pipeline, "RUNS", tmp_path / "runs")


@pytest.fixture(scope="session", autouse=True)
def real_databases_are_left_alone():
    """A test once added rows to the demo database. It must not happen again."""
    def state():
        return {p.name: p.read_bytes() for p in (ROOT / "data").glob("*.db")}

    before = state()
    yield
    after = state()
    changed = [name for name in before if after.get(name) != before[name]]
    assert not changed, f"tests changed: {changed}"
