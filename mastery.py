"""Elo-style mastery model for the Adaptive Kyrgyz Grammar Learning System.

Specification (from the FYP proposal):
  m in [0, 1] per student and topic
  m(0) = (c + 1) / (n + 2)                 tested topic
  m(0) = 0.3                               untested topic
  p    = 1 / (1 + exp(-4 (m - d)))         expected success, d in {0.3, 0.5, 0.7}
  m'   = clip(m + K(n) (r - p), 0, 1)      r = 1 correct, 0 wrong
  K(n) = max(0.05, 0.25 / sqrt(1 + n))     n = earlier answers on this topic
"""
import math

DIFFICULTY = {"easy": 0.3, "medium": 0.5, "hard": 0.7}


def initial_mastery(correct: int, total: int) -> float:
    """Initial mastery: 0.3 when untested, otherwise (c + 1) / (n + 2)."""
    if not 0 <= correct <= total:
        raise ValueError("need 0 <= correct <= total")
    if total == 0:
        return 0.3
    return (correct + 1) / (total + 2)


def expected_success(m: float, d: float) -> float:
    """Probability of a correct answer for mastery m on difficulty d."""
    return 1.0 / (1.0 + math.exp(-4.0 * (m - d)))


def step_size(n: int) -> float:
    """K(n): large for early answers, shrinking to a floor of 0.05."""
    return max(0.05, 0.25 / math.sqrt(1 + n))


def update(m: float, d: float, r: int, n: int) -> float:
    """One mastery update; the clip keeps the value in [0, 1]."""
    if r not in (0, 1):
        raise ValueError("r must be 0 or 1")
    p = expected_success(m, d)
    return min(1.0, max(0.0, m + step_size(n) * (r - p)))


if __name__ == "__main__":
    # Worked examples from the proposal: m = 0.5, first answer (n = 0)
    for label, d in (("hard (d=0.7)", 0.7), ("easy (d=0.3)", 0.3)):
        print(f"{label}: p = {expected_success(0.5, d):.2f}, "
              f"correct -> {update(0.5, d, 1, 0):.2f}, wrong -> {update(0.5, d, 0, 0):.2f}")
