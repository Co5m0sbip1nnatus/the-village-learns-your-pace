"""Enumerations shared across the project. Values follow spec section 12.1."""

from enum import StrEnum


class TargetSkill(StrEnum):
    CORRECTING_MISTAKES = "correcting_mistakes"
    EXPRESSING_PREFERENCE = "expressing_preference"
    ASKING_FOR_HELP = "asking_for_help"
    JOINING_GROUP = "joining_group"


class Difficulty(StrEnum):
    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"


class EvidenceSource(StrEnum):
    EXPLICIT_GOAL = "explicit_goal"
    SELF_REPORT = "self_report"
    REPEATED_GAMEPLAY = "repeated_gameplay"
    SINGLE_GAMEPLAY = "single_gameplay"
    AI_INFERENCE = "ai_inference"


class Confidence(StrEnum):
    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"


class PracticeModuleId(StrEnum):
    PREDICTION_OUTCOME = "prediction_outcome"
    SUPPORT_LADDER = "support_ladder"
    ATTENTION_SHIFT = "attention_shift"
    ALTERNATIVE_INTERPRETATION = "alternative_interpretation"


class CounterpartType(StrEnum):
    """Who the player usually faces in the difficult moment (onboarding choice)."""

    AUTHORITY_FIGURE = "authority_figure"
    CLOSE_PEER = "close_peer"
    UNFAMILIAR_PERSON = "unfamiliar_person"
    GROUP = "group"
