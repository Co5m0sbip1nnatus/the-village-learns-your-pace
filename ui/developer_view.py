"""Developer view (Screen 8). Presentation aid, hidden behind a toggle."""

import streamlit as st

from core.schemas import PlayerState
from core.storage import Storage


def render(storage: Storage, state: PlayerState, copy: dict) -> None:
    st.divider()
    if not st.toggle(copy["dev_view"]["toggle"], key="dev_view_toggle"):
        return

    st.subheader(copy["dev_view"]["heading"])

    if state.profile is not None:
        with st.expander("Practice profile", expanded=False):
            st.json(state.profile.model_dump(mode="json"))

    if state.active_plan is not None:
        with st.expander("Scene plan", expanded=True):
            st.json(state.active_plan.model_dump(mode="json"))

    if state.active_npc_brief is not None:
        with st.expander("NPC brief"):
            st.json(state.active_npc_brief.model_dump(mode="json"))

    if state.transcripts:
        with st.expander("Scene transcript"):
            for turn in state.transcripts[-1].turns:
                st.text(f"[{turn.speaker}] {turn.text}")

    with st.expander("World state"):
        st.json(storage.load_world_state().model_dump(mode="json"))

    with st.expander("Audit log (latest first)"):
        for line in reversed(storage.read_audit_lines(20)):
            st.code(line, language="json")
