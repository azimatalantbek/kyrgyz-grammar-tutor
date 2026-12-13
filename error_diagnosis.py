"""Exercise-specific answer matching for the offline Kyrgyz grammar prototype.

This is a limited exact-answer ruleset, not a general-purpose Kyrgyz grammar
checker. Unmatched answers remain unclassified for teacher review.
"""
import json
import re
import unicodedata
from pathlib import Path
from typing import Any, Mapping

from graph import TOPICS

CATEGORIES = {
    "orthography",
    "punctuation",
    "morphology",
    "syntax_style",
    "lexical_choice",
}
DIFFICULTIES = {0.3, 0.5, 0.7}
ALLOWED_SOURCES = {
    "Author-created demonstration exercise",
    "Teacher-provided",
    "Textbook-adapted",
}
UNCLASSIFIED_EXPLANATION = (
    "Бул жооп белгилүү эрежелерге дал келген жок; мугалимдин кароосу керек."
)


def normalize_answer(answer: str) -> str:
    """Normalize Unicode, trim ends, and collapse internal spaces and tabs."""
    if not isinstance(answer, str):
        raise TypeError("answer must be a string")
    normalized = unicodedata.normalize("NFC", answer.strip())
    return re.sub(r"[ \t]+", " ", normalized)


def validate_exercises(exercises: Any) -> list[str]:
    """Return all schema and reference errors found in an exercise bank."""
    if not isinstance(exercises, list):
        return ["exercise bank must be a JSON list"]

    errors: list[str] = []
    exercise_ids: set[str] = set()
    rule_ids: set[str] = set()
    for exercise in exercises:
        if not isinstance(exercise, dict):
            errors.append("each exercise must be a JSON object")
            continue
        required = {
            "id", "topic", "difficulty", "category", "subtype", "instruction",
            "accepted_answers", "known_errors", "explanation", "source",
            "validation_status", "diagnosis_rules",
        }
        missing = required.difference(exercise)
        if missing:
            errors.append(
                f"{exercise.get('id', '<unknown>')} missing fields: {sorted(missing)}"
            )
        if not (exercise.get("sentence") or exercise.get("question")):
            errors.append(
                f"{exercise.get('id', '<unknown>')} needs a sentence or question"
            )

        exercise_id = exercise.get("id", "<unknown>")
        try:
            if exercise_id in exercise_ids:
                errors.append(f"duplicate exercise id: {exercise_id}")
            exercise_ids.add(exercise_id)
        except TypeError:
            errors.append(f"{exercise_id} has an invalid exercise id")

        topic = exercise.get("topic")
        try:
            if topic not in TOPICS:
                errors.append(f"{exercise_id} has unknown topic: {topic}")
        except TypeError:
            errors.append(f"{exercise_id} has unknown topic: {topic}")

        difficulty = exercise.get("difficulty")
        try:
            if difficulty not in DIFFICULTIES:
                errors.append(f"{exercise_id} has unsupported difficulty")
        except TypeError:
            errors.append(f"{exercise_id} has unsupported difficulty")

        category = exercise.get("category")
        try:
            if category not in CATEGORIES:
                errors.append(f"{exercise_id} has unsupported category")
        except TypeError:
            errors.append(f"{exercise_id} has unsupported category")

        try:
            if exercise.get("source") not in ALLOWED_SOURCES:
                errors.append(f"{exercise_id} has unsupported source")
        except TypeError:
            errors.append(f"{exercise_id} has unsupported source")
        if exercise.get("validation_status") != "pending_teacher_review":
            errors.append(f"{exercise_id} must be pending teacher review")
        if not exercise.get("accepted_answers"):
            errors.append(f"{exercise_id} needs accepted answers")
        if not exercise.get("known_errors"):
            errors.append(f"{exercise_id} needs known errors")

        try:
            known_errors = {
                normalize_answer(answer)
                for answer in exercise.get("known_errors", [])
            }
        except (TypeError, ValueError):
            errors.append(f"{exercise_id} contains an invalid known error")
            known_errors = set()

        rules = exercise.get("diagnosis_rules", [])
        if not isinstance(rules, list):
            errors.append(f"{exercise_id} contains invalid diagnosis rules")
            continue
        for rule in rules:
            if not isinstance(rule, dict) or not rule.get("id") or not rule.get("answers"):
                errors.append(f"{exercise_id} contains an invalid diagnosis rule")
                continue
            rule_id = rule["id"]
            try:
                if rule_id in rule_ids:
                    errors.append(f"duplicate diagnosis rule id: {rule_id}")
                rule_ids.add(rule_id)
            except TypeError:
                errors.append(f"{exercise_id} contains an invalid diagnosis rule id")
                continue
            try:
                rule_answers = {
                    normalize_answer(answer) for answer in rule["answers"]
                }
            except (TypeError, ValueError):
                errors.append(f"{rule_id} contains an invalid answer")
                continue
            if not rule_answers.issubset(known_errors):
                errors.append(
                    f"{rule_id} matches answers not listed as known errors"
                )

    return errors


def load_exercises(path: str | Path | None = None) -> list[dict[str, Any]]:
    """Load and validate the demonstration exercise bank."""
    exercise_path = Path(path) if path is not None else Path(__file__).with_name(
        "demo_exercises.json"
    )
    exercises = json.loads(exercise_path.read_text(encoding="utf-8"))
    errors = validate_exercises(exercises)
    if errors:
        raise ValueError(errors[0])

    return exercises


def diagnose(exercise: Mapping[str, Any], answer: str) -> dict[str, str | None]:
    """Match an answer to accepted answers or explicit exercise-specific rules."""
    normalized_answer = normalize_answer(answer)
    for accepted in exercise["accepted_answers"]:
        if normalized_answer == normalize_answer(accepted):
            return {
                "status": "correct",
                "category": None,
                "subtype": None,
                "explanation": "Жооп туура.",
                "accepted_answer": accepted,
                "matched_rule_id": None,
            }

    known_errors = {
        normalize_answer(known_error) for known_error in exercise["known_errors"]
    }
    if normalized_answer in known_errors:
        for rule in exercise["diagnosis_rules"]:
            if any(
                normalized_answer == normalize_answer(rule_answer)
                for rule_answer in rule["answers"]
            ):
                return {
                    "status": "incorrect",
                    "category": exercise["category"],
                    "subtype": exercise["subtype"],
                    "explanation": exercise["explanation"],
                    "accepted_answer": exercise["accepted_answers"][0],
                    "matched_rule_id": rule["id"],
                }

    return {
        "status": "unclassified",
        "category": None,
        "subtype": None,
        "explanation": UNCLASSIFIED_EXPLANATION,
        "accepted_answer": None,
        "matched_rule_id": None,
    }
