"""Data contracts: the shape of everything that goes into IPS and comes out of it."""
import re
from datetime import date
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

Polarity = Literal["problem", "positive"]
ClaimStatus = Literal["verified", "inaccurate", "uncheckable", "contradicted"]
Lane = Literal["problem", "positive", "verify_first"]
Band = Literal["Act now", "Plan", "Monitor", "Park"]
Concept = Literal["record_id", "entity_id", "event_time", "text", "value", "value_time",
                  "outcome", "outcome_time", "rating"]
NAME = r"^[A-Za-z_][A-Za-z0-9_]*$"  # a plain table or column name, safe to put in SQL


class Strict(BaseModel):
    """Unknown fields are rejected, so a typo cannot pass silently."""
    model_config = ConfigDict(extra="forbid")


# --- inputs -----------------------------------------------------------------

class Claim(Strict):
    metric: Literal["distinct_entities", "share", "growth_ratio"]
    value: float = Field(ge=0)


class Insight(Strict):
    insight_id: str
    title: str
    summary: str
    polarity: Polarity
    claims: list[Claim] = []


class Join(Strict):
    table: str = Field(pattern=NAME)
    on: str


class Window(Strict):
    start: date
    end: date

    @model_validator(mode="after")
    def runs_forwards(self):
        if self.end < self.start:
            raise ValueError("window ends before it starts")
        return self


class Lineage(Strict):
    """Where an insight came from: the table, filter and period behind it."""
    insight_id: str
    source_table: str = Field(pattern=NAME)
    filter: str
    joins: list[Join] = []
    window: Window
    record_ids: list[int | str] | None = None
    generated_by: str


class Weights(Strict):
    severity: float = Field(ge=0)
    impact: float = Field(ge=0)
    frequency: float = Field(ge=0)
    trend: float = Field(ge=0)


class IndustryProfile(Strict):
    """Maps one industry's tables to the concepts the engine understands."""
    name: str
    currency: str
    concepts: dict[Concept, str]  # concept -> "table.column"
    bad_outcome: str | None = None
    weights: Weights | None = None
    notice: str = ""  # shown with results, for example "synthetic data"
    noun: str = "entities"     # what an entity is called, for example "customers"
    value_label: str = "value"  # what the value column means, for example "monthly spend"
    extra_tables: list[str] = []  # other tables that lineage may look into

    @model_validator(mode="after")
    def concepts_are_usable(self):
        for concept, column in self.concepts.items():
            table, _, name = column.partition(".")
            if not (re.match(NAME, table) and re.match(NAME, name)):
                raise ValueError(f"{concept} must be written as table.column")
        missing = {"record_id", "entity_id", "event_time", "text"} - set(self.concepts)
        if missing:
            raise ValueError(f"missing concepts: {sorted(missing)}")
        if len({self.column(c)[0] for c in ("record_id", "event_time", "text")}) != 1:
            raise ValueError("record_id, event_time and text must be in the same table")
        return self

    def column(self, concept: Concept) -> tuple[str, str] | None:
        """(table, column) for a concept, or None when this data does not have it."""
        if concept not in self.concepts:
            return None
        table, _, name = self.concepts[concept].partition(".")
        return table, name

    def tables(self) -> set[str]:
        return {self.column(concept)[0] for concept in self.concepts} | set(self.extra_tables)


# --- scoring ----------------------------------------------------------------

class Facts(Strict):
    """The numbers scoring needs for one insight. All of them come from data."""
    polarity: Polarity = "problem"
    total_entities: int = Field(ge=0)          # N
    matched_entities: int = Field(ge=0)        # k
    mean_level: float | None = Field(None, ge=0, le=4)
    critical_entities: int = Field(0, ge=0)    # entities with confirmed level-4 records
    recent_matched: int = Field(ge=0)          # k1, entities (not records)
    recent_total: int = Field(ge=0)            # n1
    baseline_matched: int = Field(ge=0)        # k0
    baseline_total: int = Field(ge=0)          # n0
    history_days: int = Field(ge=0)
    value_ratio: float | None = None                            # r, may be negative
    outcome_rate_matched: float | None = Field(None, ge=0, le=1)  # pa
    outcome_rate_other: float | None = Field(None, ge=0, le=1)    # pu
    claim_status: ClaimStatus
    lineage_found: float = Field(1.0, ge=0, le=1)

    @model_validator(mode="after")
    def parts_fit_inside_wholes(self):
        for part, whole in (("matched_entities", "total_entities"),
                            ("critical_entities", "matched_entities"),
                            ("recent_matched", "recent_total"),
                            ("baseline_matched", "baseline_total"),
                            ("recent_matched", "matched_entities"),
                            ("baseline_matched", "matched_entities"),
                            ("recent_total", "total_entities"),
                            ("baseline_total", "total_entities")):
            if getattr(self, part) > getattr(self, whole):
                raise ValueError(f"{part} is larger than {whole}")
        if self.critical_entities and self.mean_level is None:
            raise ValueError("critical_entities needs labelled records")
        return self


class Factors(Strict):
    """Each factor is 0-100, or None when the data for it is missing."""
    frequency: float | None
    severity: float | None
    trend: float | None
    impact: float | None


class ScoreResult(Strict):
    polarity: Polarity
    factors: Factors
    value_score: float | None
    outcome_score: float | None
    base: float
    confidence: float
    score: float          # unrounded
    band: Band
    lane: Lane
    claim_status: ClaimStatus
    capped: bool
    floored: bool


# --- output -----------------------------------------------------------------

class Evidence(Strict):
    counts: dict[str, int]
    sql_ids: list[str]
    sample_ids: list[int | str]


class Output(Strict):
    insight_id: str
    score: float
    rank: int
    lane: Lane
    band: Band
    factors: Factors
    base: float
    confidence: float
    claim_status: ClaimStatus
    score_low: float | None = None
    score_high: float | None = None
    evidence: Evidence
    duplicate_of: str | None = None
    reason: str
    suggested_action: str | None = None
    run_id: str
    profile_version: str
