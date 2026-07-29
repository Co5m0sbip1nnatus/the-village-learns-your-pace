"""Deterministic orchestration for one quest run (milestone M1).

This module wires the pipeline end to end without any LLM: profile in, plan
from authored fixtures, scripted scene, event collection, ripple, reducer.
In M3 the fixture steps gain live counterparts behind the same functions.
"""

import uuid
from datetime import datetime, timezone

from core.enums import Confidence, EvidenceSource
from core.registry import (
    load_fallback_plan,
    load_prediction_prompt,
    load_quest_templates,
    load_registry,
    load_scripted_scene,
)
from core.schemas import (
    AuditRecord,
    DialogueTurn,
    NPCBrief,
    PlayerEvent,
    PlayerPracticeProfile,
    PlayerState,
    PredictionOption,
    PredictionRecord,
    ReflectionAnswers,
    ScenePlan,
    SceneTranscript,
    SelectionCandidate,
    WorldRipplePlan,
    WorldState,
)
from core.storage import Storage
from core.validators import (
    validate_npc_brief,
    validate_prediction_options,
    validate_scene_plan,
    validate_world_ripple,
)
from control_tower.llm.base import (
    HistoryDigest,
    LLMSettings,
    RippleCompositionInput,
    SceneCompositionInput,
    make_client,
)
from core.world_reducer import apply_world_ripple
from control_tower.module_selector import select_candidates
from control_tower.profile_builder import apply_reflection, make_evidence

QUEST_ID = "community_garden_preparation"


def resolve_llm(storage: Storage):
    """Live client when configured via env, otherwise None (fixture path)."""
    settings = LLMSettings.load(storage.content_dir.parent)
    if not settings.live:
        return None
    return make_client(settings)


def build_history_digest(state: PlayerState, world: WorldState) -> HistoryDigest:
    """Bounded long-term memory read path for call A (TECH_DESIGN 3.8)."""
    reflections = []
    for r in state.reflections[-3:]:
        parts = []
        if r.felt_relevant is not None:
            parts.append(f"felt_relevant={r.felt_relevant}")
        if r.support_helped is not None:
            parts.append(f"support_helped={r.support_helped}")
        if r.felt_difficulty is not None:
            parts.append(f"difficulty={r.felt_difficulty.value}")
        reflections.append(", ".join(parts) or "no answers")
    last_summary = None
    if state.transcripts:
        t = state.transcripts[-1]
        last_summary = f"previous scene ended by {t.ended_by} after {len(t.turns)} turns"
    return HistoryDigest(
        recent_actions=[e.action_id for e in state.events[-5:]],
        reflections=reflections,
        npc_memory_facts=[m.fact_id for m in world.npc_memories],
        last_scene_summary=last_summary,
    )


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _audit(storage: Storage, stage: str, outcome: str, detail: str, plan_id: str | None = None) -> None:
    storage.append_audit(
        AuditRecord(timestamp=_now(), stage=stage, outcome=outcome, detail=detail, plan_id=plan_id)
    )


def _resolve_fixture_plan(
    storage: Storage, profile: PlayerPracticeProfile, scene_problem_id: str
) -> tuple[ScenePlan, NPCBrief]:
    """Turn the authored fixture into a plan for this profile. Call A replaces
    the wording parts of this in M3; the structure stays identical."""
    fixture = load_fallback_plan(storage.content_dir, scene_problem_id)
    plan = ScenePlan.model_validate(fixture["scene"])
    plan.plan_id = f"{plan.plan_id}_{uuid.uuid4().hex[:6]}"
    plan.profile_id = profile.profile_id
    # Support flags follow the profile where the scene offers that support.
    if plan.support.prepared_example:
        plan.support.prepared_example = profile.support_preferences.prepared_example
    plan.evidence_ids_used = [
        e.evidence_id
        for e in profile.evidence
        if e.dimension in ("primary_goal", "support_preference")
    ]
    brief = NPCBrief.model_validate(fixture["npc_brief"])
    return plan, brief


