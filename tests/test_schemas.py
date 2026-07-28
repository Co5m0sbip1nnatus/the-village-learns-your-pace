"""Schema round-trip and content fixture tests (milestone M0)."""

from datetime import datetime, timezone

import pytest
from pydantic import ValidationError

from core.enums import Confidence, Difficulty, EvidenceSource, PracticeModuleId, TargetSkill
from core.schemas import (
    AuditRecord,
    NPCUtterance,
    PlayerEvent,
    PlayerPracticeProfile,
    PlayerState,
    PredictionRecord,
    SceneSignals,
    SupportPreferences,
)

NOW = datetime(2026, 7, 28, 12, 0, 0, tzinfo=timezone.utc)


def test_enum_values_match_spec():
    assert TargetSkill.CORRECTING_MISTAKES == "correcting_mistakes"
    assert TargetSkill.EXPRESSING_PREFERENCE == "expressing_preference"
    assert set(Difficulty) == {"low", "medium", "high"}
    assert EvidenceSource.AI_INFERENCE == "ai_inference"
    assert set(Confidence) == {"low", "medium", "high"}
    assert PracticeModuleId.PREDICTION_OUTCOME == "prediction_outcome"


def test_demo_profiles_load_and_validate(storage):
    profiles = {p.profile_id: p for p in storage.load_demo_profiles()}
    assert set(profiles) == {"maya_new_employee", "daniel_grad_student"}

    maya = profiles["maya_new_employee"]
    assert maya.target_skill is TargetSkill.CORRECTING_MISTAKES
    assert maya.support_preferences.prepared_example is True
    assert maya.self_reported_difficulty is Difficulty.HIGH
    assert {e.source for e in maya.evidence} == {
        EvidenceSource.EXPLICIT_GOAL,
        EvidenceSource.SELF_REPORT,
    }

    daniel = profiles["daniel_grad_student"]
    assert daniel.target_skill is TargetSkill.EXPRESSING_PREFERENCE
    assert daniel.support_preferences.familiar_companion is True
    assert daniel.support_preferences.npc_initiates is True


def test_initial_world_loads(storage):
    world = storage.initial_world_state()
    assert world.day == 1
    assert world.objects["garden_supply_crates"].state_id == "incorrect_order_pending"
    assert world.objects["garden_centerpiece"].state_id == "undecorated"
    assert world.applied_event_ids == set()


def test_player_state_round_trip(storage):
    profiles = storage.load_demo_profiles()
    state = PlayerState(profile=profiles[0])
    state.session.active_profile_id = profiles[0].profile_id
    state.events.append(
        PlayerEvent(
            event_id="evt_001",
            profile_id=profiles[0].profile_id,
            quest_id="community_garden_preparation",
            event_type="scene_action",
            action_id="mention_quantity_error",
            occurred_at=NOW,
        )
    )
    state.predictions.append(
        PredictionRecord(
            prediction_id="pred_001",
            profile_id=profiles[0].profile_id,
            quest_id="community_garden_preparation",
            selected_outcome_id="they_think_i_am_difficult",
            confidence=Confidence.MEDIUM,
            recorded_at=NOW,
        )
    )

    storage.save_player_state(state)
    loaded = storage.load_player_state()
    assert loaded == state


def test_world_state_round_trip_preserves_applied_event_ids(storage):
    world = storage.initial_world_state()
    world.applied_event_ids.add("evt_001")
    storage.save_world_state(world)
    loaded = storage.load_world_state()
    assert loaded.applied_event_ids == {"evt_001"}
    assert loaded == world


def test_situation_text_length_is_capped():
    with pytest.raises(ValidationError):
        PlayerPracticeProfile(
            profile_id="p",
            display_name="P",
            life_context="work",
            primary_goal="speak up",
            target_skill=TargetSkill.ASKING_FOR_HELP,
            feared_outcome="judgment",
            support_preferences=SupportPreferences(),
            self_reported_difficulty=Difficulty.LOW,
            situation_text="x" * 301,
        )


def test_npc_utterance_dialogue_length_is_capped():
    with pytest.raises(ValidationError):
        NPCUtterance(dialogue="x" * 401, signals=SceneSignals())


def test_reset_restores_initial_state(storage):
    world = storage.initial_world_state()
    world.day = 2
    world.applied_event_ids.add("evt_001")
    storage.save_world_state(world)
    storage.save_player_state(PlayerState())
    storage.append_audit(
        AuditRecord(timestamp=NOW, stage="reducer", outcome="ok", detail="applied evt_001")
    )

    storage.reset()

    assert storage.load_world_state() == storage.initial_world_state()
    assert storage.load_player_state() == PlayerState()
    assert not storage.audit_log_path.exists()


def test_audit_log_appends_one_line_per_record(storage):
    for i in range(2):
        storage.append_audit(
            AuditRecord(timestamp=NOW, stage="monitor", outcome="ok", detail=f"turn {i}")
        )
    lines = storage.audit_log_path.read_text(encoding="utf-8").strip().splitlines()
    assert len(lines) == 2


def test_content_json_has_no_duplicate_keys(storage):
    import json

    def no_dupes(pairs):
        keys = [k for k, _ in pairs]
        assert len(keys) == len(set(keys)), f"duplicate keys: {sorted(keys)}"
        return dict(pairs)

    for path in storage.content_dir.glob("*.json"):
        json.loads(path.read_text(encoding="utf-8"), object_pairs_hook=no_dupes)
