# Dataset Feasibility Report (Phase 1)

> **Status:** Phase 1 research, 2026-10-16, kept as the record of how the data was chosen.
> The datasets were later downloaded, re-counted and used: measured counts are in
> [`backend/ml/reports/data_validation.md`](../backend/ml/reports/data_validation.md), and
> model results are in [ML_METHODOLOGY.md](ML_METHODOLOGY.md). This file contains no model results. Every number below is either a measured fact (link checks,
> file sizes) or a figure reported by the dataset authors, and each one is labelled.
>
> Decision record: [ADR-0003](decisions/0003-ml-task-short-answer-correctness.md).

## 1. The question we had to answer

Intervo's brief requires a **genuine supervised ML model** with honestly measured performance.
To build one we need labelled examples: text answers paired with a trustworthy human judgement.

The ideal dataset would be *text interview answers rated by experienced interviewers*.
**We found no public dataset like that.** Here is what exists and why each option was
accepted or rejected.

## 2. Candidates evaluated

| Dataset | What the labels mean | Domain | Licence (verified?) | Verdict |
|---|---|---|---|---|
| **SemEval-2013 Task 7** (SciEntsBank + Beetle) | Human label for a student answer vs. a reference answer: `correct`, `partially_correct_incomplete`, `contradictory`, `irrelevant`, `non_domain` | School science, electricity | **CC BY-SA 3.0**: verified from the `LICENSE` file and README in the organiser's repository | ✅ **Primary training set** |
| **Mohler et al. 2011** ("ShortAnswerGrading v2.0") | Two CS instructors each graded every answer 0–5 | Undergraduate data structures (computer science) | **GNU GPL**: stated on the author's downloads page for all resources there; no data-specific licence file has been checked yet | ✅ **Secondary, evaluation only** (closest domain to technical interviews) |
| ASAP-SAS (Hewlett/Kaggle) | 0–3 scores on 10 school prompts | School essays/science | Kaggle competition rules; reuse terms unclear | ❌ Rejected: unclear licence, no reference answers per prompt in the same form |
| MIT Interview Dataset (Naim et al.) | Crowd ratings of *video* interviews, including "recommend hiring" | Mock interviews (video) | Research licence on request | ❌ Rejected: only 138 interviews, video-first, and its key labels predict *hireability*, which the brief forbids |
| Kaggle "HR interview questions" lists | No quality labels | Interviews | Varies | ❌ No labels, but useful as inspiration for the question bank |
| LLM-generated "rated answers" | Labels written by a model | Any | n/a | ❌ Forbidden as ground truth (brief §6.1) |

### Evidence collected (measured on 2026-10-16)

| Check | Result |
|---|---|
| `ShortAnswerGrading_v2.0.zip` from `web.eecs.umich.edu/~mihalcea/downloads/` | HTTP 200, `application/zip`, 1,445,111 bytes |
| `semeval-5way.zip` from `github.com/myrosia/semeval-2013-task7` | HTTP 200, 12,983,203 bytes |
| SemEval repo `LICENSE` | "Attribution-ShareAlike 3.0 Unported" |
| SemEval repo README | Data "based on corpora collected by Myroslava Dzikovska (University of Edinburgh) and Rodney Nielsen (University of North Texas)" and licensed CC BY-SA |
| Mihalcea downloads page | Resources "made available under the terms of GNU General Public License" |

**Reported by authors, not yet re-counted by us:** Mohler 2011 describes 2,273 answers to about 80 questions from 31 students. We re-count both datasets in Phase 4 as part of data validation.

## 3. Why these datasets fit Intervo, and where they don't

**What transfers:** both datasets answer the question *"Does this answer cover what a correct reference answer says?"* That is exactly what Intervo needs for **technical questions that have a known reference answer** (e.g. "What is the difference between a process and a thread?").

**What does not transfer:**

1. **Domain shift.** Students answering school-science or data-structures questions ≠ professionals answering interview questions. Vocabulary, length and style differ. That's why Mohler (computer science) is used as an out-of-domain **transfer test**: it tells us how much performance drops on CS content.
2. **Correctness is not interview quality.** The model says nothing about communication, structure, seniority or behavioural answers. It is used **only** for technical questions with a reference answer.
3. **Label noise.** Human grading disagrees. Mohler includes two graders, so we can measure their agreement and treat it as a rough ceiling for the model.
4. **Population bias.** Both datasets come from US students, in English, from specific courses. Performance on non-native English writing is unknown and will be documented as a limitation.

## 4. Licensing consequences (engineering view, not legal advice)

| Topic | What we will do |
|---|---|
| Raw data in the repo | **Not committed.** [`backend/ml/download_data.py`](../backend/ml/download_data.py) downloads from the original URLs and checks SHA-256 hashes. |
| Attribution | Both datasets are cited in `docs/ML_METHODOLOGY.md` and the model card. |
| CC BY-SA "share-alike" | Whether trained model weights count as an "adaptation" is legally unsettled. To be safe, the exported model artifact is distributed **under CC BY-SA 3.0 with attribution**, kept separate from the application code licence. |
| Mohler (GPL statement) | Used for **evaluation only**, downloaded at run time and never redistributed. Its numbers appear in reports, its data does not. |
| Commercial use | If Intervo is ever commercialised, a lawyer should review both licences first. This is flagged in `PRD.md` as a constraint. |

## 5. Proposed prediction task (details in ADR-0003)

- **Input:** (question, reference answer, candidate answer)
- **Target:** 3 classes
  - `correct` ← SemEval `correct`
  - `partial` ← SemEval `partially_correct_incomplete`
  - `incorrect` ← SemEval `contradictory`, `irrelevant`, `non_domain`
  - The mapping is written down *before* training, so it can't be tuned toward the test score.
- **Primary metric:** macro-F1 on SemEval's official **unseen-questions** and **unseen-domains** test splits. At interview time every question is new to the model, so unseen-answers scores would flatter it.
- **Transfer metric:** Spearman correlation between the model's expected-correctness score and the Mohler graders' mean score.
- **Baselines the model must beat:** (a) always predict the majority class; (b) one feature, TF-IDF cosine similarity to the reference, with thresholds learned on the training data.

## 6. Alternative path for later: Intervo's own data

ADR-0003 also plans an **opt-in, consented expert-rating feature**. A reviewer rates real practice answers against a written rubric, with two raters per answer so agreement can be measured. Once enough rated answers exist (a target for discussion, not a promise: ~300+ per question type), a model trained on genuine interview answers can replace or complement the short-answer model. This is planned **after** the MVP.

## 7. Open items (closed in Phase 4)

- [x] Re-count the examples, the label distribution and missing values. Done by `python -m ml.validate_data`; the result is in [`backend/ml/reports/data_validation.md`](../backend/ml/reports/data_validation.md). SemEval training split: 8,910 answers to 182 questions. Mohler: 2,273 answers to 81 questions, matching the authors' description.
- [x] Look for a licence inside the Mohler zip. **There is none**: its README covers format and citation only. The licence statement on the authors' download page remains the only one, and Mohler stays evaluation-only and is never redistributed.
- [x] Measure Mohler inter-grader agreement. Spearman ρ = 0.601 between the two human graders, with a mean absolute difference of 0.75 points on the 0–5 scale. This is a rough ceiling for any model on this data.
- Found during download: the Mohler server sends an incomplete TLS certificate chain, which Python rejects. The download script never disables verification. It asks for a manual browser download instead, and the SHA-256 check still applies.
