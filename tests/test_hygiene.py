"""The engine must stay industry-neutral, and scoring must stay pure."""
import ast
import re
from pathlib import Path

ENGINE = Path(__file__).resolve().parents[1] / "src" / "ips"

INDUSTRY_WORDS = (
    "telecom", "esim", "sim", "broadband", "automotive", "vehicle", "dealer",
    "warranty", "retail", "shopper", "real estate", "booking", "property",
    "bank", "banking", "insurance", "loan", "mortgage",
)


def test_engine_has_no_industry_names():
    pattern = re.compile(r"\b(" + "|".join(INDUSTRY_WORDS) + r")s?\b", re.IGNORECASE)
    found = [f"{path.name}: {match.group(0)}"
             for path in ENGINE.rglob("*.py")
             for match in pattern.finditer(path.read_text(encoding="utf-8"))]
    assert not found, found


def test_scoring_module_does_no_io():
    tree = ast.parse((ENGINE / "score.py").read_text(encoding="utf-8"))
    imported = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            imported |= {alias.name for alias in node.names}
        elif isinstance(node, ast.ImportFrom):
            imported.add(node.module)
    assert imported <= {"math", "ips.config", "ips.contracts"}, imported
