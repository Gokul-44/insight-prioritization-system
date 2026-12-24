"""Drill-down: how the score was built, the exact query and the records behind it."""
import common
import streamlit as st

from ips.lineage import graph

FACTORS = {"frequency": "How many are affected", "severity": "How bad it is",
           "trend": "Is it growing", "impact": "What is at stake"}
SOURCES = {"live": "model, just now", "cached": "saved model answer",
           "replayed": "replayed answer", "rating": "star rating", "missing": "not read"}

st.set_page_config(page_title="Why this score", layout="centered")
name = common.pick_dataset()
outcome = common.load(name)
ids = [s.insight.insight_id for s in outcome.scored]
titles = {s.insight.insight_id: s.insight.title for s in outcome.scored}
wanted = st.session_state.get("insight")
chosen = st.selectbox("Insight", ids, index=ids.index(wanted) if wanted in ids else 0,
                      format_func=lambda key: f"{key}  {titles[key]}")
st.session_state["insight"] = chosen

item = outcome.get(chosen)
result, facts, evidence = item.result, item.evidence.facts, item.evidence
noun = outcome.profile.noun

st.title(item.insight.title)
st.write(item.insight.summary)
a, b, c = st.columns(3)
a.metric("Priority", f"{result.score:.1f}")
b.metric("Band", result.band)
c.metric("Position", f"{item.rank} in {common.LANES[result.lane]}")
st.write(item.reason)
if item.score_range:
    low, high = item.score_range
    st.caption(f"Likely range {low:.0f} to {high:.0f}: the same data resampled 200 times.")
if item.close_to:
    st.caption(f"Too close to call against: {outcome.get(item.close_to).insight.title}.")
if item.duplicate_of:
    st.info(f"Built on mostly the same records as {item.duplicate_of} "
            f"({outcome.get(item.duplicate_of).insight.title}), so it shares that position.")
for other in item.related:
    st.caption(f"Shares some records with: {outcome.get(other).insight.title}.")

st.header("Stated against found")
if not item.claims.rows:
    st.write("This insight states no numbers to check.")
else:
    names = {"distinct_entities": f"{noun.capitalize()} affected", "share": "Share of everyone",
             "growth_ratio": "Growth (times as much)"}

    def shown(metric, value):
        if value is None:
            return "cannot be checked"
        return f"{value:.1%}" if metric == "share" else f"{value:,.4g}"

    st.table({"Claim": [names[r.metric] for r in item.claims.rows],
              "Stated": [shown(r.metric, r.claimed) for r in item.claims.rows],
              "Found": [shown(r.metric, r.actual) for r in item.claims.rows],
              "Verdict": [r.status for r in item.claims.rows]})
    st.caption("Checked over the period the insight itself refers to.")

st.header("How the score is built")
weights = outcome.cfg.weights.model_dump()
for key, label in FACTORS.items():
    value = getattr(result.factors, key)
    if value is None:
        st.write(f"{label} (weight {weights[key]:.0%}): **no data**")
    else:
        st.progress(value / 100, text=f"{label} (weight {weights[key]:.0%}): {value:.0f} of 100")
share = outcome.cfg.confidence.base_share
st.write(f"Weighted average **{result.base:.1f}**, then adjusted for trust "
         f"({result.confidence:.2f} of 1): {result.base:.1f} × ({share} + {1 - share:.1f} × "
         f"{result.confidence:.2f}).")
if result.floored:
    st.info(f"Raised to the safety minimum of {outcome.cfg.floor.min_score:.0f}: "
            f"{facts.critical_entities} {noun} have confirmed safety-level reports.")
if result.capped:
    st.warning(f"Held at {outcome.cfg.cap.max_score:.0f} or less until someone checks it.")

st.header("What the data says")
rows = [(f"{noun.capitalize()} affected, last 84 days",
         f"{facts.matched_entities:,} of {facts.total_entities:,}"),
        ("Last 28 days", f"{facts.recent_matched:,} of {facts.recent_total:,}"),
        ("56 days before", f"{facts.baseline_matched:,} of {facts.baseline_total:,}")]
if facts.value_ratio is not None:
    rows.append((f"Their {outcome.profile.value_label} compared with average",
                 f"{facts.value_ratio:.2f} times"))
if facts.outcome_rate_matched is not None:
    rows.append(("Bad outcome rate: affected / others",
                 f"{facts.outcome_rate_matched:.1%} / {facts.outcome_rate_other or 0:.1%}"))
st.table({"Measure": [r[0] for r in rows], "Value": [r[1] for r in rows]})
if facts.outcome_rate_matched is not None:
    st.caption("A difference in outcomes shows that two things go together, not that one "
               "causes the other.")

st.header("Records behind it")
severity = item.severity
st.write(f"Severity read for **{severity.read} of {severity.total}** matching records.")
if severity.read < severity.total and st.button(f"Read all {severity.total}"):
    wanted_all = st.session_state.setdefault("read_all", {})
    wanted_all[name] = set(wanted_all.get(name, ())) | {chosen}
    st.rerun()
if severity.unconfirmed:
    st.caption(f"{severity.unconfirmed} records looked safety-related but were not confirmed, "
               "so they count one level lower.")
records = common.load_records(name, list(severity.labels))
st.dataframe(
    [{"Date": records[key][0], "Message": records[key][1], "Level (0-4)": label.level,
      "Level from": SOURCES[label.source]} for key, label in severity.labels.items()],
    hide_index=True, width="stretch")

st.header("The exact query")
if evidence.problem:
    st.error(f"Could not be traced: {evidence.problem}")
else:
    st.code(evidence.query, language="sql")
    st.caption("  ".join(f":{key} = {value}" for key, value in evidence.params.items()))

st.header("Where it came from")
st.graphviz_chart(graph(chosen, common.lineage_of(name, chosen), len(evidence.record_ids)))
