"""What the ranking would have looked like in past weeks, against simply counting."""
import altair as alt
import common
import pandas as pd
import streamlit as st

from ips import pipeline
from ips.history import history

OURS, COUNT = "This system", "Counting only"

st.set_page_config(page_title="Time machine", layout="wide")
name = common.pick_dataset()
common.load(name)  # builds the database if it is not there yet


@st.cache_resource(max_entries=8, show_spinner="Going back week by week…")
def past(name, stamp):
    return history(name)


rows = past(name, common.stamp(pipeline.db_file(name)))
st.title("Time machine")
st.caption("Each week uses the messages dated up to that week. Money values are today's, and "
           "many past severity levels are estimates from star ratings. Problems only. Place 1 "
           "is the top of the list. Claims are not checked here, so scores and places can differ "
           "from Home, even for the latest week.")
if not rows:
    st.info("There is not enough history yet.")
    st.stop()

weeks = sorted({r["week"] for r in rows})
week = st.select_slider("Week ending", weeks, value=weeks[-1],
                        format_func=lambda d: f"{d:%d %b}")
st.dataframe(
    [{"Place": r["position"], "Place by counting": r["position_by_count"],
      "Insight": r["title"], "Score": r["score"], "Affected": r["affected"]}
     for r in sorted(rows, key=lambda r: r["position"]) if r["week"] == week],
    hide_index=True, width="stretch")

st.subheader("One insight over time")
titles = {r["insight_id"]: r["title"] for r in rows}
chosen = st.selectbox("Insight", list(titles), format_func=titles.get)
mine = [r for r in rows if r["insight_id"] == chosen]
data = pd.DataFrame(
    [{"Week ending": pd.Timestamp(r["week"]), "Method": method, "Place": r[column]}
     for r in mine for method, column in ((OURS, "position"), (COUNT, "position_by_count"))])
bottom = max(r["position"] for r in rows)
colour = alt.Color("Method:N", scale=alt.Scale(domain=[OURS, COUNT],
                                               range=["#257de0", "#f47230"]),
                   legend=alt.Legend(orient="top", title=None))
dash = alt.StrokeDash("Method:N", scale=alt.Scale(domain=[OURS, COUNT],
                                                  range=[[1, 0], [6, 4]]), legend=None)
base = alt.Chart(data).encode(
    x=alt.X("Week ending:T", axis=alt.Axis(format="%d %b", grid=False, tickCount=8)),
    y=alt.Y("Place:Q", scale=alt.Scale(domain=[1, bottom], reverse=True, padding=8),
            axis=alt.Axis(values=list(range(1, bottom + 1)), format="d",
                          title="Place (1 is the top)")),
    color=colour,
    tooltip=[alt.Tooltip("Week ending:T", format="%d %b %Y"), "Method:N", "Place:Q"])
st.altair_chart((base.mark_line(strokeWidth=2).encode(strokeDash=dash)
                 + base.mark_point(filled=True, size=70)).properties(height=320),
                width="stretch")
with st.expander("The numbers behind the chart"):
    st.dataframe([{"Week ending": r["week"], "Place": r["position"],
                   "Place by counting": r["position_by_count"], "Score": r["score"],
                   "Affected": r["affected"]} for r in mine], hide_index=True)
