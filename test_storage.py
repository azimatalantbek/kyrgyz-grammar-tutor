"""Tests for SQLite persistence and event export."""
import csv
import sqlite3
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from error_diagnosis import load_exercises
from graph import TOPICS
from interactive_demo import process_answer, run_demo, run_interactive
from storage import (
    export_csv,
    init_db,
    load_mastery,
    load_practice_state,
    load_student_mode,
    log_event,
    save_student_mode,
)


def _event(student_code: str = "DEMO-101") -> dict:
    """Build one synthetic event for storage tests."""
    return {
        "student_code": student_code,
        "exercise_id": "T4_E001",
        "topic": 4,
        "answer": "Бул кыз абдан сулу.",
        "status": "incorrect",
        "category": "orthography",
        "subtype": "long_vowels",
        "mastery_before": 0.3,
        "mastery_after": 0.175,
        "expected_success": 0.5,
        "recommended_next": "T3_E001",
        "mode": "adaptive",
    }


def test_every_answered_exercise_is_logged(tmp_path):
    """Five answered exercises produce five database events."""
    conn = init_db(tmp_path / "tutor.db")
    exercises = load_exercises()
    mastery = {topic: 0.3 for topic in TOPICS}
    history = []
    answer_counts = {topic: 0 for topic in TOPICS}
    seen = set()

    for exercise in exercises[:5]:
        processed = process_answer(
            exercise,
            exercise["accepted_answers"][0],
            mastery,
            history,
            answer_counts,
            seen,
        )
        diagnosis = processed["diagnosis"]
        log_event(
            conn,
            {
                "student_code": "DEMO-102",
                "exercise_id": exercise["id"],
                "topic": exercise["topic"],
                "answer": exercise["accepted_answers"][0],
                "status": diagnosis["status"],
                "category": diagnosis["category"],
                "subtype": diagnosis["subtype"],
                "mastery_before": processed["mastery_before"],
                "mastery_after": processed["mastery_after"],
                "expected_success": processed["expected_success"],
                "recommended_next": None,
                "mode": "adaptive",
            },
        )

    count = conn.execute("SELECT COUNT(*) FROM events").fetchone()[0]
    assert count == 5
    conn.close()


def test_csv_round_trips_cyrillic(tmp_path):
    """CSV export retains Kyrgyz text and reports the written row count."""
    conn = init_db(tmp_path / "tutor.db")
    event = _event()
    event["answer"] = "Бишкекке эртең барабыз."
    event["category"] = "пунктуация"
    event_id = log_event(conn, event)
    out_path = tmp_path / "events.csv"

    count = export_csv(conn, out_path)

    assert event_id == 1
    assert count == 1
    with out_path.open("r", encoding="utf-8", newline="") as csv_file:
        rows = list(csv.DictReader(csv_file))
    assert rows[0]["answer"] == "Бишкекке эртең барабыз."
    assert rows[0]["category"] == "пунктуация"
    conn.close()


def test_load_mastery_defaults_and_restores_latest_topic_value(tmp_path):
    """Untested topics stay 0.3 and logged mastery is restored."""
    conn = init_db(tmp_path / "tutor.db")
    event = _event()
    event["mastery_after"] = 0.73
    log_event(conn, event)

    mastery = load_mastery(conn, "DEMO-101")

    assert mastery[4] == 0.73
    assert all(mastery[topic] == 0.3 for topic in TOPICS if topic != 4)
    conn.close()


def test_load_practice_state_restores_only_practice_events(tmp_path):
    conn = init_db(tmp_path / "practice-state.db")
    correct = _event("DEMO-STATE")
    correct["exercise_id"] = "T4_E001"
    correct["status"] = "correct"
    unclassified = _event("DEMO-STATE")
    unclassified["exercise_id"] = "T4_E002"
    unclassified["status"] = "unclassified"
    diagnostic = _event("DEMO-STATE")
    diagnostic["exercise_id"] = "T4_E003"
    diagnostic["mode"] = "diagnostic"
    for event in (correct, unclassified, diagnostic):
        log_event(conn, event)

    history, answer_counts, seen = load_practice_state(conn, "DEMO-STATE")

    assert history == [(4, 1)]
    assert answer_counts[4] == 1
    assert seen == {"T4_E001", "T4_E002"}
    conn.close()


