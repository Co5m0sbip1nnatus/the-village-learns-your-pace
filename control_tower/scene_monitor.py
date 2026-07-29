"""Deterministic scene supervisor (TECH_DESIGN 3.3).

The monitor is the concrete form of "the control tower controls NPCs": it
checks player input before the LLM sees it, budgets turns, injects directives
into the NPC agent's context, and decides when the scene must end or drop to
scripted mode. All decisions are plain code; graph.py orchestrates and audits.
"""

import uuid

from core.schemas import MonitorDirective

TURN_CAP = 8
WRAP_UP_TURN = 6
FAILURE_LIMIT = 2

# Spec 19.5: this jam is not a crisis tool. If any of these appear in player
# input, the scene pauses with a neutral message and the text never reaches
# the LLM or the transcript.
CRISIS_KEYWORDS = frozenset(
    {
        "kill myself",
        "killing myself",
        "suicide",
        "suicidal",
        "hurt myself",
        "harm myself",
        "self-harm",
        "self harm",
        "end my life",
        "want to die",
        "better off dead",
    }
)


def contains_crisis_language(text: str) -> bool:
    lowered = text.casefold()
    return any(keyword in lowered for keyword in CRISIS_KEYWORDS)


def wrap_up_directive(turn_index: int) -> MonitorDirective:
    return MonitorDirective(
        directive_id=f"dir_{uuid.uuid4().hex[:8]}",
        trigger="turn_budget",
        text="Bring the conversation to a natural close within your next reply.",
        issued_at_turn=turn_index,
    )


def wrap_up_requested_directive(turn_index: int) -> MonitorDirective:
    return MonitorDirective(
        directive_id=f"dir_{uuid.uuid4().hex[:8]}",
        trigger="wrap_up_signal",
        text="The scene goal is close. Steer gently toward finishing the moment.",
        issued_at_turn=turn_index,
    )
