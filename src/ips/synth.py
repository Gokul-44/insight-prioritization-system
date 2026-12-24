"""Builds synthetic datasets from a description. Same seed, same data, every time.

Everything produced here is invented. It exists so the system can be shown and tested.
"""
import json
import math
import random
import sqlite3
from dataclasses import dataclass, field
from datetime import date, timedelta
from pathlib import Path

import yaml

START = date(2026, 6, 22)  # a Monday
WEEKS = 26
END = START + timedelta(weeks=WEEKS, days=-1)
WINDOW_START = END - timedelta(days=83)  # the 84 days that are scored
RECENT_START = END - timedelta(days=27)

FLAT = [1.0] * WEEKS
GROWING = [1.0] * 22 + [3.0] * 4
DECLINING = [1.6] * 14 + [1.0] * 8 + [0.35] * 4

OPENINGS = ["", "", "", "Hi, ", "Hello team, ", "Honestly, ", "Again: ", "FYI ", "Dear support, "]
DETAILS = [
    "This has been going on since last week", "I have been with you for three years",
    "Please call me back", "My family relies on this", "I already raised a ticket",
    "Nobody has replied yet", "A friend told me the same happened to them",
    "I was not expecting this", "Writing in the evening after work",
]
ENDINGS = ["", "", ".", ".", ". Please help.", "!!", ". Thanks.", " pls check", " ..."]


@dataclass(frozen=True)
class Topic:
    records: int
    people: int
    texts: list[str]
    ratings: tuple[int, ...] = (1, 2, 3)  # one is picked for each record
    shape: list[float] = field(default_factory=lambda: FLAT)
    value: float = 1.0  # how much these entities are worth, against the average
    bad: float = 0.05   # chance of a bad outcome after first getting in touch


@dataclass(frozen=True)
class Record:
    id: int
    entity: int
    day: date
    category: str
    rating: int
    text: str


@dataclass
class World:
    rng: random.Random
    records: list[Record]
    values: dict[int, int]             # entity -> worth
    bad_on: dict[int, date]            # entities with a bad outcome
    pools: dict[str, list[int]]        # category -> its entities

    def _matching(self, category, rating_max=5, first=WINDOW_START, last=END) -> set:
        return {r.entity for r in self.records
                if first <= r.day <= last and r.rating <= rating_max
                and (category is None or r.category == category)}

    def count(self, category: str, rating_max: int = 5) -> int:
        """Distinct entities for a category inside the scored 84 days."""
        return len(self._matching(category, rating_max))

    def share(self, category: str) -> float:
        return self.count(category) / len(self._matching(None))

    def growth(self, category: str) -> float:
        """Share of entities in the last 28 days against the 56 days before."""
        before = RECENT_START - timedelta(days=1)
        recent = (len(self._matching(category, first=RECENT_START))
                  / len(self._matching(None, first=RECENT_START)))
        earlier = (len(self._matching(category, last=before))
                   / len(self._matching(None, last=before)))
        return recent / earlier


def vary(rng: random.Random, core: str, side: list[str]) -> str:
    """Make one message: an opening, sometimes a detail or a second topic, typing slips."""
    text = rng.choice(OPENINGS) + core
    if rng.random() < 0.22:
        text += ". " + rng.choice(DETAILS)
    if side and rng.random() < 0.06:  # a second subject in the same message
        other = rng.choice(side)
        text += ". Also, " + other[0].lower() + other[1:]
    if rng.random() < 0.18:
        i = rng.randrange(1, len(text) - 2)
        text = text[:i] + text[i + 1] + text[i] + text[i + 2:]
    return text + rng.choice(ENDINGS)


def simulate(*, seed: int, entities: int, typical_value: float, topics: dict[str, Topic],
             background: int, background_texts: list[str]) -> World:
    rng = random.Random(seed)
    unused = list(range(1, entities + 1))
    rng.shuffle(unused)
    drafts, factor, chance, pools = [], {}, {}, {}
    for category, topic in topics.items():
        pool, unused = unused[:topic.people], unused[topic.people:]
        if len(pool) < topic.people:
            raise ValueError("not enough entities for the topics")
        pools[category] = pool
        for who in pool:
            factor[who], chance[who] = topic.value, topic.bad
        for who in pool + rng.choices(pool, k=topic.records - topic.people):
            week = rng.choices(range(WEEKS), weights=topic.shape)[0]
            drafts.append((START + timedelta(weeks=week, days=rng.randrange(7)), who, category,
                           rng.choice(topic.ratings), vary(rng, rng.choice(topic.texts),
                                                           background_texts)))
    for _ in range(background):
        drafts.append((START + timedelta(days=rng.randrange(WEEKS * 7)),
                       rng.randint(1, entities), "general", rng.choice((3, 4, 5)),
                       vary(rng, rng.choice(background_texts), [])))
    drafts.sort(key=lambda d: (d[0], d[1], d[2], d[4]))
    records = [Record(n, who, when, category, rating, text)
               for n, (when, who, category, rating, text) in enumerate(drafts, 1)]

    first_seen: dict[int, date] = {}
    for record in records:
        first_seen.setdefault(record.entity, record.day)
    values, bad_on = {}, {}
    for who in range(1, entities + 1):
        values[who] = round(rng.lognormvariate(math.log(typical_value), 0.35)
                            * factor.get(who, 1.0))
        if who in first_seen and rng.random() < chance.get(who, 0.05):
            span = (END - first_seen[who]).days
            bad_on[who] = first_seen[who] + timedelta(days=rng.randint(0, span))
    return World(rng, records, values, bad_on, pools)


def write_db(path: Path, tables: dict[str, tuple[str, list[tuple]]]) -> None:
    """tables is {name: (column definitions, rows)}. Any old file is replaced."""
    path = Path(path)
    path.unlink(missing_ok=True)
    connection = sqlite3.connect(path)
    for name, (columns, rows) in tables.items():
        connection.execute(f"CREATE TABLE {name} ({columns})")
        if rows:
            marks = ", ".join("?" * len(rows[0]))
            connection.executemany(f"INSERT INTO {name} VALUES ({marks})", rows)
    connection.commit()
    connection.close()


def insight(insight_id: str, title: str, summary: str, *, polarity: str = "problem",
            claims: tuple = ()) -> dict:
    return {"insight_id": insight_id, "title": title, "summary": summary, "polarity": polarity,
            "claims": [{"metric": metric, "value": value} for metric, value in claims]}


def lineage(insight_id: str, table: str, condition: str, joins: tuple = ()) -> dict:
    return {"insight_id": insight_id, "source_table": table, "filter": condition,
            "joins": [{"table": other, "on": on} for other, on in joins],
            "window": {"start": WINDOW_START.isoformat(), "end": END.isoformat()},
            "generated_by": "topic-tagger"}


def write_inputs(folder: Path, name: str, insights: list[dict], lines: list[dict],
                 lineage_format: str = "yaml") -> None:
    """Write data/insights/<name>.json and data/lineage/<name>.yaml or .json."""
    folder = Path(folder)
    for part in ("insights", "lineage"):
        (folder / part).mkdir(parents=True, exist_ok=True)
    (folder / "insights" / f"{name}.json").write_text(
        json.dumps(insights, indent=2) + "\n", encoding="utf-8", newline="\n")
    text = (json.dumps(lines, indent=2) + "\n" if lineage_format == "json"
            else yaml.safe_dump(lines, sort_keys=False, width=100))
    (folder / "lineage" / f"{name}.{lineage_format}").write_text(
        text, encoding="utf-8", newline="\n")
