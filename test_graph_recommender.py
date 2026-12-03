import pytest
from graph import PREREQ, TOPICS, topological_order, unlocked_topics
from recommender import choose, recent_error_rate, score, score_components
from simulator import make_exercise_bank


def test_graph_has_12_topics_and_no_cycle():
    assert len(TOPICS) == 12 and set(PREREQ) == set(TOPICS)
    assert sorted(topological_order()) == sorted(TOPICS)


def test_every_topic_has_prerequisite_or_is_starting_topic():
    starting = [t for t, p in PREREQ.items() if not p]
    assert starting and all(PREREQ[t] or t in starting for t in PREREQ)


def test_cycle_is_rejected():
    with pytest.raises(ValueError):
        topological_order({1: [2], 2: [1]})


def test_unknown_prerequisite_is_rejected():
    with pytest.raises(ValueError):
        topological_order({1: [99]})


def test_unlock_rule():
    m = {t: 0.3 for t in TOPICS}
    assert set(unlocked_topics(m)) == {3, 4, 8}          # only starting topics
    m[4] = 0.6
    assert 1 in unlocked_topics(m)                       # topic 1 needs topic 4
    m[4] = 0.59
    assert 1 not in unlocked_topics(m)


def test_recommender_never_picks_locked_topic():
    bank = make_exercise_bank(list(TOPICS))
    m = {t: 0.3 for t in TOPICS}
    for _ in range(50):
        ex = choose(bank, unlocked_topics(m), m, [], set())
        assert ex["topic"] in {3, 4, 8}


def test_recommender_prefers_weaker_topic():
    bank = make_exercise_bank(list(TOPICS))
    m = {t: 0.9 for t in TOPICS}; m[8] = 0.1
    ex = choose(bank, unlocked_topics(m), m, [], set())
    assert ex["topic"] == 8


def test_recent_error_rate():
    assert recent_error_rate([(1, 1), (1, 0), (1, 0)], 1) == pytest.approx(2 / 3)
    assert recent_error_rate([], 1) == 0.0


def test_empty_eligible_exercise_pool_returns_none():
    m = {t: 0.3 for t in TOPICS}
    assert choose({}, [3], m, [], set()) is None
    assert choose({3: []}, [3], m, [], set()) is None


def test_recommendations_break_ties_independently_of_input_order():
    m = {t: 0.3 for t in TOPICS}
    first = {"id": "T3_E002", "topic": 3, "difficulty": 0.5}
    second = {"id": "T3_E001", "topic": 3, "difficulty": 0.5}
    selected = choose({3: [first, second]}, [3], m, [], set())
    selected_reversed = choose({3: [second, first]}, [3], m, [], set())

    assert selected["id"] == selected_reversed["id"] == "T3_E001"


def test_difficulty_fit_contributes_to_the_recommendation_score():
    m = {t: 0.3 for t in TOPICS}
    easy = {"id": "easy", "topic": 3, "difficulty": 0.3}
    hard = {"id": "hard", "topic": 3, "difficulty": 0.7}
    easy_components = score_components(easy, m, [], set())
    hard_components = score_components(hard, m, [], set())

    assert easy_components["difficulty_fit"] != hard_components["difficulty_fit"]
    assert score(easy, m, [], set()) != score(hard, m, [], set())
