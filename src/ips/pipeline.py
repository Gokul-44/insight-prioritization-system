"""The pipeline: insights and lineage in, ranked scores out."""
import json
import re
import runpy
from dataclasses import dataclass
from datetime import date
from pathlib import Path

import yaml

from ips.config import ScoringConfig, load_config
from ips.contracts import NAME, IndustryProfile, Insight, ScoreResult
from ips.facts import Evidence, Source
from ips.lineage import load as load_lineage
from ips.score import rank, score

ROOT = Path(__file__).resolve().parents[2]


@dataclass(frozen=True)
class Scored:
    insight: Insight
    evidence: Evidence
    result: ScoreResult
    rank: int


@dataclass(frozen=True)
class Run:
    as_of: date
    profile: IndustryProfile
    scored: list[Scored]


def data_file(name: str, *parts: str) -> Path:
    """A file belonging to one dataset, for example data/<name>.db."""
    if not re.match(NAME, name):
        raise ValueError(f"not a dataset name: {name!r}")
    *folders, pattern = parts
    return ROOT.joinpath(*folders, pattern.format(name=name))


def load_profile(name: str) -> IndustryProfile:
    path = data_file(name, "config", "industries", "{name}.yaml")
    if not path.exists():
        known = ", ".join(sorted(p.stem for p in path.parent.glob("*.yaml")))
        raise ValueError(f"no profile for {name!r}. Known: {known}")
    return IndustryProfile(**yaml.safe_load(path.read_text(encoding="utf-8")))


def load_insights(path: Path) -> list[Insight]:
    insights = [Insight(**item) for item in json.loads(path.read_text(encoding="utf-8"))]
    ids = [insight.insight_id for insight in insights]
    if len(ids) != len(set(ids)):
        raise ValueError("two insights share an ID")
    return insights


def build_database(name: str, db: Path | None = None) -> Path:
    """Run the dataset's generator to create its demo database."""
    target = Path(db) if db else data_file(name, "data", "{name}.db")
    generator = data_file(name, "data", "generators", "{name}.py")
    runpy.run_path(str(generator))["build"](target)
    return target


def with_profile_weights(cfg: ScoringConfig, profile: IndustryProfile) -> ScoringConfig:
    return cfg.model_copy(update={"weights": profile.weights}) if profile.weights else cfg


def run(name: str, db: Path | None = None, as_of: date | None = None) -> Run:
    profile = load_profile(name)
    cfg = with_profile_weights(load_config(), profile)
    db = Path(db) if db else data_file(name, "data", "{name}.db")
    if not db.exists():
        build_database(name, db)

    insights = load_insights(data_file(name, "data", "insights", "{name}.json"))
    lineage = load_lineage(data_file(name, "data", "lineage", "{name}.yaml"))
    source = Source(db, profile, as_of, cfg)
    evidence = {i.insight_id: source.facts_for(i, lineage.get(i.insight_id))
                for i in insights}
    results = {key: score(found.facts, cfg) for key, found in evidence.items()}
    ranks = rank(results)
    scored = [Scored(i, evidence[i.insight_id], results[i.insight_id], ranks[i.insight_id])
              for i in insights]
    return Run(source.as_of, profile, scored)
