"""The synthetic retail dataset (EUR). Invented data: no real shoppers or results.

Planted on purpose: a rare safety problem, a frequent trivial one, a fast-growing one among
high-spending shoppers, a large steady one, a duplicate pair, a claim that is off, a claim
the data contradicts, a tiny sample, praise, and a declining problem.
"""
from datetime import timedelta
from pathlib import Path

from ips import synth
from ips.synth import DECLINING, END, GROWING, START, Topic

NAME = "retail"
SEED = 2028
CUSTOMERS = 6000
RECORDS = 9000
ORDERS = 20000
RETURNS = 2500

TOPICS = {
    "checkout_failure": Topic(620, 450, shape=GROWING, value=1.7, bad=0.15, ratings=(1, 2), texts=[
        "Checkout in the app crashes when I press pay",
        "Payment page goes blank and the basket is emptied",
        "Cannot complete my order, it errors every time",
        "Wonderful, the pay button does absolutely nothing",
        "Checkout broken",
        "I gave up and bought it elsewhere because payment kept failing",
    ]),
    "late_delivery": Topic(1300, 900, bad=0.09, ratings=(1, 1, 2, 3), texts=[
        "My parcel arrived five days late",
        "Delivery date moved twice",
        "Order still not here and the party was yesterday",
        "Late again",
        "The tracking says delivered but it came two days later",
        "Took the day off for a delivery that never showed",
    ]),
    "plain_packaging": Topic(1500, 1100, value=0.9, ratings=(2, 3, 4), texts=[
        "The new packaging looks rather plain",
        "Box design is boring now",
        "I preferred the old printed bags",
        "Packaging is dull but fine",
        "Such thrilling brown cardboard",
        "A bit of colour on the box would be nice",
    ]),
    "kettle_sparks": Topic(16, 12, bad=0.15, ratings=(1,), texts=[
        "The kettle sparked and started smoking on the counter",
        "Got an electric shock from the kettle base",
        "Flames came from the plug of the kettle I bought",
        "The kettle cord melted and scorched the wall",
        "Sparks flew when my daughter switched the kettle on",
    ]),
    "quality_praise": Topic(800, 600, value=1.2, bad=0.02, ratings=(4, 5), texts=[
        "The quality is far better than I expected for the price",
        "Solid product, I ordered two more as gifts",
        "Really well made",
        "Been using it daily and it looks like new",
        "You have a customer for life",
    ]),
    "gift_card": Topic(6, 4, value=2.0, ratings=(1, 2), texts=[
        "My gift card balance has disappeared",
        "Gift card shows zero although unused",
        "The voucher code says already redeemed",
    ]),
    "size_chart": Topic(600, 420, shape=DECLINING, texts=[
        "The size chart is wrong, a medium fits like a small",
        "Ordered by the guide and it did not fit",
        "Sizing is all over the place",
        "Chart says one thing, trousers say another",
        "Too tight despite measuring carefully",
    ]),
    "damaged_item": Topic(500, 380, ratings=(1, 2), texts=[
        "Item arrived cracked",
        "The box was crushed and the lamp inside broken",
        "Received a dented pan",
        "Glass was shattered in the parcel",
        "Scratched all over on arrival",
    ]),
    "slow_refund": Topic(450, 330, bad=0.10, texts=[
        "Refund not received three weeks after return",
        "Still waiting for my money back",
        "Return was accepted but no refund yet",
        "How long does a refund take, honestly",
        "Refund promised in five days, it has been twenty",
    ]),
    "wrong_item": Topic(400, 300, ratings=(1, 2), texts=[
        "I was sent the wrong colour",
        "Received someone else's order",
        "Ordered a blender and got a toaster",
        "Wrong size in the parcel although the label was right",
    ]),
    "courier_praise": Topic(400, 320, bad=0.02, ratings=(4, 5), texts=[
        "The courier was friendly and careful",
        "Driver waited for me and helped carry it in",
        "Lovely delivery person",
        "Delivered early with a smile",
    ]),
}
BACKGROUND = [
    "How do I track my order", "Do you ship to the islands", "Can I change my delivery address",
    "When is the next sale", "Is this available in another colour",
    "Please send the invoice", "How do I join the loyalty scheme",
    "Asked about bulk order discounts",
]


