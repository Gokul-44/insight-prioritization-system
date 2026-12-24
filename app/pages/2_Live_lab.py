"""Change the data or the rules and watch the scores answer."""
import common
import streamlit as st

from ips import pipeline
from ips.contracts import Weights
from ips.lab import add_feedback, changes, new_insight

st.set_page_config(page_title="Live lab", layout="wide")
name = common.pick_dataset()
st.title("Live lab")
st.caption("Change the data or the rules and watch the scores answer. Scores are always "
           "worked out again from the database.")
outcome = common.load(name)
titles = {s.insight.insight_id: s.insight.title for s in outcome.scored}

HEADINGS = {"title": "Insight", "score_before": "Score before", "score_after": "Score now",
            "rank_before": "Place before", "rank_after": "Place now",
            "affected_before": "Affected before", "affected_after": "Affected now",
            "moved": "What moved", "lane": "List"}


def show(rows) -> None:
    rows = [{**row, "lane": common.LANES[row["lane"]]} for row in rows]
    st.dataframe([{new: row[old] for old, new in HEADINGS.items()} for row in rows],
                 hide_index=True, width="stretch")


complaints, insight_tab, weights_tab = st.tabs(
    ["Add complaints", "Add an insight", "What if: weights"])

with complaints:
    chosen = st.selectbox("Add more messages like those behind", list(titles),
                          format_func=titles.get)
    count = st.slider("How many", 10, 500, 60, step=10)
    words = st.text_input("Their words (leave empty to copy the latest one)")
    if st.button("Add complaints"):
        try:
            added = add_feedback(name, chosen, count, text=words.strip() or None)
        except ValueError as error:
            st.error(str(error))
        else:
            st.session_state["lab"] = (name, f"Added {added} messages to the database.",
                                       changes(outcome, common.load(name)))
    last = st.session_state.get("lab")
    if last and last[0] == name:
        st.success(last[1])
        show(last[2])
    st.caption("The same can be done from outside the app:")
    st.code(f"uv run ips add {name} {chosen} --count {count}", language="powershell")

with insight_tab:
    title = st.text_input("Title", "Something new to check")
    polarity = st.radio("Kind", ["problem", "positive"], horizontal=True)
    table = outcome.profile.column("record_id")[0]
    condition = st.text_input(f"Which rows of `{table}` it is about (a condition)",
                              placeholder="for example: rating <= 2")
    st.caption("Only a single true-or-false condition is accepted. It cannot change anything.")
    if st.button("Score it"):
        try:
            insight, line = new_insight(name, "NEW-01", title, polarity, condition)
        except ValueError as error:
            st.error(f"Refused: {error}")
        else:
            insights, lineage = pipeline.load_inputs(name)
            with st.spinner("Scoring…"):
                trial = pipeline.run(name, inputs=(insights + [insight],
                                                   {**lineage, "NEW-01": line}), ranges=False)
            item = trial.get("NEW-01")
            st.success(f"{item.insight.title}: score {item.result.score:.0f} "
                       f"({item.result.band}). {item.reason}")
            st.caption("Not saved. The other insights keep the same scores.")
            show([r for r in changes(outcome, trial) if r["insight_id"] == "NEW-01"])

with weights_tab:
    st.warning("What if. These weights are not saved and change no other screen.")
    labels = {"severity": "How bad it is", "impact": "What it costs",
              "frequency": "How many are affected", "trend": "Whether it is rising"}
    current = outcome.cfg.weights.model_dump()
    picked = {key: column.slider(label, 0.0, 1.0, float(current[key]), 0.05,
                                 key=f"weight-{key}")
              for column, (key, label) in zip(st.columns(4), labels.items())}
    if st.button("Try these weights"):
        if not any(picked.values()):
            st.error("At least one weight must be above zero.")
        else:
            cfg = outcome.cfg.model_copy(update={"weights": Weights(**picked)})
            with st.spinner("Scoring…"):
                trial = pipeline.run(name, cfg=cfg, ranges=False)
            show(changes(outcome, trial))

st.divider()
if st.button("Start again with the original data"):
    with st.spinner("Rebuilding…"):
        pipeline.build_database(name)
    st.session_state.pop("lab", None)
    st.rerun()
