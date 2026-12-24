"""The time machine: what the ranking would have looked like in past weeks."""
from datetime import date, timedelta
from pathlib import Path

from ips import pipeline
from ips.contracts import Facts
from ips.facts import Source
from ips.score import score
from ips.severity import summarise

SHORTEST_HISTORY_DAYS = 56  # before this, "rising" cannot be judged


def history(name: str, db: Path | None = None, weeks: int = 14) -> list[dict]:
    """One row per problem insight per week, with its place by score and by counting.

    Each week is scored using only records dated up to that week. No model is called: saved
    labels and star ratings are used. Claims are not checked, because an insight written
    later cannot be checked against an earlier date.
    """
    profile = pipeline.load_profile(name)
    cfg = pipeline.with_profile_weights(pipeline.load_config(), profile)
    db = Path(db) if db else pipeline.db_file(name)
    insights, lineage = pipeline.load_inputs(name)
    labeler = pipeline.default_labeler(offline=True)
    latest = Source(db, profile, None, cfg)
    first: date = min(latest.dates.values())

    rows = []
    for back in range(weeks - 1, -1, -1):
        week = latest.as_of - timedelta(days=7 * back)
        if (week - first).days < SHORTEST_HISTORY_DAYS:
            continue
        source = latest.at(week)
        found = []
        for insight in (i for i in insights if i.polarity == "problem"):
            evidence = source.facts_for(insight, lineage.get(insight.insight_id))
            severity = summarise(
                [source.records[i] for i in evidence.record_ids], insight.polarity, labeler,
                cfg.severity.max_records_per_insight)
            facts = Facts(**{**evidence.facts.model_dump(), "mean_level": severity.mean_level,
                             "critical_entities": severity.critical_entities})
            found.append({"week": week, "insight_id": insight.insight_id, "sources": severity.sources,
                          "title": insight.title, "score": round(score(facts, cfg).score, 1),
                          "affected": facts.matched_entities})
        for key, column in (("score", "position"), ("affected", "position_by_count")):
            ordered = sorted(found, key=lambda r: (-r[key], r["insight_id"]))
            for place, row in enumerate(ordered, 1):
                row[column] = place
        rows.extend(found)
    return rows
