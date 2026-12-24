"""The small HTTP API. It never calls the model."""
from fastapi.testclient import TestClient

from ips.api import app

client = TestClient(app)


def test_lists_the_datasets_that_can_be_scored():
    found = client.get("/datasets")
    assert found.status_code == 200
    assert "telecom" in found.json()


def test_returns_every_insight_with_a_score_in_the_documented_shape():
    found = client.get("/datasets/telecom/ranking")
    assert found.status_code == 200
    body = found.json()
    assert body["dataset"] == "telecom" and len(body["insights"]) == 12
    first = body["insights"][0]
    assert {"insight_id", "score", "rank", "lane", "band", "factors", "confidence",
            "claim_status", "evidence", "reason"} <= set(first)


def test_an_unknown_or_unsafe_name_is_refused():
    assert client.get("/datasets/nothing/ranking").status_code == 404
    assert client.get("/datasets/..%5C..%5Cx/ranking").status_code == 404
