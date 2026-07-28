from datetime import datetime, timezone

import pytest

from core.errors import RuleViolation, UngroundedReference
from core.registry import load_registry
from core.schemas import PlayerEvent, WorldRipplePlan
from core.storage import DEFAULT_CONTENT_DIR
from core.world_reducer import apply_world_ripple
from control_tower.graph import resolve_ripple

NOW = datetime(2026, 7, 28, 12, 0, 0, tzinfo=timezone.utc)


@pytest.fixture
def registry():
    return load_registry(DEFAULT_CONTENT_DIR)


def _event(event_id: str = "evt_001", action_id: str = "mention_quantity_error") -> PlayerEvent:
    return PlayerEvent(
        event_id=event_id,
        profile_id="maya_new_employee",
        quest_id="community_garden_preparation",
        event_type="scene_action",
        action_id=action_id,
        occurred_at=NOW,
    )


def _maya_ripple(storage, event: PlayerEvent) -> WorldRipplePlan:
    from core.schemas import ScenePlan
    import json

    fixture = json.loads(
        (storage.content_dir / "fallback_plans.json").read_text(encoding="utf-8")
    )["plans"]["incorrect_supply_order"]
    plan = ScenePlan.model_validate(fixture["scene"])
    return resolve_ripple(storage, plan, event)


def test_apply_valid_ripple(storage, registry):
    world = storage.initial_world_state()
    event = _event()
    new = apply_world_ripple(world, _maya_ripple(storage, event), event, registry)

    assert new.day == world.day + 1
    assert new.objects["garden_supply_crates"].state_id == "correct_quantity_delivered"
    assert len(new.npc_memories) == 1
    assert new.npc_memories[0].npc_id == "theo"
    assert len(new.follow_up_events) == 1
    assert new.applied_event_ids == {"evt_001"}


def test_input_world_is_not_mutated(storage, registry):
    world = storage.initial_world_state()
    event = _event()
    apply_world_ripple(world, _maya_ripple(storage, event), event, registry)
    assert world.day == 1
    assert world.objects["garden_supply_crates"].state_id == "incorrect_order_pending"
    assert world.applied_event_ids == set()


def test_replay_is_idempotent(storage, registry):
    world = storage.initial_world_state()
    event = _event()
    ripple = _maya_ripple(storage, event)
    once = apply_world_ripple(world, ripple, event, registry)
    twice = apply_world_ripple(once, ripple, event, registry)
    assert twice == once
    assert len(twice.npc_memories) == 1
    assert twice.day == once.day


def test_unknown_object_is_rejected(storage, registry):
    world = storage.initial_world_state()
    event = _event()
    ripple = _maya_ripple(storage, event)
    ripple.visible_trace.object_id = "invented_fountain"
    with pytest.raises(UngroundedReference):
        apply_world_ripple(world, ripple, event, registry)


def test_disallowed_state_is_rejected(storage, registry):
    world = storage.initial_world_state()
    event = _event()
    ripple = _maya_ripple(storage, event)
    ripple.visible_trace.allowed_state_id = "selected_style_installed"
    with pytest.raises(UngroundedReference):
        apply_world_ripple(world, ripple, event, registry)


def test_mismatched_grounding_event_is_rejected(storage, registry):
    world = storage.initial_world_state()
    event = _event()
    ripple = _maya_ripple(storage, event)
    ripple.npc_memory.grounded_event_id = "evt_other"
    with pytest.raises(UngroundedReference):
        apply_world_ripple(world, ripple, event, registry)


def test_mandatory_follow_up_is_rejected(storage, registry):
    world = storage.initial_world_state()
    event = _event()
    ripple = _maya_ripple(storage, event)
    ripple.gentle_follow_up.optional = False
    with pytest.raises(RuleViolation):
        apply_world_ripple(world, ripple, event, registry)
