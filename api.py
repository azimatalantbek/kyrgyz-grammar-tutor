"""Local REST API for the Kyrgyz grammar tutor."""
import os
import secrets
import sqlite3
from pathlib import Path
from typing import Any, Iterator, Literal

from fastapi import Depends, FastAPI, Header, HTTPException, Query, Response
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from dashboard_logic import new_session, next_exercise
from diagnostic import (
    log_diagnostic_answers,
    run_diagnostic,
    select_diagnostic_items,
)
from error_diagnosis import diagnose, load_exercises
from graph import TOPICS
from interactive_demo import TOPIC_NAMES_KY, process_answer
from storage import (
    init_db,
    load_mastery,
    load_practice_state,
    load_student_mode,
    log_event,
    export_csv_content,
    save_student_mode,
)

DATABASE_PATH = Path(__file__).with_name("tutor.db")
EXERCISE_PATH = Path(__file__).with_name("demo_exercises.json")
API_BIND_HOST = "127.0.0.1"
API_EXPORT_TOKEN_ENV = "TUTOR_API_EXPORT_TOKEN"


class AnswerRequest(BaseModel):
    exercise_id: str = Field(min_length=1, max_length=128)
    answer: str = Field(max_length=10000)


class DiagnosticRequest(BaseModel):
    answers: dict[str, str] = Field(default_factory=dict)


class ModeRequest(BaseModel):
    mode: Literal["adaptive", "fixed"]


def _public_exercise(exercise: dict[str, Any]) -> dict[str, Any]:
    """Return exercise content without its answer key or teacher-only fields."""
    public = {
        key: exercise[key]
        for key in (
            "id",
            "topic",
            "difficulty",
            "category",
            "subtype",
            "instruction",
        )
    }
    for key in ("sentence", "question", "choices"):
        if key in exercise:
            public[key] = exercise[key]
    return public


def _student_code(value: str) -> str:
    code = value.strip()
    if not code or len(code) > 64:
        raise HTTPException(status_code=422, detail="invalid student code")
    return code


def _load_state(
    conn: sqlite3.Connection,
    student_code: str,
) -> dict[str, Any]:
    state = new_session(student_code)
    state["mastery"] = load_mastery(conn, student_code)
    history, answer_counts, seen = load_practice_state(conn, student_code)
    state["history"] = history
    state["answer_counts"] = answer_counts
    state["seen"] = seen
    return state


