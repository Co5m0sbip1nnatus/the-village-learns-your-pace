"""Streamlit entry point. Routes screens; owns no game logic."""

import streamlit as st

from core.registry import load_copy
from core.storage import Storage
from ui import (
    developer_view,
    next_day,
    onboarding,
    prediction,
    quest,
    reflection,
    theme,
    welcome,
)

st.set_page_config(
    page_title="The Village Learns Your Pace",
    page_icon=":seedling:",
    layout="centered",
    initial_sidebar_state="collapsed",
)

SCREENS = {
    "welcome": welcome.render,
    "onboarding": onboarding.render,
    "prediction": prediction.render,
    "quest": quest.render,
    "reflection": reflection.render,
    "next_day": next_day.render,
}


def main() -> None:
    storage = Storage()
    state = storage.load_player_state()
    copy = load_copy(storage.content_dir)

    screen = state.session.current_screen
    theme.apply(day=state.session.current_day if screen != "welcome" else None)
    SCREENS.get(screen, welcome.render)(storage, state, copy)
    developer_view.render(storage, state, copy)


main()
