# Kyrgyz Grammar Tutor (FYP prototype)

**Project:** Adaptive Kyrgyz Grammar Learning System with Student Modelling and Intelligent Error Diagnosis

Final Year Project, University of Central Asia (COMP4811), by Azima Tostonova. Academic Supervisor: Dr Gulshat Mukhametzhanova. Project Owner: Ms Ishenalieva Gulzhan, Alysh Secondary School.

**Status:** Offline research prototype; the terminal tutor, diagnostic mastery initialization, exercise-specific diagnosis, adaptive recommender, and fixed-sequence baseline are implemented. The exercise content and illustrative prerequisite graph have not been teacher-validated.

## Completed functionality

| File | Purpose |
|---|---|
| `graph.py` | Twelve candidate grammar topics, illustrative prerequisites, cycle check, and unlock threshold of 0.6 |
| `mastery.py` | Proposal's mastery model, including 0.3 for untested topics and `(correct + 1) / (total + 2)` after a diagnostic |
| `recommender.py` | Existing weighted recommendation formula, difficulty fit, unseen-exercise filtering, and reproducible tie-breaking |
| `baseline.py` | Reusable fixed exercise sequence, independent of mastery, unlocks, and recommender scores |
| `demo_exercises.json` | Twenty-three author-created Kyrgyz demonstration exercises, separate from evaluation data |
| `exercise_bank.py` | Shared validation, coverage reporting, CSV import, and safe bank editing |
| `error_diagnosis.py` | Unicode-normalized, exact-answer matching against exercise-specific rules |
| `diagnostic.py` | Seeded per-topic diagnostic sampling and initial mastery estimates |
| `interactive_demo.py` | Diagnostic, interactive terminal session, and deterministic scripted demonstration |
| `simulator.py`, `run_demo.py` | Existing synthetic learner simulation and policy comparison; historical results are not changed here |
| `dashboard_logic.py` | Testable session, mastery, recommendation, log, CSV, and simulation helpers |
| `dashboard.py` | Streamlit Diagnostic, adaptive/fixed Practice, Mastery, Teacher, and Simulation dashboard |
| `.streamlit/config.toml` | Disables Streamlit usage telemetry for the offline demo |
| `test_dashboard_logic.py` | Dashboard logic unit tests |
| `test_baseline.py` | Fixed-sequence selection tests |
| `test_exercise_bank.py` | Exercise validation, coverage, import, backup, and atomic-save tests |
| `test_diagnostic.py` | Diagnostic selection and mastery-estimation tests |
| `test_*.py` | Existing and new unit/integration tests |
| `storage.py` | SQLite student modes, events, mastery restoration, and UTF-8 CSV export |
| `test_storage.py` | Persistence, Cyrillic export, and anonymous-code tests |

The tutor starts with synthetic student ID `DEMO-001`. Its starting topics come from the existing graph (topics 3, 4, and 8). It does not collect real student data or send responses to external services. Streamlit usage telemetry is disabled in the project configuration.

## Installation

Python 3.10 or newer is required. Install `pytest` to run tests:

```powershell
python -m pip install pytest
```
For the Phase 1 dashboard, install the UI dependencies and start Streamlit:

```powershell
python -m pip install -r requirements.txt
streamlit run dashboard.py
```

## Run

```powershell
python -m pytest -q
python interactive_demo.py
python interactive_demo.py --demo
python interactive_demo.py --diagnostic
python interactive_demo.py --diagnostic --log-db tutor.db
```

The regular demo prompts for answers and whether to continue. `--demo` needs no manual input and demonstrates a known incorrect answer, a correct answer, an accepted alternative, and an unclassified answer. The simulation remains available with `python run_demo.py 20`.

`--diagnostic` selects one reproducible exercise per represented topic. Press Enter to skip an item. Submitted correct answers count toward `c`; submitted incorrect or unclassified answers count in `n` but not `c`. Unlike Practice, an unclassified diagnostic answer counts as incorrect instead of leaving mastery unchanged. If a valid answer is not recognized, this can lower the learner's starting mastery. Topics with no submitted answers remain at mastery `0.3`.

The dashboard's **Diagnostic** tab applies estimates and answer counts to the active session. Run it before Practice; after practice starts, reset the session before running another diagnostic. When **Persist events to tutor.db** is enabled, submitted diagnostic answers are logged using the existing event schema with `mode="diagnostic"`.

Optional SQLite event logging is available for the terminal tutor:

```powershell
python interactive_demo.py --log-db
python interactive_demo.py --demo --log-db tutor.db
python interactive_demo.py --diagnostic --log-db tutor.db
python -c "from storage import init_db, export_csv; c=init_db('tutor.db'); print(export_csv(c, 'events.csv')); c.close()"
```

The dashboard has a sidebar checkbox named **Persist events to tutor.db**. Database files are ignored by Git. Logging stores only anonymous synthetic codes and exercise/event fields; it does not store names or contact details.

