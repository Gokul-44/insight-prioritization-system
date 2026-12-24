"""The executive view: what to act on first, and why, in plain words."""
import common
import streamlit as st

st.set_page_config(page_title="What to act on first", layout="centered")
name = common.pick_dataset()
outcome = common.load(name)
profile = outcome.profile

st.title("What to act on first")
st.caption(f"{profile.notice} Data up to {outcome.as_of:%d %b %Y}.")
if note := common.estimate_note(outcome):
    st.caption(note)


def card(item, repeats) -> None:
    result = item.result
    with st.container(border=True):
        left, right = st.columns([4, 1])
        left.markdown(f"**{item.rank}. {item.insight.title}**")
        left.write(item.reason)
        if repeats:
            left.caption("Also reported as: " + "; ".join(r.insight.title for r in repeats))
        if item.close_to:
            below = outcome.get(item.close_to).insight.title
            left.caption(f"Too close to call against: {below}")
        if item.action:
            left.markdown(f"**{item.action['owner']}:** {item.action['action']}")
        else:
            left.caption("Owner not assigned yet")
        if item.evidence.affected_value is not None:
            left.caption(f"{common.money(item.evidence.affected_value, profile.currency)} "
                         f"{profile.value_label} affected")
        right.markdown(f"## {result.score:.0f}")
        right.badge(result.band, color=common.BAND_COLOURS[result.band])
        if right.button("Why?", key=f"why-{item.insight.insight_id}"):
            st.session_state["insight"] = item.insight.insight_id
            st.switch_page("pages/1_Why_this_score.py")


for lane, heading in common.LANES.items():
    in_lane = [s for s in outcome.scored if s.result.lane == lane]
    repeats = {}  # lead id -> duplicates in the same lane, shown on the lead's card
    for s in in_lane:
        if s.duplicate_of and outcome.get(s.duplicate_of).result.lane == lane:
            repeats.setdefault(s.duplicate_of, []).append(s)
    hidden = {s.insight.insight_id for group in repeats.values() for s in group}
    items = sorted((s for s in in_lane if s.insight.insight_id not in hidden),
                   key=lambda s: s.rank)
    if not items:
        continue
    st.subheader(heading)
    for item in items[:5]:
        card(item, repeats.get(item.insight.insight_id, []))
    if len(items) > 5:
        with st.expander(f"{len(items) - 5} more"):
            for item in items[5:]:
                card(item, repeats.get(item.insight.insight_id, []))

st.caption("Priority runs from 0 to 100, worked out by a fixed formula. An AI model reads how "
           "bad each message is and the numbers written in a summary; it never writes a score.")
