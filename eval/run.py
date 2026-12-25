"""Runs the evaluation in eval/protocol.md and saves every run in eval/results/.

    uv run python eval/run.py estimate                 calls needed, without making any
    uv run python eval/run.py score NAME [NAME ...]    fresh database, full run with the model
    uv run python eval/run.py llm-only NAME [...]      the LLM-only baseline, one call each
    uv run python eval/run.py labels                   model levels for the 100-message sheet
    uv run python eval/run.py repeat NAME [--runs 5]   uncached repeat runs; can be resumed
    uv run python eval/run.py second NAME [...]        the same with the second model
    uv run python eval/run.py report                   every measure, from saved runs only

Each command that calls the model first checks the estimate against what is left today and
keeps 20 requests free for a live demo.
"""
import argparse
import csv
import json
import random
import shutil
import subprocess
import tempfile
import time
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

import yaml

from ips import pipeline
from ips.config import load_config, load_llm_config, load_rubric
from ips.contracts import Facts
from ips.history import history
from ips.llm import Call, Client, LLMError, read_env
from ips.score import ordered, score
from ips.severity import Labeler, LabelStore, Record

import metrics

EVAL = Path(__file__).resolve().parent
RESULTS, TRUTH = EVAL / "results", EVAL / "truth"
SECOND_MODEL = "qwen/qwen3.8-27b"  # open weights, a different family from the main model
KEEP_FREE = 20  # requests held back for the live demo
REFILL_SECONDS = 864  # the free tier gives back one request about every 14 minutes
ROLES = {"telecom": "build", "automotive": "build", "retail": "build",
         "realestate": "unseen", "complaints": "public"}
# what was planted with a wrong number: see eval/truth/key/ and eval/unseen_spec.md
WRONG_CLAIMS = {"telecom": {"TEL-08", "TEL-09"}, "automotive": {"AUT-08", "AUT-09"},
                "retail": {"RET-08", "RET-09"}, "realestate": {"RE-01", "RE-06", "RE-11", "RE-12"}}
# the growing problem and the week its planted growth starts
GROWTH = {"telecom": ("TEL-01", date(2026, 11, 23)), "automotive": ("AUT-01", date(2026, 11, 23)),
          "retail": ("RET-01", date(2026, 11, 23)), "realestate": ("RE-03", date(2026, 10, 12))}
NOT_REPLAYABLE = {"AUT-11", "RET-11"}  # their queries read a table the replay does not cut
FROZEN = ["config/scoring_v1.yaml", "config/rubric.yaml", "src/ips/score.py",
          "src/ips/severity.py", "src/ips/claims.py", "src/ips/dedupe.py", "src/ips/facts.py",
          "src/ips/ranges.py", "src/ips/lineage.py"]
LLM_ONLY = ("You are given business insights. Give each one a priority from 0 to 100, where 100 "
            "means it must be dealt with first. Judge only from the text given. Answer every "
            "insight exactly once, using its number n.")


# --- saving ---------------------------------------------------------------------------------

def git(*args: str) -> subprocess.CompletedProcess:
    return subprocess.run(["git", *args], cwd=pipeline.ROOT, capture_output=True, text=True)


def save(name: str, content: dict) -> Path:
    path = RESULTS / name
    path.parent.mkdir(parents=True, exist_ok=True)
    head = {"made": datetime.now(timezone.utc).isoformat(timespec="seconds"),
            "commit": git("rev-parse", "--short", "HEAD").stdout.strip(),
            "scoring_unchanged_since_tag":
                git("diff", "--quiet", "scoring-v1", "--", *FROZEN).returncode == 0}
    path.write_text(json.dumps({**head, **content}, indent=1, ensure_ascii=False) + "\n",
                    encoding="utf-8", newline="\n")
    return path


def load(name: str) -> dict | None:
    path = RESULTS / name
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else None


def usage(calls: list[dict]) -> dict:
    return {"calls": len(calls),
            "failed_calls": sum(bool(c["error"]) for c in calls),
            "tokens": sum(c["prompt_tokens"] + c["completion_tokens"] for c in calls),
            "cost_usd_at_list_price": round(sum(c["cost_usd"] for c in calls), 6)}


