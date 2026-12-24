"""Duplicate insights: two headlines built on mostly the same records."""
from dataclasses import dataclass

from ips.config import ScoringConfig
from ips.contracts import ScoreResult
from ips.score import ordered


@dataclass(frozen=True)
class Groups:
    duplicate_of: dict[str, str]
    related: dict[str, list[str]]


def jaccard(a: set, b: set) -> float:
    """Shared records divided by all records in either."""
    return len(a & b) / len(a | b) if a or b else 0.0


def group(results: dict[str, ScoreResult], records: dict[str, set],
          cfg: ScoringConfig) -> Groups:
    """Highest score first; each later one joins a lead it mostly repeats."""
    leads: list[str] = []
    duplicate_of: dict[str, str] = {}
    related: dict[str, list[str]] = {}
    for insight_id in ordered(results):
        for lead in leads:
            if results[lead].polarity != results[insight_id].polarity:
                continue
            overlap = jaccard(records[insight_id], records[lead])
            if overlap >= cfg.duplicates.same_jaccard:
                duplicate_of[insight_id] = lead
                break
            if overlap >= cfg.duplicates.related_jaccard:
                related.setdefault(insight_id, []).append(lead)
                related.setdefault(lead, []).append(insight_id)
        if insight_id not in duplicate_of:
            leads.append(insight_id)
    return Groups(duplicate_of, related)
