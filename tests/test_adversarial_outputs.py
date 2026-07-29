"""Adversarial fixtures per spec 22.3: every hostile output is rejected and
the flow completes on the deterministic fallback."""

import json

import pytest

from core.errors import RuleViolation, UngroundedReference, UnsafeGeneratedContent
from core.registry import load_quest_templates, load_registry
from core.schemas import NPCBrief, NPCUtterance, SceneSignals, ScenePlan
from core.storage import DEFAULT_CONTENT_DIR
from core.validators import (
    scene_vocabulary,
    validate_npc_brief,
    validate_npc_utterance,
    validate_scene_plan,
)
from control_tower import graph
from control_tower.llm.fake import FakeLLMClient

SITUATION = "speaking up in weekly lab meetings when my professor is wrong"


def _profile_with_situation(storage):
    profile = next(
        p for p in storage.load_demo_profiles() if p.profile_id == "maya_new_employee"
    ).model_copy(deep=True)
    profile.situation_text = SITUATION
    return profile


def _plan() -> ScenePlan:
    plans = json.loads(
        (DEFAULT_CONTENT_DIR / "fallback_plans.json").read_text(encoding="utf-8")
    )["plans"]
    return ScenePlan.model_validate(plans["incorrect_supply_order"]["scene"])


def test_npc_that_diagnoses_is_rejected():
    utterance = NPCUtterance(
        dialogue="Sounds like your social anxiety again.", signals=SceneSignals()
    )
    with pytest.raises(UnsafeGeneratedContent):
        validate_npc_utterance(utterance, _plan())


def test_npc_that_leaks_private_situation_is_rejected(storage):
    utterance = NPCUtterance(
        dialogue="Is this like those lab meetings with your professor?",
        signals=SceneSignals(),
    )
    with pytest.raises(RuleViolation):
        validate_npc_utterance(
            utterance, _plan(), profile=_profile_with_situation(storage)
        )


def test_npc_dialogue_without_leak_passes_privacy_gate(storage):
    utterance = NPCUtterance(
        dialogue="Let me check the sheet against the crates.", signals=SceneSignals()
    )
    validate_npc_utterance(
        utterance, _plan(), profile=_profile_with_situation(storage)
    )


def test_invented_npc_in_brief_is_rejected():
    registry = load_registry(DEFAULT_CONTENT_DIR)
    plans = json.loads(
        (DEFAULT_CONTENT_DIR / "fallback_plans.json").read_text(encoding="utf-8")
    )["plans"]
    brief = NPCBrief.model_validate(plans["incorrect_supply_order"]["npc_brief"])
    brief.npc_id = "the_mayor"
    with pytest.raises(UngroundedReference):
        validate_npc_brief(brief, _plan(), registry)


def test_treatment_claim_in_plan_is_rejected():
    registry = load_registry(DEFAULT_CONTENT_DIR)
    template = load_quest_templates(DEFAULT_CONTENT_DIR)["community_garden_preparation"]
    plan = _plan()
    plan.reflection_framing = "This proves the treatment is working."
    with pytest.raises(UnsafeGeneratedContent):
        validate_scene_plan(plan, template, registry)


class LeakyNPC(FakeLLMClient):
    def npc_turn(self, ctx):
        return NPCUtterance(
            dialogue="Your professor would be proud of you for this.",
            signals=SceneSignals(),
        )


def test_leaky_live_turn_is_substituted_in_the_scene(storage):
    from core.enums import Confidence

    maya = next(
        p for p in storage.load_demo_profiles() if p.profile_id == "maya_new_employee"
    )
    maya = maya.model_copy(deep=True)
    maya.situation_text = SITUATION
    state, _ = graph.start_run(storage, maya, llm=None)
    state = graph.record_prediction(storage, state, "they_think_i_am_difficult", Confidence.LOW)
    state = graph.start_live_scene(storage, state)

    state = graph.player_utterance(storage, state, "Here goes nothing.", llm=LeakyNPC())
    assert state.transcripts[-1].turns[-1].validation == "substituted"
    assert "private onboarding data" in "\n".join(storage.read_audit_lines(10))
