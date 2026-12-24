"""The synthetic real estate dataset (AED). Invented data: no real buyers or results.

This is the "unseen" industry: it was written after the scoring rule was frozen, to the list
in eval/unseen_spec.md. It is messier than the three build datasets on purpose: growth is
gradual, some clients raise two topics, about 1 note in 12 has the wrong topic tag, and
there are no star ratings.
"""
import math
import random
from datetime import timedelta
from pathlib import Path

from ips import synth
from ips.synth import END, START, WEEKS

NAME = "realestate"
SEED = 2029
BOOKINGS = 2500
NOTES = 6000
TYPICAL_PRICE = 1_200_000
WRONG_TAG = 1 / 12
SECOND_TOPIC = 0.08  # share of notes made by a client who mainly calls about something else

FLAT = [1.0] * WEEKS
GRADUAL = [1.0] * 16 + [1.0 + 0.2 * step for step in range(1, 11)]  # ten weeks of growth
FADING = [1.5] * 12 + [1.5 - 0.1 * step for step in range(1, 15)]

# topic: (notes, clients, weekly shape, worth against average, chance of cancelling, texts)
TOPICS = {
    "handover_delay": (430, 300, FLAT, 1.0, 0.09, [
        "Client says handover date has moved again, very upset",
        "Keys were promised in September, still no confirmed date",
        "Buyer is paying rent and mortgage together because handover slipped",
        "Asked for revised handover date in writing, third time now",
        "Client says they will involve a lawyer if the date moves once more",
        "Great, another new handover date, says the buyer",
    ]),
    "parking": (900, 600, FLAT, 0.9, 0.04, [
        "Client unsure which parking bay is allotted",
        "Visitor parking is always full, buyer asked about rules",
        "Parking sticker not received",
        "Two residents using the same bay number on the list",
        "Asked whether a second parking space can be rented",
    ]),
    "snagging": (360, 240, GRADUAL, 1.1, 0.10, [
        "Snag list raised at inspection is still not fixed",
        "Water leaking under the kitchen sink since handover",
        "Cracked floor tiles reported, no one has visited",
        "Wardrobe doors do not close, contractor missed the appointment",
        "Paint patches and damp on bedroom wall",
        "AC drain leaking into the ceiling again",
    ]),
    "unsafe_fitting": (14, 11, FLAT, 1.0, 0.15, [
        "Balcony railing is loose, client says child could fall",
        "Exposed live wire near the bathroom light, client got a shock",
        "Glass panel on the stairs came off and cut the tenant's hand",
        "Smell of gas in kitchen, building had to be checked",
        "Ceiling panel fell in the living room, nearly hit a person",
    ]),
    "service_charge": (270, 180, FLAT, 1.9, 0.01, [
        "Owner wants a clear breakdown of the service charge",
        "Service charge statement does not match the brochure estimate",
        "Asked why cooling fees appear separately",
        "Penthouse owner requests audited service charge accounts",
    ]),
    "payment_reminder": (230, 160, FLAT, 0.6, 0.22, [
        "Client says payment reminder calls are rude and too frequent",
        "Received a penalty warning although instalment was paid",
        "Buyer cannot keep up with the payment plan and asks for more time",
        "Three reminder messages in one day, client is annoyed",
    ]),
    "gym_hours": (300, 220, FADING, 1.0, 0.03, [
        "Resident wants the gym open earlier",
        "Pool and gym close too early for working people",
        "Gym booking slots are always taken",
        "Asked to extend gym hours at weekends",
    ]),
    "staff_praise": (500, 350, FLAT, 1.1, 0.02, [
        "Client very happy with how the sales advisor explained everything",
        "Buyer thanked the handover team for quick help",
        "Says the relationship manager is the reason they will buy again",
        "Smooth visit, client appreciated the follow up",
    ]),
    "mortgage_papers": (5, 4, FLAT, 1.2, 0.05, [
        "Bank says developer papers for the mortgage are missing",
        "Mortgage approval stuck because one certificate was lost",
    ]),
    "lift_outage": (260, 190, FLAT, 1.0, 0.07, [
        "Lift out of service again in tower B",
        "Resident on a high floor had to climb with shopping",
        "Elderly parent could not leave the flat, lift broken",
        "Only one lift working, long waits in the morning",
    ]),
    "visit_cancelled": (90, 70, FLAT, 1.0, 0.06, [
        "Site visit cancelled on the same day",
        "Advisor did not arrive for the viewing",
        "Client drove in for a visit that was not in the system",
    ]),
}
GENERAL = [
    "Asked for a copy of the sales agreement", "Query about community move-in timings",
    "Wants to add a family member to the booking", "Asked about pet rules",
    "Requested floor plan by email", "Question on utility connection",
    "Confirmed contact details", "Asked about nearby school bus stops",
]
OPENINGS = ["", "", "Call: ", "Follow-up: ", "Walk-in: ", "Email summary. ", "Note - "]
ASIDES = ["Will call again Monday", "Escalated to team lead", "Client was calm",
          "Spoke with spouse", "Ticket already open", "Asked for a manager"]


