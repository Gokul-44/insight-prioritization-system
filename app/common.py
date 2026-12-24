"""Shared by the screens: choosing a dataset and running the pipeline once per data version."""
import streamlit as st

from ips import pipeline

LANES = {"problem": "Fix first", "positive": "Protect and grow",
         "verify_first": "Check before acting"}
BAND_COLOURS = {"Act now": "red", "Plan": "orange", "Monitor": "blue", "Park": "gray"}


def stamp(path) -> tuple:
    """Changes whenever the file changes, so an edit from outside is picked up."""
    if not path.exists():
        return (0, 0)
    status = path.stat()
    return (status.st_mtime_ns, status.st_size)


@st.cache_resource(max_entries=64, show_spinner="Reading the data…")
def _cached(name, as_of, read_all, stamps):
    return pipeline.run(name, as_of=as_of, read_all=read_all, record=True)


def load(name, as_of=None) -> pipeline.Run:
    if not pipeline.db_file(name).exists():
        pipeline.build_database(name)
    read_all = tuple(sorted(st.session_state.get("read_all", {}).get(name, ())))
    stamps = (stamp(pipeline.db_file(name)), stamp(pipeline.CACHE))
    return _cached(name, as_of, read_all, stamps)


def load_records(name, record_ids) -> dict:
    """{record id: (date, text)} for the records shown on screen."""
    source = pipeline.Source(pipeline.db_file(name), pipeline.load_profile(name))
    return {key: (source.dates[key], source.records[key].text) for key in record_ids}


def lineage_of(name, insight_id):
    return pipeline.load_inputs(name)[1].get(insight_id)


def pick_dataset() -> str:
    names = [n for n in pipeline.datasets()  # a mapping alone cannot be scored yet
             if pipeline.data_file(n, "data", "insights", "{name}.json").exists()]
    current = st.session_state.get("dataset", "telecom")  # a page reload lands here
    index = names.index(current) if current in names else 0
    choice = st.sidebar.selectbox("Data set", names, index=index)
    st.session_state["dataset"] = choice
    return choice


def money(amount, currency: str) -> str:
    return f"{currency} {amount:,.0f}"


def estimate_note(outcome: pipeline.Run) -> str:
    """One honest sentence when severity is not fully read by the model."""
    used = set()
    for item in outcome.scored:
        used.update(item.severity.sources)
    if "rating" in used:
        return ("How bad some items are has been estimated from star ratings, not read, so "
                "a rare safety problem cannot be singled out yet.")
    if "missing" in used:
        return "How bad some items are has not been read yet."
    return ""
