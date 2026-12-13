"""Diagnostic item selection and initial mastery estimation."""
import random
import sqlite3
from typing import Any

from error_diagnosis import diagnose
from graph import TOPICS
from mastery import expected_success, initial_mastery
from storage import log_event


def select_diagnostic_items(
    exercises: list[dict[str, Any]],
    per_topic: int = 1,
    seed: int = 0,
) -> list[dict[str, Any]]:
    """Select a reproducible sample of exercises from each represented topic."""
    if per_topic < 1:
        raise ValueError("per_topic must be at least 1")

    items_by_topic: dict[int, list[dict[str, Any]]] = {
        topic: [] for topic in TOPICS
    }
    for exercise in exercises:
        topic = exercise["topic"]
        if topic not in items_by_topic:
            raise ValueError(f"unknown topic: {topic}")
        items_by_topic[topic].append(exercise)

    generator = random.Random(seed)
    selected: list[dict[str, Any]] = []
    for topic_items in items_by_topic.values():
        selected.extend(
            generator.sample(topic_items, min(per_topic, len(topic_items)))
        )
    return selected


def run_diagnostic(
    answers: dict[str, str],
    exercises: list[dict[str, Any]],
) -> dict[int, float]:
    """Estimate tested-topic mastery from submitted answers; keep others at 0.3."""
    exercises_by_id: dict[str, dict[str, Any]] = {}
    for exercise in exercises:
        exercise_id = exercise.get("id")
        if not isinstance(exercise_id, str) or not exercise_id:
            raise ValueError("each exercise must have a non-empty id")
        if exercise_id in exercises_by_id:
            raise ValueError(f"duplicate exercise id: {exercise_id}")
        topic = exercise["topic"]
        if topic not in TOPICS:
            raise ValueError(f"unknown topic: {topic}")
        exercises_by_id[exercise_id] = exercise

    correct_by_topic = {topic: 0 for topic in TOPICS}
    total_by_topic = {topic: 0 for topic in TOPICS}
    for exercise_id, answer in answers.items():
        if exercise_id not in exercises_by_id:
            raise ValueError(f"unknown diagnostic exercise id: {exercise_id}")
        exercise = exercises_by_id[exercise_id]
        topic = exercise["topic"]
        total_by_topic[topic] += 1
        if diagnose(exercise, answer)["status"] == "correct":
            correct_by_topic[topic] += 1

    return {
        topic: initial_mastery(correct_by_topic[topic], total_by_topic[topic])
        for topic in TOPICS
    }


def log_diagnostic_answers(
    conn: sqlite3.Connection,
    student_code: str,
    answers: dict[str, str],
    exercises: list[dict[str, Any]],
    mastery_before: dict[int, float],
    mastery_after: dict[int, float],
    recommended_next: str | None = None,
) -> int:
    """Write diagnostic submissions using the existing tutor event schema."""
    exercises_by_id = {exercise["id"]: exercise for exercise in exercises}
    for exercise_id, answer in answers.items():
        exercise = exercises_by_id[exercise_id]
        topic = exercise["topic"]
        diagnosis = diagnose(exercise, answer)
        log_event(
            conn,
            {
                "student_code": student_code,
                "exercise_id": exercise_id,
                "topic": topic,
                "answer": answer,
                "status": diagnosis["status"],
                "category": diagnosis["category"],
                "subtype": diagnosis["subtype"],
                "mastery_before": mastery_before[topic],
                "mastery_after": mastery_after[topic],
                "expected_success": expected_success(
                    mastery_before[topic],
                    exercise["difficulty"],
                ),
                "recommended_next": recommended_next,
                "mode": "diagnostic",
            },
        )
    return len(answers)
