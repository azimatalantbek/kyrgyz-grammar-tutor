import csv
import json
from pathlib import Path
from typing import Any

import pytest

import exercise_bank
from exercise_bank import (
    add_exercise,
    coverage_report,
    csv_template,
    edit_exercise,
    import_csv,
    remove_exercise,
    validate_bank,
)


def _exercise(
    exercise_id: str = "T1_E001",
    *,
    topic: int = 1,
    difficulty: float = 0.3,
    category: str = "orthography",
) -> dict[str, Any]:
    return {
        "id": exercise_id,
        "topic": topic,
        "difficulty": difficulty,
        "category": category,
        "subtype": "compound_word_spacing",
        "instruction": "Сүйлөмдү оңдоңуз.",
        "sentence": "Мен бираз күттүм.",
        "accepted_answers": ["Мен бир аз күттүм."],
        "known_errors": ["Мен бираз күттүм."],
        "explanation": "«Бир аз» өз-өзүнчө жазылат.",
        "source": "Author-created demonstration exercise",
        "validation_status": "pending_teacher_review",
        "diagnosis_rules": [{
            "id": f"{exercise_id}_R1",
            "answers": ["Мен бираз күттүм."],
        }],
    }


def _write_bank(path: Path, exercises: list[dict[str, Any]]) -> bytes:
    content = json.dumps(exercises, ensure_ascii=False, indent=2).encode("utf-8")
    path.write_bytes(content)
    return content


@pytest.mark.parametrize(
    ("bank", "message"),
    [
        ([_exercise(), _exercise()], "duplicate exercise id"),
        (
            [{key: value for key, value in _exercise().items() if key != "instruction"}],
            "missing fields",
        ),
        (
            [{**_exercise(), "accepted_answers": []}],
            "needs accepted answers",
        ),
        (
            [{**_exercise(), "known_errors": []}],
            "needs known errors",
        ),
        (
            [{**_exercise(), "topic": 99}],
            "unknown topic",
        ),
        (
            [{**_exercise(), "difficulty": 0.9}],
            "unsupported difficulty",
        ),
        (
            [{**_exercise(), "category": "student_data"}],
            "unsupported category",
        ),
        (
            [
                _exercise("T1_E001"),
                {
                    **_exercise("T1_E002"),
                    "diagnosis_rules": [{
                        "id": "T1_E001_R1",
                        "answers": ["Мен бираз күттүм."],
                    }],
                },
            ],
            "duplicate diagnosis rule id",
        ),
    ],
)
def test_validate_bank_reports_each_validation_problem(
    tmp_path: Path,
    bank: list[dict[str, Any]],
    message: str,
) -> None:
    path = tmp_path / "bank.json"
    _write_bank(path, bank)

    assert any(message in error for error in validate_bank(path))


@pytest.mark.parametrize(
    "source",
    [
        "Author-created demonstration exercise",
        "Teacher-provided",
        "Textbook-adapted",
    ],
)
def test_validate_bank_accepts_explicit_sources(source: str, tmp_path: Path) -> None:
    path = tmp_path / "bank.json"
    _write_bank(path, [{**_exercise(), "source": source}])

    assert validate_bank(path) == []


@pytest.mark.parametrize(
    ("exercise", "message"),
    [
        ({**_exercise(), "source": "unapproved"}, "unsupported source"),
        (
            {key: value for key, value in _exercise().items()
             if key != "validation_status"},
            "missing fields",
        ),
        (
            {**_exercise(), "validation_status": "teacher_approved"},
            "must be pending teacher review",
        ),
        (
            {key: value for key, value in _exercise().items()
             if key not in {"sentence", "question"}},
            "needs a sentence or question",
        ),
        (
            {
                **_exercise(),
                "diagnosis_rules": [{
                    "id": "T1_E001_R1",
                    "answers": ["not a known error"],
                }],
            },
            "not listed as known errors",
        ),
    ],
)
def test_validate_bank_preserves_existing_source_and_rule_checks(
    tmp_path: Path,
    exercise: dict[str, Any],
    message: str,
) -> None:
    path = tmp_path / "bank.json"
    _write_bank(path, [exercise])

    assert any(message in error for error in validate_bank(path))


