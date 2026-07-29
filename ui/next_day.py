import streamlit as st

from control_tower import graph
from core.schemas import PlayerState
from core.storage import Storage
from ui import garden

STATE_TEXT = {
    "correct_quantity_delivered": "The correct supply crates arrived and are stacked by the garden beds. The revised order sheet hangs on the board.",
    "selected_style_installed": "The centerpiece you chose is set up in the middle of the garden.",
    "labeled": "Every shelf carries a clear label now, in two kinds of handwriting.",
    "message_painted": "The welcome sign carries the words you chose, drying in the morning sun.",
}


def _accept(storage: Storage, state: PlayerState) -> None:
    graph.start_follow_up(storage, state)


def _replay(storage: Storage, state: PlayerState) -> None:
    graph.advance_day(storage, state, state.events[-1])
    st.toast("Replayed. Nothing was duplicated.")


def _reset(storage: Storage) -> None:
    graph.reset(storage)
    for key in list(st.session_state.keys()):
        del st.session_state[key]


def render(storage: Storage, state: PlayerState, copy: dict) -> None:
    c = copy["next_day"]
    st.header(c["heading"])

    world = storage.load_world_state()
    last_event = state.events[-1] if state.events else None

    if last_event is None or last_event.action_id == "postpone":
        st.write(c["postponed_line"])
    else:
        assert state.active_plan is not None
        ripple = state.active_ripple or graph.resolve_ripple(storage, state.active_plan, last_event)

        st.subheader(c["trace_heading"])
        changed = world.objects[ripple.visible_trace.object_id]
        st.write(STATE_TEXT.get(changed.state_id, changed.state_id))
        garden.render(
            world,
            title="The garden this morning",
            before=storage.initial_world_state(),
        )

        st.subheader(c["memory_heading"])
        if world.npc_memories:
            memory = world.npc_memories[-1]
            with st.chat_message("assistant"):
                st.markdown(f"**{memory.npc_id.capitalize()}**: {memory.callback_text}")

        st.subheader(c["ripple_heading"])
        st.write(ripple.community_ripple.short_description)

        if world.follow_up_events:
            follow_up = world.follow_up_events[-1]
            st.subheader(c["follow_up_heading"])
            st.write(f"{follow_up.title}. {c['follow_up_note']}")
            if not state.session.follow_up_accepted:
                st.button(
                    f"Accept: {follow_up.title}",
                    key="accept_follow_up",
                    type="primary",
                    use_container_width=True,
                    on_click=_accept,
                    args=(storage, state),
                )

        st.caption(ripple.reflection_line)

    st.divider()
    col1, col2 = st.columns(2)
    if last_event is not None and last_event.action_id != "postpone":
        col1.button(
            c["replay"],
            use_container_width=True,
            on_click=_replay,
            args=(storage, state),
        )
    col2.button(
        c["reset"],
        type="primary",
        use_container_width=True,
        on_click=_reset,
        args=(storage,),
    )
