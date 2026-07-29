"""Integration tests: both demo profiles run end to end, offline (spec 22.2)."""

from datetime import datetime, timezone

from core.enums import Confidence, Difficulty, EvidenceSource
from core.schemas import PlayerState, ReflectionAnswers
from control_tower import graph

NOW = datetime(2026, 7, 28, 12, 0, 0, tzinfo=timezone.utc)


def _profile(storage, profile_id: str):
    return next(
        p for p in storage.load_demo_profiles() if p.profile_id == profile_id
    )


def _run_scene(storage, profile_id: str, choice_id: str):
    """Drive one full run up to the completed scene action."""
    profile = _profile(storage, profile_id)
    state, candidates = graph.start_run(storage, profile)
    plan = state.active_plan
    prompt_option = "they_think_i_am_difficult" if plan.scene_problem_id == "incorrect_supply_order" else "choice_seems_strange"
    state = graph.record_prediction(storage, state, prompt_option, Confidence.MEDIUM)
    script = graph.scene_script(storage, plan)
    choice = next(c for c in script["choices"] if c["choice_id"] == choice_id)
    state, event = graph.complete_scene(storage, state, choice)
    return state, event, candidates


def test_maya_path_reaches_corrected_supplies(storage):
    state, event, _ = _run_scene(storage, "maya_new_employee", "use_prepared")
    assert state.active_plan.scene_problem_id == "incorrect_supply_order"
    assert event.action_id == "use_prepared_sentence"
    assert event.selected_support_ids == ["prepared_example"]

    world = graph.advance_day(storage, state, event)
    assert world.day == 2
    assert world.objects["garden_supply_crates"].state_id == "correct_quantity_delivered"
    assert world.npc_memories[0].npc_id == "theo"
    assert world.follow_up_events[0].event_id == "help_label_supply_shelves"


def test_daniel_path_reaches_selected_decoration(storage):
    state, event, _ = _run_scene(storage, "daniel_grad_student", "pick_wildflowers")
    assert state.active_plan.scene_problem_id == "decoration_choice"
    assert event.action_id == "select_decoration"

    world = graph.advance_day(storage, state, event)
    assert world.day == 2
    assert world.objects["garden_centerpiece"].state_id == "selected_style_installed"
    assert world.objects["garden_supply_crates"].state_id == "incorrect_order_pending"
    assert world.npc_memories[0].npc_id == "ava"
    assert world.follow_up_events[0].event_id == "choose_welcome_sign_text"


def test_the_two_paths_differ(storage):
    maya_state, _, _ = _run_scene(storage, "maya_new_employee", "mention_error")
    maya_plan = maya_state.active_plan
    graph.reset(storage)
    daniel_state, _, _ = _run_scene(storage, "daniel_grad_student", "pick_lanterns")
    daniel_plan = daniel_state.active_plan

    assert maya_plan.scene_problem_id != daniel_plan.scene_problem_id
    assert maya_plan.lead_npc_id != daniel_plan.lead_npc_id
    assert maya_plan.prediction_prompt_id != daniel_plan.prediction_prompt_id


def test_prepared_sentence_choice_requires_support(storage):
    """Daniel did not ask for a prepared example, so the choice is hidden."""
    daniel = _profile(storage, "daniel_grad_student")
    state, _ = graph.start_run(storage, daniel)[0], None
    script = graph.scene_script(storage, storage.load_player_state().active_plan)
    assert all(c["requires_support"] is None for c in script["choices"])


def test_scene_end_appends_gameplay_evidence(storage):
    profile = _profile(storage, "maya_new_employee")
    evidence_before = len(profile.evidence)
    state, event, _ = _run_scene(storage, "maya_new_employee", "use_prepared")
    dims = [e.dimension for e in state.profile.evidence[evidence_before:]]
    assert "gameplay_action" in dims
    assert "support_used" in dims
    gameplay = next(
        e for e in state.profile.evidence if e.dimension == "gameplay_action"
    )
    assert gameplay.source is EvidenceSource.SINGLE_GAMEPLAY
    assert gameplay.confidence is Confidence.LOW