The sidebar's **Exercise mode** is saved per student. **Adaptive** retains the current mastery-based recommender. **Fixed** uses a textbook-style sequence: topics in ascending topic number, then exercises in ascending difficulty and exercise ID. It skips seen exercises, ignores mastery and recommender scores, and does not apply the 0.6 unlock rule. Switching modes does not reset mastery, seen exercises, or the session log. Practice events use the existing event schema and record `adaptive` or `fixed` in its `mode` column; diagnostic remains available in either mode, and diagnostic submissions retain `diagnostic`.

### Exercise-bank tools

In the Teacher view's **Bank** section, download the CSV template, have the teacher fill it with exercise content, upload it, review the preview, and explicitly choose **Import valid rows**. Each row is validated before it is added. Rejected rows are shown with their reasons; the dashboard then shows the validation result, coverage counts, topic chart, total-versus-400 target, remaining gap, and pending-review count. The supported import columns are `topic`, `difficulty`, `category`, `subtype`, `instruction`, `sentence` or `question`, optional `choices`, `accepted_answers`, `known_errors`, `explanation`, and `source`. Lists use `|` between values. No student-data columns are accepted.

The workflow is **teacher fills the CSV -> import -> validate -> coverage** (with a preview before the import is committed). Imports mark every row `pending_teacher_review`; the allowed sources are `Author-created demonstration exercise`, `Teacher-provided`, and `Textbook-adapted`. Bank changes are validated before saving, written atomically, and preceded by a timestamped backup in `backup/`; that directory is excluded from Git. The existing demonstration bank is never modified automatically.

### Two-minute dashboard demo

1. Start `streamlit run dashboard.py` and select a synthetic `DEMO-001` to `DEMO-005` student.
2. On **Diagnostic**, answer at least one item and submit to initialize session mastery; blank items are skipped.
3. On **Practice**, submit one correct, one incorrect, and one unknown answer.
4. Open **Mastery** to show topic bars, the 0.6 unlock threshold, and prerequisite graph.
5. Open **Teacher view** to show error categories, the session log, the teacher-review notice, and CSV export.
6. Open **Simulation** and explain that the saved rows come from synthetic learners; they demonstrate code behaviour, not real-world validity.

## Example output

Excerpt from the deterministic demo; values are calculated from the selected exercise, mastery state, and recommender:

```text
=== Demo case 1: Known incorrect answer ===
Тема: Баш тамгаларды колдонуу (T3)
Difficulty: 0.3
Your answer: бишкекке эртең барабыз.
Result: Incorrect
Category: Орфография (orthography)
Subtype: Баш тамга (capitalization)
Expected success: 0.500
Learning rate: 0.250
Mastery before: 0.300
Mastery after: 0.175
Кийинки сунуш: T4_E003 — Созулма үндүүлөр
Recommendation score: 0.523
Score components: mastery_gap=0.280, recent_errors=0.000, difficulty_fit=0.143, novelty=0.100

Session summary
Correct: 2
Incorrect: 1
Unclassified / review: 1
```

## Diagnosis, data, and limitations

- The bank contains **23 manually authored demonstration exercises** across orthography, punctuation, morphology, syntax/style, and lexical choice. Every item is marked `Author-created demonstration exercise` and `pending_teacher_review`; none is claimed to be an authentic student error or teacher-validated.
- Diagnosis normalizes Unicode to NFC, strips surrounding whitespace, and collapses runs of spaces and tabs to one space. It preserves capitalization, punctuation, hyphens, and Kyrgyz letters, then checks accepted answers and explicit exercise rules. It is an exact-answer prototype, not a general-purpose Kyrgyz grammar checker.
- Sentence-correction exercises request the full corrected sentence in the terminal tutor and dashboard.
- The diagnostic samples exercises deterministically by topic and initializes each tested topic to `(correct + 1) / (submitted + 2)`; untested topics remain at `0.3`. An unclassified submitted answer counts as incorrect in this initial diagnostic estimate, unlike Practice, and may lower starting mastery when a valid answer is not recognized.
- An unmatched or ambiguous answer is `unclassified`, is marked for review, and does not update mastery or recent-error history. It is excluded from subsequent recommendations as an attempted exercise.
- Recommendations use the existing formula: `0.4 * (1 - mastery) + 0.3 * recent_errors + 0.2 * difficulty_fit + 0.1 * novelty`. Prerequisites retain the graph's 0.6 threshold. Locked topics cannot be recommended, and completed exercises are excluded. Because only unseen exercises are eligible, novelty is currently constant for eligible candidates.
- The topic list and prerequisite edges are proposal candidates/illustrations and need project-owner review. The hand-authored bank is not a locked evaluation dataset.
- The simulator uses synthetic learner behavior. Existing saved simulation results have not been rerun or modified as part of this prototype.

## Teacher validation and next steps

**Teacher validation:** Pending. Review Kyrgyz wording, grammar judgments, answer alternatives, and rule explanations before classroom use.

**Planned:** teacher review of the demonstration bank and graph; expansion of reviewed exercises; evaluation on a separately maintained dataset after required approvals; improved handling of free-form answers. A web interface, real student records, and deployment are not implemented.
