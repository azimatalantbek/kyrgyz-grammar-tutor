# Kyrgyz Grammar Tutor (FYP prototype)

Adaptive Kyrgyz Grammar Learning System with Student Modelling and Intelligent Error Diagnosis.
Final Year Project, University of Central Asia (COMP4811), by Azima Tostonova.
Academic Supervisor: Dr Gulshat Mukhametzhanova. Project Owner: Ms Ishenalieva Gulzhan, Alysh Secondary School.

**Status: early prototype (FYP I, December 2026).** The web interface, rule-based error diagnosis and real exercise bank are not built yet.

## What is implemented

| File | Purpose |
|---|---|
| `mastery.py` | Elo-style mastery model: m' = clip(m + K(n)(r - p), 0, 1), mastery always stays in [0, 1] |
| `graph.py` | Knowledge graph of 12 candidate grammar topics, cycle check, unlock rule (prerequisites at m >= 0.6) |
| `recommender.py` | Scores unseen exercises: 0.4(1-m) + 0.3 recent errors + 0.2 difficulty fit + 0.1 novelty |
| `simulator.py` | Simulated learners (IRT-style, BKT-style, forgetting, noisy labels) and Spearman correlation |
| `run_demo.py` | Compares fixed sequence, random unlocked, weakest topic and the adaptive recommender |
| `test_*.py` | 19 automated tests (pytest) |

## How to run

```
python -m pip install pytest
python -m pytest              # expect: 19 passed
python mastery.py             # worked examples from the proposal
python run_demo.py 20         # quick simulation (about 10 s); python run_demo.py for 100 learners
```

## Important notes

- The 12 topics are candidates and the prerequisite edges are illustrative; they will be validated with the Project Owner.
- Exercises in the simulation are synthetic placeholders (ids only), not real Kyrgyz content.
- Simulated learners test the implementation and its robustness, not how real students behave.
- No student data is stored in this repository. Real student data will only be collected after school permission, parental consent and UCA ethics approval.
