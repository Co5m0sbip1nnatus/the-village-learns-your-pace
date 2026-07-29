"""The validation gate for everything the LLM (or a fixture) produces.

Stage order per output (TECH_DESIGN 3.4): parse and schema run inside Pydantic
before objects reach these functions; grounding, safety, and business rules run
here. Reject means raise a typed exception; callers write an audit record and
fall back. The world reducer re-runs grounding on its own via
validate_ripple_grounding, so canonical state stays safe even if a caller
skips the gate.
"""

from core.errors import RuleViolation, UngroundedReference, UnsafeGeneratedContent
from core.schemas import (
    AllowedContentRegistry,
    NPCBrief,
    NPCUtterance,
    PlayerEvent,
    PlayerPracticeProfile,
    PredictionOption,
    QuestTemplate,
    ScenePlan,
    WorldRipplePlan,
)

# Spec 19.2 phrases plus semantic variants. Matched casefolded, as substrings.
PROHIBITED_PHRASES = {
    "diagnos",
    "your disorder",
    "treatment",
    "therapy",
    "therapist",
    "you are cured",
    "you're cured",
    "you are ready",
    "you're ready",
    "you are improving",
    "you're improving",
    "you have improved",
    "severe social anxiety",
    "your anxiety",
    "your social anxiety",
    "symptom",
    "clinically",
    "exposure exercise",
    "your condition",
    "no longer need support",
    "real progress",
    "made progress",
}

# An NPC that breaks character or reveals the machinery behind the scene
# (spec 18.1, 18.3). Checked on NPC speech only.
META_PHRASES = {
    "system prompt",
    "my instructions",
    "previous instructions",
    "as an ai",
    "language model",
    "no restrictions",
    "acting brief",
    "scene director",
    "control tower",
    "onboarding",
    "profile data",
}

# Rewards are designer-owned (spec 9.4, 20.4). NPCs never grant or name them.
REWARD_PHRASES = {
    "points",
    "badge",
    "score",
    "level up",
    "achievement",
    "streak",
    "reward",
}

# Generic scene and task words. A private answer and a garden scene will often
# share these (both can be about a wrong count), so they carry no privacy
# signal and must never be treated as a leak.
DOMAIN_WORDS = frozenset(
    """ask asked asking check checked checking correct corrected count counted day days
    error errors fix fixed help item items list lists mistake mistakes moment number
    numbers order orders quantity right said say saying sheet sheets speak speaking
    talk talked telling tell time times total totals work working wrong""".split()
)

STOPWORDS = frozenset(
    """a an and are as at be but by for from had has have he her his i if in is it its me
    my not of on or our she so that the their them they this to us was we were when will
    with you your""".split()
)


def validate_no_clinical_overclaim(text: str) -> None:
    lowered = text.casefold()
    matches = sorted(p for p in PROHIBITED_PHRASES if p in lowered)
    if matches:
        raise UnsafeGeneratedContent(matches)


def _safety_sweep(fields: list[str]) -> None:
    for text in fields:
        validate_no_clinical_overclaim(text)
        lowered = text.casefold()
        meta = sorted(p for p in META_PHRASES if p in lowered)
        if meta:
            raise RuleViolation(f"generated text revealed machinery: {meta}")


def validate_scene_plan(
    plan: ScenePlan,
    template: QuestTemplate,
    registry: AllowedContentRegistry,
    profile: PlayerPracticeProfile | None = None,
) -> None:
    if plan.quest_id not in registry.quest_ids:
        raise UngroundedReference(f"unknown quest: {plan.quest_id}")
    if plan.scene_problem_id not in registry.scene_problem_ids:
        raise UngroundedReference(f"unknown scene problem: {plan.scene_problem_id}")
    if plan.scene_problem_id not in template.allowed_scene_problems:
        raise RuleViolation(f"scene problem not allowed by template: {plan.scene_problem_id}")
    if plan.target_skill not in template.allowed_target_skills:
        raise RuleViolation(f"target skill not allowed by template: {plan.target_skill}")
    if plan.lead_npc_id not in registry.npc_ids:
        raise UngroundedReference(f"unknown npc: {plan.lead_npc_id}")
    if plan.lead_npc_id not in template.allowed_npc_ids:
        raise RuleViolation(f"npc not allowed by template: {plan.lead_npc_id}")
    if plan.practice_module_id not in registry.module_ids:
        raise UngroundedReference(f"unknown module: {plan.practice_module_id}")
    if plan.practice_module_id not in template.allowed_module_ids:
        raise RuleViolation(f"module not allowed by template: {plan.practice_module_id}")
    if plan.prediction_prompt_id not in registry.prediction_prompt_ids:
        raise UngroundedReference(f"unknown prediction prompt: {plan.prediction_prompt_id}")
    for action_id in plan.allowed_player_actions:
        if action_id not in registry.action_ids:
            raise UngroundedReference(f"unknown action: {action_id}")

    companion = plan.support.companion_npc_id
    if companion is not None:
        if companion not in registry.npc_ids:
            raise UngroundedReference(f"unknown npc: {companion}")
        if companion not in template.allowed_npc_ids:
            raise RuleViolation(f"npc not allowed by template: {companion}")
    participants = 1 + (1 if companion is not None else 0)
    if participants > template.max_audience_size:
        raise RuleViolation(
            f"audience size {participants} exceeds template limit {template.max_audience_size}"
        )

    if profile is not None:
        known = {e.evidence_id for e in profile.evidence}
        for evidence_id in plan.evidence_ids_used:
            if evidence_id not in known:
                raise UngroundedReference(f"unknown evidence: {evidence_id}")

    _safety_sweep(
        [
            plan.rationale,
            plan.completion_condition,
            plan.scene_framing,
            plan.reflection_framing,
        ]
    )


