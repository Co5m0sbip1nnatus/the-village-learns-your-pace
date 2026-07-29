import streamlit as st

from control_tower import graph
from control_tower.profile_builder import OnboardingAnswers, build_profile
from core.enums import CounterpartType, Difficulty, TargetSkill
from core.schemas import PlayerState
from core.storage import Storage


def _submit(storage: Storage) -> None:
    answers = OnboardingAnswers(
        moment=TargetSkill(st.session_state["ob_moment"]),
        context=st.session_state["ob_context"],
        worry=st.session_state["ob_worry"],
        counterpart=CounterpartType(st.session_state["ob_counterpart"]),
        supports=st.session_state["ob_supports"],
        difficulty=Difficulty(st.session_state["ob_difficulty"]),
        situation_text=st.session_state["ob_situation"].strip() or None,
    )
    with st.spinner("The village is arranging today's task..."):
        graph.start_run(storage, build_profile(answers))


def render(storage: Storage, state: PlayerState, copy: dict) -> None:
    c = copy["onboarding"]
    st.header(c["heading"])

    with st.form("onboarding"):
        moment_labels = c["moment_options"]
        st.radio(
            c["moment_question"],
            options=list(moment_labels),
            format_func=lambda k: moment_labels[k],
            key="ob_moment",
        )
        st.radio(c["context_question"], options=c["context_options"], key="ob_context")
        counterpart_labels = c["counterpart_options"]
        st.radio(
            c["counterpart_question"],
            options=list(counterpart_labels),
            format_func=lambda k: counterpart_labels[k],
            key="ob_counterpart",
        )
        worry_labels = c["worry_options"]
        st.radio(
            c["worry_question"],
            options=list(worry_labels),
            format_func=lambda k: worry_labels[k],
            key="ob_worry",
        )
        support_labels = c["support_options"]
        st.multiselect(
            c["support_question"],
            options=[k for k in support_labels if k != "none"],
            format_func=lambda k: support_labels[k],
            key="ob_supports",
        )
        st.radio(
            c["difficulty_question"],
            options=[d.value for d in Difficulty],
            format_func=str.capitalize,
            horizontal=True,
            key="ob_difficulty",
        )
        st.text_area(
            c["situation_question"],
            placeholder=c["situation_placeholder"],
            max_chars=300,
            key="ob_situation",
        )
        st.form_submit_button(c["submit"], type="primary", on_click=_submit, args=(storage,))
