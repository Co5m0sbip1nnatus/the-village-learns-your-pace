"""Load the allowed-ID universe and authored content into typed objects."""

import json
from pathlib import Path

from core.enums import PracticeModuleId
from core.schemas import AllowedContentRegistry, QuestTemplate


def _read(content_dir: Path, name: str) -> dict:
    return json.loads((content_dir / name).read_text(encoding="utf-8"))


def load_registry(content_dir: Path) -> AllowedContentRegistry:
    npcs = _read(content_dir, "npc_profiles.json")["npcs"]
    world = _read(content_dir, "world_objects.json")
    templates = _read(content_dir, "quest_templates.json")["templates"]
    modules = _read(content_dir, "practice_modules.json")["modules"]

    prompt_ids = {
        p["prompt_id"] for m in modules for p in m.get("prediction_prompts", [])
    }
    return AllowedContentRegistry(
        npc_ids={n["npc_id"] for n in npcs},
        object_ids=set(world["objects"]),
        object_state_ids={
            obj_id: set(spec["allowed_states"])
            for obj_id, spec in world["objects"].items()
        },
        scene_problem_ids={
            p for t in templates for p in t["allowed_scene_problems"]
        },
        action_ids=set(world["action_ids"]["player"]) | set(world["action_ids"]["npc"]),
        module_ids={PracticeModuleId(m["module_id"]) for m in modules},
        follow_up_ids=set(world["follow_up_ids"]),
        quest_ids={t["quest_id"] for t in templates},
        prediction_prompt_ids=prompt_ids,
    )


def load_quest_templates(content_dir: Path) -> dict[str, QuestTemplate]:
    raw = _read(content_dir, "quest_templates.json")["templates"]
    templates = [QuestTemplate.model_validate(t) for t in raw]
    return {t.quest_id: t for t in templates}


def load_npc_profiles(content_dir: Path) -> dict[str, dict]:
    return {n["npc_id"]: n for n in _read(content_dir, "npc_profiles.json")["npcs"]}


def load_practice_modules(content_dir: Path) -> dict[str, dict]:
    return {m["module_id"]: m for m in _read(content_dir, "practice_modules.json")["modules"]}


def load_prediction_prompt(content_dir: Path, prompt_id: str) -> dict:
    modules = _read(content_dir, "practice_modules.json")["modules"]
    for module in modules:
        for prompt in module.get("prediction_prompts", []):
            if prompt["prompt_id"] == prompt_id:
                return prompt
    raise KeyError(f"unknown prediction prompt: {prompt_id}")


def load_fallback_plan(content_dir: Path, scene_problem_id: str) -> dict:
    plans = _read(content_dir, "fallback_plans.json")["plans"]
    return plans[scene_problem_id]


def load_scripted_scene(content_dir: Path, scene_problem_id: str) -> dict:
    return _read(content_dir, "scripted_scenes.json")["scenes"][scene_problem_id]


def load_copy(content_dir: Path) -> dict:
    return _read(content_dir, "copy.json")
