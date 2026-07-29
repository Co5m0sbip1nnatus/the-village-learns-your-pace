"""Visual tone for the demo (spec 20.1: cozy, quiet, not dashboard-first).

Everything here is presentation only. No game logic, no state.
"""

import streamlit as st

CSS = """
<style>
  #MainMenu, footer, header [data-testid="stToolbar"] { visibility: hidden; }

  .stApp {
    background: linear-gradient(180deg, #fbf7ee 0%, #f5efe2 100%);
  }
  .block-container { padding-top: 2.2rem; max-width: 46rem; }

  h1, h2, h3 { color: #3f3a33; letter-spacing: -0.01em; }
  h1 { font-weight: 600; }

  /* Narrator lines: the system voice, distinct from any NPC speech. */
  [data-testid="stCaptionContainer"] p {
    font-style: italic;
    color: #7a6f5f;
    font-size: 0.95rem;
  }

  /* Choice buttons read as things you say, not form controls. */
  .stButton > button {
    text-align: left;
    justify-content: flex-start;
    border-radius: 10px;
    border: 1px solid #e0d6c2;
    background: #fffdf8;
    color: #3f3a33;
    padding: 0.6rem 0.9rem;
    font-weight: 400;
    transition: border-color 120ms ease, transform 120ms ease;
  }
  .stButton > button:hover {
    border-color: #c9a227;
    transform: translateY(-1px);
  }
  .stButton > button[kind="primary"] {
    background: #6f7f5a;
    border-color: #6f7f5a;
    color: #fdfbf6;
  }

  [data-testid="stChatMessage"] {
    background: #fffdf8;
    border: 1px solid #ece3d2;
    border-radius: 12px;
  }

  .garden-panel {
    background: #fffdf8;
    border: 1px solid #e6dcc8;
    border-radius: 14px;
    padding: 0.9rem 1.1rem;
    margin: 0.4rem 0 1rem 0;
  }
  .garden-title {
    font-size: 0.72rem;
    text-transform: uppercase;
    letter-spacing: 0.09em;
    color: #9c9081;
    margin-bottom: 0.55rem;
  }
  .garden-row {
    display: flex;
    align-items: baseline;
    gap: 0.6rem;
    padding: 0.16rem 0;
    color: #4a443c;
    font-size: 0.93rem;
  }
  .garden-row.changed { color: #5d6b48; font-weight: 600; }
  .garden-icon { font-size: 1.05rem; }
</style>
"""


def apply(day: int | None = None) -> None:
    st.markdown(CSS, unsafe_allow_html=True)
    if day is not None:
        st.caption(f"Day {day} in the village")
