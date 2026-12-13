"""Fixed-sequence baseline exercise selection."""
from typing import Any, Sequence


def fixed_sequence_next(
    student_state: dict[str, Any],
    exercises: list[dict[str, Any]],
    order: Sequence[str] | None = None,
) -> dict[str, Any] | None:
    """Return the next unseen exercise in a fixed textbook-style order.

    By default, topics are ordered by ascending topic number, then exercises
    by ascending difficulty and exercise ID. The sequence ignores mastery,
    unlock status, and recommender scores. ``order`` may override it with an
    explicit sequence of exercise IDs.
    """
    if order is None:
        sequence = sorted(
            exercises,
            key=lambda exercise: (
                exercise["topic"],
                exercise["difficulty"],
                exercise["id"],
            ),
        )
    else:
        exercises_by_id = {exercise["id"]: exercise for exercise in exercises}
        unknown_ids = [exercise_id for exercise_id in order
                       if exercise_id not in exercises_by_id]
        if unknown_ids:
            raise ValueError(f"unknown exercise ids in fixed order: {unknown_ids}")
        sequence = [exercises_by_id[exercise_id] for exercise_id in order]

    seen = student_state["seen"]
    return next(
        (exercise for exercise in sequence if exercise["id"] not in seen),
        None,
    )