def test_coverage_report_counts_topic_difficulty_category_and_target_gap(
    tmp_path: Path,
) -> None:
    path = tmp_path / "bank.json"
    exercises = [
        _exercise("T1_E001", topic=1, difficulty=0.3, category="orthography"),
        _exercise("T1_E002", topic=1, difficulty=0.5, category="punctuation"),
        _exercise("T3_E001", topic=3, difficulty=0.3, category="morphology"),
    ]
    _write_bank(path, exercises)

    report = coverage_report(path)

    def count(section: str, label: str) -> int:
        selected = report[
            (report["section"] == section) & (report["label"] == label)
        ]
        return int(selected.iloc[0]["count"])

    total = report[
        (report["section"] == "summary") & (report["label"] == "total")
    ].iloc[0]
    assert count("topic", "T1") == 2
    assert count("topic", "T3") == 1
    assert count("difficulty", "0.3") == 2
    assert count("difficulty", "0.5") == 1
    assert count("category", "orthography") == 1
    assert count("category", "punctuation") == 1
    assert total["count"] == 3
    assert total["target"] == 400
    assert total["gap"] == 397
    assert count("summary", "pending_teacher_review") == 3


def test_import_csv_adds_valid_rows_and_reports_invalid_rows(
    tmp_path: Path,
) -> None:
    bank_path = tmp_path / "demo_exercises.json"
    original = _write_bank(bank_path, [_exercise()])
    csv_path = tmp_path / "teacher.csv"
    headers = [
        "topic", "difficulty", "category", "subtype", "instruction",
        "sentence", "question", "choices", "accepted_answers",
        "known_errors", "explanation", "source",
    ]
    rows = [
        {
            "topic": "1",
            "difficulty": "0.5",
            "category": "orthography",
            "subtype": "compound_word_spacing",
            "instruction": "Сүйлөмдү оңдоңуз.",
            "sentence": "Мен бираз күттүм.",
            "question": "",
            "choices": "бир аз|бираз",
            "accepted_answers": "Мен бир аз күттүм.",
            "known_errors": "Мен бираз күттүм.",
            "explanation": "«Бир аз» өз-өзүнчө жазылат.",
            "source": "Teacher-provided",
        },
        {
            "topic": "99",
            "difficulty": "0.3",
            "category": "orthography",
            "subtype": "bad_topic",
            "instruction": "Тапшырманы аткарыңыз.",
            "sentence": "Жооп бериңиз.",
            "question": "",
            "choices": "",
            "accepted_answers": "Жооп",
            "known_errors": "Жооп эмес",
            "explanation": "Мисал.",
            "source": "Textbook-adapted",
        },
    ]
    with csv_path.open("w", encoding="utf-8-sig", newline="") as csv_file:
        writer = csv.DictWriter(csv_file, fieldnames=headers)
        writer.writeheader()
        writer.writerows(rows)

    result = import_csv(csv_path, bank_path)

    assert result["rows_added"] == 1
    assert len(result["rows_rejected"]) == 1
    assert result["rows_rejected"][0]["row"] == 3
    assert "unknown topic" in result["rows_rejected"][0]["reason"]
    imported = result["added_exercises"][0]
    assert imported["id"] == "T1_E002"
    assert imported["validation_status"] == "pending_teacher_review"
    assert imported["accepted_answers"] == ["Мен бир аз күттүм."]
    assert imported["choices"] == ["бир аз", "бираз"]
    assert "күттүм" in json.loads(bank_path.read_text(encoding="utf-8"))[-1][
        "accepted_answers"
    ][0]
    backups = list((tmp_path / "backup").glob("demo_exercises_*.json"))
    assert len(backups) == 1
    assert backups[0].read_bytes() == original