def test_database_stores_no_names(tmp_path):
    """The anonymous student table stores codes only."""
    conn = init_db(tmp_path / "tutor.db")
    log_event(conn, _event("S-7K3Q"))

    student_columns = [
        row[1]
        for row in conn.execute("PRAGMA table_info(students)").fetchall()
    ]
    event_columns = [
        row[1]
        for row in conn.execute("PRAGMA table_info(events)").fetchall()
    ]
    assert student_columns == ["code", "mode"]
    assert event_columns == [
        "id", "ts", "student_code", "exercise_id", "topic", "answer",
        "status", "category", "subtype", "mastery_before", "mastery_after",
        "expected_success", "recommended_next", "mode",
    ]
    assert conn.execute(
        "SELECT code FROM students"
    ).fetchone()[0] == "S-7K3Q"
    conn.close()


def test_existing_students_table_gets_adaptive_mode_migration(tmp_path):
    database_path = tmp_path / "legacy.db"
    legacy = sqlite3.connect(database_path)
    legacy.execute("CREATE TABLE students (code TEXT PRIMARY KEY)")
    legacy.execute("INSERT INTO students(code) VALUES ('DEMO-OLD')")
    legacy.commit()
    legacy.close()

    conn = init_db(database_path)

    assert load_student_mode(conn, "DEMO-OLD") == "adaptive"
    assert [
        row[1] for row in conn.execute("PRAGMA table_info(students)").fetchall()
    ] == ["code", "mode"]
    conn.close()


def test_student_mode_is_saved_per_student(tmp_path):
    database_path = tmp_path / "modes.db"
    conn = init_db(database_path)

    save_student_mode(conn, "DEMO-FIXED", "fixed")
    conn.close()

    conn = init_db(database_path)
    assert load_student_mode(conn, "DEMO-FIXED") == "fixed"
    assert load_student_mode(conn, "DEMO-ADAPTIVE") == "adaptive"
    conn.close()


def test_adaptive_and_fixed_events_use_the_same_log_columns(tmp_path):
    conn = init_db(tmp_path / "modes.db")
    for mode in ("adaptive", "fixed"):
        event = _event(f"DEMO-{mode.upper()}")
        event["mode"] = mode
        log_event(conn, event)

    columns = [
        row[1] for row in conn.execute("PRAGMA table_info(events)").fetchall()
    ]
    modes = [
        row[0]
        for row in conn.execute(
            "SELECT mode FROM events ORDER BY id"
        ).fetchall()
    ]

    assert columns == [
        "id", "ts", "student_code", "exercise_id", "topic", "answer",
        "status", "category", "subtype", "mastery_before", "mastery_after",
        "expected_success", "recommended_next", "mode",
    ]
    assert modes == ["adaptive", "fixed"]
    conn.close()


def test_connection_can_log_from_a_streamlit_rerun_thread(tmp_path: Path) -> None:
    """The dashboard can reuse its SQLite connection from a later script thread."""
    conn = init_db(tmp_path / "threaded.db")

    with ThreadPoolExecutor(max_workers=1) as executor:
        event_id = executor.submit(log_event, conn, _event()).result()

    assert event_id == 1
    assert conn.execute("SELECT COUNT(*) FROM events").fetchone()[0] == 1
    conn.close()


def test_terminal_demo_persists_every_answer(tmp_path):
    """The --demo logging path writes all four synthetic answers."""
    database_path = tmp_path / "demo.db"

    run_demo(load_exercises(), log_db=str(database_path))

    conn = sqlite3.connect(database_path)
    rows = conn.execute(
        "SELECT student_code, status FROM events ORDER BY id"
    ).fetchall()
    conn.close()
    assert rows == [
        ("DEMO-001", "incorrect"),
        ("DEMO-001", "correct"),
        ("DEMO-001", "correct"),
        ("DEMO-001", "unclassified"),
    ]


def test_interactive_tutor_persists_answer_when_enabled(tmp_path):
    """The interactive logging path records the submitted response."""
    database_path = tmp_path / "interactive.db"
    responses = iter(["Бишкекке эртең барабыз.", "жок"])

    run_interactive(
        load_exercises(),
        input_fn=lambda _: next(responses),
        log_db=str(database_path),
    )

    conn = sqlite3.connect(database_path)
    row = conn.execute(
        "SELECT student_code, exercise_id, answer, status FROM events"
    ).fetchone()
    conn.close()
    assert row == (
        "DEMO-001",
        "T3_E001",
        "Бишкекке эртең барабыз.",
        "correct",
    )