def snapshot(outcome) -> dict:
    """What later measures need from one run."""
    sources: dict[str, int] = {}
    insights = []
    for s in outcome.scored:
        for source, count in s.severity.sources.items():
            sources[source] = sources.get(source, 0) + count
        insights.append({
            "insight_id": s.insight.insight_id, "title": s.insight.title,
            "polarity": s.insight.polarity, "lane": s.result.lane, "band": s.result.band,
            "score": round(s.result.score, 2), "rank": s.rank, "duplicate_of": s.duplicate_of,
            "claim_status": s.result.claim_status, "affected": s.evidence.facts.matched_entities,
            "facts": s.evidence.facts.model_dump(),
            "labels": {str(k): v.level for k, v in s.severity.labels.items()}})
    return {"dataset": outcome.profile.name, "as_of": outcome.as_of.isoformat(),
            "label_sources": sources,
            "complete": not ({"rating", "missing", "replayed"} & set(sources)),
            "insights": insights}


# --- the call budget ------------------------------------------------------------------------

class Counting:
    """Stands in for the model to count the calls a run would make."""

    def __init__(self):
        self.asked, self.calls = [], []

    def providers(self):
        return ["groq"]

    def ask(self, provider, purpose, system, user, schema):
        self.asked.append(purpose)
        numbers = [m["n"] for m in json.loads(user)["messages"]]
        key, value = {"severity": ("labels", ("level", 2)), "confirm": ("checks", ("confirmed", False)),
                      "claims": ("items", ("claims", [])),
                      "action": ("plans", ("plan", {"owner": "", "action": ""}))}[purpose]
        return {key: [{"n": n, value[0]: value[1]} for n in numbers]}, Call(provider, "count")


def estimate(name: str) -> list[str]:
    """The calls a run would make now, without the safety checks, which depend on answers."""
    with tempfile.TemporaryDirectory() as folder:
        copy = Path(folder) / "answers.jsonl"
        if pipeline.CACHE.exists():
            shutil.copy(pipeline.CACHE, copy)
        counting = Counting()
        labeler = Labeler(counting, LabelStore(copy), load_rubric(), load_llm_config())
        pipeline.run(name, labeler=labeler, ranges=False)
    return counting.asked


