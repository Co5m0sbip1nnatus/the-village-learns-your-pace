"""Garden state panel: the before and after picture of the world (spec 20.2).

Reads world state and renders one line per visible object. Objects whose state
changed since the reference snapshot are highlighted, which is what makes the
next-day reveal land.
"""

import html

import streamlit as st

from core.schemas import WorldState

# Icon and phrasing per object state. Player-facing copy, no clinical terms.
OBJECT_STATES: dict[str, dict[str, tuple[str, str]]] = {
    "garden_supply_crates": {
        "incorrect_order_pending": ("box", "Supply crates: the delivered count does not match the sheet"),
        "correct_quantity_delivered": ("box", "Supply crates: the right count, stacked by the beds"),
    },
    "garden_bulletin_board": {
        "original_order_posted": ("pin", "Bulletin board: the original order sheet"),
        "revised_order_posted": ("pin", "Bulletin board: the revised order sheet"),
    },
    "garden_centerpiece": {
        "undecorated": ("plant", "Centerpiece: still bare"),
        "selected_style_installed": ("plant", "Centerpiece: the style you chose, set up"),
    },
    "supply_shelves": {
        "unlabeled": ("shelf", "Supply shelves: unlabeled"),
        "labeled": ("shelf", "Supply shelves: every shelf labeled"),
    },
    "welcome_sign": {
        "blank": ("sign", "Welcome sign: blank"),
        "message_painted": ("sign", "Welcome sign: painted with your words"),
    },
}

ICONS = {
    "box": "\U0001F4E6",
    "pin": "\U0001F4CC",
    "plant": "\U0001F33F",
    "shelf": "\U0001F5C2",
    "sign": "\U0001FAA7",
}


def describe(object_id: str, state_id: str) -> tuple[str, str]:
    icon, text = OBJECT_STATES.get(object_id, {}).get(
        state_id, ("plant", f"{object_id}: {state_id}")
    )
    return ICONS.get(icon, "\U0001F33F"), text


def render(world: WorldState, title: str = "The garden right now", before: WorldState | None = None) -> None:
    rows = []
    for object_id, obj in world.objects.items():
        if not obj.visible:
            continue
        icon, text = describe(object_id, obj.state_id)
        changed = (
            before is not None
            and object_id in before.objects
            and before.objects[object_id].state_id != obj.state_id
        )
        cls = "garden-row changed" if changed else "garden-row"
        rows.append(
            f'<div class="{cls}"><span class="garden-icon">{icon}</span>'
            f"<span>{html.escape(text)}</span></div>"
        )
    st.markdown(
        f'<div class="garden-panel"><div class="garden-title">{html.escape(title)}</div>'
        + "".join(rows)
        + "</div>",
        unsafe_allow_html=True,
    )
