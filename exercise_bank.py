"""Safe exercise-bank validation, reporting, CSV import, and editing tools."""
import csv
import json
import os
import re
import shutil
import tempfile
from datetime import datetime
from pathlib import Path
from typing import Any

import pandas as pd

from error_diagnosis import (
    CATEGORIES,
    DIFFICULTIES,
    load_exercises,
    validate_exercises,
)
from graph import TOPICS

BANK_PATH = Path(__file__).with_name("demo_exercises.json")
BANK_TARGET = 400
_REQUIRED_CSV_COLUMNS = {
    "topic",
    "difficulty",
    "category",
    "subtype",
    "instruction",
    "accepted_answers",
    "known_errors",
    "explanation",
    "source",
}
_OPTIONAL_CSV_COLUMNS = {"choices", "sentence", "question"}
_CSV_TEMPLATE = (
    "topic,difficulty,category,subtype,instruction,sentence,question,choices,"
    "accepted_answers,known_errors,explanation,source\n"
)


def validate_bank(path: str | Path) -> list[str]:
    """Return all validation errors for a JSON exercise bank."""
    try:
        content = json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as error:
        return [f"could not read exercise bank: {error}"]
    return validate_exercises(content)


def coverage_report(path: str | Path) -> pd.DataFrame:
    """Count bank items by topic, difficulty, and error category."""
    exercises = load_exercises(path)
    rows: list[dict[str, Any]] = []
    for topic in sorted(TOPICS):
        rows.append({
            "section": "topic",
            "label": f"T{topic}",
            "count": sum(item["topic"] == topic for item in exercises),
            "target": None,
            "gap": None,
        })
    for difficulty in sorted(DIFFICULTIES):
        rows.append({
            "section": "difficulty",
            "label": f"{difficulty:.1f}",
            "count": sum(
                item["difficulty"] == difficulty for item in exercises
            ),
            "target": None,
            "gap": None,
        })
    for category in sorted(CATEGORIES):
        rows.append({
            "section": "category",
            "label": category,
            "count": sum(item["category"] == category for item in exercises),
            "target": None,
            "gap": None,
        })
    rows.extend([
        {
            "section": "summary",
            "label": "total",
            "count": len(exercises),
            "target": BANK_TARGET,
            "gap": BANK_TARGET - len(exercises),
        },
        {
            "section": "summary",
            "label": "pending_teacher_review",
            "count": sum(
                item["validation_status"] == "pending_teacher_review"
                for item in exercises
            ),
            "target": None,
            "gap": None,
        },
    ])
    return pd.DataFrame(
        rows,
        columns=["section", "label", "count", "target", "gap"],
    )


def _read_bank(path: str | Path) -> list[dict[str, Any]]:
    bank_path = Path(path)
    if not bank_path.exists():
        return []
    return load_exercises(bank_path)


def _backup_existing_bank(path: Path) -> None:
    if not path.exists():
        return
    backup_dir = path.parent / "backup"
    backup_dir.mkdir(parents=True, exist_ok=True)
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S_%f")
    backup_path = backup_dir / f"{path.stem}_{timestamp}{path.suffix}"
    shutil.copy2(path, backup_path)


def save_bank(
    exercises: list[dict[str, Any]],
    path: str | Path = BANK_PATH,
) -> None:
    """Validate, back up, and atomically replace an exercise bank."""
    errors = validate_exercises(exercises)
    if errors:
        raise ValueError("; ".join(errors))

    bank_path = Path(path)
    bank_path.parent.mkdir(parents=True, exist_ok=True)
    _backup_existing_bank(bank_path)
    temporary_path: Path | None = None
    try:
        with tempfile.NamedTemporaryFile(
            mode="w",
            encoding="utf-8",
            dir=bank_path.parent,
            prefix=".exercise-bank-",
            suffix=".tmp",
            delete=False,
        ) as temporary_file:
            temporary_path = Path(temporary_file.name)
            json.dump(exercises, temporary_file, ensure_ascii=False, indent=2)
            temporary_file.write("\n")
            temporary_file.flush()
            os.fsync(temporary_file.fileno())
        os.replace(temporary_path, bank_path)
    finally:
        if temporary_path is not None and temporary_path.exists():
            temporary_path.unlink()


def add_exercise(
    exercise: dict[str, Any],
    path: str | Path = BANK_PATH,
) -> dict[str, Any]:
    """Add one exercise after validating and backing up the bank."""
    exercises = _read_bank(path)
    exercises.append(exercise)
    save_bank(exercises, path)
    return exercise


