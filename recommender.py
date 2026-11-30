"""Adaptive recommender (FR6): score = 0.4(1-m) + 0.3 recent_errors + 0.2 fit + 0.1 novelty."""
from mastery import expected_success

W_WEAK, W_RECENT, W_FIT, W_NOVEL = 0.4, 0.3, 0.2, 0.1
TARGET_SUCCESS = 0.7   # centre of the "challenge band" 0.5-0.85


def recent_error_rate(history, topic, window=5):
    """Share of wrong answers among the last `window` answers on this topic."""
    last = [r for (t, r) in history if t == topic][-window:]
    return 0.0 if not last else 1.0 - sum(last) / len(last)


def score(exercise, m, history, seen):
    topic, d = exercise["topic"], exercise["difficulty"]
    p = expected_success(m[topic], d)
    fit = max(0.0, 1.0 - abs(p - TARGET_SUCCESS) / TARGET_SUCCESS)
    novelty = 0.0 if exercise["id"] in seen else 1.0
    return (W_WEAK * (1 - m[topic]) + W_RECENT * recent_error_rate(history, topic)
            + W_FIT * fit + W_NOVEL * novelty)


def choose(exercises_by_topic, unlocked, m, history, seen):
    """Highest-scoring unseen exercise among unlocked topics (None if none left)."""
    best, best_s = None, -1.0
    for t in unlocked:
        for ex in exercises_by_topic[t]:
            if ex["id"] in seen:
                continue
            s = score(ex, m, history, seen)
            if s > best_s:
                best, best_s = ex, s
    return best
