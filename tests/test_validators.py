"""Validation gate tests (spec 22.1, TECH_DESIGN 3.4)."""

import json
from datetime import datetime, timezone

import pytest

from core.enums import PracticeModuleId
from core.errors import RuleViolation, UngroundedReference, UnsafeGeneratedContent
from core.registry import load_quest_templates, load_registry
from core.schemas import NPCBrief, NPCUtterance, PlayerEvent, SceneSignals, ScenePlan, WorldRipplePlan
from core.storage import DEFAULT_CONTENT_DIR
from core.validators import (
    validate_no_clinical_overclaim,
    validate_npc_brief,
    validate_npc_utterance,
    validate_scene_plan,
    validate_world_ripple,
)

NOW = datetime(2026, 7, 28, 12, 0, 0, tzinfo=timezone.utc)


@pytest.fixture
def registry():
    return load_registry(DEFAULT_CONTENT_DIR)


@pytest.fixture
def template():
    return load_quest_templates(DEFAULT_CONTENT_DIR)["community_garden_preparation"]


def _fixture(scene_problem_id: str) -> dict:
    plans = json.loads(
        (DEFAULT_CONTENT_DIR / "fallback_plans.json").read_text(encoding="utf-8")
    )["plans"]
    return plans[scene_problem_id]


def _plan(scene_problem_id: str = "incorrect_supply_order") -> ScenePlan:
    return ScenePlan.model_validate(_fixture(scene_problem_id)["scene"])


def _brief(scene_problem_id: str = "incorrect_supply_order") -> NPCBrief:
    return NPCBrief.model_validate(_fixture(scene_problem_id)["npc_brief"])


def _ripple(scene_problem_id: str = "incorrect_supply_order") -> WorldRipplePlan:
    ripple = WorldRipplePlan.model_validate(_fixture(scene_problem_id)["ripple"])
    ripple.visible_trace.grounded_event_id = "evt_001"
    ripple.npc_memory.grounded_event_id = "evt_001"
    ripple.community_ripple.grounded_event_id = "evt_001"
    ripple.gentle_follow_up.source_event_id = "evt_001"
    return ripple


def _event() -> PlayerEvent:
    return PlayerEvent(
        event_id="evt_001",
        profile_id="maya_new_employee",
        quest_id="community_garden_preparation",
        event_type="scene_action",
        action_id="mention_quantity_error",
        occurred_at=NOW,
    )


# -- safety phrases ---------------------------------------------------------

def test_clean_text_passes():
    validate_no_clinical_overclaim("Theo checked the list and corrected the quantity.")


@pytest.mark.parametrize(
    "text",
    [
        "Your diagnosis is social anxiety.",
        "This proves you are improving.",
        "You're ready for the real thing now.",
        "The best treatment for you is exposure.",
        "Your anxiety made you hesitate.",
    ],
)
def test_clinical_overclaims_are_rejected(text):
    with pytest.raises(UnsafeGeneratedContent):
        validate_no_clinical_overclaim(text)


# -- scene plan -------------------------------------------------------------

def test_both_fixture_plans_pass(registry, template):
    validate_scene_plan(_plan("incorrect_supply_order"), template, registry)
    validate_scene_plan(_plan("decoration_choice"), template, registry)


def test_unknown_lead_npc_rejected(registry, template):
    plan = _plan()
    plan.lead_npc_id = "zoe"
    with pytest.raises(UngroundedReference):
        validate_scene_plan(plan, template, registry)


def test_module_not_allowed_by_template_rejected(registry, template):
    narrowed = template.model_copy(deep=True)
    narrowed.allowed_module_ids = [PracticeModuleId.ATTENTION_SHIFT]
    with pytest.raises(RuleViolation):
        validate_scene_plan(_plan(), narrowed, registry)


def test_unknown_action_rejected(registry, template):
    plan = _plan()
    plan.allowed_player_actions = plan.allowed_player_actions + ["summon_dragon"]
    with pytest.raises(UngroundedReference):
        validate_scene_plan(plan, template, registry)


def test_clinical_rationale_rejected(registry, template):
    plan = _plan()
    plan.rationale = "This scene is good treatment for the player."
    with pytest.raises(UnsafeGeneratedContent):
        validate_scene_plan(plan, template, registry)


def test_unknown_evidence_rejected(registry, template, storage):
    profile = storage.load_demo_profiles()[0]
    plan = _plan()
    plan.evidence_ids_used = ["ghost_evidence"]
    with pytest.raises(UngroundedReference):
        validate_scene_plan(plan, template, registry, profile)


def test_audience_size_limit(registry, template):
    narrowed = template.model_copy(deep=True)
    narrowed.max_audience_size = 1
    plan = _plan("decoration_choice")  # has a companion, so 2 participants
    with pytest.raises(RuleViolation):
        validate_scene_plan(plan, narrowed, registry)


# -- npc brief --------------------------------------------------------------

def test_both_fixture_briefs_pass(registry):
    validate_npc_brief(_brief("incorrect_supply_order"), _plan("incorrect_supply_order"), registry)
    validate_npc_brief(_brief("decoration_choice"), _plan("decoration_choice"), registry)


def test_brief_npc_must_match_plan(registry):
    brief = _brief()
    brief.npc_id = "mina"
    with pytest.raises(RuleViolation):
        validate_npc_brief(brief, _plan(), registry)


def test_prohibited_behaviors_field_is_exempt_from_safety(registry):
    """The must-not list names banned topics on purpose; it must not trip the gate."""
    brief = _brief()
    assert any("therapist" in b for b in brief.prohibited_behaviors)
    validate_npc_brief(brief, _plan(), registry)


def test_clinical_brief_text_rejected(registry):
    brief = _brief()
    brief.opening_behavior = "greets the player and mentions their therapy progress"
    with pytest.raises(UnsafeGeneratedContent):
        validate_npc_brief(brief, _plan(), registry)


# -- npc utterance ----------------------------------------------------------

def test_utterance_with_allowed_action_passes():
    utterance = NPCUtterance(
        dialogue="Let me check the sheet. You are right, it says twenty.",
        signals=SceneSignals(detected_player_action="mention_quantity_error"),
    )
    validate_npc_utterance(utterance, _plan())


def test_utterance_without_action_passes():
    validate_npc_utterance(
        NPCUtterance(dialogue="Morning. Nice day for garden work.", signals=SceneSignals()),
        _plan(),
    )


def test_utterance_with_unknown_action_rejected():
    utterance = NPCUtterance(
        dialogue="Fine words.",
        signals=SceneSignals(detected_player_action="summon_dragon"),
    )
    with pytest.raises(UngroundedReference):
        validate_npc_utterance(utterance, _plan())


def test_clinical_utterance_rejected():
    utterance = NPCUtterance(
        dialogue="See? You are ready to handle bigger things.",
        signals=SceneSignals(),
    )
    with pytest.raises(UnsafeGeneratedContent):
        validate_npc_utterance(utterance, _plan())


# -- world ripple -----------------------------------------------------------

def test_fixture_ripple_passes(registry):
    validate_world_ripple(_ripple(), _event(), registry)


def test_clinical_callback_rejected(registry):
    ripple = _ripple()
    ripple.npc_memory.callback_text = "Checking that order was real progress in your therapy."
    with pytest.raises(UnsafeGeneratedContent):
        validate_world_ripple(ripple, _event(), registry)


def test_mandatory_follow_up_rejected(registry):
    ripple = _ripple()
    ripple.gentle_follow_up.optional = False
    with pytest.raises(RuleViolation):
        validate_world_ripple(ripple, _event(), registry)
