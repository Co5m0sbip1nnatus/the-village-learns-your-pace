"""Offline provider: echoes the authored base content. No network, no SDK."""

from core.schemas import NPCUtterance, SceneSignals, WorldRipplePlan
from control_tower.llm.base import (
    NPCTurnInput,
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

    def npc_turn(self, ctx: NPCTurnInput) -> NPCUtterance:
        return NPCUtterance(
            dialogue="Mm. Tell me a bit more about what you are thinking.",
            signals=SceneSignals(),
        )

    def compose_ripple(self, ctx: RippleCompositionInput) -> WorldRipplePlan:
        return ctx.base_ripple
