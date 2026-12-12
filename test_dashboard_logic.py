"""Tests for the Phase 1 dashboard logic."""
from pathlib import Path

from dashboard_logic import (
    error_summary,
    export_log_csv,
    graph_edges,
    load_simulation_results,
    mastery_table,
    new_session,
    next_exercise,
    submit_answer,
)
from error_diagnosis import load_exercises
from graph import TOPICS, UNLOCK_THRESHOLD, unlocked_topics


def test_five_answer_session_updates_and_logs():
    """A mixed five-answer session preserves state and adds one log row per answer."""
    exercises = load_exercises()
    state = new_session("DEMO-001")
    answers = [
        exercises[0]["accepted_answers"][0],
        exercises[0]["known_errors"][0],
        "completely unknown answer",
        "another unknown answer",
        exercises[0]["accepted_answers"][-1],
    ]
    for answer in answers:
        exercise = next_exercise(state, exercises)
        assert exercise is not None
        submit_answer(state, exercise, answer)

    assert len(state["log"]) == 5
    assert len(state["seen"]) == 5
    assert set(state["answer_counts"]) == set(TOPICS)


def test_locked_topics_are_never_recommended():
    """The recommender receives only graph-unlocked topic IDs."""
    state = new_session("DEMO-002")
    exercises = load_exercises()
    for _ in range(50):
        exercise = next_exercise(state, exercises)
        if exercise is None:
            break
        submit_answer(state, exercise, "completely unknown answer")
        assert exercise["topic"] in unlocked_topics(state["mastery"])


def test_unclassified_answer_leaves_mastery_unchanged():
    """Unclassified answers do not update mastery and are logged."""
    state = new_session("DEMO-003")
    exercise = next_exercise(state, load_exercises())
    assert exercise is not None
    before = state["mastery"][exercise["topic"]]

    result = submit_answer(state, exercise, "Бул жауапты аныктоо мүмкүн эмес.")

    assert result["diagnosis"]["status"] == "unclassified"
    assert state["mastery"][exercise["topic"]] == before


def test_correct_answers_are_logged_without_adding_error_categories():
    """Correct answers are logged but do not appear in the error summary."""
    state = new_session("DEMO-006")
    exercise = next_exercise(state, load_exercises())
    assert exercise is not None

    submit_answer(state, exercise, exercise["accepted_answers"][0])

    assert len(state["log"]) == 1
    assert error_summary(state).empty


def test_cyrillic_csv_round_trip_preserves_text():
    """Exported CSV starts with BOM and retains Cyrillic session data."""
    state = new_session("DEMO-004")
    exercise = next_exercise(state, load_exercises())
    assert exercise is not None
    submit_answer(state, exercise, "бишкекке эртең барабыз.")
    state["log"][0]["subtype"] = "Баш тамга"

    data = export_log_csv(state)
    text = data.decode("utf-8-sig")
    assert data.startswith(b"\xef\xbb\xbf")
    assert "Баш тамга" in text


def test_summary_tables_edges_and_saved_results(tmp_path: Path):
    """Dashboard tables and graph helpers expose valid output shapes."""
    state = new_session("DEMO-005")
    table = mastery_table(state)
    errors = error_summary(state)
    edges = graph_edges(state)
    exercise = next_exercise(state, load_exercises())
    assert exercise is not None
    submit_answer(state, exercise, exercise["known_errors"][0])
    errors = error_summary(state)

    assert len(table) == 12
    assert set(table["unlocked"]) == {"yes", "no"}
    assert UNLOCK_THRESHOLD == 0.6
    assert len(edges) > 0
    assert len(errors) == 1
    assert errors.iloc[0]["category"] in {"unclassified", "orthography", "punctuation",
                                           "morphology", "syntax_style", "lexical_choice"}

    saved = load_simulation_results(
        Path(__file__).with_name("results_100_learners.txt")
    )
    assert len(saved) == 16
    assert set(saved["learner_type"]) == {"irt", "bkt", "forgetting", "noisy"}
