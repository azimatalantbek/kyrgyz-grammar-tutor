from typing import Any

import pytest

from error_diagnosis import diagnose, load_exercises, normalize_answer
from graph import TOPICS


@pytest.fixture(scope="module")
def exercises():
    return {exercise["id"]: exercise for exercise in load_exercises()}


def test_demo_bank_contains_twenty_three_pending_author_created_exercises(exercises):
    assert len(exercises) == 23
    assert all(
        exercise["source"] == "Author-created demonstration exercise"
        and exercise["validation_status"] == "pending_teacher_review"
        for exercise in exercises.values()
    )
    assert {exercise["topic"] for exercise in exercises.values()} == set(TOPICS)
    assert {exercise["category"] for exercise in exercises.values()} == {
        "orthography",
        "punctuation",
        "morphology",
        "syntax_style",
        "lexical_choice",
    }
    assert sum(exercise["topic"] in {3, 4, 8} for exercise in exercises.values()) >= 7


def test_correct_answer_and_accepted_alternative(exercises):
    exercise = exercises["T8_E002"]
    first = diagnose(exercise, exercise["accepted_answers"][0])
    alternative = diagnose(exercise, exercise["accepted_answers"][1])

    assert first["status"] == "correct"
    assert first["accepted_answer"] == exercise["accepted_answers"][0]
    assert alternative["status"] == "correct"
    assert alternative["accepted_answer"] == exercise["accepted_answers"][1]
    assert first["matched_rule_id"] is None


@pytest.mark.parametrize(
    ("exercise_id", "answer", "category", "subtype"),
    [
        ("T4_E001", "Бул кыз абдан сулу.", "orthography", "long_vowels"),
        (
            "T5_E001",
            "Күн суук болду бирок балдар сыртка чыкты.",
            "punctuation",
            "complex_sentence_birok",
        ),
        (
            "T8_E001",
            "Мен досум бардым.",
            "morphology",
            "case_and_possessive_suffixes",
        ),
    ],
)
def test_known_errors_match_only_their_explicit_rule(
    exercises, exercise_id, answer, category, subtype
):
    result = diagnose(exercises[exercise_id], answer)

    assert result["status"] == "incorrect"
    assert result["category"] == category
    assert result["subtype"] == subtype
    assert result["matched_rule_id"] == f"{exercise_id}_R1"
    assert result["accepted_answer"] == exercises[exercise_id]["accepted_answers"][0]
    assert result["explanation"]


def test_unknown_answer_is_unclassified_without_expected_category(exercises):
    result = diagnose(exercises["T4_E001"], "Бул сүйлөм башкача түзүлдү.")

    assert result["status"] == "unclassified"
    assert result["category"] is None
    assert result["subtype"] is None
    assert result["matched_rule_id"] is None
    assert "мугалимдин кароосу керек" in result["explanation"]


def test_normalization_preserves_kyrgyz_unicode_and_only_strips_edges():
    answer = "  ӨҢҮөңү  "
    assert normalize_answer(answer) == "ӨҢҮөңү"


@pytest.mark.parametrize(
    "answer",
    ["Мен бир аз  күттүм.", "Мен бир аз\tкүттүм."],
)
def test_internal_spaces_and_tabs_match_accepted_answer(
    exercises: dict[str, dict[str, Any]],
    answer: str,
) -> None:
    """Runs of spaces or tabs match the same accepted sentence."""
    assert diagnose(exercises["T1_E001"], answer)["status"] == "correct"


def test_internal_word_spacing_remains_significant(
    exercises: dict[str, dict[str, Any]],
) -> None:
    """Collapsing whitespace does not join separate words."""
    exercise = exercises["T1_E001"]
    answer = "Мен бираз күттүм."
    accepted = exercise["accepted_answers"][0]

    assert normalize_answer(answer) != normalize_answer(accepted)
    assert diagnose(exercise, answer)["status"] == "incorrect"


def test_missing_hyphen_remains_significant(
    exercises: dict[str, dict[str, Any]],
) -> None:
    """Whitespace normalization never removes a significant hyphen."""
    exercise = exercises["T2_E001"]
    answer = "Бала чака короодо ойноп жүрөт."
    accepted = exercise["accepted_answers"][0]

    assert normalize_answer(answer) != normalize_answer(accepted)
    assert diagnose(exercise, answer)["status"] == "incorrect"


def test_punctuation_and_capitalization_remain_significant(exercises):
    exercise = exercises["T3_E001"]
    assert diagnose(exercise, "Бишкекке эртең барабыз.")["status"] == "correct"
    assert diagnose(exercise, "бишкекке эртең барабыз.")["status"] == "incorrect"
    assert diagnose(exercise, "Бишкекке эртең барабыз")["status"] == "unclassified"


def test_unicode_composition_is_normalized(exercises):
    exercise = exercises["T4_E001"]
    decomposed = "  Бул кыз абдан сулуу.  "
    assert diagnose(exercise, decomposed)["status"] == "correct"
