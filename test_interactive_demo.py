import sqlite3
import sys
from pathlib import Path

import pytest

import interactive_demo
from diagnostic import select_diagnostic_items
from error_diagnosis import load_exercises
from graph import TOPICS, unlocked_topics
from interactive_demo import (
    build_exercise_bank,
    exercise_instruction,
    initial_student_mastery,
    main,
    process_answer,
    run_interactive,
    run_interactive_diagnostic,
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


def test_interactive_diagnostic_accepts_scripted_answers(
    capsys: pytest.CaptureFixture[str],
) -> None:
    """The terminal diagnostic reports smoothed estimates for answered topics."""
    exercises = load_exercises()
    items = select_diagnostic_items(exercises)
    responses = iter(item["accepted_answers"][0] for item in items)

    mastery = run_interactive_diagnostic(
        exercises,
        input_fn=lambda _: next(responses),
    )

    assert all(mastery[topic] == 2 / 3 for topic in TOPICS)
    assert "KYRGYZ GRAMMAR TUTOR — DIAGNOSTIC" in capsys.readouterr().out


def test_interactive_diagnostic_skips_blank_answers(
    capsys: pytest.CaptureFixture[str],
) -> None:
    """Blank terminal responses leave their topics at the untested prior."""
    exercises = load_exercises()
    items = select_diagnostic_items(exercises)
    responses = iter([items[0]["accepted_answers"][0], *("" for _ in items[1:])])

    mastery = run_interactive_diagnostic(
        exercises,
        input_fn=lambda _: next(responses),
    )

    assert mastery[items[0]["topic"]] == 2 / 3
    assert all(
        mastery[item["topic"]] == 0.3
        for item in items[1:]
    )
    assert "Skipped; this item is not included" in capsys.readouterr().out


def test_main_routes_diagnostic_flag_to_terminal_test(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The CLI diagnostic flag starts the diagnostic workflow."""
    calls: list[tuple[list[dict[str, str]], str | None]] = []
    monkeypatch.setattr(sys, "argv", ["interactive_demo.py", "--diagnostic"])
    monkeypatch.setattr(interactive_demo, "load_exercises", lambda: [])
    monkeypatch.setattr(
        interactive_demo,
        "run_interactive_diagnostic",
        lambda exercises, log_db=None: calls.append((exercises, log_db)),
    )

    main()

    assert calls == [([], None)]


def test_main_passes_database_logging_to_diagnostic(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    """The CLI forwards the optional database path to diagnostic mode."""
    database_path = tmp_path / "diagnostic.db"
    calls: list[tuple[list[dict[str, str]], str | None]] = []
    monkeypatch.setattr(
        sys,
        "argv",
        [
            "interactive_demo.py",
            "--diagnostic",
            "--log-db",
            str(database_path),
        ],
    )
    monkeypatch.setattr(interactive_demo, "load_exercises", lambda: [])
    monkeypatch.setattr(
        interactive_demo,
        "run_interactive_diagnostic",
        lambda exercises, log_db=None: calls.append((exercises, log_db)),
    )

    main()

    assert calls == [([], str(database_path))]


def test_diagnostic_events_are_logged_with_diagnostic_mode(tmp_path: Path) -> None:
    """Submitted diagnostic answers use the existing SQLite event schema."""
    exercises = load_exercises()
    items = select_diagnostic_items(exercises)
    responses = iter([
        items[0]["accepted_answers"][0],
        items[1]["known_errors"][0],
        "жооп эрежеге дал келбейт",
        *("" for _ in items[3:]),
    ])
    database_path = tmp_path / "diagnostic.db"

    run_interactive_diagnostic(
        exercises,
        input_fn=lambda _: next(responses),
        log_db=str(database_path),
    )

    with sqlite3.connect(database_path) as connection:
        rows = connection.execute(
            """
            SELECT student_code, exercise_id, status, mastery_before,
                   mastery_after, mode
            FROM events
            ORDER BY id
            """
        ).fetchall()

    assert [(row[1], row[2], row[5]) for row in rows] == [
        (items[0]["id"], "correct", "diagnostic"),
        (items[1]["id"], "incorrect", "diagnostic"),
        (items[2]["id"], "unclassified", "diagnostic"),
    ]
    assert all(row[0] == "DEMO-001" and row[3] == 0.3 for row in rows)
    assert rows[0][4] == 2 / 3
    assert rows[1][4] == rows[2][4] == 1 / 3


def test_sentence_correction_instruction_requests_full_sentence() -> None:
    """Sentence corrections ask for a full sentence, unlike choice items."""
    exercises = {
        exercise["id"]: exercise for exercise in load_exercises()
    }

    assert "Type the full corrected sentence." in exercise_instruction(
        exercises["T1_E001"]
    )
    assert "Type the full corrected sentence." not in exercise_instruction(
        exercises["T6_E001"]
    )
