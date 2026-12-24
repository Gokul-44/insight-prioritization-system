"""Lineage: from an insight back to the records behind it.

The feedback table holds one row per message. The entity column has the same name in every
table that describes entities.
"""
from pathlib import Path

import yaml

from ips.contracts import IndustryProfile, Lineage
from ips.sql_guard import QueryRejected, condition


def load(path: Path) -> dict[str, Lineage]:
    """Read lineage from JSON or YAML (JSON is valid YAML)."""
    items = yaml.safe_load(Path(path).read_text(encoding="utf-8"))
    return {item["insight_id"]: Lineage(**item) for item in items}


def matching_query(lineage: Lineage, profile: IndustryProfile) -> str:
    """The SQL that selects the insight's records between :start and :after."""
    table, record = profile.column("record_id")
    when = profile.column("event_time")[1]
    entity = profile.column("entity_id")[1]
    if lineage.source_table != table:
        raise QueryRejected(f"lineage must start from the feedback table {table}")
    joins = "".join(f"\nJOIN {join.table} ON ({condition(join.on)})" for join in lineage.joins)
    return (f"SELECT {table}.{record}, {table}.{entity}, {table}.{when}\n"
            f"FROM {table}{joins}\n"
            f"WHERE ({condition(lineage.filter)})\n"
            f"  AND {table}.{when} >= :start AND {table}.{when} < :after\n"
            f"ORDER BY {table}.{record}")
