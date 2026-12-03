from error_diagnosis import load_exercises
from graph import TOPICS, unlocked_topics
from interactive_demo import (
    build_exercise_bank,
    initial_student_mastery,
    process_answer,
    run_interactive,
)
from recommender import choose, score, score_components


def _session():
    exercises = load_exercises()
    mastery = initial_student_mastery()
    history = []
    answer_counts = {topic: 0 for topic in TOPICS}
    seen = set()
    return exercises, mastery, history, answer_counts, seen


def test_unclassified_answer_does_not_change_mastery_or_answer_count():
    exercises, mastery, history, answer_counts, seen = _session()
    exercise = next(ex for ex in exercises if ex["id"] == "T4_E001")
    before = mastery[exercise["topic"]]

    result = process_answer(
        exercise,
        "жооп эрежеге дал келбейт",
        mastery,
        history,
        answer_counts,
        seen,
    )

    assert result["diagnosis"]["status"] == "unclassified"
    assert mastery[exercise["topic"]] == before
    assert answer_counts[exercise["topic"]] == 0
    assert history == []
    assert exercise["id"] in seen


def test_answer_updates_then_recommends_an_unseen_unlocked_exercise():
    exercises, mastery, history, answer_counts, seen = _session()
    bank = build_exercise_bank(exercises)
    exercise = next(ex for ex in exercises if ex["id"] == "T4_E001")
    before = mastery[exercise["topic"]]

    outcome = process_answer(
        exercise,
        exercise["known_errors"][0],
        mastery,
        history,
        answer_counts,
        seen,
    )

    assert outcome["diagnosis"]["status"] == "incorrect"
    assert outcome["mastery_after"] < before
    assert history == [(exercise["topic"], 0)]
    recommendation = choose(
        bank, unlocked_topics(mastery), mastery, history, seen
    )
    assert recommendation is not None
    assert recommendation["topic"] in unlocked_topics(mastery)
    assert recommendation["id"] not in seen


def test_recommendation_components_sum_to_the_existing_score():
    exercises, mastery, history, _, seen = _session()
    exercise = next(ex for ex in exercises if ex["id"] == "T4_E001")
    components = score_components(exercise, mastery, history, seen)

    assert set(components) == {
        "mastery_gap",
        "recent_errors",
        "difficulty_fit",
        "novelty",
    }
    assert score(exercise, mastery, history, seen) == sum(components.values())


def test_interactive_session_accepts_scripted_inputs(capsys):
    exercises = load_exercises()
    responses = iter(["Бишкекке эртең барабыз.", "жок"])

    run_interactive(exercises, input_fn=lambda _prompt: next(responses))

    output = capsys.readouterr().out
    assert "Result: Correct" in output
    assert "Кийинки сунуш:" in output
    assert "Session summary" in output
