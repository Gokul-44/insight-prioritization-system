"""Evaluation measures. Plain functions, no files and no model."""
from itertools import combinations
from math import log2, sqrt

GAIN = {1: 3, 2: 2, 3: 1, 4: 0}  # from eval/protocol.md


def ndcg(order: list[str], tiers: dict[str, int], top: int = 5) -> float | None:
    """How well the top of the order holds the important items. 1 is best.

    None when no item has any gain, because there is then nothing to get right.
    """
    def total(gains):
        return sum(gain / log2(place + 2) for place, gain in enumerate(gains[:top]))

    best = total(sorted((GAIN[tiers[i]] for i in order), reverse=True))
    return total([GAIN[tiers[i]] for i in order]) / best if best else None


def kendall_tau_b(order: list[str], tiers: dict[str, int]) -> float | None:
    """Agreement of an order (no ties) with tiers (ties allowed), from -1 to 1."""
    agree = disagree = untied = 0
    for first, second in combinations(order, 2):  # first is ranked above second
        if tiers[first] == tiers[second]:
            continue
        untied += 1
        if tiers[first] < tiers[second]:
            agree += 1
        else:
            disagree += 1
    pairs = len(order) * (len(order) - 1) / 2
    return (agree - disagree) / sqrt(pairs * untied) if untied else None


def weighted_kappa(person: list[int], model: list[int], levels: int = 5,
                   power: int = 2) -> float | None:
    """Agreement beyond chance on an ordered scale. power 2 is quadratic, 1 is linear."""
    size = len(person)
    if not size:
        return None

    def cost(a, b):
        return (abs(a - b) / (levels - 1)) ** power

    seen = sum(cost(a, b) for a, b in zip(person, model)) / size
    by_chance = sum(cost(a, b) for a in person for b in model) / (size * size)
    return 1 - seen / by_chance if by_chance else None


def precision_recall(flagged: set, planted: set) -> dict:
    caught = flagged & planted
    return {"precision": len(caught) / len(flagged) if flagged else None,
            "recall": len(caught) / len(planted) if planted else None,
            "caught": sorted(caught), "missed": sorted(planted - flagged),
            "false_alarms": sorted(flagged - planted)}
