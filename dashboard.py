"""Offline Streamlit dashboard for the Kyrgyz grammar tutor prototype."""
from io import BytesIO
from pathlib import Path
from tempfile import NamedTemporaryFile
from typing import Any

import pandas as pd
import streamlit as st

from diagnostic import (
    log_diagnostic_answers,
    run_diagnostic,
    select_diagnostic_items,
)
from dashboard_logic import (
    error_summary,
    export_log_csv,
    graph_edges,
    load_simulation_results,
    mastery_table,
    new_session,
    next_exercise,
    submit_answer,
)
from error_diagnosis import load_exercises
from exercise_bank import (
    BANK_PATH,
    check_csv_columns,
    coverage_report,
    csv_template,
    import_csv,
    validate_bank,
)
from interactive_demo import CATEGORY_NAMES_KY, TOPIC_NAMES_KY, exercise_instruction
from recommender import score, score_components
from storage import (
    init_db,
    load_mastery,
    load_student_mode,
    log_event,
    save_student_mode,
)


def reset_session() -> None:
    """Reset the in-memory synthetic demo session."""
    state = new_session(st.session_state.student_code)
    if st.session_state.get("persist_events") and "db_conn" in st.session_state:
        state["mastery"] = load_mastery(
            st.session_state.db_conn,
            st.session_state.student_code,
        )
    st.session_state.state = state
    st.session_state.current_exercise = None
    st.session_state.feedback = None
    st.session_state.diagnostic_result = None
    st.session_state.diagnostic_counts = None
    st.session_state.diagnostic_generation = (
        st.session_state.get("diagnostic_generation", 0) + 1
    )


def graphviz_source(state: dict[str, Any]) -> str:
    """Build a Graphviz source string for topic prerequisite edges."""
    lines = ["digraph topics {"]
    unlocked = set()
    from graph import unlocked_topics
    unlocked.update(unlocked_topics(state["mastery"]))
    for topic, name in TOPIC_NAMES_KY.items():
        color = "green" if topic in unlocked else "lightgray"
        lines.append(
            f'  T{topic} [label="T{topic}: {name}", style=filled, fillcolor={color}];'
        )
    for prerequisite, topic, _ in graph_edges(state):
        lines.append(f"  T{prerequisite} -> T{topic};")
    lines.append("}")
    return "\n".join(lines)


st.set_page_config(page_title="Kyrgyz Grammar Tutor", layout="wide")
st.sidebar.title("Kyrgyz Grammar Tutor")
st.sidebar.markdown("**Synthetic demo - no real student data**")
student_code = st.sidebar.selectbox(
    "Synthetic student",
    [f"DEMO-{number:03d}" for number in range(1, 6)],
)
persist_events = st.sidebar.checkbox(
    "Persist events to tutor.db",
    value=False,
)
if persist_events:
    if "db_conn" not in st.session_state:
        st.session_state.db_conn = init_db("tutor.db")
else:
    st.session_state.pop("db_conn", None)
st.session_state.persist_events = persist_events

if "student_code" not in st.session_state:
    st.session_state.student_code = student_code
if st.session_state.student_code != student_code:
    st.session_state.student_code = student_code
    reset_session()
if "state" not in st.session_state:
    st.session_state.state = new_session(st.session_state.student_code)
    if persist_events:
        st.session_state.state["mastery"] = load_mastery(
            st.session_state.db_conn,
            st.session_state.student_code,
        )
    st.session_state.current_exercise = None
    st.session_state.feedback = None
if "diagnostic_result" not in st.session_state:
    st.session_state.diagnostic_result = None
    st.session_state.diagnostic_counts = None
if "diagnostic_generation" not in st.session_state:
    st.session_state.diagnostic_generation = 0

mode_conn = None
close_mode_conn = False
if persist_events:
    mode_conn = st.session_state.db_conn
elif Path("tutor.db").exists():
    mode_conn = init_db("tutor.db")
    close_mode_conn = True
stored_mode = (
    load_student_mode(mode_conn, student_code)
    if mode_conn is not None
    else "adaptive"
)
mode_key = f"student-mode-{student_code}"
if mode_key not in st.session_state:
    st.session_state[mode_key] = stored_mode
