# Insight Prioritization System

Gives every customer-feedback insight a 0-100 priority score, ranks them, and ties each
score to the data behind it.

Database queries work out the counts and a fixed formula works out the score. An open-weight
language model does language work only: it rates how bad each message is (0 to 4), reads
numbers claimed in a written summary, proposes column mappings and suggests an owner and
next step. Its ratings and the claims it reads are inputs to the score; it never writes a
score.

## Run it

Needs [uv](https://docs.astral.sh/uv/) and, the first time, an internet connection to
install the libraries.

```powershell
uv run ips demo
```

This builds the demo databases and opens the app at http://localhost:8501. No API key is
needed: saved model answers are included. To have new messages read by the model, copy
`.env.example` to `.env` and put a [Groq](https://console.groq.com) key after
`GROQ_API_KEY=`. `.env` is never committed.

| Screen | What it shows |
|---|---|
| Home | What to act on first, why, who owns it and the next step |
| Why this score | Stated against found numbers, the four factors, the messages, the query that picks the records |
| Live lab | Add complaints or an insight, or try other weights, and see what moves |
| Time machine | Past weeks re-scored from the messages dated up to each week, against counting |
| Run records | What each run read, how long it took, and every model call |
| New data | Point it at another database: proposed mapping, checks, a person confirms |
| Trust report | What has been measured, what failed, and the limits |

## How a score is built

Four factors, each 0 to 100: how many are affected, how bad it is, whether it is growing,
and what is at stake (their worth and what happens to them afterwards). Their weighted
average is reduced when the insight's claims or records cannot be trusted. Three or more
confirmed safety-level cases lift a problem to the top band. The full rule is in
[docs/scoring.md](docs/scoring.md). It was frozen with the git tag `scoring-v1` before the
unseen data was made.

## Other commands

```powershell
uv run ips score telecom                  # the ranking in the terminal
uv run ips score telecom --sql TEL-01     # the query behind one insight
uv run ips add telecom TEL-06 --count 60  # change the database from outside the app
uv run ips data telecom                   # put a demo database back to its start
uv run ips api                            # the ranking as JSON, documented at /docs
uv run pytest                             # the tests
```

## Data

| Set | What it is |
|---|---|
| `telecom`, `automotive`, `retail` | Invented. Used while building, with planted patterns |
| `realestate` | Invented. Made after the rules were frozen |
| `complaints` | Real public complaints, loaded from files you download yourself |

No data here comes from a real company or customer. For real complaints, download exports
from the US Consumer Financial Protection Bureau's official
[Narratives Archive](https://www.consumerfinance.gov/foia-requests/foia-electronic-reading-room/cfpb-consumer-complaint-database-narratives-archive/)
(publication of complaint text ended on 14 August 2026), then run:

```powershell
uv run python data/generators/complaints.py PATH_TO_DOWNLOADED_FILE
```

## Evaluation

The method was written before the freeze: [eval/protocol.md](eval/protocol.md). Every run is
saved in `eval/results/`, and the Trust report screen is built from those files only.
`uv run python eval/run.py --help` lists the steps; each one that calls the model checks the
free daily limit first.

Where it stands on 25 December 2026:

| Test | Result |
|---|---|
| Weights changed by up to 25%, 1,000 times | Met: top 3 kept in 100% of trials on all four data sets |
| Planted false claims | Not met: 9 of 10 caught, no false alarms |
| Second open-weight model gives the same top 3 | Not met: 2 of 3 shared on one data set, 1 of 3 on the other three |
| Fresh AI runs label at least 95% of messages the same | Missed: 62% the same across 3 runs |
| Fresh AI runs move no score by more than 2 points | Missed: up to 7.5 points |
| Fresh AI runs keep the same top 3 | So far yes, in 3 of the 5 planned runs (one data set) |
| Ranking quality, severity agreement, agreement between people | Not measured |

The telecom, automotive and retail priority sheets were left blank on purpose. The real estate
and message sheets are not filled in. At most one person rates items. The public bank
complaints were not loaded.

## Limits

- Mostly invented data, written by the same person as the rules.
- The weights are a business judgement, not learned from outcomes.
- Customers who never complain are invisible.
- A difference in outcomes shows that two things go together, not that one causes the other.
- A wrong but consistent lineage filter still needs a person to notice it.
- Severity reads a sample of up to 25 messages for each insight.
- A second open-weight model did not give the same top 3 on any data set, and the safety
  minimum depends on how the model rates each message. Safety cases need a person's check.

More in [docs/limits.md](docs/limits.md). Likely questions and short answers are in
[docs/questions.md](docs/questions.md), and a 10-minute demo in
[docs/demo_script.md](docs/demo_script.md).
