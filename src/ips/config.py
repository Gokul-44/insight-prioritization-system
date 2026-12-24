"""Loads the scoring numbers from config/scoring_v1.yaml."""
from pathlib import Path

import yaml

from pydantic import Field

from ips.contracts import Strict, Weights

CONFIG_DIR = Path(__file__).resolve().parents[2] / "config"


class Windows(Strict):
    recent_days: int
    baseline_days: int
    min_history_days: int


class Frequency(Strict):
    zero_at_share: float
    full_at_share: float


class Severity(Strict):
    points_per_level: float
    max_records_per_insight: int
    records_per_call: int


class Trend(Strict):
    min_matched_records: int
    full_at_ratio: float


class Value(Strict):
    shrink_k: float
    full_at_ratio: float
    cap_percentile: int = Field(ge=1, le=99)


class OutcomeGap(Strict):
    full_at_gap: float
    min_matched_entities: int


class Confidence(Strict):
    verified: float
    inaccurate: float
    uncheckable: float
    contradicted: float
    base_share: float


class ClaimCheck(Strict):
    verified_within: float
    small_count_within: int
    inaccurate_up_to_ratio: float


class Cap(Strict):
    max_score: float


class Floor(Strict):
    min_score: float
    min_critical_entities: int
    critical_level: int


class Bands(Strict):
    act_now: float
    plan: float
    monitor: float


class Duplicates(Strict):
    same_jaccard: float
    related_jaccard: float


class Ranges(Strict):
    resamples: int
    low_percentile: float
    high_percentile: float
    too_close_swap_share: float
    seed: int


class ScoringConfig(Strict):
    version: str
    weights: Weights
    windows: Windows
    cautious_z: float
    frequency: Frequency
    severity: Severity
    trend: Trend
    value: Value
    outcome_gap: OutcomeGap
    confidence: Confidence
    claim_check: ClaimCheck
    cap: Cap
    floor: Floor
    bands: Bands
    duplicates: Duplicates
    ranges: Ranges


class Rubric(Strict):
    version: str
    problem: dict[int, str]
    positive: dict[int, str]
    rating_proxy: dict[str, dict[int, int]]


class Provider(Strict):
    name: str
    url: str
    key_env: str
    extra: dict


class LLMConfig(Strict):
    model: str
    prompt_version: str
    temperature: float
    seed: int
    reasoning_effort: str
    max_completion_tokens: int
    max_chars_per_record: int
    timeout_seconds: float
    max_retries: int
    longest_wait_seconds: float
    price_per_million_tokens: dict[str, float]
    providers: list[Provider]


def load_rubric(path: Path = CONFIG_DIR / "rubric.yaml") -> Rubric:
    return Rubric(**yaml.safe_load(path.read_text(encoding="utf-8")))


def load_llm_config(path: Path = CONFIG_DIR / "llm.yaml") -> LLMConfig:
    return LLMConfig(**yaml.safe_load(path.read_text(encoding="utf-8")))


def load_config(path: Path = CONFIG_DIR / "scoring_v1.yaml") -> ScoringConfig:
    return ScoringConfig(**yaml.safe_load(path.read_text(encoding="utf-8")))