selected_mode = st.sidebar.selectbox(
    "Exercise mode",
    ["adaptive", "fixed"],
    key=mode_key,
)
if selected_mode != stored_mode:
    if mode_conn is None:
        mode_conn = init_db("tutor.db")
        close_mode_conn = True
    save_student_mode(mode_conn, student_code, selected_mode)
if close_mode_conn and mode_conn is not None:
    mode_conn.close()
previous_mode = st.session_state.get("student_mode")
if previous_mode is not None and previous_mode != selected_mode:
    st.session_state.current_exercise = None
st.session_state.student_mode = selected_mode

st.sidebar.button("Reset session", on_click=reset_session)

exercises = load_exercises()
diagnostic_items = select_diagnostic_items(exercises)
tab_diagnostic, tab_practice, tab_mastery, tab_teacher, tab_simulation = st.tabs([
    "Diagnostic",
    "Practice",
    "Mastery",
    "Teacher view",
    "Simulation",
])

with tab_diagnostic:
    st.header("Diagnostic")
    st.caption(
        "Run before Practice to initialize mastery. Blank responses are skipped; "
        "non-empty unclassified responses count as incorrect. "
        "When persistence is enabled, submitted answers are logged to tutor.db."
    )
    if st.session_state.state["log"]:
        st.warning("Reset the session before running a new diagnostic.")
        if st.button("Reset session before diagnostic", key="reset-before-diagnostic"):
            reset_session()
            st.rerun()
    else:
        with st.form("diagnostic-form"):
            submitted_answers = {}
            for item in diagnostic_items:
                st.subheader(TOPIC_NAMES_KY[item["topic"]])
                st.write(exercise_instruction(item))
                if item.get("question"):
                    st.write(item["question"])
                if item.get("sentence"):
                    st.write(item["sentence"])
                for choice in item.get("choices", []):
                    st.write(choice)
                submitted_answers[item["id"]] = st.text_input(
                    "Жообуңуз",
                    key=(
                        f"diagnostic-{student_code}-"
                        f"{st.session_state.diagnostic_generation}-{item['id']}"
                    ),
                )
            diagnostic_submitted = st.form_submit_button(
                "Submit diagnostic",
                type="primary",
            )

        if diagnostic_submitted:
            answers = {
                exercise_id: answer
                for exercise_id, answer in submitted_answers.items()
                if answer.strip()
            }
            if not answers:
                st.warning("Enter at least one answer; mastery was not changed.")
            else:
                mastery_before = st.session_state.state["mastery"].copy()
                mastery = run_diagnostic(answers, exercises)
                counts = {
                    topic: 0
                    for topic in st.session_state.state["answer_counts"]
                }
                for item in diagnostic_items:
                    if item["id"] in answers:
                        counts[item["topic"]] += 1
                        st.session_state.state["seen"].add(item["id"])
                st.session_state.state["mastery"] = mastery
                st.session_state.state["answer_counts"] = counts
                st.session_state.diagnostic_result = mastery
                st.session_state.diagnostic_counts = counts
                st.session_state.current_exercise = None
                st.session_state.feedback = None
                if st.session_state.persist_events:
                    recommended = next_exercise(
                        st.session_state.state,
                        exercises,
                        mode=selected_mode,
                    )
                    log_diagnostic_answers(
                        st.session_state.db_conn,
                        st.session_state.student_code,
                        answers,
                        exercises,
                        mastery_before,
                        mastery,
                        recommended["id"] if recommended is not None else None,
                    )
                st.success("Diagnostic mastery applied to this session.")

    if st.session_state.diagnostic_result is not None:
        st.subheader("Estimated mastery")
        result_rows = [
            {
                "Topic": TOPIC_NAMES_KY[topic],
                "Mastery": mastery,
                "Submitted answers": st.session_state.diagnostic_counts[topic],
            }
            for topic, mastery in st.session_state.diagnostic_result.items()
        ]
        st.dataframe(pd.DataFrame(result_rows), use_container_width=True)