def left_today(model: str) -> int:
    """Requests available now, from the last answer the provider gave for this model."""
    if not pipeline.CALL_LOG.exists():
        return 100
    for line in reversed(pipeline.CALL_LOG.read_text(encoding="utf-8").splitlines()):
        call = json.loads(line)
        if call["model"] == model and "remaining_requests" in call.get("limits", {}):
            since = datetime.now(timezone.utc) - datetime.fromisoformat(call["time"])
            limits = call["limits"]
            return min(int(limits.get("limit_requests", 100)),
                       int(limits["remaining_requests"]) + int(since.total_seconds() // REFILL_SECONDS))
    return 100


def allow(model: str, needed: int, what: str) -> bool:
    left = left_today(model)
    print(f"{what}: about {needed} calls; {left} available now, {KEEP_FREE} kept for the demo")
    if needed <= left - KEEP_FREE:
        return True
    print(f"Not started. Wait about {(needed + KEEP_FREE - left) * REFILL_SECONDS // 60} "
          "minutes and run the same command again.")
    return False


def client(cfg=None) -> Client:
    return Client(cfg or load_llm_config(), read_env(pipeline.ROOT / ".env"), pipeline.CALL_LOG)


def second_config():
    """The free tier allows this model 1,000 output tokens a minute, so it does not "think"
    first and asks for less room. Its short waits are retried more often."""
    cfg = load_llm_config()
    return cfg.model_copy(update={
        "model": SECOND_MODEL, "providers": [cfg.providers[0]], "reasoning_effort": "none",
        "max_completion_tokens": 900, "max_retries": 8,
        "price_per_million_tokens": {"input": 0.80, "output": 4.00}})


# --- commands that may call the model -------------------------------------------------------

def timed_run(name: str, labeler: Labeler) -> dict:
    before, started = len(labeler.client.calls), time.perf_counter()
    outcome = pipeline.run(name, labeler=labeler, ranges=False)
    return {**snapshot(outcome), "model": labeler.cfg.model,
            "seconds": round(time.perf_counter() - started, 1),
            **usage(labeler.client.calls[before:])}


def score_datasets(names: list[str]) -> None:
    cfg = load_llm_config()
    for name in names:
        pipeline.build_database(name)  # protocol: rebuilt immediately before
        if not allow(cfg.model, len(estimate(name)) + 2, name):
            return
        labeler = Labeler(client(), LabelStore(pipeline.CACHE), load_rubric(), cfg)
        made = timed_run(name, labeler)
        save(f"score_{name}.json", made)
        print(f"  saved; labels from {made['label_sources']}, complete: {made['complete']}")


def llm_only(names: list[str]) -> None:
    cfg = load_llm_config()
    schema = {"type": "object", "additionalProperties": False, "required": ["priorities"],
              "properties": {"priorities": {"type": "array", "items": {
                  "type": "object", "additionalProperties": False, "required": ["n", "priority"],
                  "properties": {"n": {"type": "integer"}, "priority": {"type": "integer"}}}}}}
    for name in names:
        if load(f"llm_only_{name}.json"):
            print(f"{name}: already saved")
            continue
        if not allow(cfg.model, 1, f"{name} baseline"):
            return
        insights, _ = pipeline.load_inputs(name)
        user = json.dumps({"messages": [{"n": n, "title": i.title, "summary": i.summary}
                                        for n, i in enumerate(insights, 1)]}, ensure_ascii=False)
        caller = client()
        try:
            data, _ = caller.ask("groq", "llm_only", LLM_ONLY, user, schema)
        except (LLMError, StopIteration) as error:
            print(f"{name}: {error}")
            return
        given = {row["n"]: row["priority"] for row in data["priorities"]}
        if sorted(given) != list(range(1, len(insights) + 1)):
            print(f"{name}: the answer did not cover every insight once; not saved")
            continue
        save(f"llm_only_{name}.json", {
            "model": cfg.model, **usage(caller.calls),
            "priorities": {i.insight_id: given[n] for n, i in enumerate(insights, 1)}})
        print(f"{name}: saved")


def sheet() -> list[dict]:
    with (TRUTH / "key" / "severity_sample.csv").open(encoding="utf-8", newline="") as file:
        return list(csv.DictReader(file))


def labels() -> None:
    cfg, items = load_llm_config(), sheet()
    if not allow(cfg.model, len(items) // 25 + 2, "labelling sheet"):
        return
    records = {"problem": [], "positive": []}
    for name in sorted({item["dataset"] for item in items}):
        profile = pipeline.load_profile(name)
        table, record = profile.column("record_id")
        wanted = {int(i["record_id"]): i for i in items if i["dataset"] == name}
        with pipeline_db(name) as db:
            for record_id, text in db.execute(
                    f"SELECT {record}, {profile.column('text')[1]} FROM {table}"):
                if record_id in wanted:
                    item = wanted[record_id]
                    polarity = "positive" if item["kind"] == "praise" else "problem"
                    records[polarity].append(Record(item["id"], item["id"], text))
    labeler = Labeler(client(), LabelStore(pipeline.CACHE), load_rubric(), cfg)
    found = {}
    for polarity, group in records.items():
        found.update({key: {"level": label.level, "source": label.source}
                      for key, label in labeler.levels(group, polarity).items()})
    complete = all(v["source"] in ("live", "cached") for v in found.values())
    save("labels_model.json", {"model": cfg.model, "complete": complete,
                               **usage(labeler.client.calls), "labels": found})
    print(f"saved {len(found)} model levels (not shown), complete: {complete}")


def pipeline_db(name: str):
    import sqlite3
    if not pipeline.db_file(name).exists():
        pipeline.build_database(name)
    return sqlite3.connect(pipeline.db_file(name))


def repeat(name: str, runs: int) -> None:
    """Each run starts with no saved severity answers. A stopped run is resumed, not redone."""
    cfg = load_llm_config()
    pipeline.build_database(name)
    for number in range(1, runs + 1):
        done = f"repeat/{name}-{number}.json"
        if load(done):
            print(f"run {number}: already saved")
            continue
        store_file = RESULTS / "repeat" / f"{name}-{number}.answers.jsonl"
        if not store_file.exists():  # suggested actions never affect a score: reuse them
            store_file.parent.mkdir(parents=True, exist_ok=True)
            kept = [line for line in pipeline.CACHE.read_text(encoding="utf-8").splitlines()
                    if json.loads(line)["kind"] == "action"]
            store_file.write_text("".join(line + "\n" for line in kept), encoding="utf-8")
        needed = sum(1 for _ in pipeline.load_inputs(name)[0]) + 4
        if not allow(cfg.model, needed, f"{name} repeat run {number} of {runs}"):
            return
        labeler = Labeler(client(), LabelStore(store_file), load_rubric(), cfg)
        made = timed_run(name, labeler)
        if not made["complete"]:
            print(f"run {number}: stopped part way ({made['label_sources']}). Not counted. "
                  "Run the same command later to finish it.")
            return
        save(done, made)
        print(f"run {number}: saved")


def second(names: list[str]) -> None:
    cfg = second_config()
    for name in names:
        if load(f"second_{name}.json"):
            print(f"{name}: already saved")
            continue
        if not allow(cfg.model, len(pipeline.load_inputs(name)[0]) + 4, f"{name}, second model"):
            return
        store = LabelStore(RESULTS / "second_model.answers.jsonl")
        made = timed_run(name, Labeler(client(cfg), store, load_rubric(), cfg))
        if not made["complete"]:
            print(f"{name}: stopped part way ({made['label_sources']}). Run it again later.")
            return
        save(f"second_{name}.json", made)
        print(f"{name}: saved")


# --- measures, from saved runs only ---------------------------------------------------------

def fix_first(run: dict, lane: str = "problem") -> list[dict]:
    """The insights compared: one lane, each duplicate group counted once, as its lead."""
    inside = [i for i in run["insights"] if i["lane"] == lane]
    present = {i["insight_id"] for i in inside}
    return [i for i in inside if i["duplicate_of"] not in present]


def order_by(items: list[dict], key) -> list[str]:
    return [i["insight_id"] for i in sorted(items, key=lambda i: (-key(i), i["insight_id"]))]


def tiers_of(name: str) -> dict[str, int] | None:
    path = TRUTH / f"{name}.yaml"
    if not path.exists():
        return None
    items = yaml.safe_load(path.read_text(encoding="utf-8"))
    if any(item.get("tier") not in (1, 2, 3, 4) for item in items):
        return None
    return {item["insight_id"]: item["tier"] for item in items}


def against_tiers(order: list[str], tiers: dict[str, int]) -> dict:
    return {"ndcg_at_5": metrics.ndcg(order, tiers), "kendall_tau_b": metrics.kendall_tau_b(order, tiers)}


def ranking(name: str, run: dict) -> dict:
    tiers = tiers_of(name)
    if tiers is None:
        return {"status": "not measured", "why": "tiers not written yet"}
    compared = fix_first(run)
    if len(compared) < 2:
        return {"status": "not measured", "why": "fewer than two insights to order"}
    made = {"status": "measured", "compared": len(compared),
            "ips": against_tiers(order_by(compared, lambda i: i["score"]), tiers),
            "frequency_only": against_tiers(order_by(compared, lambda i: i["affected"]), tiers)}
    baseline = load(f"llm_only_{name}.json")
    made["llm_only"] = (against_tiers(order_by(compared, lambda i: baseline["priorities"][i["insight_id"]]),
                                      tiers) if baseline else {"status": "not run"})
    return made


def claims_measure(runs: dict[str, dict]) -> dict:
    flagged, planted = set(), set()
    for name, run in runs.items():
        if name in WRONG_CLAIMS:
            planted |= WRONG_CLAIMS[name]
            flagged |= {i["insight_id"] for i in run["insights"]
                        if i["claim_status"] in ("inaccurate", "contradicted")}
    if not planted:
        return {"status": "not measured", "why": "no saved runs with planted claims"}
    return {"status": "measured", "datasets": sorted(set(runs) & set(WRONG_CLAIMS)),
            "planted": len(planted), **metrics.precision_recall(flagged, planted)}


def weights_measure(name: str, run: dict, trials: int = 1000) -> dict:
    """Does the top 3 survive random changes of up to 25% in every weight?"""
    cfg = pipeline.with_profile_weights(load_config(), pipeline.load_profile(name))
    facts = {i["insight_id"]: Facts(**i["facts"]) for i in fix_first(run)}

    def top(weights) -> frozenset:
        changed = cfg.model_copy(update={"weights": weights})
        return frozenset(ordered({k: score(v, changed) for k, v in facts.items()})[:3])

    usual, rng = top(cfg.weights), random.Random(2026)
    kept = sum(top(cfg.weights.model_copy(update={
        key: value * rng.uniform(0.75, 1.25) for key, value in cfg.weights.model_dump().items()}))
        == usual for _ in range(trials))
    without = {factor: top(cfg.weights.model_copy(update={factor: 0.0})) == usual
               for factor in cfg.weights.model_dump()}
    return {"compared": len(facts), "trials": trials, "top3_kept_share": kept / trials,
            "top3_same_without_factor": without}


def early_measure(name: str) -> dict:
    """The first week, from the start of growth, in which each method has it in the top 3."""
    target, start = GROWTH[name]
    rows = [r for r in history(name, weeks=14) if r["insight_id"] not in NOT_REPLAYABLE]
    weeks = sorted({r["week"] for r in rows})
    places: dict[str, dict] = {"score": {}, "affected": {}}
    for week in weeks:
        this = [r for r in rows if r["week"] == week]
        for key in places:
            order = [r["insight_id"] for r in sorted(this, key=lambda r: (-r[key], r["insight_id"]))]
            places[key][week] = order.index(target) + 1

    def first(key: str) -> str | None:
        before = [places[key][w] for w in weeks if w < start]
        if before and before[-1] <= 3:
            return "already high"
        return next((w.isoformat() for w in weeks if w >= start and places[key][w] <= 3), None)

    sources: dict[str, int] = {}
    for row in rows:
        for source, count in row["sources"].items():
            sources[source] = sources.get(source, 0) + count
    total = sum(sources.values()) or 1
    made = {"insight_id": target, "growth_starts": start.isoformat(),
            "share_from_star_ratings": round(sources.get("rating", 0) / total, 2),
            "share_without_a_level": round(sources.get("missing", 0) / total, 2),
            "ips_top3_from": first("score"), "frequency_top3_from": first("affected")}
    if made["share_without_a_level"] > 0.5:
        made.update(status="not measured", why="most past-week messages have no severity level",
                    ips_top3_from=None, frequency_top3_from=None)
    else:
        made["status"] = "measured"
    return made


def agreement_measure() -> dict:
    model = load("labels_model.json")
    path = TRUTH / "severity_labels.csv"
    if not model or not model["complete"]:
        return {"status": "not measured", "why": "model levels for the sheet not complete"}
    with path.open(encoding="utf-8-sig", newline="") as file:
        rows = [r for r in csv.DictReader(file) if (r["your_level"] or "").strip() in "01234"
                and (r["your_level"] or "").strip()]
    if not rows:
        return {"status": "not measured", "why": "no message has been labelled yet"}
    person = [int(r["your_level"]) for r in rows]
    theirs = [model["labels"][r["id"]]["level"] for r in rows]
    public = sum(i["dataset"] == "complaints" for i in sheet() if i["id"] in {r["id"] for r in rows})
    return {"status": "measured", "labelled": len(rows), "public_complaints": public,
            "exact_share": sum(a == b for a, b in zip(person, theirs)) / len(rows),
            "weighted_kappa_quadratic": metrics.weighted_kappa(person, theirs),
            "weighted_kappa_linear": metrics.weighted_kappa(person, theirs, power=1),
            "note": "Quadratic weights were chosen before any message had been labelled."}


def repeat_measure(name: str) -> dict | None:
    runs = [load(p.relative_to(RESULTS).as_posix())
            for p in sorted((RESULTS / "repeat").glob(f"{name}-*.json"))]
    if not runs:
        return None
    made = {"runs": len(runs), "planned": 5,
            "status": "measured" if len(runs) >= 5 else "partial",
            "seconds": [r["seconds"] for r in runs], "calls": [r["calls"] for r in runs],
            "tokens": [r["tokens"] for r in runs],
            "cost_usd_at_list_price": [r["cost_usd_at_list_price"] for r in runs]}
    if len(runs) < 2:  # nothing to compare one run with
        return made
    labels = [{(i["insight_id"], k): v for i in r["insights"] for k, v in i["labels"].items()}
              for r in runs]
    spreads = [max(one[k] for one in labels) - min(one[k] for one in labels) for k in labels[0]]
    scores = [{i["insight_id"]: i["score"] for i in r["insights"]} for r in runs]
    bands = [{i["insight_id"]: i["band"] for i in r["insights"]} for r in runs]
    moves = [max(s[k] for s in scores) - min(s[k] for s in scores) for k in scores[0]]
    tops = {tuple(sorted(order_by(fix_first(r), lambda i: i["score"])[:3])) for r in runs}
    made.update(label_agreement=spreads.count(0) / len(spreads), labels_compared=len(spreads),
                labels_differ_by_one_level=spreads.count(1),
                labels_differ_by_more=sum(s > 1 for s in spreads),
                max_score_change=round(max(moves), 2), insights_compared=len(moves),
                insights_moved_over_2=sum(round(m, 2) > 2 for m in moves),
                insights_changed_band=sum(len({b[k] for b in bands}) > 1 for k in bands[0]),
                same_top3=len(tops) == 1)
    return made


def second_measure(name: str, run: dict) -> dict:
    other = load(f"second_{name}.json")
    if not other:
        return {"status": "not measured", "why": "not run"}
    tops = [order_by(fix_first(r), lambda i: i["score"])[:3] for r in (run, other)]
    return {"status": "measured", "model": other["model"],
            "same_top3": set(tops[0]) == set(tops[1]),
            "shared_in_top3": len(set(tops[0]) & set(tops[1]))}


def report() -> None:
    runs = {name: found for name in ROLES if (found := load(f"score_{name}.json"))}
    summary = {"claims": claims_measure(runs), "severity_agreement": agreement_measure(),
               "people_agreement": {"status": "not measured",
                                    "why": "needs two or three people ranking cards blind"},
               "datasets": {}}
    for name, role in ROLES.items():
        run = runs.get(name)
        if not run:
            summary["datasets"][name] = {"role": role, "status": "not run"}
            continue
        summary["datasets"][name] = {
            "role": role, "status": "run", "complete": run["complete"],
            "label_sources": run["label_sources"], "insights": len(run["insights"]),
            "ranking": ({"status": "not measured", "why": "no correct answer exists"}
                        if role == "public" else ranking(name, run)),
            "weights": weights_measure(name, run),
            "early": early_measure(name) if name in GROWTH else {"status": "not measured",
                                                                 "why": "no planted growth"},
            "repeat": repeat_measure(name) or {"status": "not measured", "why": "not run"},
            "second_model": second_measure(name, run)}
    summary["past_week_note"] = ("Money values without their own date are today's values in past "
                                 "weeks. AUT-11 and RET-11 are left out of past-week results.")
    print(f"wrote {save('summary.json', summary)}")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("command", choices=["estimate", "score", "llm-only", "labels", "repeat",
                                            "second", "report"])
    parser.add_argument("names", nargs="*")
    parser.add_argument("--runs", type=int, default=5)
    args = parser.parse_args()
    names = args.names or [n for n in ROLES if n in pipeline.datasets()]
    if args.command == "estimate":
        for name in names:
            calls = estimate(name)
            print(f"{name}: {len(calls)} calls {sorted(set(calls))}, plus safety checks")
        print(f"main model: {left_today(load_llm_config().model)} requests available now")
    elif args.command == "score":
        score_datasets(names)
    elif args.command == "llm-only":
        llm_only(names)
    elif args.command == "labels":
        labels()
    elif args.command == "repeat":
        repeat(names[0], args.runs)
    elif args.command == "second":
        second(names)
    else:
        report()


if __name__ == "__main__":
    main()
