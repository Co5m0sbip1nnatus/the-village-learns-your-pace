"""Deterministic world-state reducer.

The LLM (or a fixture) proposes a WorldRipplePlan; this module is the only code
that applies it to canonical world state. Grounding is re-checked here even
though the validation gate runs earlier, so the reducer stays safe on its own.
"""

from core.schemas import AllowedContentRegistry, PlayerEvent, WorldRipplePlan, WorldState
from core.validators import validate_ripple_grounding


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

    validate_ripple_grounding(ripple, source_event, registry)

    new = world.model_copy(deep=True)
    new.day += 1
    obj = new.objects[ripple.visible_trace.object_id]
    obj.state_id = ripple.visible_trace.allowed_state_id
    new.npc_memories.append(ripple.npc_memory.model_copy(deep=True))
    new.follow_up_events.append(ripple.gentle_follow_up.model_copy(deep=True))
    new.applied_event_ids.add(source_event.event_id)
    return new
