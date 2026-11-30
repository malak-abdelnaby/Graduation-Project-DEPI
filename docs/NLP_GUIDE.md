# NLP Guide: how Intervo reads text

**NLP** (natural language processing) means getting computers to work with human language. Intervo uses NLP in three places, all of which you can run and inspect:

| Where | Technique | Code |
|---|---|---|
| CV and job analysis | tokenisation + phrase matching against a skills list | [`app/nlp/skills.py`](../backend/app/nlp/skills.py) |
| Rubric coverage and follow-ups | keyword matching at word starts | [`app/evaluation/rubric.py`](../backend/app/evaluation/rubric.py) |
| ML features for answer correctness | word overlap, TF-IDF, sentence embeddings | [`app/ml/features.py`](../backend/app/ml/features.py) |

None of these is a large language model (LLM). They're small, fast, deterministic and explainable. This guide explains each one, using a real question from Intervo's bank.

## Running example

Question **be-001** from [`bank/backend.yaml`](../backend/app/questions/bank/backend.yaml):

> **Question:** What is a database index, and what are the trade-offs of adding one?
>
> **Reference answer (start):** An index is an extra data structure, usually a B-tree, that keeps a column's values in sorted order with pointers to the rows, so the database can find matching rows without scanning the whole table…
>
> **Candidate answer:** It's like a book's table of contents: the DB jumps straight to matching rows instead of reading everything, but every insert has to update it too.

## 1. Tokenisation

Before a computer can compare texts, it splits them into **tokens**, usually words:

```
"It's like a book's table of contents" → ["it's", "like", "a", "book's", "table", "of", "contents"]
```

Intervo uses two tokenisers:

- **spaCy's English tokenizer** (`spacy.blank("en")`) for skill matching. It knows that "C++", "Node.js" and "e.g." are single units. We use only the tokenizer, not a statistical model, which keeps it fast and its behaviour predictable.
- **A simple regular expression** (`[a-z0-9]+('[a-z]+)?`) for ML features ([`tokens()`](../backend/app/ml/features.py)). It's easy to read and identical at training and run time.

### Stopwords and stemming

Words like *the, of, is, and* appear everywhere and say little about meaning. These **stopwords** are removed before counting overlap. **Stemming** cuts word endings so that different forms match: *connected, connects, connecting → connect*; *batteries → battery*. Intervo's stemmer ([`_stem`](../backend/app/ml/features.py)) is deliberately tiny and readable. Real stemmers (like Porter's) handle far more cases, at the cost of being harder to follow.

## 2. Phrase matching (skills)

[`skills.yaml`](../backend/app/nlp/data/skills.yaml) lists 137 skills with alternative spellings ("Postgres" → PostgreSQL). spaCy's **PhraseMatcher** turns every spelling into a token pattern and finds all of them in one pass over a document, which is much faster than one regular expression per skill.

Two kinds of matching:

- **Case-insensitive** for most spellings ("react", "React.js").
- **Exact case** for ambiguous words: "Go" (the language, not the verb), "R", "C", "Swift", "Spring". On top of that, a one-letter match must stand alone, so the "C" in "C++" and the "R" in "R&D" aren't counted (tested in Phase 3).

**Limitation:** matching ignores context. "No Java experience" still matches Java, so the user reviews the result.

## 3. Lexical similarity: do the texts share words?

**Lexical** means "about the actual words". Intervo computes several lexical features:

- **Reference recall:** the share of the reference's content words that appear in the answer.
- **Answer precision:** the share of the answer's content words that appear in the reference.
- **New-information recall:** the same as recall, but ignoring words that are already in the question. A candidate who just repeats the question shouldn't get credit for it.

### TF-IDF

**TF-IDF** (term frequency × inverse document frequency) gives each word a weight: high when a word is frequent in *this* text but rare across all texts. "Index" and "B-tree" get high weight, "the" gets almost none. Each text becomes a vector of weights, and the **cosine similarity** of two vectors (between 0 and 1) measures how much the important words overlap.

Intervo's TF-IDF also counts **bigrams** (two-word phrases like "full table"). The vocabulary and weights are **learned from the training data only** (`PairFeatureExtractor.fit`). Inside cross-validation they are re-learned for each fold, which prevents data leakage ([ML_METHODOLOGY.md](ML_METHODOLOGY.md)).

**Weakness:** synonyms. "Table of contents" and "index" share no words, so lexical similarity misses that they mean similar things.

