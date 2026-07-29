"""Deterministic orchestration for one quest run (milestone M1).

This module wires the pipeline end to end without any LLM: profile in, plan
from authored fixtures, scripted scene, event collection, ripple, reducer.
In M3 the fixture steps gain live counterparts behind the same functions.
"""

import json
import uuid
from datetime import datetime, timezone

from core.enums import Confidence, EvidenceSource, PracticeModuleId
from core.registry import (
    load_fallback_plan,
    load_npc_profiles,
    load_prediction_prompt,
    load_quest_templates,
    load_registry,
    load_scripted_scene,
)
from core.schemas import (
    AuditRecord,
    DialogueTurn,
    LiveSceneState,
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
    scene_vocabulary,
    validate_npc_brief,
    validate_npc_utterance,
    validate_prediction_options,
    validate_scene_plan,
    validate_world_ripple,
)
from control_tower.llm.base import (
    HistoryDigest,
    LLMSettings,
    NPCTurnInput,
    RippleCompositionInput,
    SceneCompositionInput,
    make_client,
)
from core.world_reducer import apply_world_ripple
from control_tower import scene_monitor
from control_tower.module_selector import SCENE_PROBLEM_SKILL, select_candidates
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
    storage: Storage,
    profile: PlayerPracticeProfile,
    llm="auto",
    quest_id: str = QUEST_ID,
    forced_scene_problem: str | None = None,
) -> tuple[PlayerState, list[SelectionCandidate]]:
    """Select and plan the scene for a profile, persist, and return state."""
    template = load_quest_templates(storage.content_dir)[quest_id]
    state = storage.load_player_state()
    if forced_scene_problem is not None:
        candidates = [
            SelectionCandidate(
                scene_problem_id=forced_scene_problem,
                target_skill=SCENE_PROBLEM_SKILL[forced_scene_problem],
                module_id=PracticeModuleId.PREDICTION_OUTCOME,
                score=1,
                breakdown={"accepted_follow_up": 1},
            )
        ]
    else:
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

    # Long-term memory read path (TECH_DESIGN 3.2, 3.8): on later days the NPC
    # already holds grounded facts, so seed the brief with them.
    world = storage.load_world_state()
    known_facts = [m.fact_id for m in world.npc_memories if m.npc_id == brief.npc_id]
    if known_facts:
        brief.memory_callback_facts = sorted(set(brief.memory_callback_facts) | set(known_facts))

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
            history=build_history_digest(state, world),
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
    state.live_scene = None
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


def _record_scene_event(state: PlayerState, plan: ScenePlan, action_id: str) -> PlayerEvent:
    """Shared event collector for scripted and live scenes."""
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
    return event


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

    event = _record_scene_event(state, plan, action_id)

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


FOLLOW_UP_QUEST_ID = "garden_gathering_follow_up"
FOLLOW_UP_SCENE = {
    "help_label_supply_shelves": "label_supply_shelves",
    "choose_welcome_sign_text": "welcome_sign_text",
}


def start_follow_up(storage: Storage, state: PlayerState):
    """Accept the gentle follow-up: a second scene run on day 2 (TECH_DESIGN 3.9)."""
    assert state.profile is not None
    world = storage.load_world_state()
    follow_up = world.follow_up_events[-1]
    state.session.follow_up_accepted = True
    storage.save_player_state(state)
    _audit(storage, "selection", "ok", f"follow-up accepted: {follow_up.event_id}")
    return start_run(
        storage,
        state.profile,
        quest_id=FOLLOW_UP_QUEST_ID,
        forced_scene_problem=FOLLOW_UP_SCENE[follow_up.event_id],
    )


def start_live_scene(storage: Storage, state: PlayerState) -> PlayerState:
    """Open a live-mode transcript seeded with the authored opening lines."""
    assert state.active_plan is not None
    plan = state.active_plan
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
    state.transcripts.append(
        SceneTranscript(
            transcript_id=f"tr_{uuid.uuid4().hex[:8]}",
            plan_id=plan.plan_id,
            profile_id=plan.profile_id,
            turns=turns,
            mode="live",
        )
    )
    state.live_scene = LiveSceneState(plan_id=plan.plan_id)
    storage.save_player_state(state)
    return state


def _append_turn(state, speaker, text, input_kind=None, signals=None, validation="n/a"):
    state.transcripts[-1].turns.append(
        DialogueTurn(
            turn_id=f"turn_{uuid.uuid4().hex[:8]}",
            speaker=speaker,
            text=text,
            input_kind=input_kind,
            signals=signals,
            validation=validation,
            recorded_at=_now(),
        )
    )


