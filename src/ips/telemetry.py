"""A record of each run, so a number on screen can be traced to what produced it."""
import hashlib
import json
from pathlib import Path

from ips.contracts import Output


def file_hash(path: Path) -> str:
    """A short fingerprint of a file's contents."""
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()[:16]


def output_hash(items: list[Output]) -> str:
    """The same results give the same hash, whenever they were computed."""
    plain = [item.model_dump(exclude={"run_id"}) for item in items]
    return hashlib.sha256(json.dumps(plain, sort_keys=True, default=str).encode()).hexdigest()[:16]


def write_record(folder: Path, record: dict) -> None:
    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    (folder / f"{record['run_id']}.json").write_text(
        json.dumps(record, indent=2, default=str), encoding="utf-8")


def read_records(folder: Path, limit: int = 50) -> list[dict]:
    """The most recent run records, newest first."""
    files = sorted(Path(folder).glob("*.json"), key=lambda p: p.stat().st_mtime_ns,
                   reverse=True)
    return [json.loads(p.read_text(encoding="utf-8")) for p in files[:limit]]
