"""Pydantic models for all canonical and derived data.

Spec section 12 defines the core game models; docs/TECH_DESIGN.md section 2
defines the additions (dialogue, monitor, flow, and infrastructure models).
"""

from datetime import datetime

from pydantic import BaseModel, Field

from core.enums import (
    Confidence,
    CounterpartType,
    Difficulty,
    EvidenceSource,
    PracticeModuleId,
    TargetSkill,
)


# ---------------------------------------------------------------------------
# Evidence and profile (spec 12.2, 12.3)
# ---------------------------------------------------------------------------

class EvidenceItem(BaseModel):
    evidence_id: str
    dimension: str
    value: str | int | float | bool
    source: EvidenceSource
    confidence: Confidence
    observed_at: datetime
    description: str = Field(max_length=300)


class SupportPreferences(BaseModel):
    prepared_example: bool = False
    familiar_companion: bool = False
    npc_initiates: bool = False
    extra_time: bool = False


class PlayerPracticeProfile(BaseModel):
    profile_id: str
    display_name: str
    life_context: str
    primary_goal: str
    target_skill: TargetSkill
    feared_outcome: str
    common_pattern: str | None = None
    support_preferences: SupportPreferences
    self_reported_difficulty: Difficulty
    # Free-text description of the player's own difficult situation, collected
    # during onboarding. Passed to LLM calls as delimited data only. Never
    # parsed for clinical meaning, never exposed to NPC dialogue (spec 18.3).
    situation_text: str | None = Field(default=None, max_length=300)
    # Who the player usually faces in the difficult moment. Configuration input
    # for NPC dynamics, never NPC knowledge (spec 18.3).
    counterpart_type: CounterpartType | None = None
    evidence: list[EvidenceItem] = []
    revision: int = 1


# ---------------------------------------------------------------------------
# Quest template and scene plan (spec 12.4, 12.5)
# ---------------------------------------------------------------------------

class QuestTemplate(BaseModel):
    quest_id: str
    title: str
    location_id: str
    shared_story_goal: str
    allowed_target_skills: list[TargetSkill]
    allowed_scene_problems: list[str]
    allowed_npc_ids: list[str]
    allowed_module_ids: list[PracticeModuleId]
    allowed_world_trace_ids: list[str]
    max_audience_size: int = 2


class SupportConfig(BaseModel):
    prepared_example: bool
    companion_npc_id: str | None
    npc_initiates: bool
    private_context: bool
    time_pressure: Difficulty


class ScenePlan(BaseModel):
    plan_id: str
    profile_id: str
    quest_id: str
    target_skill: TargetSkill
    scene_problem_id: str
    lead_npc_id: str
    support: SupportConfig
    practice_module_id: PracticeModuleId
    prediction_prompt_id: str
    allowed_player_actions: list[str]
    completion_condition: str
    rationale: str = Field(max_length=500)
    evidence_ids_used: list[str]
    # System-voice framing lines (TECH_DESIGN 2.1). Rendered as narration,
    # never spoken by an NPC (spec 18.3).
    scene_framing: str = Field(default="", max_length=240)
    reflection_framing: str = Field(default="", max_length=240)


class NPCBrief(BaseModel):
    npc_id: str
    scene_goal: str
    tone: str
    opening_behavior: str
    allowed_responses: list[str]
    prohibited_behaviors: list[str]
    end_condition: str
    memory_callback_facts: list[str]


# ---------------------------------------------------------------------------
# Player events and world state (spec 12.7, 12.8)
# ---------------------------------------------------------------------------

class PlayerEvent(BaseModel):
    event_id: str
    profile_id: str
    quest_id: str
    event_type: str
    action_id: str
    selected_support_ids: list[str] = []
    self_reported_difficulty: Difficulty | None = None
    prediction_id: str | None = None
    occurred_at: datetime


class WorldObjectState(BaseModel):
    object_id: str
    state_id: str
    visible: bool = True


class NPCMemory(BaseModel):
    npc_id: str
    fact_id: str
    grounded_event_id: str
    callback_text: str


class FollowUpEvent(BaseModel):
    event_id: str
    title: str
    optional: bool = True
    source_event_id: str
    target_skill: TargetSkill


class WorldState(BaseModel):
    day: int
    objects: dict[str, WorldObjectState]
    npc_memories: list[NPCMemory]
    follow_up_events: list[FollowUpEvent]
    applied_event_ids: set[str] = set()


# ---------------------------------------------------------------------------
# Ripple output (spec 12.9)
# ---------------------------------------------------------------------------

class VisibleTrace(BaseModel):
    object_id: str
    allowed_state_id: str
    grounded_event_id: str


class CommunityRipple(BaseModel):
    actor_npc_id: str
    action_id: str
    grounded_event_id: str
    short_description: str = Field(max_length=240)


class WorldRipplePlan(BaseModel):
    visible_trace: VisibleTrace
    npc_memory: NPCMemory
    community_ripple: CommunityRipple
    gentle_follow_up: FollowUpEvent
    reflection_line: str = Field(max_length=240)


