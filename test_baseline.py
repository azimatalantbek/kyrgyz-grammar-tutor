import pytest

from baseline import fixed_sequence_next


def _exercise(
    exercise_id: str,
    topic: int,
    difficulty: float,
) -> dict[str, int | float | str]:
    return {
        "id": exercise_id,
        "topic": topic,
        "difficulty": difficulty,
    }


def test_fixed_sequence_sorts_topics_difficulty_then_id() -> None:
    exercises = [
        _exercise("T2_E002", 2, 0.4),
        _exercise("T1_E003", 1, 0.7),
        _exercise("T1_E002", 1, 0.4),
        _exercise("T1_E001", 1, 0.4),
    ]
    state = {"seen": set()}

    ordered_ids = []
    for _ in exercises:
        exercise = fixed_sequence_next(state, exercises)
        assert exercise is not None
        ordered_ids.append(exercise["id"])
        state["seen"].add(exercise["id"])

    assert ordered_ids == ["T1_E001", "T1_E002", "T1_E003", "T2_E002"]


def test_fixed_sequence_ignores_mastery_and_answers_across_students() -> None:
    exercises = [
        _exercise("T2_E001", 2, 0.3),
        _exercise("T1_E001", 1, 0.3),
        _exercise("T3_E001", 3, 0.3),
    ]
    students = [
        {
            "seen": set(),
            "mastery": {1: 0.0, 2: 0.0, 3: 0.0},
            "history": [(1, 0), (2, 0)],
            "answers": {"T1_E001": "wrong"},
        },
        {
            "seen": set(),
            "mastery": {1: 1.0, 2: 0.1, 3: 0.8},
            "history": [(1, 1), (2, 1)],
            "answers": {"T2_E001": "correct"},
        },
    ]

    sequences = []
    for student in students:
        selected_ids = []
        for _ in exercises:
            exercise = fixed_sequence_next(student, exercises)
            assert exercise is not None
            selected_ids.append(exercise["id"])
            student["seen"].add(exercise["id"])
        sequences.append(selected_ids)

    assert sequences[0] == sequences[1] == [
        "T1_E001",
        "T2_E001",
        "T3_E001",
    ]


def test_fixed_sequence_skips_seen_exercises_and_ignores_unlocks() -> None:
    exercises = [
        _exercise("T1_E001", 1, 0.3),
        _exercise("T3_E001", 3, 0.3),
    ]
    state = {"seen": {"T1_E001"}, "mastery": {1: 0.0, 3: 0.3}}

    assert fixed_sequence_next(state, exercises) == exercises[1]
    state["seen"].add("T3_E001")
    assert fixed_sequence_next(state, exercises) is None


def test_fixed_sequence_accepts_an_explicit_order() -> None:
    exercises = [
        _exercise("T1_E001", 1, 0.3),
        _exercise("T2_E001", 2, 0.3),
    ]

    assert fixed_sequence_next(
        {"seen": set()},
        exercises,
        order=["T2_E001", "T1_E001"],
    ) == exercises[1]

    with pytest.raises(ValueError, match="unknown exercise ids"):
        fixed_sequence_next({"seen": set()}, exercises, order=["missing"])
