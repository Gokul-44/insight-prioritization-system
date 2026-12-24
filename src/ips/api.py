"""The HTTP API: the ranking as JSON, for another system to read.

    uv run ips api            then open http://localhost:8000/docs

It uses saved model answers only, so a request never spends the model allowance.
"""
from fastapi import FastAPI, HTTPException

from ips import pipeline
from ips.contracts import Output

app = FastAPI(title="Insight Prioritization System", version="1.0")


def scorable() -> list[str]:
    return [name for name in pipeline.datasets()
            if pipeline.data_file(name, "data", "insights", "{name}.json").exists()]


@app.get("/datasets")
def datasets() -> list[str]:
    return scorable()


@app.get("/datasets/{name}/ranking")
def ranking(name: str) -> dict:
    if name not in scorable():  # also keeps file paths out of the name
        raise HTTPException(404, f"no dataset called {name!r}")
    outcome = pipeline.run(name, offline=True)
    insights: list[Output] = sorted(pipeline.outputs(outcome),
                                    key=lambda item: (item.lane, item.rank, item.insight_id))
    return {"dataset": name, "as_of": outcome.as_of.isoformat(), "insights": insights}
