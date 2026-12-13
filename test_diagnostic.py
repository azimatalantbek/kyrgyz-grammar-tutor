"""Tests for diagnostic sampling and mastery initialization."""
from collections import Counter

import pytest

from diagnostic import run_diagnostic, select_diagnostic_items
from error_diagnosis import load_exercises
from graph import TOPICS


def test_select_diagnostic_items_is_seeded_and_respects_topic_counts() -> None:
    """Selection is reproducible and never exceeds the requested topic count."""
    exercises = load_exercises()
    first = select_diagnostic_items(exercises, per_topic=2, seed=13)
    second = select_diagnostic_items(exercises, per_topic=2, seed=13)

    assert [item["id"] for item in first] == [item["id"] for item in second]
    available = Counter(item["topic"] for item in exercises)
    selected = Counter(item["topic"] for item in first)
    assert selected == Counter({
        topic: min(2, available[topic])
        for topic in TOPICS
        if available[topic]
    })


def test_select_diagnostic_items_rejects_nonpositive_topic_count() -> None:
    """A diagnostic must request at least one item per represented topic."""
    with pytest.raises(ValueError, match="at least 1"):
        select_diagnostic_items(load_exercises(), per_topic=0)


def test_run_diagnostic_reproduces_smoothed_formula_and_untested_prior() -> None:
    """Two correct and one incorrect response give (2 + 1) / (3 + 2)."""
    exercises = load_exercises()
    topic_items = [item for item in exercises if item["topic"] == 4]
    answers = {
        topic_items[0]["id"]: topic_items[0]["accepted_answers"][0],
        topic_items[1]["id"]: topic_items[1]["accepted_answers"][0],
        topic_items[2]["id"]: topic_items[2]["known_errors"][0],
    }

    mastery = run_diagnostic(answers, exercises)

    assert mastery[4] == 0.6
    assert all(mastery[topic] == 0.3 for topic in TOPICS if topic != 4)


def test_run_diagnostic_counts_submitted_unclassified_answers_as_incorrect() -> None:
    """Unclassified submissions count in n but not c; missing items do not count."""
    exercises = load_exercises()
    topic_items = [item for item in exercises if item["topic"] == 4]
    answers = {
        topic_items[0]["id"]: topic_items[0]["accepted_answers"][0],
        topic_items[1]["id"]: "жооп эрежеге дал келбейт",
    }

    mastery = run_diagnostic(answers, exercises)

    assert mastery[4] == 0.5
    assert mastery[3] == 0.3


def test_run_diagnostic_rejects_unknown_exercise_ids() -> None:
    """Answer keys must refer to exercises in the supplied bank."""
    with pytest.raises(ValueError, match="unknown diagnostic exercise id"):
        run_diagnostic({"missing": "answer"}, load_exercises())
