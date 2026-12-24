"""Makes the sheet of 100 messages that a person labels blind.

    uv run python eval/labelling.py

No two synthetic messages share the same planted sentence. If public complaints are loaded,
30 of the 100 are complaints. The sheet shows no dataset, insight or model label: those are
kept in eval/truth/key/ for the comparison afterwards. A sheet with any level filled in is
never overwritten.
"""
import csv
import hashlib
import random
import runpy
import sqlite3
import sys
from pathlib import Path

from ips.pipeline import ROOT, build_database, db_file, load_profile

TRUTH = Path(__file__).resolve().parent / "truth"
SHEET, KEY = TRUTH / "severity_labels.csv", TRUTH / "key" / "severity_sample.csv"
SEED, SIZE, PUBLIC = 23, 100, 30
SYNTHETIC = ("telecom", "automotive", "retail", "realestate")


def planted(name: str) -> dict[str, str]:
    """{sentence: "problem" or "praise"} as written in the generator."""
    module = runpy.run_path(str(ROOT / "data" / "generators" / f"{name}.py"))
    found = {}
    for topic, described in module["TOPICS"].items():
        texts = described[5] if isinstance(described, tuple) else described.texts
        for text in texts:
            found[text] = "praise" if "praise" in topic else "problem"
    for text in module.get("BACKGROUND", module.get("GENERAL", []))[:3]:
        found[text] = "problem"
    return found


def messages(name: str) -> list[tuple[int, str]]:
    profile = load_profile(name)
    if not db_file(name).exists():
        build_database(name)
    table, record = profile.column("record_id")
    text = profile.column("text")[1]
    with sqlite3.connect(db_file(name)) as db:
        return db.execute(f"SELECT {record}, {text} FROM {table} ORDER BY {record}").fetchall()


def candidates(rng: random.Random) -> list[list[dict]]:
    """For each synthetic dataset, one message for every planted sentence, mixed."""
    groups = []
    for name in SYNTHETIC:
        sentences = planted(name)
        by_sentence: dict[str, list] = {}
        for record_id, text in messages(name):
            inside = [s for s in sentences if s.lower() in text.lower()]
            if len(inside) == 1:  # a message with two subjects would be unclear to label
                by_sentence.setdefault(inside[0], []).append((record_id, text))
        group = [{"dataset": name, "record_id": chosen[0], "kind": sentences[sentence],
                  "message": chosen[1]}
                 for sentence in sorted(by_sentence)
                 for chosen in [rng.choice(by_sentence[sentence])]]
        rng.shuffle(group)
        groups.append(group)
    return groups


def public(rng: random.Random) -> list[dict]:
    if not (ROOT / "config" / "industries" / "complaints.yaml").exists():
        return []
    rows = messages("complaints")
    return [{"dataset": "complaints", "record_id": record_id, "kind": "problem",
             "message": text[:600]} for record_id, text in rng.sample(rows, min(PUBLIC, len(rows)))]


def build() -> list[dict]:
    rng = random.Random(SEED)
    chosen = public(rng)
    groups = candidates(rng)
    while len(chosen) < SIZE and any(groups):  # take from each dataset in turn
        for group in groups:
            if group and len(chosen) < SIZE:
                chosen.append(group.pop())
    rng.shuffle(chosen)
    for item in chosen:
        item["id"] = hashlib.sha256(f"{item['dataset']}:{item['record_id']}".encode()).hexdigest()[:8]
    return chosen


def filled(path: Path) -> bool:
    if not path.exists():
        return False
    with path.open(encoding="utf-8-sig", newline="") as file:
        return any((row.get("your_level") or "").strip() for row in csv.DictReader(file))


def write(path: Path, columns: list[str], rows: list[dict], encoding: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding=encoding, newline="") as file:
        writer = csv.DictWriter(file, columns, extrasaction="ignore")
        writer.writeheader()
        writer.writerows(rows)


if __name__ == "__main__":
    if filled(SHEET):
        sys.exit(f"{SHEET.name} already has levels in it: left as it is")
    rows = build()
    # utf-8 with a marker, so Excel shows the text correctly
    write(SHEET, ["id", "kind", "message", "your_level"],
          [{**row, "your_level": ""} for row in rows], "utf-8-sig")
    write(KEY, ["id", "dataset", "record_id", "kind"], rows, "utf-8")
    complaints = sum(row["dataset"] == "complaints" for row in rows)
    print(f"wrote {SHEET.name}: {len(rows)} messages, {complaints} of them public complaints")
