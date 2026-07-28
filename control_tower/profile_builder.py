"""Build and update the player practice profile.

Building maps onboarding answers to a profile plus explicit evidence items.
Updating applies only the three changes spec section 17.2 allows: recent
subjective difficulty, relevance feedback, and support-helpfulness feedback.
"""

import uuid
from datetime import datetime, timezone

from pydantic import BaseModel, Field

from core.enums import Confidence, CounterpartType, Difficulty, EvidenceSource, TargetSkill
from core.schemas import (
    EvidenceItem,
    PlayerPracticeProfile,
    ReflectionAnswers,
    SupportPreferences,
)

WORRY_TEXT = {
    "seem_difficult": "others will think I am difficult",
    "sound_awkward": "I will sound awkward",
    "make_mistake": "I will make a mistake",
    "be_judged": "people will judge me",
}


class OnboardingAnswers(BaseModel):
    moment: TargetSkill
    context: str
    worry: str
    counterpart: CounterpartType | None = None
    supports: list[str] = []
    difficulty: Difficulty
    situation_text: str | None = Field(default=None, max_length=300)


def _now() -> datetime:
    return datetime.now(timezone.utc)


def make_evidence(
    dimension: str,
    value: str,
    source: EvidenceSource,
    description: str,
    confidence: Confidence = Confidence.HIGH,
) -> EvidenceItem:
    return EvidenceItem(
        evidence_id=f"ev_{uuid.uuid4().hex[:10]}",
        dimension=dimension,
        value=value,
        source=source,
        confidence=confidence,
        observed_at=_now(),
        description=description,
    )


def build_profile(answers: OnboardingAnswers) -> PlayerPracticeProfile:
    supports = SupportPreferences(
        prepared_example="prepared_example" in answers.supports,
        familiar_companion="familiar_companion" in answers.supports,
        npc_initiates="npc_initiates" in answers.supports,
        extra_time="extra_time" in answers.supports,
    )
    feared = WORRY_TEXT.get(answers.worry, answers.worry)
    evidence = [
        make_evidence(
            "primary_goal",
            answers.moment.value,
            EvidenceSource.EXPLICIT_GOAL,
            "Selected as the practice goal during onboarding.",
        ),
        make_evidence(
            "self_reported_difficulty",
            answers.difficulty.value,
            EvidenceSource.SELF_REPORT,
            "Difficulty reported during onboarding.",
        ),
    ]
    if answers.counterpart is not None:
        evidence.append(
            make_evidence(
                "counterpart",
                answers.counterpart.value,
                EvidenceSource.SELF_REPORT,
                "Counterpart type selected during onboarding.",
            )
        )
    for support in answers.supports:
        evidence.append(
            make_evidence(
                "support_preference",
                support,
                EvidenceSource.SELF_REPORT,
                "Support requested during onboarding.",
            )
        )
    return PlayerPracticeProfile(
        profile_id=f"custom_{uuid.uuid4().hex[:8]}",
        display_name="You",
        life_context=answers.context,
        primary_goal=f"practice {answers.moment.value.replace('_', ' ')}",
        target_skill=answers.moment,
        feared_outcome=feared,
        support_preferences=supports,
        self_reported_difficulty=answers.difficulty,
        situation_text=answers.situation_text,
        counterpart_type=answers.counterpart,
        evidence=evidence,
        revision=1,
    )


def apply_reflection(
    profile: PlayerPracticeProfile, reflection: ReflectionAnswers
) -> PlayerPracticeProfile:
    """Bounded profile update (spec 17.2). Returns a new profile; only recent
    difficulty, relevance evidence, and support evidence may change."""
    updated = profile.model_copy(deep=True)
    if reflection.felt_difficulty is not None:
        updated.self_reported_difficulty = reflection.felt_difficulty
        updated.evidence.append(
            make_evidence(
                "self_reported_difficulty",
                reflection.felt_difficulty.value,
                EvidenceSource.SELF_REPORT,
                "Difficulty reported after the scene.",
            )
        )
    if reflection.felt_relevant is not None:
        updated.evidence.append(
            make_evidence(
                "scene_relevance",
                str(reflection.felt_relevant),
                EvidenceSource.SELF_REPORT,
                "Player rated whether the scene felt relevant.",
            )
        )
    if reflection.support_helped is not None:
        updated.evidence.append(
            make_evidence(
                "support_helpfulness",
                str(reflection.support_helped),
                EvidenceSource.SELF_REPORT,
                "Player rated whether the support helped.",
            )
        )
    updated.revision += 1
    return updated
