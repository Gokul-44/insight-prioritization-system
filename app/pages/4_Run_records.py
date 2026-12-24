"""Where every number came from: one record for each scoring run."""
import common
import streamlit as st

from ips import pipeline
from ips.telemetry import read_records

st.set_page_config(page_title="Run records", layout="wide")
name = common.pick_dataset()
common.load(name)

st.title("Run records")
st.caption("A record is kept when a screen or `uv run ips score` reads and scores a data "
           "set, in data/runs/. No keys and no message text are stored.")
records = read_records(pipeline.RUNS, 30)
if not records:
    st.info("No run has been recorded yet.")
    st.stop()

st.dataframe(
    [{"Run": r["run_id"], "Data set": r["dataset"], "Data up to": r["as_of"],
      "Seconds": r["seconds"], "Model calls": len(r["llm_calls"]), "Tokens": r["tokens"],
      "Cost at list price (USD)": r["cost_usd_at_list_price"],
      "Output fingerprint": r["output_hash"]} for r in records],
    hide_index=True, width="stretch")

record = st.selectbox("Look at one run", records, format_func=lambda r: r["run_id"])
st.write(f"Scoring rules: `{record['scoring_version']}`. Model: `{record['model']}`. "
         f"Run at {record['time']}.")
st.subheader("Fingerprints of the inputs")
st.table({"Input": list(record["inputs"]), "Fingerprint": list(record["inputs"].values())})

st.subheader("Where the severity labels came from")
words = {"live": "read by the model now", "cached": "saved answer, used again",
         "replayed": "saved answer, used because the model was unavailable",
         "rating": "fallback: estimated from the star rating",
         "missing": "fallback: not read"}
sources = record["label_sources"]
st.table({"Source": [words.get(k, k) for k in sources], "Records": list(sources.values())})

st.subheader("Database queries")
st.dataframe(record["sql"], hide_index=True)
st.subheader("Model calls")
if record["llm_calls"]:
    st.dataframe(record["llm_calls"], hide_index=True, width="stretch")
else:
    st.write("This run made no model calls.")
