# Insight Prioritization System

Gives every customer-feedback insight a 0-100 priority score, ranks them, and ties each
score to the data behind it.

Work in progress. So far: the written scoring rule ([docs/scoring.md](docs/scoring.md)),
data contracts, pure scoring, lineage with guarded read-only SQL, and one small synthetic
telecom dataset. Severity labels and the screens are not built yet.

## Try it

Needs [uv](https://docs.astral.sh/uv/).

```
uv run ips score telecom               # score the synthetic dataset from real SQL
uv run ips score telecom --sql TEL-01  # show the query behind one insight
uv run ips examples                    # hand-typed illustrative cases
uv run pytest
```

All datasets here are synthetic: no real customers, complaints or results.