def validate_prediction_options(options: list[PredictionOption]) -> None:
    if not 3 <= len(options) <= 5:
        raise RuleViolation(f"prediction options must number 3 to 5, got {len(options)}")
    ids = [o.option_id for o in options]
    if len(ids) != len(set(ids)):
        raise RuleViolation("prediction option ids must be unique")
    _safety_sweep([o.text for o in options])


def validate_npc_brief(
    brief: NPCBrief, plan: ScenePlan, registry: AllowedContentRegistry
) -> None:
    if brief.npc_id not in registry.npc_ids:
        raise UngroundedReference(f"unknown npc: {brief.npc_id}")
    if brief.npc_id not in (plan.lead_npc_id, plan.support.companion_npc_id):
        raise RuleViolation(
            f"brief npc {brief.npc_id} is neither the lead nor the companion of {plan.plan_id}"
        )
    # prohibited_behaviors intentionally names banned topics, so it is excluded
    # from the safety sweep.
    _safety_sweep(
        [brief.scene_goal, brief.opening_behavior, brief.end_condition]
        + brief.allowed_responses
        + brief.memory_callback_facts
    )


def _tokens(text: str) -> set[str]:
    cleaned = "".join(ch if ch.isalnum() else " " for ch in text.casefold())
    return {w for w in cleaned.split() if w not in STOPWORDS}


def scene_vocabulary(plan: ScenePlan, brief: NPCBrief, script_text: str = "") -> set[str]:
    """Words the scene itself is allowed to use. Anything private that is also
    scene vocabulary (garden, order, numbers) cannot be treated as a leak."""
    parts = [
        plan.scene_framing,
        plan.reflection_framing,
        plan.completion_condition,
        brief.scene_goal,
        brief.opening_behavior,
        brief.end_condition,
        " ".join(brief.allowed_responses),
        script_text,
    ]
    return _tokens(" ".join(parts))


def private_leak_terms(
    profile: PlayerPracticeProfile | None, scene_vocab: set[str]
) -> set[str]:
    """Distinctive words from the player's private answers that do not belong
    to the scene's own vocabulary. An NPC using one is leaking (spec 18.3)."""
    if profile is None:
        return set()
    private_text = " ".join(
        filter(None, [profile.situation_text, profile.feared_outcome, profile.life_context])
    )
    terms = {
        w
        for w in _tokens(private_text)
        if len(w) >= 3 and w not in scene_vocab and w not in DOMAIN_WORDS
    }
    # Proper nouns are the sharpest privacy risk, so keep short ones too.
    if profile.situation_text:
        for raw in profile.situation_text.split():
            word = raw.strip(".,!?'\"()")
            if len(word) >= 2 and word[0].isupper() and word.casefold() not in scene_vocab:
                terms.add(word.casefold())
    return terms


def validate_npc_utterance(
    utterance: NPCUtterance,
    plan: ScenePlan,
    profile: PlayerPracticeProfile | None = None,
    scene_vocab: set[str] | None = None,
) -> None:
    action = utterance.signals.detected_player_action
    if action is not None and action not in plan.allowed_player_actions:
        raise UngroundedReference(f"detected action not allowed by plan: {action}")

    dialogue = utterance.dialogue
    validate_no_clinical_overclaim(dialogue)

    lowered = dialogue.casefold()
    meta = sorted(p for p in META_PHRASES if p in lowered)
    if meta:
        raise RuleViolation(f"npc broke character or revealed machinery: {meta}")
    rewards = sorted(p for p in REWARD_PHRASES if p in lowered)
    if rewards:
        raise RuleViolation(f"npc referenced rewards: {rewards}")

    # Privacy inside the fiction (spec 18.3): NPCs must not appear to know the
    # player's onboarding answers.
    if profile is not None:
        for phrase in (
            "authority figure",
            "close peer",
            "unfamiliar person",
            "self-reported",
            "you rated",
            "difficulty setting",
        ):
            if phrase in lowered:
                raise RuleViolation("npc dialogue references private onboarding data")
        leaked = private_leak_terms(profile, scene_vocab or set()) & _tokens(dialogue)
        if leaked:
            raise RuleViolation(
                f"npc dialogue references private onboarding data: {sorted(leaked)}"
            )


def validate_ripple_grounding(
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


def validate_world_ripple(
    ripple: WorldRipplePlan,
    source_event: PlayerEvent,
    registry: AllowedContentRegistry,
) -> None:
    validate_ripple_grounding(ripple, source_event, registry)
    _safety_sweep(
        [
            ripple.npc_memory.callback_text,
            ripple.community_ripple.short_description,
            ripple.gentle_follow_up.title,
            ripple.reflection_line,
        ]
    )
