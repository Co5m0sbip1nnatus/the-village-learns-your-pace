import streamlit as st

from control_tower import graph
from core.registry import load_npc_profiles
from core.schemas import PlayerState
from core.storage import Storage


def _choose(storage: Storage, state: PlayerState, choice: dict) -> None:
    graph.complete_scene(storage, state, choice)
    st.session_state["npc_reply"] = choice["npc_reply"]
    st.session_state["outcome_summary"] = choice["outcome_summary"]


def render(storage: Storage, state: PlayerState, copy: dict) -> None:
    assert state.active_plan is not None
    plan = state.active_plan
    st.header(copy["quest"]["heading"])
    if plan.scene_framing:
        st.caption(plan.scene_framing)

    script = graph.scene_script(storage, plan)
    npc = load_npc_profiles(storage.content_dir)[script["npc_id"]]

    for line in script["opening_lines"]:
        with st.chat_message("assistant"):
            st.markdown(f"**{npc['display_name']}**: {line}")

    if plan.support.prepared_example:
        st.info(copy["quest"]["prepared_hint"])

    st.write("")
    for choice in script["choices"]:
        st.button(
            choice["text"],
            key=choice["choice_id"],
            use_container_width=True,
            on_click=_choose,
            args=(storage, state, choice),
        )
