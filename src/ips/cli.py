"""Command line.

ips examples          score the illustrative cases
ips data <name>       create or recreate a demo database
ips score <name>      score a dataset from real SQL
ips demo              create the databases if needed and open the app
ips api               serve the ranking as JSON
ips add <name> <id>   add complaints from outside the app and show what changed
"""
import argparse
import json
import os
import sys
from collections import Counter
from datetime import date
from pathlib import Path

import yaml

from ips.config import CONFIG_DIR, load_config
from ips.contracts import Facts, ScoreResult
from ips.lab import add_feedback
from ips.pipeline import (ROOT, Run, Scored, build_database, data_file, datasets, db_file,
                          outputs, run)
from ips.score import rank, score

LANES = {"problem": "Problems", "positive": "Protect and grow", "verify_first": "Verify first"}


def number(x: float | None) -> str:
    return "  -  " if x is None else f"{x:5.1f}"


def print_table(rows: list[tuple[str, int, ScoreResult, int]]) -> None:
    """One table per lane. Each row is (title, matching entities, result, rank)."""
    by_count = [title for title, *_ in sorted(rows, key=lambda row: -row[1])]
    for lane, heading in LANES.items():
        in_lane = sorted((row for row in rows if row[2].lane == lane), key=lambda row: row[3])
        if not in_lane:
            continue
        print(f"\n{heading}")
        print(f"{'Rank':>4}  {'By count':>8}  {'Insight':28} {'Matches':>7} "
              f"{'F':>5} {'S':>5} {'T':>5} {'I':>5} {'C':>4} {'Score':>5}  Band")
        for title, matches, result, place in in_lane:
            f = result.factors
            note = "  (critical floor)" if result.floored else ""
            print(f"{place:>4}  {by_count.index(title) + 1:>8}  {title:28} {matches:>7} "
                  f"{number(f.frequency)} {number(f.severity)} {number(f.trend)} "
                  f"{number(f.impact)} {result.confidence:4.2f} {result.score:5.1f}  "
                  f"{result.band}{note}")


def show_examples() -> None:
    cfg = load_config()
    data = yaml.safe_load((CONFIG_DIR / "examples.yaml").read_text(encoding="utf-8"))
    facts = {i["id"]: Facts(**i["facts"]) for i in data["insights"]}
    results = {key: score(value, cfg) for key, value in facts.items()}
    ranks = rank(results)

    print("Illustrative inputs typed by hand. These are not measured data.")
    print("F frequency, S severity, T trend, I impact, C confidence, all from "
          f"scoring {cfg.version}.")
    print_table([(i["title"], facts[i["id"]].matched_entities, results[i["id"]], ranks[i["id"]])
                 for i in data["insights"]])

    what_if = data["what_if"]
    before = results[what_if["of"]]
    original = next(i for i in data["insights"] if i["id"] == what_if["of"])
    after = score(Facts(**{**original["facts"], **what_if["facts"]}), cfg)
    print(f"\nWhat if {what_if['label']}: {before.score:.1f} ({before.band}) "
          f"-> {after.score:.1f} ({after.band})")


def show_run(outcome: Run) -> None:
    if outcome.profile.notice:
        print(outcome.profile.notice)
    print(f"Scored as of {outcome.as_of}. Matches = entities matching in the last 84 days.")
    print_table([(s.insight.title, s.evidence.facts.matched_entities, s.result, s.rank)
                 for s in outcome.scored])
    for item in outcome.scored:
        if item.evidence.problem:
            print(f"\n{item.insight.insight_id} could not be traced: {item.evidence.problem}")
    for item in outcome.scored:
        notes = []
        if item.duplicate_of:
            notes.append(f"same records as {item.duplicate_of}")
        if item.claims.status in ("contradicted", "inaccurate"):
            notes.append(f"claim {item.claims.status}")
        if item.close_to:
            notes.append(f"too close to call against {item.close_to}")
        if notes:
            print(f"{item.insight.insight_id}: {'; '.join(notes)}")
    print("\n" + severity_note(outcome))


def severity_note(outcome: Run) -> str:
    """Say where the severity labels came from, so nobody mistakes an estimate for a reading."""
    names = {"live": "read by the model", "cached": "saved model answers",
             "replayed": "replayed model answers", "rating": "estimated from star ratings",
             "missing": "not read"}
    totals: Counter = Counter()
    for item in outcome.scored:
        totals.update(item.severity.sources)
    parts = [f"{count} {names[source]}" for source, count in totals.most_common()]
    return "Severity of records: " + (", ".join(parts) or "none") + "."


