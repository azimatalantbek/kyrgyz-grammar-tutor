"""Offline terminal tutor integrating the graph, mastery model and recommender."""
import argparse
import sys
from collections import Counter
from typing import Any, Callable, MutableMapping

from diagnostic import (
    log_diagnostic_answers,
    run_diagnostic as calculate_diagnostic,
    select_diagnostic_items,
)
from error_diagnosis import diagnose, load_exercises
from graph import TOPICS, unlocked_topics
from mastery import expected_success, initial_mastery, step_size, update
from recommender import choose, score, score_components
from storage import init_db, load_mastery, log_event

STUDENT_ID = "DEMO-001"

TOPIC_NAMES_KY = {
    1: "Татаал сөздөрдүн жазылышы жана сөздөрдүн аралыгы",
    2: "Дефис менен жазуу",
    3: "Баш тамгаларды колдонуу",
    4: "Созулма үндүүлөр",
    5: "Татаал сүйлөмдөгү тыныш белгилери",
    6: "Төл сөз жана тырмакча тыныш белгилери",
    7: "Кириш сөздөр",
    8: "Жөндөмө жана таандык мүчөлөр",
    9: "Сан атооч жана зат атоочтун айкашы",
    10: "Этиштин чагы жана ыңгайы",
    11: "Сөз тартиби жана ашыкча кайталоо",
    12: "Паронимдер, фразеологизмдер жана сөз тандоо",
}
CATEGORY_NAMES_KY = {
    "orthography": "Орфография",
    "punctuation": "Пунктуация",
    "morphology": "Морфология",
    "syntax_style": "Синтаксис жана стилистика",
    "lexical_choice": "Лексикалык тандоо",
}
SUBTYPE_NAMES_KY = {
    "compound_word_spacing": "Татаал сөздөрдүн жазылышы жана ажырым",
    "hyphenation": "Дефис менен жазуу",
    "capitalization": "Баш тамга",
    "long_vowels": "Созулма үндүүлөр",
    "complex_sentence_birok": "«Бирок» менен татаал сүйлөм",
    "complex_sentence_ankeni": "«Анткени» менен татаал сүйлөм",
    "complex_sentence_eger": "«Эгер» менен шарттуу сүйлөм",
    "direct_speech_punctuation": "Төл сөздүн тыныш белгилери",
    "introductory_expression": "Кириш сөз",
    "case_and_possessive_suffixes": "Жөндөмө жана таандык мүчөлөр",
    "numeral_noun_combination": "Сан атооч менен зат атоочтун айкашы",
    "verb_tense_mood": "Этиштин чагы жана ыңгайы",
    "word_order": "Сөз тартиби",
    "unnecessary_repetition": "Ашыкча кайталоо",
    "contextual_style": "Контекстке ылайык стиль",
    "paronyms": "Паронимдер",
    "phraseological_units": "Фразеологизмдер",
    "contextual_word_choice": "Контекстке ылайык сөз тандоо",
}


def build_exercise_bank(exercises: list[dict[str, Any]]) -> dict[int, list[dict[str, Any]]]:
    """Group the authored exercise records by their existing graph topic IDs."""
    bank = {topic: [] for topic in TOPICS}
    for exercise in exercises:
        bank[exercise["topic"]].append(exercise)
    return bank


def initial_student_mastery() -> dict[int, float]:
    """Initialize each untested graph topic using the proposal's 0.3 prior."""
    return {topic: initial_mastery(0, 0) for topic in TOPICS}


def exercise_instruction(exercise: dict[str, Any]) -> str:
    """Add the full-sentence reminder to sentence-correction exercises."""
    instruction = exercise["instruction"]
    if "sentence" in exercise and not exercise.get("choices"):
        return f"{instruction} Type the full corrected sentence."
    return instruction


def process_answer(
    exercise: dict[str, Any],
    answer: str,
    mastery: MutableMapping[int, float],
    history: list[tuple[int, int]],
    answer_counts: MutableMapping[int, int],
    seen: set[str],
) -> dict[str, Any]:
    """Diagnose one answer and update mastery only for classified outcomes."""
    result = diagnose(exercise, answer)
    topic = exercise["topic"]
    before = mastery[topic]
    probability = expected_success(before, exercise["difficulty"])
    learning_rate = step_size(answer_counts[topic])
    after = before

    if result["status"] in {"correct", "incorrect"}:
        response = 1 if result["status"] == "correct" else 0
        after = update(before, exercise["difficulty"], response, answer_counts[topic])
        mastery[topic] = after
        answer_counts[topic] += 1
        history.append((topic, response))

    seen.add(exercise["id"])
    return {
        "diagnosis": result,
        "mastery_before": before,
        "mastery_after": after,
        "expected_success": probability,
        "learning_rate": learning_rate,
    }


