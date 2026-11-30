"""Compare practice policies on simulated learners (a first look at RQ2/FR6).

Policies: fixed_sequence | random_unlocked | weakest_topic | adaptive (proposed)
Result: mean true skill after N answers, and answers needed to reach mean skill >= 0.8.
Simulation checks the implementation and its robustness, NOT how real students behave.
"""
import random, statistics, sys
from graph import PREREQ, topological_order, unlocked_topics
from mastery import update
from recommender import choose
from simulator import Learner, FAMILIES, make_exercise_bank, spearman

N_STEPS, TARGET = 300, 0.8
N_LEARNERS = int(sys.argv[1]) if len(sys.argv) > 1 else 100   # e.g. python run_demo.py 20 for a quick live demo
TOPICS = list(PREREQ)
BANK = make_exercise_bank(TOPICS)
ORDER = topological_order()


def pick(policy, m, history, seen, rng, step):
    unlocked = unlocked_topics(m)
    if policy == "fixed_sequence":      # same order for everyone, no use of the model
        flat = [ex for t in ORDER for ex in BANK[t]]
        return flat[step % len(flat)]
    if policy == "random_unlocked":
        return rng.choice([ex for t in unlocked for ex in BANK[t] if ex["id"] not in seen] or BANK[ORDER[0]])
    if policy == "weakest_topic":
        t = min(unlocked, key=lambda t: m[t])
        pool = [ex for ex in BANK[t] if ex["id"] not in seen] or BANK[t]
        return rng.choice(pool)
    return choose(BANK, unlocked, m, history, seen) or rng.choice(BANK[ORDER[0]])


def run_one(policy, family, seed):
    rng = random.Random(seed)
    learner = Learner(family, TOPICS, random.Random(seed + 1))
    m = {t: 0.3 for t in TOPICS}              # untested topics start at 0.3 (FR3)
    n = {t: 0 for t in TOPICS}
    history, seen, reached, violations = [], set(), None, 0
    for step in range(N_STEPS):
        ex = pick(policy, m, history, seen, rng, step)
        if policy != "fixed_sequence" and any(m[p] < 0.6 for p in PREREQ[ex["topic"]]):
            violations += 1
        r = learner.answer(ex["topic"], ex["difficulty"], ex["true_difficulty"])
        m[ex["topic"]] = update(m[ex["topic"]], ex["difficulty"], r, n[ex["topic"]])
        n[ex["topic"]] += 1
        history.append((ex["topic"], r)); seen.add(ex["id"])
        if reached is None and learner.mean_skill() >= TARGET:
            reached = step + 1
        if step == 29:
            rho = spearman([m[t] for t in TOPICS], [learner.skill[t] for t in TOPICS])
    return learner.mean_skill(), (reached if reached else N_STEPS + 1), violations, rho


def main():
    policies = ("fixed_sequence", "random_unlocked", "weakest_topic", "adaptive")
    print(f"{N_LEARNERS} simulated learners per cell, {N_STEPS} answers each; "
          f"'>{N_STEPS}' means skill 0.8 not reached\n")
    print(f"{'family':<11}{'policy':<17}{'final skill':>12}{'steps to 0.8':>14}{'prereq viol.':>14}{'rho@30':>8}")
    for fam in FAMILIES:
        for pol in policies:
            res = [run_one(pol, fam, 1000 + i) for i in range(N_LEARNERS)]
            fs = statistics.mean(r[0] for r in res)
            reached = [r[1] for r in res]
            st = statistics.median(reached)
            st_txt = f">{N_STEPS}" if st > N_STEPS else f"{st:.0f}"
            viol = sum(r[2] for r in res)
            rho = statistics.mean(r[3] for r in res)
            print(f"{fam:<11}{pol:<17}{fs:>12.3f}{st_txt:>14}{viol:>14}{rho:>8.2f}")
        print()


if __name__ == "__main__":
    main()
