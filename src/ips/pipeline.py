"""The pipeline: insights and lineage in, ranked scores out."""
import json
import os
import re
import runpy
import time
from collections import Counter
from dataclasses import dataclass, field, replace
from datetime import date, datetime, timezone
from pathlib import Path

import yaml

from ips.claims import Checked, check, extract_claims
from ips.config import ScoringConfig, load_config, load_llm_config, load_rubric
from ips.contracts import (NAME, Evidence as OutputEvidence, Facts, IndustryProfile, Insight,
                           Lineage, Output, ScoreResult)
from ips.dedupe import group
from ips.explain import reason, suggest_actions
from ips.facts import Evidence, Source
from ips.lineage import load as load_lineage
from ips.llm import Client, read_env
from ips.ranges import Sample, bootstrap
from ips.score import rank, score
from ips.severity import Labeler, LabelStore, Severity, digest, summarise
from ips.telemetry import file_hash, output_hash, write_record

ROOT = Path(__file__).resolve().parents[2]
CACHE = ROOT / "data" / "cache" / "llm.jsonl"
RUNS = ROOT / "data" / "runs"
CALL_LOG = RUNS / "calls.jsonl"


@dataclass(frozen=True)
class Scored:
    insight: Insight
    evidence: Evidence
    severity: Severity
    result: ScoreResult
    rank: int
    reason: str
    action: dict | None = None  # {"owner": ..., "action": ...}
    claims: Checked = Checked("uncheckable")
    duplicate_of: str | None = None
    related: tuple[str, ...] = ()
    score_range: tuple[float, float] | None = None
    close_to: str | None = None  # the next one down, when their order is too close to call


@dataclass(frozen=True)
class Run:
    as_of: date
    profile: IndustryProfile
    scored: list[Scored]
    cfg: ScoringConfig
    run_id: str = field(default="", compare=False)
    record: dict = field(default_factory=dict, compare=False)  # how this run was made

    def get(self, insight_id: str) -> Scored:
        return next(s for s in self.scored if s.insight.insight_id == insight_id)


def data_file(name: str, *parts: str) -> Path:
    """A file belonging to one dataset, for example data/<name>.db."""
    if not re.match(NAME, name):
        raise ValueError(f"not a dataset name: {name!r}")
    *folders, pattern = parts
    return ROOT.joinpath(*folders, pattern.format(name=name))


def datasets() -> list[str]:
    return sorted(p.stem for p in (ROOT / "config" / "industries").glob("*.yaml"))


def db_file(name: str) -> Path:
    return data_file(name, "data", "{name}.db")


def load_profile(name: str) -> IndustryProfile:
    path = data_file(name, "config", "industries", "{name}.yaml")
    if not path.exists():
        raise ValueError(f"no profile for {name!r}. Known: {', '.join(datasets())}")
    return IndustryProfile(**yaml.safe_load(path.read_text(encoding="utf-8")))


def load_insights(path: Path) -> list[Insight]:
    insights = [Insight(**item) for item in json.loads(path.read_text(encoding="utf-8"))]
    ids = [insight.insight_id for insight in insights]
    if len(ids) != len(set(ids)):
        raise ValueError("two insights share an ID")
    return insights


def load_inputs(name: str) -> tuple[list[Insight], dict[str, Lineage]]:
    lines = data_file(name, "data", "lineage", "{name}.yaml")
    if not lines.exists():
        lines = lines.with_suffix(".json")
    return (load_insights(data_file(name, "data", "insights", "{name}.json")),
            load_lineage(lines))


def build_database(name: str, db: Path | None = None) -> Path:
    """Run the dataset's generator to create its demo database."""
    target = Path(db) if db else db_file(name)
    generator = data_file(name, "data", "generators", "{name}.py")
    if not generator.exists():
        raise ValueError(f"there is no database for {name!r} and no generator to make one")
    runpy.run_path(str(generator))["build"](target)
    return target


def default_labeler(fresh: bool = False, offline: bool = False) -> Labeler:
    """offline: never call a model; use saved answers, ratings or nothing."""
    cfg = load_llm_config()
    env = {} if offline else read_env(ROOT / ".env")
    if not offline:
        env.update({p.key_env: os.environ[p.key_env]
                    for p in cfg.providers if os.environ.get(p.key_env)})
    client = Client(cfg, env, log_path=CALL_LOG)
    return Labeler(client, LabelStore(CACHE), load_rubric(), cfg, fresh=fresh)


def with_profile_weights(cfg: ScoringConfig, profile: IndustryProfile) -> ScoringConfig:
    return cfg.model_copy(update={"weights": profile.weights}) if profile.weights else cfg


