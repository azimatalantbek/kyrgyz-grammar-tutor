"""Tests for the local REST API and its existing tutor integrations."""
import json
import csv
import sqlite3
import secrets
from pathlib import Path
from io import StringIO

import pytest
from fastapi.testclient import TestClient

from api import API_BIND_HOST, API_EXPORT_TOKEN_ENV, create_app, main
from error_diagnosis import load_exercises
from graph import TOPICS, unlocked_topics
from storage import init_db, log_event, save_student_mode


@pytest.fixture
def client(tmp_path: Path) -> TestClient:
    app = create_app(
        database_path=tmp_path / "api.db",
        exercise_path=Path(__file__).with_name("demo_exercises.json"),
    )
    with TestClient(app) as test_client:
        yield test_client


def _log_event(
    database_path: Path,
    student_code: str,
    exercise: dict,
    *,
    mode: str,
    mastery_after: float = 0.72,
) -> None:
    conn = init_db(database_path)
    log_event(
        conn,
        {
            "student_code": student_code,
            "exercise_id": exercise["id"],
            "topic": exercise["topic"],
            "answer": exercise["accepted_answers"][0],
            "status": "correct",
            "category": None,
            "subtype": None,
            "mastery_before": 0.3,
            "mastery_after": mastery_after,
            "expected_success": 0.5,
            "recommended_next": None,
            "mode": mode,
        },
    )
    conn.close()


def test_health_topics_and_public_exercises_hide_answer_keys(
    client: TestClient,
) -> None:
    assert client.get("/health").json() == {"status": "ok"}

    topics = client.get("/topics").json()
    assert len(topics) == 12
    assert topics[0]["id"] == 1
    assert topics[0]["name_ky"]

    bank = load_exercises()
    exercise = bank[0]
    response = client.get(f"/exercises/{exercise['id']}")

    assert response.status_code == 200
    public = response.json()
    assert public["id"] == exercise["id"]
    assert "accepted_answers" not in public
    assert "known_errors" not in public
    assert "diagnosis_rules" not in public
    assert client.get(f"/exercises?topic={exercise['topic']}").json()
    assert client.get("/exercises?topic=999").status_code == 422


def test_api_runner_binds_to_loopback_by_default(monkeypatch) -> None:
    import uvicorn

    calls = {}

    def fake_run(app, *, host: str, port: int) -> None:
        calls.update(host=host, port=port)

    monkeypatch.setattr(uvicorn, "run", fake_run)

    main()

    assert API_BIND_HOST == "127.0.0.1"
    assert calls == {"host": "127.0.0.1", "port": 8000}


def test_fixed_mode_next_and_answer_submission_persist_event(
    client: TestClient,
    tmp_path: Path,
) -> None:
    bank = load_exercises()
    ordered = sorted(
        bank,
        key=lambda item: (item["topic"], item["difficulty"], item["id"]),
    )
    student_code = "DEMO-FIXED-API"
    assert client.put(
        f"/students/{student_code}/mode",
        json={"mode": "fixed"},
    ).json()["mode"] == "fixed"

    first = client.get(f"/students/{student_code}/next").json()
    assert first["mode"] == "fixed"
    assert first["exercise"]["id"] == ordered[0]["id"]

    source_exercise = next(
        item for item in bank if item["id"] == first["exercise"]["id"]
    )
    result = client.post(
        f"/students/{student_code}/answers",
        json={
            "exercise_id": source_exercise["id"],
            "answer": source_exercise["accepted_answers"][0],
        },
    )

    assert result.status_code == 200
    assert result.json()["diagnosis"]["status"] == "correct"
    assert result.json()["mode"] == "fixed"
    assert result.json()["recommended_next"]["id"] == ordered[1]["id"]
    assert client.get(f"/students/{student_code}/next").json()[
        "exercise"
    ]["id"] == ordered[1]["id"]

    conn = sqlite3.connect(tmp_path / "api.db")
    event = conn.execute(
        "SELECT exercise_id, status, mode FROM events"
    ).fetchone()
    conn.close()
    assert event == (source_exercise["id"], "correct", "fixed")


def test_adaptive_next_uses_unlocked_topics(client: TestClient) -> None:
    response = client.get("/students/DEMO-ADAPTIVE-API/next")

    assert response.status_code == 200
    available = set(unlocked_topics({topic: 0.3 for topic in TOPICS}))
    assert response.json()["mode"] == "adaptive"
    assert response.json()["exercise"]["topic"] in available


def test_diagnostic_item_selection_is_seeded_and_hides_answers(
    client: TestClient,
) -> None:
    first = client.get("/diagnostic/items?per_topic=1&seed=7").json()
    second = client.get("/diagnostic/items?per_topic=1&seed=7").json()

    assert [item["id"] for item in first] == [item["id"] for item in second]
    assert first
    assert all("accepted_answers" not in item for item in first)


