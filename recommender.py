"""Adaptive recommender (FR6): score = 0.4(1-m) + 0.3 recent_errors + 0.2 fit + 0.1 novelty."""
from mastery import expected_success

W_WEAK, W_RECENT, W_FIT, W_NOVEL = 0.4, 0.3, 0.2, 0.1
TARGET_SUCCESS = 0.7   # centre of the "challenge band" 0.5-0.85


def recent_error_rate(history, topic, window=5):
    """Share of wrong answers among the last `window` answers on this topic."""
    last = [r for (t, r) in history if t == topic][-window:]
    return 0.0 if not last else 1.0 - sum(last) / len(last)


def score(exercise, m, history, seen):
    """Return the proposed weighted recommendation score."""
    return sum(score_components(exercise, m, history, seen).values())


def score_components(exercise, m, history, seen):
    """Return each weighted contribution to the proposed recommendation score."""
    topic, d = exercise["topic"], exercise["difficulty"]
    p = expected_success(m[topic], d)
    fit = max(0.0, 1.0 - abs(p - TARGET_SUCCESS) / TARGET_SUCCESS)
    novelty = 0.0 if exercise["id"] in seen else 1.0
    return {
        "mastery_gap": W_WEAK * (1 - m[topic]),
        "recent_errors": W_RECENT * recent_error_rate(history, topic),
        "difficulty_fit": W_FIT * fit,
        "novelty": W_NOVEL * novelty,
    }


def choose(exercises_by_topic, unlocked, m, history, seen):
    """Highest-scoring unseen exercise among unlocked topics (None if none left)."""
    best, best_s, best_key = None, -1.0, None
    for t in unlocked:
        for ex in exercises_by_topic.get(t, ()):
            if ex["topic"] != t or ex["id"] in seen:
                continue
            s = score(ex, m, history, seen)
            tie_key = (str(ex["topic"]), str(ex["id"]))
            if (best is None or s > best_s
                    or (s == best_s and tie_key < best_key)):
                best, best_s, best_key = ex, s, tie_key
    return best
