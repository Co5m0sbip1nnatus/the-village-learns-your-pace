"""Anthropic provider. The only module in the repo that imports the SDK."""

import anthropic

from core.schemas import NPCUtterance, WorldRipplePlan
from control_tower.llm.base import (
    LLMSettings,
    NPCTurnInput,
    RippleCompositionInput,
    SceneCompositionInput,
    SceneCompositionOutput,
)
from control_tower.prompts import (
    CONTROL_TOWER_SYSTEM,
    NPC_AGENT_SYSTEM,
    render_npc_turn_request,
    RIPPLE_COMPOSER_SYSTEM,
    render_ripple_request,
    render_scene_request,
)

REQUEST_TIMEOUT_SECONDS = 30.0


class AnthropicClient:
    def __init__(self, settings: LLMSettings):
        self._settings = settings
        self._client = anthropic.Anthropic(
            api_key=settings.api_key, timeout=REQUEST_TIMEOUT_SECONDS
        )

    def compose_scene(self, ctx: SceneCompositionInput) -> SceneCompositionOutput:
        response = self._client.messages.parse(
            model=self._settings.model_compose,
            max_tokens=3000,
            output_config={"effort": "low"},
            system=CONTROL_TOWER_SYSTEM,
            messages=[{"role": "user", "content": render_scene_request(ctx)}],
            output_format=SceneCompositionOutput,
        )
        return response.parsed_output

    def npc_turn(self, ctx: NPCTurnInput) -> NPCUtterance:
        response = self._client.messages.parse(
            model=self._settings.model_dialogue,
            max_tokens=300,
            output_config={"effort": "low"},
            system=NPC_AGENT_SYSTEM,
            messages=[{"role": "user", "content": render_npc_turn_request(ctx)}],
            output_format=NPCUtterance,
        )
        return response.parsed_output

    def compose_ripple(self, ctx: RippleCompositionInput) -> WorldRipplePlan:
        response = self._client.messages.parse(
            model=self._settings.model_compose,
            max_tokens=1500,
            output_config={"effort": "low"},
            system=RIPPLE_COMPOSER_SYSTEM,
            messages=[{"role": "user", "content": render_ripple_request(ctx)}],
            output_format=WorldRipplePlan,
        )
        return response.parsed_output
