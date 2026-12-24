"""Make the small synthetic telecom database. Same seed, same data, every time.

All of it is invented for the demo: no real customers, complaints or results.
The planted patterns are listed in SCENARIOS.
"""
import math
import random
import sqlite3
from datetime import date, timedelta
from pathlib import Path

SEED = 2026
CUSTOMERS = 1500
BACKGROUND_RECORDS = 900
START = date(2026, 6, 22)  # a Monday; 26 weeks of data follow
WEEKS = 26
PLANS = ["4G Basic", "4G Plus", "5G Standard", "5G Premium", "Fibre Home"]

FLAT = [1.0] * WEEKS
GROWING = [1.0] * 22 + [3.0] * 4
DECLINING = [1.6] * 14 + [1.0] * 8 + [0.35] * 4

# category: (records, customers, weekly shape, value factor, churn chance, ratings, texts)
SCENARIOS = {
    "router_overheating": (9, 6, FLAT, 1.0, 0.10, (1, 1), [
        "The router got so hot it left a burn mark on the shelf",
        "Smell of burning plastic from the router last night",
        "Router was too hot to touch and the casing has melted a bit",
        "My child nearly burnt a hand on your router",
    ]),
    "esim_activation": (230, 180, GROWING, 1.6, 0.14, (1, 2), [
        "eSIM QR code fails every time, I have no network",
        "Activation of the eSIM stuck for two days, cannot make calls",
        "Switched to eSIM and now my phone says no service",
        "Great, the eSIM QR code expired before it ever worked",
        "Store could not activate my eSIM either, I am without a number",
    ]),
    "double_charge": (430, 300, FLAT, 1.0, 0.09, (1, 3), [
        "I was charged twice for this month",
        "My bill shows the same pack two times",
        "Double debit on my account, please refund",
        "Why is there an extra charge I never asked for?",
        "Billing amount does not match my plan",
    ]),
    "app_colour": (540, 350, FLAT, 0.9, 0.05, (2, 4), [
        "I do not like the new colour of the app",
        "The purple theme looks odd, bring back blue",
        "New app colours are a bit much",
        "Lovely, now the app looks like a toffee wrapper",
    ]),
    "speed_praise": (210, 170, FLAT, 1.3, 0.02, (4, 5), [
        "5G speed at home is excellent, I cancelled my old broadband",
        "Downloads are so fast now, very happy",
        "Video calls are smooth even on the train",
        "Best network in my area, I told my friends to switch",
    ]),
    "roaming_pack": (4, 3, FLAT, 2.5, 0.05, (1, 2), [
        "Roaming pack did not activate abroad and I paid full rates",
        "Landed overseas and the roaming pack was not working",
    ]),
    "call_drops": (160, 120, DECLINING, 1.0, 0.07, (1, 3), [
        "Calls drop in the middle of a sentence",
        "I have to redial three times to finish one call",
        "Call cuts off near the market every day",
    ]),
}
BACKGROUND = [
    "How do I change my billing date?",
    "Please tell me about your family plans",
    "I want to update my address",
    "When does my current pack expire?",
    "Can I get a copy of last year's invoice?",
    "Asked about upgrading the plan, waiting for a callback",
]
OPENINGS = ["", "", "Hi, ", "Hello team, ", "Honestly, ", "Again: "]
ENDINGS = ["", "", ".", ". Please help.", "!!", ". Not happy.", " pls check"]


def message(rng: random.Random, texts: list[str]) -> str:
    text = rng.choice(OPENINGS) + rng.choice(texts)
    if rng.random() < 0.2:  # a typing slip
        i = rng.randrange(1, len(text) - 2)
        text = text[:i] + text[i + 1] + text[i] + text[i + 2:]
    return text + rng.choice(ENDINGS)


def a_day(rng: random.Random, shape: list[float]) -> date:
    week = rng.choices(range(WEEKS), weights=shape)[0]
    return START + timedelta(weeks=week, days=rng.randrange(7))


def build(db_path: Path) -> None:
    rng = random.Random(SEED)
    everyone = list(range(1, CUSTOMERS + 1))
    unused = everyone.copy()
    rng.shuffle(unused)

    records, factor, churn, plan = [], {}, {}, {}
    for category, (count, size, shape, value, chance, ratings, texts) in SCENARIOS.items():
        pool, unused = unused[:size], unused[size:]
        for who in pool:
            factor[who], churn[who] = value, chance
            if category == "speed_praise":
                plan[who] = rng.choice(["5G Standard", "5G Premium"])
        for who in pool + rng.choices(pool, k=count - size):
            records.append((a_day(rng, shape), who, category, rng.randint(*ratings),
                            message(rng, texts)))
    for _ in range(BACKGROUND_RECORDS):
        records.append((a_day(rng, FLAT), rng.choice(everyone), "general",
                        rng.randint(3, 5), message(rng, BACKGROUND)))
    records.sort(key=lambda record: (record[0], record[1]))

    first_contact = {}
    for when, who, *_ in records:
        first_contact.setdefault(who, when)

    end = START + timedelta(weeks=WEEKS, days=-1)
    customers = []
    for who in everyone:
        value = round(rng.lognormvariate(math.log(450), 0.35) * factor.get(who, 1.0))
        left_on = None
        if who in first_contact and rng.random() < churn.get(who, 0.05):
            span = (end - first_contact[who]).days
            left_on = first_contact[who] + timedelta(days=rng.randint(0, span))
        customers.append((who, plan.get(who) or rng.choice(PLANS), value,
                          "churned" if left_on else "active",
                          left_on.isoformat() if left_on else None))

    db_path = Path(db_path)
    db_path.unlink(missing_ok=True)
    connection = sqlite3.connect(db_path)
    connection.executescript("""
        CREATE TABLE customers (
            customer_id INTEGER PRIMARY KEY, plan TEXT, monthly_value INTEGER,
            status TEXT, churned_on TEXT);
        CREATE TABLE interactions (
            interaction_id INTEGER PRIMARY KEY, customer_id INTEGER, created_on TEXT,
            category TEXT, rating INTEGER, text TEXT);
    """)
    connection.executemany("INSERT INTO customers VALUES (?, ?, ?, ?, ?)", customers)
    connection.executemany(
        "INSERT INTO interactions VALUES (?, ?, ?, ?, ?, ?)",
        [(number, who, when.isoformat(), category, rating, text)
         for number, (when, who, category, rating, text) in enumerate(records, 1)])
    connection.commit()
    connection.close()


if __name__ == "__main__":
    target = Path(__file__).resolve().parents[1] / "telecom.db"
    build(target)
    print(f"Wrote {target}")