# ---------------------------------------------------------------------------
# Scene dialogue (TECH_DESIGN 2.2)
# ---------------------------------------------------------------------------

class SceneSignals(BaseModel):
    """Machine-readable flags an NPC turn may raise. The only bridge from
    conversation to game state, and it still passes validation first."""

    detected_player_action: str | None = None
    should_wrap_up: bool = False
    needs_support_offer: bool = False


class NPCUtterance(BaseModel):
    """Structured output of one NPC agent turn (LLM call B)."""

    dialogue: str = Field(max_length=400)
    signals: SceneSignals


class DialogueTurn(BaseModel):
    """One entry in the scene transcript."""

    turn_id: str
    speaker: str
    text: str = Field(max_length=400)
    input_kind: str | None = None
    signals: SceneSignals | None = None
    validation: str = "ok"
    recorded_at: datetime


class SceneTranscript(BaseModel):
    """Canonical record of what was actually said in a scene. NPC memory and
    ripple text must ground in this, so it persists with player state."""

    transcript_id: str
    plan_id: str
    profile_id: str
    turns: list[DialogueTurn] = []
    mode: str = "live"
    ended_by: str | None = None


class MonitorDirective(BaseModel):
    """A directive the SceneMonitor injects into the NPC agent's context."""

    directive_id: str
    trigger: str
    text: str = Field(max_length=200)
    issued_at_turn: int


# ---------------------------------------------------------------------------
# Flow and infrastructure (TECH_DESIGN 2.3)
# ---------------------------------------------------------------------------

class PredictionRecord(BaseModel):
    """The player's pre-scene prediction (spec section 8, Screen 4)."""

    prediction_id: str
    profile_id: str
    quest_id: str
    selected_outcome_id: str
    custom_text: str | None = Field(default=None, max_length=200)
    confidence: Confidence | None = None
    recorded_at: datetime


class ReflectionAnswers(BaseModel):
    """Post-scene reflection answers. Drives the only allowed profile updates
    (spec section 17.2): relevance, support helpfulness, recent difficulty."""

    reflection_id: str
    profile_id: str
    quest_id: str
    prediction_id: str
    matched_expectation: bool | None = None
    felt_relevant: bool | None = None
    support_helped: bool | None = None
    felt_difficulty: Difficulty | None = None
    recorded_at: datetime


class SessionState(BaseModel):
    """Where the player is in the flow. UI state, not psychology."""

    active_profile_id: str | None = None
    current_screen: str = "welcome"
    current_day: int = 1
    active_plan_id: str | None = None
    dev_mode: bool = False
    live_llm: bool = False
    follow_up_accepted: bool = False


class AllowedContentRegistry(BaseModel):
    """The ID universe. Loaded from content files; validators check every
    LLM-produced ID against it (spec sections 13.4 and 19.3)."""

    npc_ids: set[str]
    object_ids: set[str]
    object_state_ids: dict[str, set[str]]
    scene_problem_ids: set[str]
    action_ids: set[str]
    module_ids: set[PracticeModuleId]
    follow_up_ids: set[str]
    quest_ids: set[str]
    prediction_prompt_ids: set[str]


class LiveSceneState(BaseModel):
    """Runtime state of one live NPC scene, managed by graph + scene monitor."""

    plan_id: str
    npc_turns: int = 0
    failure_streak: int = 0
    forced_scripted: bool = False
    crisis_paused: bool = False
    show_support_hint: bool = False
    directives: list[MonitorDirective] = []


class PredictionOption(BaseModel):
    """One selectable feared-outcome option on the prediction screen. Base
    options are authored; call A may replace them with personalized ones."""

    option_id: str
    text: str = Field(max_length=160)


class SelectionCandidate(BaseModel):
    """One scored scene candidate from the module selector, kept for the
    developer view (spec section 21)."""

    scene_problem_id: str
    target_skill: TargetSkill
    module_id: PracticeModuleId
    score: int
    breakdown: dict[str, int]


class AuditRecord(BaseModel):
    """One line in data/audit_log.jsonl."""

    timestamp: datetime
    stage: str
    outcome: str
    detail: str = Field(max_length=1000)
    plan_id: str | None = None
    evidence_ids: list[str] = []


class PlayerState(BaseModel):
    """Aggregate persisted as data/player_state.json."""

    session: SessionState = SessionState()
    profile: PlayerPracticeProfile | None = None
    predictions: list[PredictionRecord] = []
    reflections: list[ReflectionAnswers] = []
    events: list[PlayerEvent] = []
    transcripts: list[SceneTranscript] = []
    selection_candidates: list[SelectionCandidate] = []
    active_prediction_options: list[PredictionOption] = []
    active_plan: ScenePlan | None = None
    active_npc_brief: NPCBrief | None = None
    active_ripple: WorldRipplePlan | None = None
    live_scene: LiveSceneState | None = None