def _show_topics(mastery: MutableMapping[int, float]) -> None:
    available = set(unlocked_topics(mastery))
    print("\nТемалар:")
    for topic, definition in TOPICS.items():
        state = "жеткиликтүү" if topic in available else "кулпуланган"
        print(f"  {topic}. {TOPIC_NAMES_KY[topic]} ({definition}) — {state}")


def _show_exercise(exercise: dict[str, Any]) -> None:
    print(f"\nТема: {TOPIC_NAMES_KY[exercise['topic']]} (T{exercise['topic']})")
    print(f"Difficulty: {exercise['difficulty']:.1f}")
    print(exercise_instruction(exercise))
    if "question" in exercise:
        print(exercise["question"])
    if "sentence" in exercise:
        print(f"\n{exercise['sentence']}")
    for choice in exercise.get("choices", []):
        print(choice)


def _show_result(
    exercise: dict[str, Any],
    processed: dict[str, Any],
) -> None:
    result = processed["diagnosis"]
    status = result["status"]
    if status == "correct":
        print("\nResult: Correct")
    elif status == "incorrect":
        print("\nResult: Incorrect")
        print(
            f"Category: {CATEGORY_NAMES_KY[result['category']]} "
            f"({result['category']})"
        )
        print(
            f"Subtype: {SUBTYPE_NAMES_KY.get(result['subtype'], result['subtype'])} "
            f"({result['subtype']})"
        )
        print("Correct answer(s): " + " / ".join(exercise["accepted_answers"]))
        print(f"Matched rule: {result['matched_rule_id']}")
    else:
        print("\nResult: Unclassified — teacher review required")
        print("Mastery was not updated for this answer.")

    print(f"Explanation: {result['explanation']}")
    print(f"Expected success: {processed['expected_success']:.3f}")
    print(f"Learning rate: {processed['learning_rate']:.3f}")
    print(f"Mastery before: {processed['mastery_before']:.3f}")
    print(f"Mastery after: {processed['mastery_after']:.3f}")


def _recommend_next(
    bank: dict[int, list[dict[str, Any]]],
    mastery: MutableMapping[int, float],
    history: list[tuple[int, int]],
    seen: set[str],
) -> dict[str, Any] | None:
    next_exercise = choose(bank, unlocked_topics(mastery), mastery, history, seen)
    if next_exercise is None:
        print("\nЖеткиликтүү темаларда аткарыла элек тапшырма калган жок.")
        return None

    components = score_components(next_exercise, mastery, history, seen)
    print(
        f"\nКийинки сунуш: {next_exercise['id']} — "
        f"{TOPIC_NAMES_KY[next_exercise['topic']]}"
    )
    print(f"Recommendation score: {score(next_exercise, mastery, history, seen):.3f}")
    print(
        "Score components: "
        + ", ".join(f"{name}={value:.3f}" for name, value in components.items())
    )
    return next_exercise


def _print_summary(
    mastery: MutableMapping[int, float],
    outcomes: Counter[str],
    seen: set[str],
) -> None:
    print("\nSession summary")
    print(f"Student: {STUDENT_ID}")
    print(f"Exercises attempted: {len(seen)}")
    print(f"Correct: {outcomes['correct']}")
    print(f"Incorrect: {outcomes['incorrect']}")
    print(f"Unclassified / review: {outcomes['unclassified']}")
    print("Final mastery:")
    for topic in TOPICS:
        print(f"  T{topic} {TOPIC_NAMES_KY[topic]}: {mastery[topic]:.3f}")