## 4. Semantic similarity: do the texts mean the same thing?

A **sentence embedding** turns a whole sentence into a list of numbers (384 for the model Intervo uses, **all-MiniLM-L6-v2**). A neural network was trained so that sentences with similar meanings get nearby vectors. Cosine similarity between two embeddings is then a **semantic similarity**.

| | Lexical (TF-IDF) | Semantic (embeddings) |
|---|---|---|
| Catches paraphrases with no shared words ("No electricity moves because the path is incomplete" vs "The circuit is not closed, so no current flows") | no | yes: clearly higher than for an unrelated sentence (tested in `test_ml.py`) |
| Speed | very fast | fast on CPU: training embeds 17,898 texts in about 40 seconds |
| Explainability | you can list the shared words | a black box |

**Important limitation, found while writing Intervo's tests:** embeddings also reward answers that are merely *on topic*. For a question about why a bulb doesn't light, "The bulb is made of glass and has a metal base" scored *higher* than a correct paraphrase. High semantic similarity doesn't mean "correct". That's why Intervo's model combines several lexical and semantic features and learns how much to trust each one, instead of using one similarity threshold.

The model is downloaded at a fixed revision when the Docker image is built, runs on the CPU, and never sends text anywhere ([ADR-0005](decisions/0005-local-embeddings.md)). Code: [`app/ml/embeddings.py`](../backend/app/ml/embeddings.py).

## 5. Which features the model actually uses

The ten features in [`features.py`](../backend/app/ml/features.py) are listed with their meanings at the top of that file. They fall into four kinds:

- **Lexical:** TF-IDF cosine, recall, precision, new-information recall, question-word share, negation mismatch.
- **Semantic:** similarity to the reference and to the question.
- **Length:** log of answer length, and the length ratio to the reference.
- **Deliberately not used:** question IDs, subject areas, or anything about the candidate. The model must judge answers to questions it has never seen, and it must never use personal characteristics ([ADR-0008](decisions/0008-scoring-contract.md)).

How much each feature mattered to the trained model is recorded in its model card (`feature_importance`) and discussed in [ML_METHODOLOGY.md](ML_METHODOLOGY.md).

## 6. Try it yourself

Compute all ten features for your own answer (the backend container has everything installed):

```bash
docker compose exec backend python -c "
from app.ml.features import AnswerPair, PairFeatureExtractor, FEATURE_NAMES
q = 'What is a database index, and what are the trade-offs of adding one?'
ref = ('An index is an extra data structure, usually a B-tree, that keeps a column sorted so the database can find rows without scanning the whole table. Writes become slower because the index must be updated, and it uses extra storage.',)
answers = ['It is like a book table of contents: the DB jumps straight to matching rows instead of reading everything, but every insert has to update it too.',
           'An index is a list of all the tables in the database.']
pairs = [AnswerPair(q, ref, a) for a in answers]
m = PairFeatureExtractor().fit(pairs).transform(pairs)
for name, a, b in zip(FEATURE_NAMES, m[0], m[1]): print(f'{name:24s} {a:6.3f} {b:6.3f}')
"
```

Note that this fits TF-IDF on just these two answers, so the TF-IDF numbers will differ from the trained model's. The other features don't depend on fitting.

Real output (Phase 4, 2026-10-16):

```
tfidf_cosine               0.055  0.173
embed_cosine_ref           0.433  0.697
embed_cosine_question      0.371  0.744
ref_token_recall           0.087  0.130
answer_token_precision     0.133  0.600
new_info_recall            0.095  0.048
question_token_share       0.000  0.400
log_answer_tokens          3.332  2.565
length_ratio               0.659  0.293
negation_mismatch          1.000  1.000
```

The second answer is **wrong**: an index isn't a list of tables. Yet it scores *higher* on both TF-IDF and embedding similarity, because it reuses the question's words ("index", "database", "tables"). The first answer is a good analogy in different words, and similarity measures barely notice it. This is the most important lesson about similarity features: **they measure overlap, not correctness**.

Some features do point the right way. `question_token_share` (0.40) shows the wrong answer mostly repeats the question, and `new_info_recall` is higher for the good answer, because it covers reference content that the question didn't already contain. That's why the model combines features, and why its results are labelled as a prediction to check, not a verdict. (`negation_mismatch` is 1 for both because the reference contains "without".)

**Exercise:** write another answer that scores high on `embed_cosine_ref` but is wrong. Which other features give it away?