def test_reflection_updates_profile_and_transcript_persists(storage):
    state, event, _ = _run_scene(storage, "maya_new_employee", "mention_error")
    revision_before = state.profile.revision
    reflection = ReflectionAnswers(
        reflection_id="refl_001",
        profile_id=state.profile.profile_id,
        quest_id="community_garden_preparation",
        prediction_id=state.predictions[-1].prediction_id,
        matched_expectation=False,
        felt_relevant=True,
        support_helped=None,
        felt_difficulty=Difficulty.MEDIUM,
        recorded_at=NOW,
    )
    state = graph.submit_reflection(storage, state, reflection)
    assert state.profile.revision == revision_before + 1

    loaded = storage.load_player_state()
    assert len(loaded.transcripts) == 1
    assert loaded.transcripts[0].mode == "scripted"
    assert loaded.transcripts[0].ended_by == "completion"


def test_postpone_leaves_world_unchanged(storage):
    state, event, _ = _run_scene(storage, "maya_new_employee", "postpone")
    world = graph.advance_day(storage, state, event)
    assert world.day == 1
    assert world.objects["garden_supply_crates"].state_id == "incorrect_order_pending"
    assert world.npc_memories == []
    assert storage.load_player_state().transcripts[0].ended_by == "postpone"


def test_replay_creates_no_duplicates(storage):
    state, event, _ = _run_scene(storage, "maya_new_employee", "mention_error")
    first = graph.advance_day(storage, state, event)
    second = graph.advance_day(storage, state, event)
    assert second == first
    assert len(second.npc_memories) == 1
    assert len(second.follow_up_events) == 1


def test_reset_restores_canonical_initial_state(storage):
    state, event, _ = _run_scene(storage, "maya_new_employee", "mention_error")
    graph.advance_day(storage, state, event)

    graph.reset(storage)

    assert storage.load_world_state() == storage.initial_world_state()
    assert storage.load_player_state() == PlayerState()
    assert not storage.audit_log_path.exists()


def test_selection_candidates_are_persisted(storage):
    _run_scene(storage, "maya_new_employee", "mention_error")
    loaded = storage.load_player_state()
    assert len(loaded.selection_candidates) == 2
    top = loaded.selection_candidates[0]
    assert top.scene_problem_id == "incorrect_supply_order"
    assert top.breakdown["matches_explicit_goal"] == 5


def test_framing_lines_load_from_fixtures(storage):
    state, _, _ = _run_scene(storage, "maya_new_employee", "mention_error")
    assert state.active_plan.scene_framing
    assert "Theo" in state.active_plan.reflection_framing


def test_daniel_framing_lines_load_from_fixtures(storage):
    state, _, _ = _run_scene(storage, "daniel_grad_student", "pick_lanterns")
    assert state.active_plan.scene_framing
    assert "Ava" in state.active_plan.reflection_framing


def test_day_two_follow_up_reads_long_term_memory(storage):
    state, event, _ = _run_scene(storage, "maya_new_employee", "mention_error")
    graph.advance_day(storage, state, event)

    state = storage.load_player_state()
    state, candidates = graph.start_follow_up(storage, state)

    assert state.active_plan.quest_id == "garden_gathering_follow_up"
    assert state.active_plan.scene_problem_id == "label_supply_shelves"
    assert candidates[0].breakdown == {"accepted_follow_up": 1}
    # The read path: the NPC brief is seeded with what Theo already remembers.
    assert "player_checked_supply_order" in state.active_npc_brief.memory_callback_facts
    digest = graph.build_history_digest(state, storage.load_world_state())
    assert "player_checked_supply_order" in digest.npc_memory_facts
    assert "mention_quantity_error" in digest.recent_actions

    state = graph.record_prediction(storage, state, "they_think_im_helpless", Confidence.LOW)
    script = graph.scene_script(storage, state.active_plan)
    choice = next(c for c in script["choices"] if c["choice_id"] == "ask_help")
    state, event = graph.complete_scene(storage, state, choice)

    world = graph.advance_day(storage, state, event)
    assert world.day == 3
    assert world.objects["supply_shelves"].state_id == "labeled"
    assert world.objects["garden_supply_crates"].state_id == "correct_quantity_delivered"
    assert [m.fact_id for m in world.npc_memories] == [
        "player_checked_supply_order",
        "player_asked_for_help",
    ]
    assert world.follow_up_events[-1].event_id == "join_the_gathering"
    assert state.session.follow_up_accepted is True
