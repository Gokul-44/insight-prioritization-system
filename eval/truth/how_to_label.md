# What to fill in

Do both jobs **before** opening the app or anything in `eval/results/`. Do not open the
`key` folder until you have finished.

## 1. Priority tiers (one file per industry)

`telecom.yaml`, `automotive.yaml`, `retail.yaml`, `realestate.yaml`. Write a number after
every `tier:`.

| Tier | Meaning |
|---|---|
| 1 | Must be dealt with first |
| 2 | Plan for it |
| 3 | Keep an eye on it |
| 4 | Can be left |

## 2. Message severity (`severity_labels.csv`)

**First** load the public complaints, if you can get them (see `README.md`), then make the
sheet again with `uv run python eval/labelling.py`, so that 30 of the 100 are complaints.
A sheet with any level already filled in is not replaced.

Open it in Excel or Notepad. Write 0, 1, 2, 3 or 4 in the `your_level` column, then save it
as CSV. The `kind` column says which scale to use.

| Level | kind = problem | kind = praise |
|---|---|---|
| 0 | Cosmetic (or not a complaint at all) | Trivial praise |
| 1 | Annoyance | Pleasant |
| 2 | Extra effort or workaround | Saves clear effort |
| 3 | Core need blocked or money lost | Main reason to stay or buy |
| 4 | Injury or danger, legal action or arrest, or a loss that cannot be undone | Life-changing or strong advocacy |

Mentioning a law, threatening to sue or a money dispute alone is not level 4.

Rate how serious it is for the person who wrote it, from the words only. If unsure, pick the
closest and move on.