def show_sql(item: Scored) -> None:
    evidence = item.evidence
    print(f"{item.insight.insight_id}  {item.insight.title}")
    if evidence.problem:
        print(f"Could not be traced: {evidence.problem}")
        return
    print(f"\n{evidence.query}\n")
    print("Parameters: " + ", ".join(f":{k} = {v}" for k, v in evidence.params.items()))
    print(f"Matching records: {len(evidence.record_ids)} "
          f"(first: {', '.join(map(str, evidence.record_ids[:5]))})")
    facts = evidence.facts
    print(f"Matching entities: {facts.matched_entities} of {facts.total_entities}")
    print(f"Recent 28 days: {facts.recent_matched} of {facts.recent_total}. "
          f"56 days before: {facts.baseline_matched} of {facts.baseline_total}.")


def demo(port: int) -> None:
    for name in datasets():
        if not db_file(name).exists() and data_file(name, "data", "generators", "{name}.py").exists():
            print(f"Wrote {build_database(name)}")
    # load the slow libraries before the server starts, so the first page does not wait for them
    print("Loading...")
    print(f"The app opens at http://localhost:{port} - press Ctrl+C to stop it.", flush=True)
    import altair  # noqa: F401
    import pandas  # noqa: F401
    from streamlit.web import cli as streamlit_cli
    os.chdir(ROOT)  # the app's settings file is read from here
    sys.argv = ["streamlit", "run", str(ROOT / "app" / "Home.py"), "--server.port", str(port)]
    streamlit_cli.main()


def add(args) -> None:
    """Change the database, then show what that did to the score."""
    before = run(args.name, args.db, ranges=False, offline=True)
    added = add_feedback(args.name, args.insight, args.count, db=args.db, text=args.text)
    after = run(args.name, args.db, ranges=False, offline=True)
    was, now = before.get(args.insight), after.get(args.insight)
    print(f"Added {added} messages like those behind {args.insight}.")
    print(f"{now.insight.title}: {was.evidence.facts.matched_entities} -> "
          f"{now.evidence.facts.matched_entities} affected, score {was.result.score:.1f} "
          f"({was.result.band}) -> {now.result.score:.1f} ({now.result.band}), "
          f"rank {was.rank} -> {now.rank}")


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(prog="ips", description="Insight Prioritization System")
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("examples", help="score the illustrative cases")
    serving = commands.add_parser("api", help="serve the ranking as JSON")
    serving.add_argument("--port", type=int, default=8000)
    adding = commands.add_parser("add", help="add complaints to a database, from outside the app")
    adding.add_argument("name")
    adding.add_argument("insight", help="copy the kind of record behind this insight")
    adding.add_argument("--count", type=int, default=60)
    adding.add_argument("--text", help="the words of the new messages")
    adding.add_argument("--db", type=Path)
    opening = commands.add_parser("demo", help="open the app")
    opening.add_argument("--port", type=int, default=8501)
    make = commands.add_parser("data", help="create or recreate a demo database")
    make.add_argument("name")
    scoring = commands.add_parser("score", help="score a dataset from real SQL")
    scoring.add_argument("name")
    scoring.add_argument("--db", type=Path, help="use another database file")
    scoring.add_argument("--as-of", type=date.fromisoformat, help="score as of YYYY-MM-DD")
    scoring.add_argument("--sql", metavar="INSIGHT_ID", help="show the query behind one insight")
    scoring.add_argument("--json", type=Path, metavar="FILE", help="also write the results as JSON")
    scoring.add_argument("--fresh", action="store_true", help="ignore saved model answers")
    args = parser.parse_args(argv)

    if args.command == "examples":
        show_examples()
        return
    if args.command == "demo":
        demo(args.port)
        return
    if args.command == "api":
        import uvicorn
        uvicorn.run("ips.api:app", host="localhost", port=args.port)
        return
    if args.command == "add":
        try:
            add(args)
        except (ValueError, OSError) as error:
            parser.exit(1, f"ips: {error}\n")
        return
    try:
        if args.command == "data":
            print(f"Wrote {build_database(args.name)}")
            return
        outcome = run(args.name, args.db, args.as_of, fresh=args.fresh, record=True)
        if args.json:
            items = [o.model_dump() for o in outputs(outcome)]
            args.json.write_text(json.dumps(items, indent=2), encoding="utf-8")
    except (ValueError, OSError) as error:
        parser.exit(1, f"ips: {error}\n")
    if not args.sql:
        show_run(outcome)
        return
    found = [s for s in outcome.scored if s.insight.insight_id == args.sql]
    if not found:
        parser.exit(1, f"ips: no insight {args.sql}\n")
    show_sql(found[0])


if __name__ == "__main__":
    main()
