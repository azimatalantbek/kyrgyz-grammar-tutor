"""Testable state and data helpers for the Streamlit Phase 1 dashboard."""
from datetime import datetime, timezone
from io import StringIO
from pathlib import Path
from typing import Any

import pandas as pd

from baseline import fixed_sequence_next
from graph import PREREQ, TOPICS, unlocked_topics
from interactive_demo import (
    build_exercise_bank,
    initial_student_mastery,
    process_answer,
)
from recommender import choose


def new_session(student_code: str) -> dict[str, Any]:
    """Create a fresh synthetic-student session state."""
    if not isinstance(student_code, str) or not student_code.strip():
        raise ValueError("student_code must be a non-empty string")
    return {
        "student_code": student_code.strip(),
        "mastery": initial_student_mastery(),
        "answer_counts": {topic: 0 for topic in TOPICS},
        "history": [],
        "seen": set(),
        "log": [],
    }


def next_exercise(
    state: dict[str, Any],
    exercises: list[dict[str, Any]],
    mode: str = "adaptive",
) -> dict[str, Any] | None:
    """Choose the next exercise using adaptive or fixed-sequence ordering."""
    if mode == "fixed":
        return fixed_sequence_next(state, exercises)
    if mode != "adaptive":
        raise ValueError(f"unknown exercise mode: {mode}")

    bank = build_exercise_bank(exercises)
    available = unlocked_topics(state["mastery"])
    return choose(
        bank,
        available,
        state["mastery"],
        state["history"],
        state["seen"],
    )


def submit_answer(
    state: dict[str, Any],
    exercise: dict[str, Any],
    answer: str,
) -> dict[str, Any]:
    """Diagnose and record an answer, then update the session state."""
    mastery_before = state["mastery"][exercise["topic"]]
    processed = process_answer(
        exercise,
        answer,
        state["mastery"],
        state["history"],
        state["answer_counts"],
        state["seen"],
    )
    diagnosis = processed["diagnosis"]
    state["log"].append({
        "time": datetime.now(timezone.utc).isoformat(),
        "exercise_id": exercise["id"],
        "topic": exercise["topic"],
        "status": diagnosis["status"],
        "category": diagnosis["category"],
        "subtype": diagnosis["subtype"],
        "mastery_before": mastery_before,
        "mastery_after": processed["mastery_after"],
    })
    return processed


def mastery_table(state: dict[str, Any]) -> pd.DataFrame:
    """Return topic mastery and unlock status for the dashboard."""
    available = set(unlocked_topics(state["mastery"]))
    from interactive_demo import TOPIC_NAMES_KY

    rows = []
    for topic, english_name in TOPICS.items():
        rows.append({
            "topic": topic,
            "Kyrgyz name": TOPIC_NAMES_KY[topic],
            "English name": english_name,
            "mastery": state["mastery"][topic],
            "unlocked": "yes" if topic in available else "no",
        })
    return pd.DataFrame(rows)


def error_summary(state: dict[str, Any]) -> pd.DataFrame:
    """Count classified error categories, with unclassified kept separate."""
    counts: dict[str, int] = {}
    for row in state["log"]:
        if row["status"] == "incorrect" and row["category"]:
            category = row["category"]
            counts[category] = counts.get(category, 0) + 1
        elif row["status"] == "unclassified":
            counts["unclassified"] = counts.get("unclassified", 0) + 1
    return pd.DataFrame(
        [{"category": category, "count": count} for category, count in counts.items()]
    )


def graph_edges(state: dict[str, Any]) -> list[tuple[int, int, bool]]:
    """Return prerequisite edges with each target's unlocked status."""
    available = set(unlocked_topics(state["mastery"]))
    return [
        (prerequisite, topic, topic in available)
        for topic, prerequisites in PREREQ.items()
        for prerequisite in prerequisites
    ]


def load_simulation_results(path: str | Path = "results_100_learners.txt") -> pd.DataFrame:
    """Parse saved simulation rows into a tabular DataFrame."""
    text = Path(path).read_text(encoding="utf-8")
    rows: list[dict[str, Any]] = []
    current_family: str | None = None
    for raw_line in text.splitlines():
        line = raw_line.strip()
        if not line or line.startswith("100 ") or line.startswith("family"):
            continue
        if " " not in line:
            continue
        parts = line.split()
        if len(parts) == 5:
            family, policy, final_skill, steps, prereq = parts
            rho = None
            if family in {"irt", "bkt", "forgetting", "noisy"}:
                current_family = family
        elif len(parts) == 6:
            family, policy, final_skill, steps, prereq, rho = parts
            current_family = family
        else:
            continue
        if rho is not None:
            try:
                rho_value = float(rho)
            except (TypeError, ValueError):
                rho_value = None
        else:
            rho_value = None
        try:
            final_value = float(final_skill)
            prereq_value = int(prereq)
        except (TypeError, ValueError):
            continue
        rows.append({
            "learner_type": family if family in {"irt", "bkt", "forgetting", "noisy"} else current_family,
            "policy": policy,
            "final_skill": final_value,
            "steps_to_0.8": steps,
            "prereq_violations": prereq_value,
            "rho_at_30": rho_value,
        })
    return pd.DataFrame(rows)


def export_log_csv(state: dict[str, Any]) -> bytes:
    """Serialize the session log as UTF-8 with a BOM for Excel compatibility."""
    columns = [
        "time", "exercise_id", "topic", "status", "category", "subtype",
        "mastery_before", "mastery_after",
    ]
    frame = pd.DataFrame(state["log"], columns=columns)
    buffer = StringIO()
    frame.to_csv(buffer, index=False)
    return ("\ufeff" + buffer.getvalue()).encode("utf-8")
