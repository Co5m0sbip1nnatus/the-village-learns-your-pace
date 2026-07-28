"""Deterministic world-state reducer.

The LLM (or a fixture) proposes a WorldRipplePlan; this module is the only code
that applies it to canonical world state. Grounding is re-checked here even
though the validation gate runs earlier, so the reducer stays safe on its own.
"""

from core.errors import RuleViolation, UngroundedReference
from core.schemas import AllowedContentRegistry, PlayerEvent, WorldRipplePlan, WorldState


def _check_grounding(
    ripple: WorldRipplePlan,
    source_event: PlayerEvent,
    registry: AllowedContentRegistry,
) -> None:
    trace = ripple.visible_trace
    if trace.object_id not in registry.object_ids:
        raise UngroundedReference(f"unknown object: {trace.object_id}")
    if trace.allowed_state_id not in registry.object_state_ids[trace.object_id]:
        raise UngroundedReference(
            f"state {trace.allowed_state_id} not allowed for {trace.object_id}"
        )
    if ripple.npc_memory.npc_id not in registry.npc_ids:
        raise UngroundedReference(f"unknown npc: {ripple.npc_memory.npc_id}")
    if ripple.community_ripple.actor_npc_id not in registry.npc_ids:
        raise UngroundedReference(f"unknown npc: {ripple.community_ripple.actor_npc_id}")
    if ripple.community_ripple.action_id not in registry.action_ids:
        raise UngroundedReference(f"unknown action: {ripple.community_ripple.action_id}")
    if ripple.gentle_follow_up.event_id not in registry.follow_up_ids:
        raise UngroundedReference(f"unknown follow-up: {ripple.gentle_follow_up.event_id}")

    grounded = {
        trace.grounded_event_id,
        ripple.npc_memory.grounded_event_id,
        ripple.community_ripple.grounded_event_id,
        ripple.gentle_follow_up.source_event_id,
    }
    if grounded != {source_event.event_id}:
        raise UngroundedReference(
            f"ripple grounded in {grounded}, expected {source_event.event_id}"
        )
    if not ripple.gentle_follow_up.optional:
        raise RuleViolation("follow-up events must be optional")


def apply_world_ripple(
    world: WorldState,
    ripple: WorldRipplePlan,
    source_event: PlayerEvent,
    registry: AllowedContentRegistry,
) -> WorldState:
    """Validate grounding, apply each source event at most once, and return a
    new world state. The input world is never mutated (spec section 15)."""
    if source_event.event_id in world.applied_event_ids:
        return world.model_copy(deep=True)

    _check_grounding(ripple, source_event, registry)

    new = world.model_copy(deep=True)
    new.day += 1
    obj = new.objects[ripple.visible_trace.object_id]
    obj.state_id = ripple.visible_trace.allowed_state_id
    new.npc_memories.append(ripple.npc_memory.model_copy(deep=True))
    new.follow_up_events.append(ripple.gentle_follow_up.model_copy(deep=True))
    new.applied_event_ids.add(source_event.event_id)
    return new