def edit_exercise(
    exercise_id: str,
    updates: dict[str, Any],
    path: str | Path = BANK_PATH,
) -> dict[str, Any]:
    """Edit one exercise while preserving its ID."""
    if "id" in updates and updates["id"] != exercise_id:
        raise ValueError("exercise id cannot be changed while editing")
    exercises = _read_bank(path)
    for index, exercise in enumerate(exercises):
        if exercise["id"] == exercise_id:
            updated = {**exercise, **updates}
            if updated == exercise:
                return exercise
            exercises[index] = updated
            save_bank(exercises, path)
            return updated
    raise KeyError(f"unknown exercise id: {exercise_id}")


def remove_exercise(
    exercise_id: str,
    path: str | Path = BANK_PATH,
    *,
    confirm: bool = False,
) -> dict[str, Any]:
    """Remove an exercise only when the caller explicitly confirms."""
    if not confirm:
        raise ValueError("removal requires confirm=True")
    exercises = _read_bank(path)
    for index, exercise in enumerate(exercises):
        if exercise["id"] == exercise_id:
            removed = exercises.pop(index)
            save_bank(exercises, path)
            return removed
    raise KeyError(f"unknown exercise id: {exercise_id}")


def _cell(row: dict[str, str | None], column: str) -> str:
    return (row.get(column) or "").strip()


def _pipe_values(value: str) -> list[str]:
    return [part.strip() for part in value.split("|") if part.strip()]


def _next_exercise_id(
    topic: int,
    exercises: list[dict[str, Any]],
) -> str:
    prefix = f"T{topic}_E"
    existing_numbers = []
    for exercise in exercises:
        match = re.fullmatch(rf"{re.escape(prefix)}(\d+)", str(exercise["id"]))
        if match:
            existing_numbers.append(int(match.group(1)))
    return f"{prefix}{max(existing_numbers, default=0) + 1:03d}"


def check_csv_columns(fieldnames: list[str] | None) -> None:
    """Reject missing, duplicate, or unsupported exercise CSV columns."""
    if not fieldnames:
        raise ValueError("CSV file must include a header row")
    if len(fieldnames) != len(set(fieldnames)):
        raise ValueError("CSV contains duplicate column names")
    columns = set(fieldnames)
    missing = _REQUIRED_CSV_COLUMNS - columns
    if missing:
        raise ValueError(f"CSV is missing columns: {sorted(missing)}")
    unexpected = columns - _REQUIRED_CSV_COLUMNS - _OPTIONAL_CSV_COLUMNS
    if unexpected:
        raise ValueError(f"CSV contains unsupported columns: {sorted(unexpected)}")
    if not {"sentence", "question"}.intersection(columns):
        raise ValueError("CSV needs a sentence or question column")


def import_csv(
    csv_path: str | Path,
    json_path: str | Path = BANK_PATH,
) -> dict[str, Any]:
    """Import valid CSV rows, rejecting invalid rows and preserving the bank."""
    exercises = _read_bank(json_path)
    added: list[dict[str, Any]] = []
    rejected: list[dict[str, Any]] = []

    with Path(csv_path).open(encoding="utf-8-sig", newline="") as csv_file:
        reader = csv.DictReader(csv_file)
        check_csv_columns(reader.fieldnames)
        for row_number, row in enumerate(reader, start=2):
            try:
                if None in row:
                    raise ValueError("CSV row contains unsupported extra values")
                topic = int(_cell(row, "topic"))
                exercise_id = _next_exercise_id(topic, exercises + added)
                known_errors = _pipe_values(_cell(row, "known_errors"))
                exercise: dict[str, Any] = {
                    "id": exercise_id,
                    "topic": topic,
                    "difficulty": float(_cell(row, "difficulty")),
                    "category": _cell(row, "category"),
                    "subtype": _cell(row, "subtype"),
                    "instruction": _cell(row, "instruction"),
                    "accepted_answers": _pipe_values(
                        _cell(row, "accepted_answers")
                    ),
                    "known_errors": known_errors,
                    "explanation": _cell(row, "explanation"),
                    "source": _cell(row, "source"),
                    "validation_status": "pending_teacher_review",
                    "diagnosis_rules": [{
                        "id": f"{exercise_id}_R1",
                        "answers": known_errors,
                    }],
                }
                for field in ("sentence", "question"):
                    value = _cell(row, field)
                    if value:
                        exercise[field] = value
                choices = _pipe_values(_cell(row, "choices"))
                if choices:
                    exercise["choices"] = choices

                errors = validate_exercises([exercise])
                if errors:
                    raise ValueError("; ".join(errors))
            except (TypeError, ValueError) as error:
                rejected.append({
                    "row": row_number,
                    "reason": str(error),
                })
                continue
            added.append(exercise)

    if added:
        save_bank(exercises + added, json_path)
    return {
        "rows_added": len(added),
        "rows_rejected": rejected,
        "added_exercises": added,
    }


def csv_template() -> str:
    """Return the header row for the teacher exercise import template."""
    return _CSV_TEMPLATE
