"""Facts: the numbers scoring needs, all read from the database with guarded SQL."""
import hashlib
import time
from copy import copy
from dataclasses import dataclass, field
from datetime import date, timedelta
from pathlib import Path
from statistics import fmean, quantiles

from ips.claims import Actuals
from ips.config import ScoringConfig, load_config
from ips.contracts import ClaimStatus, Facts, IndustryProfile, Insight, Lineage
from ips.lineage import matching_query
from ips.severity import Record
from ips.sql_guard import QueryRejected, run


@dataclass(frozen=True)
class Evidence:
    """The facts for one insight, plus what they were computed from."""
    facts: Facts
    record_ids: list = field(default_factory=list)  # matching records in the window
    query: str = ""
    params: dict = field(default_factory=dict)
    problem: str | None = None                      # why the insight could not be traced
    affected_value: float | None = None             # total value of the matching entities
    matched: frozenset = frozenset()                # matching entities, then by window
    recent: frozenset = frozenset()
    baseline: frozenset = frozenset()


def day(value) -> date:
    return value if type(value) is date else date.fromisoformat(str(value)[:10])


class Source:
    """One database seen as of one date. Shared data is read once, then reused."""

    def __init__(self, db_path: Path, profile: IndustryProfile, as_of: date | None = None,
                 cfg: ScoringConfig | None = None):
        self.db_path, self.profile = Path(db_path), profile
        self.cfg = cfg or load_config()
        self.timings: list[dict] = []  # one entry per query, for the run record
        table, record = profile.column("record_id")
        entity = profile.column("entity_id")[1]
        when = profile.column("event_time")[1]
        text = profile.column("text")[1]
        rating = profile.column("rating")[1] if profile.column("rating") else "NULL"
        rows = self._rows(f"SELECT {record}, {entity}, {when}, {text}, {rating} FROM {table} "
                          f"WHERE {entity} IS NOT NULL AND {when} IS NOT NULL")
        if not rows:
            raise ValueError("the feedback table is empty")
        self.records = {row[0]: Record(row[0], row[1], str(row[3] or ""), row[4])
                        for row in rows}
        self.dates = {row[0]: day(row[2]) for row in rows}
        self.rows = [(record_id, who, self.dates[record_id]) for record_id, who, *_ in rows]
        self._look_from(as_of)

    def at(self, as_of: date) -> "Source":
        """The same database seen from another date, without reading the records again."""
        other = copy(self)
        other._look_from(as_of)
        return other

    def _look_from(self, as_of: date | None) -> None:
        self.as_of = as_of or max(row[2] for row in self.rows)
        rows = [row for row in self.rows if row[2] <= self.as_of]
        if not rows:
            raise ValueError(f"no feedback on or before {self.as_of}")

        windows = self.cfg.windows
        self.recent_start = self.as_of - timedelta(days=windows.recent_days - 1)
        self.start = self.recent_start - timedelta(days=windows.baseline_days)
        self.all_ids = {str(row[0]) for row in rows}
        self.history_days = (self.as_of - min(row[2] for row in rows)).days
        self.first_seen: dict = {}  # entity -> first feedback inside the window
        for _, who, when_seen in rows:
            if when_seen >= self.start:
                self.first_seen[who] = min(when_seen, self.first_seen.get(who, when_seen))
        self.recent = {who for _, who, seen in rows if seen >= self.recent_start}
        self.baseline = {who for _, who, seen in rows
                         if self.start <= seen < self.recent_start}
        self.values = self._capped_values()
        self.bad = self._bad_outcomes()

    def _rows(self, sql: str, params: dict | None = None) -> list[tuple]:
        started = time.perf_counter()
        rows = run(self.db_path, sql, params, tables=self.profile.tables())
        self.timings.append({"query": hashlib.sha256(sql.encode()).hexdigest()[:12],
                             "rows": len(rows),
                             "ms": round((time.perf_counter() - started) * 1000, 1)})
        return rows

    def _capped_values(self) -> dict:
        """Total value per entity, with the largest capped so one cannot dominate."""
        column = self.profile.column("value")
        self.totals: dict = {}
        if column is None:
            return {}
        table, value = column
        entity = self.profile.column("entity_id")[1]
        where, params = "", {}
        dated = self.profile.column("value_time")
        if dated:  # only what had happened by the scoring date
            where = f" WHERE {dated[1]} < :after"
            params = {"after": (self.as_of + timedelta(days=1)).isoformat()}
        totals = self._rows(
            f"SELECT {entity}, SUM({value}) FROM {table}{where} GROUP BY {entity}", params)
        values = {who: total for who, total in totals
                  if who in self.first_seen and total is not None}
        self.totals = dict(values)
        if len(values) < 2:
            return values
        cap = quantiles(values.values(), n=100, method="inclusive")[
            self.cfg.value.cap_percentile - 1]
        return {who: min(total, cap) for who, total in values.items()}

    def _bad_outcomes(self) -> set | None:
        """Entities with a bad outcome after their first feedback. None: no outcome data."""
        outcome, when = self.profile.column("outcome"), self.profile.column("outcome_time")
        if outcome is None or when is None or self.profile.bad_outcome is None:
            return None
        entity = self.profile.column("entity_id")[1]
        rows = self._rows(
            f"SELECT {entity}, {when[1]} FROM {outcome[0]} "
            f"WHERE {outcome[1]} = :bad AND {when[1]} IS NOT NULL",
            {"bad": self.profile.bad_outcome})
        return {who for who, value in rows
                if who in self.first_seen
                and self.first_seen[who] <= day(value) <= self.as_of}

    def facts_for(self, insight: Insight, lineage: Lineage | None,
                  claim_status: ClaimStatus = "uncheckable") -> Evidence:
        params = {"start": self.start.isoformat(),
                  "after": (self.as_of + timedelta(days=1)).isoformat()}
        query, rows, problem, found = "", [], None, 0.0
        if lineage is None:
            problem = "no lineage given"
        else:
            try:
                query = matching_query(lineage, self.profile)
                rows = self._rows(query, params)
                found = 1.0
            except QueryRejected as error:
                problem = str(error)
        if problem is None and lineage.record_ids:
            listed = {str(record_id) for record_id in lineage.record_ids}
            found = len(listed & self.all_ids) / len(listed)

        record_ids = sorted({record_id for record_id, who, _ in rows if who is not None})
        matched = {who for _, who, _ in rows if who in self.first_seen}
        recent = {who for _, who, seen in rows if who is not None
                  and day(seen) >= self.recent_start}
        baseline = {who for _, who, seen in rows if who is not None
                    and day(seen) < self.recent_start}
        others = set(self.first_seen) - matched

        facts = Facts(
            polarity=insight.polarity,
            total_entities=len(self.first_seen),
            matched_entities=len(matched),
            recent_matched=len(recent), recent_total=len(self.recent),
            baseline_matched=len(baseline), baseline_total=len(self.baseline),
            history_days=self.history_days,
            value_ratio=self._value_ratio(matched),
            outcome_rate_matched=self._bad_rate(matched),
            outcome_rate_other=self._bad_rate(others),
            claim_status=claim_status,
            lineage_found=found,
        )
        theirs = [self.totals[who] for who in matched if who in self.totals]
        return Evidence(facts, record_ids, query, params if query else {}, problem,
                        sum(theirs) if theirs else None, frozenset(matched), frozenset(recent),
                        frozenset(baseline))

    def claim_actuals(self, lineage: Lineage) -> Actuals | None:
        """What the data says over the insight's own date range. None: cannot be checked."""
        window = lineage.window
        if window.end > self.as_of:
            return None  # the period it talks about is not over yet
        windows = self.cfg.windows
        recent_start = window.end - timedelta(days=windows.recent_days - 1)
        base_start = recent_start - timedelta(days=windows.baseline_days)
        try:
            query = matching_query(lineage, self.profile)
            rows = self._rows(query, {
                "start": min(window.start, base_start).isoformat(),
                "after": (window.end + timedelta(days=1)).isoformat()})
        except QueryRejected:
            return None

        def people(found, first: date, last: date) -> set:
            return {who for _, who, seen in found if who is not None and first <= day(seen) <= last}

        matched = people(rows, window.start, window.end)
        everyone = people(self.rows, window.start, window.end)
        growth = None
        earliest = min(seen for *_, seen in self.rows)
        k1 = len(people(rows, recent_start, window.end))
        n1 = len(people(self.rows, recent_start, window.end))
        k0 = len(people(rows, base_start, recent_start - timedelta(days=1)))
        n0 = len(people(self.rows, base_start, recent_start - timedelta(days=1)))
        if earliest <= base_start and k0 and n0 and n1:
            growth = (k1 / n1) / (k0 / n0)
        return Actuals(len(matched), len(matched) / len(everyone) if everyone else None, growth)

    def _value_ratio(self, matched: set) -> float | None:
        theirs = [self.values[who] for who in matched if who in self.values]
        if not theirs or fmean(self.values.values()) <= 0:
            return None
        return fmean(theirs) / fmean(self.values.values())

    def _bad_rate(self, group: set) -> float | None:
        if self.bad is None or not group:
            return None
        return len(group & self.bad) / len(group)
