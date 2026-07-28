from datetime import datetime, timezone

from core.enums import PracticeModuleId, TargetSkill
from core.registry import load_quest_templates
from core.schemas import PlayerEvent
from core.storage import DEFAULT_CONTENT_DIR
from control_tower.module_selector import select_candidates


def _template():
    return load_quest_templates(DEFAULT_CONTENT_DIR)["community_garden_preparation"]


def _profiles(storage):
    return {p.profile_id: p for p in storage.load_demo_profiles()}


def _gameplay_event(action_id: str) -> PlayerEvent:
    return PlayerEvent(
        event_id="evt_hint",
        profile_id="p",
        quest_id="community_garden_preparation",
        event_type="scene_action",
        action_id=action_id,
        occurred_at=datetime(2026, 7, 28, tzinfo=timezone.utc),
    )


def test_maya_selects_correction_scene(storage):
    maya = _profiles(storage)["maya_new_employee"]
    candidates = select_candidates(_template(), maya)
    assert candidates[0].scene_problem_id == "incorrect_supply_order"
    assert candidates[0].target_skill is TargetSkill.CORRECTING_MISTAKES
    assert candidates[0].score > candidates[1].score


def test_daniel_selects_preference_scene(storage):
    daniel = _profiles(storage)["daniel_grad_student"]
    candidates = select_candidates(_template(), daniel)
    assert candidates[0].scene_problem_id == "decoration_choice"
    assert candidates[0].target_skill is TargetSkill.EXPRESSING_PREFERENCE


def test_explicit_goal_outranks_single_gameplay_event(storage):
    """A lone gameplay hint toward the other scene must not flip the choice."""
    maya = _profiles(storage)["maya_new_employee"]
    hint = _gameplay_event("select_decoration")
    candidates = select_candidates(_template(), maya, recent_events=[hint])
    assert candidates[0].scene_problem_id == "incorrect_supply_order"
    other = candidates[1]
    assert other.breakdown.get("single_gameplay_hint") == 1


def test_ineligible_module_yields_no_candidates(storage):
    maya = _profiles(storage)["maya_new_employee"]
    template = _template().model_copy(deep=True)
    template.allowed_module_ids = [PracticeModuleId.ATTENTION_SHIFT]
    assert select_candidates(template, maya) == []


def test_score_breakdown_is_reported(storage):
    maya = _profiles(storage)["maya_new_employee"]
    top = select_candidates(_template(), maya)[0]
    assert top.breakdown["supports_target_skill"] == 5
    assert top.breakdown["matches_explicit_goal"] == 5
    assert top.breakdown["uses_preferred_support"] == 2
