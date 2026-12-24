"""Public US complaint data (CFPB), loaded from files you download yourself.

    uv run python data/generators/complaints.py FILE [FILE ...]

Accepts the .csv or .zip exports from the CFPB's official site. It keeps bank-account and
card complaints that have written text, takes a repeatable sample from the last 26 weeks of
what you downloaded, and keeps that sample in data/complaints_sample.csv so the database can
be rebuilt without the large files.

This is real data, but not a representative sample, with no money or outcome information.
"""
import csv
import hashlib
import io
import json
import sys
import zipfile
from collections import Counter
from datetime import date, datetime, timedelta
from pathlib import Path

from ips import mapper, synth

NAME = "complaints"
ROOT = Path(__file__).resolve().parents[2]
PRODUCTS = ("Checking or savings account", "Credit card")
SIZE = 2000
INSIGHTS = 8
FIELDS = ["complaint_id", "received_on", "product", "issue", "narrative"]
# the two header styles the site has used, with spaces and underscores removed
HEADERS = {"complaintid": "complaint_id", "datereceived": "received_on", "product": "product",
           "issue": "issue", "consumercomplaintnarrative": "narrative",
           "complaintwhathappened": "narrative"}


def _day(text: str) -> str:
    text = text.strip()[:10]
    for pattern in ("%Y-%m-%d", "%m/%d/%Y", "%m/%d/%y"):
        try:
            return datetime.strptime(text, pattern).date().isoformat()
        except ValueError:
            continue
    raise ValueError(f"not a date: {text!r}")


def _open(path: Path):
    """The text lines of a .csv file, or of the first .csv inside a .zip."""
    if Path(path).suffix.lower() == ".zip":
        archive = zipfile.ZipFile(path)
        name = next(n for n in archive.namelist() if n.lower().endswith(".csv"))
        return io.TextIOWrapper(archive.open(name), encoding="utf-8-sig", newline="")
    return open(path, encoding="utf-8-sig", newline="")


def read_rows(paths: list[Path], products: tuple[str, ...] = PRODUCTS) -> list[dict]:
    csv.field_size_limit(10_000_000)
    found: dict[int, dict] = {}
    for path in paths:
        with _open(path) as file:
            reader = csv.DictReader(file)
            names = {column: HEADERS.get(column.lower().replace(" ", "").replace("_", ""))
                     for column in reader.fieldnames or []}
            missing = set(FIELDS) - set(names.values())
            if missing:
                raise ValueError(f"{Path(path).name} has no column for: {', '.join(sorted(missing))}")
            for raw in reader:
                row = {names[column]: value for column, value in raw.items() if names.get(column)}
                text = " ".join((row["narrative"] or "").split())
                if text and row["product"] in products and row["issue"]:
                    number = int(row["complaint_id"])
                    found[number] = {"complaint_id": number, "received_on": _day(row["received_on"]),
                                     "product": row["product"], "issue": row["issue"],
                                     "narrative": text}
    if not found:
        raise ValueError("no complaint text found for: " + ", ".join(products))
    return [found[number] for number in sorted(found)]


def sample(rows: list[dict], size: int = SIZE) -> list[dict]:
    """The same complaints every time: smallest hashes among the last 26 weeks."""
    latest = date.fromisoformat(max(row["received_on"] for row in rows))
    after = (latest - timedelta(weeks=26)).isoformat()
    recent = [row for row in rows if row["received_on"] > after]
    recent.sort(key=lambda row: hashlib.sha256(str(row["complaint_id"]).encode()).hexdigest())
    return sorted(recent[:size], key=lambda row: row["complaint_id"])


def contents(rows: list[dict]) -> tuple[list[dict], list[dict]]:
    """One insight for each of the busiest issues. Chosen by count, not by judgement."""
    latest = date.fromisoformat(max(row["received_on"] for row in rows))
    window = {"start": (latest - timedelta(days=83)).isoformat(), "end": latest.isoformat()}
    busiest = Counter((row["product"], row["issue"]) for row in rows)
    chosen = sorted(busiest, key=lambda pair: (-busiest[pair], pair))[:INSIGHTS]
    insights, lines = [], []
    for n, (product, issue) in enumerate(chosen, 1):
        key = f"CMP-{n:02d}"
        insights.append(synth.insight(
            key, issue, f"Consumers describe: {issue.lower()} ({product.lower()})."))
        quoted = [value.replace("'", "''") for value in (product, issue)]
        lines.append({"insight_id": key, "source_table": "complaints",
                      "filter": f"product = '{quoted[0]}' AND issue = '{quoted[1]}'",
                      "joins": [], "window": window, "generated_by": "issue-category"})
    return insights, lines


def build(db_path: Path, inputs_folder: Path | None = None,
          sample_file: Path | None = None) -> None:
    path = Path(sample_file or ROOT / "data" / "complaints_sample.csv")
    if not path.exists():
        raise ValueError("no complaint sample yet: load the downloaded files first")
    with path.open(encoding="utf-8", newline="") as file:
        rows = list(csv.DictReader(file))
    synth.write_db(db_path, {"complaints": (
        "complaint_id INTEGER PRIMARY KEY, received_on TEXT, product TEXT, issue TEXT, "
        "narrative TEXT", [tuple(row[name] for name in FIELDS) for row in rows])})
    if inputs_folder:
        synth.write_inputs(inputs_folder, NAME, *contents(rows))


PROFILE = {
    "name": NAME, "currency": "", "noun": "complaints",
    "notice": "Public complaints published by the US Consumer Financial Protection Bureau. "
              "Unverified, not a representative sample, with no money or outcome data.",
    "concepts": {"record_id": "complaints.complaint_id",
                 "entity_id": "complaints.complaint_id",
                 "event_time": "complaints.received_on", "text": "complaints.narrative"},
}


def load(paths: list[Path], root: Path = ROOT, size: int = SIZE) -> int:
    rows = sample(read_rows(paths), size)
    data = Path(root) / "data"
    data.mkdir(parents=True, exist_ok=True)
    kept = data / "complaints_sample.csv"
    with kept.open("w", encoding="utf-8", newline="") as file:
        writer = csv.DictWriter(file, FIELDS)
        writer.writeheader()
        writer.writerows(rows)
    build(data / f"{NAME}.db", inputs_folder=data, sample_file=kept)
    mapper.save(Path(root) / "config" / "industries", NAME, PROFILE,
                "test confirmation (written by the assistant; not yet checked by a person)")
    return len(rows)


if __name__ == "__main__":
    if len(sys.argv) < 2:
        sys.exit(__doc__)
    try:
        count = load([Path(argument) for argument in sys.argv[1:]])
    except (ValueError, OSError, StopIteration) as error:
        sys.exit(f"Could not load: {error}")
    print(f"Loaded {count} complaints. They now appear in the app as 'complaints'.")
