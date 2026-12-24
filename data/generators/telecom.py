"""The synthetic telecom dataset (INR). Invented data: no real customers or results.

Planted on purpose: a rare safety problem, a frequent trivial one, a fast-growing one among
high-value customers, a large steady one, a duplicate pair, a claim that is off, a claim the
data contradicts, a tiny sample, praise, and a declining problem.
"""
from pathlib import Path

from ips import synth
from ips.synth import DECLINING, GROWING, Topic

NAME = "telecom"
SEED = 2026
CUSTOMERS = 5000
RECORDS = 12000

TOPICS = {
    "esim_activation": Topic(700, 400, shape=GROWING, value=1.6, bad=0.15, ratings=(1, 2), texts=[
        "eSIM QR code fails every time, I have no network",
        "Activation of the eSIM stuck for two days, cannot make calls",
        "Switched to eSIM and now my phone says no service",
        "Great, the eSIM QR code expired before it ever worked",
        "Store could not activate my eSIM either, I am without a number",
        "eSIM not activating",
        "After moving to eSIM I cannot receive the bank codes I need to log in anywhere",
        "The activation page just spins and spins, very impressive",
    ]),
    "double_charge": Topic(1300, 700, bad=0.09, ratings=(1, 1, 2, 3), texts=[
        "I was charged twice for this month",
        "My bill shows the same pack two times",
        "Double debit on my account, please refund",
        "Why is there an extra charge I never asked for?",
        "Billing amount does not match my plan",
        "Money taken twice",
        "Love paying for the same pack twice, truly generous of me",
        "The refund for the duplicate payment has still not arrived",
    ]),
    "app_colour": Topic(2000, 900, value=0.9, ratings=(2, 3, 4), texts=[
        "I do not like the new colour of the app",
        "The purple theme looks odd, bring back blue",
        "New app colours are a bit much",
        "Lovely, now the app looks like a toffee wrapper",
        "Icon colour is strange",
        "Could you offer the old theme as an option",
        "The new shade is not to my taste but the app works",
    ]),
    "router_overheating": Topic(18, 14, bad=0.10, ratings=(1,), texts=[
        "The router got so hot it left a burn mark on the shelf",
        "Smell of burning plastic from the router last night",
        "Router was too hot to touch and the casing has melted a bit",
        "My child nearly burnt a hand on your router",
        "Smoke came out of the router adapter and I pulled the plug",
    ]),
    "speed_praise": Topic(900, 500, value=1.3, bad=0.02, ratings=(4, 5), texts=[
        "5G speed at home is excellent, I cancelled my old connection",
        "Downloads are so fast now, very happy",
        "Video calls are smooth even on the train",
        "Best network in my area, I told my friends to switch",
        "Speed is great",
        "I can finally work from my village without drops, thank you",
    ]),
    "roaming_pack": Topic(6, 4, value=2.5, ratings=(1, 2), texts=[
        "Roaming pack did not activate abroad and I paid full rates",
        "Landed overseas and the roaming pack was not working",
        "No roaming service although I bought the pack",
    ]),
    "call_drops": Topic(900, 400, shape=DECLINING, bad=0.07, texts=[
        "Calls drop in the middle of a sentence",
        "I have to redial three times to finish one call",
        "Call cuts off near the market every day",
        "Voice breaks and then the call ends",
        "Call drop again",
        "Marvellous, my longest call this week was forty seconds",
    ]),
    "recharge_failure": Topic(600, 300, shape=DECLINING, texts=[
        "Recharge failed but money was deducted",
        "Prepaid recharge does not reflect on my number",
        "Payment went through yet the pack is not active",
        "Recharge stuck in pending",
        "Had to recharge again because the first one vanished",
    ]),
    "store_wait": Topic(500, 250, texts=[
        "Waited an hour at the store for a simple change",
        "Long queue and only one counter open",
        "The store token system is very slow",
        "Stood in line so long my parking expired",
        "Too much waiting at your outlet",
    ]),
    "indoor_coverage": Topic(700, 350, bad=0.08, texts=[
        "No signal inside my flat",
        "I have to stand on the balcony to get network",
        "Coverage indoors is very weak since the new building came up",
        "One bar in the bedroom, none in the kitchen",
        "Signal vanishes as soon as I step inside",
    ]),
    "staff_praise": Topic(400, 250, value=1.1, bad=0.02, ratings=(4, 5), texts=[
        "The store staff sorted everything out with a smile",
        "Your helpline person was patient and clear",
        "Very helpful technician, fixed it the same day",
        "Good service at the counter",
    ]),
}
BACKGROUND = [
    "How do I change my billing date", "Please tell me about your family plans",
    "I want to update my address", "When does my current pack expire",
    "Can I get a copy of last year's invoice", "Asked about upgrading the plan",
    "Do you have an annual prepaid option", "How can I port a second number to you",
    "What is the fair usage limit on my plan",
]


