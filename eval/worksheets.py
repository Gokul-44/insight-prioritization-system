"""Makes the sheets on which a person writes the correct priorities, before seeing scores.

A sheet shows each insight with plain facts from the data and a few messages, in mixed-up
order. It does not say what was planted: that is in eval/truth/key/, for afterwards.
A sheet with any tier filled in is never overwritten.
"""
import random
import sys
from datetime import timedelta
from pathlib import Path
from statistics import fmean

import yaml

from ips.facts import Source
from ips.lineage import matching_query
from ips.pipeline import db_file, load_inputs, load_profile

TRUTH = Path(__file__).resolve().parent / "truth"
SEED = 11
HEADER = """# Write your own judgement of each item BEFORE you look at any score.
# tier:  1 = must be dealt with first    2 = plan for it
#        3 = keep an eye on it           4 = can be left
# Fill every "tier:" line. Items are in mixed-up order. Do not open the key folder yet.
"""


def facts(source: Source, profile, line, rng) -> dict:
    window = {"start": source.start.isoformat(),
              "after": (source.as_of + timedelta(days=1)).isoformat()}
    rows = source._rows(matching_query(line, profile), window)
    people = {row[1] for row in rows}
    recent = {row[1] for row in rows if source.dates[row[0]] >= source.recent_start}
    noun = profile.noun
    out = {"affected": f"{len(people)} {noun} in 12 weeks, {len(recent)} of them in the "
                       "last 4 weeks"}
    theirs = [source.values[who] for who in people if who in source.values]
    if theirs:
        times = fmean(theirs) / fmean(source.values.values())
        out["worth"] = (f"their average {profile.value_label} is {times:.1f} times the "
                        f"average of all {noun}")
    if source.bad is not None and people:
        rest = set(source.first_seen) - people
        out["outcome"] = (f"{len(people & source.bad) / len(people):.0%} of them "
                          f"{profile.bad_outcome} afterwards, against "
                          f"{len(rest & source.bad) / max(1, len(rest)):.0%} of the others")
    ids = rng.sample([row[0] for row in rows], min(3, len(rows)))
    out["some_messages"] = [source.records[i].text for i in ids]
    return out


def sheet(name: str) -> str:
    rng = random.Random(f"{SEED}-{name}")
    profile = load_profile(name)
    insights, lineage = load_inputs(name)
    source = Source(db_file(name), profile)
    insights = list(insights)
    rng.shuffle(insights)
    items = [{"insight_id": i.insight_id, "title": i.title, "summary": i.summary,
              **facts(source, profile, lineage[i.insight_id], rng), "tier": None}
             for i in insights]
    body = "\n".join(yaml.safe_dump([item], sort_keys=False, width=100, allow_unicode=True)
                     .replace("tier: null", "tier:") for item in items)
    return HEADER + "\n" + body


def filled(path: Path) -> bool:
    return path.exists() and any(
        item.get("tier") is not None for item in yaml.safe_load(path.read_text("utf-8")) or [])


if __name__ == "__main__":
    for name in sys.argv[1:] or ["telecom", "automotive", "retail"]:
        path = TRUTH / f"{name}.yaml"
        if filled(path):
            print(f"{path.name} already has tiers in it: left as it is")
            continue
        path.write_text(sheet(name), encoding="utf-8", newline="\n")
        print(f"wrote {path.name}")
