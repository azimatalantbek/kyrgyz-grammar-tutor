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

_CATEGORIES = {
    "orthography",
    "punctuation",
    "morphology",
    "syntax_style",
    "lexical_choice",
}
_DIFFICULTIES = {0.3, 0.5, 0.7}
UNCLASSIFIED_EXPLANATION = (
    "Бул жооп белгилүү эрежелерге дал келген жок; мугалимдин кароосу керек."
)


def normalize_answer(answer: str) -> str:
    """Normalize Unicode, trim ends, and collapse internal spaces and tabs."""
    if not isinstance(answer, str):
        raise TypeError("answer must be a string")
    normalized = unicodedata.normalize("NFC", answer.strip())
    return re.sub(r"[ \t]+", " ", normalized)


def load_exercises(path: str | Path | None = None) -> list[dict[str, Any]]:
    """Load and validate the demonstration exercise bank."""
    exercise_path = Path(path) if path is not None else Path(__file__).with_name(
        "demo_exercises.json"
    )
    exercises = json.loads(exercise_path.read_text(encoding="utf-8"))
    if not isinstance(exercises, list):
        raise ValueError("exercise bank must be a JSON list")

    exercise_ids: set[str] = set()
    rule_ids: set[str] = set()
    for exercise in exercises:
        if not isinstance(exercise, dict):
            raise ValueError("each exercise must be a JSON object")
        required = {
            "id", "topic", "difficulty", "category", "subtype", "instruction",
            "accepted_answers", "known_errors", "explanation", "source",
            "validation_status", "diagnosis_rules",
        }
        missing = required.difference(exercise)
        if missing:
            raise ValueError(f"{exercise.get('id', '<unknown>')} missing fields: {sorted(missing)}")
        if not (exercise.get("sentence") or exercise.get("question")):
            raise ValueError(f"{exercise['id']} needs a sentence or question")
        if exercise["id"] in exercise_ids:
            raise ValueError(f"duplicate exercise id: {exercise['id']}")
        exercise_ids.add(exercise["id"])
        if exercise["topic"] not in TOPICS:
            raise ValueError(f"{exercise['id']} has unknown topic: {exercise['topic']}")
        if exercise["difficulty"] not in _DIFFICULTIES:
            raise ValueError(f"{exercise['id']} has unsupported difficulty")
        if exercise["category"] not in _CATEGORIES:
            raise ValueError(f"{exercise['id']} has unsupported category")
        if exercise["source"] != "Author-created demonstration exercise":
            raise ValueError(f"{exercise['id']} must be marked author-created")
        if exercise["validation_status"] != "pending_teacher_review":
            raise ValueError(f"{exercise['id']} must be pending teacher review")
        if not exercise["accepted_answers"] or not exercise["known_errors"]:
            raise ValueError(f"{exercise['id']} needs accepted answers and known errors")

        known_errors = {normalize_answer(answer) for answer in exercise["known_errors"]}
        for rule in exercise["diagnosis_rules"]:
            if not isinstance(rule, dict) or not rule.get("id") or not rule.get("answers"):
                raise ValueError(f"{exercise['id']} contains an invalid diagnosis rule")
            if rule["id"] in rule_ids:
                raise ValueError(f"duplicate diagnosis rule id: {rule['id']}")
            rule_ids.add(rule["id"])
            if not {
                normalize_answer(answer) for answer in rule["answers"]
            }.issubset(known_errors):
                raise ValueError(f"{rule['id']} matches answers not listed as known errors")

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