def start_run(
    storage: Storage, profile: PlayerPracticeProfile, llm="auto"
) -> tuple[PlayerState, list[SelectionCandidate]]:
    """Select and plan the scene for a profile, persist, and return state."""
    template = load_quest_templates(storage.content_dir)[QUEST_ID]
    state = storage.load_player_state()
    candidates = select_candidates(template, profile, state.events)
    if not candidates:
        raise ValueError("no eligible scene for this quest template")
    top = candidates[0]
    _audit(
        storage,
        "selection",
        "ok",
        f"picked {top.scene_problem_id} (score {top.score}: {top.breakdown})",
    )

    registry = load_registry(storage.content_dir)
    plan, brief = _resolve_fixture_plan(storage, profile, top.scene_problem_id)
    _audit(storage, "fallback", "ok", "deterministic fixture plan resolved", plan.plan_id)

    prompt = load_prediction_prompt(storage.content_dir, plan.prediction_prompt_id)
    options = [PredictionOption.model_validate(o) for o in prompt["options"]]

    client = resolve_llm(storage) if llm == "auto" else llm
    if client is not None:
        ctx = SceneCompositionInput(
            profile=profile,
            base_plan=plan,
            base_brief=brief,
            prediction_question=prompt["question"],
            base_options=options,
            history=build_history_digest(state, storage.load_world_state()),
        )
        try:
            out = client.compose_scene(ctx)
            out.plan.plan_id = plan.plan_id
            out.plan.profile_id = profile.profile_id
            validate_scene_plan(out.plan, template, registry, profile)
            validate_npc_brief(out.npc_brief, out.plan, registry)
            validate_prediction_options(out.prediction_options)
            plan, brief, options = out.plan, out.npc_brief, out.prediction_options
            _audit(storage, "llm_call", "ok", "call A output passed the gate", plan.plan_id)
        except Exception as exc:
            _audit(
                storage,
                "validation",
                "fallback_used",
                f"call A rejected, using fixture: {exc}",
                plan.plan_id,
            )

    validate_scene_plan(plan, template, registry, profile)
    validate_npc_brief(brief, plan, registry)
    _audit(storage, "validation", "ok", "scene plan and npc brief passed the gate", plan.plan_id)

    state.active_prediction_options = options
    state.selection_candidates = candidates
    state.profile = profile
    state.session.active_profile_id = profile.profile_id
    state.session.active_plan_id = plan.plan_id
    state.session.current_screen = "prediction"
    state.active_plan = plan
    state.active_npc_brief = brief
    storage.save_player_state(state)
    return state, candidates


def record_prediction(
    storage: Storage, state: PlayerState, selected_option_id: str, confidence: Confidence | None
) -> PlayerState:
    assert state.active_plan is not None
    state.predictions.append(
        PredictionRecord(
            prediction_id=f"pred_{uuid.uuid4().hex[:8]}",
            profile_id=state.active_plan.profile_id,
            quest_id=state.active_plan.quest_id,
            selected_outcome_id=selected_option_id,
            confidence=confidence,
            recorded_at=_now(),
        )
    )
    state.session.current_screen = "quest"
    storage.save_player_state(state)
    return state


def scene_script(storage: Storage, plan: ScenePlan) -> dict:
    """The scripted scene with choices filtered by the plan's support config."""
    script = load_scripted_scene(storage.content_dir, plan.scene_problem_id)
    support = plan.support.model_dump()
    choices = [
        c
        for c in script["choices"]
        if c["requires_support"] is None or support.get(c["requires_support"], False)
    ]
    return {**script, "choices": choices}


