"""The public complaint loader. Every row here is invented; no real complaint is used."""
import csv
import runpy
import sqlite3
import zipfile
from datetime import date, timedelta
from pathlib import Path

import pytest
import yaml

from ips.contracts import IndustryProfile, Insight, Lineage
from ips.facts import Source
from ips.lineage import load as load_lineage

ROOT = Path(__file__).resolve().parents[1]
loader = runpy.run_path(str(ROOT / "data" / "generators" / "complaints.py"))
EXPORT = ["Date received", "Product", "Issue", "Consumer complaint narrative", "Complaint ID"]
API = ["date_received", "product", "issue", "complaint_what_happened", "complaint_id"]
ISSUES = ["Managing an account", "Opening an account", "Problem with a purchase"]


def rows(count: int, first: date, start_id: int = 1, us_dates: bool = False) -> list[list]:
    made = []
    for n in range(count):
        day = first + timedelta(days=n % 150)
        product = "Checking or savings account" if n % 3 else "Mortgage"
        text = "" if n % 10 == 9 else f"invented complaint {n}"
        made.append([day.strftime("%m/%d/%y") if us_dates else day.isoformat(), product,
                     ISSUES[n % 3 if n % 7 else 0] + ("'s" if n % 11 == 0 else ""), text,
                     start_id + n])
    return made


def write_csv(path: Path, header: list[str], body: list[list]) -> Path:
    with path.open("w", encoding="utf-8", newline="") as file:
        writer = csv.writer(file)
        writer.writerow(header)
        writer.writerows(body)
    return path


def test_both_header_and_date_styles_are_read_and_zip_files_opened(tmp_path):
    one = write_csv(tmp_path / "a.csv", EXPORT, rows(60, date(2026, 3, 1)))
    two = write_csv(tmp_path / "b.csv", API, rows(60, date(2026, 3, 1), 1000, us_dates=True))
    packed = tmp_path / "b.zip"
    with zipfile.ZipFile(packed, "w") as archive:
        archive.write(two, "b.csv")
    found = loader["read_rows"]([one, packed])
    assert {row["complaint_id"] for row in found} >= {2, 1001}
    assert all(row["narrative"] and row["product"] == "Checking or savings account"
               for row in found)
    assert all(row["received_on"].startswith("2026-") for row in found)


def test_the_sample_is_the_same_every_time_and_stays_inside_the_last_26_weeks(tmp_path):
    body = rows(900, date(2026, 1, 1))
    found = loader["read_rows"]([write_csv(tmp_path / "a.csv", EXPORT, body)])
    first = loader["sample"](found, 100)
    assert first == loader["sample"](list(reversed(found)), 100)
    assert len(first) == 100
    latest = max(date.fromisoformat(row["received_on"]) for row in found)
    assert all(date.fromisoformat(row["received_on"]) > latest - timedelta(weeks=26)
               for row in first)


def test_a_file_with_no_complaint_text_is_refused(tmp_path):
    body = [[r[0], r[1], r[2], "", r[4]] for r in rows(30, date(2026, 3, 1))]
    with pytest.raises(ValueError, match="no complaint text"):
        loader["read_rows"]([write_csv(tmp_path / "a.csv", EXPORT, body)])


def test_loading_builds_inputs_that_trace_back_to_records(tmp_path):
    source = write_csv(tmp_path / "a.csv", EXPORT, rows(900, date(2026, 3, 1)))
    loader["load"]([source], root=tmp_path, size=300)
    profile = IndustryProfile(**yaml.safe_load(
        (tmp_path / "config" / "industries" / "complaints.yaml").read_text(encoding="utf-8")))
    assert "value" not in profile.concepts and "rating" not in profile.concepts
    database = tmp_path / "data" / "complaints.db"
    with sqlite3.connect(database) as db:
        assert db.execute("SELECT COUNT(*) FROM complaints").fetchone()[0] == 300
    import json
    insights = [Insight(**item) for item in json.loads(
        (tmp_path / "data" / "insights" / "complaints.json").read_text(encoding="utf-8"))]
    lines = load_lineage(tmp_path / "data" / "lineage" / "complaints.yaml")
    assert 1 < len(insights) <= 8
    seen = Source(database, profile)
    for insight in insights:
        found = seen.facts_for(insight, lines[insight.insight_id])
        assert found.problem is None and found.facts.matched_entities > 0, insight.title


def test_the_database_can_be_rebuilt_from_the_kept_sample(tmp_path):
    source = write_csv(tmp_path / "a.csv", EXPORT, rows(900, date(2026, 3, 1)))
    loader["load"]([source], root=tmp_path, size=200)
    again = tmp_path / "again.db"
    loader["build"](again, sample_file=tmp_path / "data" / "complaints_sample.csv")
    with sqlite3.connect(again) as db:
        assert db.execute("SELECT COUNT(*) FROM complaints").fetchone()[0] == 200
