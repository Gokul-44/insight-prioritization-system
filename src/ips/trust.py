"""The Trust report: one row per question, built only from a saved evaluation summary."""

NOT_MEASURED = "not measured"


def _row(question: str, target: str, measured: str, status: str) -> dict:
    return {"Question": question, "Target": target, "Measured": measured, "Status": status}


def _missing(question: str, target: str, why: str) -> dict:
    return _row(question, target, why, NOT_MEASURED)


def _each(datasets: dict, part: str) -> dict:
    """The datasets for which one part of the evaluation was measured (fully or partly)."""
    return {name: d[part] for name, d in datasets.items()
            if d.get("status") == "run" and d[part].get("status") != NOT_MEASURED}


def _joined(names: list[str]) -> str:
    return names[0] if len(names) == 1 else ", ".join(names[:-1]) + " and " + names[-1]


def notes(summary: dict) -> list[str]:
    """What was left out and who judged: read from the saved results, never assumed."""
    datasets = summary["datasets"]
    said = []
    if any(d["role"] == "public" and d.get("status") != "run" for d in datasets.values()):
        said.append("The real public complaints were not loaded, so nothing here was tested "
                    "on real text.")

    def split(role: str) -> tuple[list[str], list[str]]:
        names = [n for n, d in datasets.items() if d["role"] == role and d.get("status") == "run"]
        rated = [n for n in names if datasets[n]["ranking"].get("status") == "measured"]
        return rated, [n for n in names if n not in rated]

    _, blank = split("build")
    if blank:
        said.append(f"Priority sheets left blank on purpose: {_joined(blank)}.")
    rated, waiting = split("unseen")
    if rated:
        said.append(f"One person rated the priorities for {_joined(rated)}. That is one opinion, "
                    "not a proven correct answer.")
    if waiting:
        said.append(f"The priority sheet for {_joined(waiting)} is not filled in, so ranking "
                    "quality is not measured there.")
    labels = summary["severity_agreement"]
    if labels["status"] == NOT_MEASURED:
        said.append("The message sheet is not filled in, so the severity labels are not checked "
                    "against a person.")
    else:
        said.append(f"One person labelled {labels['labelled']} messages.")
    return said