def run(name: str, db: Path | None = None, as_of: date | None = None,
        labeler: Labeler | None = None, read_all: tuple[str, ...] = (),
        cfg: ScoringConfig | None = None, inputs: tuple | None = None,
        fresh: bool = False, ranges: bool = True, offline: bool = False,
        record: bool = False) -> Run:
    """Score every insight of a dataset.

    read_all names insights whose records should all be read, not just a sample. cfg and
    inputs let the live lab ask "what if" without touching the saved files.
    """
    started = time.perf_counter()
    profile = load_profile(name)
    cfg = cfg or with_profile_weights(load_config(), profile)
    db = Path(db) if db else db_file(name)
    if not db.exists():
        build_database(name, db)
    insights, lineage = inputs or load_inputs(name)
    labeler = labeler or default_labeler(fresh, offline)
    calls_before = len(getattr(labeler.client, "calls", []))
    source = Source(db, profile, as_of, cfg)
    extracted = extract_claims(insights, labeler)

    evidence, severity, results, claims = {}, {}, {}, {}
    for insight in insights:
        key = insight.insight_id
        line = lineage.get(key)
        claims[key] = check(insight.claims or extracted.get(key, []),
                            source.claim_actuals(line) if line else None, cfg.claim_check)
        found = source.facts_for(insight, line, claims[key].status)
        severity[key] = summarise(
            [source.records[record_id] for record_id in found.record_ids], insight.polarity,
            labeler, None if key in read_all else cfg.severity.max_records_per_insight)
        facts = Facts(**{**found.facts.model_dump(),
                         "mean_level": severity[key].mean_level,
                         "critical_entities": severity[key].critical_entities})
        evidence[key] = replace(found, facts=facts)
        results[key] = score(facts, cfg)

    groups = group(results, {k: set(e.record_ids) for k, e in evidence.items()}, cfg)
    ranks = rank(results, groups.duplicate_of)
    spread, close_to = {}, {}
    if ranges and source.first_seen:
        found_ranges = bootstrap(
            entities=set(source.first_seen), recent=source.recent, baseline=source.baseline,
            history_days=source.history_days, values=source.values, bad=source.bad,
            samples={i.insight_id: _sample(i, evidence[i.insight_id], severity[i.insight_id],
                                           source) for i in insights},
            cfg=cfg, duplicate_of=groups.duplicate_of)
        spread, close_to = found_ranges.ranges, dict(found_ranges.too_close)

    actions = suggest_actions(insights, labeler)
    scored = [
        Scored(i, evidence[key], severity[key], results[key], ranks[key],
               reason(results[key], evidence[key].facts.matched_entities, profile.noun,
                      untraceable=evidence[key].facts.lineage_found == 0),
               actions.get(key), claims[key], groups.duplicate_of.get(key),
               tuple(groups.related.get(key, ())), spread.get(key), close_to.get(key))
        for i in insights for key in [i.insight_id]]
    now = datetime.now(timezone.utc)
    outcome = Run(source.as_of, profile, scored, cfg, f"{name}-{now:%Y%m%dT%H%M%S%f}")
    if record:
        _record(outcome, name, db, source, labeler, calls_before, now,
                time.perf_counter() - started)
    return outcome


def _record(outcome: Run, name: str, db: Path, source: Source, labeler: Labeler,
            calls_before: int, now: datetime, seconds: float) -> None:
    lines = data_file(name, "data", "lineage", "{name}.yaml")
    if not lines.exists():
        lines = lines.with_suffix(".json")
    sources: Counter = Counter()
    for item in outcome.scored:
        sources.update(item.severity.sources)
    calls = getattr(labeler.client, "calls", [])[calls_before:]
    outcome.record.update({
        "run_id": outcome.run_id, "time": now.isoformat(timespec="seconds"), "dataset": name,
        "as_of": outcome.as_of.isoformat(), "seconds": round(seconds, 2),
        "scoring_version": outcome.cfg.version, "model": labeler.cfg.model,
        "inputs": {"database": file_hash(db), "lineage": file_hash(lines),
                   "insights": file_hash(data_file(name, "data", "insights", "{name}.json"))},
        "output_hash": output_hash(outputs(outcome)),
        "sql": source.timings, "llm_calls": calls,
        "label_sources": dict(sources),
        "tokens": sum(c.get("prompt_tokens", 0) + c.get("completion_tokens", 0) for c in calls),
        "cost_usd_at_list_price": round(sum(c.get("cost_usd", 0) for c in calls), 6),
    })
    write_record(RUNS, outcome.record)


def _sample(insight: Insight, evidence: Evidence, severity: Severity, source: Source) -> Sample:
    levels: dict = {}
    critical = set()
    for record_id, label in severity.labels.items():
        if label.level is None:
            continue
        who = source.records[record_id].entity
        levels.setdefault(who, []).append(label.level)
        if label.level == source.cfg.floor.critical_level and insight.polarity == "problem":
            critical.add(who)
    return Sample(insight.polarity, evidence.matched, evidence.recent, evidence.baseline,
                  levels, critical, evidence.facts.claim_status, evidence.facts.lineage_found)


def outputs(outcome: Run) -> list[Output]:
    """The documented output shape, ready to be written as JSON."""
    version = f"{outcome.cfg.version}/{digest(outcome.profile.model_dump_json())[:8]}"
    made = []
    for s in outcome.scored:
        facts = s.evidence.facts
        counts = {"matched_entities": facts.matched_entities,
                  "total_entities": facts.total_entities,
                  "matched_records": len(s.evidence.record_ids),
                  "records_read": s.severity.read,
                  "critical_entities": facts.critical_entities}
        sql_ids = [digest(s.evidence.query, s.evidence.params)[:12]] if s.evidence.query else []
        made.append(Output(
            insight_id=s.insight.insight_id, score=round(s.result.score, 1), rank=s.rank,
            lane=s.result.lane, band=s.result.band, factors=s.result.factors,
            base=s.result.base, confidence=s.result.confidence,
            claim_status=s.result.claim_status,
            score_low=round(s.score_range[0], 1) if s.score_range else None,
            score_high=round(s.score_range[1], 1) if s.score_range else None,
            evidence=OutputEvidence(counts=counts, sql_ids=sql_ids,
                                    sample_ids=list(s.severity.labels)),
            duplicate_of=s.duplicate_of, reason=s.reason,
            suggested_action=s.action["action"] if s.action else None,
            run_id=outcome.run_id, profile_version=version))
    return made