def note_text(rng: random.Random, core: str) -> str:
    """One call note: an opening, sometimes an aside, typing slips."""
    text = rng.choice(OPENINGS) + core
    if rng.random() < 0.3:
        text += ". " + rng.choice(ASIDES)
    if rng.random() < 0.2:
        i = rng.randrange(1, len(text) - 2)
        text = text[:i] + text[i + 1] + text[i] + text[i + 2:]
    return text + rng.choice(["", ".", " - pls check", "...", "!"])


def simulate() -> synth.World:
    rng = random.Random(SEED)
    unused = list(range(1, BOOKINGS + 1))
    rng.shuffle(unused)
    pools, worth, chance = {}, {}, {}
    for topic, (_, clients, _, factor, cancel, _) in TOPICS.items():
        pools[topic], unused = unused[:clients], unused[clients:]
        for who in pools[topic]:
            worth[who], chance[who] = factor, cancel

    drafts = []
    names, sizes = list(TOPICS), [TOPICS[name][0] for name in TOPICS]
    for topic, (notes, clients, shape, _, _, texts) in TOPICS.items():
        for who in pools[topic] + rng.choices(pools[topic], k=notes - clients):
            if rng.random() < SECOND_TOPIC:  # someone who mainly calls about another thing
                who = rng.choice(pools[rng.choices(names, weights=sizes)[0]])
            week = rng.choices(range(WEEKS), weights=shape)[0]
            drafts.append((START + timedelta(weeks=week, days=rng.randrange(7)), who, topic,
                           note_text(rng, rng.choice(texts))))
    for _ in range(NOTES - len(drafts)):
        drafts.append((START + timedelta(days=rng.randrange(WEEKS * 7)),
                       rng.randint(1, BOOKINGS), "general", note_text(rng, rng.choice(GENERAL))))

    # wrong tags, towards busy topics more often than quiet ones, as a hurried agent would
    everyone = [*names, "general"]
    weights = [*sizes, NOTES - sum(sizes)]
    drafts = [(day, who,
               rng.choices(everyone, weights=weights)[0] if rng.random() < WRONG_TAG else topic,
               text) for day, who, topic, text in drafts]
    drafts.sort()
    records = [synth.Record(n, who, day, topic, 0, text)
               for n, (day, who, topic, text) in enumerate(drafts, 1)]

    first_seen: dict = {}
    for record in records:
        first_seen.setdefault(record.entity, record.day)
    values, cancelled = {}, {}
    for who in range(1, BOOKINGS + 1):
        values[who] = round(rng.lognormvariate(math.log(TYPICAL_PRICE), 0.3)
                            * worth.get(who, 1.0), -3)
        if who in first_seen and rng.random() < chance.get(who, 0.05):
            span = (END - first_seen[who]).days
            cancelled[who] = first_seen[who] + timedelta(days=rng.randint(0, span))
    return synth.World(rng, records, values, cancelled, pools)