def contents(world: synth.World) -> tuple[list[dict], list[dict]]:
    def near(value: int) -> int:
        return max(1, round(value, -1) if value > 20 else value)

    plain = {"RET-01": "checkout_failure", "RET-02": "late_delivery", "RET-03": "plain_packaging",
             "RET-04": "kettle_sparks", "RET-05": "quality_praise", "RET-06": "gift_card",
             "RET-07": "size_chart", "RET-08": "damaged_item", "RET-09": "slow_refund",
             "RET-12": "courier_praise"}
    insights = [
        synth.insight("RET-01", "Checkout is failing in the app",
                      "Shoppers cannot complete payment in the app.",
                      claims=[("distinct_entities", near(world.count("checkout_failure"))),
                              ("growth_ratio", round(world.growth("checkout_failure"), 1))]),
        synth.insight("RET-02", "Deliveries are arriving late",
                      "Shoppers report late and rescheduled deliveries.",
                      claims=[("distinct_entities", near(world.count("late_delivery"))),
                              ("share", round(world.share("late_delivery"), 2))]),
        synth.insight("RET-03", "The new packaging is seen as dull",
                      "Shoppers comment that packaging looks plain.",
                      claims=[("distinct_entities", near(world.count("plain_packaging")))]),
        synth.insight("RET-04", "Kettles are sparking",
                      "A few shoppers report sparks, smoke or shocks from a kettle.",
                      claims=[("distinct_entities", world.count("kettle_sparks"))]),
        synth.insight("RET-05", "Product quality wins repeat buyers",
                      "Shoppers praise build quality.", polarity="positive",
                      claims=[("share", round(world.share("quality_praise"), 2))]),
        synth.insight("RET-06", "Gift card balances vanish",
                      "Some shoppers report missing gift card balances."),
        synth.insight("RET-07", "Size chart is misleading",
                      "Shoppers say clothes do not fit as the chart suggests."),
        synth.insight("RET-08", "Items arrive damaged",
                      "Shoppers receive cracked, dented or broken goods.",
                      claims=[("distinct_entities", round(world.count("damaged_item") * 1.5))]),
        synth.insight("RET-09", "Refund delays have tripled",
                      "Complaints about slow refunds have tripled in a month.",
                      claims=[("growth_ratio", 3.0)]),
        synth.insight("RET-10", "Late deliveries are upsetting shoppers",
                      "Low ratings that mention delivery timing.",
                      claims=[("distinct_entities", near(world.count("late_delivery", 2)))]),
        synth.insight("RET-11", "Wrong items are being shipped",
                      f"About {near(world.count('wrong_item'))} shoppers who returned a wrong "
                      "item have complained."),
        synth.insight("RET-12", "Couriers are praised",
                      "Shoppers praise friendly, careful delivery.", polarity="positive"),
    ]
    lines = [synth.lineage(key, "reviews", f"category = '{category}'")
             for key, category in plain.items()]
    lines.append(synth.lineage("RET-10", "reviews",
                               "category = 'late_delivery' AND rating <= 2"))
    lines.append(synth.lineage(
        "RET-11", "reviews", "category = 'wrong_item' AND customer_id IN "
        "(SELECT customer_id FROM returns WHERE reason = 'wrong_item')"))
    return insights, sorted(lines, key=lambda line: line["insight_id"])


def build(db_path: Path, inputs_folder: Path | None = None) -> None:
    listed = sum(topic.records for topic in TOPICS.values())
    world = synth.simulate(seed=SEED, entities=CUSTOMERS, typical_value=55, topics=TOPICS,
                           background=RECORDS - listed, background_texts=BACKGROUND)
    days = (END - START).days + 1

    def some_day() -> str:
        return (START + timedelta(days=world.rng.randrange(days))).isoformat()

    customers = []
    for who in range(1, CUSTOMERS + 1):
        lapsed = world.bad_on.get(who)
        customers.append((who, world.rng.choice(["Lyon", "Porto", "Graz", "Ghent", "Turin"]),
                          "lapsed" if lapsed else "active",
                          lapsed.isoformat() if lapsed else None))
    # everyone has at least one order; a shopper's worth sets the size of their orders
    buyers = list(range(1, CUSTOMERS + 1))
    buyers += world.rng.choices(range(1, CUSTOMERS + 1), k=ORDERS - CUSTOMERS)
    orders = [(n, who, some_day(), round(world.values[who] * world.rng.uniform(0.6, 1.4), 2))
              for n, who in enumerate(buyers, 1)]
    returned = [(who, "wrong_item") for who in world.pools["wrong_item"]]
    returned += [(world.rng.randint(1, CUSTOMERS),
                  world.rng.choice(["damaged", "size", "changed_mind"]))
                 for _ in range(RETURNS - len(returned))]
    returns = [(n, who, some_day(), why) for n, (who, why) in enumerate(returned, 1)]

    synth.write_db(db_path, {
        "customers": ("customer_id INTEGER PRIMARY KEY, city TEXT, status TEXT, "
                      "lapsed_on TEXT", customers),
        "orders": ("order_id INTEGER PRIMARY KEY, customer_id INTEGER, ordered_on TEXT, "
                   "amount REAL", orders),
        "reviews": ("review_id INTEGER PRIMARY KEY, customer_id INTEGER, created_on TEXT, "
                    "category TEXT, rating INTEGER, body TEXT",
                    [(r.id, r.entity, r.day.isoformat(), r.category, r.rating, r.text)
                     for r in world.records]),
        "returns": ("return_id INTEGER PRIMARY KEY, customer_id INTEGER, returned_on TEXT, "
                    "reason TEXT", returns),
    })
    if inputs_folder:
        synth.write_inputs(inputs_folder, NAME, *contents(world))


if __name__ == "__main__":
    data = Path(__file__).resolve().parents[1]
    build(data / f"{NAME}.db", inputs_folder=data)
    print(f"Wrote {data / f'{NAME}.db'} and its insights and lineage")