def finalize_live_scene(storage: Storage, state: PlayerState, action_id: str, ended_by=None):
    assert state.active_plan is not None
    plan = state.active_plan
    if action_id not in plan.allowed_player_actions:
        raise ValueError(f"action {action_id} not allowed by plan {plan.plan_id}")
    state.transcripts[-1].ended_by = ended_by or (
        "postpone" if action_id == "postpone" else "completion"
    )
    event = _record_scene_event(state, plan, action_id)
    state.session.current_screen = "reflection"
    storage.save_player_state(state)
    _audit(storage, "npc_turn", "ok", f"live scene completed with {action_id}", plan.plan_id)
    return state, event


def live_choice(storage: Storage, state: PlayerState, choice: dict):
    """A suggested choice taken inside a live scene."""
    npc_id = state.transcripts[-1].turns[0].speaker
    _append_turn(state, "player", choice["text"], input_kind="choice")
    _append_turn(state, npc_id, choice["npc_reply"])
    return finalize_live_scene(storage, state, choice["action_id"])


def player_utterance(storage: Storage, state: PlayerState, text: str, llm="auto") -> PlayerState:
    """One live scene step: monitor checks, call B, per-turn gate, monitor again."""
    assert state.active_plan is not None and state.live_scene is not None
    plan, ls = state.active_plan, state.live_scene
    client = resolve_llm(storage) if llm == "auto" else llm
    if client is None or ls.forced_scripted or ls.crisis_paused:
        return state

    if scene_monitor.contains_crisis_language(text):
        ls.crisis_paused = True
        _audit(storage, "monitor", "rejected", "crisis language detected, scene paused", plan.plan_id)
        storage.save_player_state(state)
        return state

    text = text[:400]
    _append_turn(state, "player", text, input_kind="free_text")

    if ls.npc_turns + 1 >= scene_monitor.WRAP_UP_TURN and not any(
        d.trigger == "turn_budget" for d in ls.directives
    ):
        directive = scene_monitor.wrap_up_directive(ls.npc_turns)
        ls.directives.append(directive)
        _audit(storage, "monitor", "ok", f"directive issued: {directive.text}", plan.plan_id)

    script = load_scripted_scene(storage.content_dir, plan.scene_problem_id)
    npc = load_npc_profiles(storage.content_dir)[state.active_npc_brief.npc_id]
    ctx = NPCTurnInput(
        npc_id=npc["npc_id"],
        npc_display_name=npc["display_name"],
        npc_tone=npc["tone"],
        npc_default_behavior=npc["default_behavior"],
        npc_must_not=npc["must_not"],
        brief=state.active_npc_brief,
        allowed_player_actions=plan.allowed_player_actions,
        transcript_lines=[f"{t.speaker}: {t.text}" for t in state.transcripts[-1].turns[-12:]],
        player_text=text,
        directives=[d.text for d in ls.directives],
    )
    utterance = None
    try:
        utterance = client.npc_turn(ctx)
        validate_npc_utterance(
            utterance,
            plan,
            profile=state.profile,
            scene_vocab=scene_vocabulary(
                plan, state.active_npc_brief, json.dumps(script)
            ),
        )
        ls.failure_streak = 0
        _append_turn(state, npc["npc_id"], utterance.dialogue, signals=utterance.signals, validation="ok")
        _audit(storage, "npc_turn", "ok", "live turn passed the gate", plan.plan_id)
    except Exception as exc:
        utterance = None
        ls.failure_streak += 1
        _append_turn(state, npc["npc_id"], script["live_fallback_line"], validation="substituted")
        _audit(storage, "npc_turn", "substituted", f"live turn rejected: {exc}", plan.plan_id)
        if ls.failure_streak >= scene_monitor.FAILURE_LIMIT:
            ls.forced_scripted = True
            _audit(storage, "monitor", "fallback_used", "two failures, scene dropped to scripted mode", plan.plan_id)

    ls.npc_turns += 1

    if utterance is not None:
        signals = utterance.signals
        if signals.needs_support_offer and plan.support.prepared_example:
            ls.show_support_hint = True
        if signals.detected_player_action:
            storage.save_player_state(state)
            return finalize_live_scene(storage, state, signals.detected_player_action)[0]
        if signals.should_wrap_up and not any(d.trigger == "wrap_up_signal" for d in ls.directives):
            directive = scene_monitor.wrap_up_requested_directive(ls.npc_turns)
            ls.directives.append(directive)
            _audit(storage, "monitor", "ok", f"directive issued: {directive.text}", plan.plan_id)

    if ls.npc_turns >= scene_monitor.TURN_CAP and state.session.current_screen == "quest":
        _audit(storage, "monitor", "ok", "turn cap reached, ending scene", plan.plan_id)
        storage.save_player_state(state)
        return finalize_live_scene(storage, state, "postpone", ended_by="turn_cap")[0]

    storage.save_player_state(state)
    return state
