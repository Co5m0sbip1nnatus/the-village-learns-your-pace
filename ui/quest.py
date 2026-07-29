import streamlit as st

from control_tower import graph
from core.registry import load_npc_profiles
from core.schemas import PlayerState
from core.storage import Storage
from ui import garden


def _choose_scripted(storage: Storage, state: PlayerState, choice: dict) -> None:
    graph.complete_scene(storage, state, choice)
    st.session_state["npc_reply"] = choice["npc_reply"]
    st.session_state["outcome_summary"] = choice["outcome_summary"]


def _choose_live(storage: Storage, state: PlayerState, choice: dict) -> None:
    graph.live_choice(storage, state, choice)
    st.session_state["npc_reply"] = choice["npc_reply"]
    st.session_state["outcome_summary"] = choice["outcome_summary"]


def _render_choices(storage: Storage, state: PlayerState, script: dict, live: bool) -> None:
    handler = _choose_live if live else _choose_scripted
    for choice in script["choices"]:
        st.button(
            choice["text"],
            key=choice["choice_id"],
            use_container_width=True,
            on_click=handler,
            args=(storage, state, choice),
        )


def render(storage: Storage, state: PlayerState, copy: dict) -> None:
    assert state.active_plan is not None
    plan = state.active_plan
    st.header(copy["quest"]["heading"])
    if plan.scene_framing:
        st.caption(plan.scene_framing)

    script = graph.scene_script(storage, plan)
    npc = load_npc_profiles(storage.content_dir)[script["npc_id"]]

    live_client = graph.resolve_llm(storage)
    if live_client is not None and state.live_scene is None:
        state = graph.start_live_scene(storage, state)

    if state.live_scene is not None:
        live_state = state.live_scene
        for turn in state.transcripts[-1].turns:
            role = "user" if turn.speaker == "player" else "assistant"
            name = "You" if turn.speaker == "player" else npc["display_name"]
            with st.chat_message(role):
                st.markdown(f"**{name}**: {turn.text}")

        if live_state.crisis_paused:
            st.info(copy["quest"]["crisis_line"])
            postpone = next(c for c in script["choices"] if c["action_id"] == "postpone")
            st.button(
                postpone["text"],
                key="crisis_postpone",
                use_container_width=True,
                on_click=_choose_live,
                args=(storage, state, postpone),
            )
            return

        if plan.support.prepared_example:
            st.info(copy["quest"]["prepared_hint"])

        _render_choices(storage, state, script, live=True)

        if not live_state.forced_scripted:
            text = st.chat_input(
                copy["quest"]["input_placeholder"].format(npc=npc["display_name"]),
                key="live_input",
            )
            if text:
                with st.spinner(f"{npc['display_name']} is thinking..."):
                    graph.player_utterance(storage, state, text)
                st.rerun()
        return

    for line in script["opening_lines"]:
        with st.chat_message("assistant"):
            st.markdown(f"**{npc['display_name']}**: {line}")

    if plan.support.prepared_example:
        st.info(copy["quest"]["prepared_hint"])

    st.write("")
    _render_choices(storage, state, script, live=False)
