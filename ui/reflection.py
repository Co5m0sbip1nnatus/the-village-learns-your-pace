import uuid
from datetime import datetime, timezone

import streamlit as st

from control_tower import graph
from core.enums import Difficulty
from core.schemas import PlayerState, ReflectionAnswers
from core.storage import Storage

_YES_NO = {"yes": "Yes", "somewhat": "Somewhat", "no": "No"}


def _outcome_text(state: PlayerState) -> str:
    stashed = st.session_state.get("outcome_summary")
    if stashed:
        return stashed
    # Fallback after a page refresh: the last NPC line of the transcript.
    if state.transcripts and state.transcripts[-1].turns:
        return state.transcripts[-1].turns[-1].text
    return ""


def _submit(storage: Storage, state: PlayerState) -> None:
    assert state.profile is not None and state.active_plan is not None
    helped = st.session_state.get("refl_helped")
    reflection = ReflectionAnswers(
        reflection_id=f"refl_{uuid.uuid4().hex[:8]}",
        profile_id=state.profile.profile_id,
        quest_id=state.active_plan.quest_id,
        prediction_id=state.predictions[-1].prediction_id if state.predictions else "none",
        matched_expectation=st.session_state["refl_matched"] == "yes",
        felt_relevant=st.session_state["refl_relevant"] == "yes",
        support_helped=(helped == "yes") if helped is not None else None,
        felt_difficulty=Difficulty(st.session_state["refl_difficulty"]),
        recorded_at=datetime.now(timezone.utc),
    )
    state = graph.submit_reflection(storage, state, reflection)
    graph.advance_day(storage, state, state.events[-1])


def render(storage: Storage, state: PlayerState, copy: dict) -> None:
    c = copy["reflection"]
    st.header(c["heading"])

    npc_reply = st.session_state.get("npc_reply")
    if npc_reply:
        with st.chat_message("assistant"):
            st.markdown(npc_reply)
    st.write(_outcome_text(state))
    if state.active_plan is not None and state.active_plan.reflection_framing:
        st.caption(state.active_plan.reflection_framing)

    plan = state.active_plan
    supported = plan is not None and (
        plan.support.prepared_example or plan.support.companion_npc_id is not None
    )

    with st.form("reflection"):
        st.radio(
            c["matched_question"],
            options=list(_YES_NO),
            format_func=_YES_NO.get,
            horizontal=True,
            key="refl_matched",
        )
        st.radio(
            c["relevant_question"],
            options=list(_YES_NO),
            format_func=_YES_NO.get,
            horizontal=True,
            key="refl_relevant",
        )
        if supported:
            st.radio(
                c["support_question"],
                options=list(_YES_NO),
                format_func=_YES_NO.get,
                horizontal=True,
                key="refl_helped",
            )
        st.radio(
            c["difficulty_question"],
            options=[d.value for d in Difficulty],
            format_func=str.capitalize,
            horizontal=True,
            key="refl_difficulty",
        )
        st.form_submit_button(c["submit"], type="primary", on_click=_submit, args=(storage, state))