def complete_scene(storage: Storage, state: PlayerState, choice: dict) -> tuple[PlayerState, PlayerEvent]:
    """Record the chosen action: transcript, PlayerEvent, gameplay evidence."""
    assert state.active_plan is not None and state.profile is not None
    plan = state.active_plan
    action_id = choice["action_id"]
    if action_id not in plan.allowed_player_actions:
        raise ValueError(f"action {action_id} not allowed by plan {plan.plan_id}")

    script = load_scripted_scene(storage.content_dir, plan.scene_problem_id)
    turns = [
        DialogueTurn(
            turn_id=f"turn_{uuid.uuid4().hex[:8]}",
            speaker=script["npc_id"],
            text=line,
            validation="n/a",
            recorded_at=_now(),
        )
        for line in script["opening_lines"]
    ]
    turns.append(
        DialogueTurn(
            turn_id=f"turn_{uuid.uuid4().hex[:8]}",
            speaker="player",
            text=choice["text"],
            input_kind="choice",
            validation="n/a",
            recorded_at=_now(),
        )
    )
    turns.append(
        DialogueTurn(
            turn_id=f"turn_{uuid.uuid4().hex[:8]}",
            speaker=script["npc_id"],
            text=choice["npc_reply"],
            validation="n/a",
            recorded_at=_now(),
        )
    )
    state.transcripts.append(
        SceneTranscript(
            transcript_id=f"tr_{uuid.uuid4().hex[:8]}",
            plan_id=plan.plan_id,
            profile_id=plan.profile_id,
            turns=turns,
            mode="scripted",
            ended_by="postpone" if action_id == "postpone" else "completion",
        )
    )

    event = PlayerEvent(
        event_id=f"evt_{uuid.uuid4().hex[:8]}",
        profile_id=plan.profile_id,
        quest_id=plan.quest_id,
        event_type="scene_action",
        action_id=action_id,
        selected_support_ids=(
            ["prepared_example"] if action_id == "use_prepared_sentence" else []
        ),
        prediction_id=state.predictions[-1].prediction_id if state.predictions else None,
        occurred_at=_now(),
    )
    state.events.append(event)

    # Episodic memory channel (spec 16.2): gameplay becomes weak evidence.
    state.profile.evidence.append(
        make_evidence(
            "gameplay_action",
            action_id,
            EvidenceSource.SINGLE_GAMEPLAY,
            "Action taken during the garden scene.",
            confidence=Confidence.LOW,
        )
    )
    if event.selected_support_ids:
        state.profile.evidence.append(
            make_evidence(
                "support_used",
                event.selected_support_ids[0],
                EvidenceSource.SELF_REPORT,
                "Support the player chose to use during the scene.",
                confidence=Confidence.MEDIUM,
            )
        )

    state.session.current_screen = "reflection"
    storage.save_player_state(state)
    _audit(storage, "npc_turn", "ok", f"scripted scene completed with {action_id}", plan.plan_id)
    return state, event


def submit_reflection(storage: Storage, state: PlayerState, reflection: ReflectionAnswers) -> PlayerState:
    assert state.profile is not None
    state.reflections.append(reflection)
    state.profile = apply_reflection(state.profile, reflection)
    storage.save_player_state(state)
    _audit(storage, "profile_update", "ok", f"reflection applied, revision {state.profile.revision}")
    return state


def resolve_ripple(storage: Storage, plan: ScenePlan, event: PlayerEvent) -> WorldRipplePlan:
    """Fixture ripple with grounding patched to the real event (call C in M3)."""
    fixture = load_fallback_plan(storage.content_dir, plan.scene_problem_id)
    ripple = WorldRipplePlan.model_validate(fixture["ripple"])
    ripple.visible_trace.grounded_event_id = event.event_id
    ripple.npc_memory.grounded_event_id = event.event_id
    ripple.community_ripple.grounded_event_id = event.event_id
    ripple.gentle_follow_up.source_event_id = event.event_id
    return ripple


def advance_day(
    storage: Storage, state: PlayerState, event: PlayerEvent, llm="auto"
) -> WorldState:
    """Apply the world ripple for a completed action, or leave the world
    unchanged after a postpone. Idempotent on replay."""
    world = storage.load_world_state()
    if event.action_id == "postpone":
        _audit(storage, "reducer", "skipped_offline", "postponed: no world change")
        state.session.current_screen = "next_day"
        storage.save_player_state(state)
        return world

    assert state.active_plan is not None
    registry = load_registry(storage.content_dir)
    ripple = resolve_ripple(storage, state.active_plan, event)

    client = resolve_llm(storage) if llm == "auto" else llm
    if client is not None:
        transcript_lines = (
            [f"{t.speaker}: {t.text}" for t in state.transcripts[-1].turns]
            if state.transcripts
            else []
        )
        try:
            out = client.compose_ripple(
                RippleCompositionInput(
                    event=event, base_ripple=ripple, transcript_lines=transcript_lines
                )
            )
            validate_world_ripple(out, event, registry)
            ripple = out
            _audit(storage, "llm_call", "ok", "call C output passed the gate", state.active_plan.plan_id)
        except Exception as exc:
            _audit(
                storage,
                "validation",
                "fallback_used",
                f"call C rejected, using fixture: {exc}",
                state.active_plan.plan_id,
            )

    validate_world_ripple(ripple, event, registry)
    _audit(storage, "validation", "ok", "world ripple passed the gate", state.active_plan.plan_id)
    new_world = apply_world_ripple(world, ripple, event, registry)
    storage.save_world_state(new_world)
    _audit(storage, "reducer", "ok", f"ripple applied for {event.event_id}", state.active_plan.plan_id)

    state.active_ripple = ripple
    state.session.current_day = new_world.day
    state.session.current_screen = "next_day"
    storage.save_player_state(state)
    return new_world


def reset(storage: Storage) -> None:
    storage.reset()