def _demo_cases(
    exercises: list[dict[str, Any]],
    mastery: MutableMapping[int, float],
) -> list[tuple[str, dict[str, Any], str]]:
    """Choose distinct starting-topic examples for four deterministic outcomes."""
    available = set(unlocked_topics(mastery))
    selected: set[str] = set()
    cases = []
    specifications = (
        (
            "Known incorrect answer",
            lambda ex: bool(ex["known_errors"]),
            lambda ex: ex["known_errors"][0],
        ),
        (
            "Correct answer",
            lambda ex: bool(ex["accepted_answers"]),
            lambda ex: ex["accepted_answers"][0],
        ),
        (
            "Accepted alternative",
            lambda ex: len(ex["accepted_answers"]) > 1,
            lambda ex: ex["accepted_answers"][-1],
        ),
        (
            "Unclassified answer",
            lambda ex: True,
            lambda ex: "Бул жооп демонстрациялык эрежелерге дал келбейт.",
        ),
    )
    for label, predicate, answer_for in specifications:
        exercise = next(
            (
                candidate for candidate in exercises
                if candidate["topic"] in available
                and candidate["id"] not in selected
                and predicate(candidate)
            ),
            None,
        )
        if exercise is None:
            raise RuntimeError(f"Could not find a starting-topic exercise for: {label}")
        selected.add(exercise["id"])
        cases.append((label, exercise, answer_for(exercise)))
    return cases


def run_demo(
    exercises: list[dict[str, Any]],
    log_db: str | None = None,
) -> None:
    """Run the deterministic demo, optionally persisting synthetic events."""
    conn = init_db(log_db) if log_db is not None else None
    mastery = (
        load_mastery(conn, STUDENT_ID)
        if conn is not None
        else initial_student_mastery()
    )
    history: list[tuple[int, int]] = []
    answer_counts = {topic: 0 for topic in TOPICS}
    seen: set[str] = set()
    outcomes: Counter[str] = Counter()
    bank = build_exercise_bank(exercises)

    print("KYRGYZ GRAMMAR TUTOR — DETERMINISTIC DEMO")
    print(f"\nStudent: {STUDENT_ID}")
    _show_topics(mastery)
    for number, (label, exercise, answer) in enumerate(
        _demo_cases(exercises, mastery), start=1
    ):
        print(f"\n=== Demo case {number}: {label} ===")
        _show_exercise(exercise)
        print(f"\nYour answer: {answer}")
        processed = process_answer(
            exercise, answer, mastery, history, answer_counts, seen
        )
        outcomes[processed["diagnosis"]["status"]] += 1
        _show_result(exercise, processed)
        next_exercise = _recommend_next(bank, mastery, history, seen)
        if conn is not None:
            diagnosis = processed["diagnosis"]
            log_event(
                conn,
                {
                    "student_code": STUDENT_ID,
                    "exercise_id": exercise["id"],
                    "topic": exercise["topic"],
                    "answer": answer,
                    "status": diagnosis["status"],
                    "category": diagnosis["category"],
                    "subtype": diagnosis["subtype"],
                    "mastery_before": processed["mastery_before"],
                    "mastery_after": processed["mastery_after"],
                    "expected_success": processed["expected_success"],
                    "recommended_next": (
                        next_exercise["id"] if next_exercise is not None else None
                    ),
                    "mode": "adaptive",
                },
            )
    if conn is not None:
        conn.close()
    _print_summary(mastery, outcomes, seen)


def run_interactive_diagnostic(
    exercises: list[dict[str, Any]],
    input_fn: Callable[[str], str] | None = None,
    per_topic: int = 1,
    seed: int = 0,
    log_db: str | None = None,
) -> dict[int, float]:
    """Collect diagnostic answers, print estimates, and optionally log events."""
    if input_fn is None:
        input_fn = input
    items = select_diagnostic_items(exercises, per_topic=per_topic, seed=seed)
    answers: dict[str, str] = {}

    print("KYRGYZ GRAMMAR TUTOR — DIAGNOSTIC")
    for exercise in items:
        _show_exercise(exercise)
        answer = input_fn("\nЖообуңуз (Enter to skip): ")
        if not answer.strip():
            print("Skipped; this item is not included in the estimate.")
            continue
        answers[exercise["id"]] = answer
        status = diagnose(exercise, answer)["status"]
        print(f"Result: {status.capitalize()}")
        if status == "unclassified":
            print("Unclassified submissions count as incorrect for the diagnostic.")

    mastery = calculate_diagnostic(answers, exercises)
    if log_db is not None:
        conn = init_db(log_db)
        try:
            mastery_before = load_mastery(conn, STUDENT_ID)
            log_diagnostic_answers(
                conn,
                STUDENT_ID,
                answers,
                exercises,
                mastery_before,
                mastery,
            )
        finally:
            conn.close()

    print("\nDiagnostic mastery")
    topics_with_answers = {
        item["topic"] for item in items if item["id"] in answers
    }
    for topic in TOPICS:
        state = "tested" if topic in topics_with_answers else "untested"
        print(
            f"T{topic} {TOPIC_NAMES_KY[topic]}: {mastery[topic]:.3f} ({state})"
        )
    return mastery


