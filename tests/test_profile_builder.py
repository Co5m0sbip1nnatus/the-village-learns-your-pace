from datetime import datetime, timezone

from core.enums import Confidence, CounterpartType, Difficulty, EvidenceSource, TargetSkill
from core.schemas import ReflectionAnswers
from control_tower.profile_builder import OnboardingAnswers, apply_reflection, build_profile

NOW = datetime(2026, 7, 28, 12, 0, 0, tzinfo=timezone.utc)


def _answers(**overrides) -> OnboardingAnswers:
    base = dict(
        moment=TargetSkill.CORRECTING_MISTAKES,
        context="Work",
        worry="seem_difficult",
        counterpart=CounterpartType.AUTHORITY_FIGURE,
        supports=["prepared_example"],
        difficulty=Difficulty.HIGH,
        situation_text="pointing out billing errors to my manager",
    )
    base.update(overrides)
    return OnboardingAnswers(**base)


def test_build_profile_maps_answers():
    profile = build_profile(_answers())
    assert profile.target_skill is TargetSkill.CORRECTING_MISTAKES
    assert profile.feared_outcome == "others will think I am difficult"
    assert profile.support_preferences.prepared_example is True
    assert profile.support_preferences.familiar_companion is False
    assert profile.self_reported_difficulty is Difficulty.HIGH
    assert profile.situation_text == "pointing out billing errors to my manager"
    assert profile.revision == 1


def test_build_profile_records_evidence_sources():
    profile = build_profile(_answers())
    by_dimension = {e.dimension: e for e in profile.evidence}
    assert by_dimension["primary_goal"].source is EvidenceSource.EXPLICIT_GOAL
    assert by_dimension["support_preference"].source is EvidenceSource.SELF_REPORT
    assert by_dimension["self_reported_difficulty"].source is EvidenceSource.SELF_REPORT


def _reflection(**overrides) -> ReflectionAnswers:
    base = dict(
        reflection_id="refl_001",
        profile_id="p",
        quest_id="community_garden_preparation",
        prediction_id="pred_001",
        matched_expectation=False,
        felt_relevant=True,
        support_helped=True,
        felt_difficulty=Difficulty.MEDIUM,
        recorded_at=NOW,
    )
    base.update(overrides)
    return ReflectionAnswers(**base)


def test_apply_reflection_updates_only_allowed_fields():
    before = build_profile(_answers())
    after = apply_reflection(before, _reflection())

    assert after.self_reported_difficulty is Difficulty.MEDIUM
    assert after.revision == before.revision + 1
    assert len(after.evidence) == len(before.evidence) + 3

    # Every other field is untouched.
    for field in (
        "profile_id",
        "display_name",
        "life_context",
        "primary_goal",
        "target_skill",
        "feared_outcome",
        "common_pattern",
        "support_preferences",
        "situation_text",
        "counterpart_type",
    ):
        assert getattr(after, field) == getattr(before, field)

    # The input profile is not mutated.
    assert before.revision == 1


def test_apply_reflection_new_evidence_is_self_report():
    before = build_profile(_answers())
    after = apply_reflection(before, _reflection())
    new_items = after.evidence[len(before.evidence):]
    assert all(e.source is EvidenceSource.SELF_REPORT for e in new_items)
    assert {e.dimension for e in new_items} == {
        "self_reported_difficulty",
        "scene_relevance",
        "support_helpfulness",
    }


def test_apply_reflection_skips_unanswered_questions():
    before = build_profile(_answers())
    after = apply_reflection(
        before,
        _reflection(felt_relevant=None, support_helped=None, felt_difficulty=None),
    )
    assert after.self_reported_difficulty is before.self_reported_difficulty
    assert len(after.evidence) == len(before.evidence)
    assert after.revision == before.revision + 1


def test_build_profile_maps_counterpart():
    profile = build_profile(_answers())
    assert profile.counterpart_type is CounterpartType.AUTHORITY_FIGURE
    assert "counterpart" in {e.dimension for e in profile.evidence}