def test_import_csv_rejects_student_data_columns(tmp_path: Path) -> None:
    csv_path = tmp_path / "student_data.csv"
    csv_path.write_text(
        "topic,difficulty,category,subtype,instruction,sentence,"
        "accepted_answers,known_errors,explanation,source,student_name\n",
        encoding="utf-8",
    )

    with pytest.raises(ValueError, match="unsupported columns"):
        import_csv(csv_path, tmp_path / "bank.json")

    assert not (tmp_path / "bank.json").exists()


def test_csv_template_has_accepted_import_columns() -> None:
    headers = next(csv.reader(csv_template().splitlines()))

    exercise_bank.check_csv_columns(headers)
    assert "accepted_answers" in headers
    assert "known_errors" in headers


def test_import_csv_rejects_unheaded_extra_values(tmp_path: Path) -> None:
    csv_path = tmp_path / "extra_values.csv"
    csv_path.write_text(
        "topic,difficulty,category,subtype,instruction,sentence,"
        "accepted_answers,known_errors,explanation,source\n"
        "1,0.3,orthography,spacing,Оңдоңуз.,Мен бираз күттүм.,"
        "Мен бир аз күттүм.,Мен бираз күттүм.,Түшүндүрмө.,Teacher-provided,"
        "student-name\n",
        encoding="utf-8",
    )

    result = import_csv(csv_path, tmp_path / "bank.json")

    assert result["rows_added"] == 0
    assert len(result["rows_rejected"]) == 1
    assert "unsupported extra values" in result["rows_rejected"][0]["reason"]
    assert not (tmp_path / "bank.json").exists()


def test_add_edit_and_confirmed_remove_create_backups(tmp_path: Path) -> None:
    path = tmp_path / "demo_exercises.json"
    _write_bank(path, [_exercise()])

    added = add_exercise(_exercise("T1_E002"), path)
    edited = edit_exercise(
        "T1_E002",
        {"instruction": "Жаңы тапшырма."},
        path,
    )

    with pytest.raises(ValueError, match="confirm=True"):
        remove_exercise("T1_E002", path)
    removed = remove_exercise("T1_E002", path, confirm=True)

    assert added["id"] == edited["id"] == removed["id"] == "T1_E002"
    assert edited["instruction"] == "Жаңы тапшырма."
    assert [exercise["id"] for exercise in json.loads(
        path.read_text(encoding="utf-8")
    )] == ["T1_E001"]
    assert len(list((tmp_path / "backup").glob("demo_exercises_*.json"))) == 3


def test_atomic_save_preserves_original_if_replace_fails(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    path = tmp_path / "demo_exercises.json"
    original = _write_bank(path, [_exercise()])
    replacement = _exercise("T1_E002")

    def fail_replace(source: str | Path, destination: str | Path) -> None:
        assert Path(source).parent == Path(destination).parent
        assert Path(destination) == path
        raise OSError("simulated replace failure")

    monkeypatch.setattr(exercise_bank.os, "replace", fail_replace)
    with pytest.raises(OSError, match="simulated replace failure"):
        add_exercise(replacement, path)

    assert path.read_bytes() == original
    assert list(path.parent.glob(".exercise-bank-*.tmp")) == []
    backups = list((tmp_path / "backup").glob("demo_exercises_*.json"))
    assert len(backups) == 1
    assert backups[0].read_bytes() == original


def test_invalid_bank_is_not_saved_or_backed_up(tmp_path: Path) -> None:
    path = tmp_path / "demo_exercises.json"
    original = _write_bank(path, [_exercise()])
    invalid = {**_exercise("T1_E002"), "accepted_answers": []}

    with pytest.raises(ValueError, match="needs accepted answers"):
        add_exercise(invalid, path)

    assert path.read_bytes() == original
    assert not (tmp_path / "backup").exists()
