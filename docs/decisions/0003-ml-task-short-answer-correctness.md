# 0003. ML task: technical-answer correctness against a reference answer

- **Status:** Accepted
- **Date:** 2026-10-16
- **Evidence:** [DATASET_FEASIBILITY.md](../DATASET_FEASIBILITY.md)

## Context
The brief requires a real supervised model trained on trustworthy human labels, with honest metrics. No public dataset of rated *interview* answers exists. Short-answer grading datasets do exist, where humans judged student answers against reference answers, and their licences permit research and reuse with attribution.

## Options considered
1. **Train on short-answer grading data** (SemEval-2013 Task 7; Mohler 2011) to predict correctness against a reference. Real human labels, but a domain shift from school or university answers to interview answers.
2. **Collect Intervo's own expert-rated answers first.** Best domain fit, but no model can exist until hundreds of rated answers are collected.
3. **LLM-labelled synthetic data.** Rejected: the brief forbids unvalidated synthetic labels.
4. **Predict "hireability".** Rejected: the brief forbids it, and it's ethically indefensible.

## Decision
Option 1 now, with option 2 planned as a post-MVP extension.

| Item | Decision |
|---|---|
| Input | question, reference answer, candidate answer |
| Target | 3 classes: `correct`, `partial`, `incorrect` (mapping fixed in DATASET_FEASIBILITY §5 *before* training) |
| Training data | SemEval-2013 Task 7, SciEntsBank + Beetle, official training split |
| Model selection | `GroupKFold` cross-validation **grouped by question** on the training split. Answers to the same question never land on both sides. |
| Final test | SemEval official *unseen-questions* and *unseen-domains* splits. Each is used **once**, after model selection is frozen. |
| Transfer test | Mohler 2011 (computer science): Spearman ρ between the model's expected-correctness score and the graders' mean score. Used for evaluation only. |
| Features | lexical (TF-IDF cosine to the reference, token overlap, key-term recall), semantic (MiniLM cosine to the reference and to the question), length ratios, negation counts. **No question ID or other identifier features.** TF-IDF is fitted only on training folds. |
| Candidate models | Logistic Regression (baseline), Random Forest; XGBoost only if it beats both by a clear margin in CV |
| Baselines to beat | majority class; single-feature TF-IDF-cosine threshold model |
| Acceptance | The selected model must beat **both** baselines in macro-F1 on the unseen-questions test. If it doesn't, it is **not integrated**: the app uses the labelled heuristic fallback (ADR-0006), and the result is reported honestly. |

**Runtime scope:** the prediction is shown **only** for technical questions that have a curated reference answer (ADR-0007). It is labelled "ML prediction: correctness vs. reference answer (trained on academic short-answer data)". Behavioural and situational answers get no ML score.

## Consequences
- The model is a real, reproducible, measurable ML pipeline, which is good for the brief and good for teaching.
- What it measures is narrow, and the UI and docs must say so plainly.
- Raw data is downloaded by script, never committed (licensing; see feasibility report §4).
- A follow-up ADR will define the consented expert-rating feature (rubric, two raters, agreement measurement) before any data is collected.