def run_interactive(
    exercises: list[dict[str, Any]],
    input_fn: Callable[[str], str] | None = None,
    log_db: str | None = None,
) -> None:
    """Run the interactive tutor, optionally persisting answered exercises."""
    if input_fn is None:
        input_fn = input
    conn = init_db(log_db) if log_db is not None else None
    mastery = (
        load_mastery(conn, STUDENT_ID)
        if conn is not None
        else initial_student_mastery()
    )
    history: list[tuple[int, int]] = []
    answer_counts = {topic: 0 for topic in TOPICS}
    seen: set[str] = set()
    outcomes: Counter[str] = Counter()
    bank = build_exercise_bank(exercises)

    print("KYRGYZ GRAMMAR TUTOR")
    print(f"\nStudent: {STUDENT_ID}")
    _show_topics(mastery)
    while True:
        exercise = choose(bank, unlocked_topics(mastery), mastery, history, seen)
        if exercise is None:
            print("\nЖеткиликтүү темаларда аткарыла элек тапшырма калган жок.")
            break
        _show_exercise(exercise)
        answer = input_fn("\nЖообуңуз: ")
        processed = process_answer(
            exercise, answer, mastery, history, answer_counts, seen
        )
        outcomes[processed["diagnosis"]["status"]] += 1
        _show_result(exercise, processed)
        next_exercise = _recommend_next(bank, mastery, history, seen)
        if conn is not None:
            diagnosis = processed["diagnosis"]
            log_event(
                conn,
                {
                    "student_code": STUDENT_ID,
                    "exercise_id": exercise["id"],
                    "topic": exercise["topic"],
                    "answer": answer,
                    "status": diagnosis["status"],
                    "category": diagnosis["category"],
                    "subtype": diagnosis["subtype"],
                    "mastery_before": processed["mastery_before"],
                    "mastery_after": processed["mastery_after"],
                    "expected_success": processed["expected_success"],
                    "recommended_next": (
                        next_exercise["id"] if next_exercise is not None else None
                    ),
                    "mode": "adaptive",
                },
            )
        if next_exercise is None:
            break
        if input_fn("Улантуубу? (ооба/жок): ").strip().lower() not in {
            "ооба", "о", "yes", "y",
        }:
            break
    if conn is not None:
        conn.close()
    _print_summary(mastery, outcomes, seen)


def main() -> None:
    if sys.stdin.isatty():
        reconfigure = getattr(sys.stdin, "reconfigure", None)
        if reconfigure is not None:
            reconfigure(encoding="utf-8")
    reconfigure_stdout = getattr(sys.stdout, "reconfigure", None)
    if reconfigure_stdout is not None:
        reconfigure_stdout(encoding="utf-8")
    parser = argparse.ArgumentParser(description="Offline Kyrgyz grammar tutor prototype")
    mode_group = parser.add_mutually_exclusive_group()
    mode_group.add_argument(
        "--demo",
        action="store_true",
        help="run deterministic examples without interactive input",
    )
    mode_group.add_argument(
        "--diagnostic",
        action="store_true",
        help="run a diagnostic test and estimate initial topic mastery",
    )
    parser.add_argument(
        "--log-db",
        nargs="?",
        const="tutor.db",
        default=None,
        metavar="PATH",
        help="optionally log interactive, demo, or diagnostic answers to SQLite",
    )
    args = parser.parse_args()
    exercises = load_exercises()
    if args.diagnostic:
        run_interactive_diagnostic(exercises, log_db=args.log_db)
    elif args.demo:
        run_demo(exercises, log_db=args.log_db)
    else:
        run_interactive(exercises, log_db=args.log_db)


if __name__ == "__main__":
    main()
