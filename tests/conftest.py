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
