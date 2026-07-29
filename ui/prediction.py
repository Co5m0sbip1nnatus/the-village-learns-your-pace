import streamlit as st

from control_tower import graph
from core.enums import Confidence
from core.registry import load_prediction_prompt
from core.schemas import PlayerState
from core.storage import Storage
from ui import garden


def _submit(storage: Storage, state: PlayerState) -> None:
    graph.record_prediction(
        storage,
        state,
        st.session_state["pred_option"],
        Confidence(st.session_state["pred_confidence"]),
    )


def render(storage: Storage, state: PlayerState, copy: dict) -> None:
    assert state.active_plan is not None
    st.header(copy["prediction"]["heading"])
    garden.render(storage.load_world_state(), title="The garden as you find it")
    if state.active_plan.scene_framing:
        st.caption(state.active_plan.scene_framing)

    prompt = load_prediction_prompt(storage.content_dir, state.active_plan.prediction_prompt_id)
    if state.active_prediction_options:
        option_text = {o.option_id: o.text for o in state.active_prediction_options}
    else:
        option_text = {o["option_id"]: o["text"] for o in prompt["options"]}

    with st.form("prediction"):
        st.radio(
            prompt["question"],
            options=list(option_text),
            format_func=lambda k: option_text[k],
            key="pred_option",
        )
        st.radio(
            copy["prediction"]["confidence_question"],
            options=[c.value for c in Confidence],
            format_func=str.capitalize,
            horizontal=True,
            key="pred_confidence",
        )
        st.form_submit_button(
            copy["prediction"]["submit"], type="primary", on_click=_submit, args=(storage, state)
        )
