"""Simulated learners from several families that DIFFER from the Elo model (Methodology 3).

Hidden true skill per topic in [0, 1]. Each family answers differently:
  irt        - steeper logistic (slope 6) than the model's slope 4
  bkt        - ignores exercise difficulty: p = guess + (1 - guess - slip) * skill
  forgetting - irt-style but skill decays a little on every step
  noisy      - irt-style, 30% of exercises have a WRONG difficulty label
Learning: practice raises skill most when the exercise is near the learner's level.
"""
import math, random

FAMILIES = ("irt", "bkt", "forgetting", "noisy")


class Learner:
    def __init__(self, family, topics, rng):
        self.family, self.rng = family, rng
        self.skill = {t: rng.uniform(0.1, 0.5) for t in topics}

    def answer(self, topic, d_label, d_true):
        th = self.skill[topic]
        if self.family == "bkt":
            p = 0.15 + (1 - 0.15 - 0.10) * th
        else:
            d = d_true if self.family == "noisy" else d_label
            p = 1 / (1 + math.exp(-6 * (th - d)))
        r = 1 if self.rng.random() < p else 0
        # learning: biggest gain when difficulty is close to current skill
        d_eff = d_label if self.family == "bkt" else (d_true if self.family == "noisy" else d_label)
        quality = math.exp(-((d_eff - th) ** 2) / (2 * 0.2 ** 2))
        self.skill[topic] = th + 0.15 * (1 - th) * quality * (1.0 if r else 0.6)
        if self.family == "forgetting":
            for t in self.skill:
                self.skill[t] *= 0.998
        return r

    def mean_skill(self):
        return sum(self.skill.values()) / len(self.skill)


def make_exercise_bank(topics, per_topic=30, seed=0):
    """SYNTHETIC placeholder exercises (ids only) - not real Kyrgyz content."""
    rng = random.Random(seed)
    bank, nid = {}, 0
    for t in topics:
        bank[t] = []
        for i in range(per_topic):
            d = (0.3, 0.5, 0.7)[i % 3]
            d_true = rng.choice((0.3, 0.5, 0.7)) if rng.random() < 0.3 else d
            bank[t].append({"id": nid, "topic": t, "difficulty": d, "true_difficulty": d_true})
            nid += 1
    return bank


def spearman(x, y):
    def ranks(v):
        order = sorted(range(len(v)), key=lambda i: v[i])
        r = [0.0] * len(v)
        for pos, i in enumerate(order):
            r[i] = pos
        return r
    rx, ry = ranks(x), ranks(y)
    n = len(x); mx = sum(rx) / n; my = sum(ry) / n
    cov = sum((a - mx) * (b - my) for a, b in zip(rx, ry))
    vx = sum((a - mx) ** 2 for a in rx); vy = sum((b - my) ** 2 for b in ry)
    return cov / math.sqrt(vx * vy) if vx and vy else 0.0
