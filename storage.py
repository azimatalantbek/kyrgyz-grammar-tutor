"""SQLite persistence helpers for anonymous tutor event logging."""
import csv
import sqlite3
from io import StringIO
from pathlib import Path
from typing import Any

from graph import TOPICS


def init_db(path: str | Path = "tutor.db") -> sqlite3.Connection:
    """Create the tutor tables and return a connection reusable across reruns."""
    conn = sqlite3.connect(str(Path(path)), check_same_thread=False)
    conn.execute("PRAGMA foreign_keys = ON")
    conn.executescript(
        """
        CREATE TABLE IF NOT EXISTS students (
            code TEXT PRIMARY KEY,
            mode TEXT NOT NULL DEFAULT 'adaptive'
        );

        CREATE TABLE IF NOT EXISTS events (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            ts TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
            student_code TEXT NOT NULL,
            exercise_id TEXT NOT NULL,
            topic INTEGER NOT NULL,
            answer TEXT NOT NULL,
            status TEXT NOT NULL,
            category TEXT,
            subtype TEXT,
            mastery_before REAL NOT NULL,
            mastery_after REAL NOT NULL,
            expected_success REAL NOT NULL,
            recommended_next TEXT,
            mode TEXT NOT NULL,
            FOREIGN KEY (student_code) REFERENCES students(code)
        );

        CREATE INDEX IF NOT EXISTS idx_events_student
            ON events(student_code);
        CREATE INDEX IF NOT EXISTS idx_events_topic
            ON events(student_code, topic);
        """
    )
    student_columns = {
        row[1] for row in conn.execute("PRAGMA table_info(students)").fetchall()
    }
    if "mode" not in student_columns:
        conn.execute(
            "ALTER TABLE students "
            "ADD COLUMN mode TEXT NOT NULL DEFAULT 'adaptive'"
        )
    conn.commit()
    return conn


def load_student_mode(
    conn: sqlite3.Connection,
    student_code: str,
) -> str:
    """Load a student's saved exercise mode, defaulting to adaptive."""
    row = conn.execute(
        "SELECT mode FROM students WHERE code = ?",
        (student_code,),
    ).fetchone()
    if row is None:
        return "adaptive"
    mode = row[0]
    if mode not in {"adaptive", "fixed"}:
        raise ValueError(f"invalid exercise mode stored for {student_code}: {mode}")
    return mode


def save_student_mode(
    conn: sqlite3.Connection,
    student_code: str,
    mode: str,
) -> None:
    """Persist a student's exercise mode."""
    if mode not in {"adaptive", "fixed"}:
        raise ValueError(f"unknown exercise mode: {mode}")
    conn.execute(
        "INSERT OR IGNORE INTO students(code) VALUES (?)",
        (student_code,),
    )
    conn.execute(
        "UPDATE students SET mode = ? WHERE code = ?",
        (mode, student_code),
    )
    conn.commit()


def log_event(conn: sqlite3.Connection, event: dict[str, Any]) -> int:
    """Insert one event and return its generated database ID."""
    required = {
        "student_code", "exercise_id", "topic", "answer", "status",
        "category", "subtype", "mastery_before", "mastery_after",
        "expected_success", "recommended_next", "mode",
    }
    missing = required.difference(event)
    if missing:
        raise ValueError(f"event missing fields: {sorted(missing)}")
    conn.execute(
        "INSERT OR IGNORE INTO students(code) VALUES (?)",
        (event["student_code"],),
    )
    cursor = conn.execute(
        """
        INSERT INTO events (
            student_code, exercise_id, topic, answer, status, category,
            subtype, mastery_before, mastery_after, expected_success,
            recommended_next, mode
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (
            event["student_code"],
            event["exercise_id"],
            event["topic"],
            event["answer"],
            event["status"],
            event["category"],
            event["subtype"],
            event["mastery_before"],
            event["mastery_after"],
            event["expected_success"],
            event["recommended_next"],
            event["mode"],
        ),
    )
    conn.commit()
    return int(cursor.lastrowid)


def load_mastery(
    conn: sqlite3.Connection,
    student_code: str,
) -> dict[int, float]:
    """Load each topic's latest event mastery, defaulting to 0.3."""
    mastery = {topic: 0.3 for topic in TOPICS}
    rows = conn.execute(
        """
        SELECT topic, mastery_after
        FROM events
        WHERE student_code = ?
          AND id = (
              SELECT MAX(latest.id)
              FROM events AS latest
              WHERE latest.student_code = events.student_code
                AND latest.topic = events.topic
          )
        """,
        (student_code,),
    ).fetchall()
    for topic, mastery_after in rows:
        if topic in mastery:
            mastery[topic] = float(mastery_after)
    return mastery


def load_practice_state(
    conn: sqlite3.Connection,
    student_code: str,
) -> tuple[list[tuple[int, int]], dict[int, int], set[str]]:
    """Restore practice history, answer counts, and seen IDs from events."""
    history: list[tuple[int, int]] = []
    answer_counts = {topic: 0 for topic in TOPICS}
    seen: set[str] = set()
    rows = conn.execute(
        """
        SELECT topic, exercise_id, status
        FROM events
        WHERE student_code = ?
          AND mode IN ('adaptive', 'fixed')
        ORDER BY id
        """,
        (student_code,),
    ).fetchall()
    for topic, exercise_id, status in rows:
        if topic not in TOPICS:
            continue
        seen.add(exercise_id)
        if status in {"correct", "incorrect"}:
            response = 1 if status == "correct" else 0
            history.append((topic, response))
            answer_counts[topic] += 1
    return history, answer_counts, seen


def export_csv_content(conn: sqlite3.Connection) -> tuple[bytes, int]:
    """Serialize all event rows to UTF-8 CSV and return content and row count."""
    columns = [
        "id", "ts", "student_code", "exercise_id", "topic", "answer",
        "status", "category", "subtype", "mastery_before", "mastery_after",
        "expected_success", "recommended_next", "mode",
    ]
    rows = conn.execute(
        f"SELECT {', '.join(columns)} FROM events ORDER BY id"
    ).fetchall()
    buffer = StringIO(newline="")
    writer = csv.writer(buffer)
    writer.writerow(columns)
    writer.writerows(rows)
    return buffer.getvalue().encode("utf-8"), len(rows)


def export_csv(conn: sqlite3.Connection, out_path: str | Path) -> int:
    """Write all event rows to UTF-8 CSV and return the row count."""
    content, row_count = export_csv_content(conn)
    path = Path(out_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(content)
    return row_count
