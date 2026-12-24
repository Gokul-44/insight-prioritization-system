"""Command line. `ips examples` scores the illustrative cases."""
import argparse

import yaml

from ips.config import CONFIG_DIR, load_config
from ips.contracts import Facts
from ips.score import rank, score

LANES = {"problem": "Problems", "positive": "Protect and grow", "verify_first": "Verify first"}


def number(x: float | None) -> str:
    return "  -  " if x is None else f"{x:5.1f}"


def show_examples() -> None:
    cfg = load_config()
    data = yaml.safe_load((CONFIG_DIR / "examples.yaml").read_text(encoding="utf-8"))
    titles = {i["id"]: i["title"] for i in data["insights"]}
    facts = {i["id"]: Facts(**i["facts"]) for i in data["insights"]}
    results = {key: score(value, cfg) for key, value in facts.items()}
    ranks = rank(results)
    by_count = sorted(facts, key=lambda key: -facts[key].matched_entities)

    print("Illustrative inputs typed by hand. These are not measured data.")
    print("F frequency, S severity, T trend, I impact, C confidence, all from "
          f"scoring {cfg.version}.")
    for lane, heading in LANES.items():
        keys = sorted((k for k in results if results[k].lane == lane), key=ranks.get)
        if not keys:
            continue
        print(f"\n{heading}")
        print(f"{'Rank':>4}  {'By count':>8}  {'Insight':28} {'Matches':>7} "
              f"{'F':>5} {'S':>5} {'T':>5} {'I':>5} {'C':>4} {'Score':>5}  Band")
        for key in keys:
            r = results[key]
            f = r.factors
            note = "  (critical floor)" if r.floored else ""
            print(f"{ranks[key]:>4}  {by_count.index(key) + 1:>8}  {titles[key]:28} "
                  f"{facts[key].matched_entities:>7} {number(f.frequency)} "
                  f"{number(f.severity)} {number(f.trend)} {number(f.impact)} "
                  f"{r.confidence:4.2f} {r.score:5.1f}  {r.band}{note}")

    what_if = data["what_if"]
    before = results[what_if["of"]]
    original = next(i for i in data["insights"] if i["id"] == what_if["of"])
    after = score(Facts(**{**original["facts"], **what_if["facts"]}), cfg)
    print(f"\nWhat if {what_if['label']}: {before.score:.1f} ({before.band}) "
          f"-> {after.score:.1f} ({after.band})")


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(prog="ips", description="Insight Prioritization System")
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("examples", help="score the illustrative cases")
    parser.parse_args(argv)
    show_examples()


if __name__ == "__main__":
    main()
