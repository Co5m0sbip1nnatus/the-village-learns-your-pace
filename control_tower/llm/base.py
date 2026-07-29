"""Provider-neutral LLM layer: settings, request/response models, protocol.

This package is the only place in the repo allowed to import an LLM SDK, and
inside it only the provider modules do (TECH_DESIGN 3.7). Provider and model
IDs come from env config so swapping vendors is a config change.
"""

import os
from pathlib import Path
from typing import Protocol

from pydantic import BaseModel

from core.schemas import (
    NPCBrief,
    NPCUtterance,
    PlayerEvent,
    PlayerPracticeProfile,
    PredictionOption,
    ScenePlan,
    WorldRipplePlan,
)


def load_dotenv(repo_root: Path) -> None:
    """Minimal .env loader. Real environment variables always win."""
    env_path = repo_root / ".env"
    if not env_path.exists():
        return
    for line in env_path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        if value.strip():
            os.environ.setdefault(key.strip(), value.strip())


class LLMSettings(BaseModel):
    provider: str = "fake"
    model_compose: str = "claude-opus-5"
    model_dialogue: str = "claude-sonnet-5"
    live: bool = False
    api_key: str | None = None

    @classmethod
    def load(cls, repo_root: Path) -> "LLMSettings":
        load_dotenv(repo_root)
        api_key = os.environ.get("ANTHROPIC_API_KEY") or None
        live = os.environ.get("JAM_LIVE_LLM", "0") == "1" and api_key is not None
        return cls(
            provider=os.environ.get("JAM_LLM_PROVIDER", "fake"),
            model_compose=os.environ.get("JAM_LLM_MODEL_COMPOSE", "claude-opus-5"),
            model_dialogue=os.environ.get("JAM_LLM_MODEL_DIALOGUE", "claude-sonnet-5"),
            live=live,
            api_key=api_key,
        )


class HistoryDigest(BaseModel):
    """Bounded long-term memory read path for call A (TECH_DESIGN 3.1)."""

    recent_actions: list[str] = []
    reflections: list[str] = []
    npc_memory_facts: list[str] = []
    last_scene_summary: str | None = None


class SceneCompositionInput(BaseModel):
    """Call A request. base_* fields are the authored defaults; the model may
    rewrite textual surfaces but must keep every ID unchanged."""

    profile: PlayerPracticeProfile
    base_plan: ScenePlan
    base_brief: NPCBrief
    prediction_question: str
    base_options: list[PredictionOption]
    history: HistoryDigest = HistoryDigest()


class SceneCompositionOutput(BaseModel):
    plan: ScenePlan
    npc_brief: NPCBrief
    prediction_options: list[PredictionOption]


class RippleCompositionInput(BaseModel):
    """Call C request. The ripple must stay grounded in this exact event."""

    event: PlayerEvent
    base_ripple: WorldRipplePlan
    transcript_lines: list[str] = []


class NPCTurnInput(BaseModel):
    """Call B request: one NPC reply under the brief and active directives."""

    npc_id: str
    npc_display_name: str
    npc_tone: str
    npc_default_behavior: str
    npc_must_not: list[str]
    brief: NPCBrief
    allowed_player_actions: list[str]
    transcript_lines: list[str]
    player_text: str
    directives: list[str] = []


class LLMClient(Protocol):
    def compose_scene(self, ctx: SceneCompositionInput) -> SceneCompositionOutput: ...

    def npc_turn(self, ctx: NPCTurnInput) -> NPCUtterance: ...

    def compose_ripple(self, ctx: RippleCompositionInput) -> WorldRipplePlan: ...


def make_client(settings: LLMSettings) -> LLMClient:
    if settings.live and settings.provider == "anthropic":
        from control_tower.llm.anthropic_client import AnthropicClient

        return AnthropicClient(settings)
    from control_tower.llm.fake import FakeLLMClient

    return FakeLLMClient()
