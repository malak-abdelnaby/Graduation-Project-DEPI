"""The prediction target and how the training labels map onto it.

The model predicts whether an answer is correct *compared with a reference answer*:

    correct    the answer states what the reference answer states
    partial    it is on the right track but incomplete
    incorrect  it is wrong, contradicts the reference, or is off-topic

SemEval-2013 Task 7 uses five labels. The mapping below was fixed in
docs/DATASET_FEASIBILITY.md section 5 *before* any training, so it couldn't be tuned to
improve test scores.
"""

LABELS: tuple[str, ...] = ("incorrect", "partial", "correct")

SEMEVAL_5WAY_TO_3: dict[str, str] = {
    "correct": "correct",
    "partially_correct_incomplete": "partial",
    "contradictory": "incorrect",
    "irrelevant": "incorrect",
    "non_domain": "incorrect",
}

# Used to turn class probabilities into one number between 0 and 1 (for correlation with
# graded scores and for display): incorrect = 0, partial = 0.5, correct = 1.
LABEL_VALUE: dict[str, float] = {"incorrect": 0.0, "partial": 0.5, "correct": 1.0}
