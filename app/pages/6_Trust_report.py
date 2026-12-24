"""How far to trust all this: the evaluation, from saved results only, and the limits."""
import json

import streamlit as st

from ips import pipeline
from ips.trust import headline, notes

ROLES = {"build": "used while building", "unseen": "made after the rules were frozen",
         "public": "real public complaints"}
# non-breaking spaces keep each status on one line
ICONS = {"met": "✅\u00a0met", "not met": "❌\u00a0not\u00a0met", "partial": "◐\u00a0partial",
         "reported": "•\u00a0reported", "not measured": "—\u00a0not\u00a0measured"}

st.set_page_config(page_title="Trust report", layout="wide")
st.title("Trust report")
st.warning("Most of the data here is invented. These results show how the system behaves, "
           "not how accurate it would be on your own data.")

path = pipeline.ROOT / "eval" / "results" / "summary.json"
if not path.exists():
    st.info("No evaluation has been saved yet. Run: uv run python eval/run.py report")
    st.stop()
summary = json.loads(path.read_text(encoding="utf-8"))
st.caption(f"Saved {summary['made'][:16].replace('T', ' ')} UTC at version {summary['commit']}. "
           + ("Scoring rules are unchanged since they were frozen."
              if summary["scoring_unchanged_since_tag"]
              else "**Scoring rules changed after the freeze.**"))

st.info("\n".join(f"- {note}" for note in notes(summary)))

st.subheader("Targets and results")
rows = headline(summary)
st.table({"Question": [r["Question"] for r in rows], "Target": [r["Target"] for r in rows],
          "Measured": [r["Measured"] for r in rows],
          "Status": [ICONS[r["Status"]] for r in rows]})

st.subheader("The data each result comes from")
table = []
for name, data in summary["datasets"].items():
    if data.get("status") != "run":
        table.append({"Data set": name, "What it is": ROLES[data["role"]], "Insights": "not run",
                      "Messages read by the model": "-"})
        continue
    sources = data["label_sources"]
    read = sources.get("live", 0) + sources.get("cached", 0)
    table.append({"Data set": name, "What it is": ROLES[data["role"]],
                  "Insights": str(data["insights"]),
                  "Messages read by the model": f"{read} of {sum(sources.values())}"})
st.dataframe(table, hide_index=True, width="stretch")
st.caption(summary["past_week_note"])

st.subheader("Known limits")
limits = (pipeline.ROOT / "docs" / "limits.md").read_text(encoding="utf-8")
st.markdown(limits.split("\n", 1)[1])
