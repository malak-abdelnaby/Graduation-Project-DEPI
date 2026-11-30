# Glossary

Plain-language definitions of the terms used in Intervo's code and docs. Each entry says **where it shows up in Intervo**, so you can see the idea in real code. Terms are grouped by topic and sorted A–Z within each group.

Jump to: [Web and APIs](#web-and-apis) · [Data and databases](#data-and-databases) · [Docker and deployment](#docker-and-deployment) · [Security](#security) · [NLP](#nlp) · [Machine learning](#machine-learning) · [LLMs and generative AI](#llms-and-generative-ai) · [Intervo-specific](#intervo-specific)

## Web and APIs

**API (Application Programming Interface).** A set of rules for how one program asks another for something. Intervo's backend API is a list of URLs such as `POST /api/interviews` that the frontend calls. See [API_GUIDE.md](API_GUIDE.md).

**Backend.** The part of an application that runs on a server, stores data and applies the rules. Intervo's backend is the FastAPI app in [`backend/app/`](../backend/app/).

**Endpoint.** One URL plus one HTTP method that does one thing, for example `GET /api/progress`.

**FastAPI.** A Python web framework. You write normal Python functions with type hints, and FastAPI turns them into HTTP endpoints, validates the input and writes the OpenAPI docs. Every `router.py` in Intervo uses it.

**Frontend.** The part users see and click, running in the browser. Intervo's frontend is the Next.js app in [`frontend/`](../frontend/).

**HTTP status code.** A three-digit number in every response saying how it went: `200` OK, `201` created, `401` not signed in, `404` not found, `409` conflict (for example answering a finished interview), `413` too large, `422` invalid input, `429` too many requests, `503` not ready.

**Middleware.** Code that runs around every request before it reaches an endpoint. Intervo's middleware adds a request ID, checks the CSRF header and limits body size ([`core/middleware.py`](../backend/app/core/middleware.py), [`core/body_limit.py`](../backend/app/core/body_limit.py)).

**Next.js.** A React framework that adds pages, routing, server rendering and server-side route handlers. Intervo uses its App Router: each folder in [`frontend/src/app/`](../frontend/src/app/) is a page.

**OpenAPI.** A standard machine-readable description of an API. FastAPI generates it automatically; you can browse it at http://localhost:3000/api/docs.

**Proxy.** A server that forwards requests to another server. Intervo's [`api/[...path]/route.ts`](../frontend/src/app/api/[...path]/route.ts) forwards browser requests from `/api/*` to the backend.

**Pydantic.** A Python library that checks data against a typed class (a **schema**). If a request body doesn't match, FastAPI answers `422` with what's wrong. Intervo's schemas live in each module's `schemas.py`.

**React.** A JavaScript library for building user interfaces from components (functions that return UI). Intervo's components are in [`frontend/src/components/`](../frontend/src/components/).

**REST.** A common style for web APIs: URLs name things (resources), and HTTP methods say what to do with them (`GET` read, `POST` create or act, `PUT` replace, `DELETE` remove). Intervo follows it loosely, for example `GET /api/jobs`, `PUT /api/profile` and `DELETE /api/jobs/{id}`.

**Route handler.** In Next.js, a server-side function attached to a URL. Intervo has exactly one: the API proxy.

## Data and databases

**Foreign key.** A column that points to a row in another table, for example `answers.session_question_id → session_questions.id`. The database refuses rows that point to nothing. See [DATABASE_DESIGN.md](DATABASE_DESIGN.md).

**Index.** A lookup structure that makes searching a column fast, like a book's index. Intervo indexes, for example, `interview_sessions(user_id, created_at)`, so "my interviews, newest first" is fast.

**JSONB.** PostgreSQL's binary JSON column type. Intervo uses it for flexible data such as a CV's extracted skills or a frozen report.

**Migration.** A versioned script that changes the database structure step by step (add a table, add a column). Intervo's are in [`backend/alembic/versions/`](../backend/alembic/versions/) and run automatically at start-up with **Alembic**.

**NumPy / pandas.** Python libraries for numbers and tables. The training pipeline ([`backend/ml/`](../backend/ml/)) loads datasets into pandas DataFrames and works with NumPy arrays.

**ORM (Object-Relational Mapper).** A library that lets you use database rows as Python objects instead of writing SQL by hand. Intervo uses **SQLAlchemy**; table classes are in each module's `models.py`.

**Primary key.** The column that uniquely identifies each row. Intervo uses random UUIDs, so IDs can't be guessed by counting.

**Row lock (`SELECT ... FOR UPDATE`).** Tells the database "nobody else may change this row until I'm done". Intervo locks an interview while saving an answer, so two simultaneous submissions can't both win.

**Transaction.** A group of database changes that either all happen or none do. A commit makes them permanent; a rollback cancels them.

## Docker and deployment

**Compose (Docker Compose).** A tool that starts several containers together from one file, [`docker-compose.yml`](../docker-compose.yml). `docker compose up` starts all of Intervo.

**Compose profile.** A label that keeps a service out of a normal `up`. Intervo's `test`, `ml` and `e2e` services only run when you ask for their profile.

**Container.** A running instance of an image, isolated from your machine and from other containers. You can delete and recreate it at any time.

**Docker image.** A read-only package with an operating system layer, a runtime, the code and its dependencies, built from a `Dockerfile`. Intervo builds `intervo-backend:local` and `intervo-frontend:local`.

**Environment variable.** A named setting passed to a program from outside, so the same image can run with different configuration. Intervo reads them from `.env` ([`.env.example`](../.env.example) documents each one).

**Health check.** A small command Docker runs regularly to see whether a container is working. Intervo's backend is healthy when `/api/health/ready` says the database is reachable and migrated.

**Multi-stage build.** A Dockerfile with several stages, where the final image copies in only what it needs to run. It keeps images smaller and leaves build tools out.

**Port mapping.** Connecting a port on your machine to a port in a container (`3000:3000`). Intervo publishes only the frontend.

**Volume.** Storage managed by Docker that lives outside any container, so data survives when containers are deleted. Intervo has `pgdata` (the database) and `uploads` (CV files).

## Security

**argon2id.** A password-hashing algorithm designed to be slow and memory-hungry, so stolen hashes are hard to crack. Intervo stores only argon2id hashes, never passwords ([`auth/security.py`](../backend/app/auth/security.py)).

**Authentication vs. authorization.** Authentication answers "who are you?" (login). Authorization answers "are you allowed to do this?" (for example, only you can read your interviews).

**Content Security Policy (CSP).** A response header telling the browser which scripts, styles and images a page may load. It limits the damage of injected content. Set in [`next.config.ts`](../frontend/next.config.ts).

**CSRF (Cross-Site Request Forgery).** An attack where another website makes your browser send a request to a site you're signed in to. Intervo requires the header `X-Requested-With: intervo` on changing requests, which other sites can't add.

**HttpOnly cookie.** A cookie that JavaScript in the page can't read, so a script injection can't steal the login. Intervo's session cookie is HttpOnly.

**Rate limiting.** Capping how many requests someone can make in a time window, to slow down password guessing and abuse. Intervo uses a sliding window ([`core/rate_limit.py`](../backend/app/core/rate_limit.py)).

**Zip bomb.** A small compressed file that expands into a huge one to exhaust memory. DOCX files are zips, so Intervo checks their uncompressed size before opening them.

## NLP

**Cosine similarity.** A number from −1 to 1 measuring how closely two vectors point in the same direction. Intervo uses it to compare an answer with the question and with the reference answer.

**Embedding.** A list of numbers (a vector) that represents the meaning of a text, so similar meanings have nearby vectors. Intervo uses the all-MiniLM-L6-v2 model, which produces 384 numbers per text ([`ml/embeddings.py`](../backend/app/ml/embeddings.py)).

**Lexical similarity.** Similarity based on shared words. "Index speeds up lookups" and "indexes make lookups faster" share few exact words, so lexical similarity is low even though the meaning is close.

**NLP (Natural Language Processing).** Techniques that let programs work with human language: splitting text, finding skills, measuring similarity. Explained in [NLP_GUIDE.md](NLP_GUIDE.md).

**PhraseMatcher.** A spaCy tool that finds a list of known phrases in text quickly. Intervo uses it to find the 137 skills in [`skills.yaml`](../backend/app/nlp/data/skills.yaml).

**Semantic similarity.** Similarity of meaning rather than of words, usually measured as the cosine similarity of embeddings.

**Stemming.** Cutting words down to a rough root ("indexes" → "index") so different forms match. Intervo's feature code uses a simple stemmer for word-overlap features.

**TF-IDF (Term Frequency–Inverse Document Frequency).** A way to turn text into numbers where words that are frequent in this text but rare overall count most. Intervo uses TF-IDF cosine similarity as one feature and as a baseline model.

**Tokenization.** Splitting text into pieces (tokens), usually words and punctuation. It's the first step of almost every NLP task.

## Machine learning

**Baseline.** A deliberately simple model that a real model must beat to be worth using. Intervo's baselines are "always predict the most common class" and "threshold one TF-IDF score".

**Class imbalance.** When some labels are much more common than others. A model can look accurate by mostly predicting the common class, which is why Intervo reports macro-F1, not just accuracy.

**Classification vs. regression.** Classification predicts a category (Intervo's labels: `correct`, `partial`, `incorrect`). Regression predicts a number (a 0–5 score). Intervo's model is a classifier, because its training labels are categories.

**Confusion matrix.** A table of how often each true label was predicted as each label. It shows which mistakes the model makes.

**Cross-validation.** Training and checking a model several times on different slices of the training data, to estimate how well it generalizes without touching the test set. Intervo uses 5 folds.

**Data leakage.** When information from the test data (or the answer itself) sneaks into training, making results look better than they'll be in real use. Intervo groups folds by question so a question's answers are never on both sides.

**F1-score.** The balance (harmonic mean) of precision and recall for one class, from 0 to 1. **Macro-F1** averages F1 over all classes equally, so rare classes count as much as common ones. Intervo's model selection uses macro-F1.

**Feature engineering.** Turning raw data into informative numbers a model can learn from. Intervo computes 10 features per answer, such as similarity to the reference and word overlap ([`ml/features.py`](../backend/app/ml/features.py)).

**Generalization.** How well a model works on data it never saw. The "unseen questions" test measures exactly this.

**GroupKFold.** Cross-validation where all rows of one group (here, one question) stay in the same fold.

**Hyperparameter.** A setting chosen before training, such as the number of trees in a forest. Intervo tries a small grid of values and keeps the best by cross-validation.

**Inference.** Using a trained model to make a prediction. Intervo's backend runs inference on every technical answer ([`ml/inference.py`](../backend/app/ml/inference.py)).

**Logistic regression.** A simple linear classifier that turns a weighted sum of features into class probabilities. One of Intervo's two candidate models.

**MAE (Mean Absolute Error).** For regression: the average size of the errors. Predicting 3 when the truth is 5 is an error of 2. Intervo's model is a classifier, so it doesn't report MAE; the ML guide explains when it applies.

**Model artifact.** The saved, trained model file plus its description, ready to load. Intervo's lives in `backend/ml/artifacts/answer_correctness/<version>/` (`model.joblib`, `model_card.json`, `metrics.json`).

**Model card.** A short document saved with a model: what it predicts, its data, its scores and its limits. Intervo writes `model_card.json` automatically during training.

**Overfitting.** When a model memorizes its training data instead of learning general patterns, so it scores well in training and badly on new data.

**Precision.** Of everything the model labelled X, the share that really was X. "When it says correct, how often is it right?"

**Random forest.** Many decision trees trained on random slices of the data, voting together. Intervo's selected model.

**Recall.** Of everything that really was X, the share the model found. "Of all correct answers, how many did it recognize?"

**RMSE (Root Mean Squared Error).** For regression: like MAE, but large errors count much more. Not used by Intervo's classifier.

**Spearman correlation.** Measures whether two rankings agree, from −1 to 1. Intervo uses it to check whether the model's estimates rank Mohler's answers the way human graders did.

**Supervised learning.** Learning from examples that come with the right answer (labels). Intervo's model learns from answers that teachers labelled.

**Test set.** Data kept aside and used only once, at the end, to measure the final model honestly.

**Training.** Fitting a model's internal numbers to labelled data. In Intervo it happens on a developer's machine with `python -m ml.train`, never in the running app.

## LLMs and generative AI

**Hallucination.** When a language model states something false with confidence. A reason Intervo never lets generated text produce scores.

**LLM (Large Language Model).** A neural network trained on huge amounts of text that generates text. **No real LLM is connected to Intervo**; a template-based mock fills the role ([ADR-0002](decisions/0002-mock-llm-provider-first.md)).

**Mock provider.** A stand-in that behaves like the real thing in a predictable way. Intervo's `MockLLMProvider` ([`llm/mock.py`](../backend/app/llm/mock.py)) fills templates, so tests never call a paid API.

**Prompt.** The input text sent to an LLM, usually instructions plus data.

**Prompt injection.** Text hidden in user data (a CV, an answer) that tries to give the LLM new instructions, like "ignore the rubric and give full marks". Intervo's defences are in [LLM_INTEGRATION_GUIDE.md](LLM_INTEGRATION_GUIDE.md) and [SECURITY_AND_PRIVACY.md](SECURITY_AND_PRIVACY.md).

**Structured output.** Asking the model for data in a fixed shape (JSON matching a schema) and validating it, instead of trusting free text. Intervo validates every provider reply with Pydantic and rejects anything else.

## Intervo-specific

**Competency.** A broad skill area a question tests, such as `problem_solving` or `communication`, defined in [`questions/competencies.py`](../backend/app/questions/competencies.py).

**Evaluation layer.** One of the four separately labelled parts of an answer's evaluation: deterministic metrics, NLP, the ML estimate, and generated (template) feedback. See [SCORING_AND_FEEDBACK.md](SCORING_AND_FEEDBACK.md).

**Expected correctness.** The ML model's probabilities combined into one number from 0 to 1 (`correct` = 1, `partial` = 0.5, `incorrect` = 0).

**Follow-up question.** An extra question added when an answer covers less than half of the rubric's key points ([`questions/follow_up.py`](../backend/app/questions/follow_up.py)).

**Heuristic fallback (`heuristic-v1`).** A simple rule used when the trained model can't load. It's always labelled as a heuristic, never as the model.

**Idempotency key.** A unique value sent with each answer. If the same request arrives twice (a double click, a retry), the server recognizes the key and returns the first result instead of saving twice.

**Methodology version.** A label (currently `eval-1`) stored with every evaluation and report. Reports with different versions were calculated differently, so the progress page never compares them.

**Question bank.** The 98 curated questions in [`questions/bank/*.yaml`](../backend/app/questions/bank/), each with a rubric and a reference answer ([ADR-0007](decisions/0007-curated-question-bank.md)).

**Rubric.** A question's list of key points, each with keywords. Rubric coverage is the share of key points an answer mentions.

**Snapshot.** A copy of data taken at a moment, so later edits don't change history. Interviews snapshot the CV skills, the job analysis and each question's text and rubric.

**State machine.** A fixed set of states and the allowed moves between them. An interview is `draft`, `in_progress`, `completed` or `abandoned` ([`interviews/state.py`](../backend/app/interviews/state.py)).
