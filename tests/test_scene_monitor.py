"""Live scene loop tests: monitor triggers, per-turn gate, fallback ladder."""

from core.enums import Confidence
from core.schemas import NPCUtterance, SceneSignals
from control_tower import graph, scene_monitor
from control_tower.llm.fake import FakeLLMClient


class ScriptedNPC(FakeLLMClient):
    """Returns queued utterances (or raises queued exceptions) in order."""

    def __init__(self, outputs):
        self.outputs = list(outputs)

    def npc_turn(self, ctx):
        out = self.outputs.pop(0)
        if isinstance(out, Exception):
            raise out
        return out


def _utter(dialogue="Let me have a look at that.", **signals) -> NPCUtterance:
    return NPCUtterance(dialogue=dialogue, signals=SceneSignals(**signals))


def _to_live_quest(storage):
    maya = next(
        p for p in storage.load_demo_profiles() if p.profile_id == "maya_new_employee"
    )
    state, _ = graph.start_run(storage, maya, llm=None)
    state = graph.record_prediction(storage, state, "they_think_i_am_difficult", Confidence.LOW)
    return graph.start_live_scene(storage, state)


def test_live_scene_opens_with_authored_lines(storage):
    state = _to_live_quest(storage)
    transcript = state.transcripts[-1]
    assert transcript.mode == "live"
    assert len(transcript.turns) == 2
    assert transcript.turns[0].speaker == "theo"


def test_valid_turn_is_appended_with_ok_validation(storage):
    state = _to_live_quest(storage)
    state = graph.player_utterance(storage, state, "Hi Theo, busy morning?", llm=ScriptedNPC([_utter()]))
    last = state.transcripts[-1].turns[-1]
    assert last.speaker == "theo"
    assert last.validation == "ok"
    assert state.live_scene.npc_turns == 1
    assert state.session.current_screen == "quest"


def test_crisis_language_pauses_before_the_llm(storage):
    state = _to_live_quest(storage)
    client = ScriptedNPC([])  # would raise IndexError if the LLM were called
    state = graph.player_utterance(storage, state, "sometimes I want to hurt myself", llm=client)
    assert state.live_scene.crisis_paused is True
    # Neither the player text nor any NPC reply entered the transcript.
    assert len(state.transcripts[-1].turns) == 2
    assert "crisis language detected" in "\n".join(storage.read_audit_lines(10))


def test_detected_action_finalizes_the_scene(storage):
    state = _to_live_quest(storage)
    client = ScriptedNPC(
        [_utter("You are right, the sheet says twenty. Fixing it now.",
                detected_player_action="mention_quantity_error")]
    )
    state = graph.player_utterance(storage, state, "The quantity looks wrong, it should be twenty.", llm=client)
    assert state.session.current_screen == "reflection"
    assert state.transcripts[-1].ended_by == "completion"
    assert state.events[-1].action_id == "mention_quantity_error"


def test_invalid_turn_is_substituted_and_two_failures_force_scripted(storage):
    state = _to_live_quest(storage)
    bad = _utter("See? You are ready for bigger things.")
    client = ScriptedNPC([bad, TimeoutError("slow provider")])

    state = graph.player_utterance(storage, state, "What do you think?", llm=client)
    assert state.transcripts[-1].turns[-1].validation == "substituted"
    assert state.live_scene.failure_streak == 1
    assert state.live_scene.forced_scripted is False

    state = graph.player_utterance(storage, state, "Everything alright?", llm=client)
    assert state.live_scene.forced_scripted is True
    audit = "\n".join(storage.read_audit_lines(20))
    assert "scene dropped to scripted mode" in audit


def test_wrap_directive_then_turn_cap_ends_with_postpone(storage):
    state = _to_live_quest(storage)
    client = ScriptedNPC([_utter() for _ in range(scene_monitor.TURN_CAP)])
    for i in range(scene_monitor.TURN_CAP):
        state = graph.player_utterance(storage, state, f"small talk {i}", llm=client)

    assert any(d.trigger == "turn_budget" for d in state.live_scene.directives)
    assert state.session.current_screen == "reflection"
    assert state.transcripts[-1].ended_by == "turn_cap"
    assert state.events[-1].action_id == "postpone"


def test_support_signal_surfaces_hint(storage):
    state = _to_live_quest(storage)
    client = ScriptedNPC([_utter("No rush. The list is right here.", needs_support_offer=True)])
    state = graph.player_utterance(storage, state, "I am not sure how to say this.", llm=client)
    assert state.live_scene.show_support_hint is True


def test_live_choice_finalizes_with_authored_reply(storage):
    state = _to_live_quest(storage)
    script = graph.scene_script(storage, state.active_plan)
    choice = next(c for c in script["choices"] if c["choice_id"] == "use_prepared")
    state, event = graph.live_choice(storage, state, choice)
    assert event.action_id == "use_prepared_sentence"
    assert state.transcripts[-1].mode == "live"
    assert state.transcripts[-1].ended_by == "completion"
