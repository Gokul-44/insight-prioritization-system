# Insight Prioritization System

Gives every customer-feedback insight a 0-100 priority score, ranks them, and ties each
score to the data behind it.

Work in progress. So far: the written scoring rule ([docs/scoring.md](docs/scoring.md)),
the data contracts and the pure scoring function.

## Try it

Needs [uv](https://docs.astral.sh/uv/).

```
uv run ips examples
uv run pytest
```
