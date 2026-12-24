"""Point the system at another database: proposed mapping, checks, then a person confirms."""
import re

import common
import streamlit as st

from ips import pipeline
from ips.contracts import NAME
from ips.mapper import CONCEPTS, MEANINGS, REQUIRED, checks, inspect, propose, save, usable

st.set_page_config(page_title="New data", layout="wide")
st.title("New data")
st.caption("Put a SQLite file in the data folder. The system proposes which columns mean "
           "what, tests the proposal against the data, and waits for you to confirm it.")

files = sorted(p.stem for p in (pipeline.ROOT / "data").glob("*.db") if re.match(NAME, p.stem))
if not files:
    st.info("There is no .db file in the data folder yet.")
    st.stop()
name = st.selectbox("Database", files, key="new-db")
db = pipeline.db_file(name)
schema = inspect(db)

with st.expander("What is in the database"):
    st.dataframe([{"Table": table, "Column": c.name, "Type": c.type,
                   "Different values": c.distinct, "Examples": " | ".join(c.samples)}
                  for table, columns in schema.items() for c in columns],
                 hide_index=True, width="stretch")

saved_path = pipeline.data_file(name, "config", "industries", "{name}.yaml")
saved = pipeline.load_profile(name) if saved_path.exists() else None
if saved:
    st.info("This database already has a confirmed mapping, shown below. Saving replaces it.")
if st.button("Propose a mapping"):
    with st.spinner("Looking at the columns…"):
        st.session_state[f"proposal-{name}"] = propose(schema,
                                                       pipeline.default_labeler().client)
    for concept in CONCEPTS:
        st.session_state.pop(f"{name}-{concept}", None)
    for field in ("bad", "noun"):
        st.session_state.pop(f"{name}-{field}", None)
proposal = st.session_state.get(f"proposal-{name}")
if proposal is None and saved is None:
    st.stop()
if proposal:
    how = {"model": "the language model", "name rules": "rules about column names (no model "
           "was available)"}[proposal.source]
    st.caption(f"Proposed by {how}. Check every line.")
concepts = proposal.concepts if proposal else saved.concepts
bad = (proposal.bad_outcome if proposal else saved.bad_outcome) or ""
noun = proposal.noun if proposal else saved.noun

columns = [""] + [f"{table}.{c.name}" for table, cs in schema.items() for c in cs]
left, right = st.columns(2)
picked = {}
for place, concept in enumerate(CONCEPTS):
    side = left if place % 2 == 0 else right
    current = concepts.get(concept, "")
    label = f"{MEANINGS[concept]}{' (needed)' if concept in REQUIRED else ''}"
    picked[concept] = side.selectbox(
        label, columns, index=columns.index(current) if current in columns else 0,
        format_func=lambda c: c or "(none)", key=f"{name}-{concept}")

a, b, c, d = st.columns(4)
bad = a.text_input("Value that means a bad outcome", bad, key=f"{name}-bad")
noun = b.text_input("What the entities are called", noun, key=f"{name}-noun")
currency = c.text_input("Currency", saved.currency if saved else "USD", key=f"{name}-money")
value_label = d.text_input("What the money column means",
                           saved.value_label if saved else "value", key=f"{name}-label")
notice = st.text_input("Note shown with the results", saved.notice if saved else "",
                       key=f"{name}-notice")

mapped = {concept: column for concept, column in picked.items() if column}
others = [t for t in schema if t not in {column.split(".")[0] for column in mapped.values()}]
extra = st.multiselect("Other tables that an insight's query may also read", others, others,
                       key=f"{name}-extra")
profile = {"name": name, "currency": currency, "concepts": mapped,
           "bad_outcome": bad or None, "noun": noun or "entities",
           "value_label": value_label or "value", "notice": notice, "extra_tables": extra,
           "weights": saved.weights.model_dump() if saved and saved.weights else None}

st.subheader("Checks against the data")
results = checks(db, profile)
st.table({"Check": [r.name for r in results],
          "Result": ["passed" if r.passed else ("failed" if r.required else "warning")
                     for r in results],
          "Detail": [r.detail for r in results]})
if not usable(results):
    st.error("Fix the failed checks before saving.")
    st.stop()

sure = st.checkbox("I have checked every line of this mapping", key=f"{name}-sure")
who = st.text_input("Your name", key=f"{name}-who")
if st.button("Confirm and save", disabled=not (sure and who.strip())):
    path = save(saved_path.parent, name, profile, who)
    st.success(f"Saved to config/industries/{path.name}.")
if saved_path.exists():
    header = saved_path.read_text(encoding="utf-8").splitlines()[0]
    if header.startswith("#"):
        st.caption(header.lstrip("# "))
    if pipeline.data_file(name, "data", "insights", "{name}.json").exists():
        if st.button("Score it"):
            st.session_state["dataset"] = name
            st.switch_page("Home.py")
    else:
        st.write(f"To score it, add `data/insights/{name}.json` and "
                 f"`data/lineage/{name}.yaml`, the output of the insight engine.")