def test_mode_switch_preserves_mastery_and_seen_exercises(
    client: TestClient,
    tmp_path: Path,
) -> None:
    bank = load_exercises()
    student_code = "DEMO-SWITCH-API"
    completed = bank[0]
    _log_event(
        tmp_path / "api.db",
        student_code,
        completed,
        mode="fixed",
        mastery_after=0.73,
    )
    conn = init_db(tmp_path / "api.db")
    save_student_mode(conn, student_code, "fixed")
    conn.close()

    switched = client.put(
        f"/students/{student_code}/mode",
        json={"mode": "adaptive"},
    )
    mastery = client.get(f"/students/{student_code}/mastery").json()
    next_item = client.get(f"/students/{student_code}/next").json()["exercise"]

    assert switched.json()["mode"] == "adaptive"
    assert mastery["mastery"][str(completed["topic"])] == 0.73
    assert next_item["id"] != completed["id"]
    conn = sqlite3.connect(tmp_path / "api.db")
    assert conn.execute("SELECT COUNT(*) FROM events").fetchone()[0] == 1
    conn.close()


def test_diagnostic_submission_logs_using_diagnostic_mode(
    client: TestClient,
    tmp_path: Path,
) -> None:
    first, second = load_exercises()[:2]
    answers = {
        first["id"]: first["accepted_answers"][0],
        second["id"]: "Бул таптакыр башка жооп.",
    }

    response = client.post(
        "/students/DEMO-DIAG-API/diagnostic",
        json={"answers": answers},
    )

    assert response.status_code == 200
    result = response.json()
    assert result["submitted"] == 2
    assert result["mode"] == "diagnostic"
    assert {item["status"] for item in result["results"]} == {
        "correct",
        "unclassified",
    }
    conn = sqlite3.connect(tmp_path / "api.db")
    modes = conn.execute("SELECT mode FROM events ORDER BY id").fetchall()
    conn.close()
    assert modes == [("diagnostic",), ("diagnostic",)]


def test_csv_export_requires_environment_token(
    client: TestClient,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    student_code = "DEMO-EXPORT-API"
    _log_event(
        tmp_path / "api.db",
        student_code,
        load_exercises()[0],
        mode="adaptive",
    )
    monkeypatch.delenv(API_EXPORT_TOKEN_ENV, raising=False)
    assert client.get("/events.csv").status_code == 401

    token = secrets.token_urlsafe(32)
    monkeypatch.setenv(API_EXPORT_TOKEN_ENV, token)
    assert client.get("/events.csv").status_code == 401
    assert client.get(
        "/events.csv",
        headers={"X-Export-Token": "incorrect"},
    ).status_code == 401

    response = client.get(
        "/events.csv",
        headers={"X-Export-Token": token},
    )

    assert response.status_code == 200
    assert response.headers["content-type"].startswith("text/csv")
    rows = list(csv.DictReader(StringIO(response.content.decode("utf-8"))))
    assert len(rows) == 1
    assert rows[0]["student_code"] == student_code
    assert not {
        "student_name",
        "full_name",
        "email",
        "phone",
        "contact",
        "address",
    }.intersection(rows[0])


def test_api_schemas_have_no_student_name_or_contact_fields(
    client: TestClient,
) -> None:
    schema = client.get("/openapi.json").json()["components"]["schemas"]
    serialized_schema = str(schema).lower()

    for field in (
        "student_name",
        "full_name",
        "first_name",
        "last_name",
        "email",
        "phone",
        "contact",
        "address",
    ):
        assert field not in serialized_schema


def test_web_page_and_local_assets_are_served(client: TestClient) -> None:
    page = client.get("/")
    assert page.status_code == 200
    assert '<html lang="ky">' in page.text
    assert "/styles.css" in page.text
    assert "/strings.js" in page.text
    assert "/app.js" in page.text

    assets = [
        client.get("/styles.css"),
        client.get("/strings.js"),
        client.get("/app.js"),
    ]
    assert all(asset.status_code == 200 for asset in assets)
    assert "text/css" in assets[0].headers["content-type"]
    assert all(
        not any(url in asset.text for url in ("http://", "https://", "//fonts."))
        for asset in [page, *assets]
    )
    assert "Synthetic demo - no real student data" in assets[1].text


def test_pre_submission_responses_never_expose_answer_keys(
    client: TestClient,
) -> None:
    bank = load_exercises()
    public_responses = [
        client.get("/exercises"),
        client.get(f"/exercises/{bank[0]['id']}"),
        client.get("/diagnostic/items?per_topic=1&seed=0"),
        client.get("/students/DEMO-WEB-KEYS/next"),
    ]
    forbidden_fields = {
        "accepted_answer",
        "accepted_answers",
        "known_errors",
        "diagnosis_rules",
    }

    for response in public_responses:
        assert response.status_code == 200
        data = response.json()
        serialized = json.dumps(data, ensure_ascii=False).lower()
        assert not any(field in serialized for field in forbidden_fields)


def test_invalid_answer_and_diagnostic_exercise_ids_are_rejected(
    client: TestClient,
    tmp_path: Path,
) -> None:
    response = client.post(
        "/students/DEMO-BAD-API/answers",
        json={"exercise_id": "missing", "answer": "жооп"},
    )
    assert response.status_code == 404

    response = client.post(
        "/students/DEMO-BAD-API/diagnostic",
        json={"answers": {"missing": "жооп"}},
    )
    assert response.status_code == 422

    conn = sqlite3.connect(tmp_path / "api.db")
    assert conn.execute("SELECT COUNT(*) FROM events").fetchone()[0] == 0
    conn.close()
