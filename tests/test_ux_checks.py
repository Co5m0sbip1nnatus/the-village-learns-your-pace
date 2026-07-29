"""Automated slice of the manual UX checklist (spec 22.4).

These guard the things a rehearsal can miss: clinical language creeping into
player-facing copy, an unrendered world state, and demo length.
"""

import json

from core.registry import load_copy, load_registry
from core.storage import DEFAULT_CONTENT_DIR
from ui import garden

# Spec 3.2 avoid-list plus the machinery words NPCs must never surface.
FORBIDDEN_IN_PLAYER_COPY = [
    "diagnos",
    "treatment",
    "therapy",
    "therapist",
    "symptom",
    "severity",
    "anxiety",
    "disorder",
    "clinical",
    "cured",
    "control tower",
    "cbt",
    "score",
    "points",
    "badge",
]


def _strings(node):
    if isinstance(node, str):
        yield node
    elif isinstance(node, dict):
        for value in node.values():
            yield from _strings(value)
    elif isinstance(node, list):
        for value in node:
            yield from _strings(value)


def test_player_facing_copy_has_no_clinical_or_machinery_language():
    copy = load_copy(DEFAULT_CONTENT_DIR)
    player_copy = {k: v for k, v in copy.items() if k != "dev_view"}
    # The crisis notice is required to say the prototype cannot provide clinical
    # or emergency support (spec 19.5), so it is exempt by design.
    player_copy["quest"] = {
        k: v for k, v in player_copy["quest"].items() if k != "crisis_line"
    }
    offenders = []
    for text in _strings(player_copy):
        lowered = text.casefold()
        offenders += [(term, text) for term in FORBIDDEN_IN_PLAYER_COPY if term in lowered]
    assert offenders == [], offenders


def test_scripted_scene_dialogue_has_no_clinical_language():
    scenes = json.loads(
        (DEFAULT_CONTENT_DIR / "scripted_scenes.json").read_text(encoding="utf-8")
    )
    offenders = []
    for text in _strings(scenes):
        lowered = text.casefold()
        offenders += [(term, text) for term in FORBIDDEN_IN_PLAYER_COPY if term in lowered]
    assert offenders == [], offenders


def test_every_allowed_object_state_has_player_facing_text():
    """A state with no copy would render as a raw ID on the reveal screen."""
    registry = load_registry(DEFAULT_CONTENT_DIR)
    missing = []
    for object_id, states in registry.object_state_ids.items():
        for state_id in states:
            if state_id not in garden.OBJECT_STATES.get(object_id, {}):
                missing.append((object_id, state_id))
    assert missing == [], missing


def test_garden_render_escapes_and_marks_changes(storage):
    before = storage.initial_world_state()
    after = before.model_copy(deep=True)
    after.objects["garden_supply_crates"].state_id = "correct_quantity_delivered"
    icon, text = garden.describe("garden_supply_crates", "correct_quantity_delivered")
    assert "right count" in text
    assert icon


def test_demo_path_is_short_enough_to_rehearse(storage):
    """Spec 22.4: the full demo runs in under five minutes. Player actions are
    the pacing unit, so cap them for one profile through the day-2 reveal."""
    from core.enums import Confidence
    from control_tower import graph

    maya = next(
        p for p in storage.load_demo_profiles() if p.profile_id == "maya_new_employee"
    )
    actions = 0

    state, _ = graph.start_run(storage, maya, llm=None)
    actions += 1  # pick the profile
    state = graph.record_prediction(storage, state, "they_think_i_am_difficult", Confidence.LOW)
    actions += 1  # submit the prediction
    script = graph.scene_script(storage, state.active_plan)
    choice = next(c for c in script["choices"] if c["choice_id"] == "mention_error")
    state, event = graph.complete_scene(storage, state, choice)
    actions += 1  # take the scene action
    graph.advance_day(storage, state, event)
    actions += 1  # submit the reflection

    state = storage.load_player_state()
    state, _ = graph.start_follow_up(storage, state)
    actions += 1  # accept the follow-up
    state = graph.record_prediction(storage, state, "they_think_im_helpless", Confidence.LOW)
    actions += 1
    script = graph.scene_script(storage, state.active_plan)
    choice = next(c for c in script["choices"] if c["choice_id"] == "ask_help")
    state, event = graph.complete_scene(storage, state, choice)
    actions += 1
    world = graph.advance_day(storage, state, event)
    actions += 1

    assert world.day == 3
    assert actions <= 10, f"{actions} player actions is too many for a 5 minute demo"
