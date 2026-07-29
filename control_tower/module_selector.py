"""Deterministic eligibility filtering and scoring (spec sections 13.1 and 13.2).

For the fixture profiles, scoring alone selects the intended scene. The scored
candidates and their breakdowns are kept for the developer view.
"""

from core.enums import EvidenceSource, PracticeModuleId, TargetSkill
from core.schemas import (
    PlayerEvent,
    PlayerPracticeProfile,
    QuestTemplate,
    SelectionCandidate,
)

SCENE_PROBLEM_SKILL: dict[str, TargetSkill] = {
    "incorrect_supply_order": TargetSkill.CORRECTING_MISTAKES,
    "decoration_choice": TargetSkill.EXPRESSING_PREFERENCE,
    "label_supply_shelves": TargetSkill.ASKING_FOR_HELP,
    "welcome_sign_text": TargetSkill.EXPRESSING_PREFERENCE,
}

# Which support preferences each authored scene configuration honors.
SCENE_PROBLEM_SUPPORTS: dict[str, set[str]] = {
    "incorrect_supply_order": {"prepared_example", "extra_time"},
    "decoration_choice": {"familiar_companion", "npc_initiates"},
    "label_supply_shelves": set(),
    "welcome_sign_text": set(),
}

# Player actions that hint at a scene problem, used as a weak gameplay signal.
ACTION_SCENE_HINT: dict[str, str] = {
    "mention_quantity_error": "incorrect_supply_order",
    "use_prepared_sentence": "incorrect_supply_order",
    "select_decoration": "decoration_choice",
    "explain_choice": "decoration_choice",
}


def select_candidates(
    template: QuestTemplate,
    profile: PlayerPracticeProfile,
    recent_events: list[PlayerEvent] | None = None,
) -> list[SelectionCandidate]:
    """Return eligible candidates sorted by score, best first."""
    if PracticeModuleId.PREDICTION_OUTCOME not in template.allowed_module_ids:
        return []

    recent_events = recent_events or []
    explicit_skills = {
        e.value
        for e in profile.evidence
        if e.dimension == "primary_goal" and e.source == EvidenceSource.EXPLICIT_GOAL
    }
    preferred_supports = {
        name
        for name, wanted in profile.support_preferences.model_dump().items()
        if wanted
    }
    gameplay_hints = [
        ACTION_SCENE_HINT[e.action_id]
        for e in recent_events
        if e.action_id in ACTION_SCENE_HINT
    ]

    candidates = []
    for problem_id in template.allowed_scene_problems:
        skill = SCENE_PROBLEM_SKILL[problem_id]
        if skill not in template.allowed_target_skills:
            continue

        breakdown: dict[str, int] = {}
        if skill == profile.target_skill:
            breakdown["supports_target_skill"] = 5
        if skill.value in explicit_skills:
            breakdown["matches_explicit_goal"] = 5
        if preferred_supports & SCENE_PROBLEM_SUPPORTS[problem_id]:
            breakdown["uses_preferred_support"] = 2
        # A single gameplay event is the weakest signal (spec 4.4): worth one
        # point, so it can never outrank an explicit goal.
        hint_count = min(gameplay_hints.count(problem_id), 1)
        if hint_count:
            breakdown["single_gameplay_hint"] = 1

        candidates.append(
            SelectionCandidate(
                scene_problem_id=problem_id,
                target_skill=skill,
                module_id=PracticeModuleId.PREDICTION_OUTCOME,
                score=sum(breakdown.values()),
                breakdown=breakdown,
            )
        )

    return sorted(candidates, key=lambda c: c.score, reverse=True)
