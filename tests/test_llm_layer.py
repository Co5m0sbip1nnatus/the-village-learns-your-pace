"""LLM layer tests: the gate protects the pipeline from bad model output,
and the fixture fallback always completes the flow (spec 22.2 items 3-4)."""

import pathlib

from core.enums import Confidence
from core.schemas import WorldRipplePlan
from control_tower import graph
from control_tower.llm.base import LLMSettings, RippleCompositionInput, SceneCompositionInput
from control_tower.llm.fake import FakeLLMClient


def _maya(storage):
    return next(
        p for p in storage.load_demo_profiles() if p.profile_id == "maya_new_employee"
    )


def _audit_text(storage) -> str:
    return "\n".join(storage.read_audit_lines(50))


class RaisingClient(FakeLLMClient):
    def compose_scene(self, ctx: SceneCompositionInput):
        raise TimeoutError("provider unreachable")


class UngroundedPlanClient(FakeLLMClient):
    def compose_scene(self, ctx: SceneCompositionInput):
        out = super().compose_scene(ctx)
        bad = out.model_copy(deep=True)
        bad.plan.lead_npc_id = "zoe"
        return bad


class ClinicalPlanClient(FakeLLMClient):
    def compose_scene(self, ctx: SceneCompositionInput):
        out = super().compose_scene(ctx)
        bad = out.model_copy(deep=True)
        bad.plan.rationale = "This scene is effective treatment for the player."
        return bad


class ForgedRippleClient(FakeLLMClient):
    def compose_ripple(self, ctx: RippleCompositionInput) -> WorldRipplePlan:
        bad = ctx.base_ripple.model_copy(deep=True)
        bad.npc_memory.grounded_event_id = "evt_forged"
        return bad


def test_settings_default_to_offline(tmp_path, monkeypatch):
    """With nothing configured at all, the app runs offline on fixtures."""
    for var in ("ANTHROPIC_API_KEY", "JAM_LIVE_LLM", "JAM_LLM_PROVIDER"):
        monkeypatch.delenv(var, raising=False)
    settings = LLMSettings.load(tmp_path)
    assert settings.live is False
    assert settings.provider == "fake"


def test_fake_client_passes_the_gate(storage):
    state, _ = graph.start_run(storage, _maya(storage), llm=FakeLLMClient())
    assert state.active_plan.scene_framing.startswith("A familiar kind of moment")
    assert len(state.active_prediction_options) == 4
    assert "call A output passed the gate" in _audit_text(storage)


def test_provider_failure_falls_back_to_fixture(storage):
    state, _ = graph.start_run(storage, _maya(storage), llm=RaisingClient())
    assert state.active_plan.lead_npc_id == "theo"
    assert "call A rejected" in _audit_text(storage)
    assert "provider unreachable" in _audit_text(storage)


def test_ungrounded_plan_falls_back_to_fixture(storage):
    state, _ = graph.start_run(storage, _maya(storage), llm=UngroundedPlanClient())
    assert state.active_plan.lead_npc_id == "theo"
    assert "call A rejected" in _audit_text(storage)


def test_clinical_plan_falls_back_to_fixture(storage):
    state, _ = graph.start_run(storage, _maya(storage), llm=ClinicalPlanClient())
    assert "treatment" not in state.active_plan.rationale
    assert "call A rejected" in _audit_text(storage)


def test_forged_ripple_falls_back_to_fixture(storage):
    state, _ = graph.start_run(storage, _maya(storage), llm=None)
    state = graph.record_prediction(storage, state, "they_think_i_am_difficult", Confidence.LOW)
    script = graph.scene_script(storage, state.active_plan)
    choice = next(c for c in script["choices"] if c["choice_id"] == "mention_error")
    state, event = graph.complete_scene(storage, state, choice)

    world = graph.advance_day(storage, state, event, llm=ForgedRippleClient())
    assert world.day == 2
    assert world.npc_memories[0].grounded_event_id == event.event_id
    assert "call C rejected" in _audit_text(storage)


def test_llm_sdk_imports_stay_inside_the_llm_package():
    root = pathlib.Path(__file__).resolve().parent.parent
    offenders = []
    for path in root.rglob("*.py"):
        parts = set(path.parts)
        if {".venv", ".claude", "tests"} & parts:
            continue
        if "import anthropic" in path.read_text(encoding="utf-8"):
            rel = path.relative_to(root)
            if "llm" not in rel.parts:
                offenders.append(str(rel))
    assert offenders == []


def test_dotenv_does_not_override_the_real_environment(tmp_path, monkeypatch):
    """A .env file fills gaps; it never overrides what is already set."""
    (tmp_path / ".env").write_text(
        "JAM_LLM_PROVIDER=anthropic\nJAM_LIVE_LLM=1\nANTHROPIC_API_KEY=sk-from-file\n",
        encoding="utf-8",
    )
    monkeypatch.setenv("JAM_LLM_PROVIDER", "fake")
    monkeypatch.setenv("JAM_LIVE_LLM", "0")
    settings = LLMSettings.load(tmp_path)
    assert settings.provider == "fake"
    assert settings.live is False