with tab_practice:
    st.header("Practice")
    exercise = st.session_state.current_exercise
    if exercise is None:
        exercise = next_exercise(
            st.session_state.state,
            exercises,
            mode=selected_mode,
        )
        st.session_state.current_exercise = exercise

    if exercise is None:
        st.info("Жеткиликтүү темаларда аткарыла элек тапшырма калган жок.")
    else:
        st.subheader(TOPIC_NAMES_KY[exercise["topic"]])
        st.write(exercise_instruction(exercise))
        if exercise.get("question"):
            st.write(exercise["question"])
        if exercise.get("sentence"):
            st.write(exercise["sentence"])
        for choice in exercise.get("choices", []):
            st.write(choice)

        answer = st.text_input("Жообуңуз", key=f"answer-{exercise['id']}")
        if st.button("Submit", type="primary"):
            feedback = submit_answer(st.session_state.state, exercise, answer)
            if st.session_state.persist_events:
                recommended = next_exercise(
                    st.session_state.state,
                    exercises,
                    mode=selected_mode,
                )
                diagnosis = feedback["diagnosis"]
                log_event(
                    st.session_state.db_conn,
                    {
                        "student_code": st.session_state.student_code,
                        "exercise_id": exercise["id"],
                        "topic": exercise["topic"],
                        "answer": answer,
                        "status": diagnosis["status"],
                        "category": diagnosis["category"],
                        "subtype": diagnosis["subtype"],
                        "mastery_before": feedback["mastery_before"],
                        "mastery_after": feedback["mastery_after"],
                        "expected_success": feedback["expected_success"],
                        "recommended_next": (
                            recommended["id"] if recommended is not None else None
                        ),
                        "mode": selected_mode,
                    },
                )
            st.session_state.feedback = feedback
            st.session_state.current_exercise = None

    feedback = st.session_state.feedback
    if feedback is not None:
        diagnosis = feedback["diagnosis"]
        status = diagnosis["status"]
        if status == "correct":
            st.success("Correct")
        elif status == "incorrect":
            st.error("Incorrect")
        else:
            st.warning("Unclassified")

        if diagnosis["category"]:
            st.write(
                f"Category: {CATEGORY_NAMES_KY[diagnosis['category']]} "
                f"({diagnosis['category']})"
            )
        if diagnosis["subtype"]:
            st.write(f"Subtype: {diagnosis['subtype']}")
        st.write(f"Kyrgyz explanation: {diagnosis['explanation']}")
        st.write(
            f"Mastery before -> after: "
            f"{feedback['mastery_before']:.3f} -> {feedback['mastery_after']:.3f}"
        )

        next_item = next_exercise(
            st.session_state.state,
            exercises,
            mode=selected_mode,
        )
        if next_item is not None:
            if selected_mode == "adaptive":
                components = score_components(
                    next_item,
                    st.session_state.state["mastery"],
                    st.session_state.state["history"],
                    st.session_state.state["seen"],
                )
                st.write(
                    "Next recommendation score components: "
                    + ", ".join(
                        f"{name}={value:.3f}"
                        for name, value in components.items()
                    )
                )
                st.write(
                    f"Next exercise score: "
                    f"{score(next_item, st.session_state.state['mastery'], st.session_state.state['history'], st.session_state.state['seen']):.3f}"
                )
            else:
                st.write("Next exercise follows the fixed sequence.")
        if st.button("Next exercise"):
            st.session_state.feedback = None
            st.session_state.current_exercise = None
            st.rerun()

with tab_mastery:
    st.header("Mastery")
    table = mastery_table(st.session_state.state)
    chart_data = table[
        ["Kyrgyz name", "mastery", "English name", "unlocked"]
    ].rename(columns={"Kyrgyz name": "topic"})
    st.vega_lite_chart(
        chart_data,
        {
            "layer": [
                {
                    "mark": "bar",
                    "encoding": {
                        "x": {"field": "topic", "type": "nominal", "sort": None},
                        "y": {"field": "mastery", "type": "quantitative", "scale": {"domain": [0, 1]}},
                    },
                },
                {
                    "mark": {"type": "rule", "color": "red", "strokeDash": [6, 4]},
                    "encoding": {"y": {"datum": 0.6}},
                },
            ],
            "width": "container",
        },
        use_container_width=True,
    )
    st.caption("Unlock threshold: 0.6")
    st.dataframe(table, use_container_width=True)
    st.graphviz_chart(graphviz_source(st.session_state.state))

