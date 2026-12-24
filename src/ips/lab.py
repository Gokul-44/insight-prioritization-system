"""Changes to a database, for showing that scores follow the data.

This is the only module that writes to a dataset. The pipeline itself only ever reads.
"""
import random
import sqlite3
from pathlib import Path

from ips import pipeline
from ips.contracts import Insight, Lineage, Window
from ips.facts import Source
from ips.lineage import matching_query
from ips.pipeline import Run


def add_feedback(name: str, insight_id: str, count: int, db: Path | None = None,
                 text: str | None = None) -> int:
    """Add one new message from each of `count` further entities, like those of the insight.

    Each new row copies the insight's latest record, with a new entity, today's data date and,
    if given, your own words. Returns how many rows were added.
    """
    db = Path(db) if db else pipeline.db_file(name)
    profile = pipeline.load_profile(name)
    lineage = pipeline.load_inputs(name)[1].get(insight_id)
    if lineage is None:
        raise ValueError(f"no lineage for {insight_id}")
    source = Source(db, profile)
    query = matching_query(lineage, profile)
    window = {"start": source.start.isoformat(), "after": "9999-12-31"}
    matching = source._rows(query, window)
    if not matching:
        raise ValueError(f"{insight_id} has no recent records to copy")

    table, record = profile.column("record_id")
    who = profile.column("entity_id")[1]
    entity_table = profile.column("entity_id")[0]
    own_entity = who == record  # each message is its own entity, as with public complaints
    if not own_entity:
        taken = {row[1] for row in matching}
        free = sorted(row[0] for row in source._rows(f"SELECT {who} FROM {entity_table}")
                      if row[0] not in taken)
        count = max(0, min(count, len(free)))
        chosen = random.Random(len(source.records)).sample(free, count)

    connection = sqlite3.connect(db)
    try:
        latest = max(matching, key=lambda row: (str(row[2]), str(row[0])))[0]
        cursor = connection.execute(f"SELECT * FROM {table} WHERE {record} = ?", (latest,))
        columns = [description[0] for description in cursor.description]
        template = dict(zip(columns, cursor.fetchone()))
        ids = _new_ids(connection, table, record, max(0, count))
        rows = []
        for new_id, entity in zip(ids, ids if own_entity else chosen):
            row = {**template, record: new_id, who: entity,
                   profile.column("event_time")[1]: source.as_of.isoformat()}
            if text:
                row[profile.column("text")[1]] = text
            rows.append([row[column] for column in columns])
        marks = ", ".join("?" * len(columns))
        connection.executemany(f"INSERT INTO {table} VALUES ({marks})", rows)
        connection.commit()
    finally:
        connection.close()
    return len(rows)


def _new_ids(connection, table: str, column: str, count: int) -> list:
    """IDs not yet in use: the next numbers, or "added-N" when the IDs are text."""
    largest = connection.execute(f"SELECT MAX({column}) FROM {table}").fetchone()[0]
    if isinstance(largest, int):
        return [largest + n for n in range(1, count + 1)]
    used = connection.execute(
        f"SELECT COUNT(*) FROM {table} WHERE {column} LIKE 'added-%'").fetchone()[0]
    return [f"added-{used + n:06d}" for n in range(1, count + 1)]


def new_insight(name: str, insight_id: str, title: str, polarity: str, condition: str,
                db: Path | None = None) -> tuple[Insight, Lineage]:
    """An insight typed into the live lab. Its condition goes through the SQL guard."""
    db = Path(db) if db else pipeline.db_file(name)
    profile = pipeline.load_profile(name)
    source = Source(db, profile)
    insight = Insight(insight_id=insight_id, title=title.strip() or insight_id,
                      summary=title.strip() or insight_id, polarity=polarity)
    line = Lineage(insight_id=insight_id, source_table=profile.column("record_id")[0],
                   filter=condition, window=Window(start=source.start, end=source.as_of),
                   generated_by="typed in the live lab")
    source._rows(matching_query(line, profile),
                 {"start": source.start.isoformat(), "after": "9999-12-31"})  # or refuse it
    return insight, line


def changes(before: Run, after: Run) -> list[dict]:
    """What moved between two runs, one row per insight, largest score change first."""
    rows = []
    for item in after.scored:
        key = item.insight.insight_id
        was = next((s for s in before.scored if s.insight.insight_id == key), None)
        moved = []
        if was:
            old, new = was.result.factors.model_dump(), item.result.factors.model_dump()
            for factor, value in new.items():
                if (value is None) != (old[factor] is None):
                    moved.append(f"{factor} now {'missing' if value is None else 'known'}")
                elif value is not None and abs(value - old[factor]) >= 0.5:
                    moved.append(f"{factor} {value - old[factor]:+.0f}")
        rows.append({
            "insight_id": key, "title": item.insight.title, "lane": item.result.lane,
            "score_before": round(was.result.score, 1) if was else None,
            "score_after": round(item.result.score, 1),
            "rank_before": was.rank if was else None, "rank_after": item.rank,
            "affected_before": was.evidence.facts.matched_entities if was else None,
            "affected_after": item.evidence.facts.matched_entities,
            "moved": ", ".join(moved)})
    return sorted(rows, key=lambda r: (-abs(r["score_after"] - (r["score_before"] or 0)),
                                       r["insight_id"]))