def create_app(
    database_path: str | Path = DATABASE_PATH,
    exercise_path: str | Path = EXERCISE_PATH,
) -> FastAPI:
    """Build an API instance with injectable database and exercise-bank paths."""
    database_path = Path(database_path)
    exercise_path = Path(exercise_path)
    app = FastAPI(
        title="Kyrgyz Grammar Tutor API",
        description="Local API for the tutor's existing diagnostic and practice flows.",
        version="1.0.0",
    )

    def get_connection() -> Iterator[sqlite3.Connection]:
        conn = init_db(database_path)
        try:
            yield conn
        finally:
            conn.close()

    def require_export_token(
        x_export_token: str | None = Header(default=None, alias="X-Export-Token"),
    ) -> None:
        expected = os.environ.get(API_EXPORT_TOKEN_ENV)
        if (
            not expected
            or not x_export_token
            or not secrets.compare_digest(x_export_token, expected)
        ):
            raise HTTPException(
                status_code=401,
                detail="Missing or invalid export token",
            )

    def get_authorized_connection(
        _: None = Depends(require_export_token),
    ) -> Iterator[sqlite3.Connection]:
        yield from get_connection()

    def get_bank() -> list[dict[str, Any]]:
        return load_exercises(exercise_path)

    @app.get("/health")
    def health() -> dict[str, str]:
        return {"status": "ok"}

    @app.get("/topics")
    def topics() -> list[dict[str, Any]]:
        return [
            {
                "id": topic,
                "name_en": name,
                "name_ky": TOPIC_NAMES_KY[topic],
            }
            for topic, name in TOPICS.items()
        ]

    @app.get("/exercises")
    def exercises(
        topic: int | None = None,
    ) -> list[dict[str, Any]]:
        if topic is not None and topic not in TOPICS:
            raise HTTPException(status_code=422, detail="unknown topic")
        bank = get_bank()
        return [
            _public_exercise(exercise)
            for exercise in bank
            if topic is None or exercise["topic"] == topic
        ]

    @app.get("/exercises/{exercise_id}")
    def exercise(exercise_id: str) -> dict[str, Any]:
        for item in get_bank():
            if item["id"] == exercise_id:
                return _public_exercise(item)
        raise HTTPException(status_code=404, detail="exercise not found")

    @app.get("/diagnostic/items")
    def diagnostic_items(
        per_topic: int = Query(default=1, ge=1),
        seed: int = 0,
    ) -> list[dict[str, Any]]:
        selected = select_diagnostic_items(
            get_bank(),
            per_topic=per_topic,
            seed=seed,
        )
        return [_public_exercise(item) for item in selected]

    @app.get("/events.csv")
    def export_events(
        conn: sqlite3.Connection = Depends(get_authorized_connection),
    ) -> Response:
        content, _ = export_csv_content(conn)
        return Response(
            content=content,
            media_type="text/csv",
            headers={"Content-Disposition": "attachment; filename=events.csv"},
        )

    @app.get("/students/{student_code}/mastery")
    def student_mastery(
        student_code: str,
        conn: sqlite3.Connection = Depends(get_connection),
    ) -> dict[str, Any]:
        code = _student_code(student_code)
        return {
            "student_code": code,
            "mode": load_student_mode(conn, code),
            "mastery": load_mastery(conn, code),
        }

    @app.put("/students/{student_code}/mode")
    def update_mode(
        student_code: str,
        request: ModeRequest,
        conn: sqlite3.Connection = Depends(get_connection),
    ) -> dict[str, str]:
        code = _student_code(student_code)
        save_student_mode(conn, code, request.mode)
        return {"student_code": code, "mode": request.mode}

    @app.get("/students/{student_code}/next")
    def student_next(
        student_code: str,
        conn: sqlite3.Connection = Depends(get_connection),
    ) -> dict[str, Any]:
        code = _student_code(student_code)
        bank = get_bank()
        mode = load_student_mode(conn, code)
        selected = next_exercise(_load_state(conn, code), bank, mode)
        return {
            "student_code": code,
            "mode": mode,
            "exercise": _public_exercise(selected) if selected else None,
        }

    @app.post("/students/{student_code}/answers")
    def submit_student_answer(
        student_code: str,
        request: AnswerRequest,
        conn: sqlite3.Connection = Depends(get_connection),
    ) -> dict[str, Any]:
        code = _student_code(student_code)
        bank = get_bank()
        exercise_by_id = {item["id"]: item for item in bank}
        exercise = exercise_by_id.get(request.exercise_id)
        if exercise is None:
            raise HTTPException(status_code=404, detail="exercise not found")

        mode = load_student_mode(conn, code)
        state = _load_state(conn, code)
        processed = process_answer(
            exercise,
            request.answer,
            state["mastery"],
            state["history"],
            state["answer_counts"],
            state["seen"],
        )
        recommended = next_exercise(state, bank, mode)
        diagnosis = processed["diagnosis"]
        log_event(
            conn,
            {
                "student_code": code,
                "exercise_id": exercise["id"],
                "topic": exercise["topic"],
                "answer": request.answer,
                "status": diagnosis["status"],
                "category": diagnosis["category"],
                "subtype": diagnosis["subtype"],
                "mastery_before": processed["mastery_before"],
                "mastery_after": processed["mastery_after"],
                "expected_success": processed["expected_success"],
                "recommended_next": recommended["id"] if recommended else None,
                "mode": mode,
            },
        )
        return {
            "student_code": code,
            "exercise_id": exercise["id"],
            "diagnosis": diagnosis,
            "mastery_before": processed["mastery_before"],
            "mastery_after": processed["mastery_after"],
            "expected_success": processed["expected_success"],
            "learning_rate": processed["learning_rate"],
            "mode": mode,
            "recommended_next": (
                _public_exercise(recommended) if recommended else None
            ),
        }

    @app.post("/students/{student_code}/diagnostic")
    def submit_diagnostic(
        student_code: str,
        request: DiagnosticRequest,
        conn: sqlite3.Connection = Depends(get_connection),
    ) -> dict[str, Any]:
        code = _student_code(student_code)
        bank = get_bank()
        mastery_before = load_mastery(conn, code)
        try:
            mastery_after = run_diagnostic(request.answers, bank)
        except ValueError as error:
            raise HTTPException(status_code=422, detail=str(error)) from error

        log_diagnostic_answers(
            conn,
            code,
            request.answers,
            bank,
            mastery_before,
            mastery_after,
        )
        by_id = {item["id"]: item for item in bank}
        return {
            "student_code": code,
            "submitted": len(request.answers),
            "mode": "diagnostic",
            "mastery": mastery_after,
            "results": [
                {
                    "exercise_id": exercise_id,
                    "status": diagnose(by_id[exercise_id], answer)["status"],
                }
                for exercise_id, answer in request.answers.items()
            ],
        }

    app.mount(
        "/",
        StaticFiles(directory=Path(__file__).with_name("web"), html=True),
        name="web",
    )
    return app


app = create_app()


def main() -> None:
    """Run the development server on loopback only."""
    import uvicorn

    uvicorn.run(app, host=API_BIND_HOST, port=8000)


if __name__ == "__main__":
    main()