with tab_teacher:
    st.header("Teacher view")
    st.warning("Exercises are pending teacher review")
    errors = error_summary(st.session_state.state)
    if errors.empty:
        if st.session_state.state["log"]:
            st.info("No categorized errors yet.")
        else:
            st.info("No submitted answers yet.")
    else:
        st.bar_chart(errors.set_index("category")["count"])
        st.dataframe(errors, use_container_width=True)
    st.subheader("Session log")
    log = pd.DataFrame(
        st.session_state.state["log"],
        columns=[
            "time", "exercise_id", "topic", "status", "category", "subtype",
            "mastery_before", "mastery_after",
        ],
    )
    st.dataframe(log, use_container_width=True)
    st.download_button(
        "Download session log (CSV)",
        data=export_log_csv(st.session_state.state),
        file_name=f"{st.session_state.student_code}_log.csv",
        mime="text/csv",
    )

    st.subheader("Bank")
    st.caption(
        "Synthetic/demo data; teacher review pending. "
        "Exercise imports do not accept student data."
    )
    st.download_button(
        "Download exercise-bank CSV template",
        data=csv_template(),
        file_name="exercise_bank_template.csv",
        mime="text/csv",
    )
    uploaded_bank_csv = st.file_uploader(
        "Preview exercise CSV before import",
        type=["csv"],
        key="exercise-bank-csv",
    )
    if uploaded_bank_csv is not None:
        try:
            preview = pd.read_csv(
                BytesIO(uploaded_bank_csv.getvalue()),
                dtype=str,
                keep_default_na=False,
            )
            check_csv_columns(list(preview.columns))
        except (pd.errors.EmptyDataError, pd.errors.ParserError, ValueError) as error:
            st.error(f"Could not preview CSV: {error}")
        else:
            st.dataframe(preview.head(20), use_container_width=True)
            if st.button("Import valid rows", key="import-exercise-bank"):
                temporary_path: Path | None = None
                try:
                    with NamedTemporaryFile(
                        mode="wb",
                        suffix=".csv",
                        prefix="exercise-bank-import-",
                        delete=False,
                    ) as temporary_file:
                        temporary_path = Path(temporary_file.name)
                        temporary_file.write(uploaded_bank_csv.getvalue())
                    result = import_csv(temporary_path, BANK_PATH)
                except (OSError, ValueError) as error:
                    st.error(f"Exercise import failed: {error}")
                else:
                    st.success(f"Imported {result['rows_added']} exercise rows.")
                    if result["rows_rejected"]:
                        st.warning(
                            f"Rejected {len(result['rows_rejected'])} CSV rows."
                        )
                        st.dataframe(
                            pd.DataFrame(result["rows_rejected"]),
                            use_container_width=True,
                        )
                finally:
                    if temporary_path is not None and temporary_path.exists():
                        temporary_path.unlink()

    bank_errors = validate_bank(BANK_PATH)
    if bank_errors:
        st.error("Exercise bank validation failed.")
        st.code("\n".join(bank_errors))
    else:
        st.success("Exercise bank validation passed.")
        report = coverage_report(BANK_PATH)
        st.dataframe(report, use_container_width=True)
        topic_counts = report[report["section"] == "topic"].set_index("label")[
            "count"
        ]
        st.bar_chart(topic_counts)

with tab_simulation:
    st.header("Synthetic learner simulation")
    saved = load_simulation_results()
    st.dataframe(saved, use_container_width=True)
    st.vega_lite_chart(
        saved,
        {
            "mark": "bar",
            "encoding": {
                "x": {"field": "policy", "type": "nominal"},
                "xOffset": {"field": "learner_type", "type": "nominal"},
                "y": {
                    "field": "final_skill",
                    "type": "quantitative",
                    "scale": {"domain": [0, 1]},
                },
                "color": {"field": "learner_type", "type": "nominal"},
            },
            "width": "container",
        },
        use_container_width=True,
    )
    st.caption(
        "Synthetic learners; shows the code works, not real-world validity. "
        "Targets not met: rho >= 0.7, 20% efficiency."
    )
