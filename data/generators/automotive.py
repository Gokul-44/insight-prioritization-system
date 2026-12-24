"""The synthetic automotive dataset (USD). Invented data: no real owners or results.

Planted on purpose: a rare safety problem, a frequent trivial one, a fast-growing one among
high-value vehicles, a large steady one, a duplicate pair, a claim that is off, a claim the
data contradicts, a tiny sample, praise, and a declining problem.
"""
from datetime import timedelta
from pathlib import Path

from ips import synth
from ips.synth import DECLINING, END, GROWING, START, Topic

NAME = "automotive"
SEED = 2027
VEHICLES = 4000
RECORDS = 8000
WARRANTY_CLAIMS = 1500

TOPICS = {
    "screen_freeze": Topic(520, 320, shape=GROWING, value=1.6, bad=0.15, ratings=(1, 1, 2, 3),
                           texts=[
        "The centre screen freezes while I am driving and navigation is gone",
        "Infotainment goes black and needs a restart",
        "Screen stuck on the logo for twenty minutes",
        "Brilliant, the display froze again right at the junction",
        "Touchscreen not responding",
        "Reverse camera picture hangs on the display",
        "Since the last update the whole system locks up daily",
    ]),
    "service_wait": Topic(1000, 600, bad=0.09, texts=[
        "Waited three weeks for a service slot",
        "Dropped the car at nine and got it back after closing",
        "Service centre keeps postponing my appointment",
        "No loan car and a full day lost at the workshop",
        "Service booking takes too long",
        "I could have walked home and back twice while they washed it",
    ]),
    "cup_holder": Topic(1400, 800, value=0.95, ratings=(2, 3, 4), texts=[
        "The cup holders are too small for my bottle",
        "Cup holder placement is a bit awkward",
        "My coffee mug does not fit",
        "Wish the holder was deeper",
        "Tiny cup holders, are they for thimbles",
        "Would be nice to have one more cup holder in the back",
    ]),
    "brake_fault": Topic(16, 12, bad=0.15, ratings=(1,), texts=[
        "Brake pedal went to the floor on a downhill and I barely stopped",
        "The brakes failed for a moment at a red light",
        "Lost braking pressure on the highway, this could have killed us",
        "Brake warning came on and the car would not slow properly",
        "Nearly hit a cyclist because the brakes did not bite",
    ]),
    "mileage_praise": Topic(700, 450, value=1.1, bad=0.02, ratings=(4, 5), texts=[
        "Fuel economy is better than promised, very pleased",
        "I fill up half as often as with my old car",
        "Mileage on the motorway is superb",
        "Great efficiency",
        "Running costs are so low I recommended it to my brother",
    ]),
    "sunroof_rattle": Topic(6, 4, value=1.8, ratings=(2, 3), texts=[
        "Sunroof rattles on rough roads",
        "There is a buzzing noise from the roof panel",
        "Sunroof makes a knocking sound",
    ]),
    "paint_chip": Topic(600, 380, shape=DECLINING, texts=[
        "Paint chips off the bonnet far too easily",
        "Small stones leave marks in the paint",
        "The paint near the wheel arch is peeling",
        "Paint quality is disappointing",
        "A car wash took paint off the door edge",
    ]),
    "battery_drain": Topic(500, 330, bad=0.10, ratings=(1, 2), texts=[
        "Battery is flat after the car sits for two days",
        "Had to jump start it again this morning",
        "Something drains the battery overnight",
        "Dead battery made me miss a flight",
        "Car will not start after the weekend",
    ]),
    "ac_weak": Topic(400, 280, texts=[
        "The air conditioning barely cools",
        "AC blows warm air in the afternoon",
        "It takes half an hour to cool the cabin",
        "Weak cooling in the back seats",
        "Splendid, a heater that also calls itself AC",
    ]),
    "parts_delay": Topic(350, 250, bad=0.10, ratings=(1, 2), texts=[
        "Car has been off the road for a month waiting for a part",
        "Dealer says the spare is on back order",
        "No date for the replacement part",
        "Still waiting for the warranty part to arrive",
    ]),
    "seat_praise": Topic(400, 300, bad=0.02, ratings=(4, 5), texts=[
        "Seats are so comfortable on long trips",
        "My back no longer hurts after a long drive",
        "Lovely supportive seats",
        "Comfort is excellent, the family loves it",
    ]),
}
BACKGROUND = [
    "When is my next service due", "How do I pair a second phone",
    "Can I add a roof rack to this model", "Please send the owner manual",
    "What is the tyre pressure for a full load", "I want to change the registered address",
    "Is there an extended warranty offer", "Asked about accessories for winter",
]


