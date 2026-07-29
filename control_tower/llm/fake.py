"""Offline provider: echoes the authored base content. No network, no SDK."""

from core.schemas import WorldRipplePlan
from control_tower.llm.base import (
    RippleCompositionInput,
    SceneCompositionInput,
    SceneCompositionOutput,
)


class FakeLLMClient:
    def compose_scene(self, ctx: SceneCompositionInput) -> SceneCompositionOutput:
        return SceneCompositionOutput(
            plan=ctx.base_plan,
            npc_brief=ctx.base_brief,
            prediction_options=ctx.base_options,
        )

    def compose_ripple(self, ctx: RippleCompositionInput) -> WorldRipplePlan:
        return ctx.base_ripple