def contents(world: synth.World) -> tuple[list[dict], list[dict]]:
    every_week = len(world._matching("lift_outage", first=START))  # all 26 weeks, not 12
    insights = [
        synth.insight("RE-01", "Handover dates keep slipping",
                      "Buyers report that promised handover dates move again and again.",
                      claims=[("distinct_entities",
                               round(world.count("handover_delay") * 1.15))]),
        synth.insight("RE-02", "Parking allocation is confusing",
                      "Residents are unsure about their bays and visitor parking.",
                      claims=[("share", round(world.share("parking"), 2))]),
        synth.insight("RE-03", "Snagging defects are not being fixed",
                      "Reported defects stay open after handover.",
                      claims=[("growth_ratio", round(world.growth("snagging"), 1))]),
        synth.insight("RE-04", "Unsafe fittings reported",
                      "A few residents report loose railings, exposed wiring or falling panels.",
                      claims=[("distinct_entities", world.count("unsafe_fitting"))]),
        synth.insight("RE-05", "Service charge statements are unclear",
                      "Owners ask for a clear breakdown of service charges.",
                      claims=[("distinct_entities", world.count("service_charge"))]),
        synth.insight("RE-06", "Payment reminders feel aggressive",
                      "Buyers complain about the tone and number of payment reminders.",
                      claims=[("distinct_entities",
                               round(world.count("payment_reminder") * 1.3))]),
        synth.insight("RE-07", "Gym hours are too short",
                      "Residents want longer gym and pool hours."),
        synth.insight("RE-08", "Advisors and handover staff are praised",
                      "Clients thank staff for clear and quick help.", polarity="positive"),
        synth.insight("RE-09", "Mortgage papers go missing",
                      "Some mortgage approvals stall on missing developer papers."),
        synth.insight("RE-10", "Callers are upset about handover timing",
                      "Phone and walk-in notes that mention handover delays."),
        synth.insight("RE-11", "Site visits are being cancelled across all projects",
                      "A very large number of clients had visits cancelled.",
                      claims=[("distinct_entities", world.count("visit_cancelled") * 6)]),
        synth.insight("RE-12", "Lifts keep breaking down",
                      f"{every_week} bookings report lifts out of service."),
    ]
    topics = {"RE-01": "handover_delay", "RE-02": "parking", "RE-03": "snagging",
              "RE-04": "unsafe_fitting", "RE-05": "service_charge",
              "RE-06": "payment_reminder", "RE-07": "gym_hours", "RE-08": "staff_praise",
              "RE-09": "mortgage_papers", "RE-11": "visit_cancelled", "RE-12": "lift_outage"}
    lines = [synth.lineage(key, "call_notes", f"topic = '{topic}'")
             for key, topic in topics.items()]
    lines.append(synth.lineage("RE-10", "call_notes",
                               "topic = 'handover_delay' AND channel <> 'email'"))
    return insights, sorted(lines, key=lambda line: line["insight_id"])


def build(db_path: Path, inputs_folder: Path | None = None) -> None:
    world = simulate()
    bookings = []
    for who in range(1, BOOKINGS + 1):
        when = world.bad_on.get(who)
        bookings.append((who, world.rng.choice(["Studio", "1 bed", "2 bed", "3 bed", "Villa"]),
                         int(world.values[who]), "cancelled" if when else "active",
                         when.isoformat() if when else None))
    notes = [(r.id, r.entity, r.day.isoformat(), r.category,
              "email" if r.text.startswith("Email") else world.rng.choice(["phone", "visit"]),
              r.text) for r in world.records]
    synth.write_db(db_path, {
        "bookings": ("booking_id INTEGER PRIMARY KEY, unit_type TEXT, price INTEGER, "
                     "booking_status TEXT, cancelled_on TEXT", bookings),
        "call_notes": ("note_id INTEGER PRIMARY KEY, booking_id INTEGER, called_on TEXT, "
                       "topic TEXT, channel TEXT, note TEXT", notes),
    })
    if inputs_folder:
        synth.write_inputs(inputs_folder, NAME, *contents(world))


if __name__ == "__main__":
    data = Path(__file__).resolve().parents[1]
    build(data / f"{NAME}.db", inputs_folder=data)
    print(f"Wrote {data / f'{NAME}.db'} and its insights and lineage")
