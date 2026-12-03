import random
import pytest
from mastery import initial_mastery, expected_success, step_size, update, DIFFICULTY


def test_initial_mastery_strictly_inside_unit_interval():
    for n in range(0, 40):
        for c in range(0, n + 1):
            assert 0.0 < initial_mastery(c, n) < 1.0


def test_initial_mastery_distinguishes_untested_and_tested_topics():
    assert initial_mastery(0, 0) == pytest.approx(0.3)
    assert initial_mastery(3, 5) == pytest.approx(4 / 7)


def test_worked_examples_from_proposal():
    assert expected_success(0.5, 0.7) == pytest.approx(0.31, abs=0.005)
    assert update(0.5, 0.7, 1, 0) == pytest.approx(0.67, abs=0.005)
    assert update(0.5, 0.7, 0, 0) == pytest.approx(0.42, abs=0.005)
    assert expected_success(0.5, 0.3) == pytest.approx(0.69, abs=0.005)
    assert update(0.5, 0.3, 0, 0) == pytest.approx(0.33, abs=0.005)


def test_step_size_decreases_and_has_floor():
    assert step_size(0) == pytest.approx(0.25)
    assert all(step_size(n + 1) <= step_size(n) for n in range(200))
    assert step_size(10_000) == 0.05


def test_property_bounds_and_direction_on_random_sequences():
    """10,000 random answer sequences: 0 <= m <= 1 at every step,
    correct answers never lower m, wrong answers never raise it."""
    rng = random.Random(42)
    diffs = list(DIFFICULTY.values())
    for _ in range(10_000):
        m = initial_mastery(rng.randint(0, 15), 15)
        for n in range(rng.randint(1, 60)):
            d, r = rng.choice(diffs), rng.randint(0, 1)
            new = update(m, d, r, n)
            assert 0.0 <= new <= 1.0
            assert new >= m if r == 1 else new <= m
            m = new


def test_harder_item_gives_larger_gain_and_easier_item_larger_loss():
    for m in (0.1, 0.3, 0.5, 0.7, 0.9):
        gains = [update(m, d, 1, 3) - m for d in (0.3, 0.5, 0.7)]
        losses = [m - update(m, d, 0, 3) for d in (0.3, 0.5, 0.7)]
        assert gains[0] <= gains[1] <= gains[2]
        assert losses[0] >= losses[1] >= losses[2]


def test_extreme_values_stay_valid():
    assert update(1.0, 0.3, 1, 0) <= 1.0
    assert update(0.0, 0.7, 0, 0) >= 0.0


def test_rejects_invalid_input():
    with pytest.raises(ValueError):
        update(0.5, 0.5, 2, 0)
    with pytest.raises(ValueError):
        initial_mastery(5, 3)