def contents(world: synth.World) -> tuple[list[dict], list[dict]]:
    def near(value: int) -> int:
        return max(1, round(value, -1) if value > 20 else value)

    plain = {"AUT-01": "screen_freeze", "AUT-02": "service_wait", "AUT-03": "cup_holder",
             "AUT-04": "brake_fault", "AUT-05": "mileage_praise", "AUT-06": "sunroof_rattle",
             "AUT-07": "paint_chip", "AUT-08": "battery_drain", "AUT-09": "ac_weak",
             "AUT-12": "seat_praise"}
    cooling = near(world.count("ac_weak"))
    insights = [
        synth.insight("AUT-01", "The centre screen keeps freezing",
                      "Owners report the infotainment screen freezing or going black.",
                      claims=[("distinct_entities", near(world.count("screen_freeze"))),
                              ("growth_ratio", round(world.growth("screen_freeze"), 1))]),
        synth.insight("AUT-02", "Service appointments take too long",
                      "Owners wait weeks for a slot and lose whole days.",
                      claims=[("distinct_entities", near(world.count("service_wait")))]),
        synth.insight("AUT-03", "Cup holders are too small",
                      "Owners find the cup holders small or awkward.",
                      claims=[("share", round(world.share("cup_holder"), 2))]),
        synth.insight("AUT-04", "Brakes losing pressure",
                      "A few owners report brakes that did not respond.",
                      claims=[("distinct_entities", world.count("brake_fault"))]),
        synth.insight("AUT-05", "Fuel economy delights owners",
                      "Owners praise lower running costs.", polarity="positive",
                      claims=[("share", round(world.share("mileage_praise"), 2))]),
        synth.insight("AUT-06", "Sunroof rattles", "Some owners hear rattling from the sunroof."),
        synth.insight("AUT-07", "Paint chips easily", "Owners report chips and peeling paint."),
        synth.insight("AUT-08", "Batteries drain overnight",
                      "Cars fail to start after standing.",
                      claims=[("distinct_entities", round(world.count("battery_drain") * 1.5))]),
        synth.insight("AUT-09", "Air conditioning fails across the range",
                      "A large number of owners report weak cooling.",
                      claims=[("distinct_entities", cooling * 4)]),
        synth.insight("AUT-10", "Owners are angry about the display",
                      "Low-rating comments about the screen and camera display.",
                      claims=[("distinct_entities", near(world.count("screen_freeze", 2)))]),
        synth.insight("AUT-11", "Warranty parts are delayed",
                      f"About {near(world.count('parts_delay'))} vehicles with warranty claims "
                      "are waiting for parts."),
        synth.insight("AUT-12", "Seats are praised for comfort",
                      "Owners praise comfort on long drives.", polarity="positive"),
    ]
    lines = [synth.lineage(key, "feedback", f"category = '{category}'")
             for key, category in plain.items()]
    lines.append(synth.lineage("AUT-10", "feedback",
                               "category = 'screen_freeze' AND rating <= 2"))
    lines.append(synth.lineage(
        "AUT-11", "feedback",
        "category = 'parts_delay' AND vehicle_id IN (SELECT vehicle_id FROM warranty_claims)"))
    return insights, sorted(lines, key=lambda line: line["insight_id"])


def build(db_path: Path, inputs_folder: Path | None = None) -> None:
    listed = sum(topic.records for topic in TOPICS.values())
    world = synth.simulate(seed=SEED, entities=VEHICLES, typical_value=28000, topics=TOPICS,
                           background=RECORDS - listed, background_texts=BACKGROUND)
    vehicles = []
    for who in range(1, VEHICLES + 1):
        lapsed = world.bad_on.get(who)
        vehicles.append((who, world.rng.choice(["Hatch", "Sedan", "SUV", "Crossover"]),
                         world.values[who], "lapsed" if lapsed else "active",
                         lapsed.isoformat() if lapsed else None))

    # every vehicle waiting for a part has a claim; the rest are spread across the range
    owners = list(world.pools["parts_delay"])
    owners += [world.rng.randint(1, VEHICLES) for _ in range(WARRANTY_CLAIMS - len(owners))]
    claims = [(n, who,
               (START + timedelta(days=world.rng.randrange((END - START).days + 1))).isoformat(),
               world.rng.choice(["screen", "battery", "brakes", "compressor", "trim"]),
               world.rng.randrange(60, 900))
              for n, who in enumerate(owners, 1)]

    synth.write_db(db_path, {
        "vehicles": ("vehicle_id INTEGER PRIMARY KEY, body TEXT, sale_price INTEGER, "
                     "service_status TEXT, lapsed_on TEXT", vehicles),
        "feedback": ("feedback_id INTEGER PRIMARY KEY, vehicle_id INTEGER, created_on TEXT, "
                     "category TEXT, rating INTEGER, comment TEXT",
                     [(r.id, r.entity, r.day.isoformat(), r.category, r.rating, r.text)
                      for r in world.records]),
        "warranty_claims": ("claim_id INTEGER PRIMARY KEY, vehicle_id INTEGER, "
                            "claimed_on TEXT, part TEXT, cost INTEGER", claims),
    })
    if inputs_folder:
        synth.write_inputs(inputs_folder, NAME, *contents(world), lineage_format="json")


if __name__ == "__main__":
    data = Path(__file__).resolve().parents[1]
    build(data / f"{NAME}.db", inputs_folder=data)
    print(f"Wrote {data / f'{NAME}.db'} and its insights and lineage")