def contents(world: synth.World) -> tuple[list[dict], list[dict]]:
    """The insights an upstream engine might have produced, with their lineage."""
    def near(value: int) -> int:  # a claim rounded the way a report would round it
        return max(1, round(value, -1) if value > 20 else value)

    plain = {"TEL-01": "esim_activation", "TEL-02": "double_charge", "TEL-03": "app_colour",
             "TEL-04": "router_overheating", "TEL-05": "speed_praise", "TEL-06": "roaming_pack",
             "TEL-07": "call_drops", "TEL-08": "recharge_failure", "TEL-09": "store_wait",
             "TEL-11": "indoor_coverage", "TEL-12": "staff_praise"}
    covered = near(world.count("indoor_coverage"))
    insights = [
        synth.insight("TEL-01", "eSIM activation is failing",
                      "Customers switching to eSIM report that activation fails.",
                      claims=[("distinct_entities", near(world.count("esim_activation"))),
                              ("growth_ratio", round(world.growth("esim_activation"), 1))]),
        synth.insight("TEL-02", "Bills show double charges",
                      "Customers report being charged twice or for things they did not ask for.",
                      claims=[("distinct_entities", near(world.count("double_charge"))),
                              ("share", round(world.share("double_charge"), 2))]),
        synth.insight("TEL-03", "New app colours are disliked",
                      "Customers comment unfavourably on the new colour theme of the app.",
                      claims=[("distinct_entities", near(world.count("app_colour")))]),
        synth.insight("TEL-04", "Routers are overheating",
                      "Some customers report routers getting dangerously hot.",
                      claims=[("distinct_entities", world.count("router_overheating"))]),
        synth.insight("TEL-05", "5G speed is winning praise",
                      "Customers on 5G plans praise speed and call quality.", polarity="positive",
                      claims=[("share", round(world.share("speed_praise"), 2))]),
        synth.insight("TEL-06", "Roaming packs fail abroad",
                      "Roaming packs do not activate for some travellers."),
        synth.insight("TEL-07", "Calls are dropping",
                      "Customers report calls cutting off mid-conversation."),
        synth.insight("TEL-08", "Recharge failures have doubled",
                      "Prepaid recharges that fail have doubled in the last month.",
                      claims=[("growth_ratio", 2.0)]),
        synth.insight("TEL-09", "Store waiting times are long",
                      "Customers complain about queues at stores.",
                      claims=[("distinct_entities", round(world.count("store_wait") * 1.5))]),
        synth.insight("TEL-10", "Customers demand refunds for wrong charges",
                      "Angry customers ask for money back after incorrect billing.",
                      claims=[("distinct_entities", near(world.count("double_charge", 2)))]),
        synth.insight("TEL-11", "Indoor coverage is weak",
                      f"About {covered} customers cannot get a usable signal indoors."),
        synth.insight("TEL-12", "Store and helpline staff are praised",
                      "Customers thank staff for quick, patient help.", polarity="positive"),
    ]
    lines = [synth.lineage(key, "interactions", f"category = '{category}'")
             for key, category in plain.items() if key != "TEL-05"]
    lines.append(synth.lineage(
        "TEL-05", "interactions",
        "interactions.category = 'speed_praise' AND customers.plan LIKE '5G%'",
        joins=[("customers", "interactions.customer_id = customers.customer_id")]))
    lines.append(synth.lineage("TEL-10", "interactions",
                               "category = 'double_charge' AND rating <= 2"))
    return insights, sorted(lines, key=lambda line: line["insight_id"])


def build(db_path: Path, inputs_folder: Path | None = None) -> None:
    listed = sum(topic.records for topic in TOPICS.values())
    world = synth.simulate(seed=SEED, entities=CUSTOMERS, typical_value=450, topics=TOPICS,
                           background=RECORDS - listed, background_texts=BACKGROUND)
    five_g = set(world.pools["speed_praise"])
    customers = []
    for who in range(1, CUSTOMERS + 1):
        plan = world.rng.choice(["5G Standard", "5G Premium"] if who in five_g else
                                ["4G Basic", "4G Plus", "5G Standard", "Fibre Home"])
        left = world.bad_on.get(who)
        customers.append((who, plan, world.values[who], "churned" if left else "active",
                          left.isoformat() if left else None))
    synth.write_db(db_path, {
        "customers": ("customer_id INTEGER PRIMARY KEY, plan TEXT, monthly_value INTEGER, "
                      "status TEXT, churned_on TEXT", customers),
        "interactions": ("interaction_id INTEGER PRIMARY KEY, customer_id INTEGER, "
                         "created_on TEXT, category TEXT, rating INTEGER, text TEXT",
                         [(r.id, r.entity, r.day.isoformat(), r.category, r.rating, r.text)
                          for r in world.records]),
    })
    if inputs_folder:
        synth.write_inputs(inputs_folder, NAME, *contents(world))


if __name__ == "__main__":
    data = Path(__file__).resolve().parents[1]
    build(data / f"{NAME}.db", inputs_folder=data)
    print(f"Wrote {data / f'{NAME}.db'} and its insights and lineage")
