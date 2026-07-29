import streamlit as st

from control_tower import graph
from core.schemas import PlayerState
from core.storage import Storage


def _start_demo(storage: Storage, profile_id: str) -> None:
    profile = next(
        p for p in storage.load_demo_profiles() if p.profile_id == profile_id
    )
    with st.spinner("The village is arranging today's task..."):
        graph.start_run(storage, profile)


def _go_onboarding(storage: Storage, state: PlayerState) -> None:
    state.session.current_screen = "onboarding"
    storage.save_player_state(state)


def render(storage: Storage, state: PlayerState, copy: dict) -> None:
    c = copy["welcome"]
    st.title(c["title"])
    st.write(c["subtitle"])

    col1, col2 = st.columns(2)
    col1.button(
        c["try_maya"],
        use_container_width=True,
        on_click=_start_demo,
        args=(storage, "maya_new_employee"),
    )
    col2.button(
        c["try_daniel"],
        use_container_width=True,
        on_click=_start_demo,
        args=(storage, "daniel_grad_student"),
    )
    st.button(
        c["start_custom"],
        type="primary",
        use_container_width=True,
        on_click=_go_onboarding,
        args=(storage, state),
    )