def headline(summary: dict) -> list[dict]:
    datasets = summary["datasets"]
    ran = {name: d for name, d in datasets.items() if d.get("status") == "run"}
    rows = []

    ranked = _each(datasets, "ranking")
    if ranked:
        text = "; ".join(f"{n} {r['ips']['ndcg_at_5']:.2f}" for n, r in ranked.items())
        met = all(r["ips"]["ndcg_at_5"] >= 0.90 for r in ranked.values())
        rows.append(_row("Good ranking?", "nDCG@5 at least 0.90", text, "met" if met else "not met"))
    else:
        rows.append(_missing("Good ranking?", "nDCG@5 at least 0.90", "no tiers written yet"))

    both = {n: r for n, r in ranked.items() if "ndcg_at_5" in r["llm_only"]}
    if both:
        text = "; ".join(f"{n} {r['ips']['ndcg_at_5']:.2f} / {r['frequency_only']['ndcg_at_5']:.2f}"
                         f" / {r['llm_only']['ndcg_at_5']:.2f}" for n, r in both.items())
        met = all(r["ips"]["ndcg_at_5"] > max(r["frequency_only"]["ndcg_at_5"],
                                               r["llm_only"]["ndcg_at_5"]) for r in both.values())
        rows.append(_row("Better than simple methods?", "Beats counting and model-only",
                         "IPS / counting / model only: " + text, "met" if met else "not met"))
    else:
        rows.append(_missing("Better than simple methods?", "Beats counting and model-only",
                             "no tiers written yet"))

    rows.append(_missing("Agrees with people?", "Report only", summary["people_agreement"]["why"]))

    agreement = summary["severity_agreement"]
    if agreement["status"] == NOT_MEASURED:
        rows.append(_missing("Severity labels right?", "Weighted kappa at least 0.70",
                             agreement["why"]))
    else:
        kappa = agreement["weighted_kappa_quadratic"]
        rows.append(_row("Severity labels right?", "Weighted kappa at least 0.70",
                         f"{kappa:.2f} on {agreement['labelled']} messages, "
                         f"{agreement.get('public_complaints', 0)} of them public complaints "
                         "(the method asks for at least 30)",
                         "met" if kappa >= 0.70 else "not met"))

    seconds = _each(datasets, "second_model")
    if seconds:
        text = "; ".join(f"{n}: {s['shared_in_top3']} of top 3 shared" for n, s in seconds.items())
        met = all(s["same_top3"] for s in seconds.values())
        status = "not met" if not met else "met" if len(seconds) == len(ran) else "partial"
        rows.append(_row("Depends on one model?", "Same top 3 with a second model", text, status))
    else:
        rows.append(_missing("Depends on one model?", "Same top 3 with a second model", "not run"))

    claims = summary["claims"]
    if claims["status"] == NOT_MEASURED:
        rows.append(_missing("Catches false claims?", "All planted ones", claims["why"]))
    else:
        missed = ", ".join(claims["missed"]) or "none"
        rows.append(_row("Catches false claims?", "All planted ones",
                         f"{len(claims['caught'])} of {claims['planted']} caught; missed: {missed};"
                         f" false alarms: {len(claims['false_alarms'])}",
                         "met" if claims["recall"] == 1 else "not met"))

    saved = _each(datasets, "repeat")  # every saved fresh run, even a single one
    repeats = {n: r for n, r in saved.items() if "label_agreement" in r}
    target = "Labels 95%, score moves 2 points or less, same top 3"
    if repeats:
        text = "; ".join(
            f"{n}, {r['runs']} of 5 runs: labels {r['label_agreement']:.1%}, score moves "
            f"{r['max_score_change']:.1f}, top 3 {'same' if r['same_top3'] else 'changed'}"
            + (f", {r['insights_changed_band']} of {r['insights_compared']} changed band"
               if "insights_changed_band" in r else "")
            for n, r in repeats.items())
        met = all(r["label_agreement"] >= 0.95 and r["max_score_change"] <= 2 and r["same_top3"]
                  for r in repeats.values())
        partial = any(r["runs"] < 5 for r in repeats.values()) or len(repeats) < len(ran)
        rows.append(_row("Consistent?", target, text,
                         "not met" if not met else "partial" if partial else "met"))
    elif saved:
        text = "; ".join(f"{n}: {r['runs']} of 5 runs saved, nothing to compare yet"
                         for n, r in saved.items())
        rows.append(_row("Consistent?", target, text, "partial"))
    else:
        rows.append(_missing("Consistent?", target, "no repeat runs"))

    if ran:
        text = "; ".join(f"{n} {d['weights']['top3_kept_share']:.0%}" for n, d in ran.items())
        met = all(d["weights"]["top3_kept_share"] >= 0.90 for d in ran.values())
        rows.append(_row("Weights fragile?", "Top 3 kept at least 90%", text,
                         "met" if met else "not met"))
    else:
        rows.append(_missing("Weights fragile?", "Top 3 kept at least 90%", "no saved runs"))

    early = _each(datasets, "early")
    if early:
        text = "; ".join(f"{n}: IPS {e['ips_top3_from'] or 'never'}, counting "
                         f"{e['frequency_top3_from'] or 'never'} (star-rating estimates "
                         f"{e.get('share_from_star_ratings', 0):.0%})" for n, e in early.items())
        rows.append(_row("Flags earlier?", "Report only", text, "reported"))
    else:
        rows.append(_missing("Flags earlier?", "Report only", "no saved runs"))

    if ran:
        text = "; ".join(
            f"{n}: top 3 changes without "
            + (", ".join(f for f, same in d["weights"]["top3_same_without_factor"].items()
                         if not same) or "no single factor")
            for n, d in ran.items())
        rows.append(_row("Each part useful?", "Report only", text, "reported"))
    else:
        rows.append(_missing("Each part useful?", "Report only", "no saved runs"))

    if saved:
        def timed(r: dict) -> str:
            low, high = min(r["seconds"]), max(r["seconds"])
            seconds = f"{low:.0f} s" if r["runs"] == 1 else f"{low:.0f} to {high:.0f} s"
            return (f"{r['runs']} fresh run{'' if r['runs'] == 1 else 's'}, {seconds}, up to "
                    f"{max(r['calls'])} calls, USD {max(r['cost_usd_at_list_price']):.4f}")

        text = "; ".join(f"{n}: {timed(r)}" for n, r in saved.items())
        rows.append(_row("Practical?", "Report only", text, "reported"))
    else:
        rows.append(_missing("Practical?", "Report only", "no fresh timed runs"))
    return rows
