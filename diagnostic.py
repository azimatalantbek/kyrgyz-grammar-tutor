"""Diagnostic item selection and initial mastery estimation."""
import random
from typing import Any

from error_diagnosis import diagnose
from graph import TOPICS
from mastery import initial_mastery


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
