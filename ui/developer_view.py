"""Developer view (Screen 8). Presentation aid, hidden behind a toggle.

Answers "why did the control tower choose this" (spec section 21): selection
scores, evidence with categorical confidence, validation status, and the list
of inferences the tower deliberately did not make.
"""

import streamlit as st

from core.schemas import PlayerState
from core.storage import Storage


def _selection(state: PlayerState) -> None:
    chosen = state.active_plan.scene_problem_id if state.active_plan else None
    with st.expander("Selection scores", expanded=True):
        for cand in state.selection_candidates:
            marker = "chosen" if cand.scene_problem_id == chosen else "not used: lower score"
            st.markdown(f"**{cand.scene_problem_id}** ({marker}), score {cand.score}")
            for reason, points in cand.breakdown.items():
                st.markdown(f"- {reason}: +{points}")


def _evidence_used(state: PlayerState) -> None:
    used = set(state.active_plan.evidence_ids_used)
    with st.expander("Evidence behind this plan"):
        for item in state.profile.evidence:
            if item.evidence_id in used:
                st.markdown(
                    f"- `{item.dimension}` = {item.value} "
                    f"(source: {item.source.value}, confidence: {item.confidence.value})"
                )


def render(storage: Storage, state: PlayerState, copy: dict) -> None:
    st.divider()
    if not st.toggle(copy["dev_view"]["toggle"], key="dev_view_toggle"):
        return

    st.subheader(copy["dev_view"]["heading"])

    if state.selection_candidates:
        _selection(state)

    if state.profile is not None and state.active_plan is not None:
        _evidence_used(state)

    if state.profile is not None:
        with st.expander("Practice profile"):
            st.json(state.profile.model_dump(mode="json"))

    if state.active_plan is not None:
        with st.expander("Scene plan"):
            st.json(state.active_plan.model_dump(mode="json"))

    if state.active_npc_brief is not None:
        with st.expander("NPC brief"):
            st.json(state.active_npc_brief.model_dump(mode="json"))

    if state.transcripts:
        with st.expander("Scene transcript"):
            st.caption(f"mode: {state.transcripts[-1].mode}, ended by: {state.transcripts[-1].ended_by}")
            for turn in state.transcripts[-1].turns:
                st.text(f"[{turn.speaker}] {turn.text}")

    with st.expander("World state"):
        st.json(storage.load_world_state().model_dump(mode="json"))

    with st.expander("Validation and audit (latest first)"):
        for line in reversed(storage.read_audit_lines(20)):
            st.code(line, language="json")

    with st.expander("Not inferred"):
        for line in copy["dev_view"]["not_inferred"]:
            st.markdown(f"- {line}")
